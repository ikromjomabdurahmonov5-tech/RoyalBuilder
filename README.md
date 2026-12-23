# 🤖 Bot Factory

Foydalanuvchilar tayyor shablonlardan o'z Telegram botlarini yaratadigan platforma: **Telegram Main Bot** + **premium Web App** + **Super Admin panel** (FastAPI, Aiogram 3, SQLAlchemy 2, Alembic, PostgreSQL, Redis, Docker).

## Tarkib
```
backend/app/   api/ (foydalanuvchi API) · admin/ (admin API) · bot/ (asosiy bot) · services/ (billing, botlar, runner, reklama)
               models/ · schemas/ · database/ · workers/ (obuna + reklama ishchilari) · security/ (initData, token, shifrlash)
backend/tests/ 33 ta avtomatik test      frontend/  Web App (public/index.html, public/admin.html, src/*)
migrations/ + alembic.ini                docker/ + docker-compose.yml     samples/echo_bot/  namuna shablon
```

## Tez ishga tushirish (Docker, tavsiya)
1. `cp .env.example .env` va to'ldiring: `MAIN_BOT_TOKEN`, `MAIN_BOT_USERNAME`, `SUPER_ADMIN_IDS` (sizning Telegram ID), `WEBAPP_URL` (**HTTPS** domen), `POSTGRES_PASSWORD`.
2. `docker compose up -d --build` — baza migratsiyasi (`alembic upgrade head`), namuna «Echo bot» shabloni, API (8000), asosiy bot avtomatik ishga tushadi.
3. Domeningizni reverse-proxy (Caddy/Nginx, HTTPS) orqali `api:8000` ga yo'naltiring. Telegram Web App faqat HTTPS bilan ishlaydi.
4. @BotFather da asosiy botga: `/setdomain` (ixtiyoriy) va menyu tugmasi shart emas — Web App tugmasi botning o'zida bor.
5. Botga `/start` yozing. Admin ID bo'lsangiz menyuda «🛠 Admin panel» tugmasi chiqadi.

## Lokal ishga tushirish (Windows 11 / Python 3.12+, Dockersiz sinov)
```
python -m venv .venv && .venv\Scripts\activate
pip install -r backend/requirements.txt
copy .env.example .env      (MAIN_BOT_TOKEN, SUPER_ADMIN_IDS ... ni to'ldiring; EMBED_BOT=1)
cd backend
python -m app.seed          (namuna shablon)
python -m uvicorn app.main:app --port 8000
```
SQLite ishlatiladi, asosiy bot API ichida polling bilan ishlaydi. Docker bo'lmasa foydalanuvchi botlari **izolyatsiyasiz oddiy jarayon** sifatida ishlaydi (admin panelda ogohlantirish chiqadi — faqat sinov uchun!).
Brauzerda Telegramsiz ko'rish: `.env` ga `DEV_MODE=1`, so'ng `http://localhost:8000/?dev=SIZNING_ID` va `/admin?dev=SIZNING_ID` (**faqat lokalda**).
Web App ni Telegramda sinash uchun HTTPS tunnel kerak (masalan `cloudflared tunnel --url http://localhost:8000`) va `WEBAPP_URL` ga shu manzil yoziladi.

## Qanday ishlaydi
- **Bot yaratish:** shablon → BotFather tokeni → `getMe` bilan tekshiruv → birinchi bot bepul / keyingilari admin narxida → bot konteynerda ishga tushadi. Ishga tushmasa pul va bepul huquq avtomatik qaytadi.
- **Shablon (admin yuklaydi):** `main.py` (sintaksis tekshiriladi), `requirements.txt`, `.env`. Bot ichida `BOT_TOKEN`, `OWNER_ID`/`ADMIN_ID`, `BOT_ID`, `PLATFORM_NAME`, `FORCED_CHANNELS` va `.env` qiymatlari muhit o'zgaruvchisi sifatida mavjud. Namuna: `samples/echo_bot`.
- **Obuna:** sinov muddati → oylik obuna (30 kun, balansdan). Tugashiga 48 soat qolganda eslatma, tugaganda bot avtomatik to'xtaydi, to'lovdan (uzaytirishdan) keyin avtomatik qayta ishga tushadi. Jarayon o'lib qolsa 3 martagacha avtomatik qayta ishga tushiriladi.
- **To'lov:** foydalanuvchi chek rasmini yuboradi (bot yoki Web App) → admin tasdiqlaydi/rad etadi → balans to'ladi, foydalanuvchiga Telegramda xabar boradi. Barcha operatsiyalar `transactions` jadvalida.
- **Referal:** taklif qilingan do'st **birinchi botini yaratganda** taklif qiluvchiga bonus (boshlang'ich 500 so'm, adminda o'zgaradi).
- **Majburiy obuna:** platforma bo'yicha (asosiy bot + Web App tekshiradi) yoki alohida bot uchun (`FORCED_CHANNELS` sifatida botga uzatiladi, o'zgarish botni qayta ishga tushirgandan keyin kuchga kiradi). Asosiy bot kanalda **admin** bo'lishi kerak.
- **Reklama:** matn/rasm/video, inline tugmalar, preview (o'zingizga), boshlash/to'xtatish/davom ettirish, statistika; hammaga yoki tanlangan shablon egalariga. Soniyasiga ~25 xabar.
- **Adminlar:** Super Admin `.env` da; qo'shimcha adminlarga bo'limlar bo'yicha ruxsat (stats, templates, users, bots, broadcast, forced, payments, support, settings). Har bir endpoint ruxsatni backendda tekshiradi.

## Xavfsizlik
- Web App `initData` serverda HMAC bilan tekshiriladi (24 soatdan eski/soxta rad etiladi), keyin imzolangan sessiya tokeni beriladi.
- Bot tokenlari bazada **Fernet bilan shifrlangan**, API javoblarida hech qachon qaytmaydi; konteynerga `--env-file` (0600) orqali beriladi.
- Foydalanuvchi faqat o'z botlari/to'lovlari/murojaatlariga kira oladi (boshqaning IDsi → 404).
- Har bir bot: alohida konteyner, `--cpus`, `--memory`, `--pids-limit`, `--cap-drop ALL`, `no-new-privileges`, `--read-only`, alohida volume.
- ⚠️ `api` konteyneri Docker soketiga (`/var/run/docker.sock`) ulanadi — bu host ustidan keng huquq beradi. Productionda `tecnativa/docker-socket-proxy` orqali cheklang yoki botlarni alohida serverda ishga tushiring. Admin yuklagan kod **ishonchli** deb hisoblanadi (u botlar konteynerida ishlaydi, backendda emas).
- So'rovlar tezligi cheklangan (Redis bo'lsa Redisda, bo'lmasa xotirada).

## Testlar
`cd backend && python -m pytest -q` → **33 test**: DB, API, initData, katalog, bot yaratish (bepul/pullik/xato/qaytarish), egalik izolyatsiyasi, obuna muddati/eslatma/qayta ishga tushirish, to'lovlar, referal, support, admin huquqlari (ruxsatsiz kirish 403), reklama, majburiy obuna, statistika; **haqiqiy aiogram Dispatcher** orqali `/start`, barcha menyu tugmalari, bot yaratish/boshqarish/to'lov/murojaat oqimlari; haqiqiy jarayon sifatida bot ishga tushirish va muhit izolyatsiyasi.

## Nima sinalgan va nima SINALMAGAN (halol hisobot)
| | Holat |
|---|---|
| API, DB (SQLite), migratsiya (up/down/check), biznes mantiq, huquqlar | ✅ avtomatik testlar |
| Asosiy bot handlerlari (haqiqiy aiogram, soxta Telegram sessiyasi) | ✅ avtomatik testlar |
| Web App barcha sahifalar va formalar (jsdom + jonli server) | ✅ xatosiz renderlandi, formalar ishladi |
| Haqiqiy Telegram serveri bilan ishlash (getMe, getChatMember, sendMessage, polling) | ⚠️ sinalmagan — tokeningiz kerak; Telegram chaqiruvlari testda almashtirilgan |
| Docker konteyner runner (build/run/limits) | ⚠️ sinalmagan — sandboxda Docker yo'q; kod yozilgan, `docker compose up` bilan tekshiring |
| PostgreSQL / Redis | ⚠️ sinalmagan (SQLite va xotira ishlatilgan); modellar umumiy turlarda, migratsiya SQLite'da tekshirilgan |
| Real brauzer/Telegram ichida ko'rinish va mobil moslik | ⚠️ ko'z bilan tekshirilmagan; CSS responsive (820px breakpoint, bottom navigation) yozilgan, jsdom layout hisoblamaydi |

Birinchi ishga tushirishda `GET /api/health` va admin Dashboard dagi ogohlantirishlarni tekshiring.
