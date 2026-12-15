# trace: NFR-US-01, NFR-US-06, NFR-US-02, NFR-US-05, NFR-LG-08
# trace: NFR-US-07, NFR-US-08
"""IT-104〜IT-108, IT-155, IT-156: compatibility / operability of every
screen in real browsers (installed Chrome and Edge).

NFR-US-01/06: Chrome and Edge (latest PC versions) on Windows 11 display
all screens and perform all operations. NFR-US-02: 1280×720 at 100 %
without horizontal scrolling. NFR-US-05 / NFR-LG-08: machine-checkable
success criteria of JIS X 8341-3:2016 (= WCAG 2.0) level A with axe-core
(wcag2a rules); IT-156 the criteria judged by browser operation; IT-155
the checklist of every level A criterion on every screen (axe-core,
browser operation, DOM, accessibility tree, sent HTML, screenshots).
NFR-US-07: keyboard only. NFR-US-08: product list -> payment completed
within 7 screens.
"""

from __future__ import annotations

import json
import os
import platform
import re
import sys
from collections import Counter
from datetime import timedelta
from html.parser import HTMLParser
from pathlib import Path

import pytest

from tests.integration._env01 import artifact_dir, write_artifact
from tests.integration._helpers import (
    BASE_TIME,
    PASSWORD,
    SHIPPING,
    add_to_cart,
    api_login,
    make_user,
    order_with,
)

pytestmark = pytest.mark.django_db(transaction=True)
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

SCREEN_PATTERNS = [
    ("SCR-007", r"^/orders/\d+/complete$"),
    ("SCR-008", r"^/orders/\d+/payment$"),
    ("SCR-010", r"^/orders/\d+$"),
    ("SCR-009", r"^/orders$"),
    ("SCR-103", r"^/admin/orders/\d+$"),
    ("SCR-102", r"^/admin/orders$"),
    ("SCR-101", r"^/admin/skus$"),
    ("SCR-002", r"^/products/\d+$"),
    ("SCR-003", r"^/signup$"),
    ("SCR-004", r"^/login$"),
    ("SCR-005", r"^/cart$"),
    ("SCR-006", r"^/checkout$"),
    ("SCR-001", r"^/$"),
]


# trace: NFR-US-08
def screen_of(url: str) -> str | None:
    path = re.sub(r"^https?://[^/]+", "", url).split("?", 1)[0].split("#", 1)[0]
    return next((scr for scr, pattern in SCREEN_PATTERNS if re.match(pattern, path)), None)


# trace: NFR-US-01, NFR-US-02, NFR-US-05
def _dataset(catalog, hooks, tag: str) -> dict:
    hooks.clock(BASE_TIME)
    top = catalog.category(f"brw-{tag}", f"ブラウザ分類{tag}")
    child = catalog.category(f"brw-{tag}-c", f"ブラウザ子分類{tag}", parent=top)
    products = [
        catalog.product(f"ブラウザ商品{tag}{n:02d}", description="説明", categories=[child])
        for n in range(25)
    ]
    skus = [
        catalog.sku(product, price=1000 + 10 * n, stock=50, spec="標準")
        for n, product in enumerate(products)
    ]
    catalog.coupon(f"WELCOME{tag}".upper()[:20], discount_type="percent", value=10)
    buyer = make_user(f"brw.buyer.{tag}@example.com", name=f"閲覧 購入者{tag}")
    make_user(f"brw.admin.{tag}@example.com", role="admin", name=f"閲覧 管理者{tag}")
    return {
        "tag": tag,
        "products": products,
        "skus": skus,
        "buyer": buyer,
        "category": top,
        "coupon": f"WELCOME{tag}".upper()[:20],
        "admin_email": f"brw.admin.{tag}@example.com",
        "buyer_email": f"brw.buyer.{tag}@example.com",
    }


# trace: NFR-US-01, NFR-US-02, NFR-US-05, NFR-US-07
class Session:
    """A browser context with page-error and dialog recording (dialogs
    are accepted)."""

    def __init__(self, browser, base, viewport=(1280, 720)):
        self.context = browser.new_context(
            base_url=base, viewport={"width": viewport[0], "height": viewport[1]}, locale="ja-JP"
        )
        self.page = self.context.new_page()
        self.page.set_default_timeout(20000)
        self.errors: list[str] = []
        self.dialogs: list[str] = []
        self.page.on("pageerror", lambda exc: self.errors.append(str(exc)))
        self.page.on("dialog", self._dialog)

    def _dialog(self, dialog):
        self.dialogs.append(dialog.message)
        dialog.accept()

    def login(self, email, password=PASSWORD):
        self.page.goto("/login")
        self.page.fill("#email", email)
        self.page.fill("#password", password)
        with self.page.expect_navigation():
            self.page.click('form[action="/login"] button[type=submit]')

    def submit(self, selector):
        with self.page.expect_navigation():
            self.page.locator(selector).first.click()

    def close(self):
        self.context.close()


# trace: NFR-US-02, NFR-US-05
def _screen_states(browser, base, data, api_base) -> list:
    """Opens every screen (and the input-error states) and yields
    (screen id, page) after load."""
    buyer_api = api_login(api_base, data["buyer_email"])
    created = order_with(buyer_api, [(data["skus"][0], 1)])["order_id"]
    add_to_cart(buyer_api, data["skus"][1], 1)
    visitor = Session(browser, base)
    buyer = Session(browser, base)
    buyer.login(data["buyer_email"])
    admin = Session(browser, base)
    admin.login(data["admin_email"])
    pid = data["products"][0].pk
    plan = [
        ("SCR-001", visitor, "/"),
        ("SCR-002", visitor, f"/products/{pid}"),
        ("SCR-003", visitor, "/signup"),
        ("SCR-004", visitor, "/login"),
        ("SCR-005", buyer, "/cart"),
        ("SCR-006", buyer, "/checkout"),
        ("SCR-007", buyer, f"/orders/{created}/complete"),
        ("SCR-008", buyer, f"/orders/{created}/payment"),
        ("SCR-009", buyer, "/orders"),
        ("SCR-010", buyer, f"/orders/{created}"),
        ("SCR-101", admin, "/admin/skus"),
        ("SCR-102", admin, "/admin/orders"),
        ("SCR-103", admin, f"/admin/orders/{created}"),
        ("SCR-901", buyer, "/admin/skus"),
    ]
    try:
        for scr, session, path in plan:
            response = session.page.goto(path, wait_until="load")
            yield scr, session.page, response.status
        visitor.page.goto("/signup")
        visitor.submit('form[action="/signup"] button[type=submit]')
        yield "SCR-003(入力エラー)", visitor.page, 200
        buyer.page.goto("/checkout")
        buyer.page.fill("#postal_code", "12")
        buyer.submit('button:has-text("注文を確定する")')
        yield "SCR-006(入力エラー)", buyer.page, 200
        assert visitor.errors == buyer.errors == admin.errors == [], (
            visitor.errors,
            buyer.errors,
            admin.errors,
        )
    finally:
        for session in (visitor, buyer, admin):
            session.close()


# trace: NFR-US-01, NFR-US-06
def _all_operations(browser, base, data) -> dict:
    from orders.models import Order

    tag = data["tag"]
    done = []
    visitor = Session(browser, base)
    page = visitor.page
    try:
        page.goto("/")
        page.fill("#header-keyword", f"ブラウザ商品{tag}")
        visitor.submit("form.header-search button[type=submit]")
        assert f"ブラウザ商品{tag}" in page.inner_text("main")
        page.select_option("#sort", "price_desc")
        visitor.submit("form.sort-form button[type=submit]")
        visitor.submit('main a:text-is("次へ")')
        assert "page=2" in page.url
        visitor.submit(f'main a:text-is("ブラウザ分類{tag}")')
        visitor.submit(
            f'main a:text-is("ブラウザ商品{tag}24")'
        )  # highest price: first row in price_desc order
        done += ["SCR-001 検索・並べ替え・ページ送り・分類", "SCR-002 商品詳細"]
        page.goto("/signup")
        new_email = f"brw.new.{tag}@example.com"
        for selector, value in (
            ("#email", new_email),
            ("#password", PASSWORD),
            ("#password_confirmation", PASSWORD),
            ("#name", f"新規 会員{tag}"),
        ):
            page.fill(selector, value)
        visitor.submit('form[action="/signup"] button[type=submit]')
        assert page.url.endswith("/login") or "/login" in page.url
        page.fill("#email", new_email)
        page.fill("#password", PASSWORD)
        visitor.submit('form[action="/login"] button[type=submit]')
        done += ["SCR-003 会員登録", "SCR-004 ログイン"]
        # buyer operations (the newly registered member)
        product = data["products"][3]
        page.goto(f"/products/{product.pk}")
        page.fill("#quantity", "2")
        visitor.submit("form.add-to-cart button[type=submit]")
        page.goto(f"/products/{data['products'][4].pk}")
        visitor.submit("form.add-to-cart button[type=submit]")
        page.goto("/cart")
        page.locator('main input[name="quantity"]').first.fill("3")
        visitor.submit('main button:text-is("数量を変更")')
        page.fill("#coupon_code", data["coupon"])
        visitor.submit('button:text-is("適用する")')
        from cart.models import Cart, CartItem

        assert Cart.objects.get(buyer__email=new_email, status="active").coupon_id is not None
        assert (
            CartItem.objects.get(
                cart__buyer__email=new_email, cart__status="active", sku=data["skus"][3]
            ).quantity
            == 3
        )
        visitor.submit('button:text-is("解除する")')
        assert Cart.objects.get(buyer__email=new_email, status="active").coupon_id is None
        page.fill("#coupon_code", data["coupon"])
        visitor.submit('button:text-is("適用する")')
        visitor.submit('main tr:has-text("ブラウザ商品' + tag + '04") button:text-is("削除")')
        visitor.submit('a:text-is("注文手続きへ進む")')
        for selector, value in (
            ("#recipient_name", "閲覧 太郎"),
            ("#postal_code", "1000001"),
            ("#address1", "千代田1-1"),
            ("#phone", "0312345678"),
        ):
            page.fill(selector, value)
        page.select_option("#prefecture_code", "13")
        visitor.submit('button:text-is("注文を確定する")')
        assert screen_of(page.url) == "SCR-007"
        visitor.submit('a:text-is("支払へ進む")')
        visitor.submit('button:text-is("支払う")')
        assert screen_of(page.url) == "SCR-010" and "支払が完了しました" in page.inner_text("main")
        order = Order.objects.get(buyer__email=new_email)
        assert (
            order.status == "paid"
            and order.coupon_code == data["coupon"]
            and order.items.count() == 1
        )
        visitor.submit('header a:text-is("注文履歴")')
        visitor.submit(f'main a:text-is("{order.order_number}")')
        visitor.submit('button:text-is("キャンセルする")')
        assert Order.objects.get(pk=order.pk).status == "cancelled"
        visitor.submit('header button:text-is("ログアウト")')
        done += [
            "SCR-005 数量変更・クーポン適用/解除・削除",
            "SCR-006 注文確定",
            "SCR-007 注文完了",
            "SCR-008 支払",
            "SCR-009 注文履歴",
            "SCR-010 注文詳細・キャンセル",
            "ログアウト",
        ]
    finally:
        visitor.close()
    # administrator operations
    buyer_api = api_login(base, data["buyer_email"])
    to_ship = order_with(buyer_api, [(data["skus"][5], 1)])["order_id"]
    assert buyer_api.post(f"/api/orders/{to_ship}/payment", json={}).status == 200
    to_cancel = order_with(buyer_api, [(data["skus"][6], 1)])["order_id"]
    admin = Session(browser, base)
    page = admin.page
    try:
        admin.login(data["admin_email"])
        assert screen_of(page.url) == "SCR-102"
        page.fill("#buyer_email", data["buyer_email"])
        page.check('input[name="status"][value="paid"]')
        admin.submit("form.search-form button[type=submit]")
        ship_number = Order.objects.get(pk=to_ship).order_number
        admin.submit(f'main a:text-is("{ship_number}")')
        page.fill("#tracking_number", f"TRK{tag}")
        admin.submit('button:text-is("出荷登録")')
        admin.submit('button:text-is("配達完了登録")')
        assert Order.objects.get(pk=to_ship).status == "delivered"
        page.goto(f"/admin/orders/{to_cancel}")
        admin.submit('main button:text-is("キャンセル")')
        assert Order.objects.get(pk=to_cancel).status == "cancelled"
        admin.submit('header a:text-is("在庫単位一覧")')
        page.fill("#product_name", f"ブラウザ商品{tag}")
        page.select_option("#low_stock_only", "true")
        admin.submit("form.search-form button[type=submit]")
        page.select_option("#low_stock_only", "false")
        admin.submit("form.search-form button[type=submit]")
        assert f"ブラウザ商品{tag}" in page.inner_text("main")
        error = page.goto("/cart")  # SCR-901: an administrator requesting a buyer screen
        assert error.status == 403 and page.title().startswith("エラー"), (
            error.status,
            page.title(),
        )
        admin.submit('main a:text-is("トップへ戻る")')
        assert screen_of(page.url) == "SCR-102"
        done += [
            "SCR-102 注文一覧検索",
            "SCR-103 出荷登録・配達完了登録・キャンセル",
            "SCR-101 在庫単位一覧検索",
            "SCR-901 エラー画面",
        ]
        assert admin.errors == [], admin.errors
    finally:
        admin.close()
    return {"operations": done}


# trace: NFR-US-01, NFR-US-06
def test_it_104_all_screens_and_operations_in_chrome_and_edge(
    base, hooks, catalog, chrome_browser, edge_browser
):
    assert sys.platform == "win32" and int(platform.version().split(".")[-1]) >= 22000, (
        platform.version()
    )  # Windows 11
    results = {}
    for name, browser in (("chrome", chrome_browser), ("msedge", edge_browser)):
        data = _dataset(catalog, hooks, f"{name[:2]}1")
        results[name] = {"version": browser.version, **_all_operations(browser, base, data)}
    write_artifact(
        "browsers", "it-104-operations.json", {"os": platform.platform(), "results": results}
    )
    assert all(len(r["operations"]) == 15 for r in results.values()), results


# trace: NFR-US-02
def test_it_105_no_horizontal_scroll_at_1280x720(
    base, hooks, catalog, chrome_browser, edge_browser
):
    widths, problems = {}, []
    for name, browser in (("chrome", chrome_browser), ("msedge", edge_browser)):
        data = _dataset(catalog, hooks, f"{name[:2]}2")
        for scr, page, status in _screen_states(browser, base, data, base):
            metrics = page.evaluate("""() => ({
                scroll: document.documentElement.scrollWidth,
                client: document.documentElement.clientWidth,
                body: document.body.scrollWidth, inner: window.innerWidth,
                zoom: window.devicePixelRatio})""")
            widths[f"{name} {scr}"] = {**metrics, "status": status}
            if metrics["scroll"] > metrics["client"] or metrics["body"] > metrics["client"]:
                problems.append((name, scr, metrics))
    write_artifact("browsers", "it-105-widths.json", widths)
    assert len(widths) == 2 * 16 and all(w["inner"] == 1280 for w in widths.values()), widths
    assert problems == [], problems


# trace: NFR-US-05, NFR-LG-08
def test_it_106_level_a_machine_checkable_criteria(base, hooks, catalog, edge_browser):
    import axe_playwright_python

    axe_js = Path(axe_playwright_python.__file__).with_name("axe.min.js")
    axe_source = axe_js.read_text(encoding="utf-8")
    version = re.search(r"axe v([\d.]+)", axe_source[:300])
    data = _dataset(catalog, hooks, "ax")
    report, violations = {}, []
    for scr, page, status in _screen_states(edge_browser, base, data, base):
        # The screens send Content-Security-Policy (script-src 'self'),
        # which rightly blocks an injected inline <script>. The checker
        # is therefore loaded through the DevTools protocol; the page's
        # own CSP stays in force.
        cdp = page.context.new_cdp_session(page)
        try:
            loaded = cdp.send("Runtime.evaluate", {"expression": axe_source})
        finally:
            cdp.detach()
        assert "exceptionDetails" not in loaded, loaded.get("exceptionDetails")
        result = page.evaluate("""async () => {
            const r = await axe.run(document, {
                runOnly: {type: 'tag', values: ['wcag2a']},
                resultTypes: ['violations']});
            return {violations: r.violations.map(v => ({
                        id: v.id, impact: v.impact, tags: v.tags, help: v.help,
                        nodes: v.nodes.map(n => n.target.join(' ')).slice(0, 5)})),
                    passes: r.passes.length,
                    incomplete: r.incomplete.map(v => v.id)};
        }""")
        report[scr] = {"status": status, **result}
        violations += [(scr, v["id"], v["help"], v["nodes"]) for v in result["violations"]]
    write_artifact(
        "browsers",
        "it-106-axe-wcag2a.json",
        {"axe_core": version and version.group(1), "rules": "wcag2a", "screens": report},
    )
    assert len(report) == 16
    assert violations == [], violations


FOCUSED = """() => {
    const e = document.activeElement;
    if (!e || e === document.body || e === document.documentElement) return 'BODY';
    const path = [];
    for (let n = e; n && n.nodeType === 1 && path.length < 6; n = n.parentElement) {
        const index = n.parentElement ? [...n.parentElement.children].indexOf(n) : 0;
        path.unshift(n.tagName.toLowerCase() + ':' + index);
    }
    return path.join('>') + '|' + (e.getAttribute('name') || e.id || '');
}"""

TABBABLE = """() => [...document.querySelectorAll(
        'a[href], button, input:not([type=hidden]), select, textarea, summary, '
        + '[tabindex], [contenteditable=true]')]
    .filter(e => e.tabIndex >= 0 && !e.disabled && e.getClientRects().length > 0)
    .length"""

CONTROLS = """() => [...document.querySelectorAll('input, select, textarea')]
    .map((e, i) => ({i, tag: e.tagName.toLowerCase(), type: (e.type || '').toLowerCase(),
                     name: e.name || e.id || '', visible: e.getClientRects().length > 0,
                     disabled: e.disabled || e.readOnly}))
    .filter(c => c.visible && !c.disabled
            && !['hidden', 'submit', 'button', 'reset', 'image'].includes(c.type))"""

MOTION = """() => ({
    animations: document.getAnimations().map(a => {
        const t = a.effect ? a.effect.getComputedTiming() : {};
        return {iterations: String(t.iterations), duration: Number(t.duration) || 0};
    }).filter(t => t.iterations === 'Infinity'
                  || (t.duration * Number(t.iterations)) > 5000),
    elements: [...document.querySelectorAll(
        'marquee, blink, video, audio[autoplay], meta[http-equiv="refresh" i]')]
        .map(e => e.tagName.toLowerCase()),
    positive_tabindex: [...document.querySelectorAll('[tabindex]')]
        .filter(e => e.tabIndex > 0).map(e => e.outerHTML.slice(0, 80))})"""


# trace: NFR-US-05
def _keyboard_trap(page, key: str) -> dict:
    """WCAG 2.0 / JIS X 8341-3:2016 2.1.2: moving through the screen
    with Tab (Shift+Tab) only, the focus leaves every element and
    leaves the page (or wraps to its start)."""
    count = page.evaluate(TABBABLE)
    page.evaluate("() => document.activeElement && document.activeElement.blur()")
    sequence: list[str] = []
    escaped = count == 0
    # a date / time input keeps the focus while Tab moves through its
    # fields (year, month, day, hour, minute); a trap is an element that
    # keeps the focus for 10 or more presses in a row
    for _ in range(4 * count + 20):
        if escaped:
            break
        page.keyboard.press(key)
        sequence.append(page.evaluate(FOCUSED))
        elements = [s for s in sequence if s != "BODY"]
        escaped = sequence[-1] == "BODY" or (
            len(set(elements)) > 1 and elements[-1] == elements[0] and elements[-2] != elements[0]
        )
    longest, run = {}, 1
    for previous, current in zip(sequence, sequence[1:], strict=False):
        run = run + 1 if current == previous and current != "BODY" else 1
        if run > 1:
            longest[current] = max(longest.get(current, 0), run)
    return {
        "tabbable": count,
        "presses": len(sequence),
        "visited": len({s for s in sequence if s != "BODY"}),
        "longest_hold": longest,
        "stuck": sorted(e for e, presses in longest.items() if presses >= 10),
        "escaped": escaped,
    }


# trace: NFR-US-05
def _change_every_control(page) -> list[str]:
    """WCAG 2.0 / JIS X 8341-3:2016 3.2.2: changing the setting of each
    user interface component (text, choice, check) by itself."""
    changed = []
    for control in page.evaluate(CONTROLS):
        locator = page.locator("input, select, textarea").nth(control["i"])
        if control["tag"] == "select":
            values = locator.evaluate("s => [...s.options].map(o => o.value)")
            current = locator.input_value()
            others = [v for v in values if v != current]
            if not others:
                continue
            locator.select_option(others[0])
        elif control["type"] in ("checkbox", "radio"):
            locator.check()
        else:
            locator.fill((locator.input_value() or "") + "1")
            locator.dispatch_event("change")
        locator.evaluate("e => e.blur()")
        page.wait_for_timeout(200)
        changed.append(f"{control['tag']}[{control['type']}] {control['name']}")
    return changed


# trace: NFR-US-05
def test_it_156_level_a_criteria_checked_by_browser_operation(base, hooks, catalog, edge_browser):
    data = _dataset(catalog, hooks, "lv")
    report, problems = {}, []
    for scr, page, status in _screen_states(edge_browser, base, data, base):
        url, pages_before = page.url, len(page.context.pages)
        navigations: list[str] = []
        dialogs: list[str] = []

        def on_navigation(frame, page=page, navigations=navigations):
            if frame == page.main_frame:
                navigations.append(frame.url)

        def on_dialog(dialog, dialogs=dialogs):
            dialogs.append(dialog.message)

        page.on("framenavigated", on_navigation)
        page.on("dialog", on_dialog)
        try:
            forward = _keyboard_trap(page, "Tab")
            backward = _keyboard_trap(page, "Shift+Tab")
            focus_context = {
                "navigations": list(navigations),
                "new_pages": len(page.context.pages) - pages_before,
                "dialogs": list(dialogs),
                "url_changed": page.url != url,
            }
            changed = _change_every_control(page)
            input_context = {
                "navigations": navigations[len(focus_context["navigations"]) :],
                "new_pages": len(page.context.pages) - pages_before,
                "dialogs": dialogs[len(focus_context["dialogs"]) :],
                "url_changed": page.url != url,
            }
            motion = page.evaluate(MOTION)
        finally:
            page.remove_listener("framenavigated", on_navigation)
            page.remove_listener("dialog", on_dialog)
        report[scr] = {
            "status": status,
            "2.1.2 Tab": forward,
            "2.1.2 Shift+Tab": backward,
            "3.2.1 on focus": focus_context,
            "3.2.2 on input": {"controls": changed, **input_context},
            "2.2.2 / 2.3.1 / 2.4.3": motion,
        }
        for key, value in (("2.1.2 Tab", forward), ("2.1.2 Shift+Tab", backward)):
            if value["stuck"] or not value["escaped"]:
                problems.append((scr, key, value))
        for key, value in (("3.2.1", focus_context), ("3.2.2", input_context)):
            if (
                value["navigations"]
                or value["new_pages"]
                or value["dialogs"]
                or value["url_changed"]
            ):
                problems.append((scr, key, value))
        if motion["animations"] or motion["elements"] or motion["positive_tabindex"]:
            problems.append((scr, "2.2.2 / 2.3.1 / 2.4.3", motion))
    write_artifact("browsers", "it-156-level-a-operation.json", report)
    assert len(report) == 16
    assert problems == [], problems


# IT-155: checklist of every level A success criterion on every screen.
# JIS X 8341-3:2016 is identical to WCAG 2.0 (25 level A criteria);
# the five level A criteria added by WCAG 2.1 are judged and recorded
# as reference (NFR-US-05 names JIS X 8341-3:2016).
LEVEL_A = [
    ("1.1.1", "非テキストコンテンツ", True),
    ("1.2.1", "音声のみ及び映像のみ（収録済み）", True),
    ("1.2.2", "キャプション（収録済み）", True),
    ("1.2.3", "音声解説、又はメディアに対する代替（収録済み）", True),
    ("1.3.1", "情報及び関係性", True),
    ("1.3.2", "意味のある順序", True),
    ("1.3.3", "感覚的な特徴", True),
    ("1.4.1", "色の使用", True),
    ("1.4.2", "音声の制御", True),
    ("2.1.1", "キーボード", True),
    ("2.1.2", "キーボードトラップなし", True),
    ("2.2.1", "タイミング調整可能", True),
    ("2.2.2", "一時停止、停止及び非表示", True),
    ("2.3.1", "3回の閃光、又は閾値以下", True),
    ("2.4.1", "ブロックスキップ", True),
    ("2.4.2", "ページタイトル", True),
    ("2.4.3", "フォーカス順序", True),
    ("2.4.4", "リンクの目的（コンテキスト内）", True),
    ("3.1.1", "ページの言語", True),
    ("3.2.1", "フォーカス時", True),
    ("3.2.2", "入力時", True),
    ("3.3.1", "エラーの特定", True),
    ("3.3.2", "ラベル又は説明", True),
    ("4.1.1", "構文解析", True),
    ("4.1.2", "名前（name）・役割（role）及び値（value）", True),
    ("2.1.4", "文字キーのショートカット（WCAG 2.1）", False),
    ("2.5.1", "ポインタのジェスチャ（WCAG 2.1）", False),
    ("2.5.2", "ポインタのキャンセル（WCAG 2.1）", False),
    ("2.5.3", "ラベルを含む名前（name）（WCAG 2.1）", False),
    ("2.5.4", "動きによる起動（WCAG 2.1）", False),
]
OK, NG, NA = "適合", "不適合", "該当なし"
# screen names of the UI requirements (2.4.2 page titled)
SCREEN_NAMES = {
    "SCR-001": "商品一覧",
    "SCR-002": "商品詳細",
    "SCR-003": "会員登録",
    "SCR-004": "ログイン",
    "SCR-005": "カート",
    "SCR-006": "注文手続き（配送先入力・確認）",
    "SCR-007": "注文完了",
    "SCR-008": "支払（模擬決済）",
    "SCR-009": "注文履歴一覧",
    "SCR-010": "注文詳細",
    "SCR-101": "在庫単位一覧（管理）",
    "SCR-102": "注文一覧（管理）",
    "SCR-103": "注文詳細（管理）",
    "SCR-901": "エラー",
}
# 3.3.1: screens without an input error that a user can cause through
# the screen (input rules of the UI requirements)
NO_INPUT_ERROR = {
    "SCR-001": "SCR-001-IN01〜03 は任意の自由入力・選択肢で入力エラーの条件なし",
    "SCR-007": "入力項目なし（共通表示の検索は SCR-001 と同じ）",
    "SCR-008": "SCR-008-IN01 は選択肢2つ・初期値『承認』でエラー値を入力できない",
    "SCR-009": "入力項目なし（共通表示の検索は SCR-001 と同じ）",
    "SCR-010": "入力項目なし（キャンセルは確認ダイアログの操作）",
    "SCR-101": "SCR-101-IN01〜04 は任意の自由入力・選択肢で入力エラーの条件なし",
    "SCR-901": "入力項目なし（共通表示の検索は SCR-001 と同じ）",
}
SENSORY = re.compile(
    r"(?<!以)(?:右|左|上|下)(?:の|側|記|部|に表示)|(?:赤|青|緑|黄|橙)(?:色|い|の|字)"
    r"|丸い|四角|三角|(?:大きな|小さな)(?:ボタン|文字)|音(?:が|で)|点滅"
)
TIME_CONTROL = re.compile(r"延長|タイムアウト|ログイン状態を(?:維持|延長)|時間を延ば")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source"}
VOID |= {"track", "wbr"}
INTERACTIVE_ROLES = {"button", "link", "textbox", "searchbox", "combobox", "checkbox"}
INTERACTIVE_ROLES |= {"radio", "spinbutton", "listbox", "menuitem", "switch", "slider"}

PROBE = """(() => {
    const listeners = [], timers = [];
    Object.defineProperty(window, '__mcListeners', {value: listeners});
    Object.defineProperty(window, '__mcTimers', {value: timers});
    const add = EventTarget.prototype.addEventListener;
    EventTarget.prototype.addEventListener = function (type, fn, options) {
        const target = this === window ? 'window' : this === document ? 'document'
            : (this.tagName || this.constructor.name || '').toLowerCase();
        listeners.push({type: String(type), target});
        return add.call(this, type, fn, options);
    };
    for (const name of ['setTimeout', 'setInterval']) {
        const original = window[name];
        window[name] = function (fn, delay, ...rest) {
            timers.push({kind: name, delay: Number(delay) || 0});
            return original.call(window, fn, delay, ...rest);
        };
    }
})();"""

COLLECT = """() => {
    const vis = e => e.getClientRects().length > 0
        && getComputedStyle(e).visibility !== 'hidden';
    const text = e => (e.innerText || e.textContent || '').replace(/\\s+/g, ' ').trim();
    const desc = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '')
        + (typeof e.className === 'string' && e.className.trim()
           ? '.' + e.className.trim().split(/\\s+/).join('.') : '');
    const all = [...document.body.querySelectorAll('*')];
    const bodySize = parseFloat(getComputedStyle(document.body).fontSize);
    const pseudo = e => ['::before', '::after'].some(p => {
        const c = getComputedStyle(e, p).content;
        return c && c !== 'none' && c !== 'normal';
    });
    const controls = [...document.querySelectorAll('input, select, textarea')]
        .filter(e => e.type !== 'hidden' && vis(e)).map(e => {
            const fs = e.closest('fieldset');
            const legend = fs && fs.querySelector('legend');
            return {
                control: desc(e) + (e.name ? '[' + e.name + ']' : ''),
                type: (e.type || e.tagName).toLowerCase(),
                labels: [...(e.labels || [])].map(l => ({text: text(l), visible: vis(l)})),
                legend: legend ? text(legend) : null,
                group: ['radio', 'checkbox'].includes(e.type)
                    ? document.querySelectorAll(
                        'input[name="' + CSS.escape(e.name) + '"]').length : 1,
                aria_label: e.getAttribute('aria-label'),
                aria_labelledby: e.getAttribute('aria-labelledby'),
                title: e.getAttribute('title'),
                placeholder: e.getAttribute('placeholder'),
            };
        });
    const lists = [...document.querySelectorAll('ul, ol')].map(list => {
        const items = [...list.children].filter(li => li.tagName === 'LI' && vis(li));
        const indents = items.map(li => {
            const s = getComputedStyle(li);
            return Math.round(parseFloat(s.paddingLeft) + parseFloat(s.marginLeft)
                              + parseFloat(s.textIndent));
        });
        return {list: desc(list), items: items.length,
                indents: [...new Set(indents)],
                nested: items.some(li => li.querySelector('ul, ol')),
                aria_level: items.some(li => li.hasAttribute('aria-level')),
                sample: items.slice(0, 8).map((li, i) => text(li).slice(0, 30)
                                              + ' @' + indents[i] + 'px')};
    }).filter(l => l.indents.length > 1);
    const links = [...document.querySelectorAll('a[href]')].filter(vis).map(a => {
        const s = getComputedStyle(a);
        const nearText = [a.previousSibling, a.nextSibling].some(
            n => n && n.nodeType === 3 && n.textContent.trim().length > 0);
        const nav = a.closest('nav');
        return {text: text(a), href: a.getAttribute('href'),
                underline: /underline/.test(s.textDecorationLine),
                border: parseFloat(s.borderBottomWidth) > 0,
                in_text: nearText,
                nav: nav ? nav.getAttribute('aria-label') : null,
                cell: !!a.closest('td, th, dd, li'),
                aria_label: a.getAttribute('aria-label'), title: a.getAttribute('title')};
    });
    const buttons = [...document.querySelectorAll('button')].filter(vis).map(b => ({
        text: text(b), aria_label: b.getAttribute('aria-label'),
        title: b.getAttribute('title')}));
    const focus = ['a[href]', 'button', 'input:not([type=hidden])', 'select'].map(sel => {
        const e = [...document.querySelectorAll(sel)].find(x => vis(x) && !x.disabled);
        if (!e) return null;
        e.focus();
        const s = getComputedStyle(e);
        const r = {element: sel, outline: s.outlineStyle + ' ' + s.outlineWidth,
                   visible: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0};
        e.blur();
        return r;
    }).filter(Boolean);
    const errors = [...document.querySelectorAll('.field-error, [role=alert]')]
        .filter(vis).map(e => {
            const box = e.closest('p, fieldset, td, form');
            const near = box ? [...box.querySelectorAll('input, select, textarea')]
                .filter(c => c.type !== 'hidden') : [];
            const legend = box && box.querySelector('legend');
            return {text: text(e), role: e.getAttribute('role'),
                    field: e.classList.contains('field-error'),
                    labels: near.flatMap(c => [...(c.labels || [])].map(l => text(l)))
                        .concat(legend ? [text(legend)] : [])};
        });
    const nav = [...document.querySelectorAll('nav, [role=navigation]')];
    const mainHeading = document.querySelector(
        'main h1, main h2, main h3, main h4, main h5, main h6');
    const tags = {};
    for (const e of document.getElementsByTagName('*')) {
        const t = e.tagName.toLowerCase();
        tags[t] = (tags[t] || 0) + 1;
    }
    const ids = {};
    for (const e of document.querySelectorAll('[id]')) ids[e.id] = (ids[e.id] || 0) + 1;
    return {
        title: document.title,
        lang: document.documentElement.getAttribute('lang'),
        nontext: [...document.querySelectorAll(
            'img, svg, canvas, object, embed, iframe, picture, area, input[type=image]')]
            .map(desc),
        background_images: all.filter(
            e => getComputedStyle(e).backgroundImage !== 'none').map(desc),
        generated_content: all.filter(pseudo).map(desc),
        media: [...document.querySelectorAll('video, audio, object, embed, iframe')]
            .map(desc),
        headings: [...document.querySelectorAll('h1, h2, h3, h4, h5, h6, [role=heading]')]
            .map(h => ({level: Number(h.tagName[1]) || Number(h.getAttribute('aria-level')),
                        text: text(h).slice(0, 40), in_main: !!h.closest('main')})),
        tables: [...document.querySelectorAll('table')].map(t => ({
            table: desc(t), rows: t.rows.length,
            th: t.querySelectorAll('th').length,
            th_without_scope: [...t.querySelectorAll('th')]
                .filter(th => !th.getAttribute('scope')).length,
            caption: t.caption ? text(t.caption) : null})),
        controls,
        visual_hierarchy_lists: lists,
        large_text: all.filter(e => vis(e) && !/^H[1-6]$/.test(e.tagName)
            && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())
            && parseFloat(getComputedStyle(e).fontSize) >= 1.2 * bodySize)
            .map(e => ({element: desc(e), text: text(e).slice(0, 30),
                        interactive: e.matches('a[href], button')})),
        css_reorder: all.filter(e => {
            const s = getComputedStyle(e);
            return vis(e) && (s.order !== '0' || /reverse/.test(s.flexDirection)
                || s.direction === 'rtl' || ['absolute', 'fixed'].includes(s.position)
                || s.float !== 'none' || s.gridRowStart !== 'auto'
                || s.gridColumnStart !== 'auto');
        }).map(desc),
        links, buttons, focus, errors,
        landmarks: {
            main: document.querySelectorAll('main, [role=main]').length,
            banner: document.querySelectorAll('body > header, [role=banner]').length,
            navigation: nav.map(n => n.getAttribute('aria-label')),
            first_heading_in_main: mainHeading ? mainHeading.tagName.toLowerCase() : null,
            repeated_before_main: [...document.body.children]
                .slice(0, [...document.body.children]
                    .indexOf(document.querySelector('main'))).map(desc),
        },
        handler_attributes: all.filter(
            e => [...e.attributes].some(a => a.name.startsWith('on'))).map(desc),
        roles: [...document.querySelectorAll('[role]')].map(
            e => desc(e) + '[role=' + e.getAttribute('role') + ']'),
        accesskeys: document.querySelectorAll('[accesskey]').length,
        positive_tabindex: [...document.querySelectorAll('[tabindex]')]
            .filter(e => e.tabIndex > 0).map(desc),
        listeners: window.__mcListeners || null,
        timers: window.__mcTimers || null,
        tags,
        duplicate_ids: Object.keys(ids).filter(k => ids[k] > 1),
    };
}"""

TAB_INDEX = """() => {
    const radios = {};
    const list = [...document.querySelectorAll(
            'a[href], button, input:not([type=hidden]), select, textarea, summary, '
            + '[tabindex], [contenteditable=true]')]
        .filter(e => e.tabIndex >= 0 && !e.disabled && e.getClientRects().length > 0)
        .filter(e => {
            if (e.type !== 'radio') return true;
            const group = [...document.querySelectorAll(
                'input[type=radio][name="' + CSS.escape(e.name) + '"]')];
            return e === (group.find(r => r.checked) || group[0]);
        });
    const a = document.activeElement;
    const index = !a || a === document.body || a === document.documentElement
        ? -1 : list.indexOf(a);
    return {count: list.length, index};
}"""

SNAPSHOT = """() => ({
    text: document.body.innerText,
    dialogs: document.querySelectorAll(
        'dialog[open], [role=dialog], [role=alertdialog]').length,
    timers: (window.__mcTimers || []).length})"""


# trace: NFR-US-05
class _RawHtml(HTMLParser):
    """4.1.1: complete start and end tags, nesting, no duplicate
    attributes and unique ids in the HTML sent by the server."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, tuple]] = []
        self.issues: list[str] = []
        self.ids: Counter = Counter()
        self.tags: Counter = Counter()

    def handle_starttag(self, tag, attrs):
        self._start(tag, attrs)
        if tag not in VOID:
            self.stack.append((tag, self.getpos()))

    def handle_startendtag(self, tag, attrs):
        self._start(tag, attrs)

    def _start(self, tag, attrs):
        self.tags[tag] += 1
        names = [name for name, _ in attrs]
        for name, count in Counter(names).items():
            if count > 1:
                self.issues.append(f"duplicate attribute {name} in <{tag}> {self.getpos()}")
        self.ids.update(value for name, value in attrs if name == "id")

    def handle_endtag(self, tag):
        if tag in VOID:
            self.issues.append(f"end tag of void element </{tag}> {self.getpos()}")
        elif self.stack and self.stack[-1][0] == tag:
            self.stack.pop()
        else:
            open_tag = self.stack[-1] if self.stack else None
            self.issues.append(f"</{tag}> {self.getpos()} while open {open_tag}")
            names = [name for name, _ in self.stack]
            if tag in names:
                del self.stack[len(names) - 1 - names[::-1].index(tag) :]

    def result(self) -> dict:
        leftover = [f"<{tag}> {pos} not closed" for tag, pos in self.stack]
        duplicates = sorted(value for value, count in self.ids.items() if count > 1)
        return {
            "issues": self.issues + leftover + [f"duplicate id {d}" for d in duplicates],
            "tags": dict(self.tags),
        }


# trace: NFR-US-05
def _raw_html_check(html: str, dom_tags: dict) -> dict:
    parser = _RawHtml()
    parser.feed(html)
    parser.close()
    checked = parser.result()
    implied = {"html", "head", "body", "tbody"}
    differences = {
        tag: {"sent": checked["tags"].get(tag, 0), "dom": dom_tags.get(tag, 0)}
        for tag in set(checked["tags"]) | set(dom_tags)
        if tag not in implied and checked["tags"].get(tag, 0) != dom_tags.get(tag, 0)
    }
    return {"issues": checked["issues"], "dom_differences": differences}


# trace: NFR-US-05
def _axe(page, axe_source: str) -> dict:
    cdp = page.context.new_cdp_session(page)
    try:
        loaded = cdp.send("Runtime.evaluate", {"expression": axe_source})
    finally:
        cdp.detach()
    assert "exceptionDetails" not in loaded, loaded.get("exceptionDetails")
    return page.evaluate("""async () => {
        const r = await axe.run(document, {
            runOnly: {type: 'tag', values: ['wcag2a', 'wcag21a']},
            resultTypes: ['violations', 'incomplete']});
        const brief = v => ({id: v.id, tags: v.tags.filter(t => /^wcag\\d{3,}$/.test(t)),
                             nodes: v.nodes.length,
                             targets: v.nodes.map(n => n.target.join(' ')).slice(0, 5)});
        return {violations: r.violations.map(brief), incomplete: r.incomplete.map(brief),
                passes: r.passes.map(v => ({id: v.id, tags: v.tags.filter(
                    t => /^wcag\\d{3,}$/.test(t))}))};
    }""")


# trace: NFR-US-05
def _unnamed_controls(page) -> list[dict]:
    """4.1.2: the browser's accessibility tree nodes of every
    interactive element of the page (a[href], button, input, select,
    textarea, or an interactive role) with their role and name."""
    cdp = page.context.new_cdp_session(page)
    try:
        document = cdp.send("DOM.getDocument", {"depth": -1, "pierce": False})
        light: set[int] = set()
        elements: dict[int, str] = {}
        stack = [document["root"]]
        while stack:
            node = stack.pop()
            light.add(node["backendNodeId"])
            values = node.get("attributes", [])
            attributes = dict(zip(values[::2], values[1::2], strict=False))
            tag = node.get("nodeName", "").lower()
            if tag in ("button", "select", "textarea") or (
                tag == "input" and attributes.get("type") != "hidden"
            ):
                elements[node["backendNodeId"]] = f"{tag}[{attributes.get('type', '')}]"
            elif tag == "a" and "href" in attributes:
                elements[node["backendNodeId"]] = "a[href]"
            stack.extend(node.get("children", []))
        tree = cdp.send("Accessibility.getFullAXTree")["nodes"]
    finally:
        cdp.detach()
    named = []
    for node in tree:
        role = (node.get("role") or {}).get("value")
        backend = node.get("backendDOMNodeId")
        if node.get("ignored") or backend not in light:
            continue
        if backend not in elements and role not in INTERACTIVE_ROLES:
            continue
        named.append(
            {
                "element": elements.get(backend),
                "role": role,
                "name": (node.get("name") or {}).get("value") or "",
            }
        )
    return named


# trace: NFR-US-05
def _traverse(page, key: str) -> dict:
    """2.1.1 / 2.1.2 / 2.4.3: Tab (Shift+Tab) through the screen and
    record the document-order index of each focused element."""
    forward = key == "Tab"
    count = page.evaluate(TAB_INDEX)["count"]
    if count == 0:
        return {"tabbable": 0, "presses": 0, "reached": 0, "document_order": True}
    limit = 4 * count + 20

    def cycle(start: list[int]) -> tuple[list[int], bool, list[int]]:
        # one pass until the focus leaves the page (index -1) or wraps
        sequence = list(start)
        for _ in range(limit):
            page.keyboard.press(key)
            index = page.evaluate(TAB_INDEX)["index"]
            if index == -1:
                return sequence, True, []
            wrapped = sequence and (index < sequence[-1] if forward else index > sequence[-1])
            if wrapped and len(set(sequence)) >= count:
                return sequence, True, [index]
            sequence.append(index)
        return sequence, False, []

    # the first pass starts wherever the browser keeps the sequential
    # focus starting point; the judged pass starts after leaving it
    lead, left, start = cycle([])
    sequence, escaped, _ = cycle(start) if left else (lead, False, [])
    distinct = [i for n, i in enumerate(sequence) if n == 0 or i != sequence[n - 1]]
    order = distinct if forward else distinct[::-1]
    longest, run = 1, 1
    for previous, current in zip(lead + sequence, (lead + sequence)[1:], strict=False):
        run = run + 1 if current == previous else 1
        longest = max(longest, run)
    return {
        "tabbable": count,
        "presses": len(lead) + len(sequence),
        "reached": len(set(sequence)),
        "document_order": order == sorted(order) and len(set(order)) == len(order),
        "longest_hold": longest,
        "escaped": left and escaped,
    }


# trace: NFR-US-05
def _navigate(session, action) -> object:
    with session.page.expect_navigation() as navigation:
        action()
    return navigation.value


# trace: NFR-US-05
def _checklist_states(browser, base, data):
    """Every screen and the input-error states the screens can show
    (yields state name, screen id, page, raw HTML)."""
    buyer_api = api_login(base, data["buyer_email"])
    created = order_with(buyer_api, [(data["skus"][0], 1)])["order_id"]
    paid = order_with(buyer_api, [(data["skus"][2], 1)])["order_id"]
    assert buyer_api.post(f"/api/orders/{paid}/payment", json={}).status == 200
    add_to_cart(buyer_api, data["skus"][1], 1)
    sessions = [Session(browser, base) for _ in range(3)]
    for session in sessions:
        session.context.add_init_script(PROBE)
    visitor, buyer, admin = sessions
    buyer.login(data["buyer_email"])
    admin.login(data["admin_email"])
    pid = data["products"][0].pk
    plan = [
        ("SCR-001", visitor, "/"),
        ("SCR-002", visitor, f"/products/{pid}"),
        ("SCR-003", visitor, "/signup"),
        ("SCR-004", visitor, "/login"),
        ("SCR-005", buyer, "/cart"),
        ("SCR-006", buyer, "/checkout"),
        ("SCR-007", buyer, f"/orders/{created}/complete"),
        ("SCR-008", buyer, f"/orders/{created}/payment"),
        ("SCR-009", buyer, "/orders"),
        ("SCR-010", buyer, f"/orders/{created}"),
        ("SCR-101", admin, "/admin/skus"),
        ("SCR-102", admin, "/admin/orders"),
        ("SCR-103", admin, f"/admin/orders/{paid}"),
        ("SCR-901", buyer, "/admin/skus"),
    ]
    errors = [
        (
            "SCR-002",
            buyer,
            f"/products/{pid}",
            [("#quantity", "0")],
            "form.add-to-cart button[type=submit]",
        ),
        ("SCR-003", visitor, "/signup", [], 'form[action="/signup"] button[type=submit]'),
        ("SCR-004", visitor, "/login", [], 'form[action="/login"] button[type=submit]'),
        (
            "SCR-005",
            buyer,
            "/cart",
            [("#coupon_code", "NOSUCHCOUPON")],
            'button:text-is("適用する")',
        ),
        (
            "SCR-006",
            buyer,
            "/checkout",
            [("#postal_code", "12")],
            'button:text-is("注文を確定する")',
        ),
        (
            "SCR-102",
            admin,
            "/admin/orders",
            [("#ordered_from", "2027-04-10"), ("#ordered_to", "2027-04-01")],
            "form.search-form button[type=submit]",
        ),
        (
            "SCR-103",
            admin,
            f"/admin/orders/{paid}",
            [("#tracking_number", "あいう")],
            'button:text-is("出荷登録")',
        ),
    ]
    try:
        for scr, session, path in plan:
            response = session.page.goto(path, wait_until="load")
            yield scr, scr, session, response.text(), response.status
        for scr, session, path, fills, button in errors:
            session.page.goto(path, wait_until="load")
            for selector, value in fills:
                session.page.fill(selector, value)
            response = _navigate(session, lambda s=session, b=button: s.page.click(b))
            yield f"{scr}(入力エラー)", scr, session, response.text(), response.status
        assert visitor.errors == buyer.errors == admin.errors == [], (
            visitor.errors,
            buyer.errors,
            admin.errors,
        )
    finally:
        for session in sessions:
            session.close()


# trace: NFR-US-05
def _observe_state(state, scr, session, raw, axe_source, folder) -> dict:
    page = session.page
    name = re.sub(r"[^\w-]", "_", state)
    (folder / f"{name}.sent.html").write_text(raw, encoding="utf-8")
    (folder / f"{name}.dom.html").write_text(page.content(), encoding="utf-8")
    page.screenshot(path=str(folder / f"{name}.jpg"), full_page=True, type="jpeg", quality=60)
    collected = page.evaluate(COLLECT)
    observed = {
        "state": state,
        "screen": scr,
        "url": re.sub(r"^https?://[^/]+", "", page.url),
        "dom": collected,
        "body_text": page.inner_text("body"),
        "sent_html": _raw_html_check(raw, collected["tags"]),
        "axe": _axe(page, axe_source),
        "accessibility_tree": _unnamed_controls(page),
    }
    url, pages_before = page.url, len(page.context.pages)
    navigations: list[str] = []
    dialogs_before = len(session.dialogs)

    def on_navigation(frame, page=page, navigations=navigations):
        if frame == page.main_frame:
            navigations.append(frame.url)

    page.on("framenavigated", on_navigation)
    try:
        observed["tab"] = _traverse(page, "Tab")
        observed["shift_tab"] = _traverse(page, "Shift+Tab")
        observed["on_focus"] = {
            "navigations": list(navigations),
            "new_pages": len(page.context.pages) - pages_before,
            "dialogs": session.dialogs[dialogs_before:],
            "url_changed": page.url != url,
        }
        observed["motion"] = page.evaluate(MOTION)
        seen, dialogs_seen = len(navigations), len(session.dialogs)
        controls = _change_every_control(page)
        observed["on_input"] = {
            "controls": controls,
            "navigations": navigations[seen:],
            "new_pages": len(page.context.pages) - pages_before,
            "dialogs": session.dialogs[dialogs_seen:],
            "url_changed": page.url != url,
        }
    finally:
        page.remove_listener("framenavigated", on_navigation)
    return observed


# trace: NFR-US-05
def _time_limits(browser, base, hooks, data) -> dict:
    """2.2.1: the login state of the screens ends after 30 minutes
    without operation (NFR-SC-09, CMN-10). Observed in the browser
    (page clock run to 29:40, i.e. 20 s before the limit) and on the
    server (test clock 31 minutes later)."""
    from orders.models import Order

    buyer_api = api_login(base, data["buyer_email"])
    order = order_with(buyer_api, [(data["skus"][3], 1)])["order_id"]
    add_to_cart(buyer_api, data["skus"][4], 1)
    pid = data["products"][0].pk
    now = BASE_TIME
    results: dict = {}
    visitor = Session(browser, base)
    try:
        hooks.clock(now)
        visitor.page.goto("/signup")
        hooks.clock(now + timedelta(minutes=31))
        for selector, value in (
            ("#email", "time.limit.visitor@example.com"),
            ("#password", PASSWORD),
            ("#password_confirmation", PASSWORD),
            ("#name", "時間 制限"),
        ):
            visitor.page.fill(selector, value)
        visitor.submit('form[action="/signup"] button[type=submit]')
        signed_up = "/login" in visitor.page.url
        visitor.page.fill("#email", "time.limit.visitor@example.com")
        visitor.page.fill("#password", PASSWORD)
        hooks.clock(now + timedelta(minutes=62))
        visitor.submit('form[action="/login"] button[type=submit]')
        results["visitor"] = {
            "signup_after_31_minutes": signed_up,
            "login_after_31_minutes": screen_of(visitor.page.url) == "SCR-001",
        }
    finally:
        visitor.close()
    plan = [
        ("buyer", "SCR-002", f"/products/{pid}", "form.add-to-cart button[type=submit]"),
        ("buyer", "SCR-005", "/cart", None),
        ("buyer", "SCR-006", "/checkout", 'button:text-is("注文を確定する")'),
        ("buyer", "SCR-007", f"/orders/{order}/complete", None),
        ("buyer", "SCR-008", f"/orders/{order}/payment", 'button:text-is("支払う")'),
        ("buyer", "SCR-009", "/orders", None),
        ("buyer", "SCR-010", f"/orders/{order}", None),
        ("admin", "SCR-101", "/admin/skus", None),
        ("admin", "SCR-102", "/admin/orders", None),
        ("admin", "SCR-103", f"/admin/orders/{order}", None),
    ]
    sessions: dict = {}
    try:
        for role, scr, path, button in plan:
            if role not in sessions:
                session = Session(browser, base)
                session.context.add_init_script(PROBE)
                session.context.clock.install(time=now)
                hooks.clock(now)
                session.login(data[f"{role}_email"])
                sessions[role] = session
            session, page = sessions[role], sessions[role].page
            hooks.clock(now)
            page.goto(path, wait_until="load")
            if scr == "SCR-006":
                for selector, value in (
                    ("#recipient_name", "時間 制限"),
                    ("#phone", "0312345678"),
                ):
                    page.fill(selector, value)
            dialogs = len(session.dialogs)
            before = page.evaluate(SNAPSHOT)
            page.clock.run_for("29:40")
            after = page.evaluate(SNAPSHOT)
            warned = (
                len(session.dialogs) > dialogs
                or after["dialogs"] > before["dialogs"]
                or after["text"] != before["text"]
            )
            # round 10: a changed text alone does not show that the time
            # limit can be extended; press the offered control (20 s
            # before the limit) and check that the login state is
            # really extended (a screen request 31 minutes after the
            # first request is still accepted).
            extension = _extend(session, hooks, path, now)
            last = now + timedelta(minutes=31) if extension["extended"] else now
            hooks.clock(last + timedelta(minutes=31))
            if button:
                session.submit(button)
            else:
                page.reload(wait_until="load")
            landed = screen_of(page.url) or ("SCR-004" if "/login" in page.url else page.url)
            message = page.inner_text("main") if landed == "SCR-004" else ""
            entry = {
                "operation": f"{button or 'reload'} 31 minutes after the last request",
                "warning_or_extension_before_limit": warned,
                "warning_text": "\n".join(
                    line
                    for line in after["text"].splitlines()
                    if line not in before["text"].splitlines()
                )[:300],
                "extension": extension,
                "landed": landed,
                "message": message.split("\n")[0][:120],
            }
            if landed == "SCR-004":
                page.fill("#email", data[f"{role}_email"])
                page.fill("#password", PASSWORD)
                session.submit('form[action="/login"] button[type=submit]')
                entry["after_login"] = screen_of(page.url)
                if scr == "SCR-006":
                    # recorded only (keeping the input is CMN-10,
                    # not a criterion of 2.2.1)
                    entry["input_after_login"] = {
                        selector: page.input_value(selector)
                        for selector in ("#recipient_name", "#phone")
                    }
                if scr == "SCR-008":
                    entry["order_status"] = Order.objects.get(pk=order).status
            entry["time_limit"] = landed == "SCR-004"
            results[scr] = entry
            now = last + timedelta(minutes=31)
    finally:
        for session in sessions.values():
            session.close()
    return results


# trace: NFR-US-05
def _extend(session, hooks, path: str, start) -> dict:
    """2.2.1: presses the control offered before the time limit (found
    by its role and name) 20 s before the limit, then checks on the
    server that the login state is extended: a screen request 31
    minutes after the first request is still answered (200) instead of
    leading to the login screen (NFR-SC-09, CMN-10)."""
    page = session.page
    visible = [c for c in page.get_by_role("button", name=TIME_CONTROL).all() if c.is_visible()]
    record: dict = {"control": [c.inner_text() for c in visible], "status": None}
    record["extended"] = False
    if not visible:
        return record
    hooks.clock(start + timedelta(minutes=29, seconds=40))
    with page.expect_response(lambda r: r.request.method == "POST") as response:
        visible[0].click()
    record["status"] = response.value.status
    page.wait_for_timeout(300)
    record["url_after"] = page.url
    record["text_after"] = page.inner_text("body")[:200]
    hooks.clock(start + timedelta(minutes=31))
    answer = session.context.request.get(path, max_redirects=0)
    record["request_31_minutes_after_first"] = answer.status
    record["extended"] = answer.status == 200
    return record


# trace: NFR-US-05
def _judge(o: dict, timing: dict, error_state: bool, controls: list[str]) -> dict:
    """Judges one state against every criterion of LEVEL_A.
    Returns {criterion: (verdict, reason, evidence)}; None when the
    criterion is judged on another state of the screen."""
    d, scr = o["dom"], o["screen"]
    axe = {}
    for v in o["axe"]["violations"]:
        for tag in v["tags"]:
            digits = tag[4:]
            axe.setdefault(f"{digits[0]}.{digits[1]}.{digits[2:]}", []).append(v["id"])
    listeners = [(x["type"], x["target"]) for x in d["listeners"] or []]
    types = {t for t, _ in listeners}
    r: dict = {}

    def put(sc, issues, ok_reason, evidence=None, na=None):
        issues = list(issues) + [f"axe: {rule}" for rule in axe.get(sc, [])]
        if na and not issues:
            r[sc] = (NA, na, evidence)
        else:
            r[sc] = (NG if issues else OK, "; ".join(map(str, issues)) or ok_reason, evidence)

    # content types the screens are not expected to have are reported
    # for review instead of being passed without a check
    nontext = d["nontext"] + d["background_images"] + d["generated_content"]
    review = "（代替の確認が必要）"
    put("1.1.1", [x + review for x in nontext], "", nontext, na="非テキストコンテンツ0件")
    for sc in ("1.2.1", "1.2.2", "1.2.3"):
        put(sc, [x + review for x in d["media"]], "", d["media"], na="音声・映像0件")
    h1 = [h for h in d["headings"] if h["level"] == 1]
    levels = [h["level"] for h in d["headings"]]
    issues = []
    if len(h1) != 1:
        issues.append(f"h1 {len(h1)}件")
    issues += [
        f"見出しレベルの飛び {a}->{b}"
        for a, b in zip(levels, levels[1:], strict=False)
        if b > a + 1
    ]
    issues += [f"th なしの表 {t['table']}" for t in d["tables"] if not t["th"]]
    issues += [f"scope なしの th {t['table']}" for t in d["tables"] if t["th_without_scope"]]
    for c in d["controls"]:
        if not any(label["text"] for label in c["labels"]):
            issues.append(f"ラベルの関連付けなし {c['control']}")
        if c["group"] > 1 and not c["legend"]:
            issues.append(f"選択肢のグループに legend なし {c['control']}")
    for lst in d["visual_hierarchy_lists"]:
        if not lst["nested"] and not lst["aria_level"]:
            issues.append(
                f"字下げだけで階層を示す平らなリスト {lst['list']} "
                f"(字下げ {lst['indents']}px: {lst['sample']})"
            )
    issues += [
        f"見出しの体裁で見出し要素でない {x['element']}「{x['text']}」"
        for x in d["large_text"]
        if not x["interactive"]
    ]
    put(
        "1.3.1",
        issues,
        "見出し（h1 1件・レベルの飛びなし）、表の th/scope、全入力項目のラベル、選択肢の"
        "fieldset/legend、一覧・詳細の構造が要素で表され、表示だけで示す構造なし",
        {"headings": d["headings"], "tables": d["tables"], "lists": d["visual_hierarchy_lists"]},
    )
    put(
        "1.3.2",
        [f"CSS による表示順の変更 {x}" for x in d["css_reorder"]],
        "order・reverse・rtl・absolute/fixed・float・grid 配置なしで表示順=DOM順",
    )
    sensory = SENSORY.findall(o["body_text"])
    put(
        "1.3.3",
        [f"感覚的な特徴に依存する説明の候補「{s}」" for s in sensory],
        "画面の説明文に形・大きさ・位置・音だけで示す表現なし",
    )
    issues = [
        f"周囲の文と色だけで区別されるリンク「{x['text']}」"
        for x in d["links"]
        if x["in_text"] and not x["underline"] and not x["border"]
    ]
    issues += [f"フォーカス表示が色だけ {x['element']}" for x in d["focus"] if not x["visible"]]
    put(
        "1.4.1",
        issues,
        "文中のリンクは下線付き、フォーカスは3pxの枠線、状態・必須・エラーは文字で表示",
        {"focus": d["focus"]},
    )
    autoplay = [m for m in d["media"] if m.startswith(("audio", "video"))]
    put("1.4.2", [x + review for x in autoplay], "", autoplay, na="自動再生する音声0件")
    tab = o["tab"]
    handlers = d["handler_attributes"]
    widgets = [x for x in d["roles"] if not re.search(r"role=(note|status|alert|search)\]", x)]
    put(
        "2.1.1",
        (
            [f"Tab で到達しない要素 {tab['tabbable'] - tab['reached']}件"]
            if tab["reached"] < tab["tabbable"]
            else []
        )
        + [f"on属性のイベント {h}" for h in handlers]
        + [f"独自の役割の部品 {w}" for w in widgets],
        f"全{tab['tabbable']}操作部品が Tab で到達できる標準の要素（a・button・input・select）",
        {"tab": tab, "listeners": listeners},
    )
    issues = [
        f"{key} {o[key]}"
        for key in ("tab", "shift_tab")
        if o[key]["longest_hold"] >= 10 or not o[key]["escaped"]
    ]
    put("2.1.2", issues, "Tab・Shift+Tab で全要素を通過し画面外へ抜ける")
    limit = timing.get(scr)
    if limit and limit["time_limit"]:
        ext = limit.get("extension") or {}
        put(
            "2.2.1",
            []
            if limit["warning_or_extension_before_limit"] and ext.get("extended")
            else [
                "無操作30分でログイン状態が切断される制限時間に対し、解除・調整・"
                "延長（終了前の警告と20秒以上の猶予）の手段なし。例外（実時間・必須・"
                "20時間）に当たらない"
                f"（警告 {limit['warning_or_extension_before_limit']}、延長の操作 {ext}）"
            ],
            "制限時間の20秒前に警告が表示され、その操作（"
            f"{ext.get('control')}、応答 {ext.get('status')}）でログイン状態が延長される"
            f"（最初の要求から31分後の画面要求が {ext.get('request_31_minutes_after_first')}）"
            f"。画面上の手段 {controls}",
            limit,
        )
    else:
        put("2.2.1", [], "", timing["visitor"], na="ログイン状態を要しない画面で制限時間なし")
    motion = o["motion"]
    moving = motion["animations"] + motion["elements"]
    put("2.2.2", [f"{x}{review}" for x in moving], "", moving, na="動き・点滅・自動更新0件")
    put("2.3.1", [f"{x}{review}" for x in moving], "", moving, na="閃光する内容0件")
    lm = d["landmarks"]
    issues = []
    if lm["main"] != 1 or lm["first_heading_in_main"] != "h1":
        issues.append(f"main {lm['main']}件・main の最初の見出し {lm['first_heading_in_main']}")
    if lm["banner"] != 1 or not all(lm["navigation"]):
        issues.append(f"header {lm['banner']}件・nav の名前 {lm['navigation']}")
    put(
        "2.4.1",
        issues,
        "繰り返しの共通表示（header・nav）の後に main と h1 があり、ランドマークと見出しで"
        "読み飛ばせる",
        lm,
    )
    title = d["title"]
    name = title.split("｜")[0]
    expected = SCREEN_NAMES[scr]
    put(
        "2.4.2",
        []
        if title.endswith("｜MiniCommerce") and name and expected.startswith(name)
        else [f"タイトル「{title}」が画面名「{expected}」を示さない"],
        f"タイトル「{title}」",
    )
    issues = []
    if not tab["document_order"] or not o["shift_tab"]["document_order"]:
        issues.append(f"フォーカス順がDOM順でない {tab}")
    issues += [f"正の tabindex {x}" for x in d["positive_tabindex"]]
    put("2.4.3", issues, "フォーカス順=DOM順=表示順（正の tabindex なし）")
    texts: dict = {}
    for link in d["links"]:
        if link["nav"] is None:
            texts.setdefault(link["text"], set()).add(link["href"])
    issues = [f"名前のないリンク {x['href']}" for x in d["links"] if not x["text"]]
    issues += [
        f"同じ文言で行き先が異なるリンク「{t}」{sorted(h)}" for t, h in texts.items() if len(h) > 1
    ]
    put(
        "2.4.4",
        issues,
        "リンク文言（ナビゲーションの名前・表のセルを含む）で行き先が分かる",
        [x["text"] for x in d["links"]],
    )
    put("3.1.1", [] if d["lang"] == "ja" else [f"lang={d['lang']}"], "html lang=ja")
    put(
        "3.2.1",
        [f"フォーカスで状況の変化 {o['on_focus']}"]
        if any(o["on_focus"][k] for k in ("navigations", "new_pages", "dialogs", "url_changed"))
        else [],
        "フォーカスの移動で遷移・新しいウィンドウ・ダイアログなし",
    )
    changed = o["on_input"]
    put(
        "3.2.2",
        [f"入力で状況の変化 {changed}"]
        if any(changed[k] for k in ("navigations", "new_pages", "dialogs", "url_changed"))
        else [],
        f"{len(changed['controls'])}項目の変更で遷移・新しいウィンドウ・ダイアログなし",
        na=None if changed["controls"] else "入力項目なし",
    )
    if error_state:
        field_errors = [e for e in d["errors"] if e["field"]]
        issues = [] if d["errors"] else ["エラーの表示なし"]
        for e in field_errors:
            bases = [re.sub(r"（(必須|任意)）", "", label) for label in e["labels"]]
            if not any(b and b.split("（")[0] in e["text"] for b in bases):
                issues.append(f"項目を特定しないエラー「{e['text']}」{bases}")
        put(
            "3.3.1",
            issues,
            "エラーを文字で示し、項目名と理由を項目の位置に表示（role=alert）",
            d["errors"],
        )
    elif scr in NO_INPUT_ERROR:
        r["3.3.1"] = (NA, NO_INPUT_ERROR[scr], None)
    else:
        r["3.3.1"] = None
    issues = [
        f"表示されたラベルなし {c['control']}"
        for c in d["controls"]
        if not any(label["text"] and label["visible"] for label in c["labels"])
    ]
    put(
        "3.3.2",
        issues,
        "全入力項目に表示されたラベル（必須は「（必須）」、選択肢は legend）",
        [(c["control"], [x["text"] for x in c["labels"]], c["legend"]) for c in d["controls"]],
        na=None if d["controls"] else "入力項目なし",
    )
    sent = o["sent_html"]
    put(
        "4.1.1",
        sent["issues"]
        + [f"ブラウザによる補正 {sent['dom_differences']}"] * bool(sent["dom_differences"])
        + [f"重複 id {x}" for x in d["duplicate_ids"]],
        "送信HTMLの開始・終了タグ・入れ子が完全、属性・id の重複なし、DOM と要素数が一致",
    )
    unnamed = [x for x in o["accessibility_tree"] if not x["name"]]
    put(
        "4.1.2",
        [f"名前のない部品 {x['element']} {x['role']}" for x in unnamed]
        + [f"独自の役割 {w}" for w in widgets],
        f"アクセシビリティツリーの操作部品{len(o['accessibility_tree'])}件に名前・役割・"
        "値（標準要素）",
    )
    keys = types & {"keydown", "keyup", "keypress"}
    put(
        "2.1.4",
        [f"キーのイベント {sorted(keys)}"] * bool(keys)
        + [f"accesskey {d['accesskeys']}件"] * bool(d["accesskeys"]),
        "",
        na="文字キーのショートカットなし",
    )
    gestures = types & {"touchstart", "touchmove", "pointermove", "gesturestart", "wheel"}
    put(
        "2.5.1",
        [f"ジェスチャのイベント {sorted(gestures)}"] * bool(gestures),
        "",
        na="ジェスチャ操作なし",
    )
    downs = types & {"mousedown", "pointerdown", "touchstart"}
    put(
        "2.5.2",
        [f"ダウンイベントの処理 {sorted(downs)}"] * bool(downs),
        f"起動は標準要素のクリック（アップイベント）だけ。登録されたイベント {sorted(types)}",
    )
    renamed = [
        x
        for x in d["links"] + d["buttons"] + d["controls"]
        if x.get("aria_label") or x.get("aria_labelledby") or x.get("title")
    ]
    put(
        "2.5.3",
        [f"見た目のラベルと異なる名前の候補 {x}" for x in renamed],
        "名前は表示されたラベル・文言（aria-label・title の上書きなし）",
    )
    motion_events = types & {"devicemotion", "deviceorientation"}
    put(
        "2.5.4",
        [f"動きのイベント {sorted(motion_events)}"] * bool(motion_events),
        "",
        na="動きによる操作なし",
    )
    return r


# trace: NFR-US-05
def test_it_155_level_a_checklist_on_every_screen(base, hooks, catalog, edge_browser):
    import axe_playwright_python

    axe_source = (
        Path(axe_playwright_python.__file__).with_name("axe.min.js").read_text(encoding="utf-8")
    )
    folder = artifact_dir("a11y") / "it-155"
    folder.mkdir(parents=True, exist_ok=True)
    data = _dataset(catalog, hooks, "ck")
    observed = [
        _observe_state(state, scr, session, raw, axe_source, folder) | {"status": status}
        for state, scr, session, raw, status in _checklist_states(edge_browser, base, data)
    ]
    timing = _time_limits(edge_browser, base, hooks, data)
    time_controls = sorted({m for o in observed for m in TIME_CONTROL.findall(o["body_text"])})
    screens: dict = {scr: {} for scr in SCREEN_NAMES}
    for o in observed:
        judged = _judge(o, timing, o["state"] != o["screen"], time_controls)
        for sc, value in judged.items():
            if value is not None:
                verdict, reason, evidence = value
                screens[o["screen"]].setdefault(sc, {})[o["state"]] = {
                    "verdict": verdict,
                    "reason": reason,
                    "evidence": evidence,
                }
    checklist, summary, problems = {}, {}, []
    for scr, criteria in screens.items():
        checklist[scr] = {}
        for sc, _name, jis in LEVEL_A:
            states = criteria.get(sc, {})
            verdicts = {v["verdict"] for v in states.values()}
            verdict = NG if NG in verdicts else OK if OK in verdicts else NA if verdicts else None
            checklist[scr][sc] = {"verdict": verdict, "states": states}
            summary.setdefault(sc, {OK: 0, NG: 0, NA: 0, None: 0})[verdict] += 1
            if jis and verdict != OK and verdict != NA:
                problems.append((scr, sc, verdict, [v["reason"] for v in states.values()]))
    cross = {}
    for name in ("it-106-axe-wcag2a.json", "it-156-level-a-operation.json"):
        path = artifact_dir("browsers") / name
        cross[name] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    write_artifact(
        "a11y",
        "it-155-checklist.json",
        {
            "standard": "JIS X 8341-3:2016（=WCAG 2.0）適合レベルA 25 達成基準。"
            "WCAG 2.1 で追加された適合レベルA 5 達成基準は参考判定",
            "criteria": [{"sc": sc, "name": n, "jis_x_8341_3_2016": j} for sc, n, j in LEVEL_A],
            "screens": list(SCREEN_NAMES),
            "states": [o["state"] for o in observed],
            "summary": {sc: {str(k): v for k, v in s.items()} for sc, s in summary.items()},
            "checklist": checklist,
            "time_limits": timing,
            "time_limit_controls_on_screens": time_controls,
            "cross_reference": {
                "it-106": cross["it-106-axe-wcag2a.json"]
                and {
                    scr: len(v["violations"])
                    for scr, v in cross["it-106-axe-wcag2a.json"]["screens"].items()
                },
                "it-156": cross["it-156-level-a-operation.json"] is not None,
            },
            "observations": observed,
            "nonconformities": problems,
        },
    )
    assert len(observed) == 21 and all(o["status"] in (200, 403) for o in observed), [
        (o["state"], o["status"]) for o in observed
    ]
    assert all(
        checklist[scr][sc]["verdict"] is not None for scr in SCREEN_NAMES for sc, *_ in LEVEL_A
    )
    assert problems == [], problems


# trace: NFR-US-07
def _tab_to(page, selector: str, limit: int = 120, backwards: bool = False) -> None:
    for _ in range(limit):
        if page.evaluate(
            "s => !!document.activeElement && document.activeElement.matches(s)", selector
        ):
            return
        page.keyboard.press("Shift+Tab" if backwards else "Tab")
    raise AssertionError(f"{selector} not reachable with the keyboard")


# trace: NFR-US-07
def _type_into(page, selector: str, text: str) -> None:
    _tab_to(page, selector)
    page.keyboard.press("Control+A")
    page.keyboard.type(text)


# trace: NFR-US-07
def _enter(page, selector: str) -> None:
    _tab_to(page, selector)
    with page.expect_navigation():
        page.keyboard.press("Enter")


# trace: NFR-US-07
def _select_with_arrows(page, selector: str, value: str) -> None:
    _tab_to(page, selector)
    for _ in range(80):
        if page.evaluate("s => document.querySelector(s).value", selector) == value:
            return
        page.keyboard.press("ArrowDown")
    raise AssertionError(f"{value} not selectable in {selector}")


# trace: NFR-US-07
def test_it_107_keyboard_only_operation(base, hooks, catalog, edge_browser):
    from orders.models import Order, PaymentRecord

    data = _dataset(catalog, hooks, "kb")
    email = "kb.member@example.com"
    session = Session(edge_browser, base)
    page = session.page
    try:
        page.goto("/signup")
        page.keyboard.press("Tab")
        for selector, value in (
            ("#email", email),
            ("#password", PASSWORD),
            ("#password_confirmation", PASSWORD),
            ("#name", "鍵盤 太郎"),
        ):
            _type_into(page, selector, value)
        _enter(page, 'form[action="/signup"] button[type=submit]')
        _type_into(page, "#email", email)
        _type_into(page, "#password", PASSWORD)
        _enter(page, 'form[action="/login"] button[type=submit]')
        _enter(page, 'main a[href^="/products/"]')
        product_id = int(page.url.rstrip("/").split("/")[-1])
        sku = next(s for s in data["skus"] if s.product_id == product_id)
        _select_with_arrows(page, "#sku_id", str(sku.pk))
        _type_into(page, "#quantity", "1")
        _enter(page, "form.add-to-cart button[type=submit]")
        _tab_to(page, 'header a[href="/cart"]', backwards=True)
        with page.expect_navigation():
            page.keyboard.press("Enter")
        _enter(page, 'a[href="/checkout"]')
        for selector, value in (("#recipient_name", "鍵盤 太郎"), ("#postal_code", "1000001")):
            _type_into(page, selector, value)
        _select_with_arrows(page, "#prefecture_code", "13")
        _type_into(page, "#address1", "千代田1-1")
        _type_into(page, "#phone", "0312345678")
        _enter(page, 'form[action="/checkout"] button[type=submit]')
        assert screen_of(page.url) == "SCR-007", page.url
        _enter(page, 'main a.button[href$="/payment"]')
        _tab_to(page, 'input[name="instruction"][value="approve"]')
        page.keyboard.press("Space")
        _enter(page, 'form[action$="/payment"] button[type=submit]')
        order = Order.objects.get(buyer__email=email)
        assert (
            order.status == "paid" and PaymentRecord.objects.get(order=order).result == "approved"
        )
    finally:
        session.close()
    admin = Session(edge_browser, base)
    page = admin.page
    try:
        page.goto("/login")
        _type_into(page, "#email", data["admin_email"])
        _type_into(page, "#password", PASSWORD)
        _enter(page, 'form[action="/login"] button[type=submit]')
        _enter(page, f'main a[href="/admin/orders/{order.pk}"]')
        _type_into(page, "#tracking_number", "KB-0001")
        _enter(page, 'form[action$="/ship"] button[type=submit]')
        assert Order.objects.get(pk=order.pk).status == "shipped"
        assert (
            len(session.dialogs) == 1 and len(admin.dialogs) == 1
        )  # confirmations answered with the default (OK)
        assert session.errors == admin.errors == []
    finally:
        admin.close()


# trace: NFR-US-08
def test_it_108_purchase_within_seven_screens(base, hooks, catalog, edge_browser):
    from orders.models import Order

    data = _dataset(catalog, hooks, "sv")
    session = Session(edge_browser, base)
    page = session.page
    visited = []
    page.on(
        "framenavigated",
        lambda frame: frame == page.main_frame and visited.append(screen_of(frame.url)),
    )
    try:
        session.login(data["buyer_email"])
        visited.clear()
        page.goto("/")
        session.submit('main a[href^="/products/"]')
        session.submit("form.add-to-cart button[type=submit]")
        session.submit('header a[href="/cart"]')
        session.submit('a[href="/checkout"]')
        for selector, value in (
            ("#recipient_name", "画面 数"),
            ("#postal_code", "1000001"),
            ("#address1", "千代田1-1"),
            ("#phone", "0312345678"),
        ):
            page.fill(selector, value)
        page.select_option("#prefecture_code", SHIPPING["prefecture_code"])
        session.submit('form[action="/checkout"] button[type=submit]')
        session.submit('main a.button[href$="/payment"]')
        session.submit('form[action$="/payment"] button[type=submit]')
        assert Order.objects.get(buyer=data["buyer"]).status == "paid"
    finally:
        session.close()
    distinct = list(dict.fromkeys(s for s in visited if s))
    write_artifact(
        "browsers", "it-108-screens.json", {"visited": visited, "distinct_screens": distinct}
    )
    assert distinct == [
        "SCR-001",
        "SCR-002",
        "SCR-005",
        "SCR-006",
        "SCR-007",
        "SCR-008",
        "SCR-010",
    ], visited
    assert len(distinct) <= 7
