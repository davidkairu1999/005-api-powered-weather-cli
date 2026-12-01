"""Synthetic cache records; no HTTP calls and no real location history."""

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from weather_cli.cache import (
    MAX_CACHE_BYTES,
    NAMESPACE,
    Cache,
    CacheError,
    CacheExpired,
    CacheMiss,
    cache_key,
)

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
ENDPOINT = "https://api.open-meteo.com/v1/forecast"
PARAMS = {"latitude": 42.36, "longitude": -71.06, "temperature_unit": "celsius"}
TTL = timedelta(minutes=10)
DATA = {"current": {"temperature_2m": 10.0}}


def make_cache(tmp_path: Path, now: datetime = NOW) -> Cache:
    return Cache(tmp_path / "cache", clock=lambda: now)


def record_path(cache: Cache, params: dict = PARAMS) -> Path:
    return cache.namespace / f"{cache_key(ENDPOINT, params)}.json"


def test_miss_does_not_create_directory(tmp_path):
    cache = make_cache(tmp_path)
    with pytest.raises(CacheMiss, match="Cache miss"):
        cache.get(ENDPOINT, PARAMS, TTL)
    assert not cache.directory.exists()


def test_round_trip_atomic_replacement_and_unrelated_file_preserved(tmp_path):
    cache = make_cache(tmp_path)
    cache.directory.mkdir()
    unrelated = cache.directory / "notes.txt"
    unrelated.write_text("keep me")
    cache.put(ENDPOINT, PARAMS, DATA, NOW)
    assert cache.get(ENDPOINT, PARAMS, TTL) == (DATA, NOW)
    cache.put(ENDPOINT, PARAMS, {"updated": True}, NOW)
    assert cache.get(ENDPOINT, PARAMS, TTL) == ({"updated": True}, NOW)
    assert unrelated.read_text() == "keep me"
    assert not list(cache.namespace.glob(".write-*"))
    assert record_path(cache).stat().st_mode & 0o777 == 0o600


def test_expiration_boundary_and_refresh(tmp_path):
    cache = make_cache(tmp_path)
    cache.put(ENDPOINT, PARAMS, DATA, NOW - TTL + timedelta(microseconds=1))
    assert cache.get(ENDPOINT, PARAMS, TTL)[0] == DATA
    cache.put(ENDPOINT, PARAMS, DATA, NOW - TTL)
    with pytest.raises(CacheExpired, match="expired"):
        cache.get(ENDPOINT, PARAMS, TTL)
    cache.put(ENDPOINT, PARAMS, DATA, NOW)
    assert cache.get(ENDPOINT, PARAMS, TTL)[1] == NOW


def test_keys_include_endpoint_units_and_every_parameter(tmp_path):
    assert cache_key(ENDPOINT, PARAMS) == cache_key(
        ENDPOINT, dict(reversed(list(PARAMS.items())))
    )
    imperial = PARAMS | {"temperature_unit": "fahrenheit"}
    assert cache_key(ENDPOINT, PARAMS) != cache_key(ENDPOINT, imperial)
    assert cache_key(ENDPOINT, PARAMS) != cache_key(ENDPOINT + "/other", PARAMS)
    assert cache_key(ENDPOINT, PARAMS) != cache_key(ENDPOINT, PARAMS | {"extra": 1})
    cache = make_cache(tmp_path)
    cache.put(ENDPOINT, PARAMS, DATA, NOW)
    with pytest.raises(CacheMiss):
        cache.get(ENDPOINT, imperial, TTL)


@pytest.mark.parametrize(
    "payload", [b"broken", b"[]", b'{"x":NaN}', b'{"x":1,"x":2}', b"\xff"]
)
def test_corruption_fails_closed_without_overwrite(tmp_path, payload):
    cache = make_cache(tmp_path)
    cache.put(ENDPOINT, PARAMS, DATA, NOW)
    path = record_path(cache)
    path.write_bytes(payload)
    with pytest.raises(CacheError, match="Corrupt"):
        cache.get(ENDPOINT, PARAMS, TTL)
    with pytest.raises(CacheError, match="Corrupt"):
        cache.put(ENDPOINT, PARAMS, DATA, NOW)
    assert path.read_bytes() == payload


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("format", "unrelated"),
        ("endpoint", "other"),
        ("params", {}),
        ("data", []),
        ("retrieved_at", "2026-12-01T12:00:01Z"),
        ("retrieved_at", "2026-12-01T12:00:00"),
        ("retrieved_at", "not-a-dateZ"),
        ("retrieved_at", None),
    ],
)
def test_invalid_record_contract(tmp_path, field, value):
    cache = make_cache(tmp_path)
    cache.put(ENDPOINT, PARAMS, DATA, NOW)
    path = record_path(cache)
    record = json.loads(path.read_text())
    record[field] = value
    path.write_text(json.dumps(record))
    with pytest.raises(CacheError, match="Corrupt"):
        cache.get(ENDPOINT, PARAMS, TTL)


def test_oversized_read_and_write(tmp_path):
    cache = make_cache(tmp_path)
    cache.put(ENDPOINT, PARAMS, DATA, NOW)
    record_path(cache).write_bytes(b" " * (MAX_CACHE_BYTES + 1))
    with pytest.raises(CacheError, match="size limit"):
        cache.get(ENDPOINT, PARAMS, TTL)
    with pytest.raises(CacheError, match="size limit"):
        cache.put(ENDPOINT, PARAMS, {"large": "x" * MAX_CACHE_BYTES}, NOW)


@pytest.mark.parametrize("kind", ["symlink", "directory", "hardlink", "fifo"])
def test_unsafe_entry_is_never_read_or_replaced(tmp_path, kind):
    cache = make_cache(tmp_path)
    cache.put(ENDPOINT, PARAMS, DATA, NOW)
    path = record_path(cache)
    path.unlink()
    unrelated = tmp_path / "unrelated"
    unrelated.write_text("keep me")
    if kind == "symlink":
        path.symlink_to(unrelated)
    elif kind == "directory":
        path.mkdir()
    elif kind == "hardlink":
        os.link(unrelated, path)
    else:
        os.mkfifo(path)
    with pytest.raises(CacheError, match="Unsafe"):
        cache.get(ENDPOINT, PARAMS, TTL)
    with pytest.raises(CacheError, match="Unsafe"):
        cache.put(ENDPOINT, PARAMS, DATA, NOW)
    assert unrelated.read_text() == "keep me"


def test_rejects_symlink_parent_and_parent_traversal(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(CacheError, match="Unsafe"):
        Cache(link / "missing")
    with pytest.raises(CacheError, match="parent traversal"):
        Cache(tmp_path / "missing" / ".." / "other")


def test_rejects_non_directory_path(tmp_path):
    target = tmp_path / "file"
    target.write_text("preserve")
    with pytest.raises(CacheError, match="Unsafe"):
        Cache(target)
    assert target.read_text() == "preserve"


@pytest.mark.parametrize("marker", [None, b"unrelated", b"too long a marker to accept"])
def test_unowned_namespace_is_untouched(tmp_path, marker):
    namespace = tmp_path / "cache" / NAMESPACE
    namespace.mkdir(parents=True)
    if marker is not None:
        (namespace / ".owner").write_bytes(marker)
    with pytest.raises(CacheError):
        make_cache(tmp_path)
    assert list(namespace.iterdir()) == (
        [] if marker is None else [namespace / ".owner"]
    )


def test_namespace_or_marker_symlink_rejected(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    (cache_dir / NAMESPACE).symlink_to(real, target_is_directory=True)
    with pytest.raises(CacheError, match="Unsafe"):
        make_cache(tmp_path)
    (cache_dir / NAMESPACE).unlink()
    cache = make_cache(tmp_path)
    cache.put(ENDPOINT, PARAMS, DATA, NOW)
    marker = cache.namespace / ".owner"
    original = marker.read_bytes()
    marker.unlink()
    other = tmp_path / "marker"
    other.write_bytes(original)
    marker.symlink_to(other)
    with pytest.raises(CacheError, match="Unsafe"):
        cache.get(ENDPOINT, PARAMS, TTL)


@pytest.mark.parametrize(
    "retrieved", [NOW.replace(tzinfo=None), NOW + timedelta(seconds=1)]
)
def test_put_rejects_invalid_retrieval_time(tmp_path, retrieved):
    cache = make_cache(tmp_path)
    with pytest.raises(CacheError):
        cache.put(ENDPOINT, PARAMS, DATA, retrieved)
    assert not cache.directory.exists()


def test_put_rejects_nonfinite_or_nonobject_response(tmp_path):
    cache = make_cache(tmp_path)
    with pytest.raises(CacheError):
        cache.put(ENDPOINT, PARAMS, {"bad": float("nan")}, NOW)
    with pytest.raises(CacheError):
        cache.put(ENDPOINT, PARAMS, [], NOW)
    assert not cache.directory.exists()


def test_path_changed_to_symlink_after_initialization(tmp_path):
    cache = make_cache(tmp_path)
    real = tmp_path / "other"
    real.mkdir()
    cache.directory.symlink_to(real, target_is_directory=True)
    with pytest.raises(CacheError, match="Unsafe"):
        cache.get(ENDPOINT, PARAMS, TTL)
    with pytest.raises(CacheError, match="Unsafe"):
        cache.put(ENDPOINT, PARAMS, DATA, NOW)
    assert list(real.iterdir()) == []


def test_atomic_replace_failure_preserves_previous_record(tmp_path, monkeypatch):
    cache = make_cache(tmp_path)
    cache.put(ENDPOINT, PARAMS, DATA, NOW)
    original = record_path(cache).read_bytes()

    def failed_replace(*args):
        raise OSError("Synthetic filesystem failure")

    monkeypatch.setattr("weather_cli.cache.os.replace", failed_replace)
    with pytest.raises(CacheError, match="Cannot safely write"):
        cache.put(ENDPOINT, PARAMS, {"replacement": True}, NOW)
    assert record_path(cache).read_bytes() == original
    assert not list(cache.namespace.glob(".write-*"))


def test_overflow_json_number_is_corrupt(tmp_path):
    cache = make_cache(tmp_path)
    cache.put(ENDPOINT, PARAMS, {"number": 1.0}, NOW)
    path = record_path(cache)
    path.write_text(path.read_text().replace('"number":1.0', '"number":1e999'))
    with pytest.raises(CacheError, match="Corrupt"):
        cache.get(ENDPOINT, PARAMS, TTL)
