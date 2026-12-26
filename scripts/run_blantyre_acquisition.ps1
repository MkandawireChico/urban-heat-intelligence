#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$RepositoryRoot = (Get-Location).Path,
    [string]$BoundaryArchive,
    [int]$PopulationYear = 2025,
    [string]$LandsatStart = "2025-09-01",
    [string]$LandsatEnd = "2025-11-30",
    [double]$MaximumSceneCloudCover = 20,
    [string[]]$AllowedPlatforms = @("landsat-8", "landsat-9"),
    [int[]]$TargetMonths = @(9, 10, 11),
    [int]$MinimumSceneCount = 2,
    [string]$WorldCoverAreaIdField = "ID_",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$repo = (Resolve-Path -LiteralPath $RepositoryRoot).Path
$archiveUrl = "https://datacatalogfiles.worldbank.org/ddh-published/0042046/1/DR0052566/mwi_blantyrecity.zip"
$expectedArchiveSha256 = "8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7"
$rawDir = Join-Path $repo "data/raw"
$processedDir = Join-Path $repo "data/processed"
$archivePath = if ($BoundaryArchive) { (Resolve-Path -LiteralPath $BoundaryArchive).Path } else { Join-Path $rawDir "mwi_blantyrecity.zip" }
$boundaryPath = Join-Path $processedDir "blantyre_city_2018_provisional.geojson"
$boundaryMetadataPath = "$($boundaryPath).json"
$planningAreasPath = Join-Path $processedDir "blantyre_city_2018_provisional_planning_areas.geojson"
$populationPath = Join-Path $rawDir "worldpop_blantyre_$($PopulationYear)_100m.tif"
$scenePath = Join-Path $rawDir "landsat_scene_discovery_$($LandsatStart)_$($LandsatEnd).json"
$selectionPath = Join-Path $processedDir "landsat_scene_selection_$($LandsatStart)_$($LandsatEnd).json"
$sentinel2Path = Join-Path $rawDir "sentinel2_scene_discovery_$($LandsatStart)_$($LandsatEnd).json"
$worldcoverPath = Join-Path $rawDir "esa_worldcover_2021_tile_discovery.json"
$worldcoverDir = Join-Path $rawDir "esa_worldcover_2021_tiles"
$worldcoverManifest = Join-Path $worldcoverDir "worldcover_download_manifest.json"
$worldcoverClipped = Join-Path $processedDir "esa_worldcover_2021_blantyre_clip.tif"
$worldcoverSummary = Join-Path $processedDir "worldcover_planning_area_summary.json"
$residentialLocationsDir = Join-Path $rawDir "blantyre_residential_locations"
$residentialReviewDir = Join-Path $processedDir "residential_locations_boundary_review"

$python = Get-Command "python" -ErrorAction SilentlyContinue
$intake = Get-Command "heatadapt-data-intake" -ErrorAction SilentlyContinue
$selector = Get-Command "heatadapt-select-landsat-scenes" -ErrorAction SilentlyContinue
$residentialAcquirer = Get-Command "heatadapt-acquire-residential-locations" -ErrorAction SilentlyContinue
$residentialReviewer = Get-Command "heatadapt-review-residential-geography" -ErrorAction SilentlyContinue
$sentinel2Discoverer = Get-Command "heatadapt-discover-sentinel2" -ErrorAction SilentlyContinue
$worldcoverDiscoverer = Get-Command "heatadapt-discover-worldcover" -ErrorAction SilentlyContinue
$worldcoverDownloader = Get-Command "heatadapt-download-worldcover" -ErrorAction SilentlyContinue
$worldcoverClipper = Get-Command "heatadapt-clip-worldcover" -ErrorAction SilentlyContinue
$worldcoverCompiler = Get-Command "heatadapt-compile-worldcover" -ErrorAction SilentlyContinue
if (-not $python) { throw "Python was not found. Activate the project virtual environment first." }
if (-not $intake) { throw "heatadapt-data-intake was not found. Install the project geo extra first." }
if (-not $selector) { throw "heatadapt-select-landsat-scenes was not found. Install the project scene-selection command first." }
if (-not $residentialAcquirer) { throw "heatadapt-acquire-residential-locations was not found. Install the project package first." }
if (-not $residentialReviewer) { throw "heatadapt-review-residential-geography was not found. Install the project package first." }
if (-not $sentinel2Discoverer) { throw "heatadapt-discover-sentinel2 was not found. Install the project package first." }
if (-not $worldcoverDiscoverer) { throw "heatadapt-discover-worldcover was not found. Install the project package first." }
if (-not $worldcoverDownloader) { throw "heatadapt-download-worldcover was not found. Install the project geo extra first." }
if (-not $worldcoverClipper) { throw "heatadapt-clip-worldcover was not found. Install the project geo extra first." }
if (-not $worldcoverCompiler) { throw "heatadapt-compile-worldcover was not found. Install the project geo extra first." }
if ($MinimumSceneCount -lt 2) { throw "MinimumSceneCount must be at least 2." }
if (-not $AllowedPlatforms -or $AllowedPlatforms.Count -eq 0) { throw "At least one Landsat platform is required." }
if (-not $TargetMonths -or $TargetMonths.Count -eq 0 -or ($TargetMonths | Where-Object { $_ -lt 1 -or $_ -gt 12 })) { throw "TargetMonths must contain calendar months from 1 to 12." }
if ($MaximumSceneCloudCover -lt 0 -or $MaximumSceneCloudCover -gt 100) { throw "MaximumSceneCloudCover must be between 0 and 100." }
if ([datetime]::Parse($LandsatEnd) -lt [datetime]::Parse($LandsatStart)) { throw "LandsatEnd must not precede LandsatStart." }

New-Item -ItemType Directory -Path $rawDir -Force | Out-Null
New-Item -ItemType Directory -Path $processedDir -Force | Out-Null

if (-not (Test-Path -LiteralPath $archivePath -PathType Leaf)) {
    if ($BoundaryArchive) { throw "Boundary archive not found: $archivePath" }
    Write-Host "Downloading the World Bank 2018 Blantyre boundary archive..."
    Invoke-WebRequest -Uri $archiveUrl -OutFile $archivePath
}
$actualHash = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actualHash -ne $expectedArchiveSha256) {
    throw "Boundary archive checksum mismatch. Expected $expectedArchiveSha256; received $actualHash."
}

$prepareArgs = @(
    (Join-Path $repo "scripts/prepare_world_bank_boundary.py"),
    "--archive", $archivePath,
    "--output", $boundaryPath,
    "--planning-areas-output", $planningAreasPath
)
if ($Force) { $prepareArgs += "--force" }
Push-Location $repo
try {
    Write-Host "Preparing and validating the provisional city outline..."
    & $python.Source @prepareArgs
    if ($LASTEXITCODE -ne 0) { throw "Boundary preparation failed with exit code $LASTEXITCODE." }

    $overwriteArgs = @()
    if ($Force) { $overwriteArgs = @("--force") }

    Write-Host "Acquiring published Blantyre district residential locations from Zenodo..."
    $residentialArgs = @("--output-dir", $residentialLocationsDir) + $overwriteArgs
    & $residentialAcquirer.Source @residentialArgs
    if ($LASTEXITCODE -ne 0) { throw "Residential-location acquisition failed with exit code $LASTEXITCODE." }

    Write-Host "Classifying residential points against the provisional city outline..."
    $reviewArgs = @(
        "--source-dir", $residentialLocationsDir,
        "--boundary", $boundaryPath,
        "--boundary-metadata", $boundaryMetadataPath,
        "--output-dir", $residentialReviewDir
    ) + $overwriteArgs
    & $residentialReviewer.Source @reviewArgs
    if ($LASTEXITCODE -ne 0) { throw "Residential geographic review failed with exit code $LASTEXITCODE." }

    Write-Host "Downloading WorldPop Global2 R2025A population raster ($PopulationYear, 100m)..."
    $populationArgs = @(
        "worldpop-raster", "--boundary", $boundaryPath,
        "--year", "$PopulationYear", "--resolution", "100m",
        "--output", $populationPath
    ) + $overwriteArgs
    & $intake.Source @populationArgs
    if ($LASTEXITCODE -ne 0) { throw "WorldPop acquisition failed with exit code $LASTEXITCODE." }

    Write-Host "Discovering Landsat Collection 2 Level-2 scenes..."
    $landsatArgs = @(
        "landsat", "--boundary", $boundaryPath,
        "--start", $LandsatStart, "--end", $LandsatEnd,
        "--max-cloud", "$MaximumSceneCloudCover", "--limit", "100",
        "--output", $scenePath
    ) + $overwriteArgs
    & $intake.Source @landsatArgs
    if ($LASTEXITCODE -ne 0) { throw "Landsat discovery failed with exit code $LASTEXITCODE." }

    Write-Host "Applying explicit date, platform, processing-level and cloud-cover selection rules..."
    $selectionArgs = @(
        "--discovery", $scenePath,
        "--output", $selectionPath,
        "--start-date", $LandsatStart,
        "--end-date", $LandsatEnd,
        "--maximum-cloud-cover", "$MaximumSceneCloudCover",
        "--processing-level", "L2SP",
        "--minimum-scenes", "$MinimumSceneCount",
        "--platforms"
    ) + $AllowedPlatforms + @("--target-months") + $TargetMonths
    if ($Force) { $selectionArgs += "--force" }
    & $selector.Source @selectionArgs
    if ($LASTEXITCODE -eq 2) {
        Write-Warning "The scene-selection report was written, but fewer than $MinimumSceneCount scenes qualified."
    } elseif ($LASTEXITCODE -ne 0) {
        throw "Landsat scene selection failed with exit code $LASTEXITCODE."
    }

    Write-Host "Discovering Sentinel-2 Level-2A scenes for vegetation context..."
    $sentinel2Args = @(
        "--boundary", $boundaryPath,
        "--start", $LandsatStart,
        "--end", $LandsatEnd,
        "--maximum-cloud-cover", "$MaximumSceneCloudCover",
        "--limit", "100",
        "--output", $sentinel2Path
    ) + $overwriteArgs
    & $sentinel2Discoverer.Source @sentinel2Args
    if ($LASTEXITCODE -ne 0) { throw "Sentinel-2 discovery failed with exit code $LASTEXITCODE." }

    Write-Host "Discovering ESA WorldCover 2021 10 m land-cover tiles..."
    $worldcoverArgs = @(
        "--boundary", $boundaryPath,
        "--year", "2021",
        "--limit", "100",
        "--output", $worldcoverPath
    ) + $overwriteArgs
    & $worldcoverDiscoverer.Source @worldcoverArgs
    if ($LASTEXITCODE -ne 0) { throw "ESA WorldCover discovery failed with exit code $LASTEXITCODE." }

    Write-Host "Downloading discovered ESA WorldCover map tiles with SHA-256 receipts..."
    $worldcoverDownloadArgs = @("--discovery", $worldcoverPath, "--output-dir", $worldcoverDir) + $overwriteArgs
    & $worldcoverDownloader.Source @worldcoverDownloadArgs
    if ($LASTEXITCODE -ne 0) { throw "ESA WorldCover tile download failed with exit code $LASTEXITCODE." }

    Write-Host "Mosaicking and clipping WorldCover to the provisional Blantyre boundary..."
    $worldcoverClipArgs = @("--manifest", $worldcoverManifest, "--boundary", $boundaryPath, "--output", $worldcoverClipped) + $overwriteArgs
    & $worldcoverClipper.Source @worldcoverClipArgs
    if ($LASTEXITCODE -ne 0) { throw "ESA WorldCover clipping failed with exit code $LASTEXITCODE." }

    Write-Host "Calculating geodesic class-area summaries for provisional planning areas..."
    $worldcoverSummaryArgs = @(
        "--raster", $worldcoverClipped,
        "--raster-report", "$($worldcoverClipped).json",
        "--planning-areas", $planningAreasPath,
        "--boundary", $boundaryPath,
        "--output", $worldcoverSummary,
        "--area-id-field", $WorldCoverAreaIdField
    ) + $overwriteArgs
    & $worldcoverCompiler.Source @worldcoverSummaryArgs
    if ($LASTEXITCODE -ne 0) { throw "ESA WorldCover planning-area summary failed with exit code $LASTEXITCODE." }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "Acquisition workflow completed. Review metadata and scene candidates before selecting imagery."
Write-Host "Boundary: $boundaryPath"
Write-Host "Planning-area polygons: $planningAreasPath"
Write-Host "Population raster: $populationPath"
Write-Host "Landsat discovery: $scenePath"
Write-Host "Landsat selection: $selectionPath"
Write-Host "Sentinel-2 discovery: $sentinel2Path"
Write-Host "ESA WorldCover tile discovery: $worldcoverPath"
Write-Host "ESA WorldCover downloaded tiles: $worldcoverDir"
Write-Host "ESA WorldCover clipped raster: $worldcoverClipped"
Write-Host "ESA WorldCover planning-area summary: $worldcoverSummary"
Write-Host "Residential locations: $residentialLocationsDir"
Write-Host "Residential geography review: $residentialReviewDir"
Write-Host "All data outputs remain local and are not committed to Git."
