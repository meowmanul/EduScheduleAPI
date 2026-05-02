from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import api_router
from app.config.settings import settings
from app.services.cache_service import schedule_cache
from app.services.scheduler_service import scheduler_service
from app.utils.logger import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(settings.log_level)
    schedule_cache.load()
    if settings.refresh_on_startup:
        try:
            await scheduler_service.refresh()
        except Exception:
            logger.exception("Initial schedule refresh failed")
    scheduler_service.start()
    try:
        yield
    finally:
        scheduler_service.stop()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Backend API for RGUK schedule parsed from Excel files.",
    lifespan=lifespan,
)
app.include_router(api_router)

