# trace: NFR-SC-01, NFR-SC-04, NFR-SC-06, NFR-SC-18, FR-001, FR-002, FR-003, FR-011, FR-030, FR-041, FR-060
"""Unit tests of security requirements verified as functions (security tests of the non-functional requirements):
NFR-SC-01 irreversible password storage, NFR-SC-04 SQL / OS command injection, NFR-SC-06 no credentials or personal data
in logs and audit logs, NFR-SC-18 multiple logins of the same user. Expected values come from the requirements."""

import json
from io import StringIO
from urllib.parse import quote

import pytest
from django.core.management import call_command
from django.test import Client
from rest_framework.test import APIClient

from accounts import services
from accounts.models import ApiToken, AuditLog, User
from backoffice import services as backoffice_services
from catalog.models import Product
from core.errors import ValidationFailed
from orders.models import Order, ShippingAddress

pytestmark = pytest.mark.django_db

SHIPPING = {
    "recipient_name": "受取 太郎",
    "postal_code": "123-4567",
    "prefecture_code": "13",
    "address1": "千代田区千代田1-1",
    "address2": "",
    "phone_number": "03-1234-5678",
}

# NFR-SC-04 / VUL-04: SQL injection and OS command injection attack strings (each 50 characters or less).
ATTACKS = [
    "' OR '1'='1",
    "'; DROP TABLE mc_user; --",
    "1 UNION SELECT password FROM mc_user",
    "; rm -rf / #",
    "$(touch /tmp/mc-pwned)",
    "`id`",
    "| shutdown -h now",
    "& del /q C:\\Windows\\win.ini",
]


# trace: NFR-SC-01, FR-001, FR-060
def test_same_password_is_stored_irreversibly_with_different_values(tmp_path):
    """[NFR-SC-01, FR-001, FR-060] security:
    同じパスワードの利用者（会員登録2名・初期データ一括投入2名）の保存値は平文と一致せず平文を含まず、4名の値が互いに異なる
    （入力したパスワードでは照合できる）
    """
    password = "Same2027pass"
    services.register_member("same-a@example.com", password, password, "同一 一郎")
    services.register_member("same-b@example.com", password, password, "同一 二郎")
    definition = {
        "users": [
            {"email": "seed-a@example.com", "password": password, "name": "投入 一郎", "role": "購入者"},
            {"email": "seed-b@example.com", "password": password, "name": "投入 二郎", "role": "admin"},
        ]
    }
    path = tmp_path / "data.json"
    path.write_text(json.dumps(definition, ensure_ascii=False), encoding="utf-8")
    call_command("load_initial_data", str(path), stdout=StringIO(), stderr=StringIO())
    stored = list(User.objects.order_by("id").values_list("password", flat=True))
    assert len(stored) == 4
    assert all(value != password and password not in value for value in stored)
    assert len(set(stored)) == 4
    assert all(user.check_password(password) for user in User.objects.all())


# trace: NFR-SC-04, FR-011, FR-001, FR-002, FR-030, FR-041
@pytest.mark.parametrize("attack", ATTACKS)
def test_injection_strings_are_processed_as_plain_values(make, api_as, monkeypatch, attack):
    """[NFR-SC-04, FR-011, FR-001, FR-002, FR-030, FR-041] security:
    SQL・OSコマンドの攻撃文字列を検索キーワード・商品ID・会員情報・ログイン・配送先・管理者の注文検索の入力へ送っても入力エラー
    または通常の処理となり、DB操作のエラー・OSコマンドの実行・意図しないデータ変更は0件（値はそのままの文字列として扱う）
    """

    def os_command(*args, **kwargs):
        raise AssertionError("an OS command was executed for an external input")

    for target in ("subprocess.Popen", "os.system", "os.popen"):
        monkeypatch.setattr(target, os_command)
    product = make.product(name="通常マグ")
    unit = make.unit(product, stock=10)
    buyer = make.buyer(email="victim@example.com")
    admin = make.admin()
    make.order(make.buyer(), [(make.unit(), 1)])
    products_before = list(Product.objects.order_by("id").values_list("name", flat=True))
    tokens_before = ApiToken.objects.count()
    anon = APIClient()

    search = anon.get("/api/products", {"keyword": attack})
    assert search.status_code == 200 and search.json()["total_count"] == 0
    detail = anon.get("/api/products/" + quote(attack, safe=""))
    assert detail.status_code in (400, 404)

    registered = anon.post(
        "/api/auth/register",
        {"email": "inject@example.com", "password": "Abcdefg1", "password_confirmation": "Abcdefg1", "name": attack},
        format="json",
    )
    assert registered.status_code == 201
    assert User.objects.get(email="inject@example.com").name == attack

    for credentials in ({"email": attack, "password": attack}, {"email": buyer.email, "password": attack}):
        login = anon.post("/api/auth/login", credentials, format="json")
        assert login.status_code in (400, 401)
    assert ApiToken.objects.count() == tokens_before

    make.cart(buyer, [(unit, 2)])
    ordered = api_as(buyer).post(
        "/api/orders", {**SHIPPING, "recipient_name": attack, "address1": attack, "address2": attack}, format="json"
    )
    assert ordered.status_code == 201
    shipping = ShippingAddress.objects.get(order_id=ordered.json()["order_id"])
    assert (shipping.recipient_name, shipping.address1, shipping.address2) == (attack, attack, attack)

    found = api_as(admin).get("/api/admin/orders", {"buyer_email": attack, "order_number": attack})
    assert found.status_code in (200, 400)
    if found.status_code == 200:
        assert found.json()["results"] == []
    try:
        assert backoffice_services.search_orders(email_raw=attack)["results"] == []
    except ValidationFailed as error:
        assert [item["field"] for item in error.details]

    assert list(Product.objects.order_by("id").values_list("name", flat=True)) == products_before
    assert Order.objects.count() == 2 and User.objects.count() == 4
    unit.refresh_from_db()
    assert unit.stock_quantity == 8


# trace: NFR-SC-06, FR-001, FR-002, FR-003
def test_logs_and_audit_logs_never_contain_credentials_or_personal_data(make, app_logs):
    """[NFR-SC-06, FR-001, FR-002, FR-003] security:
    会員登録・ログイン成功・ログイン失敗・ログアウトをWeb APIと画面で実行した後、全ログ（LOG-01〜
    LOG-03）と監査ログ（LOG-04）に入力したパスワード・メールアドレス・氏名・ログイン状態を示す情報
    （Bearerの値・セッションID）が0件
    """
    password, wrong = "Hidden2027pw", "Wrong2027pw"
    api_email, api_name = "Api.Secret@Example.com", "秘匿 花子"
    screen_email, screen_name = "screen.secret@example.com", "画面 秘匿"
    unknown_email = "nobody.secret@example.com"
    anon = APIClient()
    assert (
        anon.post(
            "/api/auth/register",
            {"email": api_email, "password": password, "password_confirmation": password, "name": api_name},
            format="json",
        ).status_code
        == 201
    )
    assert anon.post("/api/auth/login", {"email": api_email, "password": wrong}, format="json").status_code == 401
    assert anon.post("/api/auth/login", {"email": unknown_email, "password": wrong}, format="json").status_code == 401
    login = anon.post("/api/auth/login", {"email": api_email, "password": password}, format="json")
    assert login.status_code == 200
    token = login.json()["token"]
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert api.get("/api/auth/me").status_code == 200
    assert api.post("/api/auth/logout").status_code == 204

    screen = Client()
    signup = {"email": screen_email, "password": password, "password_confirmation": password, "name": screen_name}
    assert screen.post("/signup/", signup).status_code == 302
    assert screen.post("/login/", {"email": screen_email, "password": wrong}).status_code == 200
    assert screen.post("/login/", {"email": screen_email, "password": password}).status_code == 302
    session = screen.cookies["sessionid"].value
    assert screen.get("/cart/").status_code == 200
    assert screen.post("/logout/").status_code == 302

    events = list(AuditLog.objects.values_list("event_type", "result"))
    assert events.count(("login_success", "success")) == 2
    assert events.count(("login_failure", "failure")) == 3
    assert events.count(("logout", "success")) == 2
    # LOG-03: one access record per screen / API request (11 requests above).
    assert sum(1 for line in app_logs.lines() if line.get("log_type") == "access") == 11
    log_text = app_logs.text()
    audit_text = json.dumps(list(AuditLog.objects.values()), ensure_ascii=False, default=str)
    prohibited = [
        password,
        wrong,
        api_email,
        api_email.lower(),
        screen_email,
        unknown_email,
        api_name,
        screen_name,
        token,
        session,
    ]
    for value in prohibited:
        assert value not in log_text, "prohibited item written to the logs"
        assert value not in audit_text, "prohibited item written to the audit log"


# trace: NFR-SC-18, FR-002, FR-003
@pytest.mark.parametrize(("role", "page"), [("buyer", "/cart/"), ("admin", "/backoffice/orders/")])
def test_same_user_keeps_multiple_login_states(make, clock_at, role, page):
    """[NFR-SC-18, FR-002, FR-003] security:
    同一利用者（購入者・管理者）がWeb APIと画面でそれぞれ2回ログインすると2つのログイン状態は
    いずれも有効で、一方のログアウトで他方は無効にならない
    """
    clock_at("2027-04-01T10:00:00+09:00")
    user = make.user(role=role)
    credentials = {"email": user.email, "password": user.raw_password}

    tokens = []
    for _ in range(2):
        response = APIClient().post("/api/auth/login", credentials, format="json")
        assert response.status_code == 200
        tokens.append(response.json()["token"])
    assert tokens[0] != tokens[1]
    first, second = APIClient(), APIClient()
    first.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens[0]}")
    second.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens[1]}")
    assert first.get("/api/auth/me").status_code == 200 and second.get("/api/auth/me").status_code == 200
    assert first.post("/api/auth/logout").status_code == 204
    assert first.get("/api/auth/me").status_code == 401
    assert second.get("/api/auth/me").status_code == 200

    browsers = [Client(), Client()]
    for browser in browsers:
        assert browser.post("/login/", credentials).status_code == 302
    assert browsers[0].cookies["sessionid"].value != browsers[1].cookies["sessionid"].value
    assert all(browser.get(page).status_code == 200 for browser in browsers)
    assert browsers[0].post("/logout/").status_code == 302
    assert browsers[0].get(page)["Location"] == "/login/"
    assert browsers[1].get(page).status_code == 200
    assert second.get("/api/auth/me").status_code == 200
