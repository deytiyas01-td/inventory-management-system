import os
import json

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

DATABASE_DIR = os.path.join(BASE_DIR, "database")
DATABASE_PATH = os.path.join(DATABASE_DIR, "inventory.db")

UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
EXPORT_FOLDER = os.path.join(BASE_DIR, "exports")
INVOICE_FOLDER = os.path.join(BASE_DIR, "invoices")
LOG_FOLDER = os.path.join(BASE_DIR, "logs")
BACKUP_FOLDER = os.path.join(BASE_DIR, "backups")
STATIC_IMAGES_FOLDER = os.path.join(BASE_DIR, "static", "images")
BARCODE_FOLDER = os.path.join(STATIC_IMAGES_FOLDER, "barcodes")

SETTINGS_FILE = os.path.join(BASE_DIR, "app_settings.json")
LOG_FILE = os.path.join(LOG_FOLDER, "activity.log")

ALLOWED_CSV_EXTENSIONS = {"csv"}
ALLOWED_JSON_EXTENSIONS = {"json"}
ALLOWED_DB_EXTENSIONS = {"db", "sqlite", "sqlite3"}

DEFAULT_SETTINGS = {
    "business_name": "SmartStock Pro",
    "business_tagline": "Smart Inventory & Supply Chain Suite",
    "business_address": "120 Commerce Avenue, Tech Park, Suite 400",
    "business_phone": "+1 (555) 234-5678",
    "business_email": "support@smartstockpro.local",
    "currency_symbol": "$",
    "default_tax_rate": 8.0,
    "low_stock_default": 10,
    "expiry_warning_days": 30,
    "theme": "light",
}


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "smart-inventory-secret-key-2026-change-in-prod")
    DATABASE_PATH = DATABASE_PATH
    UPLOAD_FOLDER = UPLOAD_FOLDER
    EXPORT_FOLDER = EXPORT_FOLDER
    INVOICE_FOLDER = INVOICE_FOLDER
    LOG_FOLDER = LOG_FOLDER
    BACKUP_FOLDER = BACKUP_FOLDER
    BARCODE_FOLDER = BARCODE_FOLDER
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max upload
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"


def ensure_directories():
    for folder in [
        DATABASE_DIR,
        UPLOAD_FOLDER,
        EXPORT_FOLDER,
        INVOICE_FOLDER,
        LOG_FOLDER,
        BACKUP_FOLDER,
        STATIC_IMAGES_FOLDER,
        BARCODE_FOLDER,
    ]:
        os.makedirs(folder, exist_ok=True)


def load_settings():
    ensure_directories()
    if not os.path.exists(SETTINGS_FILE):
        save_settings(DEFAULT_SETTINGS)
        return DEFAULT_SETTINGS.copy()
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        merged = DEFAULT_SETTINGS.copy()
        merged.update(data)
        return merged
    except Exception:
        return DEFAULT_SETTINGS.copy()


def save_settings(settings_dict):
    ensure_directories()
    merged = DEFAULT_SETTINGS.copy()
    merged.update(settings_dict)
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=4)
    return merged
