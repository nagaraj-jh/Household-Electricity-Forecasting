import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _normalize_database_url(raw_url: str | None) -> str:
    if not raw_url or not raw_url.strip():
        raise RuntimeError(
            "DATABASE_URL is not configured. Set DATABASE_URL in the root .env file."
        )
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    return url


class Config:
    """Flask application configuration."""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
    DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    SQLALCHEMY_DATABASE_URI = _normalize_database_url(os.getenv("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    DATA_FILE_PATH = Path(
        os.getenv(
            "DATA_FILE_PATH",
            str(BASE_DIR / "data" / "household_power_consumption.txt"),
        )
    )
    MODEL_DIR = Path(os.getenv("MODEL_DIR", str(BASE_DIR / "backend" / "models")))
    ASSETS_DIR = Path(os.getenv("ASSETS_DIR", str(BASE_DIR / "frontend" / "assets")))
