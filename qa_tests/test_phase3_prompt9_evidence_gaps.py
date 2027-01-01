from __future__ import annotations

import unittest
from unittest.mock import patch

from scripts import review_evidence_gaps as review


class EvidenceGapReviewTests(unittest.TestCase):
    def test_required_evidence_domains_are_explicit(self):
        domains = {row["domain"] for row in review.GAPS}
        self.assertTrue({
            "Population distribution", "Land cover and vegetation",
            "Urban form and building morphology", "Terrain and elevation",
            "Meteorological background", "Thermal observations",
            "Health and heat vulnerability",
        }.issubset(domains))

    def test_terrain_candidate_is_not_misrepresented_as_bare_earth(self):
        report = review.build_report(include_probes=False)
        dem = report["candidate_evaluations"]["copernicus_dem_glo30"]
        self.assertIn("Digital Surface Model", dem["known_semantics"])
        self.assertIn("not bare-earth", dem["known_semantics"])
        self.assertFalse(dem["accepted"])

    def test_ecostress_is_not_assumed_to_have_city_coverage(self):
        report = review.build_report(include_probes=False)
        eco = report["candidate_evaluations"]["ecostress_l2t_lste_v003"]
        self.assertIn("actual Blantyre granules", eco["coverage"])
        self.assertFalse(eco["accepted"])
        self.assertEqual(report["overall_decision"]["new_sources_accepted"], [])

    def test_cmr_granules_are_parsed_and_limited_to_samples(self):
        payload = {
            "feed": {
                "hits": 2,
                "entry": [
                    {"id": "one", "title": "granule one", "time_start": "2025-01-01T00:00:00Z", "links": []},
                    {"id": "two", "title": "granule two", "time_start": "2025-01-02T00:00:00Z", "links": []},
                ],
            }
        }
        class Response:
            status = 200
            headers = {"Content-Type": "application/json"}
            def __enter__(self): return self
            def __exit__(self, *args): return None
            def read(self, size): return __import__("json").dumps(payload).encode()
            def geturl(self): return "https://cmr.earthdata.nasa.gov/search/granules.json"
        with patch.object(review.urllib.request, "urlopen", return_value=Response()):
            result = review.probe({"name": "NASA CMR ECOSTRESS Blantyre granule search", "url": "https://cmr.earthdata.nasa.gov/search/granules.json"})
        self.assertEqual(result["granule_count_returned"], 2)
        self.assertEqual(result["hits"], 2)

    def test_probe_failure_is_recorded(self):
        with patch.object(review.urllib.request, "urlopen", side_effect=OSError("offline")):
            result = review.probe({"name": "test", "url": "https://example.invalid"})
        self.assertIsNone(result["http_status"])
        self.assertIn("OSError", result["error"])

    def test_dem_tile_manifest_covers_all_four_blantyre_tiles(self):
        self.assertEqual(
            {tile["name"] for tile in review.DEM_TILE_OBJECTS},
            {"S16_E034", "S16_E035", "S15_E034", "S15_E035"},
        )
        self.assertEqual(len(review.DEM_TILE_OBJECTS), 4)

    def test_no_source_is_accepted_without_acquisition(self):
        report = review.build_report(include_probes=False)
        self.assertEqual(report["overall_decision"]["new_sources_accepted"], [])
        self.assertFalse(report["overall_decision"]["new_source_bytes_acquired"])

    def test_no_false_citywide_thermal_or_clinical_claim(self):
        report = review.build_report(include_probes=False)
        decision = report["overall_decision"]
        self.assertFalse(decision["citywide_landsat_lst_authorised"])
        self.assertFalse(decision["neighbourhood_air_temperature_or_clinical_risk_authorised"])


if __name__ == "__main__":
    unittest.main()
