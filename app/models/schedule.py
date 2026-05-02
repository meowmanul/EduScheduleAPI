from datetime import date as Date
from datetime import datetime as DateTime
from datetime import time as Time

from pydantic import BaseModel, ConfigDict, Field


class Lesson(BaseModel):
    number: int | None = None
    timeStart: Time | None = None
    timeEnd: Time | None = None
    subject: str
    teacher: str | None = None
    room: str | None = None
    type: str | None = None


class ScheduleDay(BaseModel):
    institute: str | None = None
    course: str | None = None
    group: str
    date: Date | None = None
    weekday: str | None = None
    lessons: list[Lesson] = Field(default_factory=list)
    source: str | None = None
    sourceName: str | None = None
    sheet: str | None = None


class ScheduleSnapshot(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    last_updated: DateTime | None = Field(default=None, alias="lastUpdated")
    items: list[ScheduleDay] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class ScheduleResponse(BaseModel):
    lastUpdated: DateTime | None = None
    items: list[ScheduleDay]


class ScheduleRefreshResponse(BaseModel):
    status: str
    lastUpdated: DateTime | None = None
    items: int
    running: bool = False
    message: str | None = None


class RefreshStatus(BaseModel):
    running: bool = False
    stage: str = "idle"
    lastStartedAt: DateTime | None = None
    lastFinishedAt: DateTime | None = None
    lastError: str | None = None
    foundLinks: int = 0
    downloadedFiles: int = 0
    parsedFiles: int = 0
    parsedItems: int = 0


class ScheduleMetaResponse(BaseModel):
    lastUpdated: DateTime | None = None
    items: int
    groups: list[str]
    institutes: list[str]
    courses: list[str]
