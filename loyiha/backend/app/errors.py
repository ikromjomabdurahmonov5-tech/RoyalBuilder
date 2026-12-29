class AppError(Exception):
    """Foydalanuvchiga ko'rsatiladigan xato (API'da JSON, botda xabar)."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status
