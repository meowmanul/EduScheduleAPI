from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config.settings import settings
from app.models.schedule import ScheduleSnapshot
from app.services.schedule_service import schedule_service
from app.utils.logger import get_logger

logger = get_logger(__name__)


class SchedulerService:
    def __init__(self) -> None:
        self._scheduler = AsyncIOScheduler()

    @property
    def running(self) -> bool:
        return self._scheduler.running

    def start(self) -> None:
        if self._scheduler.running:
            return
        self._scheduler.add_job(
            self.refresh,
            "interval",
            minutes=settings.refresh_interval_minutes,
            id="schedule_refresh",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self._scheduler.start()
        logger.info("Schedule refresh job started")

    def stop(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)
            logger.info("Schedule refresh job stopped")

    async def refresh(self) -> ScheduleSnapshot:
        try:
            return await schedule_service.refresh()
        except Exception:
            logger.exception("Scheduled refresh failed")
            raise

    async def start_refresh(self):
        return await schedule_service.start_refresh()

    @property
    def refresh_status(self):
        return schedule_service.status


scheduler_service = SchedulerService()
