import os
import time

from app.services import runner
from app.services.runner import ProcessRunner, tpl_dir

from .conftest import TOKEN_A, add_template

MAIN = b"import os, time\nprint('hello', os.environ.get('BOT_TOKEN','')[:5], 'leak', os.environ.get('SECRET_KEY'), os.environ.get('LEAK_TEST'), flush=True)\ntime.sleep(60)\n"


def _wait(cond, sec=8):
    end = time.time() + sec
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.2)
    return False


def test_process_runner_isolated_env():
    os.environ["LEAK_TEST"] = "supersecret"

    class T:
        id, version = 777, 1
    d = tpl_dir(777)
    d.mkdir(parents=True, exist_ok=True)
    (d / "main.py").write_bytes(MAIN)
    r = ProcessRunner()
    r.start(5, T, {"BOT_TOKEN": "12345:abc", "X": "1"})
    assert _wait(lambda: r.is_running(5) and "hello" in r.logs(5))
    log = r.logs(5)
    assert "hello 12345" in log and "supersecret" not in log and "leak None None" in log  # backend sirlari bot muhitiga o'tmaydi
    r.stop(5)
    assert not r.is_running(5)
    r.start(5, T, {"BOT_TOKEN": "12345:abc"})  # qayta ishga tushish
    assert r.is_running(5)
    r.remove(5)
    assert not r.is_running(5)


def test_real_runner_end_to_end(admin, user, tg):
    runner.set_runner(None)  # BOT_RUNTIME=process -> haqiqiy ProcessRunner
    t = add_template(admin, main=MAIN)
    assert user.post("/api/bots", json={"template_id": t["id"], "token": TOKEN_A}).status_code == 200
    b = user.get("/api/bots").json()[0]
    bid = b["id"]
    assert b["status"] == "running"
    assert _wait(lambda: "hello 11111" in user.get(f"/api/bots/{bid}/logs").json()["logs"])
    assert user.post(f"/api/bots/{bid}/stop").json()["status"] == "stopped"
    assert not runner.get_runner().is_running(bid)
    assert user.post(f"/api/bots/{bid}/start").status_code == 200
    assert _wait(lambda: runner.get_runner().is_running(bid))
    assert user.post(f"/api/bots/{bid}/delete").status_code == 200
    assert not runner.get_runner().is_running(bid)
    runner.set_runner(None)
