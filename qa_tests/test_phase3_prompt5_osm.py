from __future__ import annotations
import json
from pathlib import Path
import pytest
from scripts.verify_blantyre_osm_extract import verify

def test_verifier_rejects_unpinned_payload(tmp_path:Path)->None:
 osm=tmp_path/"osm.geojson"; side=tmp_path/"osm.json"; boundary=tmp_path/"boundary.geojson"
 osm.write_text(json.dumps({"type":"FeatureCollection","features":[]}),encoding="utf-8")
 side.write_text(json.dumps({"record_type":"openstreetmap_context_extract","source":{},"results":{}}),encoding="utf-8")
 boundary.write_text(json.dumps({"type":"FeatureCollection","features":[]}),encoding="utf-8")
 with pytest.raises(ValueError,match="Unexpected Overpass source lineage"): verify(osm,side,boundary)

def test_missing_payload_fails_closed(tmp_path:Path)->None:
 with pytest.raises(FileNotFoundError): verify(tmp_path/"missing",tmp_path/"side",tmp_path/"boundary")
