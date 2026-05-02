# RGUK Schedule API

FastAPI backend for RGUK schedule files from `https://rguk.ru/students/schedule/`.

The service downloads XLSX files, parses sheets with `openpyxl`, stores the parsed result in memory and in `data/schedule_cache.json`, and exposes JSON through REST endpoints.

## Run

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

API base URL: `http://127.0.0.1:8000`.

## Endpoints

- `GET /api/schedule` - current cached schedule.
- `GET /api/schedule?group=KDK-9-125` - filter by group.
- `GET /api/schedule?teacher=Ivanov` - filter by teacher.
- `GET /api/schedule?institute=ID&course=1` - filter by institute/section and course/file title.
- `GET /api/schedule?date=2026-04-27` - filter by date when source file contains dates.
- `POST /api/schedule/refresh` - start refresh in background.
- `GET /api/schedule/refresh` - browser-friendly refresh start.
- `GET /api/schedule/refresh/status` - background refresh state.
- `GET /api/health` - service and refresh status.

`/api/schedule/refresh` returns immediately. While refresh is running, other API calls keep serving the previous cache.

## RGUK Structure

The RGUK page is organized as institute/section blocks, course links, and XLSX files. Each XLSX can contain many sheets, where each sheet usually represents one group.

The API keeps that hierarchy in every schedule item:

```json
{
  "institute": "KOLLEDZH",
  "course": "1 kurs - KOLLEDZH - 2025.xlsx",
  "group": "KDK-9-125",
  "weekday": "Ponedelnik",
  "sheet": "kdk-9-125",
  "sourceName": "1 kurs - KOLLEDZH - 2025.xlsx",
  "source": "https://rguk.ru/upload/..."
}
```

Runtime JSON will contain Russian values from the source files; this README keeps ASCII text to avoid Windows encoding issues.

## Parser Notes

Current RGUK course files often use a weekly matrix format:

- one sheet per group;
- rows are weekdays and lesson slots;
- columns are split into odd/even week subjects.

This is handled in `ParserService._parse_week_matrix`. If an institute publishes another XLSX layout, add a new parsing strategy near that method.

## SSL

The RGUK server may have an incomplete certificate chain for Python/httpx. The downloader first tries normal SSL verification, then falls back to `verify=False` when `ALLOW_INSECURE_SSL_FALLBACK=true`.

To disable fallback:

```env
ALLOW_INSECURE_SSL_FALLBACK=false
```

## Tests

```bash
python -m pytest
```
