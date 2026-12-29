"""Fon ishlari: obuna muddatlari, eslatmalar, botlar holati va reklama yuborish."""
import asyncio
import logging
from datetime import timedelta

from sqlalchemy import select

from ..database import SessionLocal
from ..models import Bot, User, utcnow
from ..services import broadcast, botsvc, forced
from ..services.notify import notify
from ..services.runner import get_runner

log = logging.getLogger("scheduler")
REMIND = timedelta(hours=48)


def tick() -> dict:
    """Bir marta o'tish (testlar uchun ham shu ishlatiladi)."""
    db = SessionLocal()
    res = {"expired": 0, "reminded": 0, "restarted": 0, "errors": 0}
    try:
        now = utcnow()
        for bot in db.scalars(select(Bot).where(Bot.deleted == False, Bot.status.in_(("running", "starting")))):  # noqa: E712
            until, owner = botsvc.effective_until(bot), db.get(User, bot.owner_id)
            if until and until <= now:
                try:
                    get_runner().stop(bot.id)
                except Exception:
                    log.exception("stop failed")
                bot.status = "expired"
                db.commit()
                notify(db, owner, "Obuna tugadi", f"{bot.name} to'xtatildi. Obunani uzaytiring — bot avtomatik ishga tushadi.", "bots")
                res["expired"] += 1
            elif until and bot.status == "running" and until - now <= REMIND and bot.reminded_for != until.strftime("%Y-%m-%d"):
                bot.reminded_for = until.strftime("%Y-%m-%d")
                db.commit()
                notify(db, owner, "Obuna tugashiga oz qoldi", f"{bot.name}: {until:%d.%m.%Y %H:%M} da to'xtaydi", "bots")
                res["reminded"] += 1
            elif bot.status == "running":
                try:
                    alive = get_runner().is_running(bot.id)
                except Exception:
                    alive = True
                if not alive:
                    if bot.restarts < 3:
                        bot.restarts += 1
                        db.commit()
                        try:
                            botsvc.start_now(db, bot)
                            res["restarted"] += 1
                        except Exception as e:
                            bot.status, bot.last_error = "error", str(e)[:300]
                            db.commit()
                    else:
                        bot.status, bot.last_error = "error", "Bot qayta-qayta to'xtadi. Loglarni tekshiring"
                        db.commit()
                        notify(db, owner, "Bot to'xtab qoldi", f"{bot.name}: loglarni tekshiring", "bots")
                        res["errors"] += 1
        return res
    finally:
        db.close()


def restore_running():
    """Server qayta ishga tushganda 'running' botlarni tiklaydi (process rejimida jarayonlar o'chib ketadi)."""
    db = SessionLocal()
    try:
        for bot in db.scalars(select(Bot).where(Bot.deleted == False, Bot.status.in_(("running", "starting")))):  # noqa: E712
            try:
                if not get_runner().is_running(bot.id):
                    botsvc.start_now(db, bot)
            except Exception as e:
                bot.status, bot.last_error = "error", str(e)[:300]
                db.commit()
    finally:
        db.close()


def sync_channels():
    with SessionLocal() as db:
        forced.sync(db)


async def scheduler_loop():
    await asyncio.to_thread(restore_running)
    while True:
        try:
            await asyncio.to_thread(tick)
            await asyncio.to_thread(sync_channels)
        except Exception:
            log.exception("tick failed")
        await asyncio.sleep(60)


async def broadcast_loop():
    while True:
        try:
            busy = await asyncio.to_thread(broadcast.run_batch)
        except Exception:
            log.exception("broadcast failed")
            busy = False
        await asyncio.sleep(1 if busy else 3)
