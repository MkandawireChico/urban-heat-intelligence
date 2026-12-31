"""Keep the WorldCover clipped raster checksum aligned across provenance sources."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_worldcover_clipped_raster_checksum_matches_sidecar_and_manifest() -> None:
    provenance = json.loads(
        (ROOT / "data/source_provenance_current.json").read_text(encoding="utf-8")
    )
    sidecar = json.loads(
        (ROOT / "data/processed/worldcover/worldcover_2021_blantyre.tif.json").read_text(encoding="utf-8")
    )
    manifest = json.loads(
        (ROOT / "data/deployment_data_manifest.json").read_text(encoding="utf-8")
    )
    record = next(
        row for row in provenance["records"]
        if row["dataset_id"] == "esa-worldcover-2021-blantyre"
    )
    expected = "fd3695cf9c3d799dd8174f6e4c7baef4577186baed6eeed286e7f705498d8f66"

    assert record["clipped_raster_sha256"] == expected
    assert sidecar["provenance"]["clipped_raster_sha256"] == expected
    assert manifest["processing_inputs"]["data/processed/worldcover/worldcover_2021_blantyre.tif"] == expected
