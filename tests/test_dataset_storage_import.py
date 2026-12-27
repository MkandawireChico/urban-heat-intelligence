from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.request import Request

import pytest

from heatadapt import dataset_storage


class FakeResponse:
    def __init__(self, payload: bytes = b"") -> None:
        self.payload = payload

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        return self.payload if size < 0 else self.payload[:size]


def test_repository_manifest_is_pinned_and_contains_only_compact_products() -> None:
    assert dataset_storage.REPOSITORY_COMMIT == "afc297172db9f45dfca17068b1658598cd17547f"
    assert len(dataset_storage.REPOSITORY_DATASETS) == 17
    assert all(path.startswith("data/") for path, _ in dataset_storage.REPOSITORY_DATASETS)
    assert all(
        not path.endswith((".tif", ".tiff", ".zip", ".pbf"))
        for path, _ in dataset_storage.REPOSITORY_DATASETS
    )


def test_import_uploads_to_private_intake_and_registers_provenance(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://vkpurosmomfwuegsjfsz.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test_key")
    monkeypatch.setenv("HEATADAPT_STORAGE_BUCKET", "uhi-datasets")
    monkeypatch.setattr(dataset_storage, "PROJECT_ROOT", tmp_path)
    payload = b'{"record_type":"test","status":"review_required"}'
    for source_path, _ in dataset_storage.REPOSITORY_DATASETS:
        source_file = tmp_path / source_path
        source_file.parent.mkdir(parents=True, exist_ok=True)
        source_file.write_bytes(payload)

    requests: list[Request] = []
    registered: list[dict[str, Any]] = []

    def fake_urlopen(request: Request, timeout: int) -> FakeResponse:
        requests.append(request)
        assert request.full_url.startswith(
            "https://vkpurosmomfwuegsjfsz.supabase.co/storage/v1/object/"
        )
        assert request.data == payload
        return FakeResponse()

    monkeypatch.setattr(dataset_storage, "urlopen", fake_urlopen)
    monkeypatch.setattr(
        dataset_storage,
        "register_dataset_asset",
        lambda record: registered.append(record) or "dataset-id",
    )

    result = dataset_storage.import_repository_dataset_assets(
        "test-access-token",
        created_by="00000000-0000-4000-8000-000000000001",
    )

    assert result["total_assets"] == 17
    assert result["uploaded_count"] == 17
    assert result["already_present_count"] == 0
    assert result["failed_count"] == 0
    assert len(requests) == 17
    assert len(registered) == 17
    assert all(record["visibility"] == "private" for record in registered)
    assert all(record["review_status"] == "review_required" for record in registered)
    assert all(str(record["object_path"]).startswith("incoming/") for record in registered)
    assert all(record["metadata"]["source_commit"] == "afc297172db9f45dfca17068b1658598cd17547f" for record in registered)
    assert all(record["metadata"]["source_path"] for record in registered)


def test_import_requires_a_configured_publishable_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://vkpurosmomfwuegsjfsz.supabase.co")
    monkeypatch.delenv("SUPABASE_PUBLISHABLE_KEY", raising=False)
    monkeypatch.delenv("HEATADAPT_SUPABASE_PUBLISHABLE_KEY", raising=False)

    with pytest.raises(RuntimeError, match="not configured"):
        dataset_storage.import_repository_dataset_assets(
            "test-token", created_by="admin"
        )


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("boundaries.geojson", "application/geo+json"),
        ("indicators.json", "application/json"),
        ("population.csv", "text/csv"),
        ("archive.bin", "application/octet-stream"),
    ],
)
def test_repository_import_content_types(filename: str, expected: str) -> None:
    assert dataset_storage._content_type(filename) == expected
