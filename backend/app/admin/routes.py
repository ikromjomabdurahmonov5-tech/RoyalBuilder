"""Super Admin API. Har bir endpoint backendda ruxsatni tekshiradi."""
import json
import shutil
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select

from ..api.deps import any_admin, need
from ..api.user import pay_view, save_upload, thread, tpl_view
from ..config import settings
from ..database import get_db
from ..errors import AppError
from ..models import (Admin, AuditLog, Bot, BotTemplate, Broadcast, ForcedChannel, Payment, Referral, Ticket, TicketMessage,
                      Transaction, User, utcnow)
from ..schemas import AdminIn, AdjustIn, BlockIn, DaysIn, ForcedIn, RejectIn, ReplyIn, SettingsIn
from ..services import billing, botsvc, broadcast, forced, platform, telegram
from ..services.notify import notify
from ..services.runner import get_runner, tpl_dir

router = APIRouter(prefix="/api/admin")
SETTING_KEYS = ("platform_name", "card_number", "card_holder", "ref_bonus", "topup_min", "guide_text", "support_text")


@router.get("/me")
def admin_me(ctx=Depends(any_admin)):
    return {"is_super": ctx.is_super, "perms": sorted(ctx.perms), "tg_id": ctx.tg_id}


# ---------- statistika ----------
def _count(db, model, *where):
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def _sum(db, col, *where):
    return db.scalar(select(func.coalesce(func.sum(col), 0)).where(*where)) or 0


@router.get("/stats")
def stats(ctx=Depends(need("stats")), db=Depends(get_db)):
    now, today = utcnow(), platform.day_start_utc()
    live = Bot.deleted == False  # noqa: E712
    ok = Payment.status == "approved"
    series, income = [], {}
    for i in range(13, -1, -1):
        a = today - timedelta(days=i)
        b = a + timedelta(days=1)
        series.append({"date": (a + timedelta(hours=settings.TZ_OFFSET)).strftime("%d.%m"),
                       "users": _count(db, User, User.created_at >= a, User.created_at < b),
                       "income": _sum(db, Payment.amount, ok, Payment.decided_at >= a, Payment.decided_at < b)})
    return {
        "users_total": _count(db, User), "users_today": _count(db, User, User.created_at >= today),
        "users_active": _count(db, User, User.last_seen >= now - timedelta(days=7)),
        "bots_total": _count(db, Bot, live), "bots_running": _count(db, Bot, live, Bot.status == "running"),
        "bots_stopped": _count(db, Bot, live, Bot.status.in_(("stopped", "expired", "error"))),
        "bots_trial": _count(db, Bot, live, Bot.paid_until == None, Bot.trial_until > now),  # noqa: E711
        "income_total": _sum(db, Payment.amount, ok), "income_today": _sum(db, Payment.amount, ok, Payment.decided_at >= today),
        "payments_pending": _count(db, Payment, Payment.status == "pending"),
        "payments_pending_sum": _sum(db, Payment.amount, Payment.status == "pending"),
        "tickets_open": _count(db, Ticket, Ticket.status == "open"),
        "runtime": get_runner().name, "isolated": get_runner().isolated, "series": series}


# ---------- bot shablonlari ----------
def _tpl_admin(t: BotTemplate) -> dict:
    d = tpl_dir(t.id)
    return {**tpl_view(t), "hidden": t.hidden, "version": t.version, "has_main": (d / "main.py").exists(),
            "has_requirements": (d / "requirements.txt").exists(), "has_env": (d / ".env").exists(),
            "bots": 0}


def _int(v, name, lo=0, hi=100_000_000):
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise AppError(f"{name} raqam bo'lsin")
    if not lo <= n <= hi:
        raise AppError(f"{name} {lo}-{hi} oralig'ida bo'lsin")
    return n


async def _read(f: UploadFile | None, limit=1_000_000):
    if f is None or not getattr(f, "filename", ""):
        return None
    data = await f.read()
    if len(data) > limit:
        raise AppError("Fayl juda katta")
    return data


async def _save_files(t: BotTemplate, main_py, env_file, reqs, image) -> bool:
    d = tpl_dir(t.id)
    d.mkdir(parents=True, exist_ok=True)
    code_changed = False
    m, e, r, im = await _read(main_py), await _read(env_file), await _read(reqs), await _read(image, 3_000_000)
    if m is not None:
        try:
            compile(m.decode("utf-8-sig"), "main.py", "exec")
        except (SyntaxError, UnicodeDecodeError) as ex:
            raise AppError(f"main.py da xato: {ex}")
        (d / "main.py").write_bytes(m)
        code_changed = True
    if r is not None:
        (d / "requirements.txt").write_bytes(r)
        code_changed = True
    if e is not None:
        (d / ".env").write_bytes(e)
    if im is not None:
        if not im.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n", b"RIFF")):
            raise AppError("Rasm JPG, PNG yoki WEBP bo'lsin")
        for old in d.glob("image.*"):
            old.unlink()
        name = "image" + (".png" if im.startswith(b"\x89PNG") else ".jpg")
        (d / name).write_bytes(im)
        t.image = name
    return code_changed


@router.get("/templates")
def templates(ctx=Depends(need("templates")), db=Depends(get_db)):
    out = []
    for t in db.scalars(select(BotTemplate).where(BotTemplate.deleted == False).order_by(BotTemplate.id.desc())):  # noqa: E712
        v = _tpl_admin(t)
        v["bots"] = _count(db, Bot, Bot.template_id == t.id, Bot.deleted == False)  # noqa: E712
        out.append(v)
    return out


def _features(raw: str) -> list:
    return [x.strip() for x in raw.replace("\r", "").replace(",", "\n").split("\n") if x.strip()][:12]


@router.post("/templates")
async def template_create(name: str = Form(...), description: str = Form(""), features: str = Form(""), create_price: int = Form(0),
                          trial_days: int = Form(3), monthly_price: int = Form(10000), hidden: bool = Form(False),
                          main_py: UploadFile = File(None), env_file: UploadFile = File(None), requirements: UploadFile = File(None),
                          image: UploadFile = File(None), ctx=Depends(need("templates")), db=Depends(get_db)):
    if not name.strip():
        raise AppError("Nomi kerak")
    t = BotTemplate(name=name.strip()[:80], description=description.strip()[:2000], features=_features(features),
                    create_price=_int(create_price, "Yaratish narxi"), trial_days=_int(trial_days, "Sinov muddati", 0, 365),
                    monthly_price=_int(monthly_price, "Oylik narx"), hidden=hidden)
    db.add(t)
    db.flush()
    try:
        await _save_files(t, main_py, env_file, requirements, image)
    except Exception:
        db.rollback()
        shutil.rmtree(tpl_dir(t.id), ignore_errors=True)
        raise
    db.commit()
    platform.audit(db, ctx.tg_id, "template-add", t.name)
    return _tpl_admin(t)


@router.post("/templates/{tid}")
async def template_update(tid: int, name: str = Form(...), description: str = Form(""), features: str = Form(""), create_price: int = Form(0),
                          trial_days: int = Form(3), monthly_price: int = Form(10000), hidden: bool = Form(False),
                          main_py: UploadFile = File(None), env_file: UploadFile = File(None), requirements: UploadFile = File(None),
                          image: UploadFile = File(None), ctx=Depends(need("templates")), db=Depends(get_db)):
    t = db.get(BotTemplate, tid)
    if not t or t.deleted:
        raise AppError("Shablon topilmadi", 404)
    t.name, t.description, t.features = name.strip()[:80] or t.name, description.strip()[:2000], _features(features)
    t.create_price, t.trial_days = _int(create_price, "Yaratish narxi"), _int(trial_days, "Sinov muddati", 0, 365)
    t.monthly_price, t.hidden = _int(monthly_price, "Oylik narx"), hidden
    if await _save_files(t, main_py, env_file, requirements, image):
        t.version += 1
    db.commit()
    platform.audit(db, ctx.tg_id, "template-edit", f"{t.id} {t.name}")
    return _tpl_admin(t)


@router.post("/templates/{tid}/toggle")
def template_toggle(tid: int, ctx=Depends(need("templates")), db=Depends(get_db)):
    t = db.get(BotTemplate, tid)
    if not t or t.deleted:
        raise AppError("Shablon topilmadi", 404)
    t.hidden = not t.hidden
    db.commit()
    platform.audit(db, ctx.tg_id, "template-hide" if t.hidden else "template-show", t.name)
    return _tpl_admin(t)


@router.delete("/templates/{tid}")
def template_delete(tid: int, ctx=Depends(need("templates")), db=Depends(get_db)):
    t = db.get(BotTemplate, tid)
    if not t or t.deleted:
        raise AppError("Shablon topilmadi", 404)
    t.deleted = True  # mavjud botlar ishlashda davom etadi, yangi bot yaratib bo'lmaydi
    db.commit()
    platform.audit(db, ctx.tg_id, "template-delete", t.name)
    return {}


# ---------- foydalanuvchilar ----------
def _user_row(db, u: User) -> dict:
    return {"id": u.id, "tg_id": u.tg_id, "first_name": u.first_name, "username": u.username, "balance": u.balance,
            "blocked": u.blocked, "created_at": u.created_at, "last_seen": u.last_seen,
            "bots": _count(db, Bot, Bot.owner_id == u.id, Bot.deleted == False)}  # noqa: E712


@router.get("/users")
def users(q: str = "", offset: int = 0, ctx=Depends(need("users")), db=Depends(get_db)):
    st = select(User).order_by(User.id.desc()).limit(50).offset(max(0, offset))
    q = q.strip().lstrip("@")
    if q:
        like = f"%{q.lower()}%"
        st = st.where(or_(func.lower(User.username).like(like), func.lower(User.first_name).like(like), User.tg_id == (int(q) if q.isdigit() else -1)))
    return [_user_row(db, u) for u in db.scalars(st)]


@router.get("/users/{uid}")
def user_detail(uid: int, ctx=Depends(need("users")), db=Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise AppError("Foydalanuvchi topilmadi", 404)
    tpls = {t.id: t for t in db.scalars(select(BotTemplate))}
    return {**_user_row(db, u), "ref_code": u.ref_code,
            "bots_list": [botsvc.bot_view(b, tpls.get(b.template_id)) for b in db.scalars(select(Bot).where(Bot.owner_id == uid, Bot.deleted == False))],  # noqa: E712
            "payments": [pay_view(p) for p in db.scalars(select(Payment).where(Payment.user_id == uid).order_by(Payment.id.desc()).limit(30))],
            "transactions": [{"delta": t.delta, "balance": t.balance, "kind": t.kind, "note": t.note, "created_at": t.created_at}
                             for t in db.scalars(select(Transaction).where(Transaction.user_id == uid).order_by(Transaction.id.desc()).limit(30))]}


@router.post("/users/{uid}/balance")
def user_balance(uid: int, body: AdjustIn, ctx=Depends(need("users")), db=Depends(get_db)):
    if not db.get(User, uid):
        raise AppError("Foydalanuvchi topilmadi", 404)
    bal = billing.adjust(db, uid, body.delta, body.note.strip()[:120], ctx.tg_id)
    platform.audit(db, ctx.tg_id, "balance", f"user={uid} {body.delta:+d}")
    return {"balance": bal}


@router.post("/users/{uid}/block")
def user_block(uid: int, body: BlockIn, ctx=Depends(need("users")), db=Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise AppError("Foydalanuvchi topilmadi", 404)
    if u.tg_id in settings.SUPER_ADMIN_IDS:
        raise AppError("Super adminni bloklab bo'lmaydi")
    u.blocked = body.blocked
    db.commit()
    platform.audit(db, ctx.tg_id, "block" if body.blocked else "unblock", f"user={uid}")
    return {"blocked": u.blocked}


# ---------- botlar ----------
@router.get("/bots")
def bots(q: str = "", status: str = "", ctx=Depends(need("bots")), db=Depends(get_db)):
    st = select(Bot, User, BotTemplate).join(User, User.id == Bot.owner_id).join(BotTemplate, BotTemplate.id == Bot.template_id)\
        .where(Bot.deleted == False).order_by(Bot.id.desc()).limit(200)  # noqa: E712
    if status:
        st = st.where(Bot.status == status)
    if q.strip():
        like = f"%{q.strip().lstrip('@').lower()}%"
        st = st.where(or_(func.lower(Bot.username).like(like), func.lower(User.username).like(like), func.lower(User.first_name).like(like)))
    return [{**botsvc.bot_view(b, t), "owner": {"id": u.id, "tg_id": u.tg_id, "name": u.first_name, "username": u.username}} for b, u, t in db.execute(st)]


@router.post("/bots/{bid}/{action}")
def bot_action(bid: int, action: str, days: DaysIn | None = None, ctx=Depends(need("bots")), db=Depends(get_db)):
    bot = botsvc.get_bot(db, bid)
    if action == "stop":
        botsvc.stop_bot(db, bot)
    elif action == "start":
        botsvc.start_bot(db, bot)
    elif action == "restart":
        if bot.status == "running":
            botsvc.stop_bot(db, bot)
        botsvc.start_bot(db, bot)
    elif action == "extend":
        n = days.days if days else 30
        base = max(utcnow(), botsvc.effective_until(bot) or utcnow())
        bot.paid_until, bot.reminded_for = base + timedelta(days=n), ""
        was_expired = bot.status == "expired"
        if was_expired:
            bot.status = "starting"
        db.commit()
        notify(db, db.get(User, bot.owner_id), "Obuna uzaytirildi", f"{bot.name}: +{n} kun (admin)", "bots")
        if was_expired:
            botsvc.spawn(botsvc._start_bg, bot.id)
    else:
        raise AppError("Noma'lum amal", 404)
    platform.audit(db, ctx.tg_id, f"bot-{action}", f"bot={bid}")
    return botsvc.bot_view(bot, db.get(BotTemplate, bot.template_id))


@router.get("/bots/{bid}/logs")
def bot_logs(bid: int, ctx=Depends(need("bots")), db=Depends(get_db)):
    return {"logs": botsvc.bot_logs(botsvc.get_bot(db, bid))}


# ---------- reklama ----------
def _bc_view(bc: Broadcast) -> dict:
    return {"id": bc.id, "text": bc.text, "media_type": bc.media_type, "buttons": bc.buttons, "target": bc.target,
            "template_id": bc.template_id, "status": bc.status, "total": bc.total, "sent": bc.sent, "failed": bc.failed,
            "created_at": bc.created_at, "started_at": bc.started_at, "finished_at": bc.finished_at}


@router.get("/broadcasts")
def broadcasts(ctx=Depends(need("broadcast")), db=Depends(get_db)):
    return [_bc_view(b) for b in db.scalars(select(Broadcast).order_by(Broadcast.id.desc()).limit(50))]


@router.post("/broadcasts")
async def broadcast_create(text: str = Form(""), target: str = Form("all"), template_id: int = Form(0), buttons: str = Form("[]"),
                           media: UploadFile = File(None), ctx=Depends(need("broadcast")), db=Depends(get_db)):
    try:
        btns = broadcast.clean_buttons(json.loads(buttons or "[]"))
    except (json.JSONDecodeError, AttributeError):
        raise AppError("Tugmalar formati noto'g'ri")
    if target not in ("all", "template"):
        raise AppError("Maqsad noto'g'ri")
    if target == "template" and not db.get(BotTemplate, template_id):
        raise AppError("Shablon tanlang")
    data = await _read(media, 20_000_000)
    mtype, mpath = "", ""
    if data is not None:
        if data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n")):
            mtype = "photo"
        elif data[4:8] == b"ftyp" or data.startswith(b"\x1aE\xdf\xa3"):
            mtype = "video"
        else:
            raise AppError("Media rasm (JPG/PNG) yoki video (MP4) bo'lsin")
        d = settings.DATA_DIR / "broadcasts"
        d.mkdir(parents=True, exist_ok=True)
        mpath = (d / (uuid.uuid4().hex + (".mp4" if mtype == "video" else ".jpg"))).as_posix()
        open(mpath, "wb").write(data)
    text = text.strip()
    if not text and not mtype:
        raise AppError("Matn yoki media kerak")
    if len(text) > 4000:
        raise AppError("Matn 4000 belgidan oshmasin")
    bc = Broadcast(admin_tg=ctx.tg_id, text=text, media_type=mtype, media_path=mpath, buttons=btns, target=target,
                   template_id=template_id if target == "template" else None)
    db.add(bc)
    db.commit()
    bc.total = broadcast.count_recipients(db, bc)
    db.commit()
    platform.audit(db, ctx.tg_id, "broadcast-add", f"#{bc.id}")
    return _bc_view(bc)


def _bc(db, bid) -> Broadcast:
    bc = db.get(Broadcast, bid)
    if not bc:
        raise AppError("Reklama topilmadi", 404)
    return bc


@router.post("/broadcasts/{bid}/preview")
def broadcast_preview(bid: int, ctx=Depends(need("broadcast")), db=Depends(get_db)):
    broadcast.preview(_bc(db, bid), ctx.tg_id)
    return {}


@router.post("/broadcasts/{bid}/start")
def broadcast_start(bid: int, ctx=Depends(need("broadcast")), db=Depends(get_db)):
    bc = _bc(db, bid)
    broadcast.start(db, bc)
    platform.audit(db, ctx.tg_id, "broadcast-start", f"#{bid}")
    return _bc_view(bc)


@router.post("/broadcasts/{bid}/stop")
def broadcast_stop(bid: int, ctx=Depends(need("broadcast")), db=Depends(get_db)):
    bc = _bc(db, bid)
    broadcast.stop(db, bc)
    platform.audit(db, ctx.tg_id, "broadcast-stop", f"#{bid}")
    return _bc_view(bc)


# ---------- majburiy obuna ----------
def _fc_view(c: ForcedChannel) -> dict:
    return {"id": c.id, "chat": c.chat, "title": c.title, "bot_id": c.bot_id, "url": forced.link_of(c.chat)}


def _norm_chat(chat: str) -> str:
    chat = chat.strip().replace("https://t.me/", "@").replace("t.me/", "@")
    if not (chat.startswith("@") or chat.lstrip("-").isdigit()):
        chat = "@" + chat
    return chat


def _verify(chat: str) -> str:
    if not settings.MAIN_BOT_TOKEN:
        return ""
    try:
        return telegram.chat_info(chat).get("title", "")
    except telegram.TgError:
        raise AppError("Kanal topilmadi yoki asosiy bot kanalda admin emas. Botni kanalga admin qiling")


@router.get("/forced")
def forced_list(ctx=Depends(need("forced")), db=Depends(get_db)):
    return [_fc_view(c) for c in db.scalars(select(ForcedChannel).order_by(ForcedChannel.id))]


@router.post("/forced")
def forced_add(body: ForcedIn, ctx=Depends(need("forced")), db=Depends(get_db)):
    chat = _norm_chat(body.chat)
    if body.bot_id and not db.get(Bot, body.bot_id):
        raise AppError("Bot topilmadi", 404)
    if db.scalar(select(ForcedChannel).where(ForcedChannel.chat == chat, ForcedChannel.bot_id == body.bot_id)):
        raise AppError("Bu kanal allaqachon qo'shilgan")
    c = ForcedChannel(chat=chat, title=(body.title or _verify(chat))[:100], bot_id=body.bot_id)
    db.add(c)
    db.commit()
    platform.audit(db, ctx.tg_id, "forced-add", chat)
    return _fc_view(c)


@router.put("/forced/{cid}")
def forced_edit(cid: int, body: ForcedIn, ctx=Depends(need("forced")), db=Depends(get_db)):
    c = db.get(ForcedChannel, cid)
    if not c:
        raise AppError("Kanal topilmadi", 404)
    c.chat, c.title, c.bot_id = _norm_chat(body.chat), body.title[:100], body.bot_id
    db.commit()
    platform.audit(db, ctx.tg_id, "forced-edit", c.chat)
    return _fc_view(c)


@router.delete("/forced/{cid}")
def forced_delete(cid: int, ctx=Depends(need("forced")), db=Depends(get_db)):
    c = db.get(ForcedChannel, cid)
    if c:
        db.delete(c)
        db.commit()
        platform.audit(db, ctx.tg_id, "forced-del", c.chat)
    return {}


# ---------- to'lovlar ----------
@router.get("/payments")
def payments(status: str = "pending", ctx=Depends(need("payments")), db=Depends(get_db)):
    st = select(Payment, User).join(User, User.id == Payment.user_id).order_by(Payment.id.desc()).limit(200)
    if status != "all":
        st = st.where(Payment.status == status)
    return [{**pay_view(p), "user": {"id": u.id, "name": u.first_name, "username": u.username, "tg_id": u.tg_id}} for p, u in db.execute(st)]


@router.get("/payments/{pid}/receipt")
def payment_receipt(pid: int, ctx=Depends(need("payments")), db=Depends(get_db)):
    p = db.get(Payment, pid)
    if not p or not p.receipt:
        raise AppError("Chek topilmadi", 404)
    return FileResponse(settings.DATA_DIR / "receipts" / p.receipt)


@router.post("/payments/{pid}/approve")
def payment_approve(pid: int, ctx=Depends(need("payments")), db=Depends(get_db)):
    p = billing.decide_payment(db, pid, True, ctx.tg_id)
    platform.audit(db, ctx.tg_id, "payment-ok", f"#{pid} {p.amount}")
    return pay_view(p)


@router.post("/payments/{pid}/reject")
def payment_reject(pid: int, body: RejectIn, ctx=Depends(need("payments")), db=Depends(get_db)):
    p = billing.decide_payment(db, pid, False, ctx.tg_id, body.reason.strip())
    platform.audit(db, ctx.tg_id, "payment-no", f"#{pid}")
    return pay_view(p)


@router.get("/card")
def card_get(ctx=Depends(need("payments")), db=Depends(get_db)):
    return billing.card_info(db)


@router.post("/card")
def card_set(body: SettingsIn, ctx=Depends(need("payments")), db=Depends(get_db)):
    for k in ("card_number", "card_holder"):
        if isinstance(body.data.get(k), str):
            platform.set_setting(db, k, body.data[k].strip()[:60])
    if "min" in body.data:
        platform.set_setting(db, "topup_min", _int(body.data["min"], "Minimal summa", 1))
    platform.audit(db, ctx.tg_id, "card-set")
    return billing.card_info(db)


# ---------- referal ----------
@router.get("/referrals")
def referrals(ctx=Depends(need("stats")), db=Depends(get_db)):
    inv, usr = User.__table__.alias("inv"), User.__table__.alias("usr")
    top = db.execute(select(usr.c.first_name, usr.c.username, func.count(Referral.id), func.coalesce(func.sum(Referral.bonus), 0))
                     .join(usr, usr.c.id == Referral.inviter_id).group_by(usr.c.id, usr.c.first_name, usr.c.username)
                     .order_by(func.count(Referral.id).desc()).limit(20)).all()
    rows = db.execute(select(Referral, usr.c.first_name, inv.c.first_name).join(usr, usr.c.id == Referral.inviter_id)
                      .join(inv, inv.c.id == Referral.invited_id).order_by(Referral.id.desc()).limit(100)).all()
    return {"bonus": platform.ref_bonus(db),
            "top": [{"name": n or u or "-", "count": c, "bonus": b} for n, u, c, b in top],
            "list": [{"inviter": a or "-", "invited": b or "-", "status": r.status, "bonus": r.bonus, "created_at": r.created_at} for r, a, b in rows]}


# ---------- support ----------
@router.get("/tickets")
def tickets(status: str = "open", ctx=Depends(need("support")), db=Depends(get_db)):
    st = select(Ticket, User).join(User, User.id == Ticket.user_id).order_by(Ticket.updated_at.desc()).limit(200)
    if status != "all":
        st = st.where(Ticket.status == status)
    return [{"id": t.id, "subject": t.subject, "status": t.status, "updated_at": t.updated_at, "user": u.first_name or u.username or u.tg_id} for t, u in db.execute(st)]


@router.get("/tickets/{tid}")
def ticket(tid: int, ctx=Depends(need("support")), db=Depends(get_db)):
    t = db.get(Ticket, tid)
    if not t:
        raise AppError("Murojaat topilmadi", 404)
    u = db.get(User, t.user_id)
    return {**thread(db, t), "user": u.first_name or u.username or u.tg_id}


@router.post("/tickets/{tid}/reply")
def ticket_reply(tid: int, body: ReplyIn, ctx=Depends(need("support")), db=Depends(get_db)):
    t = db.get(Ticket, tid)
    if not t:
        raise AppError("Murojaat topilmadi", 404)
    db.add(TicketMessage(ticket_id=t.id, staff=True, text=body.text.strip()))
    t.status, t.updated_at = "answered", utcnow()
    db.commit()
    notify(db, db.get(User, t.user_id), f"Murojaatingizga javob berildi (#{t.id})", body.text.strip()[:300], "support")
    platform.audit(db, ctx.tg_id, "ticket-reply", f"#{tid}")
    return thread(db, t)


@router.post("/tickets/{tid}/close")
def ticket_close(tid: int, ctx=Depends(need("support")), db=Depends(get_db)):
    t = db.get(Ticket, tid)
    if not t:
        raise AppError("Murojaat topilmadi", 404)
    t.status, t.updated_at = "closed", utcnow()
    db.commit()
    platform.audit(db, ctx.tg_id, "ticket-close", f"#{tid}")
    return thread(db, t)


# ---------- adminlar / sozlamalar / loglar ----------
@router.get("/admins")
def admins(ctx=Depends(need("admins")), db=Depends(get_db)):
    sup = [{"tg_id": i, "perms": ["*"], "note": "Super Admin (.env)", "super": True} for i in sorted(settings.SUPER_ADMIN_IDS)]
    return {"perms": list(platform.PERMS), "list": sup + [{"tg_id": a.tg_id, "perms": a.perms, "note": a.note, "super": False} for a in db.scalars(select(Admin))]}


@router.post("/admins")
def admin_add(body: AdminIn, ctx=Depends(need("admins")), db=Depends(get_db)):
    if body.tg_id in settings.SUPER_ADMIN_IDS:
        raise AppError("Bu Super Admin")
    perms = [p for p in body.perms if p in platform.PERMS]
    row = db.scalar(select(Admin).where(Admin.tg_id == body.tg_id))
    if row:
        row.perms, row.note = perms, body.note[:100]
    else:
        db.add(Admin(tg_id=body.tg_id, perms=perms, note=body.note[:100]))
    db.commit()
    platform.audit(db, ctx.tg_id, "admin-set", f"{body.tg_id} {','.join(perms)}")
    return {}


@router.delete("/admins/{tg_id}")
def admin_del(tg_id: int, ctx=Depends(need("admins")), db=Depends(get_db)):
    row = db.scalar(select(Admin).where(Admin.tg_id == tg_id))
    if row:
        db.delete(row)
        db.commit()
        platform.audit(db, ctx.tg_id, "admin-del", str(tg_id))
    return {}


@router.get("/settings")
def settings_get(ctx=Depends(need("settings")), db=Depends(get_db)):
    s = platform.all_settings(db)
    return {k: s[k] for k in SETTING_KEYS}


@router.post("/settings")
def settings_set(body: SettingsIn, ctx=Depends(need("settings")), db=Depends(get_db)):
    for k in SETTING_KEYS:
        if k in body.data:
            v = str(body.data[k]).strip()
            if k in ("ref_bonus", "topup_min"):
                v = str(_int(v, k))
            platform.set_setting(db, k, v[:3000])
    platform.audit(db, ctx.tg_id, "settings", ",".join(body.data.keys()))
    return settings_get(ctx, db)


@router.get("/logs")
def logs(ctx=Depends(need("settings")), db=Depends(get_db)):
    return [{"admin": a.admin_tg, "action": a.action, "detail": a.detail, "created_at": a.created_at}
            for a in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(150))]
