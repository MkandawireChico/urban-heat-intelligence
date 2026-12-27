"""Tests for the GeoJSON inspection CLI output."""

import json

from heatadapt.validation import main


def test_inspect_geojson_command_emits_hash_and_qa_summary(tmp_path, capsys) -> None:
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": "ward-1",
                "properties": {"ward_name": "Ward One"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[34.9, -15.9], [35.0, -15.9], [35.0, -15.8], [34.9, -15.8], [34.9, -15.9]]
                    ],
                },
            }
        ],
    }
    path = tmp_path / "wards.geojson"
    path.write_text(json.dumps(payload), encoding="utf-8")

    exit_code = main(["inspect-geojson", str(path)])
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert output["valid_geojson_structure"] is True
    assert len(output["sha256"]) == 64
    assert output["feature_count"] == 1
    assert output["missing_id_count"] == 0
    assert output["missing_name_count"] == 0
