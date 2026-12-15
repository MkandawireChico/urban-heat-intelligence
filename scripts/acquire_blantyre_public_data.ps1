#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BoundaryPackage,
    [string]$RepositoryRoot = (Get-Location).Path,
    [int]$PopulationYear = 2025,
    [double]$MaximumSceneCloudCover = 20,
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$repo = (Resolve-Path -LiteralPath $RepositoryRoot).Path
$package = (Resolve-Path -LiteralPath $BoundaryPackage).Path
$intake = Get-Command "heatadapt-data-intake" -ErrorAction SilentlyContinue
if (-not $intake) { throw "heatadapt-data-intake was not found. Install the project geo extra and its CLI first." }

$tempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("uhi-boundary-" + [guid]::NewGuid())
$processedDir = Join-Path $repo "data/processed"
$rawDir = Join-Path $repo "data/raw"
$boundaryPath = Join-Path $processedDir "blantyre_city_2018.geojson"

try {
    New-Item -ItemType Directory -Path $tempRoot -Force | Out-Null
    Expand-Archive -LiteralPath $package -DestinationPath $tempRoot -Force
    $sourceBoundary = Join-Path $tempRoot "processed/blantyre_city_2018.geojson"
    if (-not (Test-Path -LiteralPath $sourceBoundary -PathType Leaf)) {
        throw "The package does not contain processed/blantyre_city_2018.geojson."
    }

    New-Item -ItemType Directory -Path $processedDir -Force | Out-Null
    New-Item -ItemType Directory -Path $rawDir -Force | Out-Null
    $sourceHash = (Get-FileHash -LiteralPath $sourceBoundary -Algorithm SHA256).Hash
    if (Test-Path -LiteralPath $boundaryPath) {
        $existingHash = (Get-FileHash -LiteralPath $boundaryPath -Algorithm SHA256).Hash
        if ($existingHash -ne $sourceHash) {
            throw "A different city boundary already exists at $boundaryPath. Review it before replacing."
        }
    } else {
        Copy-Item -LiteralPath $sourceBoundary -Destination $boundaryPath
    }

    Push-Location $repo
    try {
        $overwriteArgs = @()
        if ($Force) { $overwriteArgs = @("--force") }

        Write-Host "Downloading WorldPop Global2 R2025A population raster ($PopulationYear, 100m)..."
        $populationArgs = @("worldpop-raster", "--boundary", $boundaryPath, "--year", "$PopulationYear", "--resolution", "100m", "--output", (Join-Path $rawDir "worldpop_blantyre_$($PopulationYear)_100m.tif")) + $overwriteArgs
        & $intake.Source @populationArgs
        if ($LASTEXITCODE -ne 0) { throw "WorldPop raster acquisition failed with exit code $LASTEXITCODE." }

        foreach ($year in 2022..2026) {
            $startDate = "$year-09-01"
            $endDate = "$year-10-31"
            $output = Join-Path $rawDir "landsat_scene_discovery_$year.json"
            Write-Host "Searching Landsat Collection 2 Level-2 scenes for $startDate to $endDate..."
            $landsatArgs = @("landsat", "--boundary", $boundaryPath, "--start", $startDate, "--end", $endDate, "--max-cloud", "$MaximumSceneCloudCover", "--limit", "100", "--output", $output) + $overwriteArgs
            & $intake.Source @landsatArgs
            if ($LASTEXITCODE -ne 0) { throw "Landsat discovery failed for $year with exit code $LASTEXITCODE." }
        }
    } finally {
        Pop-Location
    }

    Write-Host ""
    Write-Host "Acquisition requests completed. Review all five scene-discovery JSON files before downloading imagery."
    Write-Host "Boundary SHA-256: $sourceHash"
    Write-Host "Population raster: data/raw/worldpop_blantyre_$($PopulationYear)_100m.tif"
    Write-Host "Landsat discovery files: data/raw/landsat_scene_discovery_2022.json through 2026.json"
} finally {
    if (Test-Path -LiteralPath $tempRoot) { Remove-Item -LiteralPath $tempRoot -Recurse -Force }
}
