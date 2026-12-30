import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select

from ..config import settings
from ..database import get_db
from ..errors import AppError
from ..models import (Bot, BotTemplate, Notification, Payment, Referral, Ticket, TicketMessage, Transaction, User,
                      utcnow)
from ..schemas import CreateBotIn, DevIn, InitIn, ReplyIn, ThemeIn, TicketIn
from ..security import make_token, verify_init_data
from ..services.avatar import avatar_file
from ..services import billing, botsvc, forced, limits, platform
from ..services.billing import card_info, ref_link
from ..services.runner import tpl_dir
from ..services.users import admin_ctx, upsert_user
from .deps import current_user

router = APIRouter(prefix="/api")
IMG_MAGIC = (b"\xff\xd8\xff", b"\x89PNG\r\n", b"RIFF")


def save_upload(data: bytes, folder: str, max_mb: int = 5) -> str:
    if len(data) > max_mb * 1_000_000:
        raise AppError(f"Fayl {max_mb} MB dan oshmasin")
    if not data.startswith(IMG_MAGIC):
        raise AppError("Fayl rasm bo'lsin (JPG, PNG yoki WEBP)")
    d = settings.DATA_DIR / folder
    d.mkdir(parents=True, exist_ok=True)
    name = uuid.uuid4().hex + (".png" if data.startswith(b"\x89PNG") else ".jpg")
    (d / name).write_bytes(data)
    return name


def me_view(db, u: User) -> dict:
    ctx = admin_ctx(db, u)
    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == u.id, Notification.seen == False))  # noqa: E712
    return {"id": u.id, "tg_id": u.tg_id, "first_name": u.first_name, "username": u.username, "balance": u.balance,
            "theme": u.theme, "ref_code": u.ref_code, "free_bot_available": not u.free_bot_used, "unread": unread,
            "is_admin": bool(ctx), "is_super": bool(ctx and ctx.is_super), "perms": sorted(ctx.perms) if ctx else [],
            "created_at": u.created_at, "platform_name": platform.get_setting(db, "platform_name")}


def tpl_view(t: BotTemplate, u: User | None = None) -> dict:
    return {"id": t.id, "name": t.name, "description": t.description, "features": t.features or [],
            "image": f"/api/templates/{t.id}/image?v={t.version}" if t.image else "", "create_price": t.create_price,
            "trial_days": t.trial_days, "monthly_price": t.monthly_price,
            "your_price": 0 if (u and not u.free_bot_used) else t.create_price}


@router.get("/health")
def health(db=Depends(get_db)):
    from ..services.runner import get_runner
    db.execute(select(1))
    r = get_runner()
    warn = []
    if not settings.MAIN_BOT_TOKEN:
        warn.append("MAIN_BOT_TOKEN sozlanmagan")
    if not settings.SUPER_ADMIN_IDS:
        warn.append("SUPER_ADMIN_IDS sozlanmagan")
    if not r.isolated:
        warn.append("Docker topilmadi: botlar izolyatsiyasiz ishlaydi (faqat sinov uchun)")
    if not settings.WEBAPP_URL.startswith("https://"):
        warn.append("WEBAPP_URL https:// bilan boshlanmasa Telegram Web App tugmalari ishlamaydi")
    return {"ok": True, "db": True, "runtime": r.name, "isolated": r.isolated, "warnings": warn}


@router.post("/auth/telegram")
def auth_telegram(body: InitIn, db=Depends(get_db)):
    if not settings.MAIN_BOT_TOKEN:
        raise AppError("MAIN_BOT_TOKEN sozlanmagan", 503)
    try:
        info = verify_init_data(body.init_data, settings.MAIN_BOT_TOKEN)
    except ValueError as e:
        raise AppError(str(e), 401)
    user, _ = upsert_user(db, info["user"], info["start_param"])
    return {"token": make_token(user.id), "user": me_view(db, user)}


@router.post("/auth/dev")
def auth_dev(body: DevIn, db=Depends(get_db)):
    if not settings.DEV_MODE:
        raise AppError("Topilmadi", 404)
    user, _ = upsert_user(db, {"id": body.tg_id, "first_name": body.first_name})
    return {"token": make_token(user.id), "user": me_view(db, user)}


@router.get("/me")
def me(user: User = Depends(current_user), db=Depends(get_db)):
    return me_view(db, user)


@router.post("/me/theme")
def set_theme(body: ThemeIn, user: User = Depends(current_user), db=Depends(get_db)):
    if body.theme not in ("dark", "light", "system"):
        raise AppError("Mavzu noto'g'ri")
    user.theme = body.theme
    db.commit()
    return {"theme": user.theme}


@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db=Depends(get_db)):
    bots = list(db.scalars(select(Bot).where(Bot.owner_id == user.id, Bot.deleted == False)))  # noqa: E712
    soon = sorted([b for b in bots if botsvc.effective_until(b)], key=lambda b: botsvc.effective_until(b))
    return {"me": me_view(db, user), "bots_total": len(bots), "bots_running": sum(b.status == "running" for b in bots),
            "bots_trial": sum(b.paid_until is None for b in bots), "next_expiry": botsvc.bot_view(soon[0]) if soon else None,
            "invited": db.scalar(select(func.count()).select_from(Referral).where(Referral.inviter_id == user.id)),
            "templates": db.scalar(select(func.count()).select_from(BotTemplate).where(BotTemplate.hidden == False, BotTemplate.deleted == False)),  # noqa: E712
            "notifications": [{"id": n.id, "title": n.title, "body": n.body, "created_at": n.created_at}
                              for n in db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.id.desc()).limit(4))]}


# ---------- katalog ----------
@router.get("/templates")
def templates(user: User = Depends(current_user), db=Depends(get_db)):
    q = select(BotTemplate).where(BotTemplate.hidden == False, BotTemplate.deleted == False).order_by(BotTemplate.id)  # noqa: E712
    return [tpl_view(t, user) for t in db.scalars(q)]


@router.get("/templates/{tid}")
def template(tid: int, user: User = Depends(current_user), db=Depends(get_db)):
    t = db.get(BotTemplate, tid)
    if not t or t.hidden or t.deleted:
        raise AppError("Shablon topilmadi", 404)
    return tpl_view(t, user)


@router.get("/templates/{tid}/image")
def template_image(tid: int, db=Depends(get_db)):
    t = db.get(BotTemplate, tid)
    f = tpl_dir(tid) / t.image if t and t.image else None
    if not f or not f.exists():
        raise AppError("Rasm yo'q", 404)
    return FileResponse(f, headers={"Cache-Control": "public, max-age=86400"})


# ---------- botlarim ----------
def _views(db, bots):
    tpls = {t.id: t for t in db.scalars(select(BotTemplate))}
    return [botsvc.bot_view(b, tpls.get(b.template_id)) for b in bots]


@router.get("/bots")
def my_bots(user: User = Depends(current_user), db=Depends(get_db)):
    return _views(db, db.scalars(select(Bot).where(Bot.owner_id == user.id, Bot.deleted == False).order_by(Bot.id.desc())))  # noqa: E712


@router.post("/bots")
def create_bot(body: CreateBotIn, user: User = Depends(current_user), db=Depends(get_db)):
    limits.hit(f"mkbot:{user.id}", 10, 3600)
    return _views(db, [botsvc.create_bot(db, user, body.template_id, body.token, body.admin_id)])[0]


@router.get("/bots/{bid}")
def bot_detail(bid: int, user: User = Depends(current_user), db=Depends(get_db)):
    return _views(db, [botsvc.get_bot(db, bid, user)])[0]


@router.post("/bots/{bid}/{action}")
def bot_action(bid: int, action: str, user: User = Depends(current_user), db=Depends(get_db)):
    bot = botsvc.get_bot(db, bid, user)
    limits.hit(f"botact:{user.id}", 40, 600)
    if action == "stop":
        botsvc.stop_bot(db, bot)
    elif action in ("start", "restart"):
        if action == "restart" and bot.status == "running":
            botsvc.stop_bot(db, bot)
        botsvc.start_bot(db, bot)
    elif action == "extend":
        botsvc.extend(db, db.get(User, user.id), bot)
    elif action == "delete":
        botsvc.delete_bot(db, bot)
        return {"deleted": True}
    else:
        raise AppError("Noma'lum amal", 404)
    return _views(db, [bot])[0]


@router.get("/bots/{bid}/avatar")
def bot_avatar(bid: int, user: User = Depends(current_user), db=Depends(get_db)):
    path = avatar_file(botsvc.get_bot(db, bid, user))
    if not path:
        raise AppError("Rasm yo'q", 404)
    return FileResponse(path, media_type="image/jpeg")


@router.get("/bots/{bid}/logs")
def bot_logs(bid: int, user: User = Depends(current_user), db=Depends(get_db)):
    return {"logs": botsvc.bot_logs(botsvc.get_bot(db, bid, user))}


# ---------- hamyon / to'lovlar ----------
@router.get("/wallet")
def wallet(offset: int = 0, user: User = Depends(current_user), db=Depends(get_db)):
    tx = db.scalars(select(Transaction).where(Transaction.user_id == user.id).order_by(Transaction.id.desc()).limit(50).offset(max(0, offset)))
    return {"balance": user.balance, "card": card_info(db),
            "transactions": [{"id": t.id, "delta": t.delta, "balance": t.balance, "kind": t.kind, "note": t.note, "created_at": t.created_at} for t in tx]}


def pay_view(p: Payment) -> dict:
    return {"id": p.id, "amount": p.amount, "status": p.status, "reason": p.reason, "created_at": p.created_at, "decided_at": p.decided_at}


@router.get("/payments")
def my_payments(user: User = Depends(current_user), db=Depends(get_db)):
    return [pay_view(p) for p in db.scalars(select(Payment).where(Payment.user_id == user.id).order_by(Payment.id.desc()).limit(50))]


@router.post("/payments")
async def create_payment(amount: int = Form(...), receipt: UploadFile = File(...), user: User = Depends(current_user), db=Depends(get_db)):
    limits.hit(f"pay:{user.id}", 10, 3600)
    name = save_upload(await receipt.read(), "receipts")
    return pay_view(billing.create_payment(db, user, amount, name))


@router.get("/payments/{pid}/receipt")
def my_receipt(pid: int, user: User = Depends(current_user), db=Depends(get_db)):
    p = db.get(Payment, pid)
    if not p or p.user_id != user.id:
        raise AppError("Topilmadi", 404)
    return FileResponse(settings.DATA_DIR / "receipts" / p.receipt)


# ---------- referal / bildirishnoma ----------
@router.get("/referral")
def referral(user: User = Depends(current_user), db=Depends(get_db)):
    rows = db.execute(select(Referral, User).join(User, User.id == Referral.invited_id).where(Referral.inviter_id == user.id).order_by(Referral.id.desc())).all()
    return {"link": ref_link(user), "code": user.ref_code, "bonus": platform.ref_bonus(db),
            "earned": sum(r.bonus for r, _ in rows if r.status == "paid"),
            "list": [{"name": u.first_name or "Foydalanuvchi", "status": r.status, "bonus": r.bonus, "created_at": r.created_at} for r, u in rows]}


@router.get("/notifications")
def notifications(user: User = Depends(current_user), db=Depends(get_db)):
    q = select(Notification).where(Notification.user_id == user.id).order_by(Notification.id.desc()).limit(60)
    return [{"id": n.id, "title": n.title, "body": n.body, "link": n.link, "seen": n.seen, "created_at": n.created_at} for n in db.scalars(q)]


@router.post("/notifications/read")
def notifications_read(user: User = Depends(current_user), db=Depends(get_db)):
    for n in db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.seen == False)):  # noqa: E712
        n.seen = True
    db.commit()
    return {}


# ---------- support ----------
@router.get("/tickets")
def tickets(user: User = Depends(current_user), db=Depends(get_db)):
    q = select(Ticket).where(Ticket.user_id == user.id).order_by(Ticket.updated_at.desc()).limit(50)
    return [{"id": t.id, "subject": t.subject, "status": t.status, "updated_at": t.updated_at} for t in db.scalars(q)]


def thread(db, t: Ticket) -> dict:
    msgs = db.scalars(select(TicketMessage).where(TicketMessage.ticket_id == t.id).order_by(TicketMessage.id))
    return {"id": t.id, "subject": t.subject, "status": t.status, "messages": [{"staff": m.staff, "text": m.text, "created_at": m.created_at} for m in msgs]}


def new_ticket(db, user: User, subject: str, text: str) -> Ticket:
    t = Ticket(user_id=user.id, subject=subject.strip()[:120])
    db.add(t)
    db.flush()
    db.add(TicketMessage(ticket_id=t.id, text=text.strip()[:3000]))
    db.commit()
    from ..services.notify import tg_notify
    for tg in platform.admin_tg_ids(db):
        tg_notify(tg, f"💬 Yangi murojaat #{t.id}: {t.subject}")
    return t


@router.post("/tickets")
def ticket_new(body: TicketIn, user: User = Depends(current_user), db=Depends(get_db)):
    limits.hit(f"tk:{user.id}", 10, 3600)
    return thread(db, new_ticket(db, user, body.subject, body.text))


@router.get("/tickets/{tid}")
def ticket_get(tid: int, user: User = Depends(current_user), db=Depends(get_db)):
    t = db.get(Ticket, tid)
    if not t or t.user_id != user.id:
        raise AppError("Murojaat topilmadi", 404)
    return thread(db, t)


@router.post("/tickets/{tid}/reply")
def ticket_reply(tid: int, body: ReplyIn, user: User = Depends(current_user), db=Depends(get_db)):
    t = db.get(Ticket, tid)
    if not t or t.user_id != user.id:
        raise AppError("Murojaat topilmadi", 404)
    if t.status == "closed":
        raise AppError("Murojaat yopilgan. Yangisini yarating")
    limits.hit(f"tkr:{user.id}", 30, 3600)
    db.add(TicketMessage(ticket_id=t.id, text=body.text.strip()))
    t.status, t.updated_at = "open", utcnow()
    db.commit()
    return thread(db, t)


@router.get("/forced")
def forced_missing(user: User = Depends(current_user), db=Depends(get_db)):
    return forced.missing(db, user.tg_id)


@router.get("/info")
def info(user: User = Depends(current_user), db=Depends(get_db)):
    return {"guide": platform.get_setting(db, "guide_text"), "support": platform.get_setting(db, "support_text"),
            "bot_username": settings.MAIN_BOT_USERNAME}
