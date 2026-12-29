import time

from sqlalchemy import select

from ..config import settings
from ..models import Bot
from ..security import decrypt
from . import telegram


def send_all(db, text: str) -> tuple[int, int]:
    """Barcha botlarning barcha foydalanuvchilariga matn yuboradi."""
    ok = bad = 0
    for b in db.scalars(select(Bot).where(Bot.deleted == False)).all():  # noqa: E712
        f = settings.DATA_DIR / "instances" / str(b.id) / "users.txt"
        for uid in f.read_text().split() if f.exists() else []:
            try:
                telegram.call(decrypt(b.token_enc), "sendMessage", {"chat_id": int(uid), "text": text})
                ok += 1
            except Exception:
                bad += 1
            time.sleep(0.05)
    return ok, bad
