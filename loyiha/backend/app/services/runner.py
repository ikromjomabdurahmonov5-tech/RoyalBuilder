"""Foydalanuvchi botlarini izolyatsiyalangan muhitda ishga tushirish.
DockerRunner: har bir bot alohida konteynerda (CPU/RAM/PID cheklovi, read-only, cap-drop ALL).
ProcessRunner: Docker bo'lmagan lokal sinov uchun oddiy jarayon (IZOLYATSIYA YO'Q, faqat dev)."""
import io
import logging
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from pathlib import Path

import psutil

from ..config import settings

log = logging.getLogger("runner")
DOCKERFILE = """FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN useradd -m -u 10001 bot && mkdir /data && chown bot /data
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY main.py .
USER bot
WORKDIR /data
CMD ["python", "/app/main.py"]
"""


class RunnerError(Exception):
    pass


def tpl_dir(tpl_id: int) -> Path:
    return settings.DATA_DIR / "templates" / str(tpl_id)


class DockerRunner:
    name = "docker"
    isolated = True
    _locks: dict = {}

    @staticmethod
    def _run(args, input=None, timeout=60):
        try:
            return subprocess.run(["docker", *args], input=input, capture_output=True, timeout=timeout)
        except FileNotFoundError:
            raise RunnerError("Docker o'rnatilmagan")
        except subprocess.TimeoutExpired:
            raise RunnerError("Docker javob bermadi (vaqt tugadi)")

    @staticmethod
    def cname(bot_id):
        return f"bf-bot-{bot_id}"

    def ensure_image(self, tpl) -> str:
        tag = f"bf-tpl-{tpl.id}-v{tpl.version}"
        lock = self._locks.setdefault(tpl.id, threading.Lock())
        with lock:
            if self._run(["image", "inspect", tag]).returncode == 0:
                return tag
            d = tpl_dir(tpl.id)
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w") as t:
                def add(name, data):
                    ti = tarfile.TarInfo(name)
                    ti.size = len(data)
                    t.addfile(ti, io.BytesIO(data))
                add("Dockerfile", DOCKERFILE.encode())
                add("main.py", (d / "main.py").read_bytes())
                req = d / "requirements.txt"
                add("requirements.txt", req.read_bytes() if req.exists() else b"")
            r = self._run(["build", "-t", tag, "-"], input=buf.getvalue(), timeout=900)
            if r.returncode != 0:
                raise RunnerError("Image qurilmadi: " + r.stderr.decode("utf-8", "replace")[-400:])
        return tag

    def start(self, bot_id, tpl, env):
        tag = self.ensure_image(tpl)
        name = self.cname(bot_id)
        self._run(["rm", "-f", name])
        fd, path = tempfile.mkstemp(prefix="bf-env-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write("".join(f"{k}={str(v).replace(chr(10), ' ')}\n" for k, v in env.items()))
            os.chmod(path, 0o600)
            r = self._run(["run", "-d", "--name", name, "--env-file", path, "--cpus", settings.BOT_CPU,
                           "--memory", settings.BOT_MEMORY, "--memory-swap", settings.BOT_MEMORY, "--pids-limit", settings.BOT_PIDS,
                           "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only", "--tmpfs", "/tmp:rw,size=64m",
                           "-v", f"bf-data-{bot_id}:/data", "--restart", "on-failure:3", "--label", "bf=1", tag])
        finally:
            Path(path).unlink(missing_ok=True)
        if r.returncode != 0:
            raise RunnerError("Konteyner ishga tushmadi: " + r.stderr.decode("utf-8", "replace")[-300:])

    def stop(self, bot_id):
        self._run(["stop", "-t", "10", self.cname(bot_id)], timeout=40)

    def remove(self, bot_id):
        self._run(["rm", "-f", self.cname(bot_id)])
        self._run(["volume", "rm", "-f", f"bf-data-{bot_id}"])

    def is_running(self, bot_id) -> bool:
        r = self._run(["inspect", "-f", "{{.State.Running}}", self.cname(bot_id)], timeout=15)
        return r.returncode == 0 and r.stdout.strip() == b"true"

    def logs(self, bot_id, n=100) -> str:
        r = self._run(["logs", "--tail", str(n), self.cname(bot_id)], timeout=20)
        return (r.stdout + r.stderr).decode("utf-8", "replace")[-6000:] or "(log bo'sh)"


class ProcessRunner:
    name = "process"
    isolated = False
    _procs: dict = {}

    @staticmethod
    def inst(bot_id) -> Path:
        d = settings.DATA_DIR / "instances" / str(bot_id)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _pid(self, bot_id):
        p = self._procs.get(bot_id)
        if p:
            return p.pid
        f = self.inst(bot_id) / "pid"
        return int(f.read_text()) if f.exists() and f.read_text().strip().isdigit() else None

    def is_running(self, bot_id) -> bool:
        pid = self._pid(bot_id)
        try:
            return bool(pid) and psutil.pid_exists(pid) and psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
        except psutil.Error:
            return False

    def ensure_libs(self, tpl):
        """Shablonning requirements.txt kutubxonalarini o'rnatadi (har versiya uchun bir marta)."""
        src = tpl_dir(tpl.id)
        req, libs = src / "requirements.txt", src / f"libs_v{tpl.version}"
        if not req.exists() or not req.read_text("utf-8-sig", "replace").strip():
            return None
        if not (libs / ".ok").exists():
            r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--target", str(libs), "-r", str(req)], capture_output=True, timeout=600)
            if r.returncode != 0:
                raise RunnerError("Kutubxonalar o'rnatilmadi: " + r.stderr.decode("utf-8", "replace")[-250:])
            (libs / ".ok").write_text("ok")
        return libs

    def start(self, bot_id, tpl, env):
        self.stop(bot_id)
        libs = self.ensure_libs(tpl)
        d, src = self.inst(bot_id), tpl_dir(tpl.id)
        shutil.copy2(src / "main.py", d / "main.py")
        keep = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP", "HOME", "USERPROFILE", "LANG") if k in os.environ}
        full = {**keep, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "guard"), "CHECK_TOKEN": settings.MAIN_BOT_TOKEN, **{k: str(v) for k, v in env.items()}}
        if libs:
            full["PYTHONPATH"] += os.pathsep + str(libs.resolve())
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        with open(d / "bot.log", "ab") as lf:
            p = subprocess.Popen([sys.executable, "main.py"], cwd=str(d), env=full, stdin=subprocess.DEVNULL, stdout=lf, stderr=subprocess.STDOUT, **kw)
        self._procs[bot_id] = p
        (d / "pid").write_text(str(p.pid))
        time.sleep(4)  # darhol o'chib qolsa, "ishlayapti" demaymiz
        if p.poll() is not None:
            raise RunnerError("Bot darhol to'xtadi: " + self.logs(bot_id, 5)[-250:])
        if (src / "web.py").exists() and full.get("FEAT_WEB") == "1":
            shutil.copy2(src / "web.py", d / "web.py")
            with open(d / "web.log", "ab") as lf:
                w = subprocess.Popen([sys.executable, "web.py"], cwd=str(d), env={**full, "PORT": str(9000 + bot_id)}, stdin=subprocess.DEVNULL, stdout=lf, stderr=subprocess.STDOUT, **kw)
            (d / "webpid").write_text(str(w.pid))

    def _stop_web(self, bot_id):
        f = self.inst(bot_id) / "webpid"
        if not f.exists():
            return
        try:
            w = psutil.Process(int(f.read_text()))
            if "web.py" in w.cmdline():
                for x in [*w.children(recursive=True), w]:
                    x.kill()
        except (psutil.Error, ValueError):
            pass
        f.unlink(missing_ok=True)

    def stop(self, bot_id):
        self._stop_web(bot_id)
        pid = self._pid(bot_id)
        self._procs.pop(bot_id, None)
        if not pid:
            return
        try:
            proc = psutil.Process(pid)
            kids = proc.children(recursive=True)
            for x in [proc, *kids]:
                x.terminate()
            _, alive = psutil.wait_procs([proc, *kids], timeout=5)
            for x in alive:
                x.kill()
        except psutil.Error:
            pass
        (self.inst(bot_id) / "pid").unlink(missing_ok=True)

    def remove(self, bot_id):
        self.stop(bot_id)
        shutil.rmtree(self.inst(bot_id), ignore_errors=True)

    def logs(self, bot_id, n=100) -> str:
        f = self.inst(bot_id) / "bot.log"
        if not f.exists():
            return "(log bo'sh)"
        return "\n".join(f.read_text("utf-8", "replace").splitlines()[-n:])[-6000:] or "(log bo'sh)"


_runner = None


def get_runner():
    global _runner
    if _runner is None:
        mode = settings.RUNTIME
        if mode == "auto":
            ok = False
            if shutil.which("docker"):
                try:
                    ok = subprocess.run(["docker", "info"], capture_output=True, timeout=10).returncode == 0
                except Exception:
                    ok = False
            mode = "docker" if ok else "process"
        _runner = DockerRunner() if mode == "docker" else ProcessRunner()
        if not _runner.isolated:
            log.warning("DIQQAT: Docker topilmadi, botlar izolyatsiyasiz jarayon sifatida ishlaydi (faqat sinov uchun)")
    return _runner


def set_runner(r):
    global _runner
    _runner = r
