import base64
import hashlib
import hmac
import json
import time
import secrets
from uuid import UUID
from app.core.config import settings

def encode_selection(owner, ids):
    raw = json.dumps([str(owner), [str(i) for i in ids], int(time.time()) + 30*86400, secrets.token_hex(8)], separators=(',', ':')).encode()
    body = base64.urlsafe_b64encode(raw).rstrip(b'=').decode()
    sig = hmac.new(settings.SECRET_KEY.encode(), ('selected-share-v1:' + body).encode(), hashlib.sha256).hexdigest()
    return body + '.' + sig

def decode_selection(token):
    if len(token) > 6000:
        raise ValueError()
    body, sig = token.split('.', 1)
    expected = hmac.new(settings.SECRET_KEY.encode(), ('selected-share-v1:' + body).encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        raise ValueError()
    owner, ids, expires, *_ = json.loads(base64.urlsafe_b64decode(body + '=' * (-len(body) % 4)))
    if expires < time.time() or not 1 <= len(ids) <= 50:
        raise ValueError()
    return UUID(owner), [UUID(i) for i in ids]

def token_digest(token):
    return hashlib.sha256(('selection-record-v1:' + token).encode()).hexdigest()
