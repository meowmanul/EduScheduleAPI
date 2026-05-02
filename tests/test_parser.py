from io import BytesIO

from openpyxl import Workbook

from app.config.parser_config import ru
from app.services.downloader_service import DownloadedFile
from app.services.parser_service import parser_service


def test_parser_reads_tabular_xlsx_schedule():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = ru(r"\u0418\u0421-21")
    sheet.append(
        [
            ru(r"\u0414\u0430\u0442\u0430"),
            ru(r"\u0413\u0440\u0443\u043f\u043f\u0430"),
            ru(r"\u041f\u0430\u0440\u0430"),
            ru(r"\u0412\u0440\u0435\u043c\u044f"),
            ru(r"\u0414\u0438\u0441\u0446\u0438\u043f\u043b\u0438\u043d\u0430"),
            ru(r"\u041f\u0440\u0435\u043f\u043e\u0434\u0430\u0432\u0430\u0442\u0435\u043b\u044c"),
            ru(r"\u0410\u0443\u0434\u0438\u0442\u043e\u0440\u0438\u044f"),
            ru(r"\u0412\u0438\u0434"),
        ]
    )
    sheet.append(
        [
            "27.04.2026",
            ru(r"\u0418\u0421-21"),
            1,
            "09:00-10:30",
            ru(r"\u0418\u0441\u0442\u043e\u0440\u0438\u044f"),
            ru(r"\u0418\u0432\u0430\u043d\u043e\u0432 \u0418.\u0418."),
            "305",
            ru(r"\u043b\u0435\u043a\u0446\u0438\u044f"),
        ]
    )
    buffer = BytesIO()
    workbook.save(buffer)

    result = parser_service.parse_file(
        DownloadedFile(
            url="https://example.test/schedule.xlsx",
            filename="schedule.xlsx",
            content=buffer.getvalue(),
            institute="Test institute",
            course="1 course",
        )
    )

    assert len(result) == 1
    assert result[0].institute == "Test institute"
    assert result[0].course == "1 course"
    assert result[0].sheet == ru(r"\u0418\u0421-21")
    assert result[0].group == ru(r"\u0418\u0421-21")
    assert result[0].date.isoformat() == "2026-04-27"
    assert result[0].weekday == ru(r"\u041f\u043e\u043d\u0435\u0434\u0435\u043b\u044c\u043d\u0438\u043a")
    assert result[0].lessons[0].subject == ru(r"\u0418\u0441\u0442\u043e\u0440\u0438\u044f")
    assert result[0].lessons[0].teacher == ru(r"\u0418\u0432\u0430\u043d\u043e\u0432 \u0418.\u0418.")


def test_parser_uses_merged_cell_values():
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(
        [
            ru(r"\u0414\u0430\u0442\u0430"),
            ru(r"\u0413\u0440\u0443\u043f\u043f\u0430"),
            ru(r"\u041f\u0430\u0440\u0430"),
            ru(r"\u0414\u0438\u0441\u0446\u0438\u043f\u043b\u0438\u043d\u0430"),
        ]
    )
    sheet.merge_cells("A2:A3")
    sheet["A2"] = "27.04.2026"
    sheet.append([None, ru(r"\u0418\u0421-21"), 1, ru(r"\u0418\u0441\u0442\u043e\u0440\u0438\u044f")])
    sheet.append([None, ru(r"\u0418\u0421-21"), 2, ru(r"\u041c\u0430\u0442\u0435\u043c\u0430\u0442\u0438\u043a\u0430")])
    buffer = BytesIO()
    workbook.save(buffer)

    result = parser_service.parse_file(
        DownloadedFile(
            url="https://example.test/merged.xlsx",
            filename="merged.xlsx",
            content=buffer.getvalue(),
        )
    )

    assert len(result) == 1
    assert [lesson.subject for lesson in result[0].lessons] == [
        ru(r"\u0418\u0441\u0442\u043e\u0440\u0438\u044f"),
        ru(r"\u041c\u0430\u0442\u0435\u043c\u0430\u0442\u0438\u043a\u0430"),
    ]
