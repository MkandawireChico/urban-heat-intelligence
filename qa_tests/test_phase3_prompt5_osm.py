from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import pytest
from scripts import verify_blantyre_osm_extract as verifier


def _write_fixture(tmp_path: Path, *, outside: bool = False) -> tuple[Path, Path, Path]:
    boundary = tmp_path / "boundary.geojson"
    boundary_doc = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
            },
        }],
    }
    boundary.write_text(json.dumps(boundary_doc), encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()

    point = [2, 2] if outside else [0.5, 0.5]
    feature = {
        "type": "Feature",
        "id": "node/1",
        "properties": {
            "osm_type": "node",
            "osm_id": 1,
            "osm_reference": "node/1",
            "tags": {"amenity": "clinic"},
            "categories": ["amenity"],
        },
        "geometry": {"type": "Point", "coordinates": point},
    }
    payload = json.dumps(
        {"type": "FeatureCollection", "features": [feature]},
        separators=(",", ":"),
    ).encode("utf-8")
    osm = tmp_path / "osm.geojson.gz"
    with gzip.open(osm, "wb") as stream:
        stream.write(payload)
    payload_hash = hashlib.sha256(payload).hexdigest()

    sidecar = tmp_path / "osm.geojson.json"
    sidecar.write_text(json.dumps({
        "record_type": "openstreetmap_context_extract",
        "retrieved_at_utc": "2026-12-26T06:38:15.397752+00:00",
        "source": {
            "endpoint": "https://overpass-api.de/api/interpreter",
            "acquisition_method": "16 spatial batches",
            "batch_count": 16,
            "osm_base_timestamp": "2026-12-26T06:32:34Z",
            "licence": verifier.LICENCE,
            "attribution": verifier.ATTRIBUTION,
            "boundary_sha256": boundary_hash,
            "boundary_status": "provisional_not_authoritative",
        },
        "results": {
            "output_sha256": payload_hash,
            "features_written": 1,
            "category_feature_counts": {"amenity": 1},
        },
    }), encoding="utf-8")

    monkeypatch_values = (verifier.BOUNDARY_SHA, verifier.PAYLOAD_SHA)
    verifier.BOUNDARY_SHA = boundary_hash
    verifier.PAYLOAD_SHA = payload_hash
    # Restore constants after each test through the fixture finalizer.
    return osm, sidecar, boundary


@pytest.fixture
def pinned_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    boundary = tmp_path / "boundary.geojson"
    boundary_doc = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
            },
        }],
    }
    boundary.write_text(json.dumps(boundary_doc), encoding="utf-8")
    boundary_hash = hashlib.sha256(boundary.read_bytes()).hexdigest()
    feature = {
        "type": "Feature",
        "id": "node/1",
        "properties": {
            "osm_type": "node",
            "osm_id": 1,
            "osm_reference": "node/1",
            "tags": {"amenity": "clinic"},
            "categories": ["amenity"],
        },
        "geometry": {"type": "Point", "coordinates": [0.5, 0.5]},
    }
    payload = json.dumps(
        {"type": "FeatureCollection", "features": [feature]},
        separators=(",", ":"),
    ).encode("utf-8")
    osm = tmp_path / "osm.geojson.gz"
    with gzip.open(osm, "wb") as stream:
        stream.write(payload)
    payload_hash = hashlib.sha256(payload).hexdigest()
    sidecar = tmp_path / "osm.geojson.json"
    sidecar.write_text(json.dumps({
        "record_type": "openstreetmap_context_extract",
        "retrieved_at_utc": "2026-12-26T06:38:15.397752+00:00",
        "source": {
            "endpoint": "https://overpass-api.de/api/interpreter",
            "acquisition_method": "16 spatial batches",
            "batch_count": 16,
            "osm_base_timestamp": "2026-12-26T06:32:34Z",
            "licence": verifier.LICENCE,
            "attribution": verifier.ATTRIBUTION,
            "boundary_sha256": boundary_hash,
            "boundary_status": "provisional_not_authoritative",
        },
        "results": {
            "output_sha256": payload_hash,
            "features_written": 1,
            "category_feature_counts": {"amenity": 1},
        },
    }), encoding="utf-8")
    monkeypatch.setattr(verifier, "BOUNDARY_SHA", boundary_hash)
    monkeypatch.setattr(verifier, "PAYLOAD_SHA", payload_hash)
    return osm, sidecar, boundary, payload, feature


def test_verifier_accepts_pinned_gzip_payload(pinned_fixture) -> None:
    osm, sidecar, boundary, payload, _ = pinned_fixture
    report = verifier.verify(osm, sidecar, boundary)
    assert report["status"] == "passed_with_scope_limitations"
    assert report["payload"]["feature_count"] == 1
    assert report["payload"]["sha256"] == hashlib.sha256(payload).hexdigest()
    assert report["checks"]["within_boundary"] is True


def test_verifier_rejects_duplicate_osm_references(pinned_fixture) -> None:
    osm, sidecar, boundary, payload, feature = pinned_fixture
    duplicate_payload = json.dumps({
        "type": "FeatureCollection",
        "features": [feature, feature],
    }, separators=(",", ":")).encode("utf-8")
    with gzip.open(osm, "wb") as stream:
        stream.write(duplicate_payload)
    side = json.loads(sidecar.read_text(encoding="utf-8"))
    side["results"]["output_sha256"] = hashlib.sha256(duplicate_payload).hexdigest()
    side["results"]["features_written"] = 2
    sidecar.write_text(json.dumps(side), encoding="utf-8")
    monkeypatch_hash = hashlib.sha256(duplicate_payload).hexdigest()
    verifier.PAYLOAD_SHA = monkeypatch_hash
    with pytest.raises(ValueError, match="Duplicate OSM reference"):
        verifier.verify(osm, sidecar, boundary)


def test_verifier_rejects_geometry_outside_boundary(pinned_fixture) -> None:
    osm, sidecar, boundary, _, feature = pinned_fixture
    feature["geometry"]["coordinates"] = [2, 2]
    payload = json.dumps(
        {"type": "FeatureCollection", "features": [feature]},
        separators=(",", ":"),
    ).encode("utf-8")
    with gzip.open(osm, "wb") as stream:
        stream.write(payload)
    side = json.loads(sidecar.read_text(encoding="utf-8"))
    side["results"]["output_sha256"] = hashlib.sha256(payload).hexdigest()
    sidecar.write_text(json.dumps(side), encoding="utf-8")
    verifier.PAYLOAD_SHA = hashlib.sha256(payload).hexdigest()
    with pytest.raises(ValueError, match="outside=1"):
        verifier.verify(osm, sidecar, boundary)


def test_verifier_rejects_sidecar_category_count_mismatch(pinned_fixture) -> None:
    osm, sidecar, boundary, _, _ = pinned_fixture
    side = json.loads(sidecar.read_text(encoding="utf-8"))
    side["results"]["category_feature_counts"] = {"building": 1}
    sidecar.write_text(json.dumps(side), encoding="utf-8")
    with pytest.raises(ValueError, match="Category counts differ"):
        verifier.verify(osm, sidecar, boundary)


def test_verifier_rejects_unpinned_payload(pinned_fixture) -> None:
    osm, sidecar, boundary, _, _ = pinned_fixture
    verifier.PAYLOAD_SHA = "0" * 64
    with pytest.raises(ValueError, match="Pinned payload checksum mismatch"):
        verifier.verify(osm, sidecar, boundary)


def test_missing_payload_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        verifier.verify(tmp_path / "missing", tmp_path / "side", tmp_path / "boundary")
