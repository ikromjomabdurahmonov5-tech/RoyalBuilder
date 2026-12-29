"""Admin amallari: web admin API va Telegramdagi admin panel BIR XIL mantiqdan foydalanadi."""
from datetime import timedelta

from sqlalchemy import func, select

from ..config import settings
from ..errors import AppError
from ..models import Bot, BotTemplate, Payment, Ticket, User, utcnow
from . import platform
from .runner import get_runner, tpl_dir

IMG_MAGIC = (b"\xff\xd8\xff", b"\x89PNG\r\n", b"RIFF")


def _count(db, model, *where):
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def _sum(db, col, *where):
    return db.scalar(select(func.coalesce(func.sum(col), 0)).where(*where)) or 0


def stats(db) -> dict:
    now, today = utcnow(), platform.day_start_utc()
    live, ok = Bot.deleted == False, Payment.status == "approved"  # noqa: E712
    series = []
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


def features_list(raw: str) -> list:
    return [x.strip() for x in raw.replace("\r", "").replace(",", "\n").split("\n") if x.strip()][:12]


def num(v, name, lo=0, hi=100_000_000) -> int:
    try:
        n = int(str(v).replace(" ", "").replace(",", ""))
    except (TypeError, ValueError):
        raise AppError(f"{name} raqam bo'lsin")
    if not lo <= n <= hi:
        raise AppError(f"{name} {lo}-{hi} oralig'ida bo'lsin")
    return n


def put_template_file(t: BotTemplate, kind: str, data: bytes) -> bool:
    """Shablon faylini saqlaydi. kind: main | requirements | env | image. Kod o'zgargan bo'lsa True (versiya oshiriladi)."""
    d = tpl_dir(t.id)
    d.mkdir(parents=True, exist_ok=True)
    if kind == "main":
        try:
            compile(data.decode("utf-8-sig"), "main.py", "exec")
        except (SyntaxError, UnicodeDecodeError, ValueError) as ex:
            raise AppError(f"main.py da xato: {ex}")
        (d / "main.py").write_bytes(data)
        return True
    if kind == "web":
        try:
            compile(data.decode("utf-8-sig"), "web.py", "exec")
        except (SyntaxError, UnicodeDecodeError, ValueError) as ex:
            raise AppError(f"web.py da xato: {ex}")
        (d / "web.py").write_bytes(data)
        return True
    if kind == "requirements":
        (d / "requirements.txt").write_bytes(data)
        return True
    if kind == "env":
        (d / ".env").write_bytes(data)
        return False
    if kind == "image":
        if not data.startswith(IMG_MAGIC):
            raise AppError("Rasm JPG, PNG yoki WEBP bo'lsin")
        for old in d.glob("image.*"):
            old.unlink()
        name = "image" + (".png" if data.startswith(b"\x89PNG") else ".jpg")
        (d / name).write_bytes(data)
        t.image = name
        return False
    raise AppError("Noma'lum fayl turi")


def file_kind(name):
    return "web" if (name or "").lower() == "web.py" else _file_kind(name)


def _file_kind(filename: str) -> str | None:
    n = (filename or "").lower()
    if n == "main.py" or n.endswith(".py"):
        return "main"
    if n == "requirements.txt":
        return "requirements"
    if n == ".env" or n.endswith(".env"):
        return "env"
    return None


def create_template(db, name, description, features, create_price, trial_days, monthly_price, hidden=False) -> BotTemplate:
    if not (name or "").strip():
        raise AppError("Nomi kerak")
    t = BotTemplate(name=name.strip()[:80], description=(description or "").strip()[:2000], features=features,
                    create_price=num(create_price, "Yaratish narxi"), trial_days=num(trial_days, "Sinov muddati", 0, 365),
                    monthly_price=num(monthly_price, "Oylik narx"), hidden=hidden)
    db.add(t)
    db.flush()
    return t


def extend_free(db, bot: Bot, days: int):
    """Admin tomonidan bepul uzaytirish. Obuna tugagan bo'lsa True (bot qayta ishga tushirilishi kerak)."""
    base = max(utcnow(), (max([x for x in (bot.trial_until, bot.paid_until) if x] or [utcnow()])))
    bot.paid_until, bot.reminded_for = base + timedelta(days=days), ""
    was_expired = bot.status == "expired"
    if was_expired:
        bot.status = "starting"
    db.commit()
    return was_expired


def search_users(db, q: str, offset: int = 0, limit: int = 10) -> list:
    from sqlalchemy import or_
    st = select(User).order_by(User.id.desc()).limit(limit).offset(max(0, offset))
    q = (q or "").strip().lstrip("@")
    if q:
        like = f"%{q.lower()}%"
        st = st.where(or_(func.lower(User.username).like(like), func.lower(User.first_name).like(like), User.tg_id == (int(q) if q.isdigit() else -1)))
    return list(db.scalars(st))
