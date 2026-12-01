"""Private, optional cache storage for one local operator.

Paths are checked before operations; this is not a concurrent hostile-filesystem
security boundary. Records are validated again by the service before use.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import tempfile
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .models import WeatherError, parse_timestamp

NAMESPACE = "weather-cli-v1"
MARKER = b"weather-cli cache version 1\n"
MAX_CACHE_BYTES = 300 * 1024
FORMAT = "weather-cli-cache-v1"


class CacheError(WeatherError):
    """An unsafe, corrupt, or inaccessible cache cannot be used."""


class CacheMiss(CacheError):
    """There is no cached response for this exact request."""


class CacheExpired(CacheError):
    """The cached response has reached its expiration boundary."""


def utc_now() -> datetime:
    return datetime.now(UTC)


def _reject_constant(value: str) -> None:
    raise ValueError(f"Nonfinite JSON constant: {value}")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def cache_key(endpoint: str, params: Mapping[str, Any]) -> str:
    """Include the endpoint and every response-relevant request parameter."""
    return hashlib.sha256(_json([endpoint, dict(params)]).encode()).hexdigest()


def _check_directories(path: Path, *, create: bool = False) -> bool:
    """Walk the lexical absolute path without resolving away symbolic links."""
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current /= part
        try:
            info = current.lstat()
        except FileNotFoundError:
            if not create:
                return False
            current.mkdir(mode=0o700)
            info = current.lstat()
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            raise CacheError(
                "Unsafe cache path: every component must be a directory, not a symlink."
            )
    return True


def _read_regular(path: Path, limit: int = MAX_CACHE_BYTES) -> bytes:
    """Refuse links and bound allocation even when file size changes while read."""
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise CacheError("Unsafe cache entry: expected a regular file with one link.")
    if info.st_size > limit:
        raise CacheError("Corrupt cache entry: file exceeds the size limit.")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1:
            raise CacheError(
                "Unsafe cache entry: expected a regular file with one link."
            )
        if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
            raise CacheError("Unsafe cache entry: file changed during inspection.")
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise CacheError("Corrupt cache entry: file exceeds the size limit.")
    return raw


class Cache:
    """Own only a marked namespace and exact, versioned response records."""

    def __init__(self, directory: Path, clock: Callable[[], datetime] = utc_now):
        directory = Path(directory)
        if ".." in directory.parts:
            raise CacheError(
                "Unsafe cache path: parent traversal ('..') is not accepted."
            )
        self.directory = directory.absolute()
        self.namespace = self.directory / NAMESPACE
        self.clock = clock
        try:
            _check_directories(self.directory)
            if self.namespace.exists() or self.namespace.is_symlink():
                self._namespace_exists()
        except OSError as exc:
            raise CacheError("Cannot inspect cache directory.") from exc

    def _namespace_exists(self) -> bool:
        if not _check_directories(self.namespace):
            return False
        marker = self.namespace / ".owner"
        try:
            if _read_regular(marker, len(MARKER)) != MARKER:
                raise CacheError(
                    "Unrecognized cache namespace: ownership marker does not match."
                )
        except FileNotFoundError as exc:
            raise CacheError(
                "Unrecognized cache namespace: ownership marker is missing."
            ) from exc
        return True

    def _prepare_namespace(self) -> None:
        if self._namespace_exists():
            return
        _check_directories(self.directory, create=True)
        self.namespace.mkdir(mode=0o700)
        fd = os.open(
            self.namespace / ".owner", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
        )
        with os.fdopen(fd, "wb") as stream:
            stream.write(MARKER)
            stream.flush()
            os.fsync(stream.fileno())

    def _record(
        self, path: Path, endpoint: str, params: Mapping[str, Any]
    ) -> tuple[dict, datetime]:
        try:
            value = json.loads(
                _read_regular(path).decode("utf-8"),
                parse_constant=_reject_constant,
                object_pairs_hook=_unique_object,
            )
            # JSON number overflow (for example 1e999) is not parse_constant.
            _json(value)
            if (
                not isinstance(value, dict)
                or set(value)
                != {"format", "endpoint", "params", "retrieved_at", "data"}
                or value["format"] != FORMAT
                or value["endpoint"] != endpoint
                or value["params"] != dict(params)
                or not isinstance(value["data"], dict)
            ):
                raise ValueError("Record contract or request does not match")
            timestamp = value["retrieved_at"]
            if not isinstance(timestamp, str) or not timestamp.endswith(
                ("Z", "+00:00")
            ):
                raise ValueError("Retrieval timestamp must explicitly identify UTC")
            retrieved_at = parse_timestamp(timestamp)
            if retrieved_at > self.clock():
                raise ValueError("Retrieval timestamp is in the future")
            return value["data"], retrieved_at
        except (
            ValueError,
            TypeError,
            UnicodeError,
            RecursionError,
            WeatherError,
        ) as exc:
            if isinstance(exc, CacheError):
                raise
            raise CacheError(
                "Corrupt cache entry: invalid record or retrieval timestamp."
            ) from exc

    def get(
        self, endpoint: str, params: Mapping[str, Any], ttl: timedelta
    ) -> tuple[dict, datetime]:
        try:
            if not self._namespace_exists():
                raise CacheMiss(
                    "Cache miss: no cached response; "
                    "run online with this cache directory first."
                )
            path = self.namespace / f"{cache_key(endpoint, params)}.json"
            try:
                data, retrieved_at = self._record(path, endpoint, params)
            except FileNotFoundError as exc:
                raise CacheMiss(
                    "Cache miss: no response for this exact location and units."
                ) from exc
            if self.clock() - retrieved_at >= ttl:
                raise CacheExpired(
                    "Cache expired: refresh online before using offline mode."
                )
            return data, retrieved_at
        except OSError as exc:
            raise CacheError("Cannot read cache entry.") from exc

    def put(
        self,
        endpoint: str,
        params: Mapping[str, Any],
        data: dict,
        retrieved_at: datetime,
    ) -> None:
        temporary: Path | None = None
        try:
            if not isinstance(data, dict):
                raise CacheError("Cache responses must be JSON objects.")
            if retrieved_at.tzinfo is None or retrieved_at.utcoffset() != timedelta(0):
                raise CacheError(
                    "Cache retrieval timestamps must be timezone-aware UTC."
                )
            if retrieved_at > self.clock():
                raise CacheError("Cache retrieval timestamp cannot be in the future.")
            record = {
                "format": FORMAT,
                "endpoint": endpoint,
                "params": dict(params),
                "retrieved_at": retrieved_at.isoformat().replace("+00:00", "Z"),
                "data": data,
            }
            raw = (_json(record) + "\n").encode()
            if len(raw) > MAX_CACHE_BYTES:
                raise CacheError("Cache response exceeds the size limit.")
            self._prepare_namespace()
            path = self.namespace / f"{cache_key(endpoint, params)}.json"
            if path.exists() or path.is_symlink():
                self._record(path, endpoint, params)
            fd, name = tempfile.mkstemp(
                prefix=".write-", suffix=".tmp", dir=self.namespace
            )
            temporary = Path(name)
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            # Recheck before replacement. A single operator is required.
            self._namespace_exists()
            if path.exists() or path.is_symlink():
                self._record(path, endpoint, params)
            os.replace(temporary, path)
            temporary = None
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            raise CacheError("Cannot safely write cache entry.") from exc
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
