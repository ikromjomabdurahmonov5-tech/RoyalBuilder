import logging
import time

from ..config import settings
from ..errors import AppError

log = logging.getLogger("limits")
_mem: dict = {}
_redis = None


def _r():
    global _redis
    if _redis is None and settings.REDIS_URL:
        try:
            import redis
            _redis = redis.Redis.from_url(settings.REDIS_URL, socket_timeout=2)
        except Exception:
            _redis = False
    return _redis or None


def hit(key: str, n: int, sec: int):
    """`sec` soniya ichida `n` martadan ko'p urinishni bloklaydi (Redis bo'lsa Redis, bo'lmasa xotira)."""
    r = _r()
    if r:
        try:
            k = f"rl:{key}"
            c = r.incr(k)
            if c == 1:
                r.expire(k, sec)
            if c > n:
                raise AppError("Juda ko'p urinish. Birozdan keyin qayta urining", 429)
            return
        except AppError:
            raise
        except Exception as e:
            log.warning("redis ishlamadi, xotiraga o'tildi: %s", e)
    now = time.time()
    if len(_mem) > 50000:
        _mem.clear()
    h = [t for t in _mem.get(key, []) if now - t < sec]
    if len(h) >= n:
        raise AppError("Juda ko'p urinish. Birozdan keyin qayta urining", 429)
    _mem[key] = h + [now]
