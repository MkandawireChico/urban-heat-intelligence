from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "assess_blantyre_ward_crosswalk.py"
SPEC = importlib.util.spec_from_file_location("crosswalk_assessment", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class Prompt5CrosswalkTests(unittest.TestCase):
    def test_name_normalization_is_conservative(self) -> None:
        self.assertEqual(MODULE.normalize_name("Michiru Ward"), "michiru")
        self.assertEqual(MODULE.normalize_name("Ndirande Gamulani Ward"), "ndirande gamulani")
        self.assertNotEqual(
            MODULE.normalize_name("Ndirande North Ward"),
            MODULE.normalize_name("Ndirande Gamulani Ward"),
        )

    def test_source_is_pinned(self) -> None:
        self.assertEqual(
            MODULE.SOURCE_COMMIT,
            "cc4dc66ff472880f71c17f3a3b15af738a96cec0",
        )
        self.assertIn(".shp", MODULE.SOURCE_COMPONENTS)
        self.assertIn(".dbf", MODULE.SOURCE_COMPONENTS)
        self.assertIn(".prj", MODULE.SOURCE_COMPONENTS)


if __name__ == "__main__":
    unittest.main()
