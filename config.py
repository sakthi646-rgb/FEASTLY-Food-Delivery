import os
from datetime import timedelta
from decimal import Decimal
from urllib.parse import quote_plus
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def build_mysql_uri(
    db_user: str | None = None,
    db_password: str | None = None,
    db_host: str | None = None,
    db_port: str | None = None,
    db_name: str | None = None,
) -> str:
    """Construct a UTF8MB4 PyMySQL connection URI with URL-encoded credentials."""
    user = db_user if db_user is not None else os.getenv("DB_USER", "food_user")
    password = db_password if db_password is not None else os.getenv("DB_PASSWORD", "")
    host = db_host if db_host is not None else os.getenv("DB_HOST", "localhost")
    port = db_port if db_port is not None else os.getenv("DB_PORT", "3306")
    name = db_name if db_name is not None else os.getenv("DB_NAME", "food_delivery_db")

    encoded_user = quote_plus(user)
    encoded_pass = quote_plus(password)
    auth = f"{encoded_user}:{encoded_pass}" if password else encoded_user
    return f"mysql+pymysql://{auth}@{host}:{port}/{name}?charset=utf8mb4"


class BaseConfig:
    """Base application configuration shared across all environments."""

    SECRET_KEY = os.getenv("SECRET_KEY") or "dev-feastly-insecure-fallback-change-in-env"
    FLASK_DEBUG = os.getenv("FLASK_DEBUG", "False").lower() in ("true", "1", "yes")
    DEBUG = FLASK_DEBUG

    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL") or build_mysql_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
        "pool_size": 10,
        "max_overflow": 20,
    }

    # Security & CSRF
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "False").lower() == "true"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_DURATION = timedelta(days=14)
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)

    # Uploads
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "app", "static", "uploads")
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # Timezone
    APP_TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Kolkata")

    # Payment (Razorpay)
    RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "").strip()
    RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()

    # Mail / SMTP for password reset
    MAIL_SERVER = os.getenv("MAIL_SERVER", "").strip()
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587") or 587)
    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "").strip()
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "").strip()
    MAIL_USE_TLS = os.getenv("MAIL_USE_TLS", "True").lower() in ("true", "1", "yes")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER") or MAIL_USERNAME or "noreply@feastly.local"

    # Rate Limiter
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True

    # Platform Financial Settings (Decimal)
    TAX_RATE = Decimal(os.getenv("TAX_RATE", "0.05"))  # 5% GST
    PLATFORM_FEE = Decimal(os.getenv("PLATFORM_FEE", "5.00"))  # ₹5 platform fee
    DELIVERY_PARTNER_COMMISSION_RATE = Decimal("0.80")

    # SocketIO
    SOCKETIO_ASYNC_MODE = os.getenv("SOCKETIO_ASYNC_MODE", "threading")
    SOCKETIO_CORS_ALLOWED_ORIGINS = os.getenv("SOCKETIO_CORS_ALLOWED_ORIGINS", "*")


class DevelopmentConfig(BaseConfig):
    """Development configuration."""

    DEBUG = True


class ProductionConfig(BaseConfig):
    """Production configuration with hardened cookie flags."""

    DEBUG = False
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "True").lower() == "true"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE


class TestingConfig(BaseConfig):
    """Isolated testing configuration using dedicated MySQL test database."""

    TESTING = True
    DEBUG = False
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    SQLALCHEMY_DATABASE_URI = os.getenv("TEST_DATABASE_URL") or build_mysql_uri(
        db_name=os.getenv("TEST_DB_NAME", "food_delivery_test_db")
    )
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}


config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
    "default": DevelopmentConfig,
}
