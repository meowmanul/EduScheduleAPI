from fastapi import APIRouter

from app.services.cache_service import schedule_cache
from app.services.scheduler_service import scheduler_service

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health():
    snapshot = schedule_cache.snapshot()
    return {
        "status": "ok",
        "lastUpdated": snapshot.last_updated,
        "items": len(snapshot.items),
        "schedulerRunning": scheduler_service.running,
        "refresh": scheduler_service.refresh_status,
    }
