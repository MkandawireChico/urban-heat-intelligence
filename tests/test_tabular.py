"""Tests for file-aware CSV intake inspection."""

import hashlib

import pytest

from heatadapt.tabular import inspect_csv


def test_csv_inspection_reports_hash_missingness_and_duplicate_keys(tmp_path) -> None:
    raw = (
        "ward_id,ward_name,population\n"
        "01,Central,100\n"
        "02,South,\n"
        "01,Central,120\n"
        "\n"
    ).encode("utf-8")
    path = tmp_path / "wards.csv"
    path.write_bytes(raw)

    result = inspect_csv(
        path,
        required_columns=("ward_id", "ward_name", "population"),
        key_columns=("ward_id",),
    )

    assert result.sha256 == hashlib.sha256(raw).hexdigest()
    assert result.file_size_bytes == len(raw)
    assert result.headers == ("ward_id", "ward_name", "population")
    assert result.row_count == 3
    assert result.blank_row_count == 1
    assert result.blank_cell_count == 1
    assert result.duplicate_key_count == 1
    assert result.malformed_row_count == 0
    assert result.missing_required_columns == ()


def test_csv_inspection_detects_malformed_row_width(tmp_path) -> None:
    path = tmp_path / "bad-width.csv"
    path.write_text("id,name\n1,One\n2\n3,Three,extra\n", encoding="utf-8")

    result = inspect_csv(path)

    assert result.malformed_row_count == 2
    assert result.missing_cell_count == 1
    assert result.extra_cell_count == 1


def test_csv_inspection_detects_missing_required_columns(tmp_path) -> None:
    path = tmp_path / "partial.csv"
    path.write_text("ward_id,population\n01,100\n", encoding="utf-8")

    result = inspect_csv(path, required_columns=("ward_id", "ward_name"))

    assert result.missing_required_columns == ("ward_name",)


def test_csv_inspection_detects_duplicate_headers(tmp_path) -> None:
    path = tmp_path / "duplicate-headers.csv"
    path.write_text("id,name,id\n1,One,1\n", encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate header"):
        inspect_csv(path)


def test_csv_inspection_rejects_unknown_key_columns(tmp_path) -> None:
    path = tmp_path / "keys.csv"
    path.write_text("id,name\n1,One\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Key columns not found"):
        inspect_csv(path, key_columns=("ward_code",))


def test_csv_inspection_detects_bom_and_semicolon_delimiter(tmp_path) -> None:
    path = tmp_path / "semicolon.csv"
    path.write_text("\ufeffid;name\n01;Central\n", encoding="utf-8")

    result = inspect_csv(path)

    assert result.delimiter == ";"
    assert result.headers == ("id", "name")
    assert result.row_count == 1


def test_csv_inspection_rejects_empty_file(tmp_path) -> None:
    path = tmp_path / "empty.csv"
    path.write_bytes(b"")

    with pytest.raises(ValueError, match="empty"):
        inspect_csv(path)
