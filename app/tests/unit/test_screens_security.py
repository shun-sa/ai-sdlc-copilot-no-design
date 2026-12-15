# trace: NFR-SC-03, NFR-SC-05, NFR-SC-10, NFR-SC-19, NFR-SC-24, FR-004, FR-020
"""Screen-wide security and common display behaviour: authorization on every screen (NFR-SC-03), CSRF / XSS
(NFR-SC-05), SCR-901 without internal details (NFR-SC-10), session protection (NFR-SC-19), personal data scope
(NFR-SC-24) and the common header (FR-004 name, FR-020 cart quantity)."""

import json

import pytest
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.backends.db import SessionStore
from django.http import HttpResponse
from django.test import Client, RequestFactory

from core import screens
from core.context_processors import common_header
from core.errors import (
    AuthenticationRequired,
    BusinessError,
    NotFound,
    PaymentServiceError,
    PermissionDenied,
    SystemFailure,
)

pytestmark = pytest.mark.django_db


# trace: NFR-SC-03
@pytest.mark.parametrize(
    ("path", "role"),
    [
        ("/cart/", "buyer"),
        ("/checkout/", "buyer"),
        ("/orders/", "buyer"),
        ("/orders/1/", "buyer"),
        ("/orders/1/payment/", "buyer"),
        ("/orders/1/complete/", "buyer"),
        ("/backoffice/stock-units/", "admin"),
        ("/backoffice/orders/", "admin"),
        ("/backoffice/orders/1/", "admin"),
    ],
)
def test_every_member_screen_checks_login_and_role(make, client, screen_as, path, role):
    """[NFR-SC-03] security:
    全画面で表示内容に関係なくサーバー側で判定。未ログインはSCR-004へ、区分違いはSCR-901（権限なし403）
    """
    response = client.get(path)
    assert response.status_code == 302 and response["Location"] == "/login/"
    other = make.admin() if role == "buyer" else make.buyer()
    denied = screen_as(other).get(path)
    assert denied.status_code == 403
    assert "この画面・操作を利用する権限がありません" in denied.content.decode()


# trace: NFR-SC-05
def test_values_are_escaped_on_screens(make, client, screen_as):
    """[NFR-SC-05] security: 商品名・氏名・配送先に含まれるスクリプトは実行されない形（エスケープ）で全画面に出力する"""
    script = "<script>alert(1)</script>"
    product = make.product(name=script, description=script)
    make.unit(product)
    for content in (client.get("/").content.decode(), client.get(f"/products/{product.pk}/").content.decode()):
        assert script not in content and "&lt;script&gt;alert(1)&lt;/script&gt;" in content
    buyer = make.buyer(name=script)
    order = make.order(
        buyer,
        [(make.unit(), 1)],
        shipping={
            "recipient_name": script,
            "postal_code": "1234567",
            "prefecture_code": "13",
            "address1": script,
            "address2": "",
            "phone_number": "0312345678",
        },
    )
    admin_page = screen_as(make.admin()).get(f"/backoffice/orders/{order.pk}/").content.decode()
    assert script not in admin_page and "&lt;script&gt;" in admin_page
    buyer_page = screen_as(buyer).get(f"/orders/{order.pk}/").content.decode()
    assert script not in buyer_page


# trace: NFR-SC-05
def test_update_requests_without_csrf_token_are_rejected(make):
    """[NFR-SC-05] security: 他のサイトから送信させた（CSRFトークンのない）更新要求は拒否しデータを変更しない"""
    buyer = make.buyer()
    item = make.cart(buyer, [(make.unit(), 2)]).items.get()
    client = Client(enforce_csrf_checks=True)
    client.force_login(buyer)
    response = client.post(f"/cart/items/{item.pk}/delete/")
    assert response.status_code == 403
    item.refresh_from_db()
    assert item.quantity == 2
    login = Client(enforce_csrf_checks=True).post("/login/", {"email": buyer.email, "password": buyer.raw_password})
    assert login.status_code == 403


# trace: NFR-SC-19
def test_session_identifier_changes_at_login_and_is_not_script_readable(make, client):
    """[NFR-SC-19] security:
    ログイン前のセッション値はログイン後に未ログイン扱い（固定化防止）、セッションCookieはHttpOnly
    """
    buyer = make.buyer()
    client.get("/cart/")  # creates a pre-login session (return-to screen)
    before = client.cookies["sessionid"].value
    response = client.post("/login/", {"email": buyer.email, "password": buyer.raw_password})
    after = client.cookies["sessionid"].value
    assert before != after
    assert response.cookies["sessionid"]["httponly"] is True
    assert response.cookies["sessionid"]["samesite"] == "Lax"
    stale = Client()
    stale.cookies["sessionid"] = before
    assert stale.get("/cart/")["Location"] == "/login/"


# trace: NFR-SC-10
def test_unknown_screen_path_shows_not_found_page(client):
    """[NFR-SC-10] exception: 存在しない画面はSCR-901（対象なし）を内部情報なしで表示する"""
    response = client.get("/no-such-screen/")
    assert response.status_code == 404
    content = response.content.decode()
    assert "お探しのページ・データが見つかりません" in content and "Traceback" not in content


# trace: NFR-SC-10
def _screen_request(user=None, method="get", path="/orders/1/"):
    request = getattr(RequestFactory(), method)(path)
    request.user = user or AnonymousUser()
    request.session = SessionStore()
    request._messages = FallbackStorage(request)
    return request


# trace: NFR-SC-10, NFR-SC-03
@pytest.mark.parametrize(
    ("exc", "status"),
    [
        (NotFound(), 404),
        (PermissionDenied(), 403),
        (SystemFailure(), 500),
        (PaymentServiceError(), 500),
        (BusinessError("X", "x"), 500),
        (RuntimeError("SELECT secret FROM table"), 500),
    ],
)
def test_screen_errors_are_mapped_to_scr901_without_details(make, app_logs, exc, status):
    """[NFR-SC-10, NFR-SC-03] exception:
    画面処理の対象なし・権限なし・システム障害（想定外の例外を含む）はSCR-901で表示し、内部情報を表示しない。障害はL
    OG-02に記録
    """

    @screens.screen()
    def view(request):
        raise exc

    response = view(_screen_request())
    assert response.status_code == status
    assert "SELECT" not in response.content.decode() and "secret" not in app_logs.text()
    if isinstance(exc, (RuntimeError, PaymentServiceError)):
        assert any(line.get("log_type") == "error" for line in app_logs.lines())


# trace: NFR-SC-03
def test_authentication_error_inside_screen_returns_to_login(make):
    """[NFR-SC-03] security:
    画面処理中に認証エラーとなった場合もSCR-004へ遷移し、GET画面を戻り先として記憶する（外部URLは記憶しない）
    """

    @screens.screen(next_path=screens.screen_path("/orders/{order_id}/"))
    def view(request, order_id):
        raise AuthenticationRequired()

    request = _screen_request(method="post", path="/orders/a%2Fb/cancel/")
    response = view(request, order_id="a/b")
    assert response.status_code == 302 and response["Location"] == "/login/"
    assert request.session[screens.LOGIN_NEXT_KEY] == "/orders/a%2Fb/"
    unsafe = _screen_request()
    screens.login_redirect(unsafe, "//evil.example.com/")
    assert screens.LOGIN_NEXT_KEY not in unsafe.session
    post = _screen_request(method="post", path="/signup/")
    screens.login_redirect(post)
    assert post.session[screens.LOGIN_NEXT_KEY] == "/signup/"


# trace: NFR-SC-03
def test_screen_role_decorator_allows_the_right_role(make):
    """[NFR-SC-03] security: 区分が一致する利用者は画面処理を実行できる"""
    buyer = make.buyer()

    @screens.screen(role="buyer")
    def view(request):
        return HttpResponse("ok")

    assert view(_screen_request(buyer)).content == b"ok"
    assert view(_screen_request(make.admin())).status_code == 403


# trace: FR-004, FR-020
def test_common_header_shows_name_and_cart_quantity(make, screen_as):
    """[FR-004, FR-020] normal-case:
    UI-05/06 購入者の共通表示はログイン中の氏名（○○さん）とカート（n点）、管理者は在庫単位一覧・注文一覧・ログアウト
    """
    buyer = make.buyer(name="表示 太郎")
    make.cart(buyer, [(make.unit(), 2), (make.unit(), 1)])
    content = screen_as(buyer).get("/").content.decode()
    assert "表示 太郎さん" in content and "カート（3点）" in content
    admin_content = screen_as(make.admin(name="管理 次郎")).get("/backoffice/orders/").content.decode()
    assert "在庫単位一覧" in admin_content and "注文一覧" in admin_content and "ログアウト" in admin_content
    assert "カート（" not in admin_content


# trace: FR-020, NFR-SC-10
@pytest.mark.parametrize("path", ["/", "/cart/"])
def test_cart_quantity_failure_in_common_header_is_a_system_error(make, screen_as, app_logs, monkeypatch, path):
    """[FR-020, NFR-SC-10] exception:
    E-020-03 購入者向け画面の合計点数の取得中のシステム障害は処理を中断し自動再試行せず、SCR-901
    （システムエラー）を内部情報なしで表示（誤った点数は表示せず、共通表示はログイン状態に応じる）、
    LOG-02に例外の種類のみ1件記録しデータを変更しない。来訪者は合計点数を取得せず、キーワード欄は
    SCR-001だけ入力値を保持する
    """
    from django.db import OperationalError

    from cart.models import Cart, CartItem

    buyer = make.buyer(name="障害 太郎")
    product = make.product(name="中断確認マグ")
    make.cart(buyer, [(make.unit(product), 2), (make.unit(product, spec_name="青"), 1)])
    client = screen_as(buyer)
    calls = []

    def broken(user):
        calls.append(user.pk)
        raise OperationalError("could not connect: SELECT secret-detail FROM mc_cart")

    monkeypatch.setattr("cart.services.cart_total_quantity", broken)
    response = client.get(path)
    content = response.content.decode()
    # SCR-901-V03 / ERR-08 (system error) instead of the requested screen.
    assert response.status_code == 500
    assert "システムエラーが発生しました" in content
    assert "時間をおいて再度操作してください。解消しない場合は当社までお問い合わせください。" in content
    assert "中断確認マグ" not in content
    # NFR-SC-10: no internal details. UI-05: no quantity that was not read correctly (the cart holds 3 items).
    assert "secret-detail" not in content and "OperationalError" not in content and "Traceback" not in content
    assert "カート（0点）" not in content
    # SCR-901-NT04: the common display follows the login state.
    assert "障害 太郎さん" in content and "ログアウト" in content
    # E-020-03: no automatic retry.
    assert calls == [buyer.pk]
    # LOG-02: one error record with the exception type, the request identifier and the user, never its content.
    errors = [line for line in app_logs.lines() if line.get("log_type") == "error"]
    assert len(errors) == 1
    assert "OperationalError" in json.dumps(errors[0], ensure_ascii=False)
    assert errors[0]["request_id"] and errors[0]["user_id"] == buyer.pk
    assert "secret-detail" not in app_logs.text() and "SELECT" not in app_logs.text()
    # 6.8.6 abnormal end: the data is unchanged.
    assert Cart.objects.filter(buyer=buyer).count() == 1
    assert sorted(CartItem.objects.filter(cart__buyer=buyer).values_list("quantity", flat=True)) == [1, 2]
    # Visitors are shown no quantity (UI-05), so the header does not read it; keyword kept on SCR-001 only.
    calls.clear()
    visitor = RequestFactory().get("/", {"keyword": "マグ"})
    visitor.user = AnonymousUser()
    context = common_header(visitor)
    assert calls == [] and context["mc_user"] is None and context["mc_keyword"] == "マグ"
    other = RequestFactory().get("/cart/", {"keyword": "x"})
    other.user = AnonymousUser()
    assert common_header(other)["mc_keyword"] == ""


# trace: NFR-SC-24
def test_visitors_and_other_buyers_receive_no_personal_data(make, anon_api, api_as):
    """[NFR-SC-24] security: 来訪者・他の購入者への応答に個人情報（氏名・メール・配送先）を含めない"""
    owner = make.buyer(name="個人 情報", email="owner@example.com")
    unit = make.unit()
    order = make.order(owner, [(unit, 1)])
    texts = [
        anon_api.get("/api/products").content.decode(),
        anon_api.get(f"/api/products/{unit.product_id}").content.decode(),
        api_as(make.buyer()).get(f"/api/orders/{order.pk}").content.decode(),
        api_as(make.buyer()).get("/api/orders").content.decode(),
    ]
    for text in texts:
        assert "個人 情報" not in text and "owner@example.com" not in text and "千代田区" not in text
