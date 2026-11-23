from __future__ import annotations

import csv
import json

import pytest

from heatadapt.ward_dataset import write_dataset


def test_write_dataset_creates_json_and_csv(tmp_path):
    dataset = {
        "record_type": "ward_level_analytical_screening_dataset",
        "records": [
            {"ward_code": "W1", "population_estimate_people": 120.5, "lst_mean_celsius": 31.2},
            {"ward_code": "W2", "population_estimate_people": None, "lst_mean_celsius": None},
        ],
    }
    json_path, csv_path = tmp_path / "wards.json", tmp_path / "wards.csv"
    write_dataset(dataset, json_path, csv_path)
    assert json.loads(json_path.read_text()) == dataset
    with csv_path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert rows[0]["ward_code"] == "W1"
    assert rows[1]["population_estimate_people"] == ""


def test_write_dataset_refuses_overwrite(tmp_path):
    dataset = {"records": [{"ward_code": "W1"}]}
    json_path, csv_path = tmp_path / "wards.json", tmp_path / "wards.csv"
    write_dataset(dataset, json_path, csv_path)
    with pytest.raises(FileExistsError):
        write_dataset(dataset, json_path, csv_path)


def test_write_dataset_rejects_same_output_path(tmp_path):
    path = tmp_path / "same.file"
    with pytest.raises(ValueError, match="different"):
        write_dataset({"records": []}, path, path)
