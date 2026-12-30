"""Telegram Bot API bilan HTTP orqali ishlash. Barcha so'rovlar `call` orqali o'tadi (testlarda almashtiriladi)."""
import json
import logging
import urllib.error
import urllib.request
import uuid

from ..config import settings
from ..errors import AppError

log = logging.getLogger("telegram")


class TgError(Exception):
    def __init__(self, message: str, code: int = 0, retry_after: int = 0):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


def _multipart(fields: dict, files: dict):
    b = uuid.uuid4().hex
    out = []
    for k, v in fields.items():
        out.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for k, (name, data) in files.items():
        out.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{name}"\r\n'
                   f'Content-Type: application/octet-stream\r\n\r\n'.encode() + data + b"\r\n")
    out.append(f"--{b}--\r\n".encode())
    return b"".join(out), f"multipart/form-data; boundary={b}"


def call(token: str, method: str, params: dict | None = None, files: dict | None = None, timeout: int = 20):
    url = f"https://api.telegram.org/bot{token}/{method}"
    params = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in (params or {}).items() if v is not None}
    if files:
        data, ctype = _multipart(params, files)
    else:
        data, ctype = json.dumps(params).encode(), "application/json"
        params = None
    req = urllib.request.Request(url, data, {"Content-Type": ctype}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode())
        except Exception:
            raise TgError(f"HTTP {e.code}", e.code)
    except Exception as e:
        raise TgError(f"Ulanish xatosi: {e}")
    if not body.get("ok"):
        raise TgError(body.get("description", "Telegram xatosi"), body.get("error_code", 0),
                      (body.get("parameters") or {}).get("retry_after", 0))
    return body["result"]


def get_me(token: str) -> dict:
    try:
        return call(token, "getMe", timeout=10)
    except TgError as e:
        if e.code == 401:
            raise AppError("Token noto'g'ri yoki bekor qilingan")
        raise AppError(f"Telegram bilan bog'lanib bo'lmadi: {e}", 502)


def send_message(chat_id: int, text: str, token: str | None = None, **extra):
    return call(token or settings.MAIN_BOT_TOKEN, "sendMessage",
                {"chat_id": chat_id, "text": text[:4096], **extra})


def member_status(chat: str, user_id: int, token: str | None = None) -> str:
    return call(token or settings.MAIN_BOT_TOKEN, "getChatMember", {"chat_id": chat, "user_id": user_id})["status"]


def chat_info(chat: str, token: str | None = None) -> dict:
    return call(token or settings.MAIN_BOT_TOKEN, "getChat", {"chat_id": chat})


def deliver(chat_id: int, bc, token: str | None = None) -> str:
    """Reklamani bitta foydalanuvchiga yuboradi. Media file_id qaytadi (keyingi yuborishlar uchun)."""
    tok = token or settings.MAIN_BOT_TOKEN
    file_id = "" if token else bc.media_file_id  # file_id faqat o'zini olgan botda ishlaydi
    markup = {"inline_keyboard": [[{"text": b["text"], "url": b["url"]}] for b in (bc.buttons or [])]} if bc.buttons else None

    def send(method, params, files=None):
        try:
            return call(tok, method, {**params, "parse_mode": "HTML"}, files)
        except TgError as e:
            if "parse entities" in str(e):
                return call(tok, method, params, files)
            raise

    text = bc.text or ""
    if not bc.media_type:
        send("sendMessage", {"chat_id": chat_id, "text": text[:4096], "reply_markup": markup})
        return ""
    method, field = ("sendPhoto", "photo") if bc.media_type == "photo" else ("sendVideo", "video")
    caption = text if len(text) <= 1000 else ""
    params = {"chat_id": chat_id, "caption": caption, "reply_markup": markup if caption or not text else None}
    if file_id:
        res = send(method, {**params, field: file_id})
    else:
        with open(bc.media_path, "rb") as f:
            res = send(method, params, {field: (bc.media_path.split("/")[-1], f.read())})
    if text and not caption:
        send("sendMessage", {"chat_id": chat_id, "text": text[:4096], "reply_markup": markup})
    fid = ""
    if isinstance(res, dict):
        fid = (res.get("photo") or [{}])[-1].get("file_id", "") if field == "photo" else (res.get("video") or {}).get("file_id", "")
    return fid
