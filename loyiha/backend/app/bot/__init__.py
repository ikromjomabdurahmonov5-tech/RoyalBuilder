# Bot kodlari loyiha ildizidagi bot/ papkasida turadi; app.bot.* importlari o'sha yerdan yuklanadi.
from pathlib import Path

__path__ = [str(Path(__file__).resolve().parents[3] / "bot")]
