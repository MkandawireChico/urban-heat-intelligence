"""Tests for the CSV validation CLI command."""

import json

from heatadapt.validation import main


def test_inspect_csv_command_reports_key_duplicates(tmp_path, capsys) -> None:
    path = tmp_path / "ward-data.csv"
    path.write_text("ward_id,population\n01,100\n01,120\n", encoding="utf-8")

    exit_code = main([
        "inspect-csv",
        str(path),
        "--required-column",
        "ward_id",
        "--required-column",
        "population",
        "--key-column",
        "ward_id",
    ])
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 1
    assert output["valid_csv_structure"] is False
    assert output["duplicate_key_count"] == 1
    assert len(output["sha256"]) == 64


def test_inspect_csv_command_returns_nonzero_for_missing_required_column(
    tmp_path, capsys
) -> None:
    path = tmp_path / "partial.csv"
    path.write_text("ward_id\n01\n", encoding="utf-8")

    exit_code = main([
        "inspect-csv",
        str(path),
        "--required-column",
        "population",
    ])
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 1
    assert output["valid_csv_structure"] is False
    assert output["missing_required_columns"] == ["population"]
