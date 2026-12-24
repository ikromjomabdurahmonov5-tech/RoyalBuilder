"""Asosiy Telegram bot. Ishga tushirish: python -m app.bot.main"""
import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ErrorEvent

from ..config import settings
from ..database import init_db
from ..errors import AppError
from .admin_panel import adm
from .handlers import router

log = logging.getLogger("mainbot")


def make_bot(token: str | None = None) -> Bot:
    return Bot(token or settings.MAIN_BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


def make_storage():
    if settings.REDIS_URL:
        try:
            import redis
            from aiogram.fsm.storage.redis import RedisStorage
            redis.Redis.from_url(settings.REDIS_URL, socket_timeout=2).ping()
            return RedisStorage.from_url(settings.REDIS_URL)
        except Exception as e:
            log.warning("Redis ulanmadi, xotira ishlatiladi: %s", e)
    return MemoryStorage()


async def on_error(event: ErrorEvent):
    upd, exc = event.update, event.exception
    msg = exc.message if isinstance(exc, AppError) else None
    if msg is None:
        log.exception("handler xatosi", exc_info=exc)
        msg = "Xatolik yuz berdi. Keyinroq urinib ko'ring."
    try:
        if upd.message:
            await upd.message.answer(f"⚠️ {msg}")
        elif upd.callback_query:
            await upd.callback_query.answer(msg[:190], show_alert=True)
    except Exception:
        log.exception("xato xabarini yuborib bo'lmadi")
    return True


def build_dispatcher(storage=None) -> Dispatcher:
    dp = Dispatcher(storage=storage or make_storage())
    for r in (adm, router):
        r._parent_router = None  # bir nechta Dispatcher yaratilganda (testlar) router qayta ulanishi uchun
    dp.include_router(adm)  # admin panel birinchi: «🛠 Admin panel» tugmasi shu yerda ushlanadi
    dp.include_router(router)
    dp.errors.register(on_error)
    return dp


async def run_polling():
    bot = make_bot()
    me = await bot.get_me()
    log.info("Asosiy bot ishga tushdi: @%s", me.username)
    await bot.delete_webhook(drop_pending_updates=False)
    await build_dispatcher().start_polling(bot, handle_signals=False)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if not settings.MAIN_BOT_TOKEN:
        raise SystemExit("MAIN_BOT_TOKEN sozlanmagan (.env)")
    if os.environ.get("AUTO_CREATE_DB", "1") == "1":
        init_db()
    asyncio.run(run_polling())
