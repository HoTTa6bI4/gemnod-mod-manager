"""
Public-file download URL resolvers.

Supported sources:
    - Direct HTTP/HTTPS URLs
    - Public Yandex Disk links
    - Public Google Drive file links

No OAuth or user account is required. Cloud-hosted files must be publicly
accessible to anyone who has the link.

Usage:
    from downloaders import DownloadManager

    downloader = DownloadManager()
    direct_url = downloader.resolve(source_url)

    response = requests.get(direct_url, stream=True, timeout=30)

Notes:
    Google Drive may still reject downloads because of quota limits, access
    restrictions, or anti-abuse checks. This module does not bypass those
    restrictions.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from urllib.parse import parse_qs, quote, urlparse

import requests


class DownloadResolverError(Exception):
    """Raised when a source URL cannot be resolved to a download URL."""


class DownloadResolver(ABC):
    """Base interface for source-specific download URL resolvers."""

    @abstractmethod
    def can_resolve(self, url: str) -> bool:
        """Return True if this resolver recognizes the URL."""

    @abstractmethod
    def resolve(self, url: str) -> str:
        """Return a URL that can be used to download the file."""


class DirectDownloadResolver(DownloadResolver):
    """Pass through ordinary HTTP and HTTPS download URLs."""

    def can_resolve(self, url: str) -> bool:
        parsed = urlparse(url)
        return parsed.scheme.lower() in ("http", "https")

    def resolve(self, url: str) -> str:
        if not self.can_resolve(url):
            raise DownloadResolverError(f"Unsupported URL: {url}")
        return url


class YandexDiskResolver(DownloadResolver):
    """Resolve a public Yandex Disk share link using its public API."""

    API_URL = (
        "https://cloud-api.yandex.net/v1/disk/public/resources/download"
    )

    def __init__(self, session: requests.Session | None = None, timeout: int = 20):
        self.session = session or requests.Session()
        self.timeout = timeout

    def can_resolve(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return host == "disk.yandex.ru" or host.endswith(".disk.yandex.ru") \
            or host == "yadi.sk" or host.endswith(".yadi.sk")

    def resolve(self, url: str) -> str:
        if not self.can_resolve(url):
            raise DownloadResolverError(f"Not a Yandex Disk URL: {url}")

        try:
            response = self.session.get(
                self.API_URL,
                params={"public_key": url},
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as err:
            raise DownloadResolverError(
                f"Yandex Disk API request failed: {err}"
            ) from err
        except ValueError as err:
            raise DownloadResolverError(
                "Yandex Disk API returned invalid JSON"
            ) from err

        href = data.get("href")
        if not isinstance(href, str) or not href:
            description = data.get("description", "Download URL was not returned")
            raise DownloadResolverError(f"Yandex Disk: {description}")

        return href


class GoogleDriveResolver(DownloadResolver):
    """
    Build a guest-accessible Google Drive download URL.

    Google Drive's public download endpoint can return a confirmation page
    for large files. The `confirm=t` parameter handles the common warning
    interstitial, but Google may change this behavior or deny downloads due
    to quota/access restrictions.
    """

    DOWNLOAD_URL = "https://drive.google.com/uc"

    def __init__(self):
        pass

    @staticmethod
    def _extract_file_id(url: str) -> str | None:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()

        if not (
                host == "drive.google.com"
                or host.endswith(".drive.google.com")
        ):
            return None

        # Common format: /file/d/FILE_ID/view
        match = re.search(r"/file/d/([a-zA-Z0-9_-]+)", parsed.path)
        if match:
            return match.group(1)

        # Alternate format: /uc?id=FILE_ID or /open?id=FILE_ID
        query = parse_qs(parsed.query)
        file_id = query.get("id", [None])[0]
        if file_id:
            return file_id

        return None

    def can_resolve(self, url: str) -> bool:
        return self._extract_file_id(url) is not None

    def resolve(self, url: str) -> str:
        file_id = self._extract_file_id(url)
        if not file_id:
            raise DownloadResolverError(
                f"Could not extract a Google Drive file ID from: {url}"
            )

        # This is a guest-accessible endpoint for files shared publicly.
        # `confirm=t` handles the common large-file confirmation screen.
        return (
            f"{self.DOWNLOAD_URL}"
            f"?export=download&id={quote(file_id)}&confirm=t"
        )


class DownloadManager:
    """
    Select the first resolver that recognizes a URL.

    The direct resolver is deliberately used as the fallback for any valid
    HTTP/HTTPS URL, so unknown hosts retain the existing direct-download
    behavior.
    """

    def __init__(self, resolvers: list[DownloadResolver] | None = None):
        self.resolvers = resolvers or [
            YandexDiskResolver(),
            GoogleDriveResolver(),
            DirectDownloadResolver(),
        ]

    def resolve(self, url: str) -> str:
        if not isinstance(url, str) or not url.strip():
            raise DownloadResolverError("Download URL is empty")

        url = url.strip()

        for resolver in self.resolvers:
            if resolver.can_resolve(url):
                return resolver.resolve(url)

        raise DownloadResolverError(
            f"No downloader supports this URL: {url}"
        )


if __name__ == "__main__":
    from downloaders import DownloadManager

    url = "https://drive.google.com/file/d/1MzVwAe2Pc42BOUuRLSBd6o5TE-w_C7AG/view?usp=drive_link"

    manager = DownloadManager()
    direct_url = manager.resolve(url)

    print(direct_url)
