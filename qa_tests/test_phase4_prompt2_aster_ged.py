import json

import numpy as np
import rasterio
from rasterio.transform import from_origin

from scripts.audit_aster_ged_emissivity_support import audit


def _write(path, values, *, transform, crs="EPSG:32636", nodata=0):
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=values.shape[1],
        height=values.shape[0],
        count=1,
        dtype=values.dtype,
        crs=crs,
        transform=transform,
        nodata=nodata,
    ) as dst:
        dst.write(values, 1)


def test_aster_ged_support_audit_uses_native_grid_and_reports_overlap(tmp_path):
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text(json.dumps({
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[0, 0], [0.002, 0], [0.002, 0.002], [0, 0.002], [0, 0]]],
            },
        }],
    }))
    native_transform = from_origin(0, 0.002, 0.001, 0.001)
    landsat_transform = from_origin(0, 0.002, 0.0005, 0.0005)
    b13 = tmp_path / "b13.tif"
    b14 = tmp_path / "b14.tif"
    obs = tmp_path / "obs.tif"
    st = tmp_path / "st.tif"
    emis = tmp_path / "emis.tif"
    _write(b13, np.array([[960, 0], [960, 960]], dtype="uint16"), transform=native_transform, crs="EPSG:4326", nodata=65535)
    _write(b14, np.array([[963, 963], [0, 963]], dtype="uint16"), transform=native_transform, crs="EPSG:4326", nodata=65535)
    _write(obs, np.array([[1, 1], [1, 0]], dtype="uint8"), transform=native_transform, crs="EPSG:4326", nodata=255)
    landsat_values = np.array([[1, 1, 0, 0], [1, 1, 0, 0], [0, 0, 1, 1], [0, 0, 1, 1]], dtype="uint8")
    _write(st, landsat_values, transform=landsat_transform, crs="EPSG:4326")
    _write(emis, landsat_values.copy(), transform=landsat_transform, crs="EPSG:4326")
    output = tmp_path / "audit.json"

    result = audit(
        boundary_path=boundary,
        ged_band13_path=b13,
        ged_band14_path=b14,
        ged_num_obs_path=obs,
        landsat_st_b10_path=st,
        landsat_st_emis_path=emis,
        output_path=output,
    )

    assert result["aster_ged_native"]["native_aoi_cells"] == 4
    assert result["aster_ged_native"]["joint_valid_cells"] == 1
    assert result["landsat_scene"]["st_b10_st_emis_masks_equal"] is True
    assert result["cross_grid_comparison"]["ged_support_cells_on_landsat_grid"] > 0
    assert json.loads(output.read_text())["status"] == "diagnostic_only_causal_attribution_not_proven"
