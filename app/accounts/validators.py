# trace: FR-001, FR-060, NFR-SC-16
"""Field rules shared by member registration (FR-001) and initial data
loading (FR-060).
"""
from __future__ import annotations

import re

from core.text import strip_ws

EMAIL_MAX = 254
NAME_MAX = 50
PASSWORD_MIN = 8
PASSWORD_MAX = 64
# Data requirement D-01-02: "local@domain" without whitespace.
_EMAIL_RE = re.compile(r"[^@\s\u3000]+@[^@\s\u3000]+")
_HAS_LETTER = re.compile(r"[A-Za-z]")
_HAS_DIGIT = re.compile(r"[0-9]")


# trace: FR-001, FR-060
def normalize_email(value: str) -> str:
    return strip_ws(value).lower()


# trace: FR-001, FR-060
def email_error(normalized: str) -> str | None:
    if normalized == "":
        return "メールアドレスを入力してください。"
    if len(normalized) > EMAIL_MAX:
        return f"メールアドレスは{EMAIL_MAX}文字以内で入力してください。"
    if not _EMAIL_RE.fullmatch(normalized):
        return "メールアドレスの形式で入力してください。"
    return None


# trace: FR-001, FR-060, NFR-SC-16
def password_error(password: str, normalized_email: str | None) -> str | None:
    if password == "":
        return "パスワードを入力してください。"
    if len(password) < PASSWORD_MIN or len(password) > PASSWORD_MAX:
        return f"パスワードは{PASSWORD_MIN}文字以上{PASSWORD_MAX}文字以下で入力してください。"
    if not _HAS_LETTER.search(password) or not _HAS_DIGIT.search(password):
        return "パスワードには英字と数字をそれぞれ1文字以上含めてください。"
    if normalized_email and password.lower() == normalized_email:
        return "メールアドレスと同じ文字列はパスワードに使用できません。"
    return None


# trace: FR-001, FR-060
def name_error(name: str) -> str | None:
    if name == "":
        return "氏名を入力してください。"
    if len(name) > NAME_MAX:
        return f"氏名は{NAME_MAX}文字以内で入力してください。"
    return None
