"""Telegramdagi Admin panel: web admin panelning barcha imkoniyatlari bot ichida ham mavjud.
Har bir qadam ruxsatni DB dan qayta tekshiradi (Gate faqat ro'yxatdan o'tkazadi)."""
import uuid
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, Message, WebAppInfo
from sqlalchemy import func, select

from ..config import settings
from ..errors import AppError
from ..models import (Admin, AuditLog, Bot, BotTemplate, Broadcast, ForcedChannel, Payment, Referral, Ticket, TicketMessage,
                      Transaction, User, utcnow)
from ..services import adminops, billing, botsvc, broadcast, forced, platform
from ..services import botsend, tariffs
from ..services.notify import notify
from ..services.runner import tpl_dir
from ..services.users import admin_ctx
from .handlers import (B_ADMIN, MENU_TEXTS, STATUS, Gate, btn, dbcall, esc, grid, head, https_url, ikb, money, show)

adm = Router()
adm.message.outer_middleware(Gate())
adm.callback_query.outer_middleware(Gate())


class Adm(StatesGroup):
    tpl_name = State()
    tpl_desc = State()
    tpl_feat = State()
    tpl_cprice = State()
    tpl_trial = State()
    tpl_mprice = State()
    tpl_main = State()
    tpl_edit = State()
    tpl_file = State()
    user_q = State()
    user_bal = State()
    bot_days = State()
    pay_reject = State()
    card_edit = State()
    bc_content = State()
    bc_buttons = State()
    forced_chat = State()
    forced_bot = State()
    ref_bonus = State()
    admin_id = State()
    ticket_reply = State()
    set_edit = State()


# bo'lim -> kerakli ruxsat (web admin bilan bir xil)
SECTIONS = [("st", "📊 Statistika", "stats"), ("tp", "🧩 Shablonlar", "templates"), ("us", "👥 Foydalanuvchilar", "users"), ("bt", "🤖 Botlar", "bots"),
            ("py", "💳 To'lovlar", "payments"), ("bc", "📣 Reklama", "broadcast"), ("fc", "📢 Majburiy obuna", "forced"), ("rf", "🎁 Referallar", "stats"),
            ("tk", "💬 Support", "support"), ("ad", "👮 Adminlar", "admins"), ("lg", "📜 Loglar", "settings"), ("se", "⚙️ Sozlamalar", "settings")]
PERM = {k: p for k, _, p in SECTIONS}
PERM["home"] = None
KEEP_STATE = {("ad", "pm"), ("ad", "sv"), ("bc", "tg"), ("bc", "sk"), ("fc", "sc")}  # jarayon o'rtasidagi tugmalar
BACK = [btn("⬅️ Admin panel", "a:home")]


# ---------- yordamchilar ----------
async def need(ev, uid: int, perm: str | None):
    ctx = await dbcall(lambda db: admin_ctx(db, db.get(User, uid)))
    if not ctx or (perm and not ctx.can(perm)):
        if isinstance(ev, CallbackQuery):
            await ev.answer("⛔ Ruxsat yo'q", show_alert=True)
        else:
            await ev.answer("⛔ Ruxsat yo'q")
        return None
    return ctx


def spark(vals):
    bars = "▁▂▃▄▅▆▇█"
    mx = max(vals) or 1
    return "".join(bars[min(7, int(v / mx * 7))] if v else "▁" for v in vals)


def uname(u: User) -> str:
    return esc(u.first_name or u.username or u.tg_id) + (f" @{esc(u.username)}" if u.username else "")


def fdt(d) -> str:
    return d.strftime("%d.%m.%Y %H:%M") if d else "—"


async def fetch_file(bot, obj) -> bytes:
    buf = await bot.download(obj)
    return buf.read()


async def ask(ev, state: FSMContext, st, text: str, **data):
    await state.set_state(st)
    if data:
        await state.update_data(**data)
    await show(ev, text + "\n\nBekor qilish: /cancel")


def audit(db, ctx, action, detail=""):
    platform.audit(db, ctx.tg_id, action, detail)


# ---------- bosh sahifa ----------
async def home(ev, state, ctx, args):
    rows = grid([btn(t, f"a:{k}") for k, t, p in SECTIONS if ctx.can(p)], 2)
    url = https_url("/admin")
    if url:
        rows.append([btn("🌐 Web admin panel", web_app=WebAppInfo(url=url))])
    role = "👑 Super Admin" if ctx.is_super else "🛡 Admin"
    await show(ev, f"{head('🛠', 'Admin panel', role)}\n\nBoshqaruv bo'limini tanlang. Bu yerda web admin paneldagi barcha amallar mavjud 👇", ikb(rows))


@adm.message(F.text == B_ADMIN)
@adm.message(Command("admin"))
async def open_admin(m: Message, state: FSMContext, uid: int):
    await state.clear()
    ctx = await need(m, uid, None)
    if ctx:
        await home(m, state, ctx, [])


# ---------- statistika ----------
async def sec_st(ev, state, ctx, args):
    s = await dbcall(adminops.stats)
    rt = "🐳 docker" if s["isolated"] else "⚠️ process (izolyatsiyasiz)"
    inc = [x["income"] for x in s["series"]][-7:]
    usr = [x["users"] for x in s["series"]][-7:]
    text = (f"{head('📊', 'Statistika')}\n\n👥 <b>Foydalanuvchilar</b>\n  Jami: <b>{s['users_total']}</b> · Bugun: <b>{s['users_today']}</b> · Faol (7 kun): <b>{s['users_active']}</b>\n\n"
            f"🤖 <b>Botlar</b>\n  Jami: <b>{s['bots_total']}</b> · Ishlayapti: <b>{s['bots_running']}</b>\n  To'xtagan: <b>{s['bots_stopped']}</b> · Sinovda: <b>{s['bots_trial']}</b>\n\n"
            f"💰 <b>Daromad</b>\n  Jami: <b>{money(s['income_total'])}</b>\n  Bugun: <b>{money(s['income_today'])}</b>\n  7 kun: <code>{spark(inc)}</code>\n\n"
            f"⏳ Kutilayotgan to'lovlar: <b>{s['payments_pending']}</b> ({money(s['payments_pending_sum'])})\n💬 Ochiq murojaatlar: <b>{s['tickets_open']}</b>\n"
            f"👤 Yangi foydalanuvchilar 7 kun: <code>{spark(usr)}</code>\n⚙️ Runtime: {rt}")
    await show(ev, text, ikb([[btn("🔄 Yangilash", "a:st")], BACK]))


# ---------- shablonlar ----------
def tpl_text(db, t: BotTemplate) -> str:
    d = tpl_dir(t.id)
    n = db.scalar(select(func.count()).select_from(Bot).where(Bot.template_id == t.id, Bot.deleted == False))  # noqa: E712
    ok = lambda x: "✅" if x else "➖"  # noqa: E731
    feats = "\n".join(f"  ▫️ {esc(f)}" for f in (t.features or [])) or "  —"
    return (f"{head('🧩', esc(t.name), f'v{t.version} · ID {t.id}')}\n\n{esc(t.description) or '<i>Tavsif yo‘q</i>'}\n\n✨ <b>Imkoniyatlar</b>\n{feats}\n\n"
            f"💎 Yaratish: <b>{money(t.create_price)}</b>\n🧪 Sinov: <b>{t.trial_days} kun</b>\n📅 Oylik: <b>{money(t.monthly_price)}</b>\n\n"
            f"📁 Fayllar: {ok((d / 'main.py').exists())} main.py  {ok((d / 'requirements.txt').exists())} requirements  {ok((d / '.env').exists())} .env  {ok(t.image)} rasm\n"
            f"🤖 Botlar: <b>{n}</b>\n👁 Holat: <b>{'🙈 yashirin' if t.hidden else '👁 ko‘rinadi'}</b>")


def tpl_kb(t: BotTemplate):
    i = t.id
    return ikb([[btn("✏️ Nomi", f"a:tp:ed:{i}:name"), btn("📝 Tavsif", f"a:tp:ed:{i}:desc")], [btn("✨ Imkoniyatlar", f"a:tp:ed:{i}:feat")],
                [btn("💎 Yaratish narxi", f"a:tp:ed:{i}:cprice"), btn("🧪 Sinov", f"a:tp:ed:{i}:trial")], [btn("📅 Oylik narx", f"a:tp:ed:{i}:mprice")],
                [btn("📎 Fayllarni yuklash", f"a:tp:fl:{i}")],
                [btn("👁 Ko'rsatish" if t.hidden else "🙈 Yashirish", f"a:tp:tg:{i}"), btn("🗑 O'chirish", f"a:tp:dl:{i}")], [btn("⬅️ Shablonlar", "a:tp")]])


def _tpl_card(db, tid):
    t = db.get(BotTemplate, tid)
    if not t or t.deleted:
        raise AppError("Shablon topilmadi", 404)
    return tpl_text(db, t), tpl_kb(t)


async def sec_tp(ev, state, ctx, a):
    act = a[0] if a else "l"
    if act == "l":
        items = await dbcall(lambda db: [(t.id, t.name, t.hidden) for t in db.scalars(select(BotTemplate).where(BotTemplate.deleted == False).order_by(BotTemplate.id.desc()))])  # noqa: E712
        rows = grid([btn(f"{'🙈 ' if h else '🧩 '}{n}", f"a:tp:v:{i}") for i, n, h in items], 2) + [[btn("➕ Shablon qo'shish", "a:tp:new")], BACK]
        return await show(ev, f"{head('🧩', 'Bot shablonlari', f'Jami: {len(items)} ta')}\n\nTahrirlash uchun shablonni tanlang yoki yangisini qo'shing 👇", ikb(rows))
    if act == "v":
        text, kb = await dbcall(_tpl_card, int(a[1]))
        return await show(ev, text, kb)
    if act == "new":
        return await ask(ev, state, Adm.tpl_name, f"{head('➕', 'Yangi shablon', '1/7 · Nomi')}\n\nShablon nomini yuboring (masalan: <b>Kino bot</b>).")
    if act == "tg":
        def tg(db):
            t = db.get(BotTemplate, int(a[1]))
            t.hidden = not t.hidden
            db.commit()
            audit(db, ctx, "template-hide" if t.hidden else "template-show", t.name)
            return _tpl_card(db, t.id)
        text, kb = await dbcall(tg)
        return await show(ev, text, kb)
    if act == "dl":
        return await show(ev, f"{head('🗑', 'Shablonni o‘chirish')}\n\nShablon katalogdan olib tashlanadi. Mavjud botlar ishlashda davom etadi.",
                          ikb([[btn("✅ Ha, o'chirish", f"a:tp:dy:{a[1]}"), btn("❌ Yo'q", f"a:tp:v:{a[1]}")]]))
    if act == "dy":
        def dl(db):
            t = db.get(BotTemplate, int(a[1]))
            t.deleted = True
            db.commit()
            audit(db, ctx, "template-delete", t.name)
        await dbcall(dl)
        return await show(ev, "🗑 <b>Shablon o'chirildi.</b>", ikb([[btn("⬅️ Shablonlar", "a:tp")]]))
    if act == "ed":
        tid, field = int(a[1]), a[2]
        prompts = {"name": "Yangi <b>nom</b>ni yuboring.", "desc": "Yangi <b>tavsif</b>ni yuboring.", "feat": "<b>Imkoniyatlar</b>ni yuboring (har qatorda bittadan).",
                   "cprice": "<b>Yaratish narxi</b> (so'm, 0 = bepul).", "trial": "<b>Sinov muddati</b> (kun, 0 = sinovsiz).", "mprice": "<b>Oylik obuna narxi</b> (so'm)."}
        return await ask(ev, state, Adm.tpl_edit, f"{head('✏️', 'Tahrirlash')}\n\n{prompts[field]}", tid=tid, field=field)
    if act == "fl":
        return await ask(ev, state, Adm.tpl_file, f"{head('📎', 'Fayllarni yuklash')}\n\n<b>main.py</b>, <b>requirements.txt</b>, <b>.env</b> fayllarini hujjat sifatida, "
                                                  "shablon rasmini esa <b>rasm</b> sifatida yuboring. Bir nechta yuborishingiz mumkin.\n\nTugagach /cancel ni bosing.", tid=int(a[1]))


async def in_tpl_name(m, state, ctx, d):
    if not m.text.strip():
        raise AppError("Nom bo'sh bo'lmasin")
    await ask(m, state, Adm.tpl_desc, f"{head('➕', 'Yangi shablon', '2/7 · Tavsif')}\n\nShablon <b>tavsifini</b> yuboring.", name=m.text.strip()[:80])


async def in_tpl_desc(m, state, ctx, d):
    await ask(m, state, Adm.tpl_feat, f"{head('➕', 'Yangi shablon', '3/7 · Imkoniyatlar')}\n\n<b>Imkoniyatlarni</b> yuboring (har qatorda bittadan).", desc=m.text.strip())


async def in_tpl_feat(m, state, ctx, d):
    await ask(m, state, Adm.tpl_cprice, f"{head('➕', 'Yangi shablon', '4/7 · Yaratish narxi')}\n\nBot yaratish narxi (so'm, 0 = bepul). Birinchi bot hamma uchun bepul.", feat=adminops.features_list(m.text))


async def in_tpl_cprice(m, state, ctx, d):
    v = adminops.num(m.text, "Narx")
    await ask(m, state, Adm.tpl_trial, f"{head('➕', 'Yangi shablon', '5/7 · Sinov muddati')}\n\nSinov muddati (kun).", cprice=v)


async def in_tpl_trial(m, state, ctx, d):
    v = adminops.num(m.text, "Sinov muddati", 0, 365)
    await ask(m, state, Adm.tpl_mprice, f"{head('➕', 'Yangi shablon', '6/7 · Oylik narx')}\n\nOylik obuna narxi (so'm).", trial=v)


async def in_tpl_mprice(m, state, ctx, d):
    v = adminops.num(m.text, "Oylik narx")
    await ask(m, state, Adm.tpl_main, f"{head('➕', 'Yangi shablon', '7/7 · main.py')}\n\nBot kodini <b>main.py</b> hujjat sifatida yuboring 📄\n"
                                      "<i>Keyin requirements.txt, .env va rasmni shablon sahifasidagi «📎 Fayllar» orqali qo'shasiz.</i>", mprice=v)


async def in_tpl_edit(m, state, ctx, d):
    tid, field = d["tid"], d["field"]

    def work(db):
        t = db.get(BotTemplate, tid)
        txt = m.text.strip()
        if field == "name":
            if not txt:
                raise AppError("Nom bo'sh bo'lmasin")
            t.name = txt[:80]
        elif field == "desc":
            t.description = txt[:2000]
        elif field == "feat":
            t.features = adminops.features_list(txt)
        elif field == "cprice":
            t.create_price = adminops.num(txt, "Narx")
        elif field == "trial":
            t.trial_days = adminops.num(txt, "Sinov muddati", 0, 365)
        elif field == "mprice":
            t.monthly_price = adminops.num(txt, "Oylik narx")
        db.commit()
        audit(db, ctx, "template-edit", f"{t.id} {field}")
        return _tpl_card(db, tid)
    text, kb = await dbcall(work)
    await state.clear()
    await m.answer("✅ Saqlandi.")
    await m.answer(text, reply_markup=kb)


@adm.message(StateFilter(Adm.tpl_main, Adm.tpl_file), F.document)
async def on_tpl_document(m: Message, state: FSMContext, uid: int):
    ctx = await need(m, uid, "templates")
    if not ctx:
        return
    st, d = await state.get_state(), await state.get_data()
    kind = adminops.file_kind(m.document.file_name)
    if st == Adm.tpl_main.state and kind != "main":
        return await m.answer("⚠️ Bu <b>main.py</b> emas. Bot kodini main.py nomli fayl qilib yuboring.")
    if not kind:
        return await m.answer("⚠️ Fayl nomi main.py, web.py, requirements.txt yoki .env bo'lsin.")
    data = await fetch_file(m.bot, m.document)

    def work(db):
        if st == Adm.tpl_main.state:
            t = adminops.create_template(db, d["name"], d.get("desc", ""), d.get("feat", []), d["cprice"], d["trial"], d["mprice"])
            try:
                adminops.put_template_file(t, "main", data)
            except Exception:
                db.rollback()
                import shutil
                shutil.rmtree(tpl_dir(t.id), ignore_errors=True)
                raise
            db.commit()
            audit(db, ctx, "template-add", t.name)
            return t.id, True
        t = db.get(BotTemplate, d["tid"])
        if adminops.put_template_file(t, kind, data):
            t.version += 1
        db.commit()
        audit(db, ctx, "template-file", f"{t.id} {kind}")
        return t.id, False
    tid, created = await dbcall(work)
    if created:
        await state.clear()
        text, kb = await dbcall(_tpl_card, tid)
        await m.answer("🎉 <b>Shablon yaratildi!</b> Endi requirements.txt, .env va rasmni «📎 Fayllarni yuklash» orqali qo'shishingiz mumkin.")
        return await m.answer(text, reply_markup=kb)
    await m.answer(f"✅ <b>{esc(m.document.file_name)}</b> yangilandi. Yana fayl yuborishingiz yoki /cancel bosishingiz mumkin.")


@adm.message(StateFilter(Adm.tpl_file), F.photo)
async def on_tpl_photo(m: Message, state: FSMContext, uid: int):
    ctx = await need(m, uid, "templates")
    if not ctx:
        return
    d = await state.get_data()
    data = await fetch_file(m.bot, m.photo[-1])

    def work(db):
        t = db.get(BotTemplate, d["tid"])
        adminops.put_template_file(t, "image", data)
        db.commit()
        audit(db, ctx, "template-file", f"{t.id} image")
    await dbcall(work)
    await m.answer("✅ Rasm yangilandi. Yana fayl yuborishingiz yoki /cancel bosishingiz mumkin.")


# ---------- foydalanuvchilar ----------
def user_text(db, u: User) -> str:
    n = db.scalar(select(func.count()).select_from(Bot).where(Bot.owner_id == u.id, Bot.deleted == False))  # noqa: E712
    inv = db.scalar(select(func.count()).select_from(Referral).where(Referral.inviter_id == u.id))
    return (f"{head('👤', uname(u), f'ID {u.tg_id}')}\n\n💰 Balans: <b>{money(u.balance)}</b>\n🤖 Botlar: <b>{n}</b> · 👥 Takliflar: <b>{inv}</b>\n"
            f"🎁 Bepul bot: {'ishlatilgan' if u.free_bot_used else 'mavjud'}\n📅 Ro'yxatdan: {fdt(u.created_at)}\n🕒 Oxirgi faollik: {fdt(u.last_seen)}\n"
            f"🚦 Holat: <b>{'🚫 bloklangan' if u.blocked else '✅ faol'}</b>")


def user_kb(u: User):
    return ikb([[btn("➕ Balans", f"a:us:bal:{u.id}"), btn("🚫 Blokdan chiqarish" if u.blocked else "🚫 Bloklash", f"a:us:bl:{u.id}")],
                [btn("🤖 Botlari", f"a:us:bots:{u.id}"), btn("💳 To'lovlari", f"a:us:pays:{u.id}")], [btn("⬅️ Qidiruv", "a:us")]])


def _user_card(db, uid):
    u = db.get(User, uid)
    if not u:
        raise AppError("Foydalanuvchi topilmadi", 404)
    return user_text(db, u), user_kb(u)


async def sec_us(ev, state, ctx, a):
    act = a[0] if a else "q"
    if act == "q":
        recent = await dbcall(lambda db: [(u.id, u.first_name or u.username or str(u.tg_id)) for u in adminops.search_users(db, "", 0, 6)])
        rows = grid([btn(f"👤 {n}", f"a:us:v:{i}") for i, n in recent], 2) + [BACK]
        await state.set_state(Adm.user_q)
        return await show(ev, f"{head('👥', 'Foydalanuvchilar')}\n\n🔎 <b>ID, @username yoki ism</b> yuboring.\nYoki so'nggi foydalanuvchilardan tanlang 👇", ikb(rows))
    if act == "v":
        text, kb = await dbcall(_user_card, int(a[1]))
        return await show(ev, text, kb)
    if act == "bl":
        def bl(db):
            u = db.get(User, int(a[1]))
            if u.tg_id in settings.SUPER_ADMIN_IDS:
                raise AppError("Super adminni bloklab bo'lmaydi")
            u.blocked = not u.blocked
            db.commit()
            audit(db, ctx, "block" if u.blocked else "unblock", f"user={u.id}")
            return _user_card(db, u.id)
        text, kb = await dbcall(bl)
        return await show(ev, text, kb)
    if act == "bal":
        return await ask(ev, state, Adm.user_bal, f"{head('💰', 'Balansni o‘zgartirish')}\n\nSumma va izohni yuboring.\n<code>5000 Bonus</code> — qo'shish\n<code>-2000 Jarima</code> — ayirish", uid=int(a[1]))
    if act == "bots":
        def bots(db):
            tpls = {t.id: t.name for t in db.scalars(select(BotTemplate))}
            rows = db.scalars(select(Bot).where(Bot.owner_id == int(a[1]), Bot.deleted == False))  # noqa: E712
            return [(b.id, b.username, b.status, tpls.get(b.template_id, "")) for b in rows]
        items = await dbcall(bots)
        rows = grid([btn(f"{STATUS[s].split()[0]} @{un}", f"a:bt:v:{i}") for i, un, s, _ in items], 2) + [[btn("⬅️ Orqaga", f"a:us:v:{a[1]}")]]
        return await show(ev, f"{head('🤖', 'Foydalanuvchi botlari')}\n\n" + ("Botni tanlang 👇" if items else "Botlari yo'q."), ikb(rows))
    if act == "pays":
        def pays(db):
            return [(p.id, p.amount, p.status, p.created_at) for p in db.scalars(select(Payment).where(Payment.user_id == int(a[1])).order_by(Payment.id.desc()).limit(10))]
        items = await dbcall(pays)
        ic = {"pending": "⏳", "approved": "✅", "rejected": "❌"}
        body = "\n".join(f"{ic[s]} #{i} · <b>{money(am)}</b> · {c:%d.%m.%Y}" for i, am, s, c in items) or "To'lovlar yo'q."
        return await show(ev, f"{head('💳', 'To‘lovlar')}\n\n{body}", ikb([[btn("⬅️ Orqaga", f"a:us:v:{a[1]}")]]))


async def in_user_q(m, state, ctx, d):
    found = await dbcall(lambda db: [(u.id, u.first_name or u.username or str(u.tg_id), u.tg_id) for u in adminops.search_users(db, m.text, 0, 10)])
    await state.clear()
    if not found:
        return await m.answer("🔎 Hech narsa topilmadi.", reply_markup=ikb([[btn("🔄 Qayta qidirish", "a:us")], BACK]))
    rows = grid([btn(f"👤 {n} · {t}", f"a:us:v:{i}") for i, n, t in found], 1) + [BACK]
    await m.answer(f"{head('🔎', 'Natijalar', f'{len(found)} ta')}", reply_markup=ikb(rows))


async def in_user_bal(m, state, ctx, d):
    parts = m.text.strip().split(maxsplit=1)
    delta = adminops.num(parts[0].replace("+", ""), "Summa", -100_000_000, 100_000_000)
    note = parts[1] if len(parts) > 1 else ""

    def work(db):
        bal = billing.adjust(db, d["uid"], delta, note[:120], ctx.tg_id)
        audit(db, ctx, "balance", f"user={d['uid']} {delta:+d}")
        return bal, _user_card(db, d["uid"])
    bal, (text, kb) = await dbcall(work)
    await state.clear()
    await m.answer(f"✅ Yangi balans: <b>{money(bal)}</b>")
    await m.answer(text, reply_markup=kb)


# ---------- botlar ----------
def adm_bot_text(db, b: Bot) -> tuple:
    o, t = db.get(User, b.owner_id), db.get(BotTemplate, b.template_id)
    v = botsvc.bot_view(b, t)
    text = (f"{head('🤖', esc(b.name), '@' + b.username)}\n\n👤 Egasi: {uname(o)} (<code>{o.tg_id}</code>)\n🧩 Shablon: {esc(t.name)}\n📌 Holat: <b>{STATUS[b.status]}</b>\n"
            f"🧪 Sinov: {fdt(b.trial_until)}\n💳 Obuna: {fdt(b.paid_until)}\n⏳ Qolgan: <b>{v['days_left']} kun</b>\n🛡 Bot admini: <code>{b.admin_id or o.tg_id}</code>")
    if b.last_error:
        text += f"\n\n⚠️ <i>{esc(b.last_error[:200])}</i>"
    run = btn("⏹ To'xtatish", f"a:bt:do:{b.id}:stop") if b.status in ("running", "starting") else btn("▶️ Ishga tushirish", f"a:bt:do:{b.id}:start")
    kb = ikb([[run, btn("🔄 Qayta", f"a:bt:do:{b.id}:restart")], [btn("➕ Muddat qo'shish", f"a:bt:dy:{b.id}"), btn("📜 Loglar", f"a:bt:lg:{b.id}")], [btn("⬅️ Botlar", "a:bt")]])
    return text, kb


def _bot_card(db, bid):
    return adm_bot_text(db, botsvc.get_bot(db, bid))


async def sec_bt(ev, state, ctx, a):
    act = a[0] if a else "f"
    if act == "f":
        rows = [[btn("📋 Hammasi", "a:bt:l:all:0")], [btn("🟢 Ishlayapti", "a:bt:l:running:0"), btn("⏹ To'xtagan", "a:bt:l:stopped:0")],
                [btn("🔴 Obuna tugagan", "a:bt:l:expired:0"), btn("❌ Xato", "a:bt:l:error:0")], BACK]
        return await show(ev, f"{head('🤖', 'Botlar')}\n\nHolat bo'yicha filtrlang 👇", ikb(rows))
    if act == "l":
        status, page = a[1], int(a[2])

        def lst(db):
            st = select(Bot, User).join(User, User.id == Bot.owner_id).where(Bot.deleted == False).order_by(Bot.id.desc()).limit(9).offset(page * 8)  # noqa: E712
            if status != "all":
                st = st.where(Bot.status == status)
            return [(b.id, b.username, b.status, u.first_name or u.username or u.tg_id) for b, u in db.execute(st)]
        items = await dbcall(lst)
        more = len(items) > 8
        items = items[:8]
        rows = grid([btn(f"{STATUS[s].split()[0]} @{un}", f"a:bt:v:{i}") for i, un, s, _ in items], 2)
        nav = ([btn("⬅️", f"a:bt:l:{status}:{page - 1}")] if page else []) + ([btn("➡️", f"a:bt:l:{status}:{page + 1}")] if more else [])
        rows += ([nav] if nav else []) + [[btn("⬅️ Filtr", "a:bt")]]
        return await show(ev, f"{head('🤖', 'Botlar', f'{status} · sahifa {page + 1}')}\n\n" + ("Botni tanlang 👇" if items else "Botlar yo'q."), ikb(rows))
    if act == "v":
        text, kb = await dbcall(_bot_card, int(a[1]))
        return await show(ev, text, kb)
    if act == "do":
        bid, what = int(a[1]), a[2]

        def do(db):
            b = botsvc.get_bot(db, bid)
            if what == "stop":
                botsvc.stop_bot(db, b)
            elif what == "start":
                botsvc.start_bot(db, b)
            elif what == "restart":
                if b.status == "running":
                    botsvc.stop_bot(db, b)
                botsvc.start_bot(db, b)
            audit(db, ctx, f"bot-{what}", f"bot={bid}")
            return adm_bot_text(db, b)
        text, kb = await dbcall(do)
        return await show(ev, text, kb)
    if act == "dy":
        return await ask(ev, state, Adm.bot_days, f"{head('➕', 'Muddat qo‘shish')}\n\nNecha <b>kun</b> qo'shamiz? (bepul, admin tomonidan)", bid=int(a[1]))
    if act == "lg":
        logs = await dbcall(lambda db: botsvc.bot_logs(botsvc.get_bot(db, int(a[1])), 40))
        await ev.message.answer(f"📜 <b>Loglar</b>\n<pre>{esc(logs[-3500:])}</pre>")
        return await ev.answer()


async def in_bot_days(m, state, ctx, d):
    days = adminops.num(m.text, "Kun", 1, 3650)

    def work(db):
        b = botsvc.get_bot(db, d["bid"])
        if adminops.extend_free(db, b, days):
            botsvc.spawn(botsvc._start_bg, b.id)
        notify(db, db.get(User, b.owner_id), "Obuna uzaytirildi", f"{b.name}: +{days} kun (admin)", "bots")
        audit(db, ctx, "bot-extend", f"bot={b.id} +{days}")
        return adm_bot_text(db, b)
    text, kb = await dbcall(work)
    await state.clear()
    await m.answer(f"✅ +{days} kun qo'shildi.")
    await m.answer(text, reply_markup=kb)


# ---------- to'lovlar ----------
async def sec_py(ev, state, ctx, a):
    act = a[0] if a else "m"
    if act == "m":
        cnt = await dbcall(lambda db: db.scalar(select(func.count()).select_from(Payment).where(Payment.status == "pending")))
        rows = [[btn(f"⏳ Kutilayotgan ({cnt})", "a:py:l:pending")], [btn("✅ Tasdiqlangan", "a:py:l:approved"), btn("❌ Rad etilgan", "a:py:l:rejected")],
                [btn("💳 Karta sozlamalari", "a:py:cd")], BACK]
        return await show(ev, f"{head('💳', 'To‘lovlar')}\n\nChekni ko'rish va tasdiqlash uchun bo'lim tanlang 👇", ikb(rows))
    if act == "l":
        st = a[1]

        def lst(db):
            q = select(Payment, User).join(User, User.id == Payment.user_id).where(Payment.status == st).order_by(Payment.id.desc()).limit(12)
            return [(p.id, p.amount, u.first_name or u.username or u.tg_id) for p, u in db.execute(q)]
        items = await dbcall(lst)
        rows = [[btn(f"#{i} · {money(am)} · {n}", f"a:py:v:{i}")] for i, am, n in items] + [[btn("⬅️ To'lovlar", "a:py")]]
        return await show(ev, f"{head('💳', 'To‘lovlar', st)}\n\n" + ("Chekni ko'rish uchun tanlang 👇" if items else "Hozircha yo'q."), ikb(rows))
    if act == "v":
        def one(db):
            p = db.get(Payment, int(a[1]))
            if not p:
                raise AppError("To'lov topilmadi", 404)
            u = db.get(User, p.user_id)
            return p, u
        p, u = await dbcall(one)
        cap = (f"{head('💳', f'To‘lov #{p.id}')}\n\n👤 {uname(u)} (<code>{u.tg_id}</code>)\n💰 Summa: <b>{money(p.amount)}</b>\n📅 {fdt(p.created_at)}\n"
               f"📌 Holat: <b>{p.status}</b>" + (f"\n💬 {esc(p.reason)}" if p.reason else ""))
        rows = ([[btn("✅ Tasdiqlash", f"a:py:ok:{p.id}"), btn("❌ Rad etish", f"a:py:no:{p.id}")]] if p.status == "pending" else []) + [[btn("⬅️ To'lovlar", "a:py")]]
        f = settings.DATA_DIR / "receipts" / p.receipt
        await ev.answer()
        if p.receipt and f.exists():
            return await ev.message.answer_photo(FSInputFile(f), caption=cap, reply_markup=ikb(rows))
        return await ev.message.answer(cap + "\n\n⚠️ Chek fayli topilmadi.", reply_markup=ikb(rows))
    if act == "ok":
        def ok(db):
            p = billing.decide_payment(db, int(a[1]), True, ctx.tg_id)
            audit(db, ctx, "payment-ok", f"#{p.id} {p.amount}")
            return p
        p = await dbcall(ok)
        await ev.answer("✅ Tasdiqlandi")
        return await ev.message.answer(f"✅ To'lov <b>#{p.id}</b> tasdiqlandi: {money(p.amount)}", reply_markup=ikb([[btn("⬅️ To'lovlar", "a:py")]]))
    if act == "no":
        return await ask(ev, state, Adm.pay_reject, f"{head('❌', 'Rad etish')}\n\nRad etish <b>sababini</b> yozing (foydalanuvchiga yuboriladi).", pid=int(a[1]))
    if act == "cd":
        c = await dbcall(lambda db: billing.card_info(db))
        rows = [[btn("✏️ Karta raqami", "a:py:ce:card_number"), btn("✏️ Egasi", "a:py:ce:card_holder")], [btn("✏️ Minimal summa", "a:py:ce:min")], [btn("⬅️ To'lovlar", "a:py")]]
        return await show(ev, f"{head('💳', 'To‘lov kartasi')}\n\nRaqam: <code>{esc(c['card_number']) or '—'}</code>\nEgasi: <b>{esc(c['card_holder']) or '—'}</b>\nMinimal summa: <b>{money(c['min'])}</b>", ikb(rows))
    if act == "ce":
        return await ask(ev, state, Adm.card_edit, f"{head('✏️', 'Karta sozlamasi')}\n\nYangi qiymatni yuboring.", field=a[1])


async def in_pay_reject(m, state, ctx, d):
    def work(db):
        p = billing.decide_payment(db, d["pid"], False, ctx.tg_id, m.text.strip())
        audit(db, ctx, "payment-no", f"#{p.id}")
        return p
    p = await dbcall(work)
    await state.clear()
    await m.answer(f"❌ To'lov <b>#{p.id}</b> rad etildi.", reply_markup=ikb([[btn("⬅️ To'lovlar", "a:py")]]))


async def in_card_edit(m, state, ctx, d):
    def work(db):
        if d["field"] == "min":
            platform.set_setting(db, "topup_min", adminops.num(m.text, "Minimal summa", 1))
        else:
            platform.set_setting(db, d["field"], m.text.strip()[:60])
        audit(db, ctx, "card-set", d["field"])
    await dbcall(work)
    await state.clear()
    await m.answer("✅ Saqlandi.", reply_markup=ikb([[btn("💳 Karta sozlamalari", "a:py:cd")]]))


# ---------- reklama ----------
def bc_text(bc: Broadcast) -> str:
    st = {"draft": "📝 qoralama", "running": "▶️ yuborilmoqda", "stopped": "⏸ to'xtatilgan", "done": "✅ tugagan"}[bc.status]
    pct = int((bc.sent + bc.failed) / bc.total * 100) if bc.total else 0
    bar = "█" * (pct // 10) + "░" * (10 - pct // 10)
    target = "Hammaga" if bc.target == "all" else f"Shablon #{bc.template_id} egalariga"
    return (f"{head('📣', f'Reklama #{bc.id}', st)}\n\n{esc((bc.text or '(media)')[:300])}{' 📎' if bc.media_type else ''}\n\n🎯 Maqsad: <b>{target}</b>\n"
            f"👥 Qabul qiluvchilar: <b>{bc.total}</b>\n<code>{bar}</code> {pct}%\n✅ Yuborildi: <b>{bc.sent}</b> · ❌ Xato: <b>{bc.failed}</b>")


def bc_kb(bc: Broadcast):
    go = btn("⏹ To'xtatish", f"a:bc:sp:{bc.id}") if bc.status == "running" else (btn("▶️ Boshlash", f"a:bc:go:{bc.id}") if bc.status != "done" else btn("✅ Tugagan", f"a:bc:v:{bc.id}"))
    return ikb([[btn("👁 Preview", f"a:bc:pv:{bc.id}"), go], [btn("🔄 Yangilash", f"a:bc:v:{bc.id}")], [btn("⬅️ Reklamalar", "a:bc")]])


def _bc(db, bid) -> Broadcast:
    bc = db.get(Broadcast, bid)
    if not bc:
        raise AppError("Reklama topilmadi", 404)
    return bc


async def sec_bc(ev, state, ctx, a):
    act = a[0] if a else "l"
    if act == "l":
        items = await dbcall(lambda db: [(b.id, b.status, b.sent, b.total) for b in db.scalars(select(Broadcast).order_by(Broadcast.id.desc()).limit(8))])
        rows = [[btn(f"📣 #{i} · {s} · {sn}/{t}", f"a:bc:v:{i}")] for i, s, sn, t in items] + [[btn("➕ Yangi reklama", "a:bc:new")], BACK]
        return await show(ev, f"{head('📣', 'Reklama')}\n\nOmmaviy xabar yuborish. Yangi reklama yarating yoki mavjudini boshqaring 👇", ikb(rows))
    if act == "new":
        return await ask(ev, state, Adm.bc_content, f"{head('📣', 'Yangi reklama', '1/3 · Kontent')}\n\n<b>Matn</b> yuboring yoki <b>rasm / video</b>ni izoh bilan yuboring.\n<i>HTML: &lt;b&gt;qalin&lt;/b&gt;, &lt;i&gt;kursiv&lt;/i&gt;, &lt;a href=...&gt;havola&lt;/a&gt;</i>")
    if act == "sk":
        return await bc_target(ev, state, {**(await state.get_data()), "buttons": []})
    if act == "tg":
        d = await state.get_data()
        tpl = int(a[2]) if len(a) > 2 else 0
        target = a[1]
        return await bc_create(ev, state, ctx, d, target, tpl)
    if act == "v":
        text, kb = await dbcall(lambda db: (lambda bc: (bc_text(bc), bc_kb(bc)))(_bc(db, int(a[1]))))
        return await show(ev, text, kb)
    if act == "pv":
        def pv(db):
            broadcast.preview(_bc(db, int(a[1])), ctx.tg_id)
        await dbcall(pv)
        return await ev.answer("👁 Preview o'zingizga yuborildi", show_alert=True)
    if act in ("go", "sp"):
        def go(db):
            bc = _bc(db, int(a[1]))
            (broadcast.start if act == "go" else broadcast.stop)(db, bc)
            audit(db, ctx, "broadcast-start" if act == "go" else "broadcast-stop", f"#{bc.id}")
            return bc_text(bc), bc_kb(bc)
        text, kb = await dbcall(go)
        return await show(ev, text, kb)


async def bc_target(ev, state, d):
    await state.update_data(**d)
    tpls = await dbcall(lambda db: [(t.id, t.name) for t in db.scalars(select(BotTemplate).where(BotTemplate.deleted == False))])  # noqa: E712
    rows = [[btn("👥 Barcha foydalanuvchilar", "a:bc:tg:all")]] + [[btn(f"🧩 {n} egalari", f"a:bc:tg:template:{i}")] for i, n in tpls]
    await show(ev, f"{head('📣', 'Yangi reklama', '3/3 · Kimga')}\n\nReklama kimga yuboriladi?", ikb(rows))


async def bc_create(ev, state, ctx, d, target, tpl):
    def work(db):
        if target == "template" and not db.get(BotTemplate, tpl):
            raise AppError("Shablon topilmadi")
        bc = Broadcast(admin_tg=ctx.tg_id, text=d.get("text", ""), media_type=d.get("media_type", ""), media_path=d.get("media_path", ""),
                       buttons=d.get("buttons", []), target=target, template_id=tpl if target == "template" else None)
        db.add(bc)
        db.commit()
        bc.total = broadcast.count_recipients(db, bc)
        db.commit()
        audit(db, ctx, "broadcast-add", f"#{bc.id}")
        return bc_text(bc), bc_kb(bc)
    text, kb = await dbcall(work)
    await state.clear()
    await show(ev, "✅ <b>Reklama yaratildi.</b> Avval «👁 Preview» bilan ko'ring, keyin boshlang.\n\n" + text, kb)


def _save_media(data: bytes, ext: str) -> str:
    d = settings.DATA_DIR / "broadcasts"
    d.mkdir(parents=True, exist_ok=True)
    p = d / (uuid.uuid4().hex + ext)
    p.write_bytes(data)
    return p.as_posix()


async def _bc_content_saved(m, state, **fields):
    await state.update_data(**fields)
    await state.set_state(Adm.bc_buttons)
    await m.answer(f"{head('📣', 'Yangi reklama', '2/3 · Tugmalar')}\n\nInline tugmalar kerak bo'lsa, har qatorda: <code>Matn | https://havola</code>\nKerak bo'lmasa «Tugmasiz» ni bosing.",
                   reply_markup=ikb([[btn("⏭ Tugmasiz", "a:bc:sk")]]))


async def in_bc_content(m, state, ctx, d):
    text = m.text.strip()
    if len(text) > 4000:
        raise AppError("Matn 4000 belgidan oshmasin")
    await _bc_content_saved(m, state, text=text, media_type="", media_path="")


@adm.message(StateFilter(Adm.bc_content), F.photo | F.video)
async def on_bc_media(m: Message, state: FSMContext, uid: int):
    if not await need(m, uid, "broadcast"):
        return
    is_photo = bool(m.photo)
    data = await fetch_file(m.bot, m.photo[-1] if is_photo else m.video)
    caption = (m.caption or "").strip()
    if len(caption) > 1000:
        return await m.answer("⚠️ Izoh 1000 belgidan oshmasin.")
    await _bc_content_saved(m, state, text=caption, media_type="photo" if is_photo else "video", media_path=_save_media(data, ".jpg" if is_photo else ".mp4"))


async def in_bc_buttons(m, state, ctx, d):
    raw = []
    for line in m.text.splitlines():
        if line.strip():
            t, _, u = line.partition("|")
            raw.append({"text": t.strip(), "url": u.strip()})
    d = {**d, "buttons": broadcast.clean_buttons(raw)}
    await bc_target(m, state, d)


# ---------- majburiy obuna ----------
async def sec_fc(ev, state, ctx, a):
    act = a[0] if a else "l"
    if act == "l":
        items = await dbcall(lambda db: [(c.id, c.chat, c.title, c.bot_id) for c in db.scalars(select(ForcedChannel).order_by(ForcedChannel.id))])
        body = "\n".join(f"📢 <b>{esc(ch)}</b> — {esc(t)} · {('bot #' + str(b)) if b else 'butun platforma'}" for _, ch, t, b in items) or "Kanallar yo'q."
        rows = [[btn(f"🗑 {ch}", f"a:fc:del:{i}")] for i, ch, _, _ in items] + [[btn("➕ Kanal qo'shish", "a:fc:add")], BACK]
        return await show(ev, f"{head('📢', 'Majburiy obuna')}\n\n{body}\n\n<i>Asosiy bot kanalda admin bo'lishi kerak.</i>", ikb(rows))
    if act == "add":
        return await ask(ev, state, Adm.forced_chat, f"{head('📢', 'Kanal qo‘shish')}\n\nKanal <b>@username</b> yoki havolasini yuboring.")
    if act == "sc":
        d = await state.get_data()
        if a[1] == "g":
            return await forced_save(ev, state, ctx, d["chat"], None)
        await state.set_state(Adm.forced_bot)
        return await show(ev, f"{head('🤖', 'Bot tanlash')}\n\nQaysi botga? Bot <b>ID raqamini</b> yuboring (Botlar bo'limida ko'rinadi).\n\nBekor qilish: /cancel")
    if act == "del":
        def dl(db):
            c = db.get(ForcedChannel, int(a[1]))
            if c:
                db.delete(c)
                db.commit()
                audit(db, ctx, "forced-del", c.chat)
        await dbcall(dl)
        return await sec_fc(ev, state, ctx, ["l"])


async def forced_save(ev, state, ctx, chat, bot_id):
    def work(db):
        c = forced.add(db, chat, "", bot_id)
        audit(db, ctx, "forced-add", c.chat)
        return c.chat
    ch = await dbcall(work)
    await state.clear()
    await show(ev, f"✅ <b>{esc(ch)}</b> qo'shildi.", ikb([[btn("📢 Majburiy obuna", "a:fc")]]))


async def in_forced_chat(m, state, ctx, d):
    chat = forced.norm_chat(m.text)
    await dbcall(lambda db: forced.verify(chat))  # mavjudligini tekshiradi
    await state.update_data(chat=chat)
    await m.answer(f"{head('📢', esc(chat))}\n\nBu kanal qayerda talab qilinsin?",
                   reply_markup=ikb([[btn("🌐 Butun platforma", "a:fc:sc:g")], [btn("🤖 Aniq bot uchun", "a:fc:sc:b")]]))


async def in_forced_bot(m, state, ctx, d):
    bid = adminops.num(m.text, "Bot ID", 1)
    await forced_save(m, state, ctx, d["chat"], bid)


# ---------- referallar ----------
async def sec_rf(ev, state, ctx, a):
    if a and a[0] == "ed":
        if not ctx.can("settings"):
            return await ev.answer("⛔ Ruxsat yo'q", show_alert=True)
        return await ask(ev, state, Adm.ref_bonus, f"{head('✏️', 'Referal bonusi')}\n\nYangi bonus miqdori (so'm).")

    def work(db):
        bonus = platform.ref_bonus(db)
        total = db.scalar(select(func.count()).select_from(Referral))
        paid = db.scalar(select(func.count()).select_from(Referral).where(Referral.status == "paid"))
        earned = db.scalar(select(func.coalesce(func.sum(Referral.bonus), 0)))
        top = db.execute(select(User.first_name, User.username, func.count(Referral.id)).join(User, User.id == Referral.inviter_id)
                         .group_by(User.id, User.first_name, User.username).order_by(func.count(Referral.id).desc()).limit(5)).all()
        return bonus, total, paid, earned, top
    bonus, total, paid, earned, top = await dbcall(work)
    medals = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
    board = "\n".join(f"{medals[i]} {esc(n or u or '-')} — <b>{c}</b>" for i, (n, u, c) in enumerate(top)) or "Hali yo'q."
    rows = ([[btn("✏️ Bonusni o'zgartirish", "a:rf:ed")]] if ctx.can("settings") else []) + [BACK]
    await show(ev, f"{head('🎁', 'Referallar')}\n\n💵 Bonus: <b>{money(bonus)}</b>\n👥 Takliflar: <b>{total}</b> · To'langan: <b>{paid}</b>\n💰 Jami to'langan: <b>{money(earned)}</b>\n\n🏆 <b>Eng faollar</b>\n{board}", ikb(rows))


async def in_ref_bonus(m, state, ctx, d):
    def work(db):
        platform.set_setting(db, "ref_bonus", adminops.num(m.text, "Bonus"))
        audit(db, ctx, "settings", "ref_bonus")
    await dbcall(work)
    await state.clear()
    await m.answer("✅ Saqlandi.", reply_markup=ikb([[btn("🎁 Referallar", "a:rf")]]))


# ---------- support ----------
def _ticket(db, tid):
    t = db.get(Ticket, tid)
    if not t:
        raise AppError("Murojaat topilmadi", 404)
    u = db.get(User, t.user_id)
    msgs = db.scalars(select(TicketMessage).where(TicketMessage.ticket_id == tid).order_by(TicketMessage.id))
    body = "\n\n".join(f"{'🛠 <b>Support</b>' if m.staff else '👤 <b>' + uname(u) + '</b>'} · {m.created_at:%d.%m %H:%M}\n{esc(m.text)}" for m in msgs)
    text = f"{head('💬', f'#{t.id} · {esc(t.subject)}', t.status)}\n\n{body[-3300:]}"
    rows = ([[btn("✍️ Javob yozish", f"a:tk:rp:{tid}"), btn("🔒 Yopish", f"a:tk:cl:{tid}")]] if t.status != "closed" else []) + [[btn("⬅️ Murojaatlar", "a:tk")]]
    return text, ikb(rows)


async def sec_tk(ev, state, ctx, a):
    act = a[0] if a else "l"
    if act == "l":
        items = await dbcall(lambda db: [(t.id, t.subject, t.status) for t in db.scalars(select(Ticket).where(Ticket.status != "closed").order_by(Ticket.updated_at.desc()).limit(12))])
        rows = [[btn(f"{'🆕' if s == 'open' else '✅'} #{i} {sub[:30]}", f"a:tk:v:{i}")] for i, sub, s in items] + [BACK]
        return await show(ev, f"{head('💬', 'Support')}\n\n" + ("Ochiq murojaatlar 👇" if items else "Ochiq murojaatlar yo'q 🎉"), ikb(rows))
    if act == "v":
        text, kb = await dbcall(_ticket, int(a[1]))
        return await show(ev, text, kb)
    if act == "rp":
        return await ask(ev, state, Adm.ticket_reply, f"{head('✍️', 'Javob yozish')}\n\nFoydalanuvchiga javob matnini yuboring.", tid=int(a[1]))
    if act == "cl":
        def cl(db):
            t = db.get(Ticket, int(a[1]))
            t.status, t.updated_at = "closed", utcnow()
            db.commit()
            audit(db, ctx, "ticket-close", f"#{t.id}")
            return _ticket(db, t.id)
        text, kb = await dbcall(cl)
        return await show(ev, text, kb)


async def in_ticket_reply(m, state, ctx, d):
    def work(db):
        t = db.get(Ticket, d["tid"])
        db.add(TicketMessage(ticket_id=t.id, staff=True, text=m.text.strip()[:3000]))
        t.status, t.updated_at = "answered", utcnow()
        db.commit()
        notify(db, db.get(User, t.user_id), f"Murojaatingizga javob berildi (#{t.id})", m.text.strip()[:300], "support")
        audit(db, ctx, "ticket-reply", f"#{t.id}")
        return _ticket(db, t.id)
    text, kb = await dbcall(work)
    await state.clear()
    await m.answer("✅ Javob yuborildi.")
    await m.answer(text, reply_markup=kb)


# ---------- adminlar (faqat Super Admin) ----------
def perms_kb(sel: set):
    rows = grid([btn(f"{'✅' if p in sel else '⬜'} {p}", f"a:ad:pm:{p}") for p in platform.PERMS], 2)
    return ikb(rows + [[btn("💾 Saqlash", "a:ad:sv")], [btn("⬅️ Adminlar", "a:ad")]])


async def sec_ad(ev, state, ctx, a):
    act = a[0] if a else "l"
    if act == "l":
        items = await dbcall(lambda db: [(x.tg_id, x.perms, x.note) for x in db.scalars(select(Admin))])
        sup = "\n".join(f"👑 <code>{i}</code> — Super Admin" for i in sorted(settings.SUPER_ADMIN_IDS))
        body = sup + ("\n" if items else "") + "\n".join(f"🛡 <code>{i}</code> — {esc(', '.join(p) or 'ruxsatsiz')}" for i, p, _ in items)
        rows = [[btn(f"✏️ {i}", f"a:ad:ed:{i}"), btn("🗑", f"a:ad:del:{i}")] for i, _, _ in items] + [[btn("➕ Admin qo'shish", "a:ad:add")], BACK]
        return await show(ev, f"{head('👮', 'Adminlar va ruxsatlar')}\n\n{body}", ikb(rows))
    if act == "add":
        return await ask(ev, state, Adm.admin_id, f"{head('➕', 'Admin qo‘shish')}\n\nYangi adminning <b>Telegram ID</b> raqamini yuboring.")
    if act == "ed":
        tg = int(a[1])
        perms = await dbcall(lambda db: set(db.scalar(select(Admin).where(Admin.tg_id == tg)).perms or []))
        await state.update_data(tg=tg, perms=sorted(perms))
        return await show(ev, f"{head('🛡', f'Admin {tg}', 'Ruxsatlarni belgilang')}", perms_kb(perms))
    if act == "pm":
        d = await state.get_data()
        if "tg" not in d:
            raise AppError("Avval adminning Telegram ID raqamini kiriting")
        sel = set(d.get("perms", []))
        sel.symmetric_difference_update({a[1]})
        await state.update_data(perms=sorted(sel))
        return await show(ev, f"{head('🛡', 'Admin ' + str(d['tg']), 'Ruxsatlarni belgilang')}", perms_kb(sel))
    if act == "sv":
        d = await state.get_data()
        if "tg" not in d:
            raise AppError("Avval adminning Telegram ID raqamini kiriting")

        def sv(db):
            if d["tg"] in settings.SUPER_ADMIN_IDS:
                raise AppError("Bu Super Admin")
            perms = [p for p in d.get("perms", []) if p in platform.PERMS]
            row = db.scalar(select(Admin).where(Admin.tg_id == d["tg"]))
            if row:
                row.perms = perms
            else:
                db.add(Admin(tg_id=d["tg"], perms=perms))
            db.commit()
            audit(db, ctx, "admin-set", f"{d['tg']} {','.join(perms)}")
        await dbcall(sv)
        await state.clear()
        return await show(ev, "✅ <b>Saqlandi.</b>", ikb([[btn("👮 Adminlar", "a:ad")]]))
    if act == "del":
        def dl(db):
            row = db.scalar(select(Admin).where(Admin.tg_id == int(a[1])))
            if row:
                db.delete(row)
                db.commit()
                audit(db, ctx, "admin-del", a[1])
        await dbcall(dl)
        return await sec_ad(ev, state, ctx, ["l"])


async def in_admin_id(m, state, ctx, d):
    tg = adminops.num(m.text, "Telegram ID", 10000, 999_999_999_999_999)
    await state.update_data(tg=tg, perms=[])
    await state.set_state(None)
    await m.answer(f"{head('🛡', f'Admin {tg}', 'Ruxsatlarni belgilang')}", reply_markup=perms_kb(set()))


# ---------- loglar / sozlamalar ----------
async def sec_lg(ev, state, ctx, a):
    rows = await dbcall(lambda db: [(x.created_at, x.admin_tg, x.action, x.detail) for x in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(20))])
    body = "\n".join(f"<code>{t:%d.%m %H:%M}</code> {ad} · <b>{esc(ac)}</b> {esc(de)}" for t, ad, ac, de in rows) or "Loglar yo'q."
    await show(ev, f"{head('📜', 'Loglar', 'So‘nggi 20 ta')}\n\n{body}", ikb([BACK]))


SET_LABELS = {"platform_name": "Platforma nomi", "guide_text": "Qo'llanma matni", "support_text": "Support matni", "topup_min": "Minimal to'ldirish summasi"}


async def sec_se(ev, state, ctx, a):
    if a and a[0] == "ed":
        return await ask(ev, state, Adm.set_edit, f"{head('✏️', SET_LABELS[a[1]])}\n\nYangi qiymatni yuboring.", key=a[1])
    s = await dbcall(lambda db: platform.all_settings(db))
    body = "\n".join(f"▫️ <b>{lbl}</b>\n<i>{esc(str(s[k])[:80])}</i>" for k, lbl in SET_LABELS.items())
    rows = grid([btn(f"✏️ {lbl}", f"a:se:ed:{k}") for k, lbl in SET_LABELS.items()], 2) + [BACK]
    await show(ev, f"{head('⚙️', 'Sozlamalar')}\n\n{body}", ikb(rows))


async def in_set_edit(m, state, ctx, d):
    def work(db):
        v = str(adminops.num(m.text, "Qiymat", 1)) if d["key"] == "topup_min" else m.text.strip()[:3000]
        platform.set_setting(db, d["key"], v)
        audit(db, ctx, "settings", d["key"])
    await dbcall(work)
    await state.clear()
    await m.answer("✅ Saqlandi.", reply_markup=ikb([[btn("⚙️ Sozlamalar", "a:se")]]))


# ---------- yo'naltiruvchilar ----------
ROUTES = {"home": home, "st": sec_st, "tp": sec_tp, "us": sec_us, "bt": sec_bt, "py": sec_py, "bc": sec_bc, "fc": sec_fc, "rf": sec_rf,
          "tk": sec_tk, "ad": sec_ad, "lg": sec_lg, "se": sec_se}
INPUTS = {"tpl_name": ("templates", in_tpl_name), "tpl_desc": ("templates", in_tpl_desc), "tpl_feat": ("templates", in_tpl_feat),
          "tpl_cprice": ("templates", in_tpl_cprice), "tpl_trial": ("templates", in_tpl_trial), "tpl_mprice": ("templates", in_tpl_mprice),
          "tpl_edit": ("templates", in_tpl_edit), "user_q": ("users", in_user_q), "user_bal": ("users", in_user_bal), "bot_days": ("bots", in_bot_days),
          "pay_reject": ("payments", in_pay_reject), "card_edit": ("payments", in_card_edit), "bc_content": ("broadcast", in_bc_content),
          "bc_buttons": ("broadcast", in_bc_buttons), "forced_chat": ("forced", in_forced_chat), "forced_bot": ("forced", in_forced_bot),
          "ref_bonus": ("settings", in_ref_bonus), "admin_id": ("admins", in_admin_id), "ticket_reply": ("support", in_ticket_reply),
          "set_edit": ("settings", in_set_edit)}


@adm.callback_query(F.data.startswith("a:"))
async def on_callback(cb: CallbackQuery, state: FSMContext, uid: int):
    parts = cb.data.split(":")[1:]
    sec = parts[0]
    if sec not in ROUTES:
        return await cb.answer()
    ctx = await need(cb, uid, PERM[sec])
    if not ctx:
        return
    if (sec, parts[1] if len(parts) > 1 else "") not in KEEP_STATE:
        await state.clear()
    await ROUTES[sec](cb, state, ctx, parts[1:])


@adm.message(StateFilter(*Adm.__all_states__), F.text, ~F.text.startswith("/"), ~F.text.in_(MENU_TEXTS))
async def on_input(m: Message, state: FSMContext, uid: int):
    name = (await state.get_state()).split(":")[-1]
    if name not in INPUTS:
        return await m.answer("⚠️ Bu qadamda matn emas, fayl/rasm yuboring (yoki /cancel).")
    perm, fn = INPUTS[name]
    ctx = await need(m, uid, perm)
    if not ctx:
        return await state.clear()
    await fn(m, state, ctx, await state.get_data())


@adm.message(Command("hammaga"))
async def send_to_all_bots(m: Message, uid: int):
    text = m.text.partition(" ")[2].strip()

    if not text:
        return await m.answer("Foydalanish: /hammaga Xabar matni")
    if await need(m, uid, "broadcast"):
        r = await dbcall(botsend.send_all, text)
        await m.answer(f"✅ Yuborildi: {r[0]}, xato: {r[1]}")


@adm.message(Command("tariflar"))
async def edit_tariffs(m: Message, uid: int):
    if not await need(m, uid, "templates"):
        return
    parts = m.text.split(maxsplit=2)
    if len(parts) < 2 or not parts[1].isdigit():
        names = await dbcall(lambda db: [f"{t.id} — {t.name}" for t in db.query(BotTemplate).filter_by(deleted=False)])
        return await m.answer("\n".join(names) + "\n\n/tariflar ID standart\nyoki /tariflar ID va har qatorda:\nnomi|narx|buyurtma|API|111110", parse_mode=None)

    def work(db):
        t = db.get(BotTemplate, int(parts[1]))
        if not t:
            raise AppError("Shablon topilmadi")
        if len(parts) == 3:
            t.tariffs = tariffs.parse(tariffs.STANDARD if parts[2].strip() == "standart" else parts[2])
            db.commit()
        return "\n\n".join(map(tariffs.card, t.tariffs or [])) or "Tarif yo'q"

    try:
        await m.answer(await dbcall(work), parse_mode=None)
    except AppError as e:
        await m.answer(e.message, parse_mode=None)


@adm.message(Command("tarif"))
async def my_tariffs(m: Message, uid: int):
    def work(db):
        rows = []
        for b in db.query(Bot).filter_by(owner_id=uid, deleted=False):
            if db.get(BotTemplate, b.template_id).tariffs:
                rows.append([btn(f"🤖 {b.name}", f"tf:{b.id}")])
        return rows

    rows = await dbcall(work)
    await m.answer("Botni tanlang:" if rows else "Tarifli botingiz yo'q.", reply_markup=ikb(rows) if rows else None)


@adm.callback_query(F.data.regexp(r"^t[fcb]:"))
async def tariff_click(c: CallbackQuery, uid: int):
    kind, *n = c.data.split(":")
    n = [int(x) for x in n]

    def work(db):
        b = db.get(Bot, n[0])
        if not b or b.owner_id != uid or b.deleted:
            raise AppError("Bot topilmadi")
        items = db.get(BotTemplate, b.template_id).tariffs or []
        if kind == "tf":
            now = b.tariff["name"] if b.tariff else "yo'q"
            return (f"Joriy tarif: {now}\n\n" + "\n\n".join(map(tariffs.card, items)),
                    [[btn(f"{t['name']} — {money(t['price'])}", f"tc:{b.id}:{i}")] for i, t in enumerate(items)])
        if kind == "tc":
            t = items[n[1]]
            return tariffs.card(t) + "\n\nSotib olasizmi?", [[btn("✅ Tasdiqlash", f"tb:{b.id}:{n[1]}:{t['price']}")]]
        until = tariffs.buy(db, uid, b.id, n[1], n[2])
        return f"✅ Tarif faollashdi: {until:%d.%m.%Y} gacha", []

    try:
        text, rows = await dbcall(work)
    except (AppError, IndexError) as e:
        return await c.answer(getattr(e, "message", "Tarif topilmadi"), show_alert=True)
    await c.answer()
    await c.message.answer(text, reply_markup=ikb(rows) if rows else None, parse_mode=None)
