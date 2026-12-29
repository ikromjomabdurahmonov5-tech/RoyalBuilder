"""Asosiy Telegram botni haqiqiy aiogram Dispatcher orqali sinash (Telegram serveriga ulanmasdan)."""
import time
from datetime import datetime

import pytest
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import SendMessage
from aiogram.types import Chat, Message, Update
from aiogram.types import User as TgUser
from sqlalchemy import select

from app.bot import handlers
from app.bot.main import build_dispatcher
from app.database import SessionLocal
from app.models import Bot as UBot
from app.models import Payment, Ticket, User

from .conftest import BOT_TOKEN, TOKEN_A, add_template, topup

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 60


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls = []

    async def close(self):
        pass

    async def stream_content(self, *a, **k):
        yield b""

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        if isinstance(method, SendMessage):
            return Message(message_id=len(self.calls), date=datetime.now(), chat=Chat(id=int(method.chat_id), type="private"), text=method.text)
        return True

    def texts(self):
        return [getattr(c, "text", "") or "" for c in self.calls if isinstance(c, SendMessage) or type(c).__name__ == "EditMessageText"]

    def last(self):
        return [c for c in self.calls if isinstance(c, SendMessage) or type(c).__name__ == "EditMessageText"][-1]


class Chat_:
    def __init__(self, tg_id=2001, name="Ali"):
        self.session = FakeSession()
        self.bot = Bot(BOT_TOKEN, session=self.session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
        self.dp = build_dispatcher(MemoryStorage())
        self.tg, self.name, self.n = tg_id, name, 0

    def _from(self):
        return {"id": self.tg, "is_bot": False, "first_name": self.name, "username": f"u{self.tg}"}

    def _msg(self, **kw):
        self.n += 1
        return {"message_id": self.n, "date": int(time.time()), "chat": {"id": self.tg, "type": "private"}, "from": self._from(), **kw}

    async def say(self, text):
        ents = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}] if text.startswith("/") else []
        await self.dp.feed_update(self.bot, Update.model_validate({"update_id": self.n, "message": self._msg(text=text, entities=ents)}))

    async def photo(self):
        await self.dp.feed_update(self.bot, Update.model_validate({"update_id": self.n, "message": self._msg(photo=[{"file_id": "f", "file_unique_id": "u", "width": 1, "height": 1}])}))

    async def doc(self, name, caption=""):
        await self.dp.feed_update(self.bot, Update.model_validate({"update_id": self.n, "message": self._msg(
            document={"file_id": "d1", "file_unique_id": "u1", "file_name": name}, caption=caption)}))

    async def video(self, caption=""):
        await self.dp.feed_update(self.bot, Update.model_validate({"update_id": self.n, "message": self._msg(
            video={"file_id": "v1", "file_unique_id": "uv", "width": 1, "height": 1, "duration": 1}, caption=caption)}))

    async def click(self, data):
        self.n += 1
        msg = {"message_id": 99, "date": int(time.time()), "chat": {"id": self.tg, "type": "private"}, "from": {"id": 1, "is_bot": True, "first_name": "B"}, "text": "x"}
        await self.dp.feed_update(self.bot, Update.model_validate({"update_id": self.n, "callback_query": {"id": str(self.n), "from": self._from(), "chat_instance": "c", "data": data, "message": msg}}))

    def buttons(self, call=None):
        mk = (call or self.session.last()).reply_markup
        rows = getattr(mk, "inline_keyboard", None) or getattr(mk, "keyboard", [])
        return [(b.text, getattr(b, "callback_data", None)) for r in rows for b in r]


@pytest.fixture(autouse=True)
def photo_stub(monkeypatch):
    async def fake(bot, photo):
        return PNG
    monkeypatch.setattr(handlers, "fetch_photo", fake)


async def test_start_registers_and_shows_menu(tg):
    c = Chat_()
    await c.say("/start")
    last = c.session.last()
    labels = [t for t, _ in c.buttons()]
    assert "Salom" in last.text and labels == [handlers.B_MAKE, handlers.B_BOTS, handlers.B_ME, handlers.B_TOPUP, handlers.B_REF, handlers.B_GUIDE, handlers.B_HELP, handlers.B_WEB]
    with SessionLocal() as db:
        assert db.scalar(select(User).where(User.tg_id == 2001)).first_name == "Ali"


async def test_admin_sees_admin_button_user_does_not(tg):
    a, u = Chat_(1001, "Boss"), Chat_(2001)
    await a.say("/start")
    await u.say("/start")
    assert handlers.B_ADMIN in [t for t, _ in a.buttons()]
    assert handlers.B_ADMIN not in [t for t, _ in u.buttons()]
    await u.say(handlers.B_ADMIN)  # oddiy foydalanuvchi matn yuborsa ham kirmaydi
    assert "Ruxsat yo'q" in u.session.last().text
    await u.say("/admin")
    assert "Ruxsat yo'q" in u.session.last().text


async def test_referral_via_start_param(client, tg):
    inviter = Chat_(2001)
    await inviter.say("/start")
    with SessionLocal() as db:
        code = db.scalar(select(User).where(User.tg_id == 2001)).ref_code
    friend = Chat_(2002, "Vali")
    await friend.say(f"/start ref_{code}")
    with SessionLocal() as db:
        assert db.scalar(select(User).where(User.tg_id == 2002)).referred_by == db.scalar(select(User).where(User.tg_id == 2001)).id
    await inviter.say(handlers.B_REF)
    assert code in inviter.session.last().text and "Takliflar: <b>1</b>" in inviter.session.last().text


async def test_all_menu_buttons_respond(admin, tg, fake_runner):
    add_template(admin)
    c = Chat_()
    await c.say("/start")
    for text, expect in [(handlers.B_MAKE, "Bot katalogi"), (handlers.B_BOTS, "hali botlar yo'q"), (handlers.B_ME, "Shaxsiy kabinet"),
                         (handlers.B_REF, "Referal dasturi"), (handlers.B_GUIDE, "Qo‘llanma"), (handlers.B_HELP, "Savol yoki muammongizni"),
                         (handlers.B_TOPUP, "sozlanmagan"), (handlers.B_WEB, "Web App")]:
        await c.say(text)
        assert expect in c.session.last().text, (text, c.session.last().text)
    await c.say("/cancel")
    await c.say("tasodifiy matn")
    assert "Menyudan tanlang" in c.session.last().text


async def test_create_bot_flow_in_telegram(admin, tg, fake_runner):
    t = add_template(admin, "Kino bot", create_price=5000)
    c = Chat_()
    await c.say("/start")
    await c.say(handlers.B_MAKE)
    assert (f"🤖 Kino bot", f"tpl:{t['id']}") in c.buttons()  # katalogda faqat nom, narx yo'q
    assert "so'm" not in " ".join(x for x, _ in c.buttons())
    await c.click(f"tpl:{t['id']}")
    card = c.session.last().text
    assert "Kino bot" in card and "BEPUL" in card and "Sinov muddati: <b>3 kun</b>" in card and "Qidiruv" in card
    await c.click(f"mk:{t['id']}")
    assert "Telegram ID" in c.session.last().text and "2001" in c.session.last().text
    await c.say("abc")
    assert "faqat raqamlardan" in c.session.last().text
    await c.say("5550001")
    assert "tokenini" in c.session.last().text
    await c.say("noto'g'ri token")
    assert "Token formati noto'g'ri" in c.session.last().text
    await c.say(handlers.B_BOTS)  # menyu tugmasi tokendek qabul qilinmaydi va holatni tozalaydi
    assert "hali botlar yo'q" in c.session.last().text
    await c.click(f"mk:{t['id']}")
    await c.say("5550001")
    await c.say(TOKEN_A)
    assert "yaratildi" in c.session.last().text and "@bot_111" in c.session.last().text
    assert any(type(x).__name__ == "DeleteMessage" for x in c.session.calls)  # token chatdan o'chirildi
    await c.say(handlers.B_BOTS)
    assert c.buttons()[0][0] == "🟢 @bot_111"
    assert [x[2] for x in fake_runner.log if x[0] == "start"][0]["ADMIN_ID"] == 5550001  # botga yangi admin berildi
    bid = c.buttons()[0][1].split(":")[1]
    await c.click(f"bot:{bid}")
    assert "Ishlayapti" in c.session.last().text and "Qolgan" in c.session.last().text
    await c.click(f"bst:{bid}")
    assert "To'xtatilgan" in c.session.last().text and int(bid) not in fake_runner.running
    await c.click(f"bgo:{bid}")
    assert "Ishga tushmoqda" in c.session.last().text and int(bid) in fake_runner.running  # ishga tushirish fonda
    await c.click(f"bot:{bid}")
    assert "Ishlayapti" in c.session.last().text
    await c.click(f"brs:{bid}")
    await c.click(f"bot:{bid}")
    assert "Ishlayapti" in c.session.last().text and int(bid) in fake_runner.running
    await c.click(f"blg:{bid}")
    assert f"log of {bid}" in c.session.last().text
    await c.click(f"bex:{bid}")  # pul yo'q
    assert any(type(x).__name__ == "AnswerCallbackQuery" and "Balans yetarli emas" in (x.text or "") for x in c.session.calls)
    with SessionLocal() as db:
        uid = db.scalar(select(User).where(User.tg_id == 2001)).id
    assert admin.post(f"/api/admin/users/{uid}/balance", json={"delta": 20000}).status_code == 200
    await c.click(f"bex:{bid}")
    assert "Obuna tugashi: " in c.session.last().text and "—\n⏳" not in c.session.last().text
    await c.say(handlers.B_ME)
    assert "10 000 so'm" in c.session.last().text and "Botlar: <b>1</b>" in c.session.last().text
    await c.click(f"bdl:{bid}")
    assert "Tasdiqlaysizmi" in c.session.last().text
    await c.click(f"bdy:{bid}")
    assert "o'chirildi" in c.session.last().text
    await c.say(handlers.B_BOTS)
    assert "hali botlar yo'q" in c.session.last().text


async def test_foreign_bot_not_accessible_from_telegram(admin, user, tg, fake_runner):
    t = add_template(admin)
    user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A})
    bid = user.get("/api/bots").json()[0]["id"]
    thief = Chat_(2999, "Thief")
    await thief.say("/start")
    for act in ("bot", "bst", "bgo", "brs", "bex", "blg", "bdl", "bdy"):
        await thief.click(f"{act}:{bid}")
    alerts = [x.text for x in thief.session.calls if type(x).__name__ == "AnswerCallbackQuery"]
    assert alerts.count("Bot topilmadi") == 8 and bid in fake_runner.running
    assert user.get("/api/bots").json()[0]["status"] == "running"


async def test_topup_flow_in_telegram(admin, tg):
    admin.post("/api/admin/card", json={"data": {"card_number": "8600 1234 5678 9012", "card_holder": "ADMIN A"}})
    c = Chat_()
    await c.say("/start")
    await c.say(handlers.B_TOPUP)
    assert "8600 1234 5678 9012" in c.session.last().text and "ADMIN A" in c.session.last().text
    await c.say("salom")
    assert "raqam bilan" in c.session.last().text
    await c.say("25 000")
    assert "25 000 so'm" in c.session.last().text and "chekini" in c.session.last().text
    await c.say("matn")
    assert "rasm" in c.session.last().text
    await c.photo()
    assert "adminga yuborildi" in c.session.last().text
    with SessionLocal() as db:
        p = db.scalar(select(Payment))
        assert p.amount == 25000 and p.status == "pending"
    assert any(x[2].get("chat_id") == 1001 for x in tg.sent())
    assert admin.post(f"/api/admin/payments/{p.id}/approve").status_code == 200
    assert any(x[2].get("chat_id") == 2001 and "tasdiqlandi" in x[2]["text"] for x in tg.sent())  # foydalanuvchiga Telegramda xabar
    await c.say(handlers.B_ME)
    assert "25 000 so'm" in c.session.last().text
    # tezkor summa tugmasi
    await c.say(handlers.B_TOPUP)
    await c.click("top:10000")
    assert "10 000 so'm" in c.session.last().text


async def test_support_flow_in_telegram(admin, tg):
    c = Chat_()
    await c.say("/start")
    await c.say(handlers.B_HELP)
    await c.say("Botim ishlamayapti, yordam bering")
    assert "qabul qilindi" in c.session.last().text
    with SessionLocal() as db:
        t = db.scalar(select(Ticket))
        assert t.subject.startswith("Botim")
    admin.post(f"/api/admin/tickets/{t.id}/reply", json={"text": "Hal qildik"})
    assert any(x[2].get("chat_id") == 2001 and "javob" in x[2]["text"] for x in tg.sent())


async def test_forced_subscription_gate_in_telegram(admin, tg):
    admin.post("/api/admin/forced", json={"chat": "@kanal1"})
    tg.members[("@kanal1", 2001)] = "left"
    c = Chat_()
    await c.say("/start")
    assert "a'zo bo'ling" in c.session.last().text
    assert any(u == "https://t.me/kanal1" for u in [b.url for r in c.session.last().reply_markup.inline_keyboard for b in r if b.url])
    await c.say(handlers.B_BOTS)
    assert "a'zo bo'ling" in c.session.last().text  # tugmalar ham bloklanadi
    tg.members[("@kanal1", 2001)] = "member"
    await c.click("chk")
    assert "Rahmat" in c.session.last().text
    await c.say(handlers.B_BOTS)
    assert "hali botlar yo'q" in c.session.last().text
    boss = Chat_(1001, "Boss")  # adminlar tekshirilmaydi
    tg.members[("@kanal1", 1001)] = "left"
    await boss.say("/start")
    assert "Salom" in boss.session.last().text


async def test_blocked_user_in_telegram(admin, tg):
    c = Chat_()
    await c.say("/start")
    with SessionLocal() as db:
        uid = db.scalar(select(User).where(User.tg_id == 2001)).id
    admin.post(f"/api/admin/users/{uid}/block", json={"blocked": True})
    await c.say(handlers.B_ME)
    assert "bloklangan" in c.session.last().text
