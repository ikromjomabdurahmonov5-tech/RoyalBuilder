"""Asosiy Telegram bot (foydalanuvchi qismi): barcha tugmalar haqiqiy backend xizmatlariga ulangan."""
import asyncio
import html
import logging

from aiogram import BaseMiddleware, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, Message,
                           ReplyKeyboardMarkup, WebAppInfo)
from sqlalchemy import func, select

from ..api.user import new_ticket, save_upload, tpl_view
from ..config import settings
from ..database import session_scope
from ..errors import AppError
from ..models import Bot, BotTemplate, Referral, User
from ..services import billing, botsvc, forced, platform
from ..services.users import admin_ctx, upsert_user

log = logging.getLogger("mainbot")
router = Router()

B_MAKE, B_BOTS, B_ME, B_TOPUP = "🤖 Bot yaratish", "📂 Botlarim", "👤 Shaxsiy kabinet", "💳 Hisob to'ldirish"
B_REF, B_GUIDE, B_HELP, B_WEB, B_ADMIN = "🎁 Referal", "📚 Qo'llanma", "💬 Murojaat", "🌐 Web App", "🛠 Admin panel"
MENU_TEXTS = {B_MAKE, B_BOTS, B_ME, B_TOPUP, B_REF, B_GUIDE, B_HELP, B_WEB, B_ADMIN}
STATUS = {"running": "🟢 Ishlayapti", "starting": "🟡 Ishga tushmoqda", "stopped": "⏹ To'xtatilgan", "expired": "🔴 Obuna tugagan", "error": "❌ Xato"}
LINE = "▬▬▬▬▬▬▬▬▬▬▬▬▬▬"


class Create(StatesGroup):
    admin = State()
    token = State()


class TopUp(StatesGroup):
    amount = State()
    receipt = State()


class Support(StatesGroup):
    text = State()


async def dbcall(fn, *a, **kw):
    def work():
        with session_scope() as db:
            return fn(db, *a, **kw)
    return await asyncio.to_thread(work)


def money(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " so'm"


def esc(s) -> str:
    return html.escape(str(s or ""))


def head(icon: str, title: str, sub: str = "") -> str:
    """Barcha xabarlar uchun yagona premium sarlavha."""
    return f"{icon} <b>{title}</b>\n{LINE}" + (f"\n<i>{sub}</i>" if sub else "")


def https_url(path: str = "") -> str | None:
    return settings.WEBAPP_URL + path if settings.WEBAPP_URL.startswith("https://") else None


def menu_kb(is_admin: bool) -> ReplyKeyboardMarkup:
    rows = [[KeyboardButton(text=B_MAKE), KeyboardButton(text=B_BOTS)], [KeyboardButton(text=B_ME), KeyboardButton(text=B_TOPUP)],
            [KeyboardButton(text=B_REF), KeyboardButton(text=B_GUIDE)], [KeyboardButton(text=B_HELP), KeyboardButton(text=B_WEB)]]
    if is_admin:
        rows.append([KeyboardButton(text=B_ADMIN)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, input_field_placeholder="Menyudan tanlang…")


def ikb(rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(**b) for b in r] for r in rows])


def btn(text, data=None, **kw):
    return {"text": text, **({"callback_data": data} if data else {}), **kw}


def grid(buttons: list, cols: int = 2) -> list:
    """Tugmalarni ustunlarga bo'ladi (katalog: 2 ta ustun)."""
    return [buttons[i:i + cols] for i in range(0, len(buttons), cols)]


async def show(ev, text: str, kb=None):
    """Callback bo'lsa xabarni tahrirlaydi (iloji bo'lmasa yangisini yuboradi), xabar bo'lsa javob beradi."""
    if isinstance(ev, CallbackQuery):
        try:
            await ev.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest as e:
            if "not modified" not in str(e):
                await ev.message.answer(text, reply_markup=kb)
        await ev.answer()
    else:
        await ev.answer(text, reply_markup=kb)


# ---------- middleware: ro'yxatdan o'tkazish, bloklash, majburiy obuna ----------
def gate_info(db, tg: dict, start_param: str, check_channels: bool):
    user, _ = upsert_user(db, tg, start_param)
    ctx = admin_ctx(db, user)
    missing = [] if (ctx or not check_channels) else forced.missing(db, user.tg_id)
    return {"uid": user.id, "is_admin": bool(ctx), "missing": missing}


class Gate(BaseMiddleware):
    async def __call__(self, handler, event, data):
        tg = data.get("event_from_user")
        if tg is None or tg.is_bot:
            return await handler(event, data)
        text = event.text if isinstance(event, Message) else ""
        sp = text.split(maxsplit=1)[1].strip() if (text or "").startswith("/start ") else ""
        is_chk = isinstance(event, CallbackQuery) and event.data == "chk"
        try:
            info = await dbcall(gate_info, {"id": tg.id, "username": tg.username, "first_name": tg.first_name}, sp, not is_chk)
        except AppError as e:
            if isinstance(event, CallbackQuery):
                await event.answer(e.message, show_alert=True)
            else:
                await event.answer(f"⛔ {e.message}")
            return
        if info["missing"]:
            rows = [[btn(f"📢 {c['title']}", url=c["url"])] for c in info["missing"] if c["url"]] + [[btn("✅ Obunani tekshirish", "chk")]]
            msg = f"{head('🔒', 'Obuna talab qilinadi')}\nBotdan foydalanish uchun quyidagi kanallarga a'zo bo'ling, so'ng «Tekshirish» tugmasini bosing."
            if isinstance(event, CallbackQuery):
                await event.answer("Hali a'zo bo'lmagansiz", show_alert=True)
                await event.message.answer(msg, reply_markup=ikb(rows))
            else:
                await event.answer(msg, reply_markup=ikb(rows))
            return
        data.update(uid=info["uid"], is_admin=info["is_admin"])
        return await handler(event, data)


router.message.outer_middleware(Gate())
router.callback_query.outer_middleware(Gate())


# ---------- start / menyu ----------
@router.message(Command("start"))
async def cmd_start(m: Message, state: FSMContext, is_admin: bool, uid: int):
    await state.clear()
    name = await dbcall(lambda db: platform.get_setting(db, "platform_name"))
    await m.answer(f"{head('✨', esc(name))}\n\nSalom, <b>{esc(m.from_user.first_name)}</b>! 👋\n"
                   "O'z Telegram botingizni <b>bir necha daqiqada</b> yarating — dasturlash shart emas.\n\n"
                   "<blockquote>1️⃣ Shablonni tanlang\n2️⃣ BotFather tokenini yuboring\n3️⃣ Bot tayyor — ishga tushadi 🚀</blockquote>\n"
                   "Boshlash uchun pastdagi menyudan tanlang 👇", reply_markup=menu_kb(is_admin))


@router.message(Command("cancel"))
async def cmd_cancel(m: Message, state: FSMContext, is_admin: bool):
    await state.clear()
    await m.answer("✖️ Bekor qilindi.", reply_markup=menu_kb(is_admin))


@router.callback_query(F.data == "chk")
async def cb_check(cb: CallbackQuery, is_admin: bool):
    await cb.message.answer("✅ <b>Rahmat!</b> Obuna tasdiqlandi — endi botdan to'liq foydalanishingiz mumkin.", reply_markup=menu_kb(is_admin))
    await cb.answer()


@router.callback_query(F.data == "home")
async def cb_home(cb: CallbackQuery, state: FSMContext, is_admin: bool):
    await state.clear()
    await cb.message.answer("🏠 Asosiy menyu 👇", reply_markup=menu_kb(is_admin))
    await cb.answer()


# ---------- bot katalogi va yaratish ----------
def _templates(db, uid):
    u = db.get(User, uid)
    return [tpl_view(t, u) for t in db.scalars(select(BotTemplate).where(BotTemplate.hidden == False, BotTemplate.deleted == False).order_by(BotTemplate.id))]  # noqa: E712


@router.message(F.text == B_MAKE)
@router.callback_query(F.data == "tpls")
async def catalog(ev, state: FSMContext, uid: int):
    await state.clear()
    tpls = await dbcall(_templates, uid)
    if not tpls:
        return await show(ev, f"{head('🤖', 'Bot katalogi')}\n\nHozircha shablonlar yo'q. Tez orada qo'shiladi ✨")
    # faqat nomlar, 2 ustunda; narxlar va tafsilotlar shablon ichida
    rows = grid([btn(f"🤖 {t['name']}", f"tpl:{t['id']}") for t in tpls], 2)
    await show(ev, f"{head('🤖', 'Bot katalogi', 'Kerakli shablonni tanlang')}\n\nHar bir shablon ichida imkoniyatlar, narx va sinov muddati ko'rsatilgan 👇", ikb(rows))


@router.callback_query(F.data.startswith("tpl:"))
async def tpl_card(cb: CallbackQuery, uid: int):
    tid = int(cb.data[4:])
    t = await dbcall(lambda db: tpl_view(db.get(BotTemplate, tid), db.get(User, uid)) if db.get(BotTemplate, tid) else None)
    if not t:
        return await cb.answer("Shablon topilmadi", show_alert=True)
    feats = "\n".join(f"  ▫️ {esc(f)}" for f in t["features"]) or "  —"
    if t["your_price"] == 0 and t["create_price"]:
        create = "🎁 <b>BEPUL</b> <i>(birinchi botingiz)</i>"
    else:
        create = money(t["your_price"]) if t["your_price"] else "Bepul"
    text = (f"{head('🤖', esc(t['name']))}\n\n{esc(t['description'])}\n\n✨ <b>Imkoniyatlar</b>\n{feats}\n\n"
            f"💎 <b>Narxlar</b>\n  ▫️ Yaratish: {create}\n  ▫️ Sinov muddati: <b>{t['trial_days']} kun</b>\n  ▫️ Oylik obuna: <b>{money(t['monthly_price'])}</b>")
    await show(cb, text, ikb([[btn("✅ Bot yaratish", f"mk:{t['id']}")], [btn("⬅️ Katalogga qaytish", "tpls")]]))


@router.callback_query(F.data.startswith("mk:"))
async def make_start(cb: CallbackQuery, state: FSMContext, uid: int):
    tid = int(cb.data[3:])
    info = await dbcall(lambda db: (lambda t, u: (tpl_view(t, u), u.balance) if t and not t.hidden and not t.deleted else None)(db.get(BotTemplate, tid), db.get(User, uid)))
    if not info:
        return await cb.answer("Shablon topilmadi", show_alert=True)
    t, bal = info
    if t["your_price"] > bal:
        return await show(cb, f"{head('⚠️', 'Balans yetarli emas')}\n\nKerak: <b>{money(t['your_price'])}</b>\nSizda: <b>{money(bal)}</b>",
                          ikb([[btn("💳 Hisobni to'ldirish", "topup")], [btn("⬅️ Orqaga", "tpls")]]))
    await state.set_state(Create.admin)
    await state.update_data(template_id=tid)
    await show(cb, f"{head('🛡', 'Bot admini', '1-qadam · 2 tadan')}\n\nBotingizda kim admin bo'lsin? Uning <b>Telegram ID raqamini</b> yuboring.\n\n"
                   f"Sizning ID raqamingiz: <code>{cb.from_user.id}</code>\n<i>O'zingiz bo'lsangiz, shuni yuboring.</i>\n\nBekor qilish: /cancel")


@router.message(Create.admin, F.text, ~F.text.startswith("/"), ~F.text.in_(MENU_TEXTS))
async def make_admin(m: Message, state: FSMContext):
    value = m.text.strip()
    if not (value.isascii() and value.isdigit() and 5 <= len(value) <= 15):
        return await m.answer("⚠️ ID faqat raqamlardan iborat bo'ladi, masalan: <code>123456789</code>. Qayta yuboring yoki /cancel.")
    await state.update_data(admin_id=int(value))
    await state.set_state(Create.token)
    await m.answer(f"{head('🔑', 'Bot tokeni', '2-qadam · 2 tadan')}\n\n@BotFather da <code>/newbot</code> orqali yangi bot yarating va bergan <b>tokenini</b> shu yerga yuboring.\n\n"
                   "<i>Xavfsizlik uchun token xabaringiz yuborilgach chatdan o'chiriladi.</i>\n\nBekor qilish: /cancel")


@router.message(Create.token, F.text, ~F.text.startswith("/"), ~F.text.in_(MENU_TEXTS))
async def make_token(m: Message, state: FSMContext, uid: int, is_admin: bool):
    data = await state.get_data()
    token = m.text.strip()
    try:
        await m.delete()  # token chatda qolmasin
    except Exception:
        pass
    try:
        bot = await dbcall(lambda db: botsvc.create_bot(db, db.get(User, uid), data["template_id"], token, data.get("admin_id")))
    except AppError as e:
        return await m.answer(f"⚠️ {e.message}\nQayta yuboring yoki /cancel.")
    await state.clear()
    await m.answer(f"{head('🎉', 'Bot yaratildi')}\n\n🤖 <b>@{esc(bot.username)}</b>\n⏳ Ishga tushirilmoqda… Tayyor bo'lganda sizga xabar keladi.\n\n"
                   f"Holatini «{B_BOTS}» bo'limida kuzating.", reply_markup=menu_kb(is_admin))


# ---------- botlarim ----------
def _my_bots(db, uid):
    tpls = {t.id: t for t in db.scalars(select(BotTemplate))}
    return [botsvc.bot_view(b, tpls.get(b.template_id)) for b in db.scalars(select(Bot).where(Bot.owner_id == uid, Bot.deleted == False).order_by(Bot.id.desc()))]  # noqa: E712


@router.message(F.text == B_BOTS)
@router.callback_query(F.data == "bots")
async def my_bots(ev, state: FSMContext, uid: int):
    await state.clear()
    bots = await dbcall(_my_bots, uid)
    if not bots:
        return await show(ev, f"{head('📂', 'Botlarim')}\n\nSizda hali botlar yo'q.\n«{B_MAKE}» orqali birinchi botingizni yarating — u <b>bepul</b> 🎁")
    rows = grid([btn(f"{STATUS[b['status']].split()[0]} @{b['username']}", f"bot:{b['id']}") for b in bots], 2)
    await show(ev, f"{head('📂', 'Botlarim', f'Jami: {len(bots)} ta')}\n\nBoshqarish uchun botni tanlang 👇", ikb(rows))


def bot_card(b: dict):
    fmt = lambda d: d.strftime("%d.%m.%Y %H:%M") if d else "—"  # noqa: E731
    text = (f"{head('🤖', esc(b['name']), '@' + b['username'])}\n\n📌 Holat: <b>{STATUS[b['status']]}</b>\n🧩 Shablon: {esc(b['template'])}\n"
            f"🧪 Sinov muddati: {fmt(b['trial_until'])}\n💳 Obuna tugashi: {fmt(b['paid_until'])}\n⏳ Qolgan: <b>{b['days_left']} kun</b>")
    if b["last_error"]:
        text += f"\n\n⚠️ <i>{esc(b['last_error'][:200])}</i>"
    run = btn("⏹ To'xtatish", f"bst:{b['id']}") if b["status"] in ("running", "starting") else btn("▶️ Ishga tushirish", f"bgo:{b['id']}")
    kb = ikb([[run, btn("🔄 Qayta ishga tushirish", f"brs:{b['id']}")],
              [btn(f"💳 Obunani uzaytirish · {money(b['monthly_price'])}", f"bex:{b['id']}")],
              [btn("📜 Loglar", f"blg:{b['id']}"), btn("🗑 O'chirish", f"bdl:{b['id']}")], [btn("⬅️ Botlarim", "bots")]])
    return text, kb


def _bot_of(db, uid, bid):
    b = botsvc.get_bot(db, bid, db.get(User, uid))
    return b, db.get(BotTemplate, b.template_id)


@router.callback_query(F.data.regexp(r"^(bot|bst|bgo|brs|bex|blg|bdl|bdy):(\d+)$"))
async def bot_actions(cb: CallbackQuery, uid: int):
    act, bid = cb.data.split(":")[0], int(cb.data.split(":")[1])

    def work(db):
        b, t = _bot_of(db, uid, bid)
        u = db.get(User, uid)
        if act == "bst":
            botsvc.stop_bot(db, b)
        elif act == "bgo":
            botsvc.start_bot(db, b)
        elif act == "brs":
            if b.status == "running":
                botsvc.stop_bot(db, b)
            botsvc.start_bot(db, b)
        elif act == "bex":
            botsvc.extend(db, u, b)
        elif act == "blg":
            return "logs", botsvc.bot_logs(b, 40)
        elif act == "bdl":
            return "confirm", None
        elif act == "bdy":
            botsvc.delete_bot(db, b)
            return "deleted", None
        return "card", botsvc.bot_view(b, t)

    kind, val = await dbcall(work)
    if kind == "logs":
        await cb.message.answer(f"📜 <b>Loglar</b>\n<pre>{esc(val[-3500:])}</pre>")
        return await cb.answer()
    if kind == "confirm":
        return await show(cb, f"{head('🗑', 'Botni o‘chirish')}\n\nBot butunlay o'chiriladi va qayta tiklanmaydi. Tasdiqlaysizmi?",
                          ikb([[btn("✅ Ha, o'chirish", f"bdy:{bid}"), btn("❌ Yo'q", f"bot:{bid}")]]))
    if kind == "deleted":
        return await show(cb, "🗑 <b>Bot o'chirildi.</b>", ikb([[btn("⬅️ Botlarim", "bots")]]))
    text, kb = bot_card(val)
    await show(cb, text, kb)


# ---------- kabinet ----------
@router.message(F.text == B_ME)
async def cabinet(m: Message, state: FSMContext, uid: int):
    await state.clear()

    def work(db):
        u = db.get(User, uid)
        n = db.scalar(select(func.count()).select_from(Bot).where(Bot.owner_id == uid, Bot.deleted == False))  # noqa: E712
        inv = db.scalar(select(func.count()).select_from(Referral).where(Referral.inviter_id == uid))
        return u, n, inv
    u, n, inv = await dbcall(work)
    await m.answer(f"{head('👤', 'Shaxsiy kabinet')}\n\n🆔 ID: <code>{u.tg_id}</code>\n🙍 Ism: <b>{esc(u.first_name)}</b>\n\n"
                   f"💰 Balans: <b>{money(u.balance)}</b>\n🤖 Botlar: <b>{n}</b>\n👥 Takliflar: <b>{inv}</b>\n"
                   f"🎁 Bepul bot: <b>{'ishlatilgan' if u.free_bot_used else 'mavjud'}</b>\n📅 Ro'yxatdan o'tgan: {u.created_at:%d.%m.%Y}",
                   reply_markup=ikb([[btn("💳 Hisobni to'ldirish", "topup")], [btn("📂 Botlarim", "bots")]]))


# ---------- hisob to'ldirish ----------
@router.message(F.text == B_TOPUP)
@router.callback_query(F.data == "topup")
async def topup_start(ev, state: FSMContext):
    await state.clear()
    card = await dbcall(lambda db: billing.card_info(db))
    if not card["card_number"]:
        return await show(ev, f"{head('⚠️', 'To‘lov kartasi yo‘q')}\n\nTo'lov kartasi hali sozlanmagan. «{B_HELP}» bo'limiga yozing.")
    await state.set_state(TopUp.amount)
    await show(ev, f"{head('💳', 'Hisobni to‘ldirish', '1-qadam · 2 tadan')}\n\n💳 Karta: <code>{esc(card['card_number'])}</code>\n👤 Egasi: <b>{esc(card['card_holder'])}</b>\n\n"
                   f"Shu kartaga pul o'tkazing, so'ng <b>summani</b> yozing yoki tugmadan tanlang.\n<i>Minimal summa: {money(card['min'])}</i>\n\nBekor qilish: /cancel",
               ikb([[btn(money(a), f"top:{a}") for a in (10000, 20000, 50000)]]))


async def _ask_receipt(ev, state: FSMContext, amount: int):
    await state.set_state(TopUp.receipt)
    await state.update_data(amount=amount)
    await show(ev, f"{head('🧾', 'To‘lov cheki', '2-qadam · 2 tadan')}\n\n💰 Summa: <b>{money(amount)}</b>\n\nEndi to'lov <b>chekini rasm</b> sifatida yuboring 📸")


@router.callback_query(F.data.regexp(r"^top:(\d+)$"), TopUp.amount)
async def topup_quick(cb: CallbackQuery, state: FSMContext):
    await _ask_receipt(cb, state, int(cb.data[4:]))


@router.message(TopUp.amount, F.text, ~F.text.startswith("/"), ~F.text.in_(MENU_TEXTS))
async def topup_amount(m: Message, state: FSMContext):
    digits = "".join(ch for ch in m.text if ch.isdigit())
    if not digits or len(digits) > 9:
        return await m.answer("⚠️ Summani raqam bilan yozing, masalan: <code>25000</code>")
    await _ask_receipt(m, state, int(digits))


async def fetch_photo(bot, photo) -> bytes:
    buf = await bot.download(photo)
    return buf.read()


@router.message(TopUp.receipt, F.photo)
async def topup_receipt(m: Message, state: FSMContext, uid: int, is_admin: bool):
    amount = (await state.get_data())["amount"]
    data = await fetch_photo(m.bot, m.photo[-1])

    def work(db):
        return billing.create_payment(db, db.get(User, uid), amount, save_upload(data, "receipts")).id
    try:
        pid = await dbcall(work)
    except AppError as e:
        return await m.answer(f"⚠️ {e.message}")
    await state.clear()
    await m.answer(f"{head('📨', 'To‘lov yuborildi')}\n\nTo'lov <b>#{pid}</b> adminga yuborildi.\nTasdiqlangach balansingizga tushadi va sizga xabar keladi ✅", reply_markup=menu_kb(is_admin))


@router.message(TopUp.receipt, ~F.text.in_(MENU_TEXTS), ~F.text.startswith("/"))
async def topup_receipt_bad(m: Message):
    await m.answer("📸 Iltimos, chekni <b>rasm</b> sifatida yuboring (yoki /cancel).")


# ---------- referal / qo'llanma / murojaat / web app ----------
@router.message(F.text == B_REF)
async def referral(m: Message, state: FSMContext, uid: int):
    await state.clear()

    def work(db):
        u = db.get(User, uid)
        rows = list(db.scalars(select(Referral).where(Referral.inviter_id == uid)))
        return billing.ref_link(u), len(rows), sum(r.bonus for r in rows if r.status == "paid"), platform.ref_bonus(db)
    link, n, earned, bonus = await dbcall(work)
    await m.answer(f"{head('🎁', 'Referal dasturi', 'Do‘st taklif qiling — bonus oling')}\n\nDo'stingiz havolangiz orqali kirib, birinchi botini yaratsa, siz <b>{money(bonus)}</b> olasiz 💰\n\n"
                   f"🔗 <b>Sizning havolangiz</b>\n<code>{esc(link)}</code>\n\n👥 Takliflar: <b>{n}</b>\n💵 Ishlangan: <b>{money(earned)}</b>")


@router.message(F.text == B_GUIDE)
async def guide(m: Message, state: FSMContext):
    await state.clear()
    text = esc(await dbcall(lambda db: platform.get_setting(db, "guide_text")))
    await m.answer(f"{head('📚', 'Qo‘llanma')}\n\n{text}")


@router.message(F.text == B_HELP)
async def support_start(m: Message, state: FSMContext):
    await state.set_state(Support.text)
    await m.answer(f"{head('💬', 'Murojaat')}\n\nSavol yoki muammongizni <b>bitta xabarda</b> batafsil yozing. Javob shu yerga keladi.\n\nBekor qilish: /cancel")


@router.message(Support.text, F.text, ~F.text.startswith("/"), ~F.text.in_(MENU_TEXTS))
async def support_text(m: Message, state: FSMContext, uid: int, is_admin: bool):
    text = m.text.strip()
    if len(text) < 3:
        return await m.answer("⚠️ Xabar juda qisqa.")
    t = await dbcall(lambda db: new_ticket(db, db.get(User, uid), text[:60].split("\n")[0], text))
    await state.clear()
    await m.answer(f"{head('✅', 'Qabul qilindi')}\n\nMurojaatingiz <b>#{t.id}</b> qabul qilindi. Javobni shu yerda olasiz.", reply_markup=menu_kb(is_admin))


@router.message(F.text == B_WEB)
async def web_app(m: Message, state: FSMContext, is_admin: bool):
    await state.clear()
    url = https_url("/")
    if not url:
        return await m.answer("⚠️ Web App manzili (WEBAPP_URL, https://) sozlanmagan.")
    await m.answer(f"{head('🌐', 'Web App', 'To‘liq boshqaruv paneli')}\n\nBotlar, hamyon, to'lovlar va boshqa hamma narsa — qulay ilovada 👇",
                   reply_markup=ikb([[btn("🌐 Web App ni ochish", web_app=WebAppInfo(url=url))]]))


@router.message(StateFilter(None), F.text)
async def fallback(m: Message, is_admin: bool):
    await m.answer("Menyudan tanlang 👇", reply_markup=menu_kb(is_admin))
