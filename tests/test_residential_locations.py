from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest

from heatadapt import residential_locations


def _write_sources(root: Path) -> tuple[Path, Path]:
    geojson = root / "locations.geojson"
    geojson.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"name": "Area A"},
                        "geometry": {"type": "Point", "coordinates": [35.0, -15.7]},
                    },
                    {
                        "type": "Feature",
                        "properties": {"name": "Area B"},
                        "geometry": {"type": "Point", "coordinates": [35.1, -15.8]},
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    csv_path = root / "locations.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["name", "longitude", "latitude"])
        writer.writeheader()
        writer.writerows(
            [
                {"name": "Area A", "longitude": 35.0, "latitude": -15.7},
                {"name": "Area B", "longitude": 35.1, "latitude": -15.8},
            ]
        )
    return geojson, csv_path


def test_geojson_validator_rejects_non_point_geometry(tmp_path: Path) -> None:
    path = tmp_path / "invalid.geojson"
    path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {},
                        "geometry": {"type": "Polygon", "coordinates": []},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Point geometry"):
        residential_locations._validate_geojson(path)


def test_geojson_validator_rejects_invalid_wgs84_coordinates(tmp_path: Path) -> None:
    path = tmp_path / "invalid.geojson"
    path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {},
                        "geometry": {"type": "Point", "coordinates": [250, -15]},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="WGS84 ranges"):
        residential_locations._validate_geojson(path)


def test_geojson_validator_reports_duplicate_coordinates(tmp_path: Path) -> None:
    path = tmp_path / "locations.geojson"
    path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {},
                        "geometry": {"type": "Point", "coordinates": [35, -15]},
                    },
                    {
                        "type": "Feature",
                        "properties": {},
                        "geometry": {"type": "Point", "coordinates": [35, -15]},
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    report = residential_locations._validate_geojson(path)
    assert report["feature_count"] == 2
    assert report["unique_coordinate_count"] == 1
    assert report["duplicate_coordinate_count"] == 1


def test_csv_validator_counts_rows_and_rejects_duplicate_headers(tmp_path: Path) -> None:
    _, csv_path = _write_sources(tmp_path)
    assert residential_locations._validate_csv(csv_path)["row_count"] == 2
    duplicate = tmp_path / "duplicate.csv"
    duplicate.write_text("name,name\nA,B\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate column"):
        residential_locations._validate_csv(duplicate)


def test_acquisition_records_source_limits_and_checks_matching_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    geojson, csv_path = _write_sources(tmp_path)
    files = [
        {
            "key": "locations.csv",
            "size": csv_path.stat().st_size,
            "checksum": "md5:" + "a" * 32,
            "links": {"self": "https://zenodo.org/files/locations.csv"},
        },
        {
            "key": "locations.geojson",
            "size": geojson.stat().st_size,
            "checksum": "md5:" + "b" * 32,
            "links": {"self": "https://zenodo.org/files/locations.geojson"},
        },
    ]
    monkeypatch.setattr(
        residential_locations,
        "_request_json",
        lambda *_args: {"doi": residential_locations.DOI, "files": files},
    )

    def fake_download(record: dict[str, Any], destination: Path, _timeout: float) -> dict[str, Any]:
        source = csv_path if destination.suffix == ".csv" else geojson
        destination.write_bytes(source.read_bytes())
        return {
            "filename": destination.name,
            "bytes": destination.stat().st_size,
            "publisher_checksum": record["checksum"],
            "sha256": "c" * 64,
            "download_url": record["links"]["self"],
        }

    monkeypatch.setattr(residential_locations, "_download_verified", fake_download)
    result = residential_locations.acquire_dataset(tmp_path / "output")
    assert result["status"] == "source_downloaded_structurally_validated_pending_geographic_review"
    assert result["validation"]["geojson"]["feature_count"] == 2
    assert "Blantyre District, not Blantyre City only" == result["source"]["geographic_scope"]
    assert "not a complete settlement census" in result["interpretation_limits"][0]


def test_acquisition_rejects_record_doi_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        residential_locations,
        "_request_json",
        lambda *_args: {"doi": "10.5281/zenodo/wrong", "files": []},
    )
    with pytest.raises(ValueError, match="DOI mismatch"):
        residential_locations.acquire_dataset(tmp_path)


def test_download_verifies_publisher_checksum_and_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hashlib
    from io import BytesIO

    payload = b"published dataset bytes"
    checksum = hashlib.sha256(payload).hexdigest()
    monkeypatch.setattr(
        residential_locations,
        "urlopen",
        lambda *_args, **_kwargs: BytesIO(payload),
    )
    destination = tmp_path / "source.geojson"
    result = residential_locations._download_verified(
        {
            "key": "source.geojson",
            "size": len(payload),
            "checksum": f"sha256:{checksum}",
            "links": {"self": "https://zenodo.org/files/source.geojson"},
        },
        destination,
        5,
    )
    assert destination.read_bytes() == payload
    assert result["sha256"] == checksum


def test_download_rejects_publisher_checksum_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from io import BytesIO

    monkeypatch.setattr(
        residential_locations,
        "urlopen",
        lambda *_args, **_kwargs: BytesIO(b"unexpected bytes"),
    )
    destination = tmp_path / "source.geojson"
    with pytest.raises(ValueError, match="checksum mismatch"):
        residential_locations._download_verified(
            {
                "key": "source.geojson",
                "size": len(b"unexpected bytes"),
                "checksum": "md5:" + "0" * 32,
                "links": {"self": "https://zenodo.org/files/source.geojson"},
            },
            destination,
            5,
        )
    assert not destination.exists()
