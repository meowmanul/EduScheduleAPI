from dataclasses import dataclass, field
import re


def ru(value: str) -> str:
    return re.sub(
        r"\\u([0-9a-fA-F]{4})",
        lambda match: chr(int(match.group(1), 16)),
        value,
    )


@dataclass(frozen=True)
class ParserConfig:
    # These values are intentionally isolated here because RGUK Excel layouts can
    # change by institute/course. Tune them without touching API/client contracts.
    header_scan_rows: int = 20
    min_data_row: int = 2
    max_empty_rows: int = 8
    date_formats: tuple[str, ...] = ("%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d")
    lesson_time_patterns: tuple[tuple[str, str, str], ...] = (
        ("1", "09:00", "10:30"),
        ("2", "10:40", "12:10"),
        ("3", "12:40", "14:10"),
        ("4", "14:20", "15:50"),
        ("5", "16:20", "17:50"),
        ("6", "18:00", "19:30"),
        ("7", "19:40", "21:10"),
    )
    excluded_link_keywords: tuple[str, ...] = (
        ru(r"\u043f\u0435\u0440\u0435\u0447\u0435\u043d\u044c \u0430\u0443\u0434\u0438\u0442\u043e\u0440\u0438\u0439"),
        ru(r"\u043a\u0443\u0433"),
        ru(r"\u0433\u0440\u0430\u0444\u0438\u043a"),
        ru(r"\u043f\u0435\u0440\u0435\u0441\u0434\u0430\u0447"),
        ru(r"\u0430\u0442\u0442\u0435\u0441\u0442\u0430\u0446"),
    )
    known_header_aliases: dict[str, tuple[str, ...]] = field(
        default_factory=lambda: {
            "group": (
                ru(r"\u0433\u0440\u0443\u043f\u043f\u0430"),
                ru(r"\u0433\u0440."),
                ru(r"\u0443\u0447\u0435\u0431\u043d\u0430\u044f \u0433\u0440\u0443\u043f\u043f\u0430"),
            ),
            "date": (ru(r"\u0434\u0430\u0442\u0430"), ru(r"\u0447\u0438\u0441\u043b\u043e")),
            "weekday": (
                ru(r"\u0434\u0435\u043d\u044c"),
                ru(r"\u0434\u0435\u043d\u044c \u043d\u0435\u0434\u0435\u043b\u0438"),
            ),
            "number": (
                ru(r"\u043f\u0430\u0440\u0430"),
                ru(r"\u2116"),
                ru(r"\u043d\u043e\u043c\u0435\u0440"),
            ),
            "time": (ru(r"\u0432\u0440\u0435\u043c\u044f"), ru(r"\u0447\u0430\u0441\u044b")),
            "subject": (
                ru(r"\u0434\u0438\u0441\u0446\u0438\u043f\u043b\u0438\u043d\u0430"),
                ru(r"\u043f\u0440\u0435\u0434\u043c\u0435\u0442"),
                ru(r"\u0437\u0430\u043d\u044f\u0442\u0438\u0435"),
                ru(r"\u043d\u0430\u0438\u043c\u0435\u043d\u043e\u0432\u0430\u043d\u0438\u0435"),
            ),
            "teacher": (
                ru(r"\u043f\u0440\u0435\u043f\u043e\u0434\u0430\u0432\u0430\u0442\u0435\u043b\u044c"),
                ru(r"\u0444\u0438\u043e \u043f\u0440\u0435\u043f\u043e\u0434\u0430\u0432\u0430\u0442\u0435\u043b\u044f"),
            ),
            "room": (
                ru(r"\u0430\u0443\u0434\u0438\u0442\u043e\u0440\u0438\u044f"),
                ru(r"\u0430\u0443\u0434."),
                ru(r"\u043a\u0430\u0431\u0438\u043d\u0435\u0442"),
            ),
            "type": (
                ru(r"\u0432\u0438\u0434"),
                ru(r"\u0442\u0438\u043f"),
                ru(r"\u0444\u043e\u0440\u043c\u0430 \u0437\u0430\u043d\u044f\u0442\u0438\u044f"),
            ),
        }
    )
    group_regex: re.Pattern[str] = re.compile(
        ru(r"\b[\u0410-\u042fA-Z\u0401]{1,8}[-\s]?\d{1,3}(?:[-/]\d{1,4})?\b")
    )
    teacher_regex: re.Pattern[str] = re.compile(
        ru(r"\b[\u0410-\u042f\u0401][\u0430-\u044f\u0451]+(?:\s+[\u0410-\u042f\u0401]\.){1,2}\b")
    )


parser_config = ParserConfig()
