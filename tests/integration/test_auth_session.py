# trace: FR-002, FR-003, FR-004, FR-020, FR-030, FR-031, FR-033, FR-034, FR-040, FR-043
# trace: NFR-SC-03, NFR-SC-05, NFR-SC-08, NFR-SC-09, NFR-SC-12, NFR-SC-14, NFR-SC-18, NFR-SC-19
"""Authentication / authorization / session integration cases (ITC-AUTH-001..009).

Expected results: CMN-01..CMN-05, CMN-09..CMN-12, NFR-SC-08/09/12/18/19,
NFR-SC-05 and the acceptance criteria of UC-002 (AC-UC-002-009..021).
NFR-SC-12 (認証の手段) and NFR-SC-18 (多重ログイン) had no requirement-ID
annotation anywhere before this phase; they are covered here at integration
level because both are observable through the running system.
"""

from datetime import timedelta
from importlib import import_module

import pytest
from django.conf import settings
from django.contrib.sessions.models import Session
from django.test import Client
from django.utils import timezone

from conftest import PASSWORD, Api, api_login, screen_login
from core import constants
from core.models import ApiToken, AuditLog, Cart, Order


# trace: NFR-SC-09
def _session_row(client):
    return Session.objects.get(session_key=client.cookies["sessionid"].value)


# trace: NFR-SC-09
def _age_session(client, minutes_idle):
    """Emulate ``minutes_idle`` minutes without a screen request (CMN-10).

    The offset is derived from the idle window actually in effect, so a changed
    window cannot hide behind a hard coded 30 minutes: with a wider window the
    "31 minutes" request would stay signed in and the case fails.
    """
    row = _session_row(client)
    row.expire_date = timezone.now() + timedelta(
        seconds=settings.SESSION_COOKIE_AGE - minutes_idle * 60
    )
    row.save(update_fields=["expire_date"])


# trace: FR-002, FR-004, FR-020, NFR-SC-12
@pytest.mark.django_db
def test_itc_auth_001_login_state_propagation(factory):
    """ITC-AUTH-001 メールアドレスとパスワードで認証しログイン状態が伝播する."""
    buyer = factory.buyer(email="auth.buyer@example.test", name="検証 購入子")
    admin = factory.admin(email="auth.admin@example.test")
    sku = factory.sku(price=1000, stock_quantity=5)

    login = Api().post("/api/auth/login", {"email": buyer.email, "password": PASSWORD})
    assert login.status_code == 200
    body = login.json()
    assert body["user"]["email"] == buyer.email and body["user"]["role"] == constants.UserRole.BUYER
    assert body["expires_at"] and "password" not in login.content.decode()

    client = Api(token=body["token"])
    me = client.get("/api/me")
    assert me.status_code == 200 and me.json()["user_id"] == buyer.id

    client.post("/api/cart/items", {"sku_id": sku.id, "quantity": 1})
    assert Cart.objects.get(buyer=buyer).items.count() == 1

    admin_client = api_login(admin.email)
    assert admin_client.get("/api/me").json()["role"] == constants.UserRole.ADMIN
    assert admin_client.get("/api/admin/skus").status_code == 200


# trace: FR-002, NFR-SC-08
@pytest.mark.django_db
def test_itc_auth_002_token_expiry_boundary(factory):
    """ITC-AUTH-002 ログイン状態は有効期限日時（ログインから24時間）で失効する (CMN-09)."""
    buyer = factory.buyer(email="auth.expiry@example.test")
    client = api_login(buyer.email)
    token = ApiToken.objects.get(user=buyer)
    assert (token.expires_at - token.issued_at) == timedelta(hours=24)

    # CMN-29: 処理時刻は秒単位（ミリ秒以下切り捨て）で判定するため、
    # 有効期限日時も秒単位の値（ログイン時刻＋24時間）で確認する。
    token.expires_at = timezone.now().replace(microsecond=0) + timedelta(seconds=60)
    token.save(update_fields=["expires_at"])
    assert client.get("/api/me").status_code == 200

    token.expires_at = timezone.now().replace(microsecond=0)
    token.save(update_fields=["expires_at"])
    expired = client.get("/api/me")
    assert expired.status_code == 401
    assert expired.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


# trace: FR-002, FR-003, NFR-SC-18
@pytest.mark.django_db
def test_itc_auth_003_multi_login_and_logout_scope(factory):
    """ITC-AUTH-003 多重ログインを認め、ログアウトは要求した状態だけを解除する (CMN-11, CMN-12)."""
    buyer = factory.buyer(email="auth.multi@example.test")
    first = api_login(buyer.email)
    second = api_login(buyer.email)
    assert first.token != second.token
    assert first.get("/api/me").status_code == 200
    assert second.get("/api/me").status_code == 200

    logout = first.post("/api/auth/logout")
    assert logout.status_code == 204
    assert first.get("/api/me").status_code == 401
    assert second.get("/api/me").status_code == 200
    assert AuditLog.objects.filter(event_type=constants.AuditEventType.LOGOUT).count() == 1


# trace: FR-002, NFR-SC-09
@pytest.mark.django_db
def test_itc_auth_004_screen_idle_timeout(factory):
    """ITC-AUTH-004 画面のログイン状態は無操作30分で切断される (CMN-02, CMN-10)."""
    # CMN-10 / NFR-SC-09: 無操作の上限は30分、起点は最後に受け付けた画面要求。
    # 窓の値そのものを要件から固定しないと、窓を広げる変更を29分/31分の確認が見逃す。
    assert settings.SESSION_COOKIE_AGE == 30 * 60
    assert settings.SESSION_SAVE_EVERY_REQUEST is True

    buyer = factory.buyer(email="auth.idle@example.test")
    client = screen_login(buyer.email)

    _age_session(client, minutes_idle=29)
    still_in = client.get("/cart")
    assert still_in.status_code == 200

    _age_session(client, minutes_idle=31)
    signed_out = client.get("/cart")
    assert signed_out.status_code == 302
    assert signed_out["Location"] == "/login?next=%2Fcart"

    login_screen = client.get("/login?next=%2Fcart")
    assert "ログイン" in login_screen.content.decode()

    back = client.post("/login", {"email": buyer.email, "password": PASSWORD, "next": "/cart"})
    assert back.status_code == 302 and back["Location"] == "/cart"
    assert client.get("/cart").status_code == 200


# trace: FR-002, NFR-SC-19
@pytest.mark.django_db
def test_itc_auth_005_session_fixation(factory):
    """ITC-AUTH-005 ログイン前の値はログイン後に無効で、スクリプトから参照できない."""
    buyer = factory.buyer(email="auth.fixation@example.test")
    client = Client()
    # ログイン前に画面のログイン状態を示す値を持たせる（固定化の試行）
    engine = import_module(settings.SESSION_ENGINE)
    pre_login = engine.SessionStore()
    pre_login["pre_login_marker"] = "ITC-AUTH-005"
    pre_login.save()
    before = pre_login.session_key
    client.cookies["sessionid"] = before
    assert client.get("/cart").status_code == 302  # まだ未ログイン

    response = client.post("/login", {"email": buyer.email, "password": PASSWORD})
    assert response.status_code == 302
    after = client.cookies["sessionid"].value
    assert before != after
    assert response.cookies["sessionid"]["httponly"] is True

    replay = Client()
    replay.cookies["sessionid"] = before
    reused = replay.get("/cart")
    assert reused.status_code == 302 and reused["Location"].startswith("/login")


# trace: FR-002, NFR-SC-05
@pytest.mark.django_db
def test_itc_auth_006_csrf_required(factory):
    """ITC-AUTH-006 画面の更新操作は CSRF トークンを伴う要求だけが処理される."""
    buyer = factory.buyer(email="auth.csrf@example.test")
    strict = Client(enforce_csrf_checks=True)
    without_token = strict.post("/login", {"email": buyer.email, "password": PASSWORD})
    assert without_token.status_code == 403

    strict.get("/login")
    token = strict.cookies["csrftoken"].value
    with_token = strict.post(
        "/login",
        {"email": buyer.email, "password": PASSWORD, "csrfmiddlewaretoken": token},
    )
    assert with_token.status_code == 302


# trace: FR-031, FR-033, FR-034
@pytest.mark.django_db
def test_itc_auth_007_other_buyer_order_not_found(factory):
    """ITC-AUTH-007 他の購入者の注文は存在しない注文と同じ対象なしになる (CMN-04)."""
    sku = factory.sku(price=1000, stock_quantity=5)
    owner = factory.buyer(email="auth.owner@example.test")
    intruder = factory.buyer(email="auth.intruder@example.test")
    order = factory.order(owner, lines=[(sku, 1)])

    client = api_login(intruder.email)
    detail = client.get(f"/api/orders/{order.id}")
    payment = client.post(f"/api/orders/{order.id}/payment", {"instruction": "approve"})
    cancellation = client.post(f"/api/orders/{order.id}/cancellation")
    missing = client.get("/api/orders/999999")

    for response in (detail, payment, cancellation, missing):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"
    assert detail.json() == missing.json()

    order.refresh_from_db()
    assert order.status == constants.OrderStatus.CREATED
    assert order.payments.count() == 0


# trace: FR-020, FR-030, FR-040, FR-043, NFR-SC-03
@pytest.mark.django_db
def test_itc_auth_008_screen_role_check(factory):
    """ITC-AUTH-008 画面でも利用者区分による権限判定をシステムが行う (CMN-03)."""
    sku = factory.sku(price=1000, stock_quantity=5)
    buyer = factory.buyer(email="auth.rolebuyer@example.test")
    admin = factory.admin(email="auth.roleadmin@example.test")
    order = factory.order(buyer, lines=[(sku, 1)], status=constants.OrderStatus.PAID)

    admin_screen = screen_login(admin.email)
    assert admin_screen.get("/cart").status_code == 403
    assert admin_screen.post("/checkout", {}).status_code == 403

    buyer_screen = screen_login(buyer.email)
    assert buyer_screen.get("/manage/orders").status_code == 403
    assert buyer_screen.post(f"/manage/orders/{order.id}/shipment", {}).status_code == 403

    order.refresh_from_db()
    assert order.status == constants.OrderStatus.PAID
    assert Order.objects.count() == 1


# trace: FR-002, NFR-SC-14
@pytest.mark.django_db
def test_itc_auth_009_no_account_lock(factory):
    """ITC-AUTH-009 認証失敗を繰り返してもアカウントはロックされない (CMN-05, FR-OUT-11)."""
    buyer = factory.buyer(email="auth.nolock@example.test")
    for _ in range(5):
        failed = Api().post("/api/auth/login", {"email": buyer.email, "password": "Wrong2027pass"})
        assert failed.status_code == 401
        assert failed.json()["error"]["code"] == "INVALID_CREDENTIALS"

    success = Api().post("/api/auth/login", {"email": buyer.email, "password": PASSWORD})
    assert success.status_code == 200

    assert AuditLog.objects.filter(
        event_type=constants.AuditEventType.LOGIN_FAILURE, user=buyer
    ).count() == 5
    assert AuditLog.objects.filter(
        event_type=constants.AuditEventType.LOGIN_SUCCESS, user=buyer
    ).count() == 1
