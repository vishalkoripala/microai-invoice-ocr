import uvicorn
from app.config import APP_NAME, APP_VERSION, ENVIRONMENT, HOST, PORT, WORKERS
from app.database import init_db, ensure_admin_exists
from app.logger import logger
from app.samples.generate_samples import generate_all_samples


def bootstrap():
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} v{APP_VERSION} ({ENVIRONMENT})")
    logger.info("=" * 60)

    init_db()
    ensure_admin_exists()

    samples = generate_all_samples()
    logger.info(f"Verified {len(samples)} reference invoice documents ready.")


if __name__ == "__main__":
    bootstrap()
    logger.info(f"Starting production server on http://{HOST}:{PORT} (workers={WORKERS})")
    uvicorn.run(
        "app.main:app",
        host=HOST,
        port=PORT,
        workers=WORKERS if WORKERS > 1 else 1,
        reload=False,
        access_log=False,
    )
