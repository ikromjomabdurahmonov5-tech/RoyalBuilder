"""Bot logotipi: Telegram profil rasmini olib, bir kunga keshlaydi."""
import time
import urllib.request

from ..config import settings
from ..security import decrypt
from . import telegram


def avatar_file(bot):
    path = settings.DATA_DIR / "avatars" / f"{bot.id}.jpg"
    if not path.exists() or time.time() - path.stat().st_mtime > 86400:
        data = b""
        try:
            token = decrypt(bot.token_enc)
            res = telegram.call(token, "getUserProfilePhotos", {"user_id": int(token.split(":")[0]), "limit": 1}, timeout=8)
            if res["photos"]:
                file = telegram.call(token, "getFile", {"file_id": res["photos"][0][0]["file_id"]}, timeout=8)
                with urllib.request.urlopen(f"https://api.telegram.org/file/bot{token}/{file['file_path']}", timeout=8) as r:
                    data = r.read()
        except Exception:  # rasm bo'lmasa harfli belgi ko'rsatiladi (xatoda token logga yozilmaydi)
            pass
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return path if path.stat().st_size else None
