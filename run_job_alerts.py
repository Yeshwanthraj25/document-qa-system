import asyncio
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from src.repository.database import AsyncSessionLocal, engine
from src.services.job_scrape_service import scrape_jobs
from src.services.notification_service import send_pending_job_alerts


def configure_logging() -> None:
    log_dir = Path(__file__).parent / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = RotatingFileHandler(
        log_dir / "job_alerts.log",
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(), log_file],
    )


async def run_job_alerts() -> None:
    logger = logging.getLogger("job_alerts_runner")
    try:
        async with AsyncSessionLocal() as session:
            scrape_summary = await scrape_jobs(session)
        logger.info("Scrape finished: %s", scrape_summary.model_dump(mode="json"))

        async with AsyncSessionLocal() as session:
            notification_summary = await send_pending_job_alerts(session)
        logger.info("Notifications finished: %s", notification_summary.model_dump())
    finally:
        await engine.dispose()


if __name__ == "__main__":
    configure_logging()
    try:
        asyncio.run(run_job_alerts())
    except Exception:
        logging.exception("Daily job alert run failed")
        raise SystemExit(1)
