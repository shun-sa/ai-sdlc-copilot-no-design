# trace: NFR-US-01, NFR-US-02, NFR-US-03, NFR-US-04, NFR-US-05, NFR-US-06, NFR-US-07, NFR-US-08, NFR-US-09
# trace: NFR-US-10, NFR-LG-08, FR-001, FR-002, FR-021, FR-022, FR-023, FR-024, FR-025, FR-030, FR-031, FR-034
# trace: FR-041, FR-043, FR-044, FR-045, SCR-001, SCR-002, SCR-003, SCR-004, SCR-005, SCR-006, SCR-007, SCR-008
# trace: SCR-009, SCR-010, SCR-101, SCR-102, SCR-103, SCR-901
"""Compatibility / usability tests in real browsers: Microsoft Edge and Google Chrome (the PC browsers installed
on this Windows 11 machine, driven by Playwright) against a real server thread (live_server) on the disposable
test database.

Browsers run headless with classic (space-taking) scrollbars, i.e. ``--hide-scrollbars`` is not applied, so the
layout matches a desktop window of the given size.
"""

import platform
import re
import sys
import time
from contextlib import contextmanager

import pytest

from cart.models import CartItem
from orders.models import Order, PaymentRecord
from orders.payment_gateway import MockPaymentGateway
from tests.integration._helpers import ADMIN_EMAIL, BUYER_A, BUYER_B, PASSWORD, SHIPPING, Http

pytestmark = pytest.mark.django_db(transaction=True)

CHANNELS = ("msedge", "chrome")
# Screen names of ui_report_requirements.md 4章 (UI-43: page title = screen name + system name).
SCREEN_TITLES = {
    "SCR-001": "商品一覧", "SCR-002": "商品詳細", "SCR-003": "会員登録", "SCR-004": "ログイン", "SCR-005": "カート",
    "SCR-006": "注文手続き（配送先入力・確認）", "SCR-007": "注文完了", "SCR-008": "支払（模擬決済）",
    "SCR-009": "注文履歴一覧", "SCR-010": "注文詳細", "SCR-101": "在庫単位一覧（管理）",
    "SCR-102": "注文一覧（管理）", "SCR-103": "注文詳細（管理）", "SCR-901": "エラー",
}


# trace: NFR-US-05
def title_ok(screen, title):
    """The title carries the screen name (a trailing explanatory parenthesis of the name may be omitted) and the
    system name."""
    name = SCREEN_TITLES[screen]
    base = re.sub(r"（[^（）]*）$", "", name) if screen == "SCR-006" else name
    return title in (f"{name}｜MiniCommerce", f"{base}｜MiniCommerce")


# trace: NFR-US-01, NFR-US-06
@contextmanager
def browser(channel):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(channel=channel, headless=True,
                                              ignore_default_args=["--hide-scrollbars"])
        try:
            yield instance
        finally:
            instance.close()


# trace: NFR-US-01
def new_page(instance, accept_dialogs=True):
    page = instance.new_page(viewport={"width": 1280, "height": 720}, locale="ja-JP")
    page.set_default_timeout(15000)
    page.dialogs = []

    def on_dialog(dialog):
        page.dialogs.append(dialog.message)
        if page.accept_dialogs:
            dialog.accept()
        else:
            dialog.dismiss()

    page.accept_dialogs = accept_dialogs
    page.on("dialog", on_dialog)
    return page


# trace: FR-002, SCR-004
def login(page, base, email, password=PASSWORD):
    page.goto(base + "/login/")
    page.fill("#email", email)
    page.fill("#password", password)
    page.click("main button[type=submit]")
    page.wait_for_load_state()


# trace: FR-001, FR-021, FR-030
def _buyer_order(base, world, lines=(("PAN-IT-24", 1),), email=BUYER_A):
    http = Http(base)
    http.login_api(email)
    for sku, quantity in lines:
        assert http.post("/api/cart/items", json_body={"stock_unit_id": world.units[sku].pk,
                                                       "quantity": quantity}).status == 200
    result = http.post("/api/orders", json_body=SHIPPING)
    assert result.status == 201, result.text
    return result.json(), http


# trace: NFR-US-01, NFR-US-02, NFR-US-05
def _screen_urls(base, world):
    """One URL per screen (SCR-001..010, SCR-101..103, SCR-901) with the role that can display it."""
    order, http = _buyer_order(base, world)
    paid, _ = _buyer_order(base, world, (("MUG-IT-BL", 1),))
    http.post(f"/api/orders/{paid['order_id']}/payment", json_body={"mock_instruction": "approve"})
    http.post("/api/cart/items", json_body={"stock_unit_id": world.units["SPOON-IT-01"].pk, "quantity": 2})
    product = world.products["P-MUG"].pk
    return {
        "SCR-001": ("anon", "/"), "SCR-002": ("anon", f"/products/{product}/"), "SCR-003": ("anon", "/signup/"),
        "SCR-004": ("anon", "/login/"), "SCR-005": ("buyer", "/cart/"), "SCR-006": ("buyer", "/checkout/"),
        "SCR-007": ("buyer", f"/orders/{order['order_id']}/complete/"),
        "SCR-008": ("buyer", f"/orders/{order['order_id']}/payment/"), "SCR-009": ("buyer", "/orders/"),
        "SCR-010": ("buyer", f"/orders/{paid['order_id']}/"), "SCR-101": ("admin", "/backoffice/stock-units/"),
        "SCR-102": ("admin", "/backoffice/orders/"), "SCR-103": ("admin", f"/backoffice/orders/{paid['order_id']}/"),
        "SCR-901": ("anon", "/products/999999/"),
    }


# trace: NFR-US-01, NFR-US-02, NFR-US-05
def _pages_by_role(instance, base):
    pages = {"anon": new_page(instance), "buyer": new_page(instance), "admin": new_page(instance)}
    login(pages["buyer"], base, BUYER_A)
    login(pages["admin"], base, ADMIN_EMAIL)
    return pages


#trace:NFR-US-01,FR-001,FR-002,FR-021,FR-022,FR-023,FR-024,FR-025,FR-030,FR-031,FR-034,FR-041,FR-043,FR-044,FR-045
def _full_operation_flow(page_factory, base, world, tag):
    """Every operation of every screen: search / sort / category, register, login, add, change, delete, coupon
    apply / remove, checkout, pay, history, cancel, logout; administrator search, ship, deliver, cancel."""
    page = page_factory()
    page.goto(base + "/")
    page.fill("#header-keyword", "結合")
    page.click("header button[type=submit]")
    assert "キーワード：結合" in page.content()
    page.click("nav >> text=食器")
    assert "食器（選択中）" in page.content()
    page.select_option("#sort", "price_asc")
    page.click("main form >> button[type=submit]")
    assert "sort=price_asc" in page.url
    page.goto(base + "/signup/")
    email = f"browser-{tag}@example.com"
    page.fill("#email", email)
    page.fill("#password", "Browser2027pw")
    page.fill("#password_confirmation", "Browser2027pw")
    page.fill("#name", f"画面 {tag}")
    page.click("main button[type=submit]")
    assert "会員登録が完了" in page.content()
    login(page, base, email, "Browser2027pw")
    assert f"画面 {tag}さん" in page.content()
    for sku, product, quantity in (("PAN-IT-24", "P-PAN", "2"), ("MUG-IT-BL", "P-MUG", "1")):
        page.goto(base + f"/products/{world.products[product].pk}/")
        page.select_option("#stock_unit_id", str(world.units[sku].pk))
        page.fill("#quantity", quantity)
        page.click("main button[type=submit]")
        assert "カートに追加しました" in page.content()
    page.click("header >> text=カート")
    items = {i.stock_unit.sku: i for i in CartItem.objects.filter(cart__buyer__email=email)}
    page.fill(f"#qty-{items['PAN-IT-24'].pk}", "3")
    page.click(f"form[action='/cart/items/{items['PAN-IT-24'].pk}/quantity/'] button")
    assert "数量を変更しました" in page.content()
    page.click(f"form[action='/cart/items/{items['MUG-IT-BL'].pk}/delete/'] button")
    page.wait_for_load_state()
    assert "カートから削除しました" in page.content()
    page.fill("#coupon_code", "pct10")
    page.click("text=適用する")
    assert "クーポンを適用しました" in page.content()
    page.click("text=解除する")
    assert "クーポンを解除しました" in page.content()
    page.click("text=注文手続きへ進む")
    for field in ("recipient_name", "postal_code", "address1", "address2", "phone_number"):
        page.fill(f"#{field}", SHIPPING[field])
    page.select_option("#prefecture_code", SHIPPING["prefecture_code"])
    page.click("main form >> button[type=submit]")
    page.wait_for_url(re.compile(r".*/orders/\d+/complete/"))
    page.click("text=支払へ進む")
    page.check("input[value=approve]")
    page.click("main form >> button[type=submit]")
    page.wait_for_url(re.compile(r".*/orders/\d+/$"))
    assert "支払が完了しました" in page.content()
    order = Order.objects.filter(buyer__email=email).latest("id")
    assert order.status == "paid" and order.items.get().quantity == 3
    page.click("header >> text=注文履歴")
    assert order.order_number in page.content()
    second = Http(base)
    second.login_api(email, "Browser2027pw")
    second.post("/api/cart/items", json_body={"stock_unit_id": world.units["SPOON-IT-01"].pk, "quantity": 1})
    cancel_target = second.post("/api/orders", json_body=SHIPPING).json()
    page.goto(base + f"/orders/{cancel_target['order_id']}/")
    page.click("text=キャンセルする")
    page.wait_for_load_state()
    assert Order.objects.get(pk=cancel_target["order_id"]).status == "cancelled"
    page.click("header >> text=ログアウト")
    assert "ログアウトしました。" in page.content()

    admin = page_factory()
    login(admin, base, ADMIN_EMAIL)
    admin.fill("#buyer_email", email)
    admin.click("main form >> button[type=submit]")
    admin.click(f"text={order.order_number}")
    admin.fill("#tracking_number", f"TRK-{tag}")
    admin.click("button:has-text('出荷登録')")
    admin.wait_for_load_state()
    assert "出荷登録しました" in admin.content()
    admin.click("button:has-text('配達完了登録')")
    admin.wait_for_load_state()
    assert "配達完了を登録しました" in admin.content()
    other, _ = _buyer_order(base, world, (("SPOON-IT-01", 1),), email=BUYER_B)
    admin.goto(base + f"/backoffice/orders/{other['order_id']}/")
    admin.click("main form button:has-text('キャンセル')")
    admin.wait_for_load_state()
    assert "注文をキャンセルしました" in admin.content()
    admin.click("header >> text=在庫単位一覧")
    admin.fill("#sku", "pan")
    admin.click("main form >> button[type=submit]")
    assert "PAN-IT-24" in admin.content()
    order.refresh_from_db()
    assert order.status == "delivered" and Order.objects.get(pk=other["order_id"]).status == "cancelled"


# trace: NFR-US-01, SCR-001, SCR-901
def test_all_screens_and_operations_work_in_edge_and_chrome(live_world, live_server):
    """NFR-US-01: in Microsoft Edge and Google Chrome (latest installed stable versions) every screen SCR-001..010,
    SCR-101..103 and SCR-901 is displayed and every operation (search, register, login, cart, coupon, checkout,
    pay, history, cancel, logout, administrator search / ship / deliver / cancel) completes."""
    base = live_server.url
    urls = _screen_urls(base, live_world)
    for channel in CHANNELS:
        with browser(channel) as instance:
            pages = _pages_by_role(instance, base)
            for screen, (role, path) in urls.items():
                response = pages[role].goto(base + path)
                title = pages[role].title()
                assert title_ok(screen, title), (channel, screen, title)
                if screen == "SCR-901":
                    assert response.status == 404 and "お探しのページ・データが見つかりません" in pages[role].content()
                else:
                    assert response.status == 200, (channel, screen)
            _full_operation_flow(lambda instance=instance: new_page(instance), base, live_world, channel)


# trace: NFR-US-02, SCR-001, SCR-901
def test_no_horizontal_scrollbar_at_1280_by_720(live_world, live_server):
    """NFR-US-02 / UI-03: with a 1280 x 720 display area (100 %, classic scrollbars) in both browsers no screen shows a
    horizontal scrollbar and nothing is cut off at the right edge."""
    base = live_server.url
    urls = _screen_urls(base, live_world)
    overflow = []
    for channel in CHANNELS:
        with browser(channel) as instance:
            pages = _pages_by_role(instance, base)
            for screen, (role, path) in urls.items():
                page = pages[role]
                page.goto(base + path)
                widths = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth,"
                                       " window.innerWidth]")
                if widths[0] > widths[1]:
                    overflow.append((channel, screen, widths))
    assert overflow == []


# trace: NFR-US-03, FR-001, FR-030, SCR-003, SCR-010, SCR-103
def test_jis_level_3_and_4_kanji_are_registered_and_displayed_unchanged(live_world, live_server):
    """NFR-US-03: a name and shipping items typed with JIS level 3/4 kanji in the browser are registered and shown
    with exactly the same characters on the buyer and administrator screens."""
    base = live_server.url
    name, recipient, address = "𠮷野 髙橋", "𩸽田 﨑子", "𠀋区𡈽町1-2"
    with browser("chrome") as instance:
        page = new_page(instance)
        page.goto(base + "/signup/")
        page.fill("#email", "kanji-browser@example.com")
        page.fill("#password", "Kanji2027pw")
        page.fill("#password_confirmation", "Kanji2027pw")
        page.fill("#name", name)
        page.click("main button[type=submit]")
        login(page, base, "kanji-browser@example.com", "Kanji2027pw")
        assert f"{name}さん" in page.content()
        page.goto(base + f"/products/{live_world.products['P-PAN'].pk}/")
        page.fill("#quantity", "1")
        page.click("main button[type=submit]")
        page.goto(base + "/checkout/")
        page.fill("#recipient_name", recipient)
        page.fill("#postal_code", "1000001")
        page.select_option("#prefecture_code", "13")
        page.fill("#address1", address)
        page.fill("#phone_number", "0312345678")
        page.click("main form >> button[type=submit]")
        page.wait_for_url(re.compile(r".*/complete/"))
        order = Order.objects.get(buyer__email="kanji-browser@example.com")
        assert order.shipping_address.recipient_name == recipient and order.buyer.name == name
        page.goto(base + f"/orders/{order.pk}/")
        assert recipient in page.content() and address in page.content()
        admin = new_page(instance)
        login(admin, base, ADMIN_EMAIL)
        admin.goto(base + f"/backoffice/orders/{order.pk}/")
        assert name in admin.content() and recipient in admin.content() and address in admin.content()


# trace: NFR-US-04, FR-001, FR-030, SCR-003, SCR-006
def test_multiple_input_errors_are_identified_per_item_in_one_display(live_world, live_server):
    """NFR-US-04 / UI-29: sending SCR-003 and SCR-006 with several wrong items shows one reason next to each wrong item
    (identifiable by item name), all of them at once, and keeps the entered values except passwords."""
    base = live_server.url
    with browser("msedge") as instance:
        page = new_page(instance)
        page.goto(base + "/signup/")
        page.fill("#email", "wrong-address")
        page.fill("#password", "short")
        page.fill("#password_confirmation", "other")
        page.fill("#name", "保持 されるか")
        page.click("main button[type=submit]")
        errors = page.locator(".field-error").all_inner_texts()
        assert page.input_value("#email") == "wrong-address" and page.input_value("#name") == "保持 されるか"
        assert page.input_value("#password") == ""
        labels = {text.split("：")[0] for text in errors}
        assert labels == {"メールアドレス", "パスワード", "パスワード（確認）"}
        login(page, base, BUYER_A)
        page.goto(base + f"/products/{live_world.products['P-PAN'].pk}/")
        page.fill("#quantity", "1")
        page.click("main button[type=submit]")
        page.goto(base + "/checkout/")
        page.fill("#recipient_name", "")
        page.fill("#postal_code", "12-34")
        page.fill("#address1", "")
        page.fill("#phone_number", "abc")
        page.click("main form >> button[type=submit]")
        texts = page.locator(".field-error").all_inner_texts()
        assert {text.split("：")[0] for text in texts} == {"受取人氏名", "郵便番号", "都道府県", "住所1", "電話番号"}
        assert page.input_value("#postal_code") == "12-34" and page.input_value("#phone_number") == "abc"
        assert Order.objects.count() == 0


# trace: NFR-US-05
def _level_a_checklist(page):
    """JIS X 8341-3:2016 level A checks that can be judged on the rendered page."""
    return page.evaluate("""() => {
      const problems = [];
      if (!document.documentElement.lang) problems.push('1.3.1/3.1.1 lang');
      if (!document.title.includes('｜MiniCommerce')) problems.push('2.4.2 title');
      if (!document.querySelector('h1')) problems.push('1.3.1 heading');
      document.querySelectorAll('input:not([type=hidden]), select, textarea').forEach(el => {
        const labelled = (el.id && document.querySelector(`label[for="${el.id}"]`)) || el.closest('label')
          || el.getAttribute('aria-label') || el.closest('fieldset')?.querySelector('legend');
        if (!labelled) problems.push('1.3.1/3.3.2 label ' + (el.name || el.id));
      });
      document.querySelectorAll('img').forEach(img => { if (!img.hasAttribute('alt')) problems.push('1.1.1 alt'); });
      document.querySelectorAll('a').forEach(a => { if (!a.textContent.trim()) problems.push('2.4.4 link text'); });
      document.querySelectorAll('button').forEach(b => {
        if (!b.textContent.trim()) problems.push('4.1.2 button name');
      });
      const ids = [...document.querySelectorAll('[id]')].map(e => e.id);
      if (new Set(ids).size !== ids.length) problems.push('4.1.1 duplicate id');
      return problems;
    }""")


# trace: NFR-US-05, NFR-US-07
def _keyboard_reachable(page):
    """2.1.1 / 2.1.2: every enabled control can be reached by Tab and focus does not get trapped. A radio button group
    is one Tab stop (the arrow keys move within the group), so it is counted once."""
    controls = page.evaluate("""() => {
      const items = [...document.querySelectorAll('a[href], button, input:not([type=hidden]), select, textarea')]
        .filter(e => !e.disabled && e.offsetParent !== null);
      const radios = new Set(items.filter(e => e.type === 'radio').map(e => e.name));
      return items.filter(e => e.type !== 'radio').length + radios.size;
    }""")
    page.evaluate("document.activeElement && document.activeElement.blur()")
    seen = set()
    # Composite controls (e.g. date inputs with year / month / day fields) take several Tab presses.
    for _ in range(controls * 4 + 10):
        page.keyboard.press("Tab")
        seen.add(page.evaluate("""() => { const e = document.activeElement; return e ? e.outerHTML.slice(0, 120)
          + '@' + [...document.querySelectorAll('*')].indexOf(e) : ''; }"""))
    return controls, len([item for item in seen if item and not item.startswith("<body")])


# trace: NFR-US-05, SCR-001, SCR-901
def test_all_screens_pass_the_level_a_checklist(live_world, live_server):
    """NFR-US-05: every screen meets the JIS X 8341-3:2016 level A criteria checked on the page (language, page
    title with screen name, headings, labels for every input, alternative text, link / button names, unique ids,
    required items identified by text, keyboard reachability without trap) - Chrome."""
    base = live_server.url
    urls = _screen_urls(base, live_world)
    problems = []
    with browser("chrome") as instance:
        pages = _pages_by_role(instance, base)
        for screen, (role, path) in urls.items():
            page = pages[role]
            page.goto(base + path)
            problems += [(screen, p) for p in _level_a_checklist(page)]
            if not title_ok(screen, page.title()):
                problems.append((screen, "2.4.2 title " + page.title()))
            if screen in ("SCR-002", "SCR-003", "SCR-004", "SCR-005", "SCR-006", "SCR-008"):
                if "必須" not in page.content():
                    problems.append((screen, "3.3.2 required items not identified by text"))
            controls, reached = _keyboard_reachable(page)
            if reached < controls:
                problems.append((screen, f"2.1.1 keyboard reached {reached}/{controls}"))
    assert problems == []


# trace: NFR-US-06, NFR-US-01
def test_windows_11_pc_with_both_browsers(live_world, live_server):
    """NFR-US-06: the check of NFR-US-01 runs on a Windows 11 PC (build 22000 or later); both browsers report a
    Windows desktop user agent and display every screen."""
    assert sys.platform == "win32" and platform.system() == "Windows"
    assert int(platform.version().split(".")[2]) >= 22000
    base = live_server.url
    urls = _screen_urls(base, live_world)
    for channel in CHANNELS:
        with browser(channel) as instance:
            pages = _pages_by_role(instance, base)
            assert "Windows NT 10.0" in pages["anon"].evaluate("navigator.userAgent")
            for screen, (role, path) in urls.items():
                response = pages[role].goto(base + path)
                assert response.status == (404 if screen == "SCR-901" else 200), (channel, screen)


# trace: NFR-US-07
def _tab_to(page, selector, limit=120):
    page.evaluate("document.activeElement && document.activeElement.blur()")
    for _ in range(limit):
        page.keyboard.press("Tab")
        if page.evaluate("(s) => document.activeElement && document.activeElement.matches(s)", selector):
            return
    raise AssertionError("keyboard focus never reached " + selector)


# trace: NFR-US-07
def _type_into(page, selector, text):
    _tab_to(page, selector)
    page.keyboard.type(text)


# trace: NFR-US-07
def _press(page, key):
    """Press a key that submits a form or follows a link and wait until the next document has loaded."""
    with page.expect_navigation():
        page.keyboard.press(key)
    page.wait_for_load_state()


# trace: NFR-US-07, FR-001, FR-002, FR-021, FR-030, FR-031, FR-043
def test_keyboard_only_from_registration_to_payment_and_to_shipment(live_world, live_server):
    """NFR-US-07: with the keyboard only (Tab, Enter, Space, arrow keys) a visitor registers, logs in, searches,
    puts a product into the cart, confirms the order and pays; an administrator logs in and registers the
    shipment."""
    base = live_server.url
    with browser("msedge") as instance:
        page = new_page(instance)
        page.goto(base + "/signup/")
        _type_into(page, "#email", "keyboard@example.com")
        _type_into(page, "#password", "Keyboard2027pw")
        _type_into(page, "#password_confirmation", "Keyboard2027pw")
        _type_into(page, "#name", "鍵盤 太郎")
        _press(page, "Enter")
        _type_into(page, "#email", "keyboard@example.com")
        _type_into(page, "#password", "Keyboard2027pw")
        _press(page, "Enter")
        _type_into(page, "#header-keyword", "鉄フライパン")
        _press(page, "Enter")
        _tab_to(page, "a[href='/products/{}/']".format(live_world.products["P-PAN"].pk))
        _press(page, "Enter")
        _type_into(page, "#quantity", "1")
        _tab_to(page, "main fieldset button[type=submit]")
        _press(page, "Space")
        _tab_to(page, "header a[href='/cart/']")
        _press(page, "Enter")
        _tab_to(page, "a[href='/checkout/']")
        _press(page, "Enter")
        for field in ("recipient_name", "postal_code", "address1", "phone_number"):
            _type_into(page, f"#{field}", SHIPPING[field])
        _tab_to(page, "#prefecture_code")
        for _ in range(13):
            page.keyboard.press("ArrowDown")
        assert page.input_value("#prefecture_code") == "13"
        _tab_to(page, "main form button[type=submit]")
        _press(page, "Enter")
        _tab_to(page, "a[href$='/payment/']")
        _press(page, "Enter")
        _tab_to(page, "input[value=approve]")
        page.keyboard.press("Space")
        _tab_to(page, "main form button[type=submit]")
        _press(page, "Enter")
        order = Order.objects.get(buyer__email="keyboard@example.com")
        assert order.status == "paid"
        admin = new_page(instance)
        admin.goto(base + "/login/")
        _type_into(admin, "#email", ADMIN_EMAIL)
        _type_into(admin, "#password", PASSWORD)
        _press(admin, "Enter")
        _tab_to(admin, f"a[href='/backoffice/orders/{order.pk}/']")
        _press(admin, "Enter")
        _type_into(admin, "#tracking_number", "KEY-1")
        _press(admin, "Enter")
        order.refresh_from_db()
        assert order.status == "shipped" and order.tracking_number == "KEY-1"


# trace: NFR-US-08, SCR-001, SCR-002, SCR-005, SCR-006, SCR-007, SCR-008, SCR-010
def test_purchase_from_product_list_to_payment_in_seven_screens(live_world, live_server):
    """NFR-US-08: a logged-in buyer goes from SCR-001 to the paid order with one stock unit through at most 7 screens
    (SCR-001 -> 002 -> 005 -> 006 -> 007 -> 008 -> 010)."""
    base = live_server.url
    screens_by_path = [(re.compile(r"^/$"), "SCR-001"), (re.compile(r"/products/\d+/$"), "SCR-002"),
                       (re.compile(r"/cart/$"), "SCR-005"), (re.compile(r"/checkout/$"), "SCR-006"),
                       (re.compile(r"/orders/\d+/complete/$"), "SCR-007"), (re.compile(r"/orders/\d+/payment/$"),
                                                                             "SCR-008"),
                       (re.compile(r"/orders/\d+/$"), "SCR-010")]
    visited = []
    with browser("chrome") as instance:
        page = new_page(instance)
        login(page, base, BUYER_A)

        def record():
            page.wait_for_load_state()
            path = "/" + page.url.split("/", 3)[-1].split("?")[0]
            visited.append(next((screen for pattern, screen in screens_by_path if pattern.search(path)), path))

        page.goto(base + "/")
        record()
        page.click(f"a[href='/products/{live_world.products['P-PAN'].pk}/']")
        page.wait_for_url(re.compile(r".*/products/\d+/$"))
        record()
        page.fill("#quantity", "1")
        page.click("main fieldset button[type=submit]")
        record()
        page.click("header >> text=カート")
        page.wait_for_url(re.compile(r".*/cart/$"))
        record()
        page.click("text=注文手続きへ進む")
        page.wait_for_url(re.compile(r".*/checkout/$"))
        record()
        for field in ("recipient_name", "postal_code", "address1", "phone_number"):
            page.fill(f"#{field}", SHIPPING[field])
        page.select_option("#prefecture_code", "13")
        page.click("main form >> button[type=submit]")
        page.wait_for_url(re.compile(r".*/complete/"))
        record()
        page.click("text=支払へ進む")
        page.wait_for_url(re.compile(r".*/payment/$"))
        record()
        page.check("input[value=approve]")
        page.click("main form >> button[type=submit]")
        page.wait_for_url(re.compile(r".*/orders/\d+/$"))
        record()
    screens = []
    for screen in visited:
        if not screens or screens[-1] != screen:
            screens.append(screen)
    assert screens == ["SCR-001", "SCR-002", "SCR-005", "SCR-006", "SCR-007", "SCR-008", "SCR-010"]
    assert len(screens) <= 7 and Order.objects.get().status == "paid"


# trace: NFR-US-09, FR-023, FR-030, FR-034, FR-043, FR-044
def test_irreversible_operations_ask_for_confirmation(live_world, live_server):
    """NFR-US-09: deleting a cart line, confirming an order, cancelling an order, registering shipment and
    registering delivery each ask for confirmation; declining changes nothing, accepting performs it."""
    base = live_server.url
    paid, http = _buyer_order(base, live_world, (("PAN-IT-24", 1),))
    http.post(f"/api/orders/{paid['order_id']}/payment", json_body={"mock_instruction": "approve"})
    created, _ = _buyer_order(base, live_world, (("SPOON-IT-01", 1),))
    for sku in ("MUG-IT-BL", "SPOON-IT-01"):
        http.post("/api/cart/items", json_body={"stock_unit_id": live_world.units[sku].pk, "quantity": 1})
    with browser("msedge") as instance:
        buyer, admin = new_page(instance, accept_dialogs=False), new_page(instance, accept_dialogs=False)
        login(buyer, base, BUYER_A)
        login(admin, base, ADMIN_EMAIL)
        steps = [
            (buyer, "/cart/", "form[action$='/delete/'] button >> nth=0", lambda: CartItem.objects.count()),
            (buyer, "/checkout/", "main form >> button[type=submit]", lambda: Order.objects.count()),
            (buyer, f"/orders/{created['order_id']}/", "button:has-text('キャンセルする')",
             lambda: Order.objects.get(pk=created["order_id"]).status),
            (admin, f"/backoffice/orders/{paid['order_id']}/", "button:has-text('出荷登録')",
             lambda: Order.objects.get(pk=paid["order_id"]).status),
        ]
        for page, path, selector, observe in steps:
            page.goto(base + path)
            if path == "/checkout/":
                for field in ("recipient_name", "postal_code", "address1", "phone_number"):
                    page.fill(f"#{field}", SHIPPING[field])
                page.select_option("#prefecture_code", "13")
            before, count = observe(), len(page.dialogs)
            page.accept_dialogs = False
            page.click(selector)
            time.sleep(0.5)
            assert len(page.dialogs) == count + 1 and observe() == before, path
            page.accept_dialogs = True
            page.click(selector)
            page.wait_for_load_state()
            time.sleep(0.5)
            assert observe() != before, path
        admin.accept_dialogs = False
        admin.goto(base + f"/backoffice/orders/{paid['order_id']}/")
        admin.click("button:has-text('配達完了登録')")
        time.sleep(0.5)
        assert Order.objects.get(pk=paid["order_id"]).status == "shipped"
        admin.accept_dialogs = True
        admin.click("button:has-text('配達完了登録')")
        admin.wait_for_load_state()
        time.sleep(0.5)
        assert Order.objects.get(pk=paid["order_id"]).status == "delivered"
        assert len(buyer.dialogs) == 6 and len(admin.dialogs) == 4


# trace: NFR-US-10, FR-030, FR-031, SCR-006, SCR-008
def test_repeated_clicks_create_one_order_and_one_payment(live_world, live_server):
    """NFR-US-10: clicking "注文を確定する" and "支払う" (approve) repeatedly before the processing completes creates
    exactly one order and sends exactly one payment request with one payment record."""
    base = live_server.url
    from core import testhooks

    with browser("chrome") as instance:
        page = new_page(instance)
        login(page, base, BUYER_A)
        page.goto(base + f"/products/{live_world.products['P-PAN'].pk}/")
        page.fill("#quantity", "1")
        page.click("main fieldset button[type=submit]")
        page.goto(base + "/checkout/")
        for field in ("recipient_name", "postal_code", "address1", "phone_number"):
            page.fill(f"#{field}", SHIPPING[field])
        page.select_option("#prefecture_code", "13")
        button = page.locator("main form >> button[type=submit]")
        button.click(click_count=3, delay=10, no_wait_after=True, force=True)
        page.wait_for_url(re.compile(r".*/complete/"))
        assert Order.objects.count() == 1
        order = Order.objects.get()
        testhooks.set_state(payment_delay_seconds=1.5)
        sent = len(MockPaymentGateway.received_requests)
        page.goto(base + f"/orders/{order.pk}/payment/")
        page.check("input[value=approve]")
        pay_button = page.locator("main form >> button[type=submit]")
        pay_button.click(click_count=3, delay=10, no_wait_after=True, force=True)
        page.wait_for_url(re.compile(r".*/orders/\d+/$"), timeout=20000)
        testhooks.set_state(payment_delay_seconds=None)
    assert len(MockPaymentGateway.received_requests) == sent + 1
    assert list(PaymentRecord.objects.values_list("result", flat=True)) == ["approved"]
    assert Order.objects.count() == 1 and Order.objects.get().status == "paid"


# trace: NFR-LG-08, NFR-US-05, NFR-US-07
def test_level_a_checklist_and_keyboard_operation_in_edge(live_world, live_server):
    """NFR-LG-08: the JIS X 8341-3:2016 level A checklist (page criteria and keyboard reachability) is satisfied on
    every screen in Microsoft Edge."""
    base = live_server.url
    urls = _screen_urls(base, live_world)
    problems = []
    with browser("msedge") as instance:
        pages = _pages_by_role(instance, base)
        for screen, (role, path) in urls.items():
            page = pages[role]
            page.goto(base + path)
            problems += [(screen, p) for p in _level_a_checklist(page)]
            controls, reached = _keyboard_reachable(page)
            if reached < controls:
                problems.append((screen, f"2.1.1 keyboard reached {reached}/{controls}"))
    assert problems == []
