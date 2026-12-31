from __future__ import annotations

import unittest
from unittest.mock import patch

from scripts import evaluate_ghsl_cross_check as ghsl


class GhslEvaluationTests(unittest.TestCase):
    def test_two_official_products_have_distinct_roles_and_provenance(self):
        self.assertEqual(len(ghsl.SOURCES), 2)
        by_name = {item["product"]: item for item in ghsl.SOURCES}
        self.assertIn("GPWv4.11", by_name["GHS-POP R2023A"]["source_method"])
        self.assertIn("square metres", by_name["GHS-BUILT-S R2023A"]["units"])
        self.assertEqual(by_name["GHS-POP R2023A"]["recommended_epoch"], 2020)

    def test_population_epoch_and_resolution_are_explicit(self):
        pop = ghsl.SOURCES[0]
        self.assertEqual(pop["epochs"], list(range(1975, 2031, 5)))
        self.assertIn("100 m", pop["resolutions"])
        self.assertIn("1 km", pop["resolutions"])
        self.assertEqual(pop["nodata"], -200)

    def test_bucket_listing_parses_keys_and_truncation(self):
        xml = b"""<?xml version="1.0"?><ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><IsTruncated>true</IsTruncated><Contents><Key>ghs-pop/example.tif</Key></Contents></ListBucketResult>"""
        fake = {"http_status": 200, "_body": xml, "url": "x", "final_url": "x",
                "content_type": "application/xml", "bytes_read": len(xml), "sha256": "a"*64,
                "truncated": False, "elapsed_seconds": 0.1, "error": None}
        with patch.object(ghsl, "fetch", return_value=fake):
            result = ghsl.list_bucket("ghs-pop/")
        self.assertEqual(result["sample_keys"], ["ghs-pop/example.tif"])
        self.assertTrue(result["listing_truncated"])
        self.assertEqual(result["e2020_100m_objects"], [])
        self.assertEqual(result["e2020_3arcsec_objects"], [])

    def test_no_source_is_accepted_without_raster_acquisition(self):
        fake = {"http_status": 503, "_body": b"", "url": "x", "final_url": None,
                "content_type": None, "bytes_read": 0, "sha256": None,
                "truncated": False, "elapsed_seconds": 0.1, "error": "unavailable"}
        with patch.object(ghsl, "fetch", side_effect=lambda _url: dict(fake)):
            with patch.object(ghsl, "list_bucket", return_value={
                "http_status": 503, "keys_returned": 0, "sample_keys": [],
                "listing_truncated": False, "prefix": "x"
            }):
                report = ghsl.build_report()
        self.assertEqual(report["decisions"]["accepted_project_sources_added"], [])
        self.assertFalse(report["decisions"]["raster_data_acquired"])
        self.assertFalse(report["decisions"]["worldpop_2024_replaced"])
        self.assertFalse(report["decisions"]["worldcover_2021_replaced"])
        self.assertTrue(all(not p["raster_acquired"] for p in report["products"]))

    def test_built_surface_is_distinct_from_categorical_land_cover(self):
        built = ghsl.SOURCES[1]
        self.assertEqual(built["units"], "square metres of built-up surface per cell")
        self.assertIn("not equivalent to land-cover class 50", built["role"])


if __name__ == "__main__":
    unittest.main()
