from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import re


SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
COMMON_PASSWORDS = {
    "password",
    "password123",
    "123456789012",
    "qwerty123456",
    "admin123456",
}


def hash_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("密码至少需要 8 个字符")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=32,
    )
    return "scrypt${}${}${}${}${}".format(
        SCRYPT_N,
        SCRYPT_R,
        SCRYPT_P,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password: str, encoded: str | None) -> bool:
    if not encoded:
        return False
    try:
        algorithm, n, r, p, salt_b64, digest_b64 = encoded.split("$", 5)
        if algorithm != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def validate_password_strength(password: str, *, email: str | None = None, name: str | None = None) -> None:
    if len(password) < 12:
        raise ValueError("密码至少需要 12 个字符")
    if password.lower() in COMMON_PASSWORDS:
        raise ValueError("密码过于常见")
    if not re.search(r"[A-Z]", password):
        raise ValueError("密码必须包含大写字母")
    if not re.search(r"[a-z]", password):
        raise ValueError("密码必须包含小写字母")
    if not re.search(r"\d", password):
        raise ValueError("密码必须包含数字")
    if not re.search(r"[^A-Za-z0-9]", password):
        raise ValueError("密码必须包含特殊字符")
    lowered = password.lower()
    if email:
        local = email.split("@", 1)[0].lower()
        if local and local in lowered:
            raise ValueError("密码不能包含邮箱前缀")
    if name and len(name.strip()) >= 2 and name.strip().lower() in lowered:
        raise ValueError("密码不能包含姓名")
