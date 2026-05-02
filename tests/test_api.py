from datetime import date
from email.utils import format_datetime

from fastapi.testclient import TestClient

from app.config.parser_config import ru
from app.main import app
from app.models.schedule import Lesson, ScheduleDay
from app.services.cache_service import schedule_cache


def test_schedule_filter_by_group_and_last_modified_header():
    with TestClient(app) as client:
        snapshot = schedule_cache.replace(
            items=[
                ScheduleDay(
                    institute="IIT",
                    course="1 course",
                    group=ru(r"\u0418\u0421-21"),
                    date=date(2026, 4, 27),
                    weekday=ru(r"\u041f\u043e\u043d\u0435\u0434\u0435\u043b\u044c\u043d\u0438\u043a"),
                    lessons=[
                        Lesson(
                            number=1,
                            subject=ru(r"\u0418\u0441\u0442\u043e\u0440\u0438\u044f"),
                            teacher=ru(r"\u0418\u0432\u0430\u043d\u043e\u0432 \u0418.\u0418."),
                        )
                    ],
                ),
                ScheduleDay(
                    institute="Design",
                    course="2 course",
                    group=ru(r"\u0414-11"),
                    date=date(2026, 4, 27),
                    weekday=ru(r"\u041f\u043e\u043d\u0435\u0434\u0435\u043b\u044c\u043d\u0438\u043a"),
                    lessons=[
                        Lesson(
                            number=1,
                            subject=ru(r"\u0420\u0438\u0441\u0443\u043d\u043e\u043a"),
                            teacher=ru(r"\u041f\u0435\u0442\u0440\u043e\u0432 \u041f.\u041f."),
                        )
                    ],
                ),
            ],
            sources=["test.xlsx"],
            persist=False,
        )
        response = client.get("/api/schedule", params={"group": ru(r"\u0418\u0421-21")})

    assert response.status_code == 200
    assert response.headers["Last-Modified"]
    assert len(response.json()["items"]) == 1
    assert response.json()["items"][0]["group"] == ru(r"\u0418\u0421-21")
    assert snapshot.last_updated is not None


def test_schedule_filter_by_partial_group_and_meta():
    with TestClient(app) as client:
        schedule_cache.replace(
            items=[
                ScheduleDay(
                    institute="Institute A",
                    course="1 course",
                    group="KDK-9-125",
                    lessons=[Lesson(number=1, subject="Math")],
                )
            ],
            sources=["test.xlsx"],
            persist=False,
        )
        schedule_response = client.get("/api/schedule", params={"group": "KDK"})
        meta_response = client.get("/api/schedule/meta")

    assert schedule_response.status_code == 200
    assert len(schedule_response.json()["items"]) == 1
    assert meta_response.status_code == 200
    assert meta_response.json()["groups"] == ["KDK-9-125"]
    assert meta_response.json()["institutes"] == ["Institute A"]


def test_schedule_filter_by_institute_and_course():
    with TestClient(app) as client:
        schedule_cache.replace(
            items=[
                ScheduleDay(
                    institute="Institute A",
                    course="1 course",
                    group="A-11",
                    lessons=[Lesson(number=1, subject="Math")],
                ),
                ScheduleDay(
                    institute="Institute B",
                    course="2 course",
                    group="B-22",
                    lessons=[Lesson(number=1, subject="History")],
                ),
            ],
            sources=["test.xlsx"],
            persist=False,
        )
        response = client.get(
            "/api/schedule",
            params={"institute": "Institute A", "course": "1 course"},
        )

    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    assert response.json()["items"][0]["group"] == "A-11"


def test_schedule_if_modified_since_returns_304():
    with TestClient(app) as client:
        snapshot = schedule_cache.replace(
            items=[
                ScheduleDay(
                    group=ru(r"\u0418\u0421-21"),
                    date=date(2026, 4, 27),
                    lessons=[Lesson(number=1, subject=ru(r"\u0418\u0441\u0442\u043e\u0440\u0438\u044f"))],
                )
            ],
            sources=["test.xlsx"],
            persist=False,
        )
        response = client.get(
            "/api/schedule",
            headers={"If-Modified-Since": format_datetime(snapshot.last_updated, usegmt=True)},
        )

    assert response.status_code == 304
    assert not response.content
