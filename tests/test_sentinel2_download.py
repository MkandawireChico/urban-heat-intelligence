from __future__ import annotations

import hashlib
import json
from urllib.error import HTTPError

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

import heatadapt.sentinel2_download as downloader
from heatadapt.sentinel2_download import download_sentinel2_scene_assets


def test_sentinel2_downloader_requires_all_analysis_assets(tmp_path):
    with pytest.raises(ValueError, match="B04, B08, SCL"):
        download_sentinel2_scene_assets(
            {"item_id": "S1", "assets": {"B04": "https://example.org/red.tif"}},
            tmp_path,
        )


def test_sentinel2_downloader_rejects_non_https_asset_before_signing(tmp_path):
    scene = {
        "item_id": "S1",
        "assets": {
            "B04": "http://example.org/red.tif",
            "B08": "https://example.org/nir.tif",
            "SCL": "https://example.org/scl.tif",
        },
    }
    with pytest.raises(ValueError, match="HTTPS"):
        download_sentinel2_scene_assets(scene, tmp_path)


def test_sentinel2_downloader_rejects_unsafe_scene_directory(tmp_path):
    scene = {
        "item_id": "../escape",
        "assets": {
            "B04": "https://example.org/red.tif",
            "B08": "https://example.org/nir.tif",
            "SCL": "https://example.org/scl.tif",
        },
    }
    with pytest.raises(ValueError, match="safe directory"):
        download_sentinel2_scene_assets(scene, tmp_path)


def test_sentinel2_downloader_streams_assets_and_writes_metadata(tmp_path, monkeypatch):
    import planetary_computer

    class Response:
        def __init__(self, payload):
            self.payload = payload
            self.offset = 0
            self.headers = {
                "Content-Length": str(len(payload)),
                "Content-Type": "application/octet-stream",
            }

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def read(self, size):
            chunk = self.payload[self.offset : self.offset + size]
            self.offset += len(chunk)
            return chunk

    payload = b"II*\x00" + (b"x" * 100)
    monkeypatch.setattr(planetary_computer, "sign", lambda href: href)
    monkeypatch.setattr(
        downloader,
        "urlopen",
        lambda request, timeout: Response(payload),
    )

    scene = {
        "item_id": "S1",
        "assets": {
            "B04": "https://example.org/red.tif",
            "B08": "https://example.org/nir.tif",
            "SCL": "https://example.org/scl.tif",
        },
    }

    result = download_sentinel2_scene_assets(scene, tmp_path)

    scene_dir = tmp_path / "S1"
    assert result["assets"]["B04"]["bytes"] == len(payload)
    assert result["assets"]["B04"]["sha256"] == hashlib.sha256(payload).hexdigest()
    assert (scene_dir / "red_b04.tif").read_bytes() == payload
    assert (scene_dir / "nir_b08.tif").read_bytes() == payload
    assert (scene_dir / "scene_classification_scl.tif").read_bytes() == payload
    assert (scene_dir / "scene_metadata.json").is_file()


SCENE = {
    "item_id": "S1",
    "assets": {
        "B04": "https://example.org/red.tif",
        "B08": "https://example.org/nir.tif",
        "SCL": "https://example.org/scl.tif",
    },
}


def _write_valid_tiff(path):
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=3,
        height=2,
        count=1,
        dtype="uint8",
        crs="EPSG:3857",
        transform=from_origin(0, 2, 1, 1),
    ) as dataset:
        dataset.write(np.array([[1, 2, 3], [4, 5, 6]], dtype="uint8"), 1)


def _mock_sentinel2_network(monkeypatch, payloads, *, failures=None, sizes=None):
    import planetary_computer

    failures = failures or {}
    sizes = sizes or {}
    get_urls = []

    class Response:
        def __init__(self, payload=b"", headers=None):
            self.payload = payload
            self.offset = 0
            self.headers = headers or {}

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def read(self, size=-1):
            chunk = self.payload[self.offset : self.offset + size]
            self.offset += len(chunk)
            return chunk

    def fake_urlopen(request, timeout):
        url = request.full_url
        if getattr(request, "method", "GET") == "HEAD":
            payload = payloads[url]
            return Response(
                headers={
                    "Content-Length": str(sizes.get(url, len(payload))),
                    "Content-Type": "image/tiff",
                    "ETag": '"asset-etag"',
                }
            )

        get_urls.append(url)
        if url in failures:
            raise failures[url]
        payload = payloads[url]
        return Response(
            payload,
            headers={
                "Content-Length": str(len(payload)),
                "Content-Type": "image/tiff",
            },
        )

    monkeypatch.setattr(planetary_computer, "sign", lambda href: href)
    monkeypatch.setattr(downloader, "urlopen", fake_urlopen)
    return get_urls


def test_head_refreshes_signed_url_after_initial_403(tmp_path, monkeypatch):
    import planetary_computer

    href = SCENE["assets"]["B04"]
    sign_calls = []

    def sign(unsigned_href):
        sign_calls.append(unsigned_href)
        return f"{unsigned_href}?sig={len(sign_calls)}"

    class Response:
        def __init__(self):
            self.headers = {
                "Content-Length": "123",
                "Content-Type": "image/tiff",
                "ETag": '"fresh-etag"',
            }

        def close(self):
            return None

    def fake_urlopen(request, timeout):
        if len(sign_calls) == 1:
            raise HTTPError(request.full_url, 403, "Forbidden", {}, None)
        return Response()

    monkeypatch.setattr(planetary_computer, "sign", sign)
    monkeypatch.setattr(downloader, "urlopen", fake_urlopen)
    monkeypatch.setattr(downloader.time, "sleep", lambda _delay: None)

    source_size, etag, content_type = downloader._head_asset(
        href,
        planetary_computer.sign,
        60,
    )

    assert source_size == 123
    assert etag == '"fresh-etag"'
    assert content_type == "image/tiff"
    assert len(sign_calls) == 2


def test_initial_download_403_refreshes_signed_url(tmp_path, monkeypatch):
    import planetary_computer

    payloads = {
        SCENE["assets"]["B04"]: b"II*\x00" + b"red",
        SCENE["assets"]["B08"]: b"II*\x00" + b"nir",
        SCENE["assets"]["SCL"]: b"II*\x00" + b"scl",
    }
    sign_counts = {}

    def sign(href):
        sign_counts[href] = sign_counts.get(href, 0) + 1
        return f"{href}?sig={sign_counts[href]}"

    class Response:
        def __init__(self, payload=b"", content_length=None):
            self.payload = payload
            self.offset = 0
            self.headers = {
                "Content-Length": str(len(payload) if content_length is None else content_length),
                "Content-Type": "image/tiff",
            }

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def read(self, size=-1):
            chunk = self.payload[self.offset : self.offset + size]
            self.offset += len(chunk)
            return chunk

        def close(self):
            return None

    def fake_urlopen(request, timeout):
        unsigned_url = request.full_url.split("?sig=", 1)[0]
        if getattr(request, "method", "GET") == "HEAD":
            return Response(content_length=len(payloads[unsigned_url]))
        if unsigned_url == SCENE["assets"]["B08"] and request.full_url.endswith("?sig=2"):
            raise HTTPError(request.full_url, 403, "Forbidden", {}, None)
        return Response(payloads[unsigned_url])

    monkeypatch.setattr(planetary_computer, "sign", sign)
    monkeypatch.setattr(downloader, "urlopen", fake_urlopen)
    monkeypatch.setattr(downloader.time, "sleep", lambda _delay: None)

    result = download_sentinel2_scene_assets(SCENE, tmp_path)

    assert result["assets"]["B08"]["bytes"] == len(payloads[SCENE["assets"]["B08"]])
    assert sign_counts[SCENE["assets"]["B08"]] >= 3


def test_repeated_403_exhausts_retries_and_preserves_b04(tmp_path, monkeypatch):
    import planetary_computer

    scene_dir = tmp_path / "S1"
    scene_dir.mkdir()
    b04 = scene_dir / "red_b04.tif"
    _write_valid_tiff(b04)
    original_b04 = b04.read_bytes()

    sign_counts = {}
    b08_get_attempts = []

    def sign(href):
        sign_counts[href] = sign_counts.get(href, 0) + 1
        return f"{href}?sig={sign_counts[href]}"

    class Response:
        def __init__(self, payload=b"", content_length=None):
            self.payload = payload
            self.offset = 0
            self.headers = {
                "Content-Length": str(len(payload) if content_length is None else content_length),
                "Content-Type": "image/tiff",
            }

        def close(self):
            return None

        def read(self, size=-1):
            chunk = self.payload[self.offset : self.offset + size]
            self.offset += len(chunk)
            return chunk

    def fake_urlopen(request, timeout):
        unsigned_url = request.full_url.split("?sig=", 1)[0]
        if getattr(request, "method", "GET") == "HEAD":
            if unsigned_url == SCENE["assets"]["B04"]:
                return Response(content_length=len(original_b04))
            if unsigned_url == SCENE["assets"]["B08"]:
                return Response(content_length=100)
            return Response(content_length=10)
        if unsigned_url == SCENE["assets"]["B08"]:
            b08_get_attempts.append(request.full_url)
            raise HTTPError(request.full_url, 403, "Forbidden", {}, None)
        if unsigned_url == SCENE["assets"]["B04"]:
            return Response(original_b04)
        return Response(b"II*\x00" + b"scl")

    monkeypatch.setattr(planetary_computer, "sign", sign)
    monkeypatch.setattr(downloader, "urlopen", fake_urlopen)
    monkeypatch.setattr(downloader.time, "sleep", lambda _delay: None)

    with pytest.raises(RuntimeError, match="Asset B08 returned HTTP 403"):
        download_sentinel2_scene_assets(SCENE, tmp_path)

    assert b04.read_bytes() == original_b04
    assert len(b08_get_attempts) == 3


def test_existing_valid_asset_is_skipped(tmp_path, monkeypatch):
    scene_dir = tmp_path / "S1"
    scene_dir.mkdir()
    b04 = scene_dir / "red_b04.tif"
    _write_valid_tiff(b04)

    valid_payload = b04.read_bytes()
    payloads = {
        SCENE["assets"]["B04"]: valid_payload,
        SCENE["assets"]["B08"]: b"II*\x00" + b"b08",
        SCENE["assets"]["SCL"]: b"II*\x00" + b"scl",
    }
    get_urls = _mock_sentinel2_network(monkeypatch, payloads)

    result = download_sentinel2_scene_assets(SCENE, tmp_path)

    assert SCENE["assets"]["B04"] not in get_urls
    record = result["assets"]["B04"]
    assert record["bytes"] == b04.stat().st_size
    assert record["local_sha256"] == hashlib.sha256(valid_payload).hexdigest()
    assert record["source_size_bytes"] == b04.stat().st_size
    assert record["source_etag"] == '"asset-etag"'
    assert "rasterio" in record["validation_method"]
    metadata = json.loads((scene_dir / "scene_metadata.json").read_text())
    assert "not source-attestation" in " ".join(metadata["interpretation"])


def test_existing_wrong_sized_asset_is_replaced(tmp_path, monkeypatch):
    scene_dir = tmp_path / "S1"
    scene_dir.mkdir()
    b04 = scene_dir / "red_b04.tif"
    _write_valid_tiff(b04)
    replacement = b"II*\x00" + b"x" * 100
    payloads = {
        SCENE["assets"]["B04"]: replacement,
        SCENE["assets"]["B08"]: b"II*\x00" + b"b08",
        SCENE["assets"]["SCL"]: b"II*\x00" + b"scl",
    }
    get_urls = _mock_sentinel2_network(monkeypatch, payloads)

    result = download_sentinel2_scene_assets(SCENE, tmp_path)

    assert SCENE["assets"]["B04"] in get_urls
    assert b04.read_bytes() == replacement
    assert result["assets"]["B04"]["local_sha256"] == hashlib.sha256(replacement).hexdigest()


def test_existing_unreadable_tiff_is_replaced(tmp_path, monkeypatch):
    valid_path = tmp_path / "valid.tif"
    _write_valid_tiff(valid_path)
    replacement = valid_path.read_bytes()

    scene_dir = tmp_path / "S1"
    scene_dir.mkdir()
    b04 = scene_dir / "red_b04.tif"
    unreadable = b"not a tiff" + b"\x00" * (len(replacement) - len(b"not a tiff"))
    b04.write_bytes(unreadable)

    payloads = {
        SCENE["assets"]["B04"]: replacement,
        SCENE["assets"]["B08"]: b"II*\x00" + b"b08",
        SCENE["assets"]["SCL"]: b"II*\x00" + b"scl",
    }
    get_urls = _mock_sentinel2_network(
        monkeypatch,
        payloads,
        sizes={SCENE["assets"]["B04"]: len(replacement)},
    )

    download_sentinel2_scene_assets(SCENE, tmp_path)

    assert SCENE["assets"]["B04"] in get_urls
    assert b04.read_bytes() == replacement


def test_missing_asset_is_downloaded(tmp_path, monkeypatch):
    payloads = {
        SCENE["assets"]["B04"]: b"II*\x00" + b"red",
        SCENE["assets"]["B08"]: b"II*\x00" + b"nir",
        SCENE["assets"]["SCL"]: b"II*\x00" + b"scl",
    }
    _mock_sentinel2_network(monkeypatch, payloads)

    result = download_sentinel2_scene_assets(SCENE, tmp_path)

    b04 = tmp_path / "S1" / "red_b04.tif"
    assert b04.read_bytes() == payloads[SCENE["assets"]["B04"]]
    assert result["assets"]["B04"]["source_size_bytes"] == len(payloads[SCENE["assets"]["B04"]])
    assert (
        result["assets"]["B04"]["local_sha256"]
        == hashlib.sha256(payloads[SCENE["assets"]["B04"]]).hexdigest()
    )


def test_b08_failure_preserves_completed_b04(tmp_path, monkeypatch):
    b04_payload = b"II*\x00" + b"red"
    payloads = {
        SCENE["assets"]["B04"]: b04_payload,
        SCENE["assets"]["B08"]: b"II*\x00" + b"nir",
        SCENE["assets"]["SCL"]: b"II*\x00" + b"scl",
    }
    _mock_sentinel2_network(
        monkeypatch,
        payloads,
        failures={SCENE["assets"]["B08"]: RuntimeError("B08 download failed")},
    )

    with pytest.raises(RuntimeError, match="B08 download failed"):
        download_sentinel2_scene_assets(SCENE, tmp_path)

    assert (tmp_path / "S1" / "red_b04.tif").read_bytes() == b04_payload


def test_force_redownloads_all_assets(tmp_path, monkeypatch):
    scene_dir = tmp_path / "S1"
    scene_dir.mkdir()
    for filename in downloader.FILENAMES.values():
        (scene_dir / filename).write_bytes(b"old")

    payloads = {
        SCENE["assets"]["B04"]: b"II*\x00" + b"new-red",
        SCENE["assets"]["B08"]: b"II*\x00" + b"new-nir",
        SCENE["assets"]["SCL"]: b"II*\x00" + b"new-scl",
    }
    get_urls = _mock_sentinel2_network(monkeypatch, payloads)

    download_sentinel2_scene_assets(SCENE, tmp_path, force=True)

    assert set(get_urls) == set(payloads)
