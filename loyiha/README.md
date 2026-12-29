# Loyiha tuzilishi

    bot/        Telegram bot (main.py, handlers.py, admin_panel.py)
    backend/    API, baza, servislar, workerlar, testlar
    frontend/   Web App (public/ va src/)

`.env` faylini va eski `data/` papkasini (bo'lsa) shu ildiz papkaga qo'ying.

## Ishga tushirish

    cd backend
    pip install -r requirements.txt
    uvicorn app.main:app

`.env` da MAIN_BOT_TOKEN bo'lsa, bot ham birga ishga tushadi (EMBED_BOT=1).
Botni alohida ishga tushirish: EMBED_BOT=0 qiling va backend/ ichida `python -m app.bot.main`.

`bot/` papkasi backend kodidan foydalanadi, shuning uchun uchala papka yonma-yon tursin.
