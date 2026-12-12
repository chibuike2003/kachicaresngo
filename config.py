import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "kachicare-super-secret-dev-key-2026")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{os.path.join(BASE_DIR, 'kachicaresolutions.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # File Uploads
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
    MAX_CONTENT_LENGTH = 64 * 1024 * 1024  # 64 MB max upload for event videos/images

    # Truehost Mail Configuration
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "mail.kachicaresolutions.com.ng")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 465))
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "False").lower() in ("true", "1", "yes")
    MAIL_USE_SSL = os.environ.get("MAIL_USE_SSL", "True").lower() in ("true", "1", "yes")
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "admin@kachicaresolutions.com.ng")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_DEFAULT_SENDER = os.environ.get(
        "MAIL_DEFAULT_SENDER",
        "Kachi Care Solutions <noreply@kachicaresolutions.com.ng>",
    )
    ADMIN_NOTIFICATION_EMAIL = os.environ.get(
        "ADMIN_NOTIFICATION_EMAIL", "kachisolutions@gmail.com.ng"
    )
    # Developer Live Paystack Keys
    PAYSTACK_PUBLIC_KEY = os.environ.get("PAYSTACK_PUBLIC_KEY", "")
    PAYSTACK_SECRET_KEY = os.environ.get("PAYSTACK_SECRET_KEY", "")

    # Developer Platform Fee (in Naira & Kobo)
    PLATFORM_FEE_NGN = 100
    PLATFORM_FEE_KOBO = 100 * 100  # 10,000 kobo = 100 NGN

    # Admin Access Slug
    ADMIN_LOGIN_SLUG = os.environ.get("ADMIN_LOGIN_SLUG", "kachi-portal-access")
