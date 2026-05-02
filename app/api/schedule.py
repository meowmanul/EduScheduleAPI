from datetime import date
from email.utils import format_datetime, parsedate_to_datetime

from fastapi import APIRouter, Header, HTTPException, Query, Response, status

from app.models.schedule import (
    ScheduleMetaResponse,
    ScheduleRefreshResponse,
    ScheduleResponse,
)
from app.services.cache_service import schedule_cache
from app.services.scheduler_service import scheduler_service

router = APIRouter(tags=["schedule"])


@router.get("/schedule", response_model=ScheduleResponse)
async def get_schedule(
    response: Response,
    group: str | None = Query(default=None),
    teacher: str | None = Query(default=None),
    institute: str | None = Query(default=None),
    course: str | None = Query(default=None),
    date_: date | None = Query(default=None, alias="date"),
    if_modified_since: str | None = Header(default=None, alias="If-Modified-Since"),
):
    snapshot = schedule_cache.snapshot()
    if snapshot.last_updated:
        response.headers["Last-Modified"] = format_datetime(
            snapshot.last_updated, usegmt=True
        )

        if if_modified_since:
            try:
                client_dt = parsedate_to_datetime(if_modified_since)
                if client_dt >= snapshot.last_updated:
                    response.status_code = status.HTTP_304_NOT_MODIFIED
                    return Response(status_code=status.HTTP_304_NOT_MODIFIED)
            except (TypeError, ValueError):
                pass

    items = schedule_cache.filter_items(
        group=group,
        teacher=teacher,
        date_=date_,
        institute=institute,
        course=course,
    )
    return ScheduleResponse(lastUpdated=snapshot.last_updated, items=items)


@router.get("/schedule/meta", response_model=ScheduleMetaResponse)
async def get_schedule_meta():
    snapshot = schedule_cache.snapshot()
    meta = schedule_cache.meta()
    return ScheduleMetaResponse(lastUpdated=snapshot.last_updated, **meta)


@router.post("/schedule/refresh", response_model=ScheduleRefreshResponse)
async def refresh_schedule():
    return await _refresh_schedule()


@router.get("/schedule/refresh", response_model=ScheduleRefreshResponse)
async def refresh_schedule_from_browser():
    return await _refresh_schedule()


async def _refresh_schedule():
    refresh_status, created = await scheduler_service.start_refresh()
    snapshot = schedule_cache.snapshot()
    return ScheduleRefreshResponse(
        status="started" if created else "already_running",
        lastUpdated=snapshot.last_updated,
        items=len(snapshot.items),
        running=refresh_status.running,
        message="Refresh runs in background. Check /api/schedule/refresh/status.",
    )


@router.get("/schedule/refresh/status")
async def refresh_status():
    return scheduler_service.refresh_status
