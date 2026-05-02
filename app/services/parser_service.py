from collections import defaultdict
from datetime import date, datetime, time
from io import BytesIO
import re
from typing import Any

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from app.config.parser_config import parser_config, ru
from app.models.schedule import Lesson, ScheduleDay
from app.services.downloader_service import DownloadedFile
from app.utils.logger import get_logger

logger = get_logger(__name__)

WEEKDAYS = {
    0: ru(r"\u041f\u043e\u043d\u0435\u0434\u0435\u043b\u044c\u043d\u0438\u043a"),
    1: ru(r"\u0412\u0442\u043e\u0440\u043d\u0438\u043a"),
    2: ru(r"\u0421\u0440\u0435\u0434\u0430"),
    3: ru(r"\u0427\u0435\u0442\u0432\u0435\u0440\u0433"),
    4: ru(r"\u041f\u044f\u0442\u043d\u0438\u0446\u0430"),
    5: ru(r"\u0421\u0443\u0431\u0431\u043e\u0442\u0430"),
    6: ru(r"\u0412\u043e\u0441\u043a\u0440\u0435\u0441\u0435\u043d\u044c\u0435"),
}
UNKNOWN_GROUP = ru(r"\u041d\u0435\u0438\u0437\u0432\u0435\u0441\u0442\u043d\u0430\u044f \u0433\u0440\u0443\u043f\u043f\u0430")


class ParserService:
    def parse_files(self, files: list[DownloadedFile]) -> list[ScheduleDay]:
        parsed: list[ScheduleDay] = []
        for file in files:
            try:
                parsed.extend(self.parse_file(file))
            except Exception:
                logger.exception("Failed to parse schedule file: %s", file.url)
        return parsed

    def parse_file(self, file: DownloadedFile) -> list[ScheduleDay]:
        workbook = load_workbook(BytesIO(file.content), data_only=True)
        days: list[ScheduleDay] = []
        for worksheet in workbook.worksheets:
            parsed_sheet = self._parse_sheet(worksheet, source=file.url)
            days.extend(self._with_source_metadata(parsed_sheet, file, worksheet.title))
        return self._merge_days(days)

    def _parse_sheet(self, worksheet: Worksheet, source: str) -> list[ScheduleDay]:
        values = self._expanded_values(worksheet)
        header_row, columns = self._detect_headers(values)
        matrix_header_row = self._detect_week_matrix_header(values)
        if matrix_header_row is not None:
            return self._parse_week_matrix(values, matrix_header_row + 1, worksheet.title, source)
        if columns:
            return self._parse_table(values, header_row + 1, columns, worksheet.title, source)
        return self._parse_heuristic(values, worksheet.title, source)

    def _expanded_values(self, worksheet: Worksheet) -> list[list[Any]]:
        merged_values: dict[tuple[int, int], Any] = {}
        for merged in worksheet.merged_cells.ranges:
            value = worksheet.cell(merged.min_row, merged.min_col).value
            for row in range(merged.min_row, merged.max_row + 1):
                for col in range(merged.min_col, merged.max_col + 1):
                    merged_values[(row, col)] = value

        rows: list[list[Any]] = []
        for row in range(1, worksheet.max_row + 1):
            rows.append(
                [
                    merged_values.get((row, col), worksheet.cell(row, col).value)
                    for col in range(1, worksheet.max_column + 1)
                ]
            )
        return rows

    def _detect_headers(self, rows: list[list[Any]]) -> tuple[int, dict[str, int]]:
        best_row = -1
        best_columns: dict[str, int] = {}
        for index, row in enumerate(rows[: parser_config.header_scan_rows]):
            columns: dict[str, int] = {}
            for col, cell in enumerate(row):
                normalized = self._norm(cell)
                if not normalized:
                    continue
                for field, aliases in parser_config.known_header_aliases.items():
                    if any(alias in normalized for alias in aliases):
                        columns.setdefault(field, col)
            if len(columns) > len(best_columns):
                best_row = index
                best_columns = columns
        return best_row, best_columns

    def _detect_week_matrix_header(self, rows: list[list[Any]]) -> int | None:
        odd_week = ru(r"\u043d\u0435\u0447\u0435\u0442\u043d\u0430\u044f \u043d\u0435\u0434\u0435\u043b\u044f")
        even_week = ru(r"\u0447\u0435\u0442\u043d\u0430\u044f \u043d\u0435\u0434\u0435\u043b\u044f")
        for index, row in enumerate(rows[: parser_config.header_scan_rows + 10]):
            normalized = [self._norm(cell) for cell in row]
            if odd_week in normalized and even_week in normalized:
                return index
        return None

    def _parse_week_matrix(
        self,
        rows: list[list[Any]],
        start_row: int,
        sheet_title: str,
        source: str,
    ) -> list[ScheduleDay]:
        # RGUK often publishes semester matrices: one sheet per group, rows are
        # weekdays/lesson slots, and subjects are split into odd/even week columns.
        group = self._extract_group(sheet_title) or self._find_group_in_rows(rows) or UNKNOWN_GROUP
        grouped: dict[tuple[str, str], list[Lesson]] = defaultdict(list)
        weekday_context: str | None = None

        for row in rows[start_row:]:
            weekday_context = self._normalize_weekday(self._value(row, 1)) or weekday_context
            number = self._parse_matrix_lesson_number(self._value(row, 2))
            if number is None:
                continue
            time_start, time_end = self._parse_time_range(self._value(row, 3), number)
            if time_start is None or time_end is None:
                continue

            odd_subject = self._value(row, 7)
            if odd_subject:
                grouped[(group, weekday_context or "")].append(
                    Lesson(
                        number=number,
                        timeStart=time_start,
                        timeEnd=time_end,
                        subject=odd_subject,
                        teacher=self._value(row, 6),
                        room=self._value(row, 4),
                        type=self._join_type(self._value(row, 5), ru(r"\u043d\u0435\u0447\u0435\u0442\u043d\u0430\u044f \u043d\u0435\u0434\u0435\u043b\u044f")),
                    )
                )

            even_subject = self._value(row, 8)
            if even_subject:
                grouped[(group, weekday_context or "")].append(
                    Lesson(
                        number=number,
                        timeStart=time_start,
                        timeEnd=time_end,
                        subject=even_subject,
                        teacher=self._value(row, 9),
                        room=self._value(row, 11),
                        type=self._join_type(self._value(row, 10), ru(r"\u0447\u0435\u0442\u043d\u0430\u044f \u043d\u0435\u0434\u0435\u043b\u044f")),
                    )
                )

        days: list[ScheduleDay] = []
        for (day_group, weekday), lessons in grouped.items():
            if not weekday or not lessons:
                continue
            days.append(
                ScheduleDay(
                    institute=None,
                    course=None,
                    group=day_group,
                    date=None,
                    weekday=weekday,
                    lessons=lessons,
                    source=source,
                )
            )
        return days

    def _parse_table(
        self,
        rows: list[list[Any]],
        start_row: int,
        columns: dict[str, int],
        sheet_title: str,
        source: str,
    ) -> list[ScheduleDay]:
        grouped: dict[tuple[str, date | None], list[Lesson]] = defaultdict(list)
        context_group = self._extract_group(sheet_title) or UNKNOWN_GROUP
        context_date: date | None = None
        empty_rows = 0

        for row in rows[start_row:]:
            text = " ".join(self._clean(cell) for cell in row if self._clean(cell))
            if not text:
                empty_rows += 1
                if empty_rows >= parser_config.max_empty_rows:
                    break
                continue
            empty_rows = 0

            context_group = self._value(row, columns.get("group")) or self._extract_group(text) or context_group
            context_date = self._parse_date(self._value(row, columns.get("date"))) or self._parse_date(text) or context_date

            subject = self._value(row, columns.get("subject"))
            if not subject:
                continue

            number = self._parse_lesson_number(self._value(row, columns.get("number")) or text)
            time_start, time_end = self._parse_time_range(self._value(row, columns.get("time")) or text, number)
            grouped[(context_group, context_date)].append(
                Lesson(
                    number=number,
                    timeStart=time_start,
                    timeEnd=time_end,
                    subject=subject,
                    teacher=self._value(row, columns.get("teacher")) or self._extract_teacher(text),
                    room=self._value(row, columns.get("room")),
                    type=self._value(row, columns.get("type")),
                )
            )

        return self._to_days(grouped, source)

    def _parse_heuristic(
        self, rows: list[list[Any]], sheet_title: str, source: str
    ) -> list[ScheduleDay]:
        # Adaptation point: if RGUK publishes a matrix layout with groups in
        # columns and dates in merged row headers, replace/extend this heuristic.
        grouped: dict[tuple[str, date | None], list[Lesson]] = defaultdict(list)
        context_group = self._extract_group(sheet_title) or UNKNOWN_GROUP
        context_date: date | None = None

        for row in rows:
            cells = [self._clean(cell) for cell in row if self._clean(cell)]
            if not cells:
                continue
            text = " ".join(cells)
            context_group = self._extract_group(text) or context_group
            context_date = self._parse_date(text) or context_date
            number = self._parse_lesson_number(text)
            subject = self._guess_subject(cells)
            if not subject or number is None:
                continue

            time_start, time_end = self._parse_time_range(text, number)
            grouped[(context_group, context_date)].append(
                Lesson(
                    number=number,
                    timeStart=time_start,
                    timeEnd=time_end,
                    subject=subject,
                    teacher=self._extract_teacher(text),
                    room=self._extract_room(text),
                    type=self._extract_type(text),
                )
            )

        return self._to_days(grouped, source)

    def _merge_days(self, days: list[ScheduleDay]) -> list[ScheduleDay]:
        merged: dict[tuple[str, date | None, str | None, str | None], ScheduleDay] = {}
        for day in days:
            key = (
                day.group.casefold(),
                day.date,
                day.weekday if day.date is None else None,
                day.source,
            )
            if key not in merged:
                merged[key] = day
            else:
                merged[key].lessons.extend(day.lessons)
        for day in merged.values():
            day.lessons.sort(key=lambda lesson: lesson.number or 999)
        return sorted(merged.values(), key=lambda item: (item.date or date.max, item.group))

    def _to_days(
        self, grouped: dict[tuple[str, date | None], list[Lesson]], source: str
    ) -> list[ScheduleDay]:
        days: list[ScheduleDay] = []
        for (group, day_date), lessons in grouped.items():
            if not lessons:
                continue
            days.append(
                ScheduleDay(
                    group=group,
                    date=day_date,
                    weekday=WEEKDAYS.get(day_date.weekday()) if day_date else None,
                    lessons=lessons,
                    source=source,
                )
            )
        return days

    def _with_source_metadata(
        self, days: list[ScheduleDay], file: DownloadedFile, sheet: str | None = None
    ) -> list[ScheduleDay]:
        return [
            day.model_copy(
                update={
                    "institute": file.institute,
                    "course": file.course or file.title,
                    "sourceName": file.filename,
                    "sheet": sheet or day.sheet,
                }
            )
            for day in days
        ]

    @staticmethod
    def _value(row: list[Any], index: int | None) -> str | None:
        if index is None or index >= len(row):
            return None
        return ParserService._clean(row[index])

    @staticmethod
    def _clean(value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        text = re.sub(r"\s+", " ", str(value)).strip()
        return text or None

    @staticmethod
    def _norm(value: Any) -> str:
        return (ParserService._clean(value) or "").casefold()

    def _extract_group(self, text: str | None) -> str | None:
        if not text:
            return None
        match = parser_config.group_regex.search(text)
        return match.group(0).replace(" ", "-") if match else None

    def _find_group_in_rows(self, rows: list[list[Any]]) -> str | None:
        for row in rows[: parser_config.header_scan_rows + 10]:
            for cell in row:
                group = self._extract_group(self._clean(cell))
                if group:
                    return group
        return None

    def _extract_teacher(self, text: str | None) -> str | None:
        if not text:
            return None
        match = parser_config.teacher_regex.search(text)
        return match.group(0) if match else None

    def _extract_room(self, text: str | None) -> str | None:
        if not text:
            return None
        match = re.search(
            ru(r"(?:\u0430\u0443\u0434\.?|\u043a\u0430\u0431\.?)\s*([\u0410-\u042fA-Z]?\d{2,4}[\u0410-\u042fA-Z]?)"),
            text,
            re.I,
        )
        return match.group(1) if match else None

    @staticmethod
    def _extract_type(text: str | None) -> str | None:
        if not text:
            return None
        lowered = text.casefold()
        for lesson_type in (
            ru(r"\u043b\u0435\u043a\u0446\u0438\u044f"),
            ru(r"\u043f\u0440\u0430\u043a\u0442\u0438\u043a\u0430"),
            ru(r"\u0441\u0435\u043c\u0438\u043d\u0430\u0440"),
            ru(r"\u043b\u0430\u0431\u043e\u0440\u0430\u0442\u043e\u0440\u043d\u0430\u044f"),
            ru(r"\u044d\u043a\u0437\u0430\u043c\u0435\u043d"),
            ru(r"\u0437\u0430\u0447\u0435\u0442"),
        ):
            if lesson_type in lowered:
                return lesson_type
        return None

    @staticmethod
    def _join_type(base_type: str | None, week_type: str) -> str:
        return f"{base_type}; {week_type}" if base_type else week_type

    @staticmethod
    def _normalize_weekday(value: str | None) -> str | None:
        if not value:
            return None
        mapping = {
            ru(r"\u043f\u043d"): WEEKDAYS[0],
            ru(r"\u0432\u0442"): WEEKDAYS[1],
            ru(r"\u0441\u0440"): WEEKDAYS[2],
            ru(r"\u0447\u0442"): WEEKDAYS[3],
            ru(r"\u043f\u0442"): WEEKDAYS[4],
            ru(r"\u0441\u0431"): WEEKDAYS[5],
            ru(r"\u0432\u0441"): WEEKDAYS[6],
        }
        normalized = value.casefold().strip(". ")
        return mapping.get(normalized)

    def _parse_date(self, value: str | None) -> date | None:
        if not value:
            return None
        iso_match = re.search(r"\b\d{4}-\d{2}-\d{2}\b", value)
        if iso_match:
            return date.fromisoformat(iso_match.group(0))
        date_match = re.search(r"\b\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?\b", value)
        if date_match:
            raw = date_match.group(0).replace("/", ".")
            parts = raw.split(".")
            if len(parts) == 2:
                raw = f"{raw}.{date.today().year}"
            for fmt in parser_config.date_formats:
                try:
                    return datetime.strptime(raw, fmt).date()
                except ValueError:
                    continue
        return None

    @staticmethod
    def _parse_lesson_number(value: str | None) -> int | None:
        if not value:
            return None
        match = re.search(
            ru(r"(?:^|\D)([1-9])(?:\s*(?:\u043f\u0430\u0440\u0430|\.|$)|\D)"),
            value.casefold(),
        )
        return int(match.group(1)) if match else None

    @staticmethod
    def _parse_matrix_lesson_number(value: str | None) -> int | None:
        if not value:
            return None
        normalized = value.strip()
        return int(normalized) if re.fullmatch(r"[1-9]", normalized) else None

    @staticmethod
    def _parse_time_range(value: str | None, number: int | None) -> tuple[time | None, time | None]:
        if value:
            match = re.search(r"(\d{1,2})[:.](\d{2})\s*[-\u2013\u2014]\s*(\d{1,2})[:.](\d{2})", value)
            if match:
                return (
                    time(int(match.group(1)), int(match.group(2))),
                    time(int(match.group(3)), int(match.group(4))),
                )
        if number is not None:
            for configured_number, start, end in parser_config.lesson_time_patterns:
                if int(configured_number) == number:
                    start_time = datetime.strptime(start, "%H:%M").time()
                    end_time = datetime.strptime(end, "%H:%M").time()
                    return start_time, end_time
        return None, None

    @staticmethod
    def _guess_subject(cells: list[str]) -> str | None:
        ignored = (
            ru(r"\u0434\u0430\u0442\u0430"),
            ru(r"\u0433\u0440\u0443\u043f\u043f\u0430"),
            ru(r"\u043f\u0430\u0440\u0430"),
            ru(r"\u0432\u0440\u0435\u043c\u044f"),
        )
        candidates = [
            cell
            for cell in cells
            if not any(word in cell.casefold() for word in ignored)
            and not re.fullmatch(r"\d{1,2}[:.]\d{2}.*", cell)
        ]
        return max(candidates, key=len) if candidates else None


parser_service = ParserService()
