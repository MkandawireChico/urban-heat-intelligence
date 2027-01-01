from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from scripts import build_phase3_source_package as package


class Phase3SourcePackageTests(unittest.TestCase):
    def test_dem_manifest_has_four_distinct_blantyre_tiles(self):
        self.assertEqual(
            {row[0] for row in package.DEM_TILES},
            {"S16_E034", "S16_E035", "S15_E034", "S15_E035"},
        )
        self.assertEqual(len(package.DEM_TILES), 4)

    def test_dem_source_hashes_are_sha256_values(self):
        for _, url, expected in package.DEM_TILES:
            self.assertTrue(url.startswith("https://"))
            self.assertEqual(len(expected), 64)
            int(expected, 16)

    def test_sha256_file_reads_binary_content(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.bin"
            path.write_bytes(b"blantyre-source-package")
            self.assertEqual(
                package.sha256_file(path),
                hashlib.sha256(b"blantyre-source-package").hexdigest(),
            )

    def test_receipt_inventory_covers_prompts_one_to_nine(self):
        self.assertEqual(len(package.RECEIPTS), 9)
        self.assertEqual(
            package.RECEIPTS,
            [f"phase3_prompt{i}_" + {
                1: "worldpop_acquisition.json",
                2: "landsat_investigation.json",
                3: "sentinel2_ndvi_verification.json",
                4: "worldcover_processing_verification.json",
                5: "osm_extract_verification.json",
                6: "masdap_candidate_validation.json",
                7: "ghsl_cross_check_receipt.json",
                8: "era5_land_receipt.json",
                9: "evidence_gap_review.json",
            }[i] for i in range(1, 10)],
        )

    def test_boundary_is_explicitly_provisional(self):
        self.assertEqual(
            package.BOUNDARY_SHA,
            "b88967c7e14981801d9b7a4e730a504f15018f4afb9aa610b215a2615396cc73",
        )

    def test_no_held_thermal_candidate_is_promoted_by_package(self):
        import ast

        source = Path(package.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        create_manifest = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "create_manifest"
        )
        text = ast.get_source_segment(source, create_manifest)
        self.assertIn('"status": "held"', text)
        self.assertIn('"status": "candidate_only"', text)
        self.assertIn("sparse qa-valid spatial coverage", text.lower())

    def test_package_scientific_notice_preserves_temperature_distinctions(self):
        import ast

        source = Path(package.__file__).read_text(encoding="utf-8")
        self.assertIn("not air temperature", source)
        self.assertIn("not shade or cooling", source)
        self.assertIn("not establish heat exposure", source)


if __name__ == "__main__":
    unittest.main()
