# trace: FR-001, FR-002, FR-060, NFR-SC-15, NFR-SC-22
"""利用者の作成経路（UT-IMPL-001 の回帰テスト）.

UT-IMPL-001 では、どの機能からも呼ばれない利用者作成ヘルパーが D-01「登録日時
必須」を満たさず、CMN-01「メールアドレス全体を英小文字に正規化」も満たして
いなかった。ここでは不具合そのものの再発ではなく、要件が求める性質を確認する。

- D-01: 利用者には登録日時がある（処理時刻を設定する）
- CMN-01 / D-01-02: 前後の空白を除去し、メールアドレス全体（ローカル部を含む）を
  英小文字に正規化して保持する
- CMN-08 / NFR-SC-15: 会員登録で作成する利用者は全件が購入者であり、管理者は
  初期データ一括投入（FR-060）でのみ作成する。画面・Web API に管理者の作成・
  利用者区分の変更の手段を設けない
- FR-002: 認証失敗（未登録のメールアドレス）では利用者を作成しない
"""

import json

import pytest
from conftest import TEST_PASSWORD
from django.core.management import call_command
from django.test import Client
from rest_framework.test import APIClient

from core import constants
from core.errors import AppError
from core.models import User
from core.services import accounts


# trace: FR-060
def definition_with_administrator(tmp_path, email="ops.only@example.test", name="検証 管理者"):
    """管理者1名だけを含む定義ファイル（FR-060 の唯一の管理者作成経路）."""
    path = tmp_path / "initial_data.json"
    path.write_text(
        json.dumps(
            {
                "users": [
                    {
                        "email": email,
                        "password": TEST_PASSWORD,
                        "name": name,
                        "role": constants.UserRole.ADMIN,
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path


# trace: FR-001
def test_registration_path_sets_the_timestamp_and_lower_cases_the_whole_address(factory):
    """D-01 / CMN-01 / FR-001 手順4: 登録日時＝処理時刻、メールアドレスは全体を英小文字に."""
    user = accounts.register_member(
        email="  Buyer.MixedCase@Example.TEST  ",
        password=TEST_PASSWORD,
        password_confirm=TEST_PASSWORD,
        name="  検証 太郎  ",
        at=factory.at,
    )
    stored = User.objects.get(id=user.id)
    assert stored.created_at == factory.at
    assert stored.email == "buyer.mixedcase@example.test"
    assert stored.name == "検証 太郎"


# trace: FR-060
def test_bulk_load_path_sets_the_timestamp_and_lower_cases_the_whole_address(factory, tmp_path):
    """D-01 / CMN-01 / FR-060 手順4・手順10: 投入時刻を登録日時とし、正規化して保持する."""
    path = definition_with_administrator(tmp_path, email="  Ops.MixedCase@Example.TEST ")
    call_command("load_initial_data", str(path))

    stored = User.objects.get(role=constants.UserRole.ADMIN)
    assert stored.email == "ops.mixedcase@example.test"
    assert stored.created_at is not None
    assert stored.check_password(TEST_PASSWORD) is True


# trace: FR-001, FR-060
def test_every_stored_user_has_a_timestamp_and_a_normalised_address(factory, tmp_path):
    """D-01 / CMN-01: 利用者を作成するどの経路を通っても、この性質が崩れない.

    UT-IMPL-001 の回帰: 登録日時を設定しない経路、またはローカル部を英小文字に
    しない経路が追加された場合、この検査で検出する。
    """
    accounts.register_member(
        email="Path.One@Example.TEST",
        password=TEST_PASSWORD,
        password_confirm=TEST_PASSWORD,
        name="検証 太郎",
        at=factory.at,
    )
    APIClient().post(
        "/api/members",
        {
            "email": "Path.Two@Example.TEST",
            "password": TEST_PASSWORD,
            "password_confirm": TEST_PASSWORD,
            "name": "検証 次郎",
        },
        format="json",
    )
    Client().post(
        "/register",
        {
            "email": "Path.Three@Example.TEST",
            "password": TEST_PASSWORD,
            "password_confirm": TEST_PASSWORD,
            "name": "検証 三郎",
        },
    )
    call_command("load_initial_data", str(definition_with_administrator(tmp_path)))

    users = list(User.objects.all())
    assert len(users) == 4
    assert all(user.created_at is not None for user in users)
    assert all(user.email == user.email.lower().strip() for user in users)
    assert User.objects.filter(email__regex=r"[A-Z]").count() == 0


# trace: FR-001, NFR-SC-15
@pytest.mark.parametrize(
    ("role_field", "email"),
    [
        ("role", "role.one@example.test"),
        ("利用者区分", "role.two@example.test"),
        ("user_role", "role.three@example.test"),
    ],
)
def test_member_registration_always_creates_a_buyer(factory, role_field, email):
    """CMN-08 / NFR-SC-15 の確認方法: 要求に利用者区分を含めても購入者として登録する."""
    response = APIClient().post(
        "/api/members",
        {
            "email": email,
            "password": TEST_PASSWORD,
            "password_confirm": TEST_PASSWORD,
            "name": "検証 太郎",
            role_field: constants.UserRole.ADMIN,
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.json()["role"] == constants.UserRole.BUYER
    assert User.objects.get(id=response.json()["user_id"]).role == constants.UserRole.BUYER


# trace: FR-001, NFR-SC-15
def test_screen_registration_always_creates_a_buyer(factory):
    """CMN-08 / NFR-SC-15: 画面からも管理者は作成できない."""
    Client().post(
        "/register",
        {
            "email": "screen.role@example.test",
            "password": TEST_PASSWORD,
            "password_confirm": TEST_PASSWORD,
            "name": "検証 太郎",
            "role": constants.UserRole.ADMIN,
        },
    )
    assert User.objects.get(email="screen.role@example.test").role == constants.UserRole.BUYER


# trace: FR-060, NFR-SC-15
def test_administrators_exist_only_through_the_bulk_load(factory, tmp_path):
    """NFR-SC-15: 管理者の付与手段は初期データ一括投入のみ."""
    APIClient().post(
        "/api/members",
        {
            "email": "not.admin@example.test",
            "password": TEST_PASSWORD,
            "password_confirm": TEST_PASSWORD,
            "name": "検証 太郎",
        },
        format="json",
    )
    call_command("load_initial_data", str(definition_with_administrator(tmp_path)))

    administrators = list(User.objects.filter(role=constants.UserRole.ADMIN))
    assert [user.email for user in administrators] == ["ops.only@example.test"]


# trace: FR-001, NFR-SC-15
def test_no_generic_user_creation_helper_bypasses_the_specified_paths(factory):
    """NFR-SC-15 / CMN-08 / D-01: 検証・監査を伴わない第3の作成経路を設けない.

    利用者の作成は FR-001（会員登録。入力判定・重複判定・購入者固定）と FR-060
    （初期データ一括投入。運用者のみ）に限られる。Django の汎用作成ヘルパーを
    利用者マネージャーへ戻すと、これらの判定と D-01・CMN-01 を迂回できるため、
    提供されていないことを確認する（UT-IMPL-001 の回帰）。
    """
    manager = type(User.objects)
    assert not hasattr(manager, "create_user")
    assert not hasattr(manager, "create_superuser")
    assert User.objects.filter(created_at__isnull=True).count() == 0


# trace: FR-002
def test_failed_login_of_an_unknown_email_creates_no_user(factory):
    """FR-002 / CMN-05 / D-01: 応答時間を揃えるための処理が利用者を登録しない."""
    before = User.objects.count()
    with pytest.raises(AppError):
        accounts.authenticate(
            email="never.registered@example.test", password=TEST_PASSWORD, at=factory.at
        )
    assert User.objects.count() == before


# trace: FR-002, NFR-SC-22
def test_the_login_path_still_resolves_a_user_by_the_natural_key(factory):
    """FR-002 / CMN-01: 利用者はメールアドレス（正規化後）で特定できる.

    利用者マネージャーの整理後も、ログインの照合に用いる自然キーでの取得が
    使えることを確認する。
    """
    user = accounts.register_member(
        email="Natural.Key@Example.TEST",
        password=TEST_PASSWORD,
        password_confirm=TEST_PASSWORD,
        name="検証 太郎",
        at=factory.at,
    )
    assert User.objects.get_by_natural_key("natural.key@example.test").id == user.id
    authenticated = accounts.authenticate(
        email=" NATURAL.KEY@example.test ", password=TEST_PASSWORD, at=factory.at
    )
    assert authenticated.id == user.id
