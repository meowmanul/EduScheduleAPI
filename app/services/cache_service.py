from datetime import date, datetime, timezone
from pathlib import Path
from threading import RLock

from app.config.settings import settings
from app.models.schedule import ScheduleDay, ScheduleSnapshot
from app.utils.logger import get_logger

logger = get_logger(__name__)


class CacheService:
    def __init__(self) -> None:
        self._lock = RLock()
        self._snapshot = ScheduleSnapshot()

    def load(self) -> None:
        path = settings.cache_file
        if not path.exists():
            return
        try:
            data = path.read_text(encoding="utf-8")
            with self._lock:
                self._snapshot = ScheduleSnapshot.model_validate_json(data)
            logger.info("Loaded schedule cache from %s", path)
        except Exception:
            logger.exception("Failed to load schedule cache from %s", path)

    def save(self) -> None:
        path = settings.cache_file
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            data = self._snapshot.model_dump_json(by_alias=True, indent=2)
        path.write_text(data, encoding="utf-8")

    def replace(
        self, items: list[ScheduleDay], sources: list[str], persist: bool = True
    ) -> ScheduleSnapshot:
        snapshot = ScheduleSnapshot(
            lastUpdated=datetime.now(timezone.utc).replace(microsecond=0),
            items=items,
            sources=sources,
        )
        with self._lock:
            self._snapshot = snapshot
        if persist:
            self.save()
        return snapshot

    def snapshot(self) -> ScheduleSnapshot:
        with self._lock:
            return self._snapshot.model_copy(deep=True)

    def filter_items(
        self,
        group: str | None = None,
        teacher: str | None = None,
        date_: date | None = None,
        institute: str | None = None,
        course: str | None = None,
    ) -> list[ScheduleDay]:
        with self._lock:
            items = self._snapshot.items
            filtered = []
            for item in items:
                if group and group.casefold() not in item.group.casefold():
                    continue
                if date_ and item.date != date_:
                    continue
                if institute and (
                    not item.institute
                    or institute.casefold() not in item.institute.casefold()
                ):
                    continue
                if course and (
                    not item.course
                    or course.casefold() not in item.course.casefold()
                ):
                    continue
                if teacher:
                    teacher_query = teacher.casefold()
                    lessons = [
                        lesson
                        for lesson in item.lessons
                        if lesson.teacher and teacher_query in lesson.teacher.casefold()
                    ]
                    if not lessons:
                        continue
                    item = item.model_copy(update={"lessons": lessons}, deep=True)
                filtered.append(item)
            return filtered

    def meta(self) -> dict[str, list[str] | int]:
        with self._lock:
            groups = sorted({item.group for item in self._snapshot.items if item.group})
            institutes = sorted(
                {item.institute for item in self._snapshot.items if item.institute}
            )
            courses = sorted({item.course for item in self._snapshot.items if item.course})
            return {
                "items": len(self._snapshot.items),
                "groups": groups,
                "institutes": institutes,
                "courses": courses,
            }


schedule_cache = CacheService()
