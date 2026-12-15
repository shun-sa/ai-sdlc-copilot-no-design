# trace: NFR-US-04, FR-001, FR-030
"""Unit tests of NFR-US-04 入力エラーの表示 on the screens named by its verification method (SCR-003 会員登録 and
SCR-006 注文手続き): every invalid item is reported in one operation, next to the item it belongs to (the received
constraint places input errors near the item), and the input values are kept except passwords."""

import pytest

from accounts.models import User
from orders.models import Order

pytestmark = pytest.mark.django_db


# trace: NFR-US-04
def _reasons_are_next_to_their_items(content: str, action: str, fields: list[str], errors: dict) -> None:
    """Each reason of an item is displayed after that item's input and before the next item's input."""
    form = content[content.index(f'action="{action}"') :]
    form = form[: form.index("</form>")]
    positions = [form.index(f'name="{field}"') for field in fields] + [len(form)]
    for number, field in enumerate(fields):
        section = form[positions[number] : positions[number + 1]]
        for reason in errors.get(field, []):
            assert reason in section, f"reason of {field} is not displayed next to the item"


# trace: NFR-US-04, FR-001
def test_signup_screen_reports_every_invalid_item_next_to_it(client):
    """[NFR-US-04, FR-001] invalid-input:
    SCR-003 で4項目（メール・パスワード・パスワード（確認）・氏名）を誤って送信すると、誤りのある
    全4項目の理由を1回の操作で各項目の位置に識別できる形で表示し、入力値を保持する（パスワードは
    保持しない）。利用者は登録しない
    """
    body = {"email": "not-an-email", "password": "short1", "password_confirmation": "other1", "name": "名" * 51}
    response = client.post("/signup/", body)
    assert response.status_code == 200
    errors = {field: list(reasons) for field, reasons in response.context["errors"].items()}
    fields = ["email", "password", "password_confirmation", "name"]
    assert sorted(errors) == sorted(fields)
    assert all(reasons and all(isinstance(r, str) and r.strip() for r in reasons) for reasons in errors.values())
    content = response.content.decode()
    _reasons_are_next_to_their_items(content, "/signup/", fields, errors)
    assert 'value="not-an-email"' in content and 'value="' + "名" * 51 + '"' in content
    assert "short1" not in content and "other1" not in content
    assert User.objects.count() == 0


# trace: NFR-US-04, FR-030
def test_checkout_screen_reports_every_invalid_item_next_to_it(make, screen_as):
    """[NFR-US-04, FR-030] invalid-input:
    SCR-006 で5項目（受取人氏名・郵便番号・都道府県・住所1・電話番号）を誤って送信すると、誤りの
    ある全5項目の理由を1回の操作で各項目の位置に識別できる形で表示し、入力値（住所2を含む）を
    保持する。注文は確定しない
    """
    buyer = make.buyer()
    make.cart(buyer, [(make.unit(), 1)])
    body = {
        "recipient_name": "",
        "postal_code": "12-345",
        "prefecture_code": "",
        "address1": "",
        "address2": "テストビル101",
        "phone_number": "abc",
    }
    response = screen_as(buyer).post("/checkout/", body)
    assert response.status_code == 200
    errors = {field: list(reasons) for field, reasons in response.context["errors"].items()}
    fields = ["recipient_name", "postal_code", "prefecture_code", "address1", "address2", "phone_number"]
    assert sorted(errors) == sorted(["recipient_name", "postal_code", "prefecture_code", "address1", "phone_number"])
    assert all(reasons and all(isinstance(r, str) and r.strip() for r in reasons) for reasons in errors.values())
    content = response.content.decode()
    _reasons_are_next_to_their_items(content, "/checkout/", fields, errors)
    assert 'value="12-345"' in content and 'value="テストビル101"' in content and 'value="abc"' in content
    assert Order.objects.count() == 0
