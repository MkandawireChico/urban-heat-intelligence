from __future__ import annotations

import unittest
from unittest.mock import patch

from scripts import validate_masdap_candidates as validator


class MasdapCandidateValidationTests(unittest.TestCase):
    def test_exactly_four_known_candidates_are_assessed(self):
        self.assertEqual(len(validator.CANDIDATES), 4)
        self.assertEqual(
            {item["resource_id"] for item in validator.CANDIDATES},
            {
                "c874a25e-52a1-4fd0-b1a3-49dee9031ce7",
                "4bf92f18-584a-11e3-b58b-12313d0244c1",
                "acf10dec-b97d-11e3-95bc-12313d0244c1",
                "cd395340-ae21-11e9-a1cd-0242ac160003",
            },
        )

    def test_no_candidate_is_promoted_without_download_and_licence_validation(self):
        for item in validator.CANDIDATES:
            self.assertEqual(item["licence"], "Not Specified")
            self.assertFalse(item.get("accepted_for_analysis", False))

    def test_metadata_probe_records_tls_or_http_failure_without_claiming_offline(self):
        with patch.object(validator, "_fetch", return_value={
            "requested_url": "https://example.invalid", "final_url": None,
            "http_status": None, "content_type": None, "bytes_read": 0,
            "sha256": None, "elapsed_seconds": 0.1, "error": "URLError: TLS failure"
        }):
            result = validator._candidate_result(validator.CANDIDATES[0])
        self.assertIsNone(result["live_metadata_probe"]["http_status"])
        self.assertFalse(result["resource_bytes_acquired"])
        self.assertFalse(result["accepted_for_analysis"])

    def test_http_success_is_not_mistaken_for_dataset_acquisition(self):
        fake = {
            "requested_url": "https://example.invalid", "final_url": "https://example.invalid",
            "http_status": 200, "content_type": "text/html", "bytes_read": 120,
            "sha256": "a" * 64, "elapsed_seconds": 0.1, "error": None
        }
        with patch.object(validator, "_fetch", return_value=fake), patch(
            "scripts.validate_masdap_candidates.urlopen"
        ) as opener:
            opener.return_value.__enter__.return_value.read.return_value = b"<html><title>metadata</title></html>"
            result = validator._candidate_result(validator.CANDIDATES[0])
        self.assertEqual(result["live_metadata_probe"]["http_status"], 200)
        self.assertFalse(result["resource_bytes_acquired"])
        self.assertFalse(result["accepted_for_analysis"])

    def test_report_preserves_boundary_and_does_not_admit_candidates(self):
        with patch.object(validator, "_candidate_result", side_effect=lambda x: {
            **x, "live_metadata_probe": {"http_status": 503}, "resource_bytes_acquired": False,
            "accepted_for_analysis": False
        }), patch.object(validator, "_fetch", return_value={"http_status": 503}):
            report = validator.build_report()
        self.assertEqual(report["candidate_count"], 4)
        self.assertEqual(report["decisions"]["accepted_datasets"], [])
        self.assertEqual(report["decisions"]["acquired_datasets"], [])
        self.assertTrue(report["decisions"]["world_bank_boundary_preserved"])

    def test_candidate_rejection_reasons_are_explicit(self):
        for item in validator.CANDIDATES:
            self.assertTrue(item["reason"])
            self.assertTrue(item["decision"])
            self.assertIn("Not Specified", item["licence"])


if __name__ == "__main__":
    unittest.main()
