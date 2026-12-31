#!/usr/bin/env python3
"""Verify the pinned Blantyre OpenStreetMap GeoJSON payload and provenance."""
from __future__ import annotations
import argparse, gzip, hashlib, json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any
from shapely.geometry import shape

ROOT=Path(__file__).resolve().parents[1]
BOUNDARY_SHA="b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73"
PAYLOAD_SHA="43a942438268325c9b43c8551186dc4a1d9293cc21260b5ff463a96f33a4a9f5"
ATTRIBUTION="© OpenStreetMap contributors"
LICENCE="Open Database License (ODbL)"

def digest(path: Path)->str:
 h=hashlib.sha256()
 with path.open("rb") as stream:
  for chunk in iter(lambda:stream.read(1024*1024),b""): h.update(chunk)
 return h.hexdigest()

def read_fc(path:Path)->dict[str,Any]:
 if path.suffix==".gz":
  with gzip.open(path,"rt",encoding="utf-8") as stream: doc=json.load(stream)
 else:
  doc=json.loads(path.read_text(encoding="utf-8"))
 if not isinstance(doc,dict) or doc.get("type")!="FeatureCollection" or not isinstance(doc.get("features"),list):
  raise ValueError(f"{path} must be a GeoJSON FeatureCollection")
 return doc

def verify(osm_path:Path,sidecar_path:Path,boundary_path:Path)->dict[str,Any]:
 for p in (osm_path,sidecar_path,boundary_path):
  if not p.is_file(): raise FileNotFoundError(p)
 side=json.loads(sidecar_path.read_text(encoding="utf-8"))
 if not isinstance(side,dict) or side.get("record_type")!="openstreetmap_context_extract": raise ValueError("Invalid OSM sidecar")
 src,res=side.get("source"),side.get("results")
 if not isinstance(src,dict) or not isinstance(res,dict): raise ValueError("Sidecar source/results missing")
 if src.get("endpoint")!="https://overpass-api.de/api/interpreter" or src.get("acquisition_method")!="16 spatial batches" or src.get("batch_count")!=16: raise ValueError("Unexpected Overpass source lineage")
 if src.get("licence")!=LICENCE or src.get("attribution")!=ATTRIBUTION: raise ValueError("ODbL attribution missing")
 ts,rt=src.get("osm_base_timestamp"),side.get("retrieved_at_utc")
 if not isinstance(ts,str) or not isinstance(rt,str): raise ValueError("Snapshot/retrieval timestamp missing")
 datetime.fromisoformat(ts.replace("Z","+00:00")); datetime.fromisoformat(rt.replace("Z","+00:00"))
 bh=digest(boundary_path)
 if bh!=BOUNDARY_SHA or src.get("boundary_sha256")!=bh or src.get("boundary_status")!="provisional_not_authoritative": raise ValueError("Boundary lineage mismatch")
 doc=read_fc(osm_path)
 if osm_path.suffix==".gz":
  h=hashlib.sha256()
  with gzip.open(osm_path,"rb") as stream:
   for chunk in iter(lambda:stream.read(1024*1024),b""): h.update(chunk)
  ph=h.hexdigest()
 else:
  ph=digest(osm_path)
 if ph!=PAYLOAD_SHA or res.get("output_sha256")!=ph: raise ValueError("Pinned payload checksum mismatch")
 bdoc=read_fc(boundary_path)
 if len(bdoc["features"])!=1: raise ValueError("Expected one dissolved boundary")
 boundary=shape(bdoc["features"][0]["geometry"])
 if boundary.is_empty or not boundary.is_valid: raise ValueError("Boundary invalid")
 feats=doc["features"]
 if len(feats)!=res.get("features_written"): raise ValueError("Feature count differs from sidecar")
 seen=set(); geoms=Counter(); cats=Counter(); tagkeys=Counter()
 invalid_id=empty=invalid=outside=missing_tags=0
 for i,f in enumerate(feats):
  if not isinstance(f,dict) or f.get("type")!="Feature": raise ValueError(f"Feature {i} malformed")
  p,g=f.get("properties"),f.get("geometry")
  if not isinstance(p,dict) or not isinstance(g,dict): raise ValueError(f"Feature {i} lacks properties/geometry")
  typ,oid,ref,tags=p.get("osm_type"),p.get("osm_id"),p.get("osm_reference"),p.get("tags")
  if typ not in {"node","way"} or not isinstance(oid,int) or ref!=f"{typ}/{oid}" or f.get("id")!=ref:
   invalid_id+=1; continue
  if ref in seen: raise ValueError(f"Duplicate OSM reference {ref}")
  seen.add(ref)
  if not isinstance(tags,dict) or not tags: missing_tags+=1; continue
  tagkeys.update(str(k) for k in tags)
  cats.update(str(k) for k in p.get("categories",[]))
  geom=shape(g); geoms[geom.geom_type]+=1
  if geom.is_empty: empty+=1; continue
  if not geom.is_valid: invalid+=1
  if not boundary.buffer(1e-9).covers(geom): outside+=1
 if any((invalid_id,empty,invalid,outside,missing_tags)): raise ValueError(f"QA failed: invalid_id={invalid_id}, empty={empty}, invalid={invalid}, outside={outside}, missing_tags={missing_tags}")
 if dict(sorted(cats.items()))!=dict(sorted(res.get("category_feature_counts",{}).items())): raise ValueError("Category counts differ from sidecar")
 return {
  "record_type":"phase3_prompt5_osm_extract_verification","status":"passed_with_scope_limitations",
  "source":{"provider":"OpenStreetMap contributors","endpoint":src["endpoint"],"method":src["acquisition_method"],"batch_count":16,"osm_base_timestamp":ts,"retrieved_at_utc":rt,"licence":LICENCE,"attribution":ATTRIBUTION},
  "payload":{"bytes":osm_path.stat().st_size,"sha256":ph,"feature_count":len(feats),"geometry_type_counts":dict(sorted(geoms.items())),"category_feature_counts":dict(sorted(cats.items())),"top_tag_keys":dict(tagkeys.most_common(25)),"duplicate_osm_references":0,"invalid_identity_count":0,"empty_geometry_count":0,"invalid_geometry_count":0,"outside_boundary_count":0},
  "boundary":{"sha256":bh,"geometry_type":boundary.geom_type,"valid":True,"bounds_wgs84":list(boundary.bounds)},
  "checks":{"pinned_payload_hash":True,"sidecar_payload_hash":True,"boundary_lineage":True,"odbl_attribution":True,"snapshot_timestamp":True,"unique_type_ids":True,"valid_nonempty_geometries":True,"within_boundary":True,"sidecar_counts":True},
  "limitations":["Focused tagged node/way extract, not a complete OSM database.","Relations and relation-only multipolygons were not queried.","Only selected building, highway, amenity, healthcare, leisure, landuse, natural and waterway tags were queried.","The 16 Overpass batches may reflect small differences in live database state.","Geometry QA does not establish positional accuracy or mapping completeness.","The study boundary is a provisional World Bank-derived 2018 geometry, not an authoritative current city or legal ward boundary.","OSM is ODbL. Retain attribution and review database-rights/share-alike obligations before redistribution.","Mapped features do not measure population, service quality, heat exposure or intervention suitability."]}

def main()->int:
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument("--osm",type=Path,default=ROOT/"data/raw/blantyre_osm_context.geojson.gz")
 ap.add_argument("--sidecar",type=Path,default=ROOT/"data/raw/blantyre_osm_context.geojson.json")
 ap.add_argument("--boundary",type=Path,default=ROOT/"data/boundaries/processed/blantyre_city_2018.geojson")
 ap.add_argument("--output",type=Path,required=True)
 a=ap.parse_args(); report=verify(a.osm,a.sidecar,a.boundary)
 a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
 print(json.dumps({"status":report["status"],"feature_count":report["payload"]["feature_count"],"geometry_type_counts":report["payload"]["geometry_type_counts"],"sha256":report["payload"]["sha256"]},sort_keys=True))
 return 0
if __name__=="__main__": raise SystemExit(main())
