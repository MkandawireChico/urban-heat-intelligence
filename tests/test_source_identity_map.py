"""Tests for the canonical catalogue-to-provenance identity mapping."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_source_identity_map_covers_every_static_catalogue_source() -> None:
    catalogue = json.loads((ROOT / "data/catalogue_current.json").read_text(encoding="utf-8"))
    mapping = json.loads((ROOT / "data/source_identity_map.json").read_text(encoding="utf-8"))

    catalogue_ids = {record["dataset_id"] for record in catalogue}
    mapped_catalogue_ids = {
        record["catalogue_source_id"] for record in mapping["catalogue_sources"]
    }

    assert mapping["schema_version"] == "1.0.0"
    assert mapped_catalogue_ids == catalogue_ids
    assert len(mapping["catalogue_sources"]) == len(catalogue_ids)


def test_every_static_provenance_record_has_one_explicit_parent() -> None:
    provenance = json.loads(
        (ROOT / "data/source_provenance_current.json").read_text(encoding="utf-8")
    )
    mapping = json.loads((ROOT / "data/source_identity_map.json").read_text(encoding="utf-8"))

    provenance_ids = {record["dataset_id"] for record in provenance["records"]}
    mapped_ids = {record["provenance_dataset_id"] for record in mapping["provenance_records"]}
    catalogue_ids = {
        record["catalogue_source_id"] for record in mapping["catalogue_sources"]
    }

    assert mapped_ids == provenance_ids
    assert all(
        record["catalogue_source_id"] in catalogue_ids
        for record in mapping["provenance_records"]
    )
    assert len(mapping["provenance_records"]) == len(provenance_ids)


def test_masdap_candidate_records_share_platform_parent_without_claiming_acquisition() -> None:
    mapping = json.loads((ROOT / "data/source_identity_map.json").read_text(encoding="utf-8"))
    masdap_records = [
        record for record in mapping["provenance_records"]
        if record["provenance_dataset_id"].startswith("masdap-")
    ]

    assert len(masdap_records) == 4
    assert {record["catalogue_source_id"] for record in masdap_records} == {
        "masdap-malawi-spatial-data-platform"
    }
    assert all(
        record["relationship"] == "catalogue_candidate_discovery"
        for record in masdap_records
    )
    assert all(record["binary_checksum_recorded"] is False for record in masdap_records)


def test_unrecorded_catalogue_sources_are_not_inferred_as_acquired() -> None:
    mapping = json.loads((ROOT / "data/source_identity_map.json").read_text(encoding="utf-8"))
    unrecorded = [
        record for record in mapping["catalogue_sources"]
        if record["record_state"] == "no_acquisition_record"
    ]

    assert len(unrecorded) == 5
    assert all(record["provenance_record_count"] == 0 for record in unrecorded)


def test_sentinel3_is_explicitly_separate_from_static_catalogue_and_provenance() -> None:
    mapping = json.loads((ROOT / "data/source_identity_map.json").read_text(encoding="utf-8"))
    sentinel3 = mapping["dynamic_catalogue_sources"]

    assert len(sentinel3) == 1
    assert sentinel3[0]["catalogue_source_id"] == "sentinel3-slstr-lst"
    assert sentinel3[0]["static_catalogue_record"] is False
    assert sentinel3[0]["static_provenance_record"] is False
