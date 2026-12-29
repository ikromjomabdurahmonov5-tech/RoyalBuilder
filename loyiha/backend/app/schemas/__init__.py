from pydantic import BaseModel, Field


class InitIn(BaseModel):
    init_data: str


class DevIn(BaseModel):
    tg_id: int
    first_name: str = "Dev"


class CreateBotIn(BaseModel):
    template_id: int
    token: str
    admin_id: int | None = Field(None, ge=10000, le=999999999999999)


class TicketIn(BaseModel):
    subject: str = Field(min_length=3, max_length=120)
    text: str = Field(min_length=3, max_length=3000)


class ReplyIn(BaseModel):
    text: str = Field(min_length=1, max_length=3000)


class ThemeIn(BaseModel):
    theme: str


class AdjustIn(BaseModel):
    delta: int
    note: str = ""


class BlockIn(BaseModel):
    blocked: bool


class DaysIn(BaseModel):
    days: int = Field(ge=1, le=3650)


class ForcedIn(BaseModel):
    chat: str = Field(min_length=2, max_length=80)
    title: str = ""
    bot_id: int | None = None


class AdminIn(BaseModel):
    tg_id: int
    perms: list[str] = []
    note: str = ""


class SettingsIn(BaseModel):
    data: dict


class RejectIn(BaseModel):
    reason: str = ""
