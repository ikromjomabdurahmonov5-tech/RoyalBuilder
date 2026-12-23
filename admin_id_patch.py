"""Bot yaratishda admin ID so'rash. Loyiha papkasida ishga tushiring: python admin_id_patch.py"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = "backend/app/"
EDITS = {}


def edit(path, old, new):
    EDITS.setdefault(path, []).append((old, new))


# ---------- baza ----------
M = APP + "models/__init__.py"
edit(M, '    token_enc: Mapped[str] = mapped_column(Text)\n',
     '    token_enc: Mapped[str] = mapped_column(Text)\n    admin_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)\n')

D = APP + "database/__init__.py"
edit(D, '    Base.metadata.create_all(engine)',
     '''    Base.metadata.create_all(engine)
    # eski bazaga yangi ustunni qo'shish
    if "admin_id" not in {c["name"] for c in inspect(engine).get_columns("bots")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE bots ADD COLUMN admin_id BIGINT"))''')
edit(D, 'from sqlalchemy import create_engine, event\n', 'from sqlalchemy import create_engine, event, inspect, text\n')

# ---------- xizmat ----------
S = APP + "services/botsvc.py"
edit(S, 'import logging\nimport threading\n', 'import logging\nimport re\nimport threading\n')
edit(S, 'EXT_DAYS = 30\n', '''EXT_DAYS = 30
# shablon .env ichida admin yozilishi mumkin bo'lgan nomlar
ONE_ADMIN_KEYS = ("ADMIN_ID", "OWNER_ID", "ADMIN", "ADMIN_USER_ID")
MANY_ADMIN_KEYS = ("ADMIN_IDS", "ADMINS", "SUPER_ADMIN_IDS")
''')
edit(S, '    env = parse_env(tpl_dir(tpl.id) / ".env")\n',
     '''    env = parse_env(tpl_dir(tpl.id) / ".env")
    admin = bot.admin_id or owner.tg_id
    ids = [str(admin)]
    for key in (*ONE_ADMIN_KEYS, *MANY_ADMIN_KEYS, "SUPER_ADMIN_ID"):
        ids += re.findall(r"\\d{5,}", env.get(key, ""))
    all_admins = ",".join(dict.fromkeys(ids))
    env.update({key: all_admins for key in MANY_ADMIN_KEYS if key in env})
    env.update({key: admin for key in ONE_ADMIN_KEYS if key in env})
''')
edit(S, '"OWNER_ID": owner.tg_id, "ADMIN_ID": owner.tg_id,', '"OWNER_ID": admin, "ADMIN_ID": admin, "ADMIN_IDS": all_admins,')
edit(S, 'def create_bot(db, user: User, template_id: int, token: str) -> Bot:\n',
     'def create_bot(db, user: User, template_id: int, token: str, admin_id: int | None = None) -> Bot:\n')
edit(S, 'token_enc=encrypt(token), token_hash=th,', 'token_enc=encrypt(token), token_hash=th, admin_id=admin_id or user.tg_id,')

# ---------- Telegram bot ----------
H = APP + "bot/handlers.py"
edit(H, 'class Create(StatesGroup):\n    token = State()\n', 'class Create(StatesGroup):\n    admin = State()\n    token = State()\n')
edit(H, '    await state.set_state(Create.token)\n    await state.update_data(template_id=tid)\n    await show(cb, "🔑 @BotFather da yangi bot yarating va <b>tokenini</b> shu yerga yuboring.\\n\\nBekor qilish: /cancel")\n',
     '''    await state.set_state(Create.admin)
    await state.update_data(template_id=tid)
    await show(cb, "👤 Botda kim admin bo'lsin? Uning <b>Telegram ID raqamini</b> yuboring.\\n\\n"
                   f"Sizning ID raqamingiz: <code>{cb.from_user.id}</code>\\n\\nBekor qilish: /cancel")


@router.message(Create.admin, F.text, ~F.text.startswith("/"), ~F.text.in_(MENU_TEXTS))
async def make_admin(m: Message, state: FSMContext):
    value = m.text.strip()
    if not (value.isascii() and value.isdigit() and 5 <= len(value) <= 15):
        return await m.answer("⚠️ ID faqat raqamlardan iborat bo'ladi, masalan: 123456789. Qayta yuboring yoki /cancel.")
    await state.update_data(admin_id=int(value))
    await state.set_state(Create.token)
    await m.answer("🔑 Endi @BotFather da yangi bot yarating va <b>tokenini</b> shu yerga yuboring.\\n\\nBekor qilish: /cancel")
''')
edit(H, 'botsvc.create_bot(db, db.get(User, uid), data["template_id"], token)',
     'botsvc.create_bot(db, db.get(User, uid), data["template_id"], token, data.get("admin_id"))')

# ---------- Web App ----------
edit(APP + "schemas/__init__.py", 'class CreateBotIn(BaseModel):\n    template_id: int\n    token: str\n',
     'class CreateBotIn(BaseModel):\n    template_id: int\n    token: str\n    admin_id: int | None = Field(None, ge=10000, le=999999999999999)\n')
edit(APP + "api/user.py", 'botsvc.create_bot(db, user, body.template_id, body.token)',
     'botsvc.create_bot(db, user, body.template_id, body.token, body.admin_id)')
J = "frontend/src/app.js"
edit(J, '<label>BotFather tokeni</label>',
     '<label>Admin Telegram ID</label>\n  <input name="admin_id" required inputmode="numeric" pattern="[0-9]{5,15}" value="${S.me.tg_id}">\n  <label>BotFather tokeni</label>')
edit(J, 'token: f.elements.token.value.trim() }', 'token: f.elements.token.value.trim(), admin_id: +f.elements.admin_id.value }')

# ---------- namuna shablon ----------
E = "samples/echo_bot/main.py"
edit(E, 'OWNER = int(os.environ.get("OWNER_ID", "0"))\n',
     'ADMINS = {int(x) for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()}\n')
edit(E, 'if m.from_user.id == OWNER else', 'if m.from_user.id in ADMINS else')

MIGRATION = '''"""bots.admin_id"""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "admin_id" not in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("bots")}:
        op.add_column("bots", sa.Column("admin_id", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("bots", "admin_id")
'''


def main():
    result = {}
    for rel, edits in EDITS.items():
        path = ROOT / rel
        if not path.exists():
            sys.exit(f"Fayl topilmadi: {rel}. Skriptni loyiha papkasiga qo'ying.")
        raw = path.read_bytes().decode("utf-8-sig")
        crlf = "\r\n" in raw
        src = raw.replace("\r\n", "\n")
        for old, new in edits:
            if new in src:
                continue  # oldin o'zgartirilgan
            if src.count(old) != 1:
                sys.exit(f"Kod mos kelmadi: {rel}\n{old}\nHech narsa o'zgartirilmadi.")
            src = src.replace(old, new)
        result[path] = src.replace("\n", "\r\n") if crlf else src
    backup = ROOT / "backup_admin_id"
    for path, src in result.items():
        copy = backup / path.relative_to(ROOT)
        if not copy.exists():
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, copy)
        path.write_bytes(src.encode("utf-8"))
    (ROOT / "migrations/versions/0002_bot_admin_id.py").write_text(MIGRATION, "utf-8")
    print("Tayyor! Eski fayllar backup_admin_id papkasida.")


if __name__ == "__main__":
    main()
