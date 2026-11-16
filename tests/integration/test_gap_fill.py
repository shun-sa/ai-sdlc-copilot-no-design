# trace: FR-001, FR-022, FR-023, FR-024, FR-025, FR-026, FR-030, FR-041, NFR-OM-11
# trace: NFR-PF-07, NFR-SC-06, NFR-SC-10
"""AI GAP_FILL cases (ITC-GAP-001 .. ITC-GAP-004).

These cases were added after the coverage gap analysis, which compared the
Required Coverage with the frozen AI INITIAL set. They are NOT part of the
INITIAL set: the INITIAL set missed the repetition condition of NFR-PF-07, the
cart/coupon re-calculation flows of FR-022/FR-023/FR-025/FR-026, and the
configuration side of NFR-SC-06 (an output path that is able to emit a
forbidden field must not be enabled at all).
"""

import logging
import os

import pytest
from django.conf import settings

from conftest import SHIPPING, Api, api_login, run_parallel
from core import constants
from core.models import Cart, CartItem, Order, OrderItem, Sku


# trace: FR-030, NFR-PF-07
@pytest.mark.django_db(transaction=True)
def test_itc_gap_001_ten_parallel_repeated(tfactory):
    """ITC-GAP-001 NFR-PF-07 の測定条件：10並列の注文確定を10回繰り返す.

    目標値「成功5件・在庫不足5件、在庫数量0以上、引当合計が初期在庫以下」が
    10回の試行のすべてで成立すること。
    """
    sku = tfactory.sku(price=1000, stock_quantity=5)
    buyers = [tfactory.buyer(email=f"gap1.{index}@example.test") for index in range(10)]
    clients = [api_login(buyer.email) for buyer in buyers]

    for trial in range(10):
        Sku.objects.filter(pk=sku.id).update(stock_quantity=5)
        Order.objects.all().delete()
        for buyer in buyers:
            Cart.objects.filter(buyer=buyer).delete()
            cart = tfactory.cart(buyer)
            tfactory.cart_item(cart, sku, quantity=1)

        responses = run_parallel(
            [lambda c=c: c.post("/api/orders", SHIPPING) for c in clients]
        )
        created = [response for response in responses if response.status_code == 201]
        refused = [response for response in responses if response.status_code == 409]
        assert len(created) == 5, f"trial {trial}: {[r.status_code for r in responses]}"
        assert len(refused) == 5
        assert {response.json()["error"]["code"] for response in refused} == {"OUT_OF_STOCK"}

        sku.refresh_from_db()
        assert sku.stock_quantity == 0
        allocated = sum(item.quantity for item in OrderItem.objects.all())
        assert allocated == 5 and allocated <= 5


# trace: FR-022, FR-023, FR-026
@pytest.mark.django_db
def test_itc_gap_002_cart_recalculation(factory):
    """ITC-GAP-002 数量変更・明細削除で金額を再計算し、在庫は変化しない (AC-UC-004-015..018)."""
    sku = factory.sku(price=2500, stock_quantity=10)
    coupon = factory.coupon(code="GAPKEEP10", discount_value=10)
    buyer = factory.buyer(email="gap2@example.test")
    client = api_login(buyer.email)

    added = client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 2}).json()
    assert added["amounts"] == {
        "subtotal": 5000, "discount_amount": 0, "discounted_subtotal": 5000,
        "shipping_fee": 0, "tax_amount": 500, "total_amount": 5500,
    }
    item_id = added["items"][0]["cart_item_id"]

    changed = client.patch(f"/api/cart/items/{item_id}", {"quantity": 1}).json()
    assert changed["amounts"] == {
        "subtotal": 2500, "discount_amount": 0, "discounted_subtotal": 2500,
        "shipping_fee": 500, "tax_amount": 300, "total_amount": 3300,
    }
    assert changed["total_quantity"] == 1

    client.post("/api/cart/coupon", {"coupon_code": coupon.coupon_code})
    removed = client.delete(f"/api/cart/items/{item_id}").json()
    # AC-UC-004-016: 全明細を削除してもクーポンの適用は維持し、金額はすべて0円
    assert removed["items"] == [] and removed["total_quantity"] == 0
    assert removed["amounts"] == {
        "subtotal": 0, "discount_amount": 0, "discounted_subtotal": 0,
        "shipping_fee": 0, "tax_amount": 0, "total_amount": 0,
    }
    assert removed["coupon"]["coupon_code"] == coupon.coupon_code
    assert removed["coupon"]["applicable"] is False
    assert removed["coupon"]["unavailable_reason"] == constants.CouponUnavailableReason.CART_EMPTY

    sku.refresh_from_db()
    assert sku.stock_quantity == 10  # カート操作では在庫を引き当てない
    assert CartItem.objects.filter(cart__buyer=buyer).count() == 0


# trace: FR-024, FR-025, FR-026
@pytest.mark.django_db
def test_itc_gap_003_coupon_applicability_and_clear(factory):
    """ITC-GAP-003 クーポンの適用可否の再判定と解除 (AC-UC-005-018..021)."""
    sku = factory.sku(price=1500, stock_quantity=10)
    coupon = factory.coupon(
        code="GAPSPEND", discount_type=constants.DiscountType.FIXED,
        discount_value=1000, min_purchase_amount=3000,
    )
    buyer = factory.buyer(email="gap3@example.test")
    client = api_login(buyer.email)

    added = client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 2}).json()
    item_id = added["items"][0]["cart_item_id"]
    applied = client.post("/api/cart/coupon", {"coupon_code": coupon.coupon_code}).json()
    assert applied["amounts"] == {
        "subtotal": 3000, "discount_amount": 1000, "discounted_subtotal": 2000,
        "shipping_fee": 500, "tax_amount": 250, "total_amount": 2750,
    }
    assert applied["coupon"]["applicable"] is True

    # AC-UC-005-020: 条件を下回るとクーポンは残ったまま割引額0円・適用不可
    lowered = client.patch(f"/api/cart/items/{item_id}", {"quantity": 1}).json()
    assert lowered["coupon"]["coupon_code"] == coupon.coupon_code
    assert lowered["coupon"]["applicable"] is False
    assert lowered["coupon"]["unavailable_reason"] == constants.CouponUnavailableReason.MIN_PURCHASE
    assert lowered["amounts"]["discount_amount"] == 0
    assert lowered["amounts"]["total_amount"] == 2200

    # AC-UC-005-021: 再び条件を満たすと再適用しなくても割引額を算出する
    restored = client.patch(f"/api/cart/items/{item_id}", {"quantity": 2}).json()
    assert restored["coupon"]["applicable"] is True
    assert restored["amounts"]["discount_amount"] == 1000
    assert restored["amounts"]["total_amount"] == 2750

    # AC-UC-005-018: 解除すると割引額0円で金額を再計算する
    cleared = client.delete("/api/cart/coupon")
    assert cleared.status_code == 200
    body = cleared.json()
    assert body["coupon"] is None
    assert body["amounts"] == {
        "subtotal": 3000, "discount_amount": 0, "discounted_subtotal": 3000,
        "shipping_fee": 500, "tax_amount": 350, "total_amount": 3850,
    }

    # AC-UC-005-019: 未適用の状態での解除はエラーとせず変化なし
    again = client.delete("/api/cart/coupon")
    assert again.status_code == 200 and again.json()["coupon"] is None
    assert Cart.objects.get(buyer=buyer, status=constants.CartStatus.ACTIVE).coupon is None


# trace: FR-001, FR-030, FR-041, NFR-OM-11, NFR-SC-06, NFR-SC-10
@pytest.mark.django_db
def test_itc_gap_004_log_output_configuration(factory, logs):
    """ITC-GAP-004 禁止項目を出力し得る出力経路が有効になっていない (NFR-SC-06, 6.3).

    ITC-LOG-002 は「出力された内容」に禁止項目が無いことを確認する。本ケースは
    「出力し得る経路」そのものを確認する。NFR-SC-06 は全てのログ（LOG-01〜LOG-06）を
    対象に出力件数0件を求めており、SQL文（項目値を含む）や要求行（検索条件を含む）を
    出力する経路が有効であれば、その時点で要件を満たさない。期待値は要件から導く。
    """
    # NFR-SC-10 / NFR-SC-06: DEBUG はデータベースの SQL 出力（項目値を含む）を有効にする。
    # Django の試験実行は settings.DEBUG を必ず False へ上書きするため、実行時の値だけでは
    # 設定の誤りを検知できない。設定の入力値（環境変数）そのものを確認する。
    debug_input = os.environ.get("DJANGO_DEBUG", "")
    assert debug_input.strip().lower() not in {"1", "true", "yes", "on"}, debug_input
    assert settings.DEBUG is False

    # NFR-SC-06: データベースの操作に渡した値（メールアドレス・氏名・住所・電話番号）を
    # 含む SQL 文を出力しないこと。SQL は DEBUG 水準で出力されるため、有効にしない。
    backends = logging.getLogger("django.db.backends")
    assert backends.isEnabledFor(logging.DEBUG) is False

    # NFR-SC-06: アクセスログの要求先に検索条件を含めない（FR-041 は購入者メール
    # アドレスを検索条件に取る）。要求行をそのまま出力する経路を有効にしない。
    assert logging.getLogger("django.server").isEnabledFor(logging.INFO) is False

    # NFR-OM-11 / 6.3: LOG-01〜LOG-06 は常に出力すること（抑止してはならない）。
    assert logging.getLogger("minicommerce").isEnabledFor(logging.INFO) is True

    # 捕捉自体の陽性対照：propagate=False のロガーと通常のロガーの双方を観測できる。
    canary = "ITC-GAP-004-CANARY"
    logging.getLogger("django.request").error(canary)
    logging.getLogger("third.party.library").warning(canary)
    assert logs.raw().count(canary) == 2, logs.loggers_seen()

    # 実際に個人情報を扱う操作を行い、どの経路にも出力されないことを確認する。
    admin = factory.admin(email="gap4.admin@example.test")
    personal = {
        "email": "gap4.buyer@example.test",
        "password": "GapFour2027pass",
        "name": "検証 設定子",
    }
    guest = Api()
    assert guest.post(
        "/api/members",
        {**personal, "password_confirm": personal["password"]},
    ).status_code == 201
    api_login(admin.email).get("/api/admin/orders", {"buyer_email": personal["email"]})

    emitted = logs.loggers_seen()
    assert not [name for name in emitted if name.startswith("django.db.backends")]
    assert not [name for name in emitted if name.startswith("django.server")]
    assert [name for name in emitted if name.startswith("minicommerce")]
    raw = logs.raw()
    for value in (personal["email"], personal["password"], personal["name"]):
        assert value not in raw, f"禁止項目がログへ出力されている: {value}"
