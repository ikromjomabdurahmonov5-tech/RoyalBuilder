"""Reklama (ommaviy xabar) yuborish."""
import json
import logging
import re
import time

from sqlalchemy import func, select

from ..config import settings
from ..database import SessionLocal
from ..errors import AppError
from ..models import Bot, Broadcast, User, utcnow
from ..security import decrypt
from . import telegram

log = logging.getLogger("broadcast")
BATCH = 25


def recipients_query(bc: Broadcast):
    q = select(User.id, User.tg_id).where(User.blocked == False)  # noqa: E712
    if bc.target == "template":
        q = q.where(User.id.in_(select(Bot.owner_id).where(Bot.template_id == bc.template_id, Bot.deleted == False)))  # noqa: E712
    return q


def bot_targets(db) -> list:
    """Barcha yaratilgan botlarga yozgan foydalanuvchilar: [[bot_id, tg_id], ...]"""
    out = []
    for bot_id in db.scalars(select(Bot.id).where(Bot.deleted == False).order_by(Bot.id)):  # noqa: E712
        f = settings.DATA_DIR / "instances" / str(bot_id) / "users.txt"
        if f.exists():
            out += [[bot_id, int(x)] for x in dict.fromkeys(f.read_text().split()) if x.isdigit()]
    return out


def _snapshot(bc_id: int):
    return settings.DATA_DIR / "broadcasts" / f"{bc_id}.json"


def _bots_batch(db, bc: Broadcast):
    targets = json.loads(_snapshot(bc.id).read_text())
    if bc.cursor >= len(targets):
        bc.status, bc.finished_at = "done", utcnow()
        db.commit()
        return
    for bot_id, tg_id in targets[bc.cursor:bc.cursor + BATCH]:
        bot = db.get(Bot, bot_id)
        for attempt in range(2):
            try:
                telegram.deliver(tg_id, bc, decrypt(bot.token_enc))
                bc.sent += 1
                break
            except telegram.TgError as e:
                if e.retry_after and attempt == 0:
                    time.sleep(min(e.retry_after, 30))
                    continue
                bc.failed += 1
                break
            except Exception:
                log.exception("deliver failed")
                bc.failed += 1
                break
        bc.cursor += 1
        db.commit()
        db.refresh(bc)
        if bc.status != "running":
            return


def count_recipients(db, bc: Broadcast) -> int:
    if bc.target == "bots":
        return len(bot_targets(db))
    return db.scalar(select(func.count()).select_from(recipients_query(bc).subquery()))


def clean_buttons(raw) -> list:
    out = []
    for b in (raw or [])[:6]:
        t, u = str(b.get("text", "")).strip()[:40], str(b.get("url", "")).strip()
        if t and re.match(r"^(https?://|tg://)", u):
            out.append({"text": t, "url": u})
        elif t or u:
            raise AppError("Tugma uchun matn va to'g'ri havola (https://...) kerak")
    return out


def start(db, bc: Broadcast):
    if bc.status == "done":
        raise AppError("Bu reklama allaqachon yuborilgan")
    if not (bc.text or bc.media_type):
        raise AppError("Reklama bo'sh")
    if bc.status != "stopped":  # to'xtatilgan bo'lsa davom ettiriladi
        bc.total, bc.sent, bc.failed, bc.cursor = count_recipients(db, bc), 0, 0, 0
        if bc.target == "bots":
            path = _snapshot(bc.id)
            path.parent.mkdir(parents=True, exist_ok=True)
            targets = bot_targets(db)
            path.write_text(json.dumps(targets))
            bc.total = len(targets)
    bc.status, bc.started_at = "running", bc.started_at or utcnow()
    db.commit()


def stop(db, bc: Broadcast):
    if bc.status == "running":
        bc.status = "stopped"
        db.commit()


def preview(bc: Broadcast, admin_tg: int):
    try:
        telegram.deliver(admin_tg, bc)
    except Exception as e:
        raise AppError(f"Preview yuborilmadi: {e}", 502)


def run_batch() -> bool:
    """Bitta ish bosqichi: ishlayotgan reklamadan BATCH ta xabar yuboradi. Ish bo'lsa True."""
    db = SessionLocal()
    try:
        bc = db.scalar(select(Broadcast).where(Broadcast.status == "running").order_by(Broadcast.id).limit(1))
        if not bc:
            return False
        if bc.target == "bots":
            _bots_batch(db, bc)
            return True
        rows = db.execute(recipients_query(bc).where(User.id > bc.cursor).order_by(User.id).limit(BATCH)).all()
        if not rows:
            bc.status, bc.finished_at = "done", utcnow()
            db.commit()
            return True
        for uid, tg_id in rows:
            for attempt in range(2):
                try:
                    fid = telegram.deliver(tg_id, bc)
                    if fid and not bc.media_file_id:
                        bc.media_file_id = fid
                    bc.sent += 1
                    break
                except telegram.TgError as e:
                    if e.retry_after and attempt == 0:
                        time.sleep(min(e.retry_after, 30))
                        continue
                    bc.failed += 1
                    break
                except Exception:
                    log.exception("deliver failed")
                    bc.failed += 1
                    break
            bc.cursor = uid
            db.commit()
            db.refresh(bc)
            if bc.status != "running":  # admin to'xtatdi
                return True
        return True
    finally:
        db.close()
