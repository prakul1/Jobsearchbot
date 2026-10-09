from contextlib import asynccontextmanager
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI
from loguru import logger

from app.config import settings
from app.pipeline import run_pipeline
from app.profile import ProfileLoadError, load_profile
from app.telegram_bot.bot import start_bot, stop_bot

scheduler = BackgroundScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        profile = load_profile(settings.profile_path)
        logger.info(f"Loaded profile for {profile.personal.full_name}")
    except ProfileLoadError as e:
        logger.error(f"Failed to load profile: {e}")
        raise

    await start_bot()

    # The weekly retrain job is registered here once it's built in Phase 8.
    # next_run_time=now means a restart doesn't sit idle for up to 30
    # minutes before the first cycle runs.
    scheduler.add_job(run_pipeline, "interval", minutes=30, id="run_pipeline", next_run_time=datetime.now())
    scheduler.start()
    logger.info("Scheduler started")

    yield

    scheduler.shutdown()
    await stop_bot()


app = FastAPI(title="Job Application Agent", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}
