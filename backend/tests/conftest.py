import hashlib
import hmac
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlencode

TMP = tempfile.mkdtemp(prefix="bf-test-")
BOT_TOKEN = "123456789:AAH" + "x" * 32
os.environ.update(DATA_DIR=TMP, DATABASE_URL=f"sqlite:///{TMP}/t.db", MAIN_BOT_TOKEN=BOT_TOKEN, MAIN_BOT_USERNAME="mainbot",
                  SUPER_ADMIN_IDS="1001", WEBAPP_URL="https://example.com", SYNC_TASKS="1", EMBED_BOT="0", RUN_WORKERS="0",
                  BOT_RUNTIME="process", SECRET_KEY="test-secret", DEV_MODE="0")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import runner, telegram  # noqa: E402

TOKEN_A = "111111111:" + "A" * 35
TOKEN_B = "222222222:" + "B" * 35
TOKEN_C = "333333333:" + "C" * 35


def init_data(tg_id, name="Test", start_param="", token=BOT_TOKEN, auth_date=None):
    f = {"auth_date": str(auth_date or int(time.time())), "query_id": "q1", "user": json.dumps({"id": tg_id, "first_name": name, "username": f"u{tg_id}"})}
    if start_param:
        f["start_param"] = start_param
    check = "\n".join(f"{k}={v}" for k, v in sorted(f.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    f["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(f)


class FakeRunner:
    name, isolated = "fake", True

    def __init__(self):
        self.running, self.log, self.fail = set(), [], False

    def start(self, bot_id, tpl, env):
        if self.fail:
            raise runner.RunnerError("sinov xatosi")
        self.running.add(bot_id)
        self.log.append(("start", bot_id, env))

    def stop(self, bot_id):
        self.running.discard(bot_id)
        self.log.append(("stop", bot_id))

    def remove(self, bot_id):
        self.running.discard(bot_id)
        self.log.append(("remove", bot_id))

    def is_running(self, bot_id):
        return bot_id in self.running

    def logs(self, bot_id, n=100):
        return f"log of {bot_id}"


class FakeTG:
    """Telegram HTTP API o'rniga: barcha so'rovlar yozib boriladi."""

    def __init__(self):
        self.calls, self.members, self.fail_chat = [], {}, set()

    def __call__(self, token, method, params=None, files=None, timeout=20):
        self.calls.append((token, method, params or {}, files))
        if method == "getMe":
            if token.startswith("999"):
                raise telegram.TgError("Unauthorized", 401)
            return {"id": int(token.split(":")[0]), "username": "bot_" + token[:3], "first_name": "Bot " + token[:3]}
        if method == "getChatMember":
            return {"status": self.members.get((params["chat_id"], params["user_id"]), "member")}
        if method == "getChat":
            if params["chat_id"] in self.fail_chat:
                raise telegram.TgError("chat not found", 400)
            return {"title": "Kanal " + str(params["chat_id"])}
        if method in ("sendPhoto", "sendVideo"):
            return {"photo": [{"file_id": "FID1"}], "video": {"file_id": "FID1"}}
        return {"message_id": 1}

    def sent(self, method="sendMessage"):
        return [c for c in self.calls if c[1] == method]


@pytest.fixture(autouse=True)
def fresh_db():
    from app.services import limits
    limits._mem.clear()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def tg(monkeypatch):
    f = FakeTG()
    monkeypatch.setattr(telegram, "call", f)
    return f


@pytest.fixture
def fake_runner():
    r = FakeRunner()
    runner.set_runner(r)
    yield r
    runner.set_runner(None)


@pytest.fixture
def client():
    return TestClient(app)


class Api:
    def __init__(self, client, tg_id, name="Test", start_param=""):
        self.c, self.tg_id = client, tg_id
        r = client.post("/api/auth/telegram", json={"init_data": init_data(tg_id, name, start_param)})
        assert r.status_code == 200, r.text
        self.h = {"Authorization": "Bearer " + r.json()["token"]}
        self.me = r.json()["user"]

    def get(self, url, **kw):
        return self.c.get(url, headers=self.h, **kw)

    def post(self, url, **kw):
        return self.c.post(url, headers=self.h, **kw)

    def put(self, url, **kw):
        return self.c.put(url, headers=self.h, **kw)

    def delete(self, url, **kw):
        return self.c.delete(url, headers=self.h, **kw)


@pytest.fixture
def user(client, tg):
    return Api(client, 2001, "Ali")


@pytest.fixture
def admin(client, tg):
    return Api(client, 1001, "Boss")


SAMPLE_MAIN = b"import os, time\nprint('hello', os.environ.get('BOT_TOKEN','')[:5], flush=True)\ntime.sleep(30)\n"


def add_template(admin, name="Kino bot", create_price=5000, trial=3, monthly=10000, hidden=False, main=SAMPLE_MAIN):
    files = {"main_py": ("main.py", main), "requirements": ("requirements.txt", b""), "env_file": (".env", b"FOO=bar\n")}
    r = admin.post("/api/admin/templates", data={"name": name, "description": "Tavsif", "features": "Kino, Qidiruv", "create_price": create_price,
                                                 "trial_days": trial, "monthly_price": monthly, "hidden": str(hidden).lower()}, files=files)
    assert r.status_code == 200, r.text
    return r.json()


def topup(admin, user, amount):
    r = admin.post(f"/api/admin/users/{user.me['id']}/balance", json={"delta": amount, "note": "test"})
    assert r.status_code == 200, r.text
