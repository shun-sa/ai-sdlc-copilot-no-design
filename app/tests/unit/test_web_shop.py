# trace: FR-010, FR-011, FR-012, FR-020, FR-021, FR-022, FR-023, FR-024
# trace: FR-025, FR-030, FR-031, FR-032, FR-033, FR-034, SCR-001
# trace: SCR-002, SCR-005, SCR-006, SCR-007, SCR-008, SCR-009, SCR-010
# trace: SCR-901, NFR-SC-05, NFR-SC-03, NFR-LG-02, NFR-US-04
# trace: AC-UC-003-018, AC-UC-003-019, AC-UC-003-021, AC-UC-004-023
# trace: AC-UC-004-024, AC-UC-005-026, AC-UC-005-027, AC-UC-006-026
# trace: AC-UC-006-028, AC-UC-007-002, AC-UC-007-005, AC-UC-008-013
# trace: AC-UC-009-003, NFR-US-05
"""Buyer screens: SCR-001 商品一覧, SCR-002 商品詳細, SCR-005 カート,
SCR-006 注文手続き, SCR-007 注文完了, SCR-008 支払, SCR-009 注文履歴,
SCR-010 注文詳細 (and SCR-901 for the refused cases)."""

from __future__ import annotations

from datetime import timedelta
from html.parser import HTMLParser

import pytest

from cart import services as cart_services
from cart.models import CartItem
from catalog.models import Product, Sku
from core import formguard, testhooks
from orders.models import Order, OrderStatus, PaymentRecord
from tests.unit.conftest import BASE_TIME, SHIPPING

NOT_FOUND_TITLE = "お探しのページ・データが見つかりません"
FORBIDDEN_TITLE = "この画面・操作を利用する権限がありません"


# trace: SCR-005
@pytest.fixture(autouse=True)
def _fixed_time(frozen):
    return frozen


# trace: SCR-001, SCR-002, SCR-005
def _text(response) -> str:
    return response.content.decode()


# trace: FR-010, FR-011, SCR-001, NFR-LG-02, NFR-SC-05, AC-UC-003-019
@pytest.mark.django_db
class TestProductListScreen:
    def test_list_with_categories_prices_and_stock(self, client, catalog):
        catalog.category("food", "食品")
        product = catalog.product("<script>alert(1)</script>ノート")
        catalog.sku(product, price=1000, stock=0)
        response = client.get("/")
        text = _text(response)
        assert response.status_code == 200
        assert "<title>商品一覧｜MiniCommerce</title>" in text
        assert "食品" in text
        assert "1,100円（税込）／1,000円（税抜）" in text
        assert "在庫切れ" in text
        assert "<script>alert(1)</script>" not in text
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text

    def test_no_results_message(self, client, catalog):
        assert "該当する商品はありません。" in _text(client.get("/", {"keyword": "なし"}))

    def test_keyword_too_long_message(self, client, catalog):
        assert "キーワードは50文字以内で入力してください。" in _text(
            client.get("/", {"keyword": "a" * 51})
        )

    def test_other_input_errors_are_listed(self, client, catalog):
        text = _text(client.get("/", {"sort": "bad", "page": "0"}))
        assert "検索条件に誤りがあります。" in text
        assert "並び順：" in text and "ページ：" in text

    def test_pagination_links_keep_conditions(self, client, catalog):
        for number in range(25):
            catalog.sku(catalog.product(f"Pen {number:02d}"))
        text = _text(client.get("/", {"keyword": "pen", "sort": "name", "page": "2"}))
        assert "keyword=pen" in text and "sort=name" in text and "page=1" in text
        assert "全25件（21〜25件目を表示）" in text

    def test_buyer_header_shows_cart_count_and_name(self, web_login, buyer, catalog):
        cart_services.add_item(buyer, {"sku_id": catalog.sku().pk, "quantity": 2})
        text = _text(web_login(buyer).get("/"))
        assert "カート（2点）" in text
        assert f"{buyer.name}さん" in text

    def test_visitor_header_has_login_link_and_no_count(self, client):
        text = _text(client.get("/"))
        assert 'href="/login"' in text and "点）" not in text

    def test_admin_header(self, web_login, admin_user):
        text = _text(web_login(admin_user).get("/"))
        assert "在庫単位一覧" in text and "注文一覧" in text


# trace: SCR-001, NFR-US-05
class _CategoryLists(HTMLParser):
    """The ul/li structure of the category list (ul.category-tree) as
    [label, [children]]; the label is the link text plus 「（選択中）」.
    """

    def __init__(self):
        super().__init__()
        self.tree: list | None = None
        self.lists: list[list] = []
        self.items: list[list] = []
        self.in_link = False

    def handle_starttag(self, tag, attrs):
        if tag == "ul" and self.tree is None:
            if "category-tree" in (dict(attrs).get("class") or "").split():
                self.tree = []
                self.lists = [self.tree]
        elif tag == "ul" and self.lists:
            self.lists.append(self.items[-1][1])
        elif tag == "li" and self.lists:
            node = ["", []]
            self.lists[-1].append(node)
            self.items.append(node)
        elif tag == "a" and self.items:
            self.in_link = True

    def handle_endtag(self, tag):
        if tag == "ul" and self.lists:
            self.lists.pop()
        elif tag == "li" and self.items:
            self.items.pop()
        elif tag == "a":
            self.in_link = False

    def handle_data(self, data):
        if self.items and (self.in_link or "（選択中）" in data):
            self.items[-1][0] += data.strip()


# trace: SCR-001, NFR-US-05
def _category_lists(response) -> list:
    parser = _CategoryLists()
    parser.feed(_text(response))
    return parser.tree


# trace: FR-010, SCR-001, NFR-US-05
@pytest.mark.django_db
class TestCategoryListStructure:
    """SCR-001-V01: the parent-child relation (up to 3 levels) is shown
    by nested lists (JIS X 8341-3 1.3.1); siblings keep the FR-010
    order (display order, then name, then registration order).
    """

    def test_children_are_nested_in_the_parent_item_in_order(self, client, catalog):
        home = catalog.category("home", "家電", display_order=2)
        food = catalog.category("food", "食品", display_order=1)
        sweets = catalog.category("sweets", "菓子", parent=food, display_order=2)
        catalog.category("drink", "飲料", parent=food, display_order=1)
        chocolate = catalog.category("choco", "チョコ", parent=sweets)
        assert home.pk < food.pk

        tree = _category_lists(client.get("/", {"category_id": chocolate.pk}))
        assert tree == [
            ["すべての商品", []],
            ["食品", [["飲料", []], ["菓子", [["チョコ（選択中）", []]]]]],
            ["家電", []],
        ]

    def test_all_products_is_selected_without_a_category(self, client, catalog):
        catalog.category("food", "食品")
        assert _category_lists(client.get("/")) == [["すべての商品（選択中）", []], ["食品", []]]


# AC: AC-UC-003-018, AC-UC-003-021, AC-UC-004-023, AC-UC-004-024
# trace: FR-012, FR-021, SCR-002, SCR-901, NFR-SC-03
@pytest.mark.django_db
class TestProductDetailScreen:
    def test_detail_page(self, client, catalog):
        product = catalog.product("ノート", description="1行目\n2行目")
        catalog.sku(product, price=999, stock=3, spec="A5")
        text = _text(client.get(f"/products/{product.pk}"))
        assert "1,098円（税込）／999円（税抜）" in text and "A5" in text
        assert "カートに入れる" in text

    @pytest.mark.parametrize("target", ["999999", "abc"])
    def test_missing_product_is_scr901_not_found(self, client, target):
        response = client.get(f"/products/{target}")
        assert response.status_code == 404
        assert NOT_FOUND_TITLE in _text(response)

    def test_admin_does_not_see_add_to_cart(self, web_login, admin_user, catalog):
        product = catalog.product("ノート")
        catalog.sku(product)
        assert "カートに入れる" not in _text(web_login(admin_user).get(f"/products/{product.pk}"))

    def test_visitor_add_to_cart_goes_to_login_and_back(self, client, catalog):
        product = catalog.product()
        sku = catalog.sku(product)
        response = client.post(
            f"/products/{product.pk}/add-to-cart", {"sku_id": sku.pk, "quantity": "1"}
        )
        assert response.status_code == 302
        assert response.url == f"/login?next=%2Fproducts%2F{product.pk}"
        assert CartItem.objects.count() == 0

    def test_buyer_adds_and_sees_completion_message(self, web_login, buyer, catalog):
        product = catalog.product()
        sku = catalog.sku(product, spec="青")
        client = web_login(buyer)
        response = client.post(
            f"/products/{product.pk}/add-to-cart", {"sku_id": sku.pk, "quantity": "2"}, follow=True
        )
        assert "カートに追加しました（青、2個）。" in _text(response)
        assert "カート（2点）" in _text(response)

    def test_input_error_keeps_values(self, web_login, buyer, catalog):
        product = catalog.product()
        catalog.sku(product)
        response = web_login(buyer).post(
            f"/products/{product.pk}/add-to-cart", {"sku_id": "", "quantity": "0"}
        )
        text = _text(response)
        assert response.status_code == 200
        assert (
            "数量は1以上の整数で入力してください。" in text and "規格を選択してください。" in text
        )

    @pytest.mark.parametrize(
        "stock, quantity, message",
        [
            (20, "11", "同じ規格は1注文につき10個までです（現在のカート内数量：0個）。"),
            (2, "3", "在庫が不足しています（現在の在庫数量：2個）。"),
        ],
    )
    def test_business_errors_are_shown(self, web_login, buyer, catalog, stock, quantity, message):
        product = catalog.product()
        sku = catalog.sku(product, stock=stock)
        response = web_login(buyer).post(
            f"/products/{product.pk}/add-to-cart", {"sku_id": sku.pk, "quantity": quantity}
        )
        assert message in _text(response)

    def test_unpublished_sku_is_not_found(self, web_login, buyer, catalog):
        product = catalog.product()
        hidden = catalog.sku(catalog.product(published=False))
        catalog.sku(product)
        response = web_login(buyer).post(
            f"/products/{product.pk}/add-to-cart", {"sku_id": hidden.pk, "quantity": "1"}
        )
        assert response.status_code == 404

    def test_admin_add_to_cart_is_forbidden(self, web_login, admin_user, catalog):
        product = catalog.product()
        sku = catalog.sku(product)
        response = web_login(admin_user).post(
            f"/products/{product.pk}/add-to-cart", {"sku_id": sku.pk, "quantity": "1"}
        )
        assert response.status_code == 403 and FORBIDDEN_TITLE in _text(response)

    def test_double_submission_adds_once(self, web_login, buyer, catalog):
        product = catalog.product()
        sku = catalog.sku(product)
        client = web_login(buyer)
        token = formguard.issue()
        for _ in range(2):
            client.post(
                f"/products/{product.pk}/add-to-cart",
                {"sku_id": sku.pk, "quantity": "1", "form_token": token},
            )
        assert CartItem.objects.get().quantity == 1


# AC: AC-UC-005-026, AC-UC-005-027
# trace: FR-020, FR-022, FR-023, FR-024, FR-025, SCR-005, NFR-LG-02
@pytest.mark.django_db
class TestCartScreen:
    @pytest.fixture
    def setup(self, web_login, buyer, catalog):
        sku = catalog.sku(catalog.product("ノート"), price=1000, stock=5)
        cart_services.add_item(buyer, {"sku_id": sku.pk, "quantity": 2})
        return web_login(buyer), sku, CartItem.objects.get()

    def test_cart_page_with_amounts(self, setup):
        client, _sku, _item = setup
        text = _text(client.get("/cart"))
        assert "1,100円（税込）／1,000円（税抜）" in text
        for label in ("小計", "割引額", "割引後小計", "送料", "消費税額", "合計"):
            assert label in text
        assert "2,000円" in text and "2,750円" in text

    def test_empty_cart_message(self, web_login, buyer2):
        assert "カートに商品がありません。" in _text(web_login(buyer2).get("/cart"))

    def test_visitor_and_admin(self, client, web_login, admin_user):
        assert client.get("/cart").url == "/login?next=%2Fcart"
        response = web_login(admin_user).get("/cart")
        assert response.status_code == 403 and FORBIDDEN_TITLE in _text(response)

    def test_change_quantity_success_and_errors(self, setup):
        client, sku, item = setup
        ok = client.post(f"/cart/items/{item.pk}/quantity", {"quantity": "3"}, follow=True)
        assert "数量を変更しました。" in _text(ok)
        bad = client.post(f"/cart/items/{item.pk}/quantity", {"quantity": "0"})
        assert "数量は1以上の整数で入力してください。" in _text(bad) and 'value="0"' in _text(bad)
        over = client.post(f"/cart/items/{item.pk}/quantity", {"quantity": "11"})
        assert "同じ規格は1注文につき10個までです（現在のカート内数量：3個）。" in _text(over)
        short = client.post(f"/cart/items/{item.pk}/quantity", {"quantity": "6"})
        assert "在庫が不足しています（現在の在庫数量：5個）。" in _text(short)
        item.refresh_from_db()
        assert item.quantity == 3

    def test_remove_item(self, setup):
        client, _sku, item = setup
        response = client.post(f"/cart/items/{item.pk}/delete", follow=True)
        assert "カートから削除しました。" in _text(response)
        assert client.post(f"/cart/items/{item.pk}/delete").status_code == 404

    def test_apply_and_remove_coupon(self, setup, catalog):
        client, _sku, _item = setup
        catalog.coupon("SAVE10", "percent", 10, name="春の10%オフ")
        applied = client.post("/cart/coupon/apply", {"coupon_code": "save10"}, follow=True)
        assert "クーポンを適用しました。" in _text(applied)
        assert "SAVE10" in _text(applied) and "200円" in _text(applied)
        removed = client.post("/cart/coupon/remove", follow=True)
        assert "クーポンを解除しました。" in _text(removed)

    def test_coupon_errors(self, setup, catalog):
        client, _sku, _item = setup
        invalid = client.post("/cart/coupon/apply", {"coupon_code": "bad code!"})
        assert "クーポンコードは英字・数字・ハイフンの20文字以内で入力してください。" in _text(
            invalid
        )
        assert 'value="bad code!"' in _text(invalid)
        catalog.coupon("MIN3000", min_purchase=3000)
        below = client.post("/cart/coupon/apply", {"coupon_code": "MIN3000"})
        assert "最低購入金額：3,000円、現在の小計：2,000円" in _text(below)

    def test_coupon_not_applicable_reason_is_shown(self, setup, catalog, frozen):
        client, _sku, _item = setup
        catalog.coupon("SHORT", valid_to=BASE_TIME + timedelta(minutes=1))
        client.post("/cart/coupon/apply", {"coupon_code": "SHORT"})
        frozen.advance(minutes=2)
        assert "有効期間が終了しています" in _text(client.get("/cart"))

    @pytest.mark.parametrize(
        "path",
        [
            "/cart/coupon/remove",
            "/cart/coupon/apply",
            "/cart/items/1/delete",
            "/cart/items/1/quantity",
        ],
    )
    def test_double_submissions_redirect_back(self, setup, path):
        client = setup[0]
        token = formguard.issue()
        formguard.consume(token)
        response = client.post(path, {"form_token": token, "quantity": "1", "coupon_code": "X"})
        assert response.status_code == 302 and response.url == "/cart"


# AC: AC-UC-006-026, AC-UC-006-028
# trace: FR-030, SCR-006, SCR-007, NFR-US-04
@pytest.mark.django_db
class TestCheckoutScreen:
    @pytest.fixture
    def client_with_cart(self, web_login, buyer, catalog):
        sku = catalog.sku(price=1000, stock=5)
        cart_services.add_item(buyer, {"sku_id": sku.pk, "quantity": 1})
        return web_login(buyer), sku

    def test_form_is_prefilled_with_the_buyer_name(self, client_with_cart, buyer):
        text = _text(client_with_cart[0].get("/checkout"))
        assert f'value="{buyer.name}"' in text and "東京都" in text

    def test_empty_cart_redirects_to_cart(self, web_login, buyer2):
        response = web_login(buyer2).get("/checkout", follow=True)
        assert response.redirect_chain[-1][0] == "/cart"
        assert "カートに商品がありません。" in _text(response)

    def test_confirmation_shows_completion(self, client_with_cart):
        client = client_with_cart[0]
        response = client.post("/checkout", SHIPPING, follow=True)
        order = Order.objects.get()
        assert response.redirect_chain[-1][0] == f"/orders/{order.pk}/complete"
        text = _text(response)
        assert order.order_number in text and "1,650円" in text
        assert "カート（0点）" in text

    def test_input_errors_keep_values(self, client_with_cart):
        response = client_with_cart[0].post(
            "/checkout", {**SHIPPING, "postal_code": "12-34", "phone": ""}
        )
        text = _text(response)
        assert response.status_code == 200
        assert 'value="12-34"' in text
        assert "郵便番号は「1234567」または「123-4567」の形式で入力してください。" in text
        assert "電話番号を入力してください。" in text
        assert Order.objects.count() == 0

    def test_business_errors_are_shown_with_items(self, client_with_cart):
        client, sku = client_with_cart
        Sku.objects.filter(pk=sku.pk).update(stock_quantity=0)
        text = _text(client.post("/checkout", SHIPPING))
        assert (
            "在庫が不足している商品があります。" in text
            and f"SKU {sku.sku}：現在の在庫数量 0個" in text
        )
        Sku.objects.filter(pk=sku.pk).update(stock_quantity=5)
        Product.objects.filter(pk=sku.product_id).update(is_published=False)
        text = _text(client.post("/checkout", SHIPPING))
        assert "販売を終了した商品がカートに含まれています。" in text

    def test_coupon_error_message(self, client_with_cart, buyer, catalog):
        client = client_with_cart[0]
        coupon = catalog.coupon("C1")
        cart_services.apply_coupon(buyer, {"coupon_code": "C1"})
        coupon.valid_to = BASE_TIME - timedelta(seconds=1)
        coupon.save()
        assert "適用中のクーポンは利用できません" in _text(client.post("/checkout", SHIPPING))

    def test_cart_emptied_meanwhile_redirects_to_cart(self, client_with_cart):
        client = client_with_cart[0]
        CartItem.objects.all().delete()
        response = client.post("/checkout", SHIPPING)
        assert response.status_code == 302 and response.url == "/cart"

    def test_double_submission_creates_one_order(self, client_with_cart):
        client = client_with_cart[0]
        token = formguard.issue()
        client.post("/checkout", {**SHIPPING, "form_token": token})
        second = client.post("/checkout", {**SHIPPING, "form_token": token})
        assert second.url == "/checkout"
        assert Order.objects.count() == 1


# AC: AC-UC-007-002, AC-UC-007-005, AC-UC-008-013, AC-UC-009-003
# trace: FR-031,FR-032,FR-033,FR-034,SCR-007,SCR-008,SCR-009,SCR-010
@pytest.mark.django_db
class TestOrderScreens:
    @pytest.fixture
    def order(self, buyer, catalog, place_order):
        return place_order(buyer, [(catalog.sku(price=1000, stock=5), 1)])

    def test_payment_approve_and_decline(self, web_login, buyer, order):
        client = web_login(buyer)
        page = client.get(f"/orders/{order['order_id']}/payment")
        assert page.status_code == 200 and order["order_number"] in _text(page)
        declined = client.post(f"/orders/{order['order_id']}/payment", {"instruction": "decline"})
        assert (
            "決済が承認されませんでした。お支払いは完了していません。再度お支払いください。"
            in _text(declined)
        )
        paid = client.post(
            f"/orders/{order['order_id']}/payment", {"instruction": "approve"}, follow=True
        )
        assert paid.redirect_chain[-1][0] == f"/orders/{order['order_id']}"
        assert "支払が完了しました。" in _text(paid)
        assert Order.objects.get().status == OrderStatus.PAID

    def test_payment_page_for_non_created_order_redirects(self, web_login, buyer, order):
        Order.objects.filter(pk=order["order_id"]).update(status=OrderStatus.PAID)
        response = web_login(buyer).get(f"/orders/{order['order_id']}/payment", follow=True)
        assert "この注文は支払できません（現在の状態：支払済）。" in _text(response)

    def test_payment_post_for_paid_order_redirects(self, web_login, buyer, order):
        client = web_login(buyer)
        Order.objects.filter(pk=order["order_id"]).update(status=OrderStatus.SHIPPED)
        response = client.post(
            f"/orders/{order['order_id']}/payment", {"instruction": "approve"}, follow=True
        )
        assert "この注文は支払できません（現在の状態：出荷済）。" in _text(response)

    def test_payment_errors(self, web_login, buyer, order, settings):
        client = web_login(buyer)
        invalid = client.post(f"/orders/{order['order_id']}/payment", {"instruction": "maybe"})
        assert "模擬決済の結果を選択してください。" in _text(invalid)
        settings.MC_TEST_HOOKS_ENABLED = True
        testhooks.set_state(testhooks.PAYMENT_MOCK, {"mode": "unreachable"})
        failed = client.post(f"/orders/{order['order_id']}/payment", {"instruction": "approve"})
        assert "決済サービスとの通信でエラーが発生しました。" in _text(failed)
        assert PaymentRecord.objects.get().result == "error"

    def test_payment_double_submission(self, web_login, buyer, order):
        client = web_login(buyer)
        token = formguard.issue()
        client.post(
            f"/orders/{order['order_id']}/payment", {"instruction": "decline", "form_token": token}
        )
        client.post(
            f"/orders/{order['order_id']}/payment", {"instruction": "decline", "form_token": token}
        )
        assert PaymentRecord.objects.count() == 1

    def test_history_and_detail_formats(self, web_login, buyer, order):
        client = web_login(buyer)
        history = _text(client.get("/orders"))
        assert (
            order["order_number"] in history
            and "2027/04/10 10:00" in history
            and "注文受付" in history
        )
        detail = _text(client.get(f"/orders/{order['order_id']}"))
        assert "123-4567" in detail and "0312345678" in detail and "－" in detail
        assert "支払う" in detail and "キャンセルする" in detail
        complete = _text(client.get(f"/orders/{order['order_id']}/complete"))
        assert order["order_number"] in complete

    def test_history_errors_and_empty(self, web_login, buyer2):
        client = web_login(buyer2)
        assert "注文履歴はありません。" in _text(client.get("/orders"))
        assert "検索条件に誤りがあります。" in _text(client.get("/orders", {"page": "x"}))

    def test_other_buyers_order_is_not_found(self, web_login, buyer2, order):
        response = web_login(buyer2).get(f"/orders/{order['order_id']}")
        assert response.status_code == 404 and NOT_FOUND_TITLE in _text(response)

    def test_cancel_created_and_paid(self, web_login, buyer, order, catalog, place_order):
        client = web_login(buyer)
        response = client.post(f"/orders/{order['order_id']}/cancel", follow=True)
        assert "注文をキャンセルしました。" in _text(response)
        paid = place_order(buyer, [(catalog.sku(), 1)])
        Order.objects.filter(pk=paid["order_id"]).update(status=OrderStatus.PAID)
        response = client.post(f"/orders/{paid['order_id']}/cancel", follow=True)
        assert "注文をキャンセルしました。返金は当社が5営業日以内に行います。" in _text(response)

    def test_cancel_not_allowed(self, web_login, buyer, order):
        Order.objects.filter(pk=order["order_id"]).update(status=OrderStatus.SHIPPED)
        response = web_login(buyer).post(f"/orders/{order['order_id']}/cancel", follow=True)
        assert "この注文はキャンセルできません（現在の状態：出荷済）。" in _text(response)

    def test_cancel_double_submission(self, web_login, buyer, order):
        client = web_login(buyer)
        token = formguard.issue()
        formguard.consume(token)
        response = client.post(f"/orders/{order['order_id']}/cancel", {"form_token": token})
        assert response.url == f"/orders/{order['order_id']}"
        assert Order.objects.get().status == OrderStatus.CREATED

    def test_admin_cannot_use_buyer_order_screens(self, web_login, admin_user, order):
        client = web_login(admin_user)
        for path in (
            "/orders",
            f"/orders/{order['order_id']}",
            f"/orders/{order['order_id']}/payment",
        ):
            assert client.get(path).status_code == 403
