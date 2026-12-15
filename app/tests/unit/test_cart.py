# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-026, NFR-SC-03, DR-008, DR-009, NFR-LG-02
"""Unit tests of the cart: FR-020 カート照会, FR-021 明細追加, FR-022 数量変更, FR-023 明細削除, FR-024 クーポン適用,
FR-025 クーポン解除 and FR-026 注文金額計算 (pure calculation, service, Web API and screen SCR-005)."""

from datetime import datetime

import pytest

from cart import pricing, services
from cart.models import Cart, CartItem
from core.clock import JST
from core.errors import BusinessError, NotFound, ValidationFailed

pytestmark = pytest.mark.django_db

AT = datetime(2027, 4, 1, 10, 0, tzinfo=JST)


# trace: FR-026
def _terms(
    discount_type="fixed",
    value=0,
    minimum=0,
    valid_from="2027-01-01T00:00:00+09:00",
    valid_to="2027-04-30T23:59:59+09:00",
):
    return pricing.CouponTerms(
        discount_type, value, minimum, datetime.fromisoformat(valid_from), datetime.fromisoformat(valid_to)
    )


# trace: FR-026
@pytest.mark.parametrize(
    ("lines", "coupon", "expected"),
    [
        ([(5000, 1)], None, (5000, 0, 5000, 0, 500, 5500)),
        ([(4999, 1)], None, (4999, 0, 4999, 500, 549, 6048)),
        ([(1850, 3)], ("percentage", 10), (5550, 555, 4995, 500, 549, 6044)),
        ([(3000, 2)], ("fixed", 1000), (6000, 1000, 5000, 0, 500, 5500)),
        ([(800, 1)], ("fixed", 1000), (800, 800, 0, 500, 50, 550)),
        ([(1999, 1)], ("percentage", 15), (1999, 299, 1700, 500, 220, 2420)),
    ],
)
def test_amount_calculation_matches_requirement_examples(lines, coupon, expected):
    """[FR-026] normal-case: 6.14 計算例1〜6（小計・割引額・割引後小計・送料・消費税額・合計、各段階で1円未満切捨て）"""
    terms = _terms(coupon[0], coupon[1]) if coupon else None
    result = pricing.calculate(lines, terms, AT)
    assert (
        result.subtotal,
        result.discount_amount,
        result.discounted_subtotal,
        result.shipping_fee,
        result.tax_amount,
        result.total,
    ) == expected
    assert result.discounted_subtotal == result.subtotal - result.discount_amount
    assert result.total == result.discounted_subtotal + result.shipping_fee + result.tax_amount
    assert result.coupon_applicable is (True if coupon else None)
    assert result.coupon_reason is None


# trace: FR-026
def test_amount_calculation_of_empty_cart_with_coupon():
    """[FR-026] boundary-value:
    計算例7 明細0件は全金額0円、クーポン適用中なら適用不可・理由「カート明細0件」。クーポンなしは可否なし
    """
    result = pricing.calculate([], _terms("fixed", 500), AT)
    assert result.amounts() == {
        "subtotal": 0,
        "discount_amount": 0,
        "discounted_subtotal": 0,
        "shipping_fee": 0,
        "tax_amount": 0,
        "total": 0,
    }
    assert result.coupon_applicable is False and result.coupon_reason == "CART_EMPTY"
    plain = pricing.calculate([], None, AT)
    assert plain.coupon_applicable is None and plain.coupon_reason is None


# trace: FR-026, FR-024
@pytest.mark.parametrize(
    ("at", "reason"),
    [
        ("2027-01-01T00:00:00+09:00", None),
        ("2026-12-31T23:59:59.999+09:00", "NOT_YET_VALID"),
        ("2027-04-30T23:59:59.900+09:00", None),
        ("2027-05-01T00:00:00+09:00", "EXPIRED"),
    ],
)
def test_coupon_period_is_inclusive_in_whole_seconds(at, reason):
    """[FR-026, FR-024] boundary-value:
    CMN-29 有効開始≦処理時刻（秒、ミリ秒以下切捨て）≦有効終了で有効。23:59:59.900は有効、翌0:00:00は期間終了
    """
    result = pricing.calculate([(6000, 1)], _terms("fixed", 1000), datetime.fromisoformat(at))
    assert result.coupon_reason == reason
    assert result.coupon_applicable is (reason is None)
    assert result.discount_amount == (1000 if reason is None else 0)


# trace: FR-026
@pytest.mark.parametrize(("subtotal", "applicable"), [(2999, False), (3000, True)])
def test_coupon_minimum_purchase_boundary(subtotal, applicable):
    """[FR-026] boundary-value: 小計が最低購入金額未満なら適用不可（理由：最低購入金額未満、割引0）、同額は適用可"""
    result = pricing.calculate([(subtotal, 1)], _terms("percentage", 10, minimum=3000), AT)
    assert result.coupon_applicable is applicable
    assert result.coupon_reason == (None if applicable else "BELOW_MIN_PURCHASE")
    assert result.discount_amount == (300 if applicable else 0)


# trace: FR-026, NFR-LG-02
@pytest.mark.parametrize(("price", "expected"), [(1000, 1100), (1999, 2198), (1, 1), (9, 9), (10, 11), (0, 0)])
def test_price_including_tax_truncates(price, expected):
    """[FR-026, NFR-LG-02] boundary-value: 税込価格＝税抜価格×110÷100 の1円未満切捨て"""
    assert pricing.price_including_tax(price) == expected


# trace: FR-026
def test_percentage_discount_of_100_percent_and_terms_of_none():
    """[FR-026] boundary-value: 定率100%は割引後小計0円（送料500円・消費税50円）、クーポンなしの条件はNone"""
    result = pricing.calculate([(1000, 1)], _terms("percentage", 100), AT)
    assert (
        result.discount_amount,
        result.discounted_subtotal,
        result.shipping_fee,
        result.tax_amount,
        result.total,
    ) == (1000, 0, 500, 50, 550)
    assert pricing.terms_of(None) is None


# trace: FR-020, FR-026
def test_view_cart_creates_empty_active_cart(make, api_as, clock_at):
    """[FR-020, FR-026] normal-case:
    利用中カートがない場合は空のカートを作成し、明細0件・合計点数0・クーポンなし・金額0円を返す
    """
    buyer = make.buyer()
    response = api_as(buyer).get("/api/cart")
    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "total_quantity": 0,
        "coupon": None,
        "amounts": {
            "subtotal": 0,
            "discount_amount": 0,
            "discounted_subtotal": 0,
            "shipping_fee": 0,
            "tax_amount": 0,
            "total": 0,
        },
    }
    assert Cart.objects.filter(buyer=buyer, status="active").count() == 1
    api_as(buyer).get("/api/cart")
    assert Cart.objects.filter(buyer=buyer).count() == 1


# trace: FR-020, FR-026
def test_view_cart_uses_current_prices_in_added_order(make, api_as, clock_at):
    """[FR-020, FR-026] normal-case:
    明細はカートへ追加した順で、現在の税抜単価・明細金額・在庫数量を返し、適用中クーポンの可否と理由を返す
    """
    clock_at("2027-05-01T00:00:00+09:00")
    buyer = make.buyer()
    first = make.unit(price=1000, stock=5, spec_name="赤")
    second = make.unit(price=2000, stock=1, spec_name="青")
    coupon = make.coupon(code="OLD", valid_to="2027-04-30T23:59:59+09:00")
    make.cart(buyer, [(second, 2), (first, 1)], coupon=coupon)
    second.price = 2500
    second.save()
    data = api_as(buyer).get("/api/cart").json()
    assert [item["stock_unit_id"] for item in data["items"]] == [second.pk, first.pk]
    assert data["items"][0] == {
        "cart_item_id": data["items"][0]["cart_item_id"],
        "stock_unit_id": second.pk,
        "sku": second.sku,
        "product_id": second.product_id,
        "product_name": second.product.name,
        "spec_name": "青",
        "unit_price": 2500,
        "quantity": 2,
        "line_amount": 5000,
        "stock_quantity": 1,
    }
    assert data["total_quantity"] == 3
    assert data["coupon"]["coupon_code"] == "OLD" and data["coupon"]["applicable"] is False
    assert data["coupon"]["inapplicable_reason"] == "EXPIRED"
    assert data["coupon"]["valid_to"] == "2027-04-30T23:59:59+09:00"
    assert data["amounts"]["subtotal"] == 6000 and data["amounts"]["discount_amount"] == 0


# trace: NFR-SC-03, FR-020, FR-021, FR-022, FR-023, FR-024, FR-025
@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "/api/cart", None),
        ("post", "/api/cart/items", {}),
        ("patch", "/api/cart/items/1", {}),
        ("delete", "/api/cart/items/1", None),
        ("post", "/api/cart/coupon", {}),
        ("delete", "/api/cart/coupon", None),
    ],
)
def test_cart_api_is_for_buyers_only(make, api_as, anon_api, method, path, body):
    """[NFR-SC-03, FR-020, FR-021, FR-022, FR-023, FR-024, FR-025] security:
    カートAPIは未ログイン401、管理者403（入力より先に判定しカートを作らない）
    """
    kwargs = {"format": "json"} if body is not None else {}
    args = (path, body) if body is not None else (path,)
    anonymous = getattr(anon_api, method)(*args, **kwargs)
    assert anonymous.status_code == 401
    admin = getattr(api_as(make.admin()), method)(*args, **kwargs)
    assert admin.status_code == 403 and admin.json()["error"]["code"] == "PERMISSION_DENIED"
    assert Cart.objects.count() == 0


# trace: FR-021
def test_add_item_creates_and_merges_lines_without_allocating_stock(make, api_as):
    """[FR-021] normal-case:
    カートに明細を追加（同じ在庫単位は数量を合算し1明細）し、カート内容を返す。在庫は引き当てない
    """
    buyer = make.buyer()
    unit = make.unit(stock=10)
    client = api_as(buyer)
    first = client.post("/api/cart/items", {"stock_unit_id": unit.pk, "quantity": 3}, format="json")
    assert first.status_code == 200 and first.json()["total_quantity"] == 3
    second = client.post("/api/cart/items", {"stock_unit_id": str(unit.pk), "quantity": "7"}, format="json")
    assert [item["quantity"] for item in second.json()["items"]] == [10]
    assert CartItem.objects.count() == 1
    unit.refresh_from_db()
    assert unit.stock_quantity == 10


# trace: FR-021
@pytest.mark.parametrize(("current", "added", "ok"), [(0, 10, True), (0, 11, False), (9, 1, True), (10, 1, False)])
def test_add_item_quantity_limit_of_10(make, current, added, ok):
    """[FR-021] boundary-value:
    E-021-05 合算数量は10以下。超過は409 QUANTITY_LIMIT_EXCEEDED（対象ID・上限10・現在数量・要求後数量）でカートを変
    更しない
    """
    buyer = make.buyer()
    unit = make.unit(stock=50)
    if current:
        make.cart(buyer, [(unit, current)])
    if ok:
        services.add_item(buyer, unit.pk, added)
        assert CartItem.objects.get().quantity == current + added
    else:
        with pytest.raises(BusinessError) as raised:
            services.add_item(buyer, unit.pk, added)
        assert raised.value.code == "QUANTITY_LIMIT_EXCEEDED"
        assert raised.value.context == {
            "stock_unit_id": unit.pk,
            "limit": 10,
            "current_quantity": current,
            "requested_quantity": current + added,
        }
        assert list(CartItem.objects.values_list("quantity", flat=True)) == ([current] if current else [])


# trace: FR-021
@pytest.mark.parametrize(("stock", "ok"), [(4, True), (3, False)])
def test_add_item_requires_stock_for_combined_quantity(make, stock, ok):
    """[FR-021] boundary-value:
    E-021-06 合算数量が在庫数量以下なら追加、超えると409 INSUFFICIENT_STOCK（要求数量・在庫数量）
    """
    buyer = make.buyer()
    unit = make.unit(stock=stock)
    make.cart(buyer, [(unit, 1)])
    if ok:
        assert services.add_item(buyer, unit.pk, 3)["total_quantity"] == 4
    else:
        with pytest.raises(BusinessError) as raised:
            services.add_item(buyer, unit.pk, 3)
        assert raised.value.code == "INSUFFICIENT_STOCK"
        assert raised.value.context == {
            "items": [{"stock_unit_id": unit.pk, "sku": unit.sku, "requested_quantity": 4, "stock_quantity": 3}]
        }


# trace: FR-021
@pytest.mark.parametrize(
    ("unit_value", "quantity", "fields"),
    [
        (None, None, ["stock_unit_id", "quantity"]),
        (" ", "1", ["stock_unit_id"]),
        ("1.5", "1", ["stock_unit_id"]),
        ("abc", "1", ["stock_unit_id"]),
        ("1", "0", ["quantity"]),
        ("1", "-1", ["quantity"]),
        ("1", "1.5", ["quantity"]),
        ("1", "", ["quantity"]),
        ("1", True, ["quantity"]),
    ],
)
def test_add_item_input_errors(make, unit_value, quantity, fields):
    """[FR-021] invalid-input:
    E-021-03 在庫単位IDの未入力・整数以外、数量の未入力・整数以外・0以下は入力エラー（全項目）でカートを作らない
    """
    buyer = make.buyer()
    with pytest.raises(ValidationFailed) as raised:
        services.add_item(buyer, unit_value, quantity)
    assert [item["field"] for item in raised.value.details] == fields
    assert Cart.objects.count() == 0


# trace: FR-021
def test_add_item_unknown_or_unpublished_stock_unit_is_not_found(make, api_as):
    """[FR-021] invalid-input:
    E-021-04 在庫単位が存在しない（DB範囲外を含む）・非公開商品の在庫単位は404（区別しない）
    """
    buyer = make.buyer()
    hidden = make.unit(make.product(published=False))
    client = api_as(buyer)
    for identifier in (999999, 0, 2**63, hidden.pk):
        response = client.post("/api/cart/items", {"stock_unit_id": identifier, "quantity": 1}, format="json")
        assert response.status_code == 404
        assert response.json()["error"]["message"] == "指定した商品の規格が見つかりません。"
    assert CartItem.objects.count() == 0


# trace: FR-022
@pytest.mark.parametrize(("quantity", "outcome"), [(10, "ok"), (11, "QUANTITY_LIMIT_EXCEEDED"), (1, "ok")])
def test_change_quantity_limit(make, api_as, quantity, outcome):
    """[FR-022] boundary-value: E-022-05 変更後の数量10以下は変更、11以上は409（10個のまま）"""
    buyer = make.buyer()
    unit = make.unit(stock=20)
    cart = make.cart(buyer, [(unit, 10)])
    item = cart.items.get()
    response = api_as(buyer).patch(f"/api/cart/items/{item.pk}", {"quantity": quantity}, format="json")
    if outcome == "ok":
        assert response.status_code == 200 and response.json()["items"][0]["quantity"] == quantity
    else:
        assert response.status_code == 409
        assert response.json()["error"]["context"] == {
            "stock_unit_id": unit.pk,
            "limit": 10,
            "current_quantity": 10,
            "requested_quantity": 11,
        }
        item.refresh_from_db()
        assert item.quantity == 10


# trace: FR-022
@pytest.mark.parametrize(("stock", "ok"), [(5, True), (4, False)])
def test_change_quantity_requires_stock(make, stock, ok):
    """[FR-022] boundary-value:
    E-022-06 変更後の数量が在庫数量以下なら変更、超えると409 INSUFFICIENT_STOCKで数量を変更しない
    """
    buyer = make.buyer()
    unit = make.unit(stock=stock)
    item = make.cart(buyer, [(unit, 1)]).items.get()
    if ok:
        assert services.change_quantity(buyer, item.pk, 5)["items"][0]["quantity"] == 5
    else:
        with pytest.raises(BusinessError) as raised:
            services.change_quantity(buyer, item.pk, 5)
        assert raised.value.code == "INSUFFICIENT_STOCK"
        item.refresh_from_db()
        assert item.quantity == 1


# trace: FR-022
def test_change_quantity_input_is_checked_before_existence(make):
    """[FR-022] invalid-input: CMN-14/E-022-03 数量の未入力・0以下・整数以外は対象の存在判定より先に入力エラー"""
    buyer = make.buyer()
    for quantity in (None, "", "0", "abc"):
        with pytest.raises(ValidationFailed):
            services.change_quantity(buyer, "999999", quantity)


# trace: FR-022, FR-023
def test_cart_item_of_another_buyer_is_not_found(make, api_as):
    """[FR-022, FR-023] security:
    E-022-04/E-023-03 他の購入者の明細・存在しない・解釈できない明細IDは404（区別しない）でデータを変更しない
    """
    owner, other = make.buyer(), make.buyer()
    item = make.cart(owner, [(make.unit(), 2)]).items.get()
    make.cart(other, [])
    client = api_as(other)
    for identifier in (item.pk, 999999, "abc"):
        assert client.patch(f"/api/cart/items/{identifier}", {"quantity": 1}, format="json").status_code == 404
        assert client.delete(f"/api/cart/items/{identifier}").status_code == 404
    item.refresh_from_db()
    assert item.quantity == 2
    with pytest.raises(NotFound):
        services.remove_item(make.buyer(), item.pk)  # buyer without an active cart


# trace: FR-023
def test_remove_item_keeps_the_applied_coupon(make, api_as):
    """[FR-023] normal-case:
    明細を削除しカート内容を返す。明細0件になっても適用中クーポンは解除しない（適用不可・カート明細0件）
    """
    buyer = make.buyer()
    coupon = make.coupon()
    item = make.cart(buyer, [(make.unit(), 1)], coupon=coupon).items.get()
    response = api_as(buyer).delete(f"/api/cart/items/{item.pk}")
    assert response.status_code == 200
    data = response.json()
    assert data["items"] == [] and data["coupon"]["coupon_code"] == coupon.code
    assert data["coupon"]["applicable"] is False and data["coupon"]["inapplicable_reason"] == "CART_EMPTY"


# trace: FR-024, FR-026
def test_apply_coupon_normalizes_code_and_applies(make, api_as, clock_at):
    """[FR-024, FR-026] normal-case:
    クーポンコードは前後空白除去・英大文字化して判定し、条件を満たせば適用して割引後の金額を返す
    """
    clock_at("2027-04-01T10:00:00+09:00")
    buyer = make.buyer()
    make.coupon(code="SPRING-10", discount_type="percentage", value=10)
    make.cart(buyer, [(make.unit(price=1850), 3)])
    response = api_as(buyer).post("/api/cart/coupon", {"coupon_code": "  spring-10 "}, format="json")
    assert response.status_code == 200
    data = response.json()
    assert data["coupon"]["coupon_code"] == "SPRING-10" and data["coupon"]["applicable"] is True
    assert data["amounts"] == {
        "subtotal": 5550,
        "discount_amount": 555,
        "discounted_subtotal": 4995,
        "shipping_fee": 500,
        "tax_amount": 549,
        "total": 6044,
    }


# trace: FR-024
@pytest.mark.parametrize("code", ["", "   ", "A" * 21, "AB_C", "ＡＢＣ", None])
def test_apply_coupon_rejects_invalid_code_format(make, code):
    """[FR-024] invalid-input:
    E-024-03 正規化後1〜20文字の英大文字・数字・ハイフン以外は入力エラー（カート状態より先に判定）
    """
    buyer = make.buyer()
    with pytest.raises(ValidationFailed) as raised:
        services.apply_coupon(buyer, code)
    assert raised.value.details[0]["field"] == "coupon_code"


# trace: FR-024
def test_apply_coupon_judgement_order_and_errors(make, clock_at):
    """[FR-024] invalid-input:
    E-024-04〜09 カート空→適用済み→存在しない→期間前→期間終了→最低購入金額未満の順に判定し、文脈値を返してクーポンを
    変更しない
    """
    clock_at("2027-04-01T10:00:00+09:00")
    buyer = make.buyer()
    future = make.coupon(code="FUTURE", valid_from="2027-04-01T10:00:01+09:00")
    past = make.coupon(code="PAST", valid_to="2027-04-01T09:59:59+09:00")
    big = make.coupon(code="BIG", minimum=5001)
    with pytest.raises(BusinessError) as raised:
        services.apply_coupon(buyer, "NONE")
    assert raised.value.code == "CART_EMPTY"
    cart = make.cart(buyer, [(make.unit(price=5000), 1)])
    for code, error, context in [
        ("NONE", "COUPON_NOT_FOUND", {}),
        (
            "FUTURE",
            "COUPON_NOT_YET_VALID",
            {"valid_from": "2027-04-01T10:00:01+09:00", "valid_to": "2027-12-31T23:59:59+09:00"},
        ),
        (
            "PAST",
            "COUPON_EXPIRED",
            {"valid_from": "2027-01-01T00:00:00+09:00", "valid_to": "2027-04-01T09:59:59+09:00"},
        ),
        ("BIG", "COUPON_MIN_PURCHASE_NOT_MET", {"min_purchase_amount": 5001, "subtotal": 5000}),
    ]:
        with pytest.raises(BusinessError) as raised:
            services.apply_coupon(buyer, code)
        assert (raised.value.code, raised.value.context) == (error, context)
    cart.refresh_from_db()
    assert cart.coupon_id is None
    big.min_purchase_amount = 5000
    big.save()
    services.apply_coupon(buyer, "big")
    with pytest.raises(BusinessError) as raised:
        services.apply_coupon(buyer, "FUTURE")
    assert raised.value.code == "COUPON_ALREADY_APPLIED" and raised.value.context == {"coupon_code": "BIG"}
    assert future.pk and past.pk


# trace: FR-024
def test_apply_coupon_on_empty_existing_cart(make):
    """[FR-024] invalid-input: E-024-04 利用中カートがあっても明細0件ならCART_EMPTY"""
    buyer = make.buyer()
    make.cart(buyer, [])
    with pytest.raises(BusinessError) as raised:
        services.apply_coupon(buyer, "ANY")
    assert raised.value.code == "CART_EMPTY"


# trace: FR-025
def test_remove_coupon_and_removing_without_coupon(make, api_as):
    """[FR-025] normal-case: 適用中クーポンを解除してカート内容を返す。未適用でもエラーにしない"""
    buyer = make.buyer()
    cart = make.cart(buyer, [(make.unit(price=6000), 1)], coupon=make.coupon(value=1000))
    client = api_as(buyer)
    response = client.delete("/api/cart/coupon")
    assert response.status_code == 200 and response.json()["coupon"] is None
    assert response.json()["amounts"]["discount_amount"] == 0
    cart.refresh_from_db()
    assert cart.coupon_id is None
    assert client.delete("/api/cart/coupon").status_code == 200
    fresh = make.buyer()
    assert api_as(fresh).delete("/api/cart/coupon").json()["items"] == []


# trace: FR-020
def test_cart_total_quantity_for_header(make):
    """[FR-020] normal-case:
    共通ヘッダーの合計点数はカート明細の数量合計（利用中カートがなければ0、カートを作らない）
    """
    buyer = make.buyer()
    assert services.cart_total_quantity(buyer) == 0
    assert Cart.objects.count() == 0
    make.cart(buyer, [(make.unit(), 2), (make.unit(), 3)])
    assert services.cart_total_quantity(buyer) == 5


# trace: FR-020, FR-026
def test_cart_screen_shows_items_and_inapplicable_coupon_reason(make, screen_as):
    """[FR-020, FR-026] normal-case:
    SCR-005 明細・合計点数・金額内訳を表示し、適用不可クーポンは理由を表示、在庫不足の明細を示す
    """
    buyer = make.buyer()
    unit = make.unit(price=1000, stock=1)
    make.cart(buyer, [(unit, 2)], coupon=make.coupon(minimum=9999))
    response = screen_as(buyer).get("/cart/")
    assert response.status_code == 200
    cart = response.context["cart"]
    assert cart["items"][0]["stock_short"] is True
    assert cart["coupon"]["reason_text"] == "小計が最低購入金額に達していません"
    assert "（2点）" in response.content.decode()


# trace: FR-022, FR-023, FR-024, FR-025, NFR-SC-03
@pytest.mark.parametrize(
    "path",
    ["/cart/items/1/quantity/", "/cart/items/1/delete/", "/cart/coupon/apply/", "/cart/coupon/remove/"],
)
def test_cart_screen_operations_require_buyer_login(make, client, screen_as, path):
    """[FR-022, FR-023, FR-024, FR-025, NFR-SC-03] security:
    E-022-01等 未ログインはSCR-004へ（ログイン後はSCR-005へ戻り操作は再実行しない）、管理者は権限なし
    """
    response = client.post(path, {"quantity": "1", "coupon_code": "A"})
    assert response.status_code == 302 and response["Location"] == "/login/"
    assert client.session["mc_login_next"] == "/cart/"
    assert screen_as(make.admin()).post(path, {"quantity": "1"}).status_code == 403
    assert client.get("/cart/").status_code == 302


# trace: FR-022
def test_change_quantity_screen_messages(make, screen_as):
    """[FR-022] invalid-input: SCR-005 数量変更の成功メッセージ、入力エラー・上限超過・在庫不足の理由を明細に表示する"""
    buyer = make.buyer()
    unit = make.unit(stock=12)
    item = make.cart(buyer, [(unit, 9)]).items.get()
    client = screen_as(buyer)
    url = f"/cart/items/{item.pk}/quantity/"
    ok = client.post(url, {"quantity": "10"})
    assert ok.status_code == 302 and "数量を変更しました。" in client.get("/cart/").content.decode()
    invalid = client.post(url, {"quantity": "x"})
    assert invalid.context["item_error"] == "数量は1以上の整数で入力してください。"
    assert invalid.context["item_error_id"] == str(item.pk) and invalid.context["item_input"] == "x"
    limit = client.post(url, {"quantity": "11"})
    assert limit.context["item_error"] == "同じ規格は1注文につき10個までです（現在のカート内数量：10個）。"
    unit.stock_quantity = 3
    unit.save()
    short = client.post(url, {"quantity": "4"})
    assert short.context["item_error"] == "在庫が不足しています（現在の在庫数量：3個）。"
    missing = client.post("/cart/items/999999/quantity/", {"quantity": "1"})
    assert missing.status_code == 404


# trace: FR-023, FR-025
def test_remove_item_and_coupon_screens(make, screen_as):
    """[FR-023, FR-025] normal-case: SCR-005 削除・クーポン解除の完了メッセージを表示しカートへ戻る"""
    buyer = make.buyer()
    item = make.cart(buyer, [(make.unit(), 1)], coupon=make.coupon()).items.get()
    client = screen_as(buyer)
    removed = client.post(f"/cart/items/{item.pk}/delete/")
    assert removed["Location"] == "/cart/" and "カートから削除しました。" in client.get("/cart/").content.decode()
    released = client.post("/cart/coupon/remove/")
    assert released["Location"] == "/cart/" and "クーポンを解除しました。" in client.get("/cart/").content.decode()
    assert not CartItem.objects.exists()


# trace: FR-024
def test_apply_coupon_screen_messages(make, screen_as, clock_at):
    """[FR-024] invalid-input:
    SCR-005 クーポン適用の完了と、形式・カート空・適用済み・存在しない・期間前・期間終了・最低購入金額のメッセージ
    """
    buyer = make.buyer()
    client = screen_as(buyer)
    clock_at("2027-04-01T10:00:00+09:00")
    make.coupon(code="FUTURE", valid_from="2027-05-01T00:00:00+09:00")
    make.coupon(code="PAST", valid_to="2027-03-31T23:59:59+09:00")
    make.coupon(code="BIG", minimum=100000)
    make.coupon(code="OK1")
    url = "/cart/coupon/apply/"
    assert (
        client.post(url, {"coupon_code": "OK1"}).context["page_error"]
        == "カートに商品がないため、クーポンを適用できません。"
    )
    services.add_item(buyer, make.unit(price=1000).pk, 1)
    assert client.post(url, {"coupon_code": "bad code"}).context["coupon_error"] == (
        "クーポンコードは英字・数字・ハイフンの20文字以内で入力してください。"
    )
    assert client.post(url, {"coupon_code": "NONE"}).context["page_error"] == "入力したクーポンコードは存在しません。"
    assert client.post(url, {"coupon_code": "FUTURE"}).context["page_error"] == (
        "このクーポンは有効期間の開始前です（有効期間：2027/05/01 00:00〜2027/12/31 23:59）。"
    )
    assert client.post(url, {"coupon_code": "PAST"}).context["page_error"] == (
        "このクーポンは有効期間が終了しています（有効期間：2027/01/01 00:00〜2027/03/31 23:59）。"
    )
    assert client.post(url, {"coupon_code": "BIG"}).context["page_error"] == (
        "小計が最低購入金額に達していません（最低購入金額：100,000円、現在の小計：1,000円）。"
    )
    done = client.post(url, {"coupon_code": "ok1"})
    assert done.status_code == 302 and "クーポンを適用しました。" in client.get("/cart/").content.decode()
    already = client.post(url, {"coupon_code": "PAST"}).context["page_error"]
    assert already.startswith("クーポンは1注文につき1枚までです（適用中のクーポン：OK1）。")
