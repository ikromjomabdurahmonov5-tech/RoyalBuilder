"""Namuna shablon: Echo bot. Platforma muhit o'zgaruvchilarini beradi:
BOT_TOKEN, OWNER_ID/ADMIN_ID (bot egasi), FORCED_CHANNELS (vergul bilan), PLATFORM_NAME, shablon .env dagi qiymatlar."""
import asyncio
import os

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message

TOKEN = os.environ["BOT_TOKEN"]
ADMINS = {int(x) for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()}
GREETING = os.environ.get("GREETING", "Salom! Men echo botman.")
CHANNELS = [c for c in os.environ.get("FORCED_CHANNELS", "").split(",") if c]
dp = Dispatcher()


async def subscribed(bot: Bot, user_id: int) -> bool:
    for ch in CHANNELS:
        try:
            if (await bot.get_chat_member(ch, user_id)).status in ("left", "kicked"):
                return False
        except Exception:
            continue
    return True


@dp.message(CommandStart())
async def start(m: Message, bot: Bot):
    if not await subscribed(bot, m.from_user.id):
        return await m.answer("Avval kanallarga a'zo bo'ling: " + ", ".join(CHANNELS))
    await m.answer(GREETING + ("\nSiz bot egasisiz." if m.from_user.id in ADMINS else ""))


@dp.message(F.text)
async def echo(m: Message, bot: Bot):
    if await subscribed(bot, m.from_user.id):
        await m.answer(m.text)


async def main():
    bot = Bot(TOKEN)
    await bot.delete_webhook()
    await dp.start_polling(bot)


asyncio.run(main())
