# trace: NFR-PF-07, NFR-US-10, FR-030, FR-031, FR-021
"""Concurrency consistency (functional part of NFR-PF-07 and NFR-US-10, CMN-19..CMN-23) on the disposable
PostgreSQL test database: simultaneous requests must give the same result as sequential execution.

The repeated 10 x 10 load / endurance measurement of NFR-PF-07 is outside this experiment's execution scope
(case design only); here each functional invariant is checked once with real row locks."""

import threading

import pytest
from django.db import connection

from cart.models import Cart, CartItem
from catalog.models import StockUnit
from core.errors import BusinessError
from orders import payment_gateway, services
from orders.models import Order, OrderItem, PaymentRecord
from tests.unit.conftest import VALID_SHIPPING

pytestmark = pytest.mark.django_db(transaction=True)


# trace: NFR-PF-07, FR-030
def _run_simultaneously(functions):
    barrier = threading.Barrier(len(functions))
    results = [None] * len(functions)

    def worker(index, function):
        try:
            barrier.wait(timeout=10)
            results[index] = ("ok", function())
        except BusinessError as error:
            results[index] = ("error", error.code)
        except Exception as error:  # noqa: BLE001 - reported to the assertion below
            results[index] = ("unexpected", repr(error))
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(i, f)) for i, f in enumerate(functions)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return results


# trace: NFR-PF-07, FR-030
def test_simultaneous_confirmations_never_oversell(make):
    """[NFR-PF-07, FR-030] database:
    在庫数量5の同一在庫単位を1個ずつ持つ購入者10人の注文確定を同時に実行（1回）しても、成功5件・在庫不足5件、在庫数
    量0以上、引当合計≦初期在庫
    """
    unit = make.unit(stock=5)
    buyers = [make.buyer() for _ in range(10)]
    for buyer in buyers:
        make.cart(buyer, [(unit, 1)])
    results = _run_simultaneously([lambda b=b: services.confirm_order(b, dict(VALID_SHIPPING)).pk for b in buyers])
    outcomes = sorted(result[0] if result[0] == "ok" else result[1] for result in results)
    assert outcomes == ["INSUFFICIENT_STOCK"] * 5 + ["ok"] * 5, results
    unit.refresh_from_db()
    assert unit.stock_quantity == 0
    assert Order.objects.count() == 5
    assert sum(OrderItem.objects.values_list("quantity", flat=True)) == 5
    assert len(set(Order.objects.values_list("order_number", flat=True))) == 5
    assert Cart.objects.filter(status="active").count() == 5


# trace: NFR-US-10, FR-030
def test_repeated_confirmation_of_one_cart_creates_one_order(make):
    """[NFR-US-10, FR-030] database:
    同じカートの注文確定を処理完了までの間に繰り返しても注文は1件だけ作成され、他方はカート空として扱われる
    """
    buyer = make.buyer()
    unit = make.unit(stock=10)
    make.cart(buyer, [(unit, 2)])
    results = _run_simultaneously([lambda: services.confirm_order(buyer, dict(VALID_SHIPPING)).pk] * 2)
    assert sorted(result[0] if result[0] == "ok" else result[1] for result in results) == ["CART_EMPTY", "ok"], results
    assert Order.objects.count() == 1
    assert StockUnit.objects.get(pk=unit.pk).stock_quantity == 8


# trace: NFR-US-10, FR-031
def test_repeated_payment_sends_one_request(make):
    """[NFR-US-10, FR-031] database:
    同じ注文の支払を処理完了までの間に繰り返しても決済要求は1回だけ送信され、承認の決済記録は1件（他方は注文状態エラ
    ー）
    """
    buyer = make.buyer()
    order = make.order(buyer, [(make.unit(), 1)])
    payment_gateway.MockPaymentGateway.received_requests.clear()
    results = _run_simultaneously([lambda: services.pay_order(buyer, order.pk, "approve").status] * 2)
    assert sorted(result[0] if result[0] == "ok" else result[1] for result in results) == [
        "INVALID_ORDER_STATUS",
        "ok",
    ], results
    assert len(payment_gateway.MockPaymentGateway.received_requests) == 1
    assert PaymentRecord.objects.filter(order=order, result="approved").count() == 1


# trace: NFR-PF-07, FR-021
def test_simultaneous_additions_keep_one_cart_and_the_limit(make):
    """[NFR-PF-07, FR-021] database:
    同じ購入者の明細追加を同時に実行しても利用中カートは1件、同一在庫単位は1明細で合算数量は上限10以下
    """
    buyer = make.buyer()
    unit = make.unit(stock=50)
    from cart.services import add_item

    results = _run_simultaneously([lambda: add_item(buyer, unit.pk, 6)["total_quantity"]] * 2)
    assert sorted(result[0] if result[0] == "ok" else result[1] for result in results) == [
        "QUANTITY_LIMIT_EXCEEDED",
        "ok",
    ], results
    assert Cart.objects.filter(buyer=buyer, status="active").count() == 1
    assert list(CartItem.objects.values_list("quantity", flat=True)) == [6]
