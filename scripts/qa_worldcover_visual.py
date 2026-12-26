from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch
from rasterio.plot import plotting_extent

RASTER = Path(
    "data/processed/worldcover/worldcover_2021_blantyre.tif"
)
BOUNDARY = Path(
    "data/boundaries/processed/blantyre_wards_2018.geojson"
)
OUTPUT = Path(
    "data/processed/worldcover/qa_worldcover_2021.png"
)

CLASSES = {
    10: ("Tree cover", "#006400"),
    20: ("Shrubland", "#ffbb22"),
    30: ("Grassland", "#ffff4c"),
    40: ("Cropland", "#f096ff"),
    50: ("Built-up", "#fa0000"),
    60: ("Bare / sparse vegetation", "#b4b4b4"),
    80: ("Permanent water", "#0064c8"),
    90: ("Herbaceous wetland", "#0096a0"),
}

with rasterio.open(RASTER) as src:
    raster = src.read(1)
    extent = plotting_extent(src)
    nodata = src.nodata
    raster_crs = src.crs
    bounds = src.bounds

areas = gpd.read_file(BOUNDARY)

if areas.crs is None or raster_crs is None:
    raise ValueError("Missing CRS in raster or planning-area data.")

if len(areas) != 26:
    raise ValueError(f"Expected 26 planning areas, found {len(areas)}.")

if "TA_NAME" not in areas.columns:
    raise ValueError("TA_NAME field is missing.")

areas = areas.to_crs(raster_crs)

valid = raster != nodata if nodata is not None else np.ones(
    raster.shape, dtype=bool
)

observed = set(np.unique(raster[valid]).tolist())
unsupported = observed - set(CLASSES)

if unsupported:
    raise ValueError(f"Unexpected WorldCover classes: {unsupported}")

class_codes = list(CLASSES)
colors = [CLASSES[c][1] for c in class_codes]

cmap = ListedColormap(colors)
norm = BoundaryNorm(
    [c - 5 for c in class_codes] + [class_codes[-1] + 5],
    len(class_codes),
)

display = np.ma.masked_where(~valid, raster)

mean_lat = (bounds.bottom + bounds.top) / 2
map_aspect = 1 / np.cos(np.deg2rad(mean_lat))

fig, axes = plt.subplots(1, 2, figsize=(17, 10))

for ax in axes:
    ax.imshow(
        display,
        cmap=cmap,
        norm=norm,
        extent=extent,
        interpolation="nearest",
    )
    ax.set_aspect(map_aspect)
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")

axes[0].set_title("ESA WorldCover 2021: Blantyre")
areas.boundary.plot(
    ax=axes[1],
    color="black",
    linewidth=0.45,
)
areas.boundary.plot(
    ax=axes[1],
    color="white",
    linewidth=0.2,
)

for _, area in areas.iterrows():
    point = area.geometry.representative_point()
    axes[1].annotate(
        str(area["TA_NAME"]),
        (point.x, point.y),
        fontsize=5.5,
        ha="center",
        va="center",
        color="black",
        bbox={
            "facecolor": "white",
            "alpha": 0.65,
            "edgecolor": "none",
            "pad": 1,
        },
    )

axes[1].set_title(
    "WorldCover with 26 Planning-Area Boundaries"
)

legend = [
    Patch(
        facecolor=CLASSES[code][1],
        label=f"{code}: {CLASSES[code][0]}",
    )
    for code in class_codes
]

fig.legend(
    handles=legend,
    loc="lower center",
    ncol=4,
    frameon=False,
)

fig.suptitle(
    "Blantyre Land-Cover Visual Quality Review",
    fontsize=15,
)

plt.tight_layout(rect=(0, 0.10, 1, 0.95))
OUTPUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUTPUT, dpi=250, bbox_inches="tight")
plt.close(fig)

print("Output:", OUTPUT)
print("Planning areas:", len(areas))
print("Observed classes:", sorted(observed))
print("Valid raster pixels:", int(valid.sum()))
print("Raster CRS:", raster_crs)
