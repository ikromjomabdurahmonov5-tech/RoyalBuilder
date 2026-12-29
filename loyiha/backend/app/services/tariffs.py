from datetime import timedelta

from ..errors import AppError
from ..models import BotTemplate, utcnow
from . import botsvc
from .billing import move

FLAGS = (("LOAD", "Xizmatlarni yuklash"), ("AUTOPRICE", "Narxlarni avto yangilash"), ("SMM_API", "SMM API berish"),
         ("NUMBERS", "Raqam sotish"), ("STARS", "Stars / Premium sotish"), ("WEB", "Web admin panel"))
# nomi | oylik narx | buyurtma/kun | API soni | 6 ta funksiya (1=bor). 0 limit = cheksiz
STANDARD = """🚀 Start|9000|300|2|000000
⭐️ Standard|18000|1000|5|000000
💎 Pro 🔥|35000|2500|10|111110
⚡️ Turbo|55000|5000|20|111111
🔥 Ultra|80000|10000|50|111111
♾️ Unlimited|100000|0|0|111111"""


def parse(text: str) -> list[dict]:
    out = []
    for line in filter(str.strip, text.splitlines()):
        try:
            name, price, orders, apis, flags = [x.strip() for x in line.split("|")]
            t = {"name": name[:30], "price": int(price), "orders": int(orders), "apis": int(apis), "flags": flags}
            assert name and t["price"] > 0 and t["orders"] >= 0 and t["apis"] >= 0 and len(flags) == 6 and set(flags) <= {"0", "1"}
        except (ValueError, AssertionError):
            raise AppError(f"Noto'g'ri qator: {line[:80]}")
        out.append(t)
    return out[:10]


def card(t: dict) -> str:
    lim = lambda n: f"{n:,} ta".replace(",", " ") if n else "Cheksiz"
    flags = "\n".join(f"{'✅' if v == '1' else '❌'} {label}" for v, (_, label) in zip(t["flags"], FLAGS))
    return (f"{t['name']}\n💵 {t['price']:,} so'm/oy ({t['price'] // 30:,} so'm/kun)".replace(",", " ")
            + f"\n🛍 Buyurtma limiti: {lim(t['orders'])}/kun\n🔑 API ulash limiti: {lim(t['apis'])}\n{flags}")


def env_of(t: dict | None) -> dict:
    if not t:
        return {}
    return {"TARIFF_NAME": t["name"], "ORDER_LIMIT": t["orders"], "API_LIMIT": t["apis"],
            **{"FEAT_" + key: v for v, (key, _) in zip(t["flags"], FLAGS)}}


def buy(db, user_id: int, bot_id: int, i: int, price: int):
    bot = botsvc.get_bot(db, bot_id)
    tpl = db.get(BotTemplate, bot.template_id)
    items = tpl.tariffs or []
    if bot.owner_id != user_id or i >= len(items) or items[i]["price"] != price:
        raise AppError("Tarif o'zgargan. /tarif ni qayta yuboring")
    now, old = utcnow(), bot.tariff
    move(db, user_id, -price, "subscription", f"Tarif: {items[i]['name']} ({bot.name})", str(bot.id))
    if old and bot.paid_until and bot.paid_until > now:  # qolgan kunlar yangi narxga qayta hisoblanadi
        base = now + (bot.paid_until - now) * (old["price"] / price)
    else:
        base = max(now, botsvc.effective_until(bot) or now)
    bot.tariff, bot.paid_until, bot.reminded_for = items[i], base + timedelta(days=30), ""
    db.commit()
    botsvc.start_bot(db, bot)
    return bot.paid_until
