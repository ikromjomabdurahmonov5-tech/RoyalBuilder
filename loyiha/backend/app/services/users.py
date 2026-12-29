from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..config import settings
from ..errors import AppError
from ..models import Admin, Referral, User, utcnow


def upsert_user(db, tg: dict, start_param: str = "") -> tuple[User, bool]:
    """Telegram foydalanuvchisini topadi yoki ro'yxatdan o'tkazadi. (user, yangi_mi)."""
    tg_id = int(tg["id"])
    username, first = (tg.get("username") or "")[:64], (tg.get("first_name") or "")[:128]
    user = db.scalar(select(User).where(User.tg_id == tg_id))
    created = False
    if not user:
        inviter = None
        if start_param.startswith("ref_"):
            inviter = db.scalar(select(User).where(User.ref_code == start_param[4:].strip().upper()))
        try:
            user = User(tg_id=tg_id, username=username, first_name=first,
                        referred_by=inviter.id if inviter and inviter.tg_id != tg_id else None)
            db.add(user)
            db.flush()
            if user.referred_by:
                db.add(Referral(inviter_id=user.referred_by, invited_id=user.id))
            db.commit()
            created = True
        except IntegrityError:
            db.rollback()
            user = db.scalar(select(User).where(User.tg_id == tg_id))
    else:
        user.username, user.first_name, user.last_seen = username, first or user.first_name, utcnow()
        db.commit()
    if user.blocked:
        raise AppError("Akkauntingiz bloklangan. Murojaat uchun admin bilan bog'laning", 403)
    return user, created


@dataclass
class AdminCtx:
    user: User
    is_super: bool
    perms: set = field(default_factory=set)

    @property
    def tg_id(self) -> int:
        return self.user.tg_id

    def can(self, perm: str) -> bool:
        return self.is_super or perm in self.perms


def admin_ctx(db, user: User) -> AdminCtx | None:
    if user.tg_id in settings.SUPER_ADMIN_IDS:
        return AdminCtx(user, True)
    row = db.scalar(select(Admin).where(Admin.tg_id == user.tg_id))
    return AdminCtx(user, False, set(row.perms or [])) if row else None
