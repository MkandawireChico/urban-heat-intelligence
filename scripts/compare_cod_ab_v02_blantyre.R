#!/usr/bin/env Rscript
suppressPackageStartupMessages({
  library(sf)
  library(lwgeom)
  library(jsonlite)
})

repo_commit <- "5c543ddb26e4337db35205338fa1b02c8bb95923"
rda_url <- paste0(
  "https://raw.githubusercontent.com/bitacanalytics/mwmapdata/",
  repo_commit, "/data/mw_level_2.rda"
)
rda_path <- tempfile(fileext = ".rda")
download.file(rda_url, rda_path, mode = "wb", quiet = TRUE)
sha <- system2("sha256sum", rda_path, stdout = TRUE)
sha256 <- strsplit(sha, "[[:space:]]+")[[1]][1]

env <- new.env(parent = emptyenv())
loaded <- load(rda_path, envir = env)
if (!("mw_level_2" %in% loaded)) stop("mw_level_2 object missing from RDA")
adm2 <- env$mw_level_2

required <- c("ADM2_EN", "ADM2_PCODE")
if (!all(required %in% names(adm2))) stop("Required ADM2 name/code fields are missing")
if (nrow(adm2) != 32L) stop(paste("Expected 32 ADM2 features; found", nrow(adm2)))
if (is.na(st_crs(adm2))) stop("COD-AB v02 package object has no CRS")
if (st_crs(adm2)$epsg != 4326) stop("Expected EPSG:4326 package geometry")
if (any(st_is_empty(adm2))) stop("ADM2 contains empty geometries")
if (any(!st_is_valid(adm2))) stop("ADM2 contains invalid geometries")

city <- adm2[trimws(tolower(adm2$ADM2_EN)) == "blantyre city", ]
if (nrow(city) != 1L) stop(paste("Expected one exact Blantyre City feature; found", nrow(city)))
if (as.character(city$ADM2_PCODE[[1]]) == "") stop("Blantyre City P-code is blank")

world_bank <- st_read(
  "data/boundaries/processed/blantyre_city_2018.geojson",
  quiet = TRUE
)
if (nrow(world_bank) != 1L) stop("Expected one World Bank city outline")
if (is.na(st_crs(world_bank))) stop("World Bank baseline CRS missing")

city_utm <- st_transform(city, 32736)
wb_utm <- st_transform(world_bank, 32736)
g_cod <- st_geometry(city_utm)[[1]]
g_wb <- st_union(st_geometry(wb_utm))

intersection <- st_intersection(g_cod, g_wb)
union_geom <- st_union(g_cod, g_wb)
symdiff <- st_sym_difference(g_cod, g_wb)
area_cod <- as.numeric(st_area(g_cod)) / 1e6
area_wb <- as.numeric(st_area(g_wb)) / 1e6
area_intersection <- as.numeric(st_area(intersection)) / 1e6
area_union <- as.numeric(st_area(union_geom)) / 1e6
hausdorff <- as.numeric(st_hausdorff_distance(g_cod, g_wb))

report <- list(
  schema_version = "1.0.0",
  record_type = "cod_ab_v02_blantyre_city_geometry_comparison",
  generated_at_utc = format(Sys.time(), tz = "UTC", usetz = TRUE),
  source = list(
    publisher = "National Statistics Office of Malawi / OCHA HDX",
    dataset = "Malawi Common Operational Dataset - Administrative Boundaries",
    version = "02",
    valid_from = "2023-04-05",
    distribution = "mwmapdata R package derived sf object",
    distribution_repository = "https://github.com/bitacanalytics/mwmapdata",
    distribution_commit = repo_commit,
    object_path = "data/mw_level_2.rda",
    object_blob_sha = "fae1364cdf5475b424d312ac111d8a0d5271453c",
    downloaded_object_sha256 = sha256,
    license = "CC BY 4.0 (as stated by mwmapdata distribution)",
    package_build_notes = "The package maintainer documents rebuilding the object from OCHA HDX / NSO COD-AB v02 shapefiles, retaining core fields, transforming to EPSG:4326 and applying st_make_valid(). This is a derived distribution, not the original raw shapefile."
  ),
  layer = list(
    feature_count = nrow(adm2),
    crs = st_crs(adm2)$input,
    geometry_types = unique(as.character(st_geometry_type(adm2))),
    all_geometries_valid = all(st_is_valid(adm2)),
    name_field = "ADM2_EN",
    code_field = "ADM2_PCODE"
  ),
  selected_feature = list(
    name = as.character(city$ADM2_EN[[1]]),
    pcode = as.character(city$ADM2_PCODE[[1]]),
    geometry_type = as.character(st_geometry_type(city)[[1]]),
    is_valid = as.logical(st_is_valid(city)[[1]]),
    area_km2 = round(area_cod, 6)
  ),
  comparison = list(
    comparison_crs = "EPSG:32736",
    cod_ab_v02_area_km2 = round(area_cod, 6),
    world_bank_2018_area_km2 = round(area_wb, 6),
    intersection_area_km2 = round(area_intersection, 6),
    union_area_km2 = round(area_union, 6),
    cod_ab_coverage_of_world_bank_pct = round(area_intersection / area_wb * 100, 6),
    world_bank_coverage_of_cod_ab_pct = round(area_intersection / area_cod * 100, 6),
    intersection_over_union = round(area_intersection / area_union, 8),
    symmetric_difference_km2 = round(as.numeric(st_area(symdiff)) / 1e6, 6),
    hausdorff_distance_m = round(hausdorff, 2),
    both_geometries_valid = isTRUE(st_is_valid(city)[[1]]) && isTRUE(st_is_valid(world_bank)[[1]])
  ),
  interpretation = list(
    status = "comparison_completed",
    note = "This is the NSO-sourced COD-AB v02 packaged geometry. It is distinct from the current OCHA FISS v01 resource downloaded from the HDX package endpoint earlier in Prompt 4. Outer-boundary agreement does not establish ward-level equivalence or legal authority."
  )
)

out <- "data/reference/cod_ab_v02_blantyre_geometry_comparison.json"
dir.create(dirname(out), recursive = TRUE, showWarnings = FALSE)
write_json(report, out, auto_unbox = TRUE, pretty = TRUE, na = "null")
cat(toJSON(report$comparison, auto_unbox = TRUE, pretty = TRUE), "\n")
cat("RDA SHA-256:", sha256, "\n")
