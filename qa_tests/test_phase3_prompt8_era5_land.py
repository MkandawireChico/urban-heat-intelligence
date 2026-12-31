from __future__ import annotations

import unittest
from unittest.mock import patch

from scripts import evaluate_era5_land_context as era5


class Era5LandEvaluationTests(unittest.TestCase):
    def test_primary_variables_are_surface_meteorological_context(self):
        names = {v["cds_name"] for v in era5.VARIABLES}
        self.assertTrue({"2m_temperature", "2m_dewpoint_temperature",
                         "10m_u_component_of_wind", "10m_v_component_of_wind"}.issubset(names))
        self.assertNotIn("skin_temperature", names)

    def test_accumulations_are_not_treated_as_simple_means(self):
        by_name = {v["cds_name"]: v for v in era5.VARIABLES}
        for name in ("total_precipitation", "surface_solar_radiation_downwards",
                     "surface_sensible_heat_flux"):
            self.assertIn("accumulation", by_name[name]["aggregation"].lower())

    def test_spatial_resolution_and_scale_warning_are_explicit(self):
        report = era5.build_report()
        self.assertEqual(report["dataset"]["cds_grid"], "regular latitude-longitude, 0.1 degree")
        self.assertIn("cannot resolve neighbourhood", report["blantyre_context"]["scale_warning"])
        self.assertFalse(report["decisions"]["local_heat_risk_or_landsat_lst_claims_authorised"])

    def test_failed_probe_is_recorded_without_claiming_success(self):
        with patch.object(era5.urllib.request, "urlopen", side_effect=OSError("offline")):
            result = era5.probe({"name": "test", "url": "https://example.invalid"})
        self.assertIsNone(result["http_status"])
        self.assertIsNotNone(result["error"])
        self.assertFalse(result["era5_land_mention"])

    def test_hourly_accumulation_caveat_is_documented(self):
        report = era5.build_report()
        caveats = " ".join(report["known_issues"])
        self.assertIn("reset at midnight", caveats)
        self.assertIn("not land surface temperature", caveats)


if __name__ == "__main__":
    unittest.main()
