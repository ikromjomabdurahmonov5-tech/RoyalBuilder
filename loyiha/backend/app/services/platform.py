"""Platforma sozlamalari (DB'dagi settings jadvali) va umumiy yordamchilar."""
from datetime import datetime, timedelta

from sqlalchemy import select

from ..config import settings as env
from ..models import Admin, AuditLog, Setting, User, utcnow

DEFAULTS = {
    "platform_name": "Bot Factory", "card_number": "", "card_holder": "", "ref_bonus": "500", "topup_min": "1000",
    "guide_text": ("1) «Bot yaratish» bo'limidan shablonni tanlang.\n2) @BotFather da yangi bot yarating va tokenni oling.\n"
                   "3) Tokenni shu yerga yuboring — botingiz ishga tushadi.\n4) Sinov muddati tugaguncha obunani to'lang.\n"
                   "Birinchi botingiz bepul."),
    "support_text": "Savolingiz bo'lsa «Murojaat» bo'limiga yozing.",
}
PERMS = ("stats", "templates", "users", "bots", "broadcast", "forced", "payments", "support", "settings")


def get_setting(db, key: str) -> str:
    row = db.get(Setting, key)
    return row.value if row else DEFAULTS.get(key, "")


def set_setting(db, key: str, value) -> None:
    row = db.get(Setting, key)
    if row:
        row.value = str(value)
    else:
        db.add(Setting(key=key, value=str(value)))
    db.commit()


def all_settings(db) -> dict:
    d = dict(DEFAULTS)
    d.update({r.key: r.value for r in db.scalars(select(Setting))})
    return d


def ref_bonus(db) -> int:
    try:
        return max(0, int(get_setting(db, "ref_bonus")))
    except ValueError:
        return 500


def audit(db, admin_tg: int, action: str, detail: str = "") -> None:
    db.add(AuditLog(admin_tg=admin_tg, action=action, detail=str(detail)[:500]))
    db.commit()


def admin_tg_ids(db) -> list[int]:
    return sorted(set(env.SUPER_ADMIN_IDS) | {a.tg_id for a in db.scalars(select(Admin))})


def day_start_utc() -> datetime:
    """Mahalliy (Toshkent) kunning boshlanishi, UTC da."""
    local = utcnow() + timedelta(hours=env.TZ_OFFSET)
    return local.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=env.TZ_OFFSET)
