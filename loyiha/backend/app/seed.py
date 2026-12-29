"""Namuna shablonni qo'shish: python -m app.seed   (samples/echo_bot dan)"""
import shutil

from sqlalchemy import select

from .config import ROOT
from .database import init_db, session_scope
from .models import BotTemplate
from .services.runner import tpl_dir


def run():
    init_db()
    src = ROOT / "samples" / "echo_bot"
    with session_scope() as db:
        if db.scalar(select(BotTemplate).where(BotTemplate.name == "Echo bot")):
            print("Echo bot allaqachon mavjud")
            return
        t = BotTemplate(name="Echo bot", description="Yozgan xabaringizni qaytaradigan oddiy namuna bot.", features=["Echo", "Majburiy obuna qo'llab-quvvatlanadi", "Egasini taniydi"],
                        create_price=0, trial_days=3, monthly_price=10000)
        db.add(t)
        db.flush()
        d = tpl_dir(t.id)
        d.mkdir(parents=True, exist_ok=True)
        for f in ("main.py", "requirements.txt", ".env"):
            shutil.copy2(src / f, d / f)
        print("Namuna shablon qo'shildi: Echo bot")


if __name__ == "__main__":
    run()
