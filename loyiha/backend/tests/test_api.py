import time
from datetime import timedelta

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Bot, Notification, User, utcnow
from app.security import verify_init_data
from app.services import billing, telegram
from app.workers import scheduler

from .conftest import BOT_TOKEN, SAMPLE_MAIN, TOKEN_A, TOKEN_B, TOKEN_C, Api, add_template, init_data, topup


def test_health_and_static(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"] and r.json()["db"]
    assert client.get("/").status_code == 200 and client.get("/admin").status_code == 200
    assert client.get("/static/src/common.css").status_code == 200
    assert client.get("/static/src/app.js").status_code == 200 and client.get("/static/src/admin.js").status_code == 200


def test_auth_initdata(client, tg):
    assert client.post("/api/auth/telegram", json={"init_data": "yoq"}).status_code == 401
    assert client.post("/api/auth/telegram", json={"init_data": init_data(5, token="1:wrongtoken")}).status_code == 401
    assert client.post("/api/auth/telegram", json={"init_data": init_data(5, auth_date=int(time.time()) - 999999)}).status_code == 401
    bad = init_data(5).replace("Test", "Hack")
    assert client.post("/api/auth/telegram", json={"init_data": bad}).status_code == 401
    u = Api(client, 5, "Vali")
    assert u.me["first_name"] == "Vali" and u.me["balance"] == 0 and not u.me["is_admin"] and u.me["free_bot_available"]
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer x.y"}).status_code == 401
    assert client.post("/api/auth/dev", json={"tg_id": 1}).status_code == 404  # DEV_MODE o'chiq


def test_unauthorized_admin_blocked(client, user):
    for url in ("/api/admin/stats", "/api/admin/users", "/api/admin/templates", "/api/admin/payments", "/api/admin/admins", "/api/admin/logs"):
        assert user.get(url).status_code == 403, url
    assert client.get("/api/admin/stats").status_code == 401
    assert user.post("/api/admin/templates", data={"name": "x"}).status_code == 403
    assert user.get("/api/me").json()["is_admin"] is False


def test_admin_permissions(client, admin, user):
    r = admin.post("/api/admin/admins", json={"tg_id": 3001, "perms": ["users", "bogus"], "note": "yordamchi"})
    assert r.status_code == 200
    helper = Api(client, 3001, "Helper")
    assert helper.me["is_admin"] and not helper.me["is_super"] and helper.me["perms"] == ["users"]
    assert helper.get("/api/admin/users").status_code == 200
    assert helper.get("/api/admin/payments").status_code == 403
    assert helper.get("/api/admin/admins").status_code == 403
    assert helper.get("/api/admin/me").status_code == 200
    assert admin.get("/api/admin/admins").json()["list"][0]["super"] is True
    admin.delete("/api/admin/admins/3001")
    assert helper.get("/api/admin/users").status_code == 403


def test_template_crud_and_catalog(admin, user):
    t = add_template(admin, "Kino bot")
    assert t["has_main"] and t["has_env"] and t["features"] == ["Kino", "Qidiruv"]
    assert admin.post("/api/admin/templates", data={"name": "Xato"}, files={"main_py": ("main.py", b"def (:")}).status_code == 400
    cat = user.get("/api/templates").json()
    assert len(cat) == 1 and cat[0]["your_price"] == 0 and cat[0]["create_price"] == 5000
    r = admin.post(f"/api/admin/templates/{t['id']}", data={"name": "Kino 2", "description": "d", "features": "A", "create_price": 7000, "trial_days": 5, "monthly_price": 12000},
                   files={"main_py": ("main.py", SAMPLE_MAIN + b"\n# v2")})
    assert r.json()["version"] == 2 and r.json()["create_price"] == 7000
    assert admin.post(f"/api/admin/templates/{t['id']}/toggle").json()["hidden"] is True
    assert user.get("/api/templates").json() == []
    assert user.get(f"/api/templates/{t['id']}").status_code == 404
    admin.post(f"/api/admin/templates/{t['id']}/toggle")
    assert len(user.get("/api/templates").json()) == 1
    admin.delete(f"/api/admin/templates/{t['id']}")
    assert user.get("/api/templates").json() == []


def test_create_bot_free_then_paid(admin, user, fake_runner, tg):
    t = add_template(admin, create_price=5000, trial=3, monthly=10000)
    assert user.post("/api/bots", json={"template_id": t["id"], "token": "xato"}).status_code == 400
    assert user.post("/api/bots", json={"template_id": t["id"], "token": "999999999:" + "Z" * 35}).status_code == 400  # Telegram rad etdi
    r = user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A})
    assert r.status_code == 200, r.text
    b1 = user.get("/api/bots").json()[0]
    assert b1["status"] == "running" and b1["is_trial"] and b1["days_left"] in (2, 3)
    assert user.me["balance"] == 0 and user.get("/api/me").json()["free_bot_available"] is False
    env = [x[2] for x in fake_runner.log if x[0] == "start"][0]
    assert env["BOT_TOKEN"] == TOKEN_A and env["FOO"] == "bar" and env["OWNER_ID"] == 2001
    # token qayta ishlatilmaydi
    assert user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A}).status_code == 400
    # ikkinchi bot pullik: balans yo'q
    r = user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_B})
    assert r.status_code == 402 and len(user.get("/api/bots").json()) == 1
    topup(admin, user, 20000)
    assert user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_B}).status_code == 200
    assert user.get("/api/wallet").json()["balance"] == 15000
    assert user.get("/api/bots").json()[0]["status"] == "running"


def test_create_bot_runner_failure_refunds(admin, user, fake_runner, tg):
    t = add_template(admin, create_price=5000)
    fake_runner.fail = True
    assert user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A}).status_code == 200
    assert user.get("/api/bots").json() == []  # o'chirilgan
    assert user.get("/api/me").json()["free_bot_available"] is True  # bepul huquq qaytdi
    fake_runner.fail = False
    topup(admin, user, 6000)
    user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A})  # bepul
    fake_runner.fail = True
    user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_B})  # pullik, muvaffaqiyatsiz
    assert user.get("/api/wallet").json()["balance"] == 6000  # pul qaytdi
    titles = [n["title"] for n in user.get("/api/notifications").json()]
    assert "Bot ishga tushmadi" in titles


def test_my_bots_isolation_and_actions(client, admin, user, fake_runner, tg):
    t = add_template(admin, monthly=10000)
    user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A})
    bid = user.get("/api/bots").json()[0]["id"]
    other = Api(client, 2002, "Boshqa")
    assert other.get("/api/bots").json() == []
    for url in (f"/api/bots/{bid}", f"/api/bots/{bid}/logs"):
        assert other.get(url).status_code == 404
    for act in ("stop", "start", "restart", "extend", "delete"):
        assert other.post(f"/api/bots/{bid}/{act}").status_code == 404
    assert user.post(f"/api/bots/{bid}/stop").json()["status"] == "stopped" and bid not in fake_runner.running
    assert user.post(f"/api/bots/{bid}/start").json()["status"] in ("starting", "running")
    assert user.get(f"/api/bots/{bid}").json()["status"] == "running"
    assert user.post(f"/api/bots/{bid}/restart").status_code == 200
    assert user.get(f"/api/bots/{bid}/logs").json()["logs"] == f"log of {bid}"
    assert user.post(f"/api/bots/{bid}/extend").status_code == 402  # pul yo'q
    topup(admin, user, 10000)
    r = user.post(f"/api/bots/{bid}/extend").json()
    assert r["paid_until"] and not r["is_trial"] and user.get("/api/wallet").json()["balance"] == 0
    assert user.post(f"/api/bots/{bid}/delete").json()["deleted"] is True
    assert user.get("/api/bots").json() == []
    assert user.post(f"/api/bots/{bid}/nope").status_code == 404


def test_subscription_expiry_reminder_restart(admin, user, fake_runner, tg):
    t = add_template(admin, monthly=10000, trial=3)
    user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A})
    db = SessionLocal()
    bot = db.scalar(select(Bot))
    bid = bot.id
    # 1) eslatma
    bot.trial_until = utcnow() + timedelta(hours=20)
    db.commit()
    assert scheduler.tick()["reminded"] == 1 and scheduler.tick()["reminded"] == 0
    # 2) jarayon o'lib qolsa qayta ishga tushadi
    fake_runner.running.clear()
    assert scheduler.tick()["restarted"] == 1 and bid in fake_runner.running
    # 3) muddati tugasa to'xtaydi
    bot = db.get(Bot, bid)
    db.refresh(bot)
    bot.trial_until = utcnow() - timedelta(minutes=1)
    db.commit()
    assert scheduler.tick()["expired"] == 1
    assert user.get(f"/api/bots/{bid}").json()["status"] == "expired" and bid not in fake_runner.running
    assert user.post(f"/api/bots/{bid}/start").status_code == 402
    # 4) to'lovdan so'ng avtomatik ishga tushadi
    topup(admin, user, 10000)
    r = user.post(f"/api/bots/{bid}/extend")
    assert r.status_code == 200
    assert user.get(f"/api/bots/{bid}").json()["status"] == "running" and bid in fake_runner.running
    assert "Obuna tugadi" in [n["title"] for n in user.get("/api/notifications").json()]
    db.close()


def test_payments_flow(client, admin, user, tg):
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 50
    assert user.post("/api/payments", data={"amount": 100}, files={"receipt": ("c.png", png)}).status_code == 400  # kam
    assert user.post("/api/payments", data={"amount": 20000}, files={"receipt": ("c.txt", b"hello world")}).status_code == 400  # rasm emas
    r = user.post("/api/payments", data={"amount": 20000}, files={"receipt": ("c.png", png)})
    assert r.status_code == 200 and r.json()["status"] == "pending"
    pid = r.json()["id"]
    assert any(c[2].get("chat_id") == 1001 for c in tg.sent())  # admin xabardor qilindi
    assert admin.get("/api/admin/payments").json()[0]["amount"] == 20000
    assert admin.get(f"/api/admin/payments/{pid}/receipt").status_code == 200
    assert user.get(f"/api/payments/{pid}/receipt").status_code == 200
    assert Api(client, 2002).get(f"/api/payments/{pid}/receipt").status_code == 404
    assert admin.post(f"/api/admin/payments/{pid}/approve").json()["status"] == "approved"
    assert admin.post(f"/api/admin/payments/{pid}/approve").status_code == 400  # ikki marta emas
    assert user.get("/api/wallet").json()["balance"] == 20000
    r2 = user.post("/api/payments", data={"amount": 5000}, files={"receipt": ("c.png", png)}).json()
    assert admin.post(f"/api/admin/payments/{r2['id']}/reject", json={"reason": "Summa mos emas"}).json()["status"] == "rejected"
    assert user.get("/api/wallet").json()["balance"] == 20000
    assert [p["status"] for p in user.get("/api/payments").json()] == ["rejected", "approved"]
    kinds = [t["kind"] for t in user.get("/api/wallet").json()["transactions"]]
    assert kinds == ["topup"]


def test_referral_bonus(client, admin, tg, fake_runner):
    t = add_template(admin)
    inviter = Api(client, 2001, "Taklif")
    code = inviter.get("/api/referral").json()["code"]
    friend = Api(client, 2005, "Do'st", start_param="ref_" + code)
    assert inviter.get("/api/referral").json()["list"][0]["status"] == "pending"
    assert friend.get("/api/me").json()["balance"] == 0
    friend.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A})
    ref = inviter.get("/api/referral").json()
    assert ref["list"][0]["status"] == "paid" and ref["earned"] == 500 and inviter.get("/api/wallet").json()["balance"] == 500
    friend.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_B})  # pullik (balans yo'q) - ikkinchi marta bonus yo'q
    assert inviter.get("/api/wallet").json()["balance"] == 500
    admin.post("/api/admin/settings", json={"data": {"ref_bonus": "800"}})
    assert inviter.get("/api/referral").json()["bonus"] == 800
    # o'z-o'zini taklif qilish bonus bermaydi
    me_again = Api(client, 2001, "Taklif", start_param="ref_" + code)
    assert me_again.get("/api/referral").json()["list"][0]["name"] == "Do'st"


def test_support_tickets(client, admin, user, tg):
    t = user.post("/api/tickets", json={"subject": "Muammo", "text": "Botim ishlamayapti"}).json()
    assert t["messages"][0]["text"] == "Botim ishlamayapti"
    assert Api(client, 2002).get(f"/api/tickets/{t['id']}").status_code == 404
    assert admin.get("/api/admin/tickets").json()[0]["id"] == t["id"]
    r = admin.post(f"/api/admin/tickets/{t['id']}/reply", json={"text": "Tekshiramiz"}).json()
    assert r["status"] == "answered" and r["messages"][-1]["staff"] is True
    assert any("Murojaatingizga javob" in n["title"] for n in user.get("/api/notifications").json())
    assert user.post(f"/api/tickets/{t['id']}/reply", json={"text": "Rahmat"}).json()["status"] == "open"
    admin.post(f"/api/admin/tickets/{t['id']}/close")
    assert user.post(f"/api/tickets/{t['id']}/reply", json={"text": "yana"}).status_code == 400
    assert user.post("/api/notifications/read").status_code == 200
    assert user.get("/api/me").json()["unread"] == 0


def test_users_admin_block_balance(client, admin, user, tg):
    assert admin.get("/api/admin/users?q=Ali").json()[0]["tg_id"] == 2001
    assert admin.get("/api/admin/users?q=2001").json()[0]["first_name"] == "Ali"
    assert admin.get("/api/admin/users?q=nomavjud").json() == []
    uid = user.me["id"]
    assert admin.post(f"/api/admin/users/{uid}/balance", json={"delta": -5, "note": "x"}).status_code == 402
    assert admin.post(f"/api/admin/users/{uid}/balance", json={"delta": 0}).status_code == 400
    topup(admin, user, 3000)
    assert admin.get(f"/api/admin/users/{uid}").json()["balance"] == 3000
    assert admin.post(f"/api/admin/users/{uid}/block", json={"blocked": True}).json()["blocked"] is True
    assert user.get("/api/me").status_code == 403
    assert client.post("/api/auth/telegram", json={"init_data": init_data(2001)}).status_code == 403
    admin.post(f"/api/admin/users/{uid}/block", json={"blocked": False})
    assert user.get("/api/me").status_code == 200
    assert admin.post(f"/api/admin/users/{admin.me['id']}/block", json={"blocked": True}).status_code == 400  # super adminni bloklab bo'lmaydi


def test_admin_bots_manage(admin, user, fake_runner, tg):
    t = add_template(admin)
    user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A})
    bid = user.get("/api/bots").json()[0]["id"]
    row = admin.get("/api/admin/bots").json()[0]
    assert row["owner"]["tg_id"] == 2001 and row["status"] == "running"
    assert admin.post(f"/api/admin/bots/{bid}/stop").json()["status"] == "stopped"
    assert admin.post(f"/api/admin/bots/{bid}/restart").status_code == 200
    r = admin.post(f"/api/admin/bots/{bid}/extend", json={"days": 10}).json()
    assert r["paid_until"] and admin.get(f"/api/admin/bots/{bid}/logs").json()["logs"]
    assert admin.get("/api/admin/bots?status=stopped").json() == []


def test_broadcast(client, admin, tg, fake_runner):
    from app.workers import scheduler as s  # noqa: F401
    from app.services import broadcast
    users = [Api(client, 3100 + i, f"U{i}") for i in range(3)]
    t = add_template(admin)
    users[0].post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A})
    r = admin.post("/api/admin/broadcasts", data={"text": "<b>Salom</b>", "target": "all", "buttons": '[{"text":"Sayt","url":"https://x.uz"}]'})
    assert r.status_code == 200 and r.json()["total"] == 4  # 3 foydalanuvchi + admin
    bid = r.json()["id"]
    assert admin.post("/api/admin/broadcasts", data={"text": "x", "buttons": '[{"text":"a","url":"javascript:1"}]'}).status_code == 400
    assert admin.post("/api/admin/broadcasts", data={"text": ""}).status_code == 400
    assert admin.post(f"/api/admin/broadcasts/{bid}/preview").status_code == 200
    assert tg.sent()[-1][2]["chat_id"] == 1001
    tg.calls.clear()
    admin.post(f"/api/admin/broadcasts/{bid}/start")
    while broadcast.run_batch():
        if admin.get("/api/admin/broadcasts").json()[0]["status"] == "done":
            break
    done = admin.get("/api/admin/broadcasts").json()[0]
    assert done["status"] == "done" and done["sent"] == done["total"] == 4 and done["failed"] == 0
    first = tg.sent()[0][2]
    assert first["reply_markup"]["inline_keyboard"][0][0]["url"] == "https://x.uz" and first["parse_mode"] == "HTML"
    # shablon egalariga
    r = admin.post("/api/admin/broadcasts", data={"text": "Faqat bot egalari", "target": "template", "template_id": t["id"]}).json()
    assert r["total"] == 1
    # rasm bilan + to'xtatish / davom ettirish
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 60
    r = admin.post("/api/admin/broadcasts", data={"text": "Rasmli", "target": "all"}, files={"media": ("a.png", png)}).json()
    assert admin.post("/api/admin/broadcasts", data={"text": "x"}, files={"media": ("a.txt", b"matn matn matn")}).status_code == 400
    tg.calls.clear()
    admin.post(f"/api/admin/broadcasts/{r['id']}/start")
    admin.post(f"/api/admin/broadcasts/{r['id']}/stop")
    assert admin.get("/api/admin/broadcasts").json()[0]["status"] == "stopped"
    admin.post(f"/api/admin/broadcasts/{r['id']}/start")
    while admin.get("/api/admin/broadcasts").json()[0]["status"] != "done":
        broadcast.run_batch()
    photos = tg.sent("sendPhoto")
    assert len(photos) == 4 and photos[0][3] is not None and photos[1][3] is None and photos[1][2]["photo"] == "FID1"  # file_id qayta ishlatildi
    assert admin.post(f"/api/admin/broadcasts/{r['id']}/start").status_code == 400  # tugagan


def test_broadcast_blocked_user_counts_failed(client, admin, tg):
    from app.services import broadcast
    Api(client, 3200, "U")
    orig = tg.__class__.__call__

    def flaky(self, token, method, params=None, files=None, timeout=20):
        if method == "sendMessage" and params.get("chat_id") == 3200:
            raise telegram.TgError("Forbidden: bot was blocked by the user", 403)
        return orig(self, token, method, params, files, timeout)
    tg.__class__.__call__ = flaky
    try:
        bid = admin.post("/api/admin/broadcasts", data={"text": "x"}).json()["id"]
        admin.post(f"/api/admin/broadcasts/{bid}/start")
        while broadcast.run_batch():
            pass
    finally:
        tg.__class__.__call__ = orig
    d = admin.get("/api/admin/broadcasts").json()[0]
    assert d["status"] == "done" and d["failed"] == 1 and d["sent"] == 1


def test_forced_subscription(client, admin, user, tg):
    assert user.get("/api/forced").json() == []
    r = admin.post("/api/admin/forced", json={"chat": "https://t.me/mykanal"})
    assert r.status_code == 200 and r.json()["chat"] == "@mykanal" and r.json()["title"].startswith("Kanal")
    assert admin.post("/api/admin/forced", json={"chat": "@mykanal"}).status_code == 400  # dublikat
    tg.fail_chat.add("@yoq")
    assert admin.post("/api/admin/forced", json={"chat": "@yoq"}).status_code == 400
    assert user.get("/api/forced").json() == []  # a'zo
    tg.members[("@mykanal", 2001)] = "left"
    m = user.get("/api/forced").json()
    assert m[0]["chat"] == "@mykanal" and m[0]["url"] == "https://t.me/mykanal"
    # alohida bot uchun
    cid = r.json()["id"]
    assert admin.put(f"/api/admin/forced/{cid}", json={"chat": "@boshqa", "title": "B"}).json()["chat"] == "@boshqa"
    assert admin.get("/api/admin/forced").json()[0]["title"] == "B"
    assert admin.delete(f"/api/admin/forced/{cid}").status_code == 200 and admin.get("/api/admin/forced").json() == []


def test_forced_env_for_bot(admin, user, fake_runner, tg):
    t = add_template(admin)
    admin.post("/api/admin/forced", json={"chat": "@global"})
    user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A})
    bid = user.get("/api/bots").json()[0]["id"]
    admin.post("/api/admin/forced", json={"chat": "@faqat_shu", "bot_id": bid})
    user.post(f"/api/bots/{bid}/restart")
    env = [x[2] for x in fake_runner.log if x[0] == "start"][-1]
    assert env["FORCED_CHANNELS"] == "@global,@faqat_shu"


def test_stats_settings_logs(client, admin, user, tg, fake_runner):
    t = add_template(admin)
    user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A})
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 50
    p = user.post("/api/payments", data={"amount": 30000}, files={"receipt": ("c.png", png)}).json()
    s = admin.get("/api/admin/stats").json()
    assert s["users_total"] == 2 and s["users_today"] == 2 and s["bots_total"] == 1 and s["bots_running"] == 1 and s["bots_trial"] == 1
    assert s["payments_pending"] == 1 and s["payments_pending_sum"] == 30000 and s["income_total"] == 0 and len(s["series"]) == 14
    admin.post(f"/api/admin/payments/{p['id']}/approve")
    s = admin.get("/api/admin/stats").json()
    assert s["income_total"] == 30000 and s["income_today"] == 30000 and s["payments_pending"] == 0 and s["series"][-1]["income"] == 30000
    r = admin.post("/api/admin/card", json={"data": {"card_number": "8600 1111 2222 3333", "card_holder": "ALI V", "min": 2000}}).json()
    assert r["card_number"].startswith("8600") and user.get("/api/wallet").json()["card"]["card_holder"] == "ALI V"
    admin.post("/api/admin/settings", json={"data": {"platform_name": "MyFactory"}})
    assert user.get("/api/me").json()["platform_name"] == "MyFactory"
    assert admin.get("/api/admin/referrals").status_code == 200
    actions = [l["action"] for l in admin.get("/api/admin/logs").json()]
    assert "template-add" in actions and "payment-ok" in actions and "card-set" in actions
    assert user.post("/api/me/theme", json={"theme": "light"}).json()["theme"] == "light"
    assert user.post("/api/me/theme", json={"theme": "x"}).status_code == 400
    d = user.get("/api/dashboard").json()
    assert d["bots_total"] == 1 and d["templates"] == 1 and d["next_expiry"]["id"]


def test_token_encrypted_and_never_exposed(admin, user, fake_runner, tg):
    t = add_template(admin)
    user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A})
    db = SessionLocal()
    bot = db.scalar(select(Bot))
    assert TOKEN_A not in bot.token_enc and TOKEN_A not in str(user.get("/api/bots").json()) and TOKEN_A not in str(admin.get("/api/admin/bots").json())
    db.close()


def test_verify_init_data_unit():
    assert verify_init_data(init_data(7), BOT_TOKEN)["user"]["id"] == 7
    assert verify_init_data(init_data(7, start_param="ref_X"), BOT_TOKEN)["start_param"] == "ref_X"
