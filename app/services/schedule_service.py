import asyncio
from datetime import datetime, timezone

from app.models.schedule import RefreshStatus, ScheduleSnapshot
from app.services.cache_service import schedule_cache
from app.services.downloader_service import downloader_service
from app.services.parser_service import parser_service
from app.utils.logger import get_logger

logger = get_logger(__name__)


class ScheduleService:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[ScheduleSnapshot] | None = None
        self._status = RefreshStatus()

    @property
    def status(self) -> RefreshStatus:
        running = self._task is not None and not self._task.done()
        return self._status.model_copy(update={"running": running})

    async def start_refresh(self) -> tuple[RefreshStatus, bool]:
        if self._task and not self._task.done():
            return self.status, False
        self._task = asyncio.create_task(self.refresh())
        self._task.add_done_callback(self._log_background_result)
        return self.status, True

    @staticmethod
    def _log_background_result(task: asyncio.Task[ScheduleSnapshot]) -> None:
        try:
            task.result()
        except Exception:
            logger.exception("Background schedule refresh failed")

    async def refresh(self) -> ScheduleSnapshot:
        async with self._lock:
            self._status = self._status.model_copy(
                update={
                    "running": True,
                    "stage": "finding_links",
                    "lastStartedAt": datetime.now(timezone.utc).replace(microsecond=0),
                    "lastFinishedAt": None,
                    "lastError": None,
                    "foundLinks": 0,
                    "downloadedFiles": 0,
                    "parsedFiles": 0,
                    "parsedItems": 0,
                }
            )
            try:
                links = await downloader_service.find_xlsx_links()
                self._status = self._status.model_copy(
                    update={"stage": "downloading", "foundLinks": len(links)}
                )
                files = await downloader_service.download_files(links)
                self._status = self._status.model_copy(
                    update={
                        "stage": "parsing",
                        "downloadedFiles": len(files),
                    }
                )
                items = []
                sources = []
                for index, file in enumerate(files, start=1):
                    parsed_file_items = await asyncio.to_thread(parser_service.parse_file, file)
                    items.extend(parsed_file_items)
                    sources.append(file.url)
                    self._status = self._status.model_copy(
                        update={
                            "parsedFiles": index,
                            "parsedItems": len(items),
                        }
                    )
                    if index % 10 == 0:
                        schedule_cache.replace(items=items, sources=sources)
                self._status = self._status.model_copy(
                    update={"stage": "saving_cache", "parsedItems": len(items)}
                )
                snapshot = schedule_cache.replace(
                    items=items,
                    sources=sources,
                )
                self._status = self._status.model_copy(
                    update={
                        "running": False,
                        "stage": "finished",
                        "lastFinishedAt": datetime.now(timezone.utc).replace(microsecond=0),
                        "lastError": None,
                    }
                )
                logger.info(
                    "Schedule refresh completed: %s files, %s schedule days",
                    len(files),
                    len(items),
                )
                return snapshot
            except Exception as exc:
                self._status = self._status.model_copy(
                    update={
                        "running": False,
                        "stage": "failed",
                        "lastFinishedAt": datetime.now(timezone.utc).replace(microsecond=0),
                        "lastError": str(exc),
                    }
                )
                raise


schedule_service = ScheduleService()
