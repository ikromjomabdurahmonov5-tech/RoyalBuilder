import logging
import threading

from ..config import settings
from ..models import Notification, User
from . import telegram

log = logging.getLogger("notify")


def _send(tg_id: int, text: str):
    try:
        if settings.MAIN_BOT_TOKEN:
            telegram.send_message(tg_id, text)
    except Exception as e:  # foydalanuvchi botni bloklagan bo'lishi mumkin
        log.info("telegram yuborilmadi (%s): %s", tg_id, e)


def tg_notify(tg_id: int, text: str):
    if settings.SYNC_TASKS:
        _send(tg_id, text)
    else:
        threading.Thread(target=_send, args=(tg_id, text), daemon=True).start()


def notify(db, user: User, title: str, body: str = "", link: str = "", tg: bool = True):
    db.add(Notification(user_id=user.id, title=title[:200], body=body[:500], link=link))
    db.commit()
    if tg:
        tg_notify(user.tg_id, f"{title}\n{body}".strip())
