import sys
import logging
from logging.handlers import RotatingFileHandler
from app.config import LOGS_DIR, ENVIRONMENT

def setup_logger(name: str = "microai") -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO if ENVIRONMENT == "production" else logging.DEBUG)

    if not logger.handlers:
        formatter = logging.Formatter(
            "[%(asctime)s] [%(levelname)s] [%(name)s] [%(filename)s:%(lineno)d] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )

        # 1. Console Stream Handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        console_handler.setLevel(logging.INFO)
        logger.addHandler(console_handler)

        # 2. Rotating File Handler (10MB max, keep 5 backups)
        log_file = LOGS_DIR / "microai_app.log"
        file_handler = RotatingFileHandler(
            str(log_file),
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        file_handler.setLevel(logging.INFO)
        logger.addHandler(file_handler)

    return logger

logger = setup_logger("microai")
