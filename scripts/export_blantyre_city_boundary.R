# Export the official Blantyre City city-district boundary from the NSO/OCHA COD-AB v02 data.
#
# Run from the repository root:
#   Rscript scripts/export_blantyre_city_boundary.R
#
# One-time prerequisites:
#   install.packages(c("mwmapdata", "sf"))
#
# This exports a city-district boundary, not the 23 historical city wards.

suppressPackageStartupMessages({
  library(mwmapdata)
  library(sf)
})

out_dir <- file.path("data", "raw", "boundaries")
out_file <- file.path(out_dir, "blantyre_city_codab_v02.geojson")
dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)

boundaries <- mwmapdata::mw_level_2
required_fields <- c("ADM2_EN", "ADM2_PCODE", "ADM1_EN", "geometry")
missing_fields <- setdiff(required_fields, names(boundaries))
if (length(missing_fields) > 0) {
  stop("COD-AB data is missing required fields: ", paste(missing_fields, collapse = ", "))
}

blantyre <- boundaries[boundaries$ADM2_EN == "Blantyre City", ]
if (nrow(blantyre) != 1) {
  stop("Expected exactly one Blantyre City feature; found ", nrow(blantyre))
}
if (is.na(sf::st_crs(blantyre))) {
  stop("Boundary CRS is missing")
}

geometry_validity <- sf::st_is_valid(blantyre)
if (any(is.na(geometry_validity)) || !all(geometry_validity)) {
  stop("Blantyre City boundary geometry is invalid or indeterminate; do not repair silently")
}
if (any(sf::st_is_empty(blantyre))) {
  stop("Blantyre City boundary geometry is empty")
}
geometry_type <- as.character(sf::st_geometry_type(blantyre, by_geometry = TRUE)[[1]])
if (!geometry_type %in% c("POLYGON", "MULTIPOLYGON")) {
  stop("Expected polygonal city boundary; found ", geometry_type)
}
if (is.na(blantyre$ADM2_PCODE[[1]]) || is.na(blantyre$ADM1_EN[[1]])) {
  stop("Blantyre City administrative identifiers are incomplete")
}

# Calculate area in the appropriate local UTM zone, then export WGS 84 GeoJSON.
area_km2 <- as.numeric(sf::st_area(sf::st_transform(blantyre, 32736))) / 1e6
if (!is.finite(area_km2) || area_km2 <= 0) {
  stop("Boundary area must be finite and positive")
}

blantyre <- sf::st_transform(blantyre, 4326)
bbox <- sf::st_bbox(blantyre)
point_on_surface <- sf::st_coordinates(sf::st_point_on_surface(blantyre))
if (any(!is.finite(bbox)) || any(!is.finite(point_on_surface))) {
  stop("Boundary extent or representative point contains non-finite coordinates")
}
if (bbox[["xmin"]] < 32 || bbox[["xmax"]] > 36 ||
    bbox[["ymin"]] < -18 || bbox[["ymax"]] > -9) {
  stop("Boundary extent falls outside the broad Malawi coordinate sanity envelope")
}

sf::st_write(blantyre, out_file, driver = "GeoJSON", delete_dsn = TRUE, quiet = TRUE)

metadata <- c(
  "source_dataset=Malawi Common Operational Datasets - Administrative Boundaries (COD-AB), version 02",
  paste0("source_package=mwmapdata ", as.character(utils::packageVersion("mwmapdata"))),
  "source_valid_from=2023-04-05",
  paste0("feature_name=", blantyre$ADM2_EN[[1]]),
  paste0("feature_code=", blantyre$ADM2_PCODE[[1]]),
  paste0("region=", blantyre$ADM1_EN[[1]]),
  "administrative_level=ADM2 city district",
  paste0("geometry_type=", geometry_type),
  "geometry_validity=valid",
  paste0("area_km2_utm36s=", sprintf("%.4f", area_km2)),
  paste0("bbox_wgs84=", paste(sprintf("%.6f", as.numeric(bbox)), collapse = ",")),
  paste0("point_on_surface_wgs84=", paste(sprintf("%.6f", point_on_surface[1, 1:2]), collapse = ",")),
  "crs=EPSG:4326",
  "interpretation=City-district boundary only; not a city ward boundary"
)
writeLines(metadata, paste0(out_file, ".metadata.txt"), useBytes = TRUE)

message("Exported validated Blantyre City boundary: ", out_file)
message("Area (km2, UTM zone 36S): ", sprintf("%.4f", area_km2))
message("This boundary supports city-wide analysis only, not ward-level analysis.")
