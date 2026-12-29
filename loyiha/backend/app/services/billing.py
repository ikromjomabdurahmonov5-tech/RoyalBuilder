import re

from sqlalchemy import func, select

from ..errors import AppError
from ..models import Payment, Referral, Transaction, User, utcnow
from . import platform
from .notify import notify, tg_notify


def lock_user(db, uid: int) -> User:
    return db.execute(select(User).where(User.id == uid).with_for_update()).scalar_one()


def move(db, uid: int, delta: int, kind: str, note: str = "", ref: str = "") -> int:
    """Balansni o'zgartiradi va jurnalga yozadi. Commit chaqiruvchida."""
    u = lock_user(db, uid)
    if u.balance + delta < 0:
        raise AppError("Balans yetarli emas. Hisobni to'ldiring", 402)
    u.balance += delta
    db.add(Transaction(user_id=uid, delta=delta, balance=u.balance, kind=kind, note=note[:200], ref=str(ref)[:40]))
    db.flush()
    return u.balance


def adjust(db, uid: int, delta: int, note: str, admin_tg: int) -> int:
    if not 0 < abs(delta) <= 100_000_000:
        raise AppError("Summa noto'g'ri")
    bal = move(db, uid, delta, "admin", note or "Admin tomonidan", str(admin_tg))
    db.commit()
    user = db.get(User, uid)
    notify(db, user, "Balans o'zgartirildi", f"{delta:+,} so'm. {note}".strip(), "wallet")
    return bal


def create_payment(db, user: User, amount: int, receipt: str) -> Payment:
    mn = int(platform.get_setting(db, "topup_min") or 1000)
    if amount < mn or amount > 100_000_000:
        raise AppError(f"Summa {mn:,} so'mdan kam bo'lmasin")
    if not receipt:
        raise AppError("Chek rasmini yuboring")
    pending = db.scalar(select(func.count()).select_from(Payment).where(Payment.user_id == user.id, Payment.status == "pending"))
    if pending >= 3:
        raise AppError("Sizda 3 ta to'lov tekshirilmoqda. Kuting")
    p = Payment(user_id=user.id, amount=amount, receipt=receipt)
    db.add(p)
    db.commit()
    for tg in platform.admin_tg_ids(db):
        tg_notify(tg, f"💳 Yangi to'lov #{p.id}: {amount:,} so'm ({user.first_name or user.tg_id})")
    return p


def decide_payment(db, pid: int, ok: bool, admin_tg: int, reason: str = "") -> Payment:
    p = db.execute(select(Payment).where(Payment.id == pid).with_for_update()).scalar_one_or_none()
    if not p:
        raise AppError("To'lov topilmadi", 404)
    if p.status != "pending":
        raise AppError("To'lov allaqachon ko'rib chiqilgan")
    p.status, p.reason, p.decided_by, p.decided_at = ("approved" if ok else "rejected"), reason[:200], admin_tg, utcnow()
    user = db.get(User, p.user_id)
    if ok:
        move(db, p.user_id, p.amount, "topup", f"To'lov #{p.id}", str(p.id))
    db.commit()
    if ok:
        notify(db, user, "To'lov tasdiqlandi", f"+{p.amount:,} so'm hisobingizga tushdi", "wallet")
    else:
        notify(db, user, "To'lov rad etildi", reason or "Chek tasdiqlanmadi", "payments")
    return p


def pay_referral(db, invited: User) -> int:
    """Taklif qilingan foydalanuvchi birinchi bot yaratganda taklif qiluvchiga bonus beriladi."""
    ref = db.scalar(select(Referral).where(Referral.invited_id == invited.id, Referral.status == "pending"))
    bonus = platform.ref_bonus(db)
    if not ref:
        return 0
    ref.status, ref.bonus = "paid", bonus
    if bonus:
        move(db, ref.inviter_id, bonus, "referral", f"Taklif bonusi: {invited.first_name or invited.tg_id}", str(invited.id))
    db.commit()
    if bonus:
        notify(db, db.get(User, ref.inviter_id), "Taklif bonusi", f"+{bonus:,} so'm: do'stingiz birinchi botini yaratdi", "referral")
    return bonus


def ref_link(user: User) -> str:
    from ..config import settings
    return f"https://t.me/{settings.MAIN_BOT_USERNAME}?start=ref_{user.ref_code}" if settings.MAIN_BOT_USERNAME else f"ref_{user.ref_code}"


def card_info(db) -> dict:
    return {"card_number": platform.get_setting(db, "card_number"), "card_holder": platform.get_setting(db, "card_holder"),
            "min": int(platform.get_setting(db, "topup_min") or 1000)}


def safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)[:60]
