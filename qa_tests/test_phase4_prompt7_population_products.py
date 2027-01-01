from __future__ import annotations

import numpy as np
import rasterio
from rasterio.transform import from_origin

from scripts.build_phase4_prompt7_population_products import encode_support_layers, remap_population_counts


def test_population_count_sum_is_conserved_on_aligned_coarsening():
    values = np.array([[1, 2], [3, 4]], dtype=np.float32)
    valid = np.ones((2, 2), dtype=bool)
    population, support = remap_population_counts(
        values, valid, from_origin(0, 200, 100, 100),
        rasterio.crs.CRS.from_epsg(32736), -9999.0,
        (1, 1), from_origin(0, 200, 200, 200),
        __import__("rasterio").crs.CRS.from_epsg(32736),
    )
    assert population[0, 0] == 10.0
    assert support[0, 0] == 1.0
    assert float(population.sum()) == float(values.sum())


def test_missing_source_cell_is_not_filled_or_counted():
    nodata = -9999.0
    values = np.array([[1, nodata], [3, 4]], dtype=np.float32)
    valid = values != nodata
    population, support = remap_population_counts(
        values, valid, from_origin(0, 200, 100, 100),
        __import__("rasterio").crs.CRS.from_epsg(32736), nodata,
        (1, 1), from_origin(0, 200, 200, 200),
        __import__("rasterio").crs.CRS.from_epsg(32736),
    )
    assert population[0, 0] == 8.0
    assert support[0, 0] == 0.75
    assert population[0, 0] / support[0, 0] == 8.0 / 0.75


def test_fully_missing_source_support_stays_empty():
    nodata = -9999.0
    values = np.full((2, 2), nodata, dtype=np.float32)
    valid = np.zeros((2, 2), dtype=bool)
    population, support = remap_population_counts(
        values, valid, from_origin(0, 200, 100, 100),
        __import__("rasterio").crs.CRS.from_epsg(32736), nodata,
        (1, 1), from_origin(0, 200, 200, 200),
        __import__("rasterio").crs.CRS.from_epsg(32736),
    )
    assert population[0, 0] == -9999.0
    assert support[0, 0] == 0.0



def test_support_layers_distinguish_missing_cells_from_outside_area():
    study = np.array([[True, True], [True, False]], dtype=bool)
    fraction = np.array([[1.0, 0.0], [0.45, 0.0]], dtype=np.float32)
    count_available = np.array([[True, False], [True, False]], dtype=bool)
    support_fraction, support_mask = encode_support_layers(study, fraction, count_available)
    assert np.allclose(support_fraction, [[1.0, 0.0], [0.45, -1.0]])
    assert support_mask.tolist() == [[1, 0], [1, 255]]
