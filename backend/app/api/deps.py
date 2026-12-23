from datetime import timedelta

from fastapi import Depends, Header

from ..database import get_db
from ..errors import AppError
from ..models import User, utcnow
from ..security import read_token
from ..services.users import admin_ctx


def current_user(authorization: str = Header(None), db=Depends(get_db)) -> User:
    uid = read_token((authorization or "").removeprefix("Bearer ").strip())
    user = db.get(User, uid) if uid else None
    if not user:
        raise AppError("Avval tizimga kiring", 401)
    if user.blocked:
        raise AppError("Akkauntingiz bloklangan", 403)
    if utcnow() - user.last_seen > timedelta(minutes=5):
        user.last_seen = utcnow()
        db.commit()
    return user


def need(perm: str):
    def dep(user: User = Depends(current_user), db=Depends(get_db)):
        ctx = admin_ctx(db, user)
        if not ctx or not ctx.can(perm):
            raise AppError("Bu amal uchun ruxsat yo'q", 403)
        return ctx
    return dep


def any_admin(user: User = Depends(current_user), db=Depends(get_db)):
    ctx = admin_ctx(db, user)
    if not ctx:
        raise AppError("Bu amal uchun ruxsat yo'q", 403)
    return ctx
