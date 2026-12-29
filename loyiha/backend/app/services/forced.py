import json
import logging

from sqlalchemy import select

from ..config import settings
from ..errors import AppError
from ..models import ForcedChannel
from . import telegram

log = logging.getLogger("forced")


def link_of(chat: str) -> str:
    return f"https://t.me/{chat.lstrip('@')}" if chat.startswith("@") else ""


def missing(db, tg_id: int, bot_id: int | None = None) -> list[dict]:
    """Foydalanuvchi a'zo bo'lmagan majburiy kanallar (platforma bo'yicha yoki ma'lum bot uchun)."""
    q = select(ForcedChannel).where(ForcedChannel.bot_id == None)  # noqa: E711
    if bot_id:
        q = select(ForcedChannel).where((ForcedChannel.bot_id == None) | (ForcedChannel.bot_id == bot_id))  # noqa: E711
    out = []
    for c in db.scalars(q):
        try:
            st = telegram.member_status(c.chat, tg_id)
        except Exception as e:  # bot kanalda admin emas va hokazo: foydalanuvchini bloklamaymiz
            log.warning("a'zolik tekshirilmadi %s: %s", c.chat, e)
            continue
        if st in ("left", "kicked"):
            out.append({"chat": c.chat, "title": c.title or c.chat, "url": link_of(c.chat)})
    return out


def norm_chat(chat: str) -> str:
    chat = chat.strip().replace("https://t.me/", "@").replace("t.me/", "@")
    if not (chat.startswith("@") or chat.lstrip("-").isdigit()):
        chat = "@" + chat
    return chat


def verify(chat: str) -> str:
    """Kanal mavjudligini va asosiy bot u yerda admin ekanini tekshiradi; kanal nomini qaytaradi."""
    if not settings.MAIN_BOT_TOKEN:
        return ""
    try:
        return telegram.chat_info(chat).get("title", "")
    except telegram.TgError:
        raise AppError("Kanal topilmadi yoki asosiy bot kanalda admin emas. Botni kanalga admin qiling")


def add(db, chat: str, title: str = "", bot_id: int | None = None) -> ForcedChannel:
    from ..models import Bot
    chat = norm_chat(chat)
    if bot_id and not db.get(Bot, bot_id):
        raise AppError("Bot topilmadi", 404)
    if db.scalar(select(ForcedChannel).where(ForcedChannel.chat == chat, ForcedChannel.bot_id == bot_id)):
        raise AppError("Bu kanal allaqachon qo'shilgan")
    c = ForcedChannel(chat=chat, title=(title or verify(chat))[:100], bot_id=bot_id)
    db.add(c)
    db.commit()
    return c


def sync(db):
    """Har bir bot papkasiga amaldagi majburiy kanallarni yozadi."""
    for d in (settings.DATA_DIR / "instances").glob("*"):
        if d.name.isdigit():
            rows = db.scalars(select(ForcedChannel).where((ForcedChannel.bot_id == None) | (ForcedChannel.bot_id == int(d.name))))  # noqa: E711
            (d / "channels.json").write_text(json.dumps([c.chat for c in rows]))
