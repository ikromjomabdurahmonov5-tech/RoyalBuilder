import logging

from sqlalchemy import select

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
