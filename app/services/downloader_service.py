from dataclasses import dataclass
from pathlib import PurePosixPath
import asyncio
import re
from urllib.parse import unquote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.config.parser_config import parser_config
from app.config.settings import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class ScheduleLink:
    url: str
    filename: str
    title: str
    institute: str | None = None
    course: str | None = None


@dataclass(frozen=True)
class DownloadedFile:
    url: str
    filename: str
    content: bytes
    title: str | None = None
    institute: str | None = None
    course: str | None = None


class DownloaderService:
    def __init__(self) -> None:
        self._timeout = httpx.Timeout(settings.request_timeout_seconds)
        self._headers = {"User-Agent": settings.user_agent}
        self._insecure_hosts: set[str] = set()

    async def find_xlsx_links(self) -> list[ScheduleLink]:
        response = await self._get(str(settings.schedule_page_url))
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        links: list[ScheduleLink] = []
        seen: set[str] = set()
        for tag in soup.find_all("a", href=True):
            href = tag["href"].strip()
            absolute = urljoin(str(settings.schedule_page_url), href)
            path = unquote(urlparse(absolute).path).lower()
            filename = self._filename_from_url(absolute)
            if (
                path.endswith(".xlsx")
                and absolute not in seen
                and self._looks_like_schedule_file(filename.casefold())
            ):
                seen.add(absolute)
                title = tag.get_text(" ", strip=True) or filename
                institute = self._derive_institute(title or filename) or self._nearest_heading(tag)
                links.append(
                    ScheduleLink(
                        url=absolute,
                        filename=filename,
                        title=title,
                        institute=institute,
                        course=title,
                    )
                )

        logger.info("Found %s XLSX links on schedule page", len(links))
        return links[: settings.max_download_files]

    async def download_files(self, links: list[ScheduleLink]) -> list[DownloadedFile]:
        semaphore = asyncio.Semaphore(settings.download_concurrency)

        async def download_one(link: ScheduleLink) -> DownloadedFile | None:
            async with semaphore:
                return await self._download_one(link)

        downloaded = await asyncio.gather(*(download_one(link) for link in links))
        return [file for file in downloaded if file is not None]

    async def _download_one(self, link: ScheduleLink) -> DownloadedFile | None:
        try:
            response = await self._get(link.url)
            response.raise_for_status()
            return DownloadedFile(
                url=link.url,
                filename=link.filename,
                content=response.content,
                title=link.title,
                institute=link.institute,
                course=link.course,
            )
        except Exception:
            logger.exception("Failed to download schedule file: %s", link.url)
            return None

    async def _get(self, url: str) -> httpx.Response:
        host = urlparse(url).netloc
        if host in self._insecure_hosts:
            async with self._client(verify=False) as client:
                return await client.get(url)
        try:
            async with self._client(verify=settings.schedule_ssl_verify) as client:
                return await client.get(url)
        except httpx.ConnectError as exc:
            if not self._should_retry_without_ssl_verification(exc):
                raise
            self._insecure_hosts.add(host)
            logger.warning(
                "SSL certificate verification failed for %s. Retrying with verification disabled.",
                url,
            )
            async with self._client(verify=False) as client:
                return await client.get(url)

    def _client(self, verify: bool) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=self._timeout,
            follow_redirects=True,
            headers=self._headers,
            verify=verify,
        )

    @staticmethod
    def _should_retry_without_ssl_verification(exc: httpx.ConnectError) -> bool:
        if not settings.allow_insecure_ssl_fallback or not settings.schedule_ssl_verify:
            return False
        return "CERTIFICATE_VERIFY_FAILED" in str(exc)

    @staticmethod
    def _filename_from_url(url: str) -> str:
        path = unquote(urlparse(url).path)
        return PurePosixPath(path).name or "schedule.xlsx"

    @staticmethod
    def _looks_like_schedule_file(filename: str) -> bool:
        return not any(
            keyword.casefold() in filename
            for keyword in parser_config.excluded_link_keywords
        )

    @staticmethod
    def _nearest_heading(tag) -> str | None:
        heading_names = {"h1", "h2", "h3", "h4", "h5", "h6"}
        for previous in tag.find_all_previous():
            if previous.name in heading_names:
                text = previous.get_text(" ", strip=True)
                if text:
                    return text
        return None

    @staticmethod
    def _derive_institute(title: str) -> str | None:
        cleaned = title.removesuffix(".xlsx").strip()
        patterns = (
            r"\d+\s*курс\s*-\s*(.+?)\s*-\s*\d{4}",
            r"\d+\s*курс\s+([А-ЯЁA-Z][А-ЯЁA-Zа-яёA-ZиТЦПЭ]{1,16})\b",
            r"^([А-ЯЁA-Z][А-ЯЁA-Zа-яёA-ZиТЦПЭ]{1,16})[_-]",
        )
        for pattern in patterns:
            match = re.search(pattern, cleaned, re.I)
            if match:
                value = match.group(1).strip(" _-")
                if value.casefold() not in {"веч", "магистратура", "филиал"}:
                    return value
        return None


downloader_service = DownloaderService()
