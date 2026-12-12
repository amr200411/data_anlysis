"""Uygulama ayarları — tüm gizli değerler ortam değişkenlerinden okunur."""
import os
import secrets
from datetime import date
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
_SECRET_FILE = BASE_DIR / ".secret_key"


def _load_secret() -> str:
    """JWT anahtarı: önce ortam değişkeni, yoksa ilk çalıştırmada üretilip dosyada saklanır.
    Anahtar asla kaynak koda yazılmaz."""
    env = os.getenv("JWT_SECRET")
    if env:
        if len(env) < 32:
            raise RuntimeError("JWT_SECRET en az 32 karakter olmalı")
        return env
    if _SECRET_FILE.exists():
        return _SECRET_FILE.read_text().strip()
    key = secrets.token_urlsafe(64)
    _SECRET_FILE.write_text(key)
    return key


class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'logistics.db'}")
    JWT_SECRET: str = _load_secret()
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "lojistik-platform"
    JWT_AUDIENCE: str = "lojistik-web"
    ACCESS_TOKEN_MINUTES: int = int(os.getenv("ACCESS_TOKEN_MINUTES", "30"))
    MAX_FAILED_LOGINS: int = 5
    LOCKOUT_MINUTES: int = 15
    CORS_ORIGINS: list[str] = os.getenv("CORS_ORIGINS", "http://localhost:3100").split(",")
    COOKIE_SECURE: bool = os.getenv("COOKIE_SECURE", "false").lower() == "true"
    ENABLE_DOCS: bool = os.getenv("ENABLE_DOCS", "true").lower() == "true"
    # Raporların "bugün" kabul ettiği tarih. Excel'deki örnek raporlar 2026-11-02 tarihine göre
    # hesaplandığı için varsayılan budur; canlı kullanımda AS_OF_DATE=today yapın.
    _as_of = os.getenv("AS_OF_DATE", "2026-11-02")

    @property
    def as_of(self) -> date:
        return date.today() if self._as_of == "today" else date.fromisoformat(self._as_of)


settings = Settings()
