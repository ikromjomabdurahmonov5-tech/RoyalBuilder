# bot_runtime

Foydalanuvchi botlarini ishga tushirish kodi: `backend/app/services/runner.py`.

- **DockerRunner** — har bir bot alohida konteynerda (`--cpus`, `--memory`, `--pids-limit`, `--cap-drop ALL`,
  `no-new-privileges`, `--read-only`, alohida `/data` volume). Token `--env-file` orqali (0600, darhol o'chiriladi), `docker inspect` argumentlarida ko'rinmaydi.
- **ProcessRunner** — Docker bo'lmagan lokal sinov uchun (IZOLYATSIYASIZ). Admin panelda ogohlantirish chiqadi.

Shablon konvensiyasi (admin yuklaydigan `main.py`): `BOT_TOKEN`, `OWNER_ID`/`ADMIN_ID`, `BOT_ID`, `PLATFORM_NAME`, `FORCED_CHANNELS`
va shablon `.env` dagi qiymatlar muhit o'zgaruvchisi sifatida beriladi. Namuna: `samples/echo_bot/`.
