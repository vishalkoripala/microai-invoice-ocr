import json
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = Path(os.environ.get("MICROAI_STORAGE_DIR", str(BASE_DIR / "storage")))
UPLOADS_DIR = STORAGE_DIR / "uploads"
OCR_DEBUG_DIR = STORAGE_DIR / "ocr_debug"
LOGS_DIR = STORAGE_DIR / "logs"
SAMPLES_DIR = BASE_DIR / "app" / "samples"
DB_PATH = STORAGE_DIR / "invoices.db"
RUNTIME_SECRETS_PATH = STORAGE_DIR / ".runtime_secrets.json"

# Ensure storage directories exist
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
OCR_DEBUG_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)

# Application Environment & Runtime
ENVIRONMENT = os.environ.get("MICROAI_ENV", "production")
APP_VERSION = "2.0.0-enterprise"
APP_NAME = "MicroAI Enterprise Hub - Document AI Platform"
HOST = os.environ.get("MICROAI_HOST", "127.0.0.1")
PORT = int(os.environ.get("MICROAI_PORT", "8000"))
WORKERS = int(os.environ.get("MICROAI_WORKERS", "1"))


def _load_or_create_runtime_secrets() -> dict:
    """Load persisted instance secrets or generate high-entropy ones on first boot."""
    env_secret = os.environ.get("MICROAI_SECRET_KEY")
    env_refresh = os.environ.get("MICROAI_REFRESH_SECRET_KEY")
    if env_secret and env_refresh:
        return {"secret_key": env_secret, "refresh_secret_key": env_refresh}

    if RUNTIME_SECRETS_PATH.exists():
        try:
            data = json.loads(RUNTIME_SECRETS_PATH.read_text(encoding="utf-8"))
            if data.get("secret_key") and data.get("refresh_secret_key"):
                return {
                    "secret_key": env_secret or data["secret_key"],
                    "refresh_secret_key": env_refresh or data["refresh_secret_key"],
                }
        except Exception:
            pass

    generated = {
        "secret_key": env_secret or secrets.token_hex(64),
        "refresh_secret_key": env_refresh or secrets.token_hex(64),
    }
    try:
        RUNTIME_SECRETS_PATH.write_text(json.dumps(generated, indent=2), encoding="utf-8")
        try:
            os.chmod(RUNTIME_SECRETS_PATH, 0o600)
        except OSError:
            pass
    except OSError:
        pass
    return generated


_SECRETS = _load_or_create_runtime_secrets()

# Security & Tokens
SECRET_KEY: str = _SECRETS["secret_key"]
REFRESH_SECRET_KEY: str = _SECRETS["refresh_secret_key"]
API_KEY_PREFIX = "mki_"
RATE_LIMIT_LOGIN_PER_MINUTE = int(os.environ.get("MICROAI_RATE_LIMIT_LOGIN", "30"))
RATE_LIMIT_API_PER_MINUTE = int(os.environ.get("MICROAI_RATE_LIMIT_API", "300"))

# Bootstrap Administrator Configuration (used only when user table is empty)
ADMIN_BOOTSTRAP_USER = os.environ.get("MICROAI_ADMIN_USER", "admin")
ADMIN_BOOTSTRAP_EMAIL = os.environ.get("MICROAI_ADMIN_EMAIL", "admin@microai.hub")
ADMIN_BOOTSTRAP_PASSWORD = os.environ.get("MICROAI_ADMIN_PASSWORD", "Admin@MicroAI2026")

# Ingestion constraints
SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
MAX_FILE_SIZE_BYTES = int(os.environ.get("MICROAI_MAX_FILE_SIZE_MB", "25")) * 1024 * 1024
MAX_BATCH_FILES = int(os.environ.get("MICROAI_MAX_BATCH_FILES", "20"))
MAX_CONCURRENT_WORKERS = int(os.environ.get("MICROAI_OCR_WORKERS", "4"))
WEBHOOK_TIMEOUT_SECONDS = int(os.environ.get("MICROAI_WEBHOOK_TIMEOUT", "10"))

# Tesseract executable configuration
POSSIBLE_TESSERACT_PATHS = [
    os.environ.get("TESSERACT_PATH", ""),
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    "/usr/bin/tesseract",
    "tesseract"
]

TESSERACT_CMD = None
for p in POSSIBLE_TESSERACT_PATHS:
    if p and (os.path.exists(p) or p == "tesseract"):
        TESSERACT_CMD = p
        break

CORS_ORIGINS = [s.strip() for s in os.environ.get("MICROAI_CORS_ORIGINS", "*").split(",") if s.strip()]
