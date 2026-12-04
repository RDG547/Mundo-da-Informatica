"""Private OpenList preflight for a dedicated MediaFire test mount."""

from __future__ import annotations

import ipaddress
import json
import os
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

_MAX_JSON = 256 * 1024
_REDIRECTS = {301, 302, 303, 307, 308}
MEDIAFIRE_PROVIDER = "openlist_mediafire"


class OpenListError(RuntimeError):
    """Stable diagnostics that do not contain paths, URLs or credentials."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _safe_test_path(value: str) -> str:
    parts = value.split("/")
    if (
        len(parts) < 3 or parts[0] != "" or any(
            not p or p in {".", ".."} or chr(92) in p or any(ord(c) < 32 or ord(c) == 127 for c in p)
            for p in parts[1:]
        )
    ):
        raise OpenListError("invalid_test_path")
    return value


def _openlist_origin(value: str) -> str:
    value = value.strip().rstrip("/")
    try:
        info = urlsplit(value)
        port = info.port
        local = info.hostname == "localhost" or (
            info.hostname is not None
            and info.hostname in {"127.0.0.1", "::1"}
            and ipaddress.ip_address(info.hostname).is_loopback
        )
        if (
            not info.hostname or info.username or info.password or info.path or info.query or info.fragment
            or port == 0 or (info.scheme != "https" and not (info.scheme == "http" and local))
        ):
            raise ValueError
    except ValueError:
        raise OpenListError("invalid_openlist_origin") from None
    return value


def _direct_mediafire_url(value: object) -> str:
    if not isinstance(value, str) or any(ord(c) <= 32 or ord(c) == 127 for c in value):
        raise OpenListError("not_direct_mediafire_link")
    try:
        info = urlsplit(value)
        host = info.hostname or ""
        if (
            info.scheme != "https" or info.port not in (None, 443) or info.username or info.password
            or not (host == "mediafire.com" or host.endswith(".mediafire.com"))
        ):
            raise ValueError
    except ValueError:
        raise OpenListError("not_direct_mediafire_link") from None
    return value


class OpenListMediaFireProbe:
    """Read-only probe; it never exposes links or sends credentials to MediaFire."""

    def __init__(self, base_url: str, token: str, *, timeout: float = 8, opener=None) -> None:
        self.base_url = _openlist_origin(base_url)
        self.token = token.strip()
        if not self.token or any(not 33 <= ord(c) <= 126 for c in self.token):
            raise OpenListError("missing_or_invalid_openlist_token")
        self.timeout = timeout
        self._opener = opener if opener is not None else build_opener(ProxyHandler({}), _NoRedirect())

    def _json(self, path: str, body: dict) -> dict:
        request = Request(
            self.base_url + path,
            data=json.dumps(body).encode(),
            headers={
                "Authorization": self.token,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                if response.status in {401, 403}:
                    raise OpenListError("openlist_access_rejected")
                if response.status != 200:
                    raise OpenListError("openlist_unavailable")
                blob = response.read(_MAX_JSON + 1)
                if len(blob) > _MAX_JSON:
                    raise OpenListError("invalid_openlist_response")
                result = json.loads(blob)
        except HTTPError as exc:
            exc.close()
            reason = "openlist_access_rejected" if exc.code in {401, 403} else "openlist_unavailable"
            raise OpenListError(reason) from None
        except (URLError, OSError):
            raise OpenListError("openlist_unavailable") from None
        except (ValueError, RecursionError):
            raise OpenListError("invalid_openlist_response") from None
        if not isinstance(result, dict) or type(result.get("code")) is not int:
            raise OpenListError("invalid_openlist_response")

        code = result["code"]
        if code != 200:
            message = str(result.get("message", "")).lower()
            if any(marker in message for marker in (
                "invalid session token", "session token expired", "session token is invalid",
                "invalid session_token", "session_token expired", "session token has expired",
            )):
                raise OpenListError("mediafire_session_rejected")
            if code in {401, 403}:
                raise OpenListError("openlist_access_rejected")
            if code == 404 or "object not found" in message:
                raise OpenListError("test_resource_not_found")
            raise OpenListError("openlist_storage_error")
        data = result.get("data")
        if not isinstance(data, dict):
            raise OpenListError("invalid_openlist_response")
        return data

    def _probe_download(self, link: str) -> None:
        for _ in range(4):
            request = Request(
                _direct_mediafire_url(link),
                headers={"Range": "bytes=0-0", "Accept-Encoding": "identity"},
                method="GET",
            )
            try:
                with self._opener.open(request, timeout=self.timeout) as response:
                    if response.status not in {200, 206}:
                        raise OpenListError("mediafire_download_unavailable")
                    content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                    disposition = response.headers.get("Content-Disposition", "").lower()
                    if (
                        not content_type or content_type in {"text/html", "application/xhtml+xml"}
                        or (content_type in {"text/plain", "application/json", "application/xml", "text/xml"}
                            and not disposition.startswith("attachment"))
                        or not response.read(1)
                    ):
                        raise OpenListError("mediafire_link_did_not_deliver_file")
                    return
            except HTTPError as exc:
                location = exc.headers.get("Location")
                exc.close()
                if exc.code in _REDIRECTS and location:
                    link = urljoin(link, location)
                    continue
                raise OpenListError("mediafire_download_unavailable") from None
            except (URLError, OSError):
                raise OpenListError("mediafire_download_unavailable") from None
        raise OpenListError("mediafire_download_unavailable")

    def resolve(self, path: str) -> str:
        """Resolve the MediaFire object when needed; never persist the returned URL."""
        path = _safe_test_path(path)
        data = self._json("/api/fs/get", {"path": path})
        if str(data.get("provider", "")).casefold() != "mediafire":
            raise OpenListError("test_mount_is_not_mediafire")
        if data.get("is_dir") is not False or data.get("name") != PurePosixPath(path).name:
            raise OpenListError("test_resource_not_found")
        return _direct_mediafire_url(data.get("raw_url"))

    def validate(self, test_file: str) -> None:
        path = _safe_test_path(test_file)
        self._json("/api/fs/list", {
            "path": str(PurePosixPath(path).parent), "page": 1, "per_page": 1, "refresh": True,
        })
        self._probe_download(self.resolve(path))


def resolve_configured_mediafire_file(path: str) -> str:
    """Use the privately configured mount only when delivery is explicitly enabled."""
    if os.environ.get("OPENLIST_MEDIAFIRE_DELIVERY_ENABLED", "").strip().lower() != "true":
        raise OpenListError("delivery_disabled")
    root = os.environ.get("OPENLIST_MEDIAFIRE_ROOT", "").strip()
    parts = root.split("/")
    if not root or parts[0] != "" or not all(
        part and part not in {".", ".."} and chr(92) not in part
        and all(32 <= ord(c) != 127 for c in part)
        for part in parts[1:]
    ):
        raise OpenListError("invalid_openlist_root")
    path = _safe_test_path(path or "")
    if not path.startswith(root + "/"):
        raise OpenListError("path_outside_openlist_root")
    return OpenListMediaFireProbe(
        os.environ.get("OPENLIST_MEDIAFIRE_URL", ""),
        os.environ.get("OPENLIST_MEDIAFIRE_TOKEN", ""),
    ).resolve(path)
