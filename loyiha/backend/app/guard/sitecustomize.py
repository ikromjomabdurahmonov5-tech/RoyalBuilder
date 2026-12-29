# Shablon botlarga avtomatik ulanadi: foydalanuvchini yozadi va majburiy obunani tekshiradi.
import json, os
try:
    from aiogram import Bot, Dispatcher
    from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup as M
except ImportError:
    Dispatcher = None

async def guard(handler, update, data):
    user, chat = data.get("event_from_user"), data.get("event_chat")
    if not user or not chat or chat.type != "private":
        return await handler(update, data)
    with open("users.txt", "a+") as f:
        f.seek(0)
        if str(user.id) not in f.read().split():
            f.write(f"{user.id}\n")
    try:
        channels = json.load(open("channels.json"))
    except (OSError, ValueError):
        channels = []
    missing = []
    async with Bot(os.environ.get("CHECK_TOKEN") or os.environ["BOT_TOKEN"]) as checker:
        for c in channels:
            try:
                if (await checker.get_chat_member(c, user.id)).status in ("left", "kicked"):
                    missing.append(c)
            except Exception as e:
                print("obuna tekshirilmadi", c, type(e).__name__)
    cq = update.callback_query
    if not missing:
        if cq and cq.data == "bf_check":
            return await cq.answer("✅ Obuna tasdiqlandi. /start bosing", show_alert=True)
        return await handler(update, data)
    if cq:
        await cq.answer("❌ Avval kanalga obuna bo'ling", show_alert=True)
    else:
        rows = [[B(text=c, url="https://t.me/" + c.lstrip("@"))] for c in missing if c.startswith("@")]
        rows.append([B(text="✅ Tekshirish", callback_data="bf_check")])
        await data["bot"].send_message(chat.id, "Botdan foydalanish uchun kanalga obuna bo'ling:", reply_markup=M(inline_keyboard=rows))

if Dispatcher:
    init = Dispatcher.__init__
    def patched(self, *a, **kw):
        init(self, *a, **kw)
        self.update.outer_middleware(guard)
    Dispatcher.__init__ = patched
