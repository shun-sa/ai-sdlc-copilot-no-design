# trace: FR-030, FR-031, FR-034, FR-023, FR-043, FR-044, FR-045
# trace: NFR-US-09, NFR-US-10, NFR-SC-05, NFR-SC-19, SCR-006, SCR-007
"""Integration cases IT-059〜IT-063 driven through a real browser
(installed Microsoft Edge via Playwright).

Confirmation dialogs (MSG-01 / NFR-US-09), repeated clicks while
processing (CMN-22 / NFR-US-10), script execution in every screen
(NFR-SC-05) and script access to the login state cookie (NFR-SC-19).
"""

from __future__ import annotations

import os
import re

import pytest

from tests.integration._helpers import (
    BASE_TIME,
    PASSWORD,
    Http,
    add_to_cart,
    api_login,
    make_user,
    order_with,
    stock_of,
)

pytestmark = pytest.mark.django_db(transaction=True)
os.environ.setdefault(
    "DJANGO_ALLOW_ASYNC_UNSAFE", "true"
)  # Playwright's sync API runs an event loop in this thread


# trace: NFR-US-09
class Dialogs:
    """Records every dialog and answers it with the current decision
    (accept / dismiss)."""

    def __init__(self, page):
        self.messages: list[str] = []
        self.accept = True
        page.on("dialog", self._handle)

    def _handle(self, dialog):
        self.messages.append(dialog.message)
        if self.accept:
            dialog.accept()
        else:
            dialog.dismiss()


# trace: NFR-US-09
def _open(edge_browser, base, email):
    context = edge_browser.new_context(base_url=base)
    page = context.new_page()
    page.set_default_timeout(20000)
    dialogs = Dialogs(page)
    page.goto("/login")
    page.fill("#email", email)
    page.fill("#password", PASSWORD)
    with page.expect_navigation():
        page.click('form[action="/login"] button[type=submit]')
    return context, page, dialogs


# trace: FR-030, NFR-US-09, SCR-006, SCR-007
def test_it_059_checkout_confirmation_dialog(base, hooks, catalog, edge_browser):
    from orders.models import Order

    hooks.clock(BASE_TIME)
    make_user("browser.checkout@example.com")
    sku = catalog.sku(catalog.product("確認テスト商品"), price=1000, stock=5)
    api = api_login(base, "browser.checkout@example.com")
    add_to_cart(api, sku, 2)
    context, page, dialogs = _open(edge_browser, base, "browser.checkout@example.com")
    try:
        page.goto("/checkout")
        values = {
            "#recipient_name": "確認 太郎",
            "#postal_code": "123-4567",
            "#address1": "千代田区1-1",
            "#address2": "テストビル",
            "#phone": "03-1234-5678",
        }
        for selector, value in values.items():
            page.fill(selector, value)
        page.select_option("#prefecture_code", "13")
        dialogs.accept = False
        page.click('button:has-text("注文を確定する")')
        page.wait_for_timeout(1000)
        assert (
            dialogs.messages and "2,750" in dialogs.messages[-1]
        )  # 2,000 + 500 shipping + 250 tax
        assert Order.objects.count() == 0 and stock_of(sku) == 5
        assert page.url.endswith("/checkout")
        for selector, value in values.items():
            assert page.input_value(selector) == value
        dialogs.accept = True
        with page.expect_navigation():
            page.click('button:has-text("注文を確定する")')
        order = Order.objects.get()
        assert re.search(rf"/orders/{order.pk}/complete$", page.url)
        body = page.inner_text("main")
        assert order.order_number in body and "2,750" in body
        add_to_cart(api, sku, 1)
        page.goto("/checkout")
        page.fill("#recipient_name", "入力 保持")
        page.fill("#postal_code", "12-34")
        page.fill("#address1", "住所")
        page.fill("#phone", "1")
        page.select_option("#prefecture_code", "13")
        with page.expect_navigation():
            page.click('button:has-text("注文を確定する")')
        text = page.inner_text("main")
        assert "郵便番号：" in text and "電話番号：" in text
        assert (
            page.input_value("#postal_code") == "12-34"
            and page.input_value("#recipient_name") == "入力 保持"
        )
        assert Order.objects.count() == 1
    finally:
        context.close()


# trace: NFR-US-10, FR-030, FR-031
def test_it_060_repeated_clicks_create_one_order_and_one_payment(
    base, hooks, catalog, edge_browser
):
    from orders.models import Order, PaymentRecord

    hooks.clock(BASE_TIME)
    make_user("browser.double@example.com")
    sku = catalog.sku(price=1000, stock=5)
    api = api_login(base, "browser.double@example.com")
    add_to_cart(api, sku, 1)
    context, page, dialogs = _open(edge_browser, base, "browser.double@example.com")
    try:
        page.goto("/checkout")
        for selector, value in (
            ("#recipient_name", "連打 太郎"),
            ("#postal_code", "1234567"),
            ("#address1", "住所1"),
            ("#phone", "0312345678"),
        ):
            page.fill(selector, value)
        page.select_option("#prefecture_code", "13")
        with page.expect_navigation():
            page.evaluate("""() => {
                const b = [...document.querySelectorAll('button')]
                    .find(x => x.textContent.includes('注文を確定する'));
                b.click(); b.click(); b.click(); }""")
        page.wait_for_timeout(1500)
        assert Order.objects.count() == 1
        order = Order.objects.get()
        hooks.payment("normal", 2)
        page.goto(f"/orders/{order.pk}/payment")
        with page.expect_navigation(timeout=30000):
            page.evaluate("""() => {
                const b = [...document.querySelectorAll('button')]
                    .find(x => x.textContent.includes('支払う'));
                b.click(); b.click(); b.click(); }""")
        page.wait_for_timeout(3000)
        assert PaymentRecord.objects.filter(order=order).count() == 1
        assert PaymentRecord.objects.get(order=order).result == "approved"
        assert re.search(
            rf"/orders/{order.pk}$", page.url
        ) and "支払が完了しました" in page.inner_text("main")
    finally:
        context.close()
    # the server also ignores a second submission of the same rendered
    # form (form token): an add-to-cart form posted twice adds the
    # quantity only once although a second add would otherwise be
    # accepted.
    from cart.models import CartItem

    hooks.payment("normal", 0)
    client = Http(base)
    client.submit(
        "/login", "/login", {"email": "browser.double@example.com", "password": PASSWORD}
    )
    detail = f"/products/{sku.product_id}"
    fields = client.form_fields(client.get(detail).text, f"/products/{sku.product_id}/add-to-cart")
    fields.update({"sku_id": str(sku.pk), "quantity": "1"})
    first = client.post(f"/products/{sku.product_id}/add-to-cart", form=fields)
    second = client.post(f"/products/{sku.product_id}/add-to-cart", form=fields)
    assert first.status == 302 and second.status == 302
    assert CartItem.objects.get(cart__status="active", sku=sku).quantity == 1
    assert Order.objects.count() == 1


# trace: FR-034, FR-023, NFR-US-09
def test_it_061_cancel_and_delete_confirmation(base, hooks, catalog, edge_browser):
    from cart.models import CartItem
    from orders.models import Order

    hooks.clock(BASE_TIME)
    make_user("browser.cancel@example.com")
    sku = catalog.sku(catalog.product("削除対象"), price=500, stock=10, spec="赤")
    api = api_login(base, "browser.cancel@example.com")
    oid = order_with(api, [(sku, 3)])["order_id"]
    add_to_cart(api, sku, 1)
    context, page, dialogs = _open(edge_browser, base, "browser.cancel@example.com")
    try:
        page.goto(f"/orders/{oid}")
        dialogs.accept = False
        page.click('button:has-text("キャンセルする")')
        page.wait_for_timeout(1000)
        # FR-021 step 9 / CMN-38: adding to the cart does not change the
        # stock; only the order of 3 reduced it.
        assert (
            dialogs.messages
            and Order.objects.get(pk=oid).status == "created"
            and stock_of(sku) == 7
        )
        dialogs.accept = True
        with page.expect_navigation():
            page.click('button:has-text("キャンセルする")')
        assert Order.objects.get(pk=oid).status == "cancelled" and stock_of(sku) == 10
        page.goto("/cart")
        dialogs.accept = False
        page.click('button:has-text("削除")')
        page.wait_for_timeout(1000)
        assert CartItem.objects.filter(cart__status="active").count() == 1
        dialogs.accept = True
        with page.expect_navigation():
            page.click('button:has-text("削除")')
        assert CartItem.objects.filter(cart__status="active").count() == 0
        assert len(dialogs.messages) == 4
    finally:
        context.close()


# trace: FR-043, FR-044, FR-045, NFR-US-09
def test_it_062_admin_confirmation_dialogs(base, hooks, catalog, edge_browser):
    from orders.models import Order

    hooks.clock(BASE_TIME)
    make_user("browser.buyer@example.com")
    make_user("browser.admin@example.com", role="admin", name="管理 一子")
    sku = catalog.sku(stock=10)
    api = api_login(base, "browser.buyer@example.com")
    first = order_with(api, [(sku, 1)])["order_id"]
    second = order_with(api, [(sku, 1)])["order_id"]
    for oid in (first, second):
        assert api.post(f"/api/orders/{oid}/payment", json={}).status == 200
    context, page, dialogs = _open(edge_browser, base, "browser.admin@example.com")
    try:
        for oid, button, before, after in (
            (first, "出荷登録", "paid", "shipped"),
            (first, "配達完了登録", "shipped", "delivered"),
            (second, "キャンセル", "paid", "cancelled"),
        ):
            page.goto(f"/admin/orders/{oid}")
            dialogs.accept = False
            page.click(f'main button:text-is("{button}")')
            page.wait_for_timeout(800)
            assert Order.objects.get(pk=oid).status == before, button
            dialogs.accept = True
            with page.expect_navigation():
                page.click(f'main button:text-is("{button}")')
            assert Order.objects.get(pk=oid).status == after, button
        assert len(dialogs.messages) == 6
    finally:
        context.close()


# trace: NFR-SC-05, NFR-SC-19
def test_it_063_no_script_execution_and_httponly_session(base, hooks, catalog, edge_browser):
    from catalog.models import Category

    hooks.clock(BASE_TIME)
    make_user("xss.buyer@example.com", name="<script>window.__xss=1</script>")
    make_user("xss.admin@example.com", role="admin", name="管理 一子")
    category = Category.objects.create(
        code="xss", name="<img src=x onerror=window.__xss=6>", depth=1
    )
    product = catalog.product(
        '<img src=x onerror="window.__xss=2">',
        description="<script>window.__xss=3</script>",
        categories=[category],
    )
    sku = catalog.sku(product, spec='"><svg onload=window.__xss=4>', price=1000, stock=10)
    catalog.coupon("XSS", name="<script>alert(5)</script>")
    api = api_login(base, "xss.buyer@example.com")
    shipping = {
        "recipient_name": "<script>window.__xss=7</script>",
        "postal_code": "1234567",
        "prefecture_code": "13",
        "address1": "<img src=x onerror=window.__xss=8>",
        "address2": "javascript:window.__xss=9",
        "phone": "0312345678",
    }
    oid = order_with(api, [(sku, 1)], shipping)["order_id"]
    add_to_cart(api, sku, 1)
    assert api.post("/api/cart/coupon", json={"coupon_code": "XSS"}).status == 200
    payload = "<script>window.__xss=10</script>"
    buyer_pages = [
        "/",
        f"/?keyword={payload}",
        f"/?category_id={category.pk}",
        f"/products/{product.pk}",
        "/cart",
        "/checkout",
        f"/orders/{oid}/complete",
        f"/orders/{oid}/payment",
        "/orders",
        f"/orders/{oid}",
    ]
    admin_pages = [
        "/admin/skus",
        f"/admin/skus?product_name={payload}",
        "/admin/orders",
        f"/admin/orders?buyer_email={payload}",
        f"/admin/orders/{oid}",
        f"/products/{product.pk}",
    ]
    for email, pages in (
        ("xss.buyer@example.com", buyer_pages),
        ("xss.admin@example.com", admin_pages),
    ):
        context, page, dialogs = _open(edge_browser, base, email)
        try:
            for path in pages:
                page.goto(path)
                page.wait_for_load_state("load")
                page.wait_for_timeout(200)
                assert page.evaluate("() => window.__xss === undefined"), path
                assert dialogs.messages == [], (path, dialogs.messages)
            cookie_text = page.evaluate("() => document.cookie")
            assert "sessionid" not in cookie_text
            session = [c for c in context.cookies() if c["name"] == "sessionid"]
            assert session and session[0]["httpOnly"] is True
        finally:
            context.close()
    context = edge_browser.new_context(base_url=base)
    page = context.new_page()
    dialogs = Dialogs(page)
    try:
        page.goto("/signup")
        # a well-formed e-mail and no password: the browser submits and
        # the server re-displays the input error.
        page.fill("#email", "xss.signup@example.com")
        page.fill("#name", payload)
        with page.expect_navigation():
            page.click('form[action="/signup"] button[type=submit]')
        assert page.input_value("#name") == payload and "パスワード：" in page.inner_text("main")
        assert page.evaluate("() => window.__xss === undefined") and dialogs.messages == []
        page.goto(f"/products/{product.pk}")
        assert "<img src=x onerror=" in page.inner_text("main")
    finally:
        context.close()
