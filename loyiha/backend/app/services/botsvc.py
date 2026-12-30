"""Foydalanuvchi botlari: yaratish, boshqarish, obuna."""
import logging
import re
import threading
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..config import settings
from ..database import SessionLocal
from ..errors import AppError
from ..models import Bot, BotTemplate, ForcedChannel, User, utcnow
from ..security import TOKEN_RE, decrypt, encrypt, token_hash
from . import forced, platform, telegram
from .billing import lock_user, move, pay_referral
from .notify import notify
from .runner import RunnerError, get_runner, tpl_dir

log = logging.getLogger("botsvc")
EXT_DAYS = 30
# shablon .env ichida admin yozilishi mumkin bo'lgan nomlar
ONE_ADMIN_KEYS = ("ADMIN_ID", "OWNER_ID", "ADMIN", "ADMIN_USER_ID")
MANY_ADMIN_KEYS = ("ADMIN_IDS", "ADMINS", "SUPER_ADMIN_IDS")


def spawn(fn, *a):
    if settings.SYNC_TASKS:
        fn(*a)
    else:
        threading.Thread(target=fn, args=a, daemon=True).start()


def parse_env(path) -> dict:
    out = {}
    if path.exists():
        for line in path.read_text("utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip("\"'")
    return out


def effective_until(b: Bot):
    vals = [x for x in (b.trial_until, b.paid_until) if x]
    return max(vals) if vals else None


def bot_view(b: Bot, tpl: BotTemplate | None = None) -> dict:
    until, now = effective_until(b), utcnow()
    return {"id": b.id, "name": b.name, "username": b.username, "template_id": b.template_id,
            "template": tpl.name if tpl else "", "monthly_price": tpl.monthly_price if tpl else 0,
            "status": b.status, "trial_until": b.trial_until, "paid_until": b.paid_until, "until": until,
            "is_trial": b.paid_until is None, "days_left": max(0, (until - now).days) if until else 0,
            "last_error": b.last_error, "created_at": b.created_at}


def get_bot(db, bot_id: int, user: User | None = None) -> Bot:
    b = db.get(Bot, bot_id)
    if not b or b.deleted or (user and b.owner_id != user.id):
        raise AppError("Bot topilmadi", 404)
    return b


def forced_for(db, bot_id: int) -> list[str]:
    return [c.chat for c in db.scalars(select(ForcedChannel).where((ForcedChannel.bot_id == None) | (ForcedChannel.bot_id == bot_id)))]  # noqa: E711


def build_env(db, bot: Bot, tpl: BotTemplate) -> dict:
    from . import tariffs
    owner = db.get(User, bot.owner_id)
    env = parse_env(tpl_dir(tpl.id) / ".env")
    admin = bot.admin_id or owner.tg_id
    ids = [str(admin)]
    for key in (*ONE_ADMIN_KEYS, *MANY_ADMIN_KEYS, "SUPER_ADMIN_ID"):
        ids += re.findall(r"\d{5,}", env.get(key, ""))
    all_admins = ",".join(dict.fromkeys(ids))
    env.update({key: all_admins for key in MANY_ADMIN_KEYS if key in env})
    env.update({key: admin for key in ONE_ADMIN_KEYS if key in env})
    tok = decrypt(bot.token_enc)
    env.update({"BOT_TOKEN": tok, "TELEGRAM_TOKEN": tok, "API_TOKEN": tok, "OWNER_ID": admin, "ADMIN_ID": admin, "ADMIN_IDS": all_admins,
                "BOT_ID": bot.id, **tariffs.env_of(bot.tariff or (tpl.tariffs or [None])[0]), "PLATFORM_NAME": platform.get_setting(db, "platform_name"),
                "FORCED_CHANNELS": ",".join(forced_for(db, bot.id))})
    return env


def start_now(db, bot: Bot):
    """Botni haqiqatan ishga tushiradi (obuna tugagan bo'lsa 'expired' qoladi)."""
    until = effective_until(bot)
    if until and until <= utcnow():
        bot.status = "expired"
        db.commit()
        return
    tpl = db.get(BotTemplate, bot.template_id)
    if not (tpl_dir(tpl.id) / "main.py").exists():
        raise AppError("Shablon fayllari topilmadi", 500)
    try:
        env = build_env(db, bot, tpl)
        try:  # eski webhook qolgan bo'lsa polling bot xabar olmaydi
            telegram.call(env["BOT_TOKEN"], "deleteWebhook", timeout=10)
        except Exception:
            log.warning("webhook o'chirilmadi: bot %s", bot.id)
        get_runner().start(bot.id, tpl, env)
        forced.sync(db)
    except RunnerError as e:
        raise AppError(str(e), 500)
    bot.status, bot.started_at, bot.last_error = "running", utcnow(), ""
    db.commit()


def _start_bg(bot_id: int):
    db = SessionLocal()
    try:
        bot = db.get(Bot, bot_id)
        try:
            start_now(db, bot)
        except Exception as e:
            log.exception("bot start failed")
            bot.status, bot.last_error = "error", str(e)[:300]
            db.commit()
            notify(db, db.get(User, bot.owner_id), "Bot ishga tushmadi", f"{bot.name}: {str(e)[:200]}", "bots")
    finally:
        db.close()


def _first_start(bot_id: int, price: int, was_free: bool):
    db = SessionLocal()
    try:
        bot = db.get(Bot, bot_id)
        owner = db.get(User, bot.owner_id)
        try:
            start_now(db, bot)
        except Exception as e:  # ishga tushmadi: pulni va bepul huquqni qaytaramiz, botni o'chiramiz
            log.exception("first start failed")
            if price:
                move(db, owner.id, price, "refund", f"Bot ishga tushmadi: {bot.name}")
            if was_free:
                lock_user(db, owner.id).free_bot_used = False
            bot.deleted, bot.status, bot.last_error, bot.token_hash = True, "error", str(e)[:300], f"deleted:{bot.id}"
            db.commit()
            notify(db, owner, "Bot ishga tushmadi", f"{str(e)[:250]}. To'lov qaytarildi." if price else str(e)[:250], "bots")
            return
        pay_referral(db, owner)
        if bot.status == "running":
            notify(db, owner, "Bot ishga tushdi ✅", f"@{bot.username} ishlayapti", "bots")
        else:
            notify(db, owner, "Obuna kerak", f"@{bot.username}: sinov muddati yo'q, obunani to'lang", "bots")
    finally:
        db.close()


def create_bot(db, user: User, template_id: int, token: str, admin_id: int | None = None) -> Bot:
    token = (token or "").strip()
    if not TOKEN_RE.match(token):
        raise AppError("Token formati noto'g'ri. @BotFather bergan tokenni to'liq yuboring")
    tpl = db.get(BotTemplate, template_id)
    if not tpl or tpl.deleted or tpl.hidden:
        raise AppError("Shablon topilmadi", 404)
    if not (tpl_dir(tpl.id) / "main.py").exists():
        raise AppError("Bu shablon hali tayyor emas")
    th = token_hash(token)
    if db.scalar(select(Bot).where(Bot.token_hash == th)):
        raise AppError("Bu token bilan bot allaqachon yaratilgan")
    me = telegram.get_me(token)
    u = lock_user(db, user.id)
    was_free = not u.free_bot_used
    price = 0 if was_free else tpl.create_price
    if price:
        move(db, u.id, -price, "bot_create", f"Bot yaratish: {tpl.name}")
    if was_free:
        u.free_bot_used = True
    now = utcnow()
    bot = Bot(owner_id=u.id, template_id=tpl.id, token_enc=encrypt(token), token_hash=th, admin_id=admin_id or user.tg_id, username=me.get("username", ""),
              name=me.get("first_name", "") or me.get("username", ""), status="starting",
              trial_until=now + timedelta(days=tpl.trial_days) if tpl.trial_days > 0 else now)
    db.add(bot)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError("Bu token bilan bot allaqachon yaratilgan")
    spawn(_first_start, bot.id, price, was_free)
    return bot


def stop_bot(db, bot: Bot):
    try:
        get_runner().stop(bot.id)
    except RunnerError as e:
        raise AppError(str(e), 500)
    bot.status = "stopped"
    db.commit()


def start_bot(db, bot: Bot):
    until = effective_until(bot)
    if until and until <= utcnow():
        raise AppError("Obuna muddati tugagan. Avval obunani uzaytiring", 402)
    bot.status = "starting"
    db.commit()
    spawn(_start_bg, bot.id)


def extend(db, user: User, bot: Bot) -> Bot:
    tpl = db.get(BotTemplate, bot.template_id)
    if tpl.tariffs:
        raise AppError("Bu botda tariflar bor: botda /tarif buyrug'i orqali uzaytiring")
    move(db, user.id, -tpl.monthly_price, "subscription", f"Obuna: {bot.name} (+{EXT_DAYS} kun)", str(bot.id))
    base = max(utcnow(), effective_until(bot) or utcnow())
    bot.paid_until, bot.reminded_for = base + timedelta(days=EXT_DAYS), ""
    was_expired = bot.status == "expired"
    if was_expired:
        bot.status = "starting"
    db.commit()
    notify(db, db.get(User, bot.owner_id), "Obuna uzaytirildi", f"{bot.name}: {bot.paid_until:%d.%m.%Y} gacha", "bots", tg=False)
    if was_expired:
        spawn(_start_bg, bot.id)
    return bot


def delete_bot(db, bot: Bot):
    try:
        get_runner().remove(bot.id)
    except Exception:
        log.exception("remove failed")
    bot.deleted, bot.status, bot.token_hash = True, "stopped", f"deleted:{bot.id}"
    db.commit()


def bot_logs(bot: Bot, n: int = 100) -> str:
    return get_runner().logs(bot.id, n)
