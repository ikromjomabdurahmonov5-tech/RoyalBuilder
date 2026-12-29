"""Telegramdagi Admin panel: web admin bilan bir xil imkoniyatlar (haqiqiy aiogram Dispatcher orqali)."""
import pytest
from sqlalchemy import select

from app.bot import admin_panel, handlers
from app.database import SessionLocal
from app.models import Admin, AuditLog, Bot, BotTemplate, Broadcast, ForcedChannel, Payment, Ticket, User
from app.services import broadcast
from app.services.runner import tpl_dir

from .conftest import TOKEN_A, TOKEN_B, Api, add_template, topup
from .test_bot import PNG, Chat_

MAIN_OK = b"print('salom')\n"


@pytest.fixture(autouse=True)
def file_stub(monkeypatch):
    box = {"data": MAIN_OK}

    async def fake(bot, obj):
        return box["data"]
    monkeypatch.setattr(admin_panel, "fetch_file", fake)
    return box


@pytest.fixture
def boss(tg):
    return Chat_(1001, "Boss")


def texts(c):
    return " ".join(c.session.texts())


async def test_non_admin_cannot_use_admin_panel(tg):
    u = Chat_(2001)
    await u.say("/start")
    await u.say(handlers.B_ADMIN)
    assert "Ruxsat yo'q" in u.session.last().text
    for cb in ("a:home", "a:st", "a:tp", "a:us", "a:py", "a:bc", "a:ad", "a:se"):
        await u.click(cb)
    alerts = [x.text for x in u.session.calls if type(x).__name__ == "AnswerCallbackQuery"]
    assert alerts.count("⛔ Ruxsat yo'q") == 8


async def test_home_shows_sections_by_permission(client, admin, tg):
    b = Chat_(1001, "Boss")
    await b.say("/start")
    await b.say(handlers.B_ADMIN)
    labels = [t for t, _ in b.buttons()]
    assert len([x for x in labels if x != "🌐 Web admin panel"]) == 12 and "🌐 Web admin panel" in labels  # Web admin ham bor
    assert any(getattr(x, "web_app", None) for r in b.session.last().reply_markup.inline_keyboard for x in r)
    admin.post("/api/admin/admins", json={"tg_id": 3001, "perms": ["users", "support"]})
    h = Chat_(3001, "Yordamchi")
    await h.say("/start")
    await h.say(handlers.B_ADMIN)
    assert [t for t, _ in h.buttons()][:2] == ["👥 Foydalanuvchilar", "💬 Support"]
    await h.click("a:py")
    await h.click("a:ad")
    assert [x.text for x in h.session.calls if type(x).__name__ == "AnswerCallbackQuery"].count("⛔ Ruxsat yo'q") == 2
    await h.click("a:us")
    assert "Foydalanuvchilar" in h.session.last().text


async def test_stats_card(admin, user, tg, fake_runner, boss):
    t = add_template(admin)
    user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A})
    await boss.say("/admin")
    await boss.click("a:st")
    s = boss.session.last().text
    assert "Statistika" in s and "Ishlayapti: <b>1</b>" in s and "Jami: <b>2</b>" in s and "Runtime" in s


async def test_template_full_cycle_in_telegram(admin, tg, boss, file_stub):
    await boss.say("/admin")
    await boss.click("a:tp")
    assert "Shablon qo'shish" in [t for t, _ in boss.buttons()][-2]
    await boss.click("a:tp:new")
    for step, txt in (("Nomi", "Kino bot"), ("Tavsif", "Eng yaxshi kino bot"), ("Imkoniyatlar", "Qidiruv\nTop ro'yxat"), ("Yaratish narxi", "5000"), ("Sinov", "3"), ("Oylik", "12000")):
        await boss.say(txt)
    await boss.say("matn")  # main.py o'rniga matn
    assert "fayl/rasm" in boss.session.last().text
    file_stub["data"] = b"def (:"  # sintaksis xato
    await boss.doc("main.py")
    assert "main.py da xato" in boss.session.last().text
    await boss.doc("kitob.pdf")
    assert "nomli fayl" in boss.session.last().text
    file_stub["data"] = MAIN_OK
    await boss.doc("main.py")
    with SessionLocal() as db:
        t = db.scalar(select(BotTemplate).where(BotTemplate.name == "Kino bot"))
        assert t and t.create_price == 5000 and t.trial_days == 3 and t.monthly_price == 12000 and t.features == ["Qidiruv", "Top ro'yxat"]
        tid = t.id
    assert (tpl_dir(tid) / "main.py").read_bytes() == MAIN_OK
    assert "Shablon yaratildi" in texts(boss)
    # narxni o'zgartirish
    await boss.click(f"a:tp:ed:{tid}:mprice")
    await boss.say("-5")
    assert "raqam" in boss.session.last().text or "oralig" in boss.session.last().text
    await boss.say("15000")
    with SessionLocal() as db:
        assert db.get(BotTemplate, tid).monthly_price == 15000
    # qo'shimcha fayllar
    await boss.click(f"a:tp:fl:{tid}")
    file_stub["data"] = b"aiogram>=3\n"
    await boss.doc("requirements.txt")
    file_stub["data"] = b"GREETING=Salom\n"
    await boss.doc(".env")
    file_stub["data"] = PNG
    await boss.photo()
    assert (tpl_dir(tid) / "requirements.txt").exists() and (tpl_dir(tid) / ".env").read_bytes() == b"GREETING=Salom\n"
    with SessionLocal() as db:
        assert db.get(BotTemplate, tid).image.startswith("image.") and db.get(BotTemplate, tid).version == 2  # main (v1) + requirements (v2)
    await boss.say("/cancel")
    # yashirish / foydalanuvchida ko'rinishi
    api = Api(admin.c, 2002)
    assert [x["name"] for x in api.get("/api/templates").json()] == ["Kino bot"]
    await boss.click(f"a:tp:tg:{tid}")
    assert "yashirin" in boss.session.last().text and api.get("/api/templates").json() == []
    await boss.click(f"a:tp:dy:{tid}")
    with SessionLocal() as db:
        assert db.get(BotTemplate, tid).deleted


async def test_users_section(admin, user, tg, boss):
    await boss.say("/admin")
    await boss.click("a:us")
    await boss.say("Ali")
    assert "Ali" in [t for t, _ in boss.buttons()][0] or "2001" in [t for t, _ in boss.buttons()][0]
    uid = user.me["id"]
    await boss.click(f"a:us:v:{uid}")
    assert "Balans" in boss.session.last().text and "faol" in boss.session.last().text
    await boss.click(f"a:us:bal:{uid}")
    await boss.say("5000 Bonus")
    assert user.get("/api/wallet").json()["balance"] == 5000
    await boss.click(f"a:us:bal:{uid}")
    await boss.say("-2000 Jarima")
    assert user.get("/api/wallet").json()["balance"] == 3000
    await boss.click(f"a:us:bal:{uid}")
    await boss.say("-99999")
    assert "yetarli emas" in boss.session.last().text and user.get("/api/wallet").json()["balance"] == 3000
    await boss.click(f"a:us:bl:{uid}")
    assert "bloklangan" in boss.session.last().text and user.get("/api/me").status_code == 403
    await boss.click(f"a:us:bl:{uid}")
    assert user.get("/api/me").status_code == 200
    await boss.click(f"a:us:pays:{uid}")
    await boss.click(f"a:us:bots:{uid}")
    sup = Api(user.c, 1001)
    await boss.click(f"a:us:bl:{sup.me['id']}")
    assert "Super adminni" in [x.text for x in boss.session.calls if type(x).__name__ == "AnswerCallbackQuery"][-1]


async def test_bots_section(admin, user, tg, fake_runner, boss):
    t = add_template(admin)
    user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A})
    bid = user.get("/api/bots").json()[0]["id"]
    await boss.say("/admin")
    await boss.click("a:bt")
    await boss.click("a:bt:l:all:0")
    assert "@bot_111" in boss.buttons()[0][0]
    await boss.click(f"a:bt:v:{bid}")
    assert "Egasi" in boss.session.last().text and "Ishlayapti" in boss.session.last().text
    await boss.click(f"a:bt:do:{bid}:stop")
    assert "To'xtatilgan" in boss.session.last().text and bid not in fake_runner.running
    await boss.click(f"a:bt:do:{bid}:start")
    assert bid in fake_runner.running
    await boss.click(f"a:bt:lg:{bid}")
    assert f"log of {bid}" in boss.session.last().text
    await boss.click(f"a:bt:dy:{bid}")
    await boss.say("abc")
    assert "raqam" in boss.session.last().text
    await boss.say("10")
    assert user.get(f"/api/bots/{bid}").json()["paid_until"]
    await boss.click("a:bt:l:error:0")
    assert "Botlar yo'q" in boss.session.last().text


async def test_payments_section(admin, user, tg, boss):
    png = PNG
    p1 = user.post("/api/payments", data={"amount": 20000}, files={"receipt": ("c.png", png)}).json()
    p2 = user.post("/api/payments", data={"amount": 5000}, files={"receipt": ("c.png", png)}).json()
    await boss.say("/admin")
    await boss.click("a:py")
    assert "Kutilayotgan (2)" in boss.buttons()[0][0]
    await boss.click("a:py:l:pending")
    await boss.click(f"a:py:v:{p1['id']}")
    ph = [c for c in boss.session.calls if type(c).__name__ == "SendPhoto"]
    assert ph and "20 000 so'm" in ph[-1].caption  # chek rasmi yuborildi
    await boss.click(f"a:py:ok:{p1['id']}")
    assert user.get("/api/wallet").json()["balance"] == 20000
    await boss.click(f"a:py:no:{p2['id']}")
    await boss.say("Summa mos emas")
    assert user.get("/api/payments").json()[0]["status"] == "rejected" and user.get("/api/wallet").json()["balance"] == 20000
    assert any(x[2].get("chat_id") == 2001 and "rad etildi" in x[2]["text"] for x in tg.sent())
    await boss.click(f"a:py:ok:{p1['id']}")  # ikki marta emas
    assert "allaqachon" in [x.text for x in boss.session.calls if type(x).__name__ == "AnswerCallbackQuery"][-1] or "allaqachon" in boss.session.last().text
    await boss.click("a:py:ce:card_number")
    await boss.say("8600 1111 2222 3333")
    await boss.click("a:py:ce:min")
    await boss.say("3000")
    assert user.get("/api/wallet").json()["card"] == {"card_number": "8600 1111 2222 3333", "card_holder": "", "min": 3000}


async def test_broadcast_section(client, admin, tg, boss, fake_runner, file_stub):
    from app.services import broadcast as bcs
    Api(client, 3100)
    Api(client, 3101)
    await boss.say("/admin")
    await boss.click("a:bc")
    await boss.click("a:bc:new")
    await boss.say("<b>Salom</b> hammaga")
    assert "Tugmalar" in boss.session.last().text
    await boss.say("Saytga o'tish | javascript:alert(1)")
    assert "havola" in boss.session.last().text  # noto'g'ri havola rad etiladi
    await boss.say("Saytga o'tish | https://example.com")
    assert "Kimga" in boss.session.last().text
    await boss.click("a:bc:tg:all")
    with SessionLocal() as db:
        bc = db.scalar(select(Broadcast))
        assert bc.total == 3 and bc.buttons[0]["url"] == "https://example.com" and bc.status == "draft"
        bid = bc.id
    await boss.click(f"a:bc:pv:{bid}")
    assert tg.sent()[-1][2]["chat_id"] == 1001
    await boss.click(f"a:bc:go:{bid}")
    assert "yuborilmoqda" in boss.session.last().text
    while bcs.run_batch():
        with SessionLocal() as db:
            if db.get(Broadcast, bid).status == "done":
                break
    await boss.click(f"a:bc:v:{bid}")
    assert "tugagan" in boss.session.last().text and "Yuborildi: <b>3</b>" in boss.session.last().text
    # rasm/video bilan, to'xtatish va davom ettirish
    await boss.click("a:bc:new")
    file_stub["data"] = b"\x00\x00\x00\x18ftypmp42" + b"0" * 50
    await boss.video("Video reklama")
    await boss.click("a:bc:sk")
    await boss.click("a:bc:tg:all")
    with SessionLocal() as db:
        v = db.scalars(select(Broadcast).order_by(Broadcast.id.desc())).first()
        assert v.media_type == "video" and v.text == "Video reklama"
        vid = v.id
    await boss.click(f"a:bc:go:{vid}")
    await boss.click(f"a:bc:sp:{vid}")
    assert "to'xtatilgan" in boss.session.last().text


async def test_forced_section(admin, tg, boss):
    await boss.say("/admin")
    await boss.click("a:fc")
    await boss.click("a:fc:add")
    tg.fail_chat.add("@yoq")
    await boss.say("@yoq")
    assert "topilmadi" in boss.session.last().text
    await boss.say("https://t.me/mykanal")
    assert "Butun platforma" in [t for t, _ in boss.buttons()][0] or "platforma" in boss.buttons()[0][0]
    await boss.click("a:fc:sc:g")
    with SessionLocal() as db:
        assert db.scalar(select(ForcedChannel)).chat == "@mykanal"
    await boss.click("a:fc")
    assert "@mykanal" in boss.session.last().text
    await boss.click("a:fc:add")
    await boss.say("@boshqa")
    await boss.click("a:fc:sc:b")
    await boss.say("9999")
    assert "topilmadi" in boss.session.last().text
    await boss.click("a:fc")
    cid = [d for _, d in boss.buttons() if d and d.startswith("a:fc:del")][0]
    await boss.click(cid)
    with SessionLocal() as db:
        assert db.scalars(select(ForcedChannel)).all() == []


async def test_referrals_support_admins_logs_settings(client, admin, user, tg, boss):
    await boss.say("/admin")
    await boss.click("a:rf")
    assert "Bonus: <b>500 so'm</b>" in boss.session.last().text
    await boss.click("a:rf:ed")
    await boss.say("800")
    assert admin.get("/api/admin/referrals").json()["bonus"] == 800
    # support
    t = user.post("/api/tickets", json={"subject": "Muammo", "text": "Yordam bering"}).json()
    await boss.click("a:tk")
    await boss.click(f"a:tk:v:{t['id']}")
    assert "Yordam bering" in boss.session.last().text
    await boss.click(f"a:tk:rp:{t['id']}")
    await boss.say("Hal qildik")
    assert user.get(f"/api/tickets/{t['id']}").json()["status"] == "answered"
    assert any(x[2].get("chat_id") == 2001 and "javob" in x[2]["text"] for x in tg.sent())
    await boss.click(f"a:tk:cl:{t['id']}")
    assert user.get(f"/api/tickets/{t['id']}").json()["status"] == "closed"
    # adminlar
    await boss.click("a:ad")
    await boss.click("a:ad:add")
    await boss.say("12")
    assert "raqam" in boss.session.last().text or "oralig" in boss.session.last().text
    await boss.say("4004004")
    await boss.click("a:ad:pm:payments")
    await boss.click("a:ad:pm:users")
    await boss.click("a:ad:pm:users")  # qayta bosilsa o'chadi
    await boss.click("a:ad:sv")
    with SessionLocal() as db:
        assert db.scalar(select(Admin).where(Admin.tg_id == 4004004)).perms == ["payments"]
    h = Chat_(4004004, "Yangi")
    await h.say("/admin")
    assert [t for t, _ in h.buttons() if t.startswith("💳")]
    await boss.click("a:ad:del:4004004")
    with SessionLocal() as db:
        assert db.scalar(select(Admin)) is None
    await h.click("a:py")
    assert h.session.calls[-1].text == "⛔ Ruxsat yo'q"
    # super admin ID tahrirlanmaydi
    await boss.click("a:ad:add")
    await boss.say("1001")  # 5 xonadan kam ID rad etiladi
    assert "oralig" in boss.session.last().text
    await boss.click("a:ad:sv")  # ID kiritilmagan bo'lsa tushunarli xabar
    assert "Avval adminning" in [x.text for x in boss.session.calls if type(x).__name__ == "AnswerCallbackQuery"][-1]
    # sozlamalar va loglar
    await boss.click("a:se")
    await boss.click("a:se:ed:platform_name")
    await boss.say("MyFactory")
    assert user.get("/api/me").json()["platform_name"] == "MyFactory"
    await boss.click("a:lg")
    assert "settings" in boss.session.last().text and "ticket-reply" in boss.session.last().text


async def test_menu_button_cancels_admin_state(admin, tg, boss):
    await boss.say("/admin")
    await boss.click("a:us")
    await boss.say(handlers.B_BOTS)  # qidiruv holatida menyu bosilsa bekor bo'ladi
    assert "botlar yo'q" in boss.session.last().text
    await boss.say("/cancel")
    await boss.say("tasodifiy")
    assert "Menyudan tanlang" in boss.session.last().text
