"""Authenticator codes and encrypted administrator credentials."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode
from cryptography.fernet import Fernet
from app.core.config import settings


def _key(domain: bytes) -> bytes:
    return hmac.new(settings.SECRET_KEY.encode(), domain, hashlib.sha256).digest()


def cipher() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(_key(b"admin-totp-encryption-v1")))


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def encrypt_secret(secret: str) -> str:
    return cipher().encrypt(secret.encode()).decode()


def decrypt_secret(value: str) -> str:
    return cipher().decrypt(value.encode()).decode()


def code_at(secret: str, counter: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 15
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7fffffff
    return f"{number % 1000000:06d}"


def verify_counter(secret: str, code: str, previous=None, now=None):
    if len(code) != 6 or not code.isascii() or not code.isdigit():
        return None
    current = int((time.time() if now is None else now) // 30)
    for counter in (current, current - 1, current + 1):
        if counter < 0 or (previous is not None and counter <= previous):
            continue
        if hmac.compare_digest(code_at(secret, counter), code):
            return counter
    return None


def recovery_hash(code: str) -> str:
    return hmac.new(_key(b"admin-totp-recovery-v1"), code.strip().lower().encode(), hashlib.sha256).hexdigest()


def recovery_codes():
    return [secrets.token_hex(8) for _ in range(8)]


def provisioning_uri(secret: str, username: str) -> str:
    label = quote("ABOODVIDEO:" + username, safe="")
    return "otpauth://totp/" + label + "?" + urlencode({"secret": secret, "issuer": "ABOODVIDEO", "algorithm": "SHA1", "digits": 6, "period": 30})
