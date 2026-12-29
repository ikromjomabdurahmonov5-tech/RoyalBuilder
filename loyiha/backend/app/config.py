"""Sozlamalar: hammasi .env / muhit o'zgaruvchilaridan o'qiladi."""
import os
import secrets
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent


def _dotenv():
    for p in (ROOT / ".env", BACKEND / ".env"):
        if p.exists():
            for line in p.read_text(encoding="utf-8-sig").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


_dotenv()


def _ids(v: str) -> set:
    return {int(x) for x in v.replace(";", ",").split(",") if x.strip().lstrip("-").isdigit()}


class Settings:
    def __init__(self):
        e = os.environ.get
        self.ENV = e("ENV", "dev")
        self.DEV_MODE = e("DEV_MODE", "0") == "1"            # brauzerda Telegramsiz sinash (faqat lokal!)
        self.DATA_DIR = Path(e("DATA_DIR") or ROOT / "data")
        self.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.DATABASE_URL = e("DATABASE_URL") or f"sqlite:///{(self.DATA_DIR / 'botfactory.db').as_posix()}"
        self.REDIS_URL = e("REDIS_URL", "")
        self.MAIN_BOT_TOKEN = e("MAIN_BOT_TOKEN", "")
        self.MAIN_BOT_USERNAME = e("MAIN_BOT_USERNAME", "").lstrip("@")
        self.SUPER_ADMIN_IDS = _ids(e("SUPER_ADMIN_IDS", ""))
        self.WEBAPP_URL = e("WEBAPP_URL", "").rstrip("/")
        self.RUNTIME = e("BOT_RUNTIME", "auto")               # auto | docker | process
        self.BOT_CPU = e("BOT_CPU", "0.5")
        self.BOT_MEMORY = e("BOT_MEMORY", "256m")
        self.BOT_PIDS = e("BOT_PIDS", "128")
        self.EMBED_BOT = e("EMBED_BOT", "1") == "1"           # API ichida asosiy botni ham ishga tushirish
        self.SYNC_TASKS = e("SYNC_TASKS", "0") == "1"         # testlar uchun
        self.TZ_OFFSET = int(e("TZ_OFFSET", "5"))             # Toshkent UTC+5
        key = e("SECRET_KEY", "")
        if not key:
            f = self.DATA_DIR / ".secret"
            if not f.exists():
                f.write_text(secrets.token_hex(32))
            key = f.read_text().strip()
        self.SECRET_KEY = key


settings = Settings()
