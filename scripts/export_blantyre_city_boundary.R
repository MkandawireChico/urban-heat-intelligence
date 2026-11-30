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
if (is.na(blantyre$ADM2_PCODE[[1]]) || is.na(blantyre$ADM1_EN[[1]])) {
  stop("Blantyre City administrative identifiers are incomplete")
}

# GeoJSON is written in WGS 84 longitude/latitude.
blantyre <- sf::st_transform(blantyre, 4326)
sf::st_write(blantyre, out_file, driver = "GeoJSON", delete_dsn = TRUE, quiet = TRUE)

metadata <- c(
  "source_dataset=Malawi Common Operational Datasets - Administrative Boundaries (COD-AB), version 02",
  paste0("source_package=mwmapdata ", as.character(utils::packageVersion("mwmapdata"))),
  paste0("source_valid_from=2023-04-05"),
  paste0("feature_name=", blantyre$ADM2_EN[[1]]),
  paste0("feature_code=", blantyre$ADM2_PCODE[[1]]),
  paste0("region=", blantyre$ADM1_EN[[1]]),
  "administrative_level=ADM2 city district",
  "crs=EPSG:4326",
  "interpretation=City-district boundary only; not a city ward boundary"
)
writeLines(metadata, paste0(out_file, ".metadata.txt"), useBytes = TRUE)

message("Exported validated Blantyre City boundary: ", out_file)
message("This boundary supports city-wide analysis only, not ward-level analysis.")
