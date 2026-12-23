import base64
import hashlib
import hmac
import json
import re
import time
from urllib.parse import parse_qsl

from cryptography.fernet import Fernet, InvalidToken

from ..config import settings

TOKEN_RE = re.compile(r"^\d{6,12}:[A-Za-z0-9_-]{30,50}$")


def verify_init_data(init_data: str, bot_token: str, max_age: int = 86400) -> dict:
    """Telegram Web App initData ni serverda tekshiradi (HMAC-SHA256)."""
    if not init_data or not bot_token:
        raise ValueError("initData yo'q")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    got = pairs.pop("hash", None)
    if not got:
        raise ValueError("initData noto'g'ri")
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(hmac.new(secret, check.encode(), hashlib.sha256).hexdigest(), got):
        raise ValueError("initData imzosi noto'g'ri")
    try:
        if time.time() - int(pairs.get("auth_date", "0")) > max_age:
            raise ValueError("initData eskirgan, Web App ni qayta oching")
        user = json.loads(pairs["user"])
        int(user["id"])
    except (KeyError, TypeError, json.JSONDecodeError):
        raise ValueError("initData da foydalanuvchi yo'q")
    return {"user": user, "start_param": pairs.get("start_param", "")}


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_token(user_id: int, ttl: int = 7 * 86400) -> str:
    body = _b64(json.dumps({"u": user_id, "e": int(time.time()) + ttl}).encode())
    sig = _b64(hmac.new(settings.SECRET_KEY.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def read_token(token: str) -> int | None:
    try:
        body, sig = token.split(".", 1)
        good = _b64(hmac.new(settings.SECRET_KEY.encode(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(good, sig):
            return None
        d = json.loads(_unb64(body))
        return int(d["u"]) if d["e"] > time.time() else None
    except Exception:
        return None


def _fernet() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("tokens:" + settings.SECRET_KEY).encode()).digest()))


def encrypt(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode()


def decrypt(text: str) -> str:
    try:
        return _fernet().decrypt(text.encode()).decode()
    except InvalidToken:
        raise ValueError("Token shifrini ochib bo'lmadi (SECRET_KEY o'zgargan)")


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
