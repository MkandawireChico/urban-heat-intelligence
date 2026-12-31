from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

import geopandas as gpd
import rasterio
from shapely.geometry import box

from heatadapt.analysis_grid import create_analysis_grid

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "freeze_blantyre_analysis_grid.py"
SPEC = importlib.util.spec_from_file_location("prompt6_grid_freeze", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class Prompt6GridFreezeTests(unittest.TestCase):
    def test_grid_freeze_policy_is_explicit(self) -> None:
        self.assertEqual(MODULE.TARGET_CRS, "EPSG:32736")
        self.assertEqual(MODULE.RESOLUTION_M, 100.0)
        self.assertEqual(MODULE.EXPECTED_FEATURES, 26)
        self.assertEqual(MODULE.EXPECTED_ID_FIELD, "CODE")

    def test_boundary_hash_is_pinned(self) -> None:
        self.assertEqual(len(MODULE.EXPECTED_BOUNDARY_SHA256), 64)

    def test_freeze_rejects_unexpected_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            boundary = root / "empty.geojson"
            boundary.write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")
            sidecar = root / "empty.json"
            sidecar.write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "checksum"):
                MODULE.freeze(root / "out", boundary, sidecar)

    def test_grid_and_mask_are_deterministic_for_synthetic_polygon(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            boundary = root / "areas.geojson"
            frame = gpd.GeoDataFrame(
                {"CODE": ["A", "B"]},
                geometry=[box(10, 10, 110, 110), box(110, 10, 210, 110)],
                crs="EPSG:32736",
            )
            frame.to_file(boundary, driver="GeoJSON")
            grid = root / "grid.tif"
            report = create_analysis_grid(
                boundary, grid, target_crs="EPSG:32736", resolution_m=100,
                origin_x=0, origin_y=0,
            )
            self.assertEqual(report["width"], 3)
            self.assertEqual(report["height"], 2)
            mask = root / "mask.tif"
            mask_report = MODULE.build_mask(boundary, grid, mask)
            self.assertEqual(mask_report["inside_cells"], 2)
            with rasterio.open(mask) as dataset:
                self.assertEqual(dataset.crs.to_epsg(), 32736)
                self.assertEqual(dataset.res, (100, 100))


if __name__ == "__main__":
    unittest.main()
