from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import heatadapt.api as api


class FakeResponse:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: Any) -> None:
        return None

    def read(self) -> bytes:
        return self.payload


def configure_storage(monkeypatch: Any, cache_dir: Path) -> None:
    monkeypatch.setenv("HEATADAPT_STORAGE_BUCKET", "uhi-datasets")
    monkeypatch.setenv("HEATADAPT_SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("HEATADAPT_SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    monkeypatch.setenv("HEATADAPT_STORAGE_CACHE_DIR", str(cache_dir))


def test_published_dataset_resolver_prefers_existing_local_file(
    tmp_path: Path, monkeypatch: Any
) -> None:
    local_file = tmp_path / "dataset.json"
    local_file.write_text('{"source":"local"}', encoding="utf-8")
    configure_storage(monkeypatch, tmp_path / "cache")

    def unexpected_request(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("Storage should not be contacted when a local file exists")

    monkeypatch.setattr(api, "urlopen", unexpected_request)

    assert api._resolve_published_dataset_path(local_file, "integrated") == local_file


def test_published_dataset_resolver_downloads_sha_named_object(
    tmp_path: Path, monkeypatch: Any
) -> None:
    configure_storage(monkeypatch, tmp_path / "cache")
    expected_payload = b'{"record_type":"test"}'
    object_name = f"{hashlib.sha256(expected_payload).hexdigest()}-dataset.json"
    calls: list[str] = []

    def fake_urlopen(request: Any, timeout: int) -> FakeResponse:
        calls.append(request.get_method())
        if request.get_method() == "POST":
            listing = [{"name": object_name}]
            return FakeResponse(json.dumps(listing).encode("utf-8"))
        return FakeResponse(expected_payload)

    monkeypatch.setattr(api, "urlopen", fake_urlopen)
    resolved = api._resolve_published_dataset_path(
        tmp_path / "dataset.json", "integrated"
    )

    assert resolved == tmp_path / "cache" / "integrated" / "dataset.json"
    assert resolved.read_bytes() == expected_payload
    assert resolved.with_name(".dataset.json.source").read_text(encoding="utf-8") == (
        object_name
    )
    assert calls == ["POST", "GET"]


def test_published_dataset_resolver_keeps_missing_local_path_when_not_published(
    tmp_path: Path, monkeypatch: Any
) -> None:
    configure_storage(monkeypatch, tmp_path / "cache")

    def fake_urlopen(request: Any, timeout: int) -> FakeResponse:
        return FakeResponse(b"[]")

    monkeypatch.setattr(api, "urlopen", fake_urlopen)
    local_path = tmp_path / "not-yet-published.json"

    assert api._resolve_published_dataset_path(local_path, "integrated") == local_path
