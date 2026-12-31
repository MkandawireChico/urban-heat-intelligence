from __future__ import annotations
import numpy as np
import rasterio
from rasterio.transform import from_origin
from heatadapt.worldcover import CLASS_LEGEND

def test_worldcover_v200_class_legend_is_exact():
    assert set(CLASS_LEGEND) == {10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100}
    assert CLASS_LEGEND[10] == "tree_cover"
    assert CLASS_LEGEND[50] == "built_up"
    assert CLASS_LEGEND[80] == "permanent_water_bodies"

def test_worldcover_class_values_remain_categorical(tmp_path):
    path = tmp_path / "worldcover.tif"
    expected = np.array([[10, 20], [40, 50]], dtype=np.uint8)
    with rasterio.open(path, "w", driver="GTiff", width=2, height=2, count=1,
        dtype="uint8", crs="EPSG:4326",
        transform=from_origin(35, -15, 1 / 12000, 1 / 12000), nodata=0) as dataset:
        dataset.write(expected, 1)
    with rasterio.open(path) as dataset:
        assert dataset.dtypes == ("uint8",)
        assert dataset.nodata == 0
        assert np.array_equal(dataset.read(1), expected)
        assert set(np.unique(dataset.read(1))).issubset(CLASS_LEGEND)
