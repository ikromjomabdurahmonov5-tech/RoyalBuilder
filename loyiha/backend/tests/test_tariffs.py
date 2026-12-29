from app.database import SessionLocal
from app.models import Bot, BotTemplate, User
from app.services import tariffs

from .conftest import TOKEN_A, add_template, topup


def test_buy_tariff(admin, user, fake_runner):
    tid = add_template(admin)["id"]
    with SessionLocal() as db:
        db.get(BotTemplate, tid).tariffs = tariffs.parse(tariffs.STANDARD)
        db.commit()
    assert user.post("/api/bots", json={"template_id": tid, "token": TOKEN_A}).status_code == 200
    topup(admin, user, 35000)
    with SessionLocal() as db:
        bot = db.query(Bot).one()
        tariffs.buy(db, bot.owner_id, bot.id, 2, 35000)
        assert db.get(User, bot.owner_id).balance == 0
    env = fake_runner.log[-1][2]
    assert env["TARIFF_NAME"].startswith("💎") and env["FEAT_WEB"] == "0"
