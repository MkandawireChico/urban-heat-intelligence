"""Read-only API for project metadata and data readiness.

The API exposes catalogue metadata and validated spatial inputs. It does not
invent analytical measurements or infer that downloaded data is verified.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import Literal, TypedDict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from heatadapt.catalogue import load_catalogue
from heatadapt.geojson import validate_boundary_geojson

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CATALOGUE_PATH = PROJECT_ROOT / "data" / "catalogue.json"
INTERVENTIONS_PATH = PROJECT_ROOT / "data" / "interventions.json"
DEFAULT_BOUNDARY_PATH = (
    PROJECT_ROOT / "data" / "boundaries" / "processed" / "blantyre_wards_2018.geojson"
)

Status = Literal["planned", "assessed", "downloaded", "verified", "rejected"]
BoundaryStatus = Literal["missing", "available", "invalid"]


class BoundaryCommon(TypedDict):
    """Strongly typed immutable source metadata shared by boundary states."""

    boundary_id: str
    name: str
    source_name: str
    source_url: str
    download_url: str
    licence: str
    source_last_updated: str
    source_metadata_date: str
    source_layer: str
    source_crs: str
    output_crs: str
    source_archive_sha256: str
    expected_feature_count: int
    authority_note: str


class DatasetResponse(BaseModel):
    """Public, read-only representation of a registered data source."""

    model_config = ConfigDict(frozen=True)

    dataset_id: str
    title: str
    provider: str
    source_url: str
    licence: str
    spatial_resolution: str
    temporal_coverage: str
    intended_use: str
    limitations: str
    status: Status


class ReadinessItem(BaseModel):
    """A human-readable readiness signal, not a quality certification."""

    dataset_id: str
    title: str
    status: Status
    readiness_label: str
    note: str


class ProjectResponse(BaseModel):
    name: str
    study_area: str
    country: str
    purpose: str
    scientific_notice: str


class ReadinessResponse(BaseModel):
    total_sources: int
    verified_sources: int
    downloaded_sources: int
    assessed_sources: int
    planned_sources: int
    items: list[ReadinessItem]




class InterventionResponse(BaseModel):
    """Reference description of an intervention, not a local recommendation."""

    intervention_id: str
    name: str
    category: str
    description: str
    planning_requirements: list[str]
    lifecycle_obligations: list[str]
    equity_considerations: list[str]
    evidence_requirements: list[str]
    monitoring_indicators: list[str]
    limitations: list[str]


class InterventionCatalogueResponse(BaseModel):
    """Intervention reference catalogue and its interpretation limits."""

    schema_version: str
    status: Literal["reference_catalogue"]
    notice: str
    interventions: list[InterventionResponse]


class BoundaryResponse(BaseModel):
    """Boundary delivery contract with provenance and structural QA state."""

    status: BoundaryStatus
    boundary_id: str
    name: str
    source_name: str
    source_url: str
    download_url: str
    licence: str
    source_last_updated: str
    source_metadata_date: str
    source_layer: str
    source_crs: str
    output_crs: str
    source_archive_sha256: str
    expected_feature_count: int
    authority_note: str
    validation_note: str
    feature_count: int | None = None
    geometry_types: list[str] = Field(default_factory=list)
    bounds_wgs84: tuple[float, float, float, float] | None = None
    geojson: dict[str, object] | None = None


def get_catalogue() -> list[DatasetResponse]:
    """Load the current source register from the repository catalogue."""
    records = load_catalogue(CATALOGUE_PATH)
    return [DatasetResponse(**asdict(record)) for record in records]


def readiness_label(status: Status) -> tuple[str, str]:
    """Map acquisition state to a cautious user-facing label and explanation."""
    labels: dict[Status, tuple[str, str]] = {
        "planned": ("Not retrieved", "Source identified; local data has not been retrieved."),
        "assessed": (
            "Source assessed",
            "Metadata reviewed; local data retrieval or validation is pending.",
        ),
        "downloaded": (
            "Downloaded · validation pending",
            "A copy is recorded, but download does not establish authority "
            "or analytical suitability.",
        ),
        "verified": (
            "Verified",
            "The documented verification workflow has passed for the registered purpose.",
        ),
        "rejected": (
            "Rejected",
            "This source is not approved for the registered analytical purpose.",
        ),
    }
    return labels[status]




def get_intervention_catalogue() -> InterventionCatalogueResponse:
    """Load the curated intervention reference catalogue."""
    payload = json.loads(INTERVENTIONS_PATH.read_text(encoding="utf-8"))
    return InterventionCatalogueResponse.model_validate(payload)


def get_boundary_path() -> Path:
    """Resolve the configured boundary path without requiring a local dataset."""
    configured = os.getenv("HEATADAPT_BOUNDARY_GEOJSON")
    return Path(configured).expanduser() if configured else DEFAULT_BOUNDARY_PATH


def get_boundary() -> BoundaryResponse:
    """Return validated ward geometry when present, otherwise an honest empty state."""
    path = get_boundary_path()
    common: BoundaryCommon = {
        "boundary_id": "blantyre-wards-world-bank-2018",
        "name": "Blantyre ward boundaries",
        "source_name": "World Bank Malawi City Extents",
        "source_url": "https://datacatalog.worldbank.org/search/dataset/0042046/malawi-city-extents",
        "download_url": (
            "https://datacatalogfiles.worldbank.org/ddh-published/0042046/1/"
            "DR0052566/mwi_blantyrecity.zip"
        ),
        "licence": "CC BY 4.0",
        "source_last_updated": "2018-02-24",
        "source_metadata_date": "2016-12-15",
        "source_layer": "MWI_BlantyreCity",
        "source_crs": "EPSG:32736",
        "output_crs": "EPSG:4326",
        "source_archive_sha256": "8687565564d0516b1f77a9ce64c09ca5d260e6e952ee8a7b550ed66dbe8cebc7",
        "expected_feature_count": 26,
        "authority_note": (
            "Provisional study boundary derived from a 2016 source dataset published in 2018. "
            "Not a legally authoritative or current administrative boundary."
        ),
    }
    if not path.is_file():
        return BoundaryResponse(
            status="missing",
            validation_note=(
                "No local GeoJSON boundary file is configured. Geometry is not displayed."
            ),
            **common,
        )

    try:
        summary = validate_boundary_geojson(path)
        if summary.feature_count != 26:
            return BoundaryResponse(
                status="invalid",
                validation_note=(
                    "Expected 26 ward polygons from the registered source; "
                    f"found {summary.feature_count}. Geometry is not returned."
                ),
                **common,
            )
        geojson = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return BoundaryResponse(
            status="invalid",
            validation_note=f"Structural validation failed: {error}",
            **common,
        )

    return BoundaryResponse(
        status="available",
        validation_note=(
            "GeoJSON structure and WGS84 coordinate ranges passed. This does not certify "
            "administrative authority, positional accuracy, topology or completeness."
        ),
        feature_count=summary.feature_count,
        geometry_types=list(summary.geometry_types),
        bounds_wgs84=summary.bounds,
        geojson=geojson,
        **common,
    )


app = FastAPI(
    title="Urban Heat Intelligence API",
    version="0.2.0",
    description="Read-only project metadata, provenance and validated spatial inputs.",
)

allowed_origins = [
    origin.strip()
    for origin in os.getenv("HEATADAPT_CORS_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/health", tags=["operations"])
def health() -> dict[str, str]:
    """Return service health without claiming that data pipelines are ready."""
    return {"status": "ok", "service": "urban-heat-intelligence-api"}


@app.get("/api/v1/project", response_model=ProjectResponse, tags=["project"])
def project() -> ProjectResponse:
    """Return stable project identity and scientific interpretation notice."""
    return ProjectResponse(
        name="Urban Heat Intelligence",
        study_area="Blantyre",
        country="Malawi",
        purpose="Equity-aware, locally feasible urban heat adaptation decision support.",
        scientific_notice=(
            "Satellite land-surface temperature is not air temperature, indoor temperature, "
            "personal heat exposure or clinical heat risk. Scenario assumptions are not "
            "measured intervention outcomes."
        ),
    )


@app.get("/api/v1/datasets", response_model=list[DatasetResponse], tags=["data"])
def datasets() -> list[DatasetResponse]:
    """Return the source catalogue, including limitations and acquisition status."""
    return get_catalogue()


@app.get("/api/v1/data-readiness", response_model=ReadinessResponse, tags=["data"])
def data_readiness() -> ReadinessResponse:
    """Summarise source acquisition states without conflating them with validation."""
    records = get_catalogue()
    counts = {
        status: sum(record.status == status for record in records)
        for status in ("verified", "downloaded", "assessed", "planned")
    }
    items: list[ReadinessItem] = []
    for record in records:
        label, note = readiness_label(record.status)
        items.append(
            ReadinessItem(
                dataset_id=record.dataset_id,
                title=record.title,
                status=record.status,
                readiness_label=label,
                note=note,
            )
        )
    return ReadinessResponse(
        total_sources=len(records),
        verified_sources=counts["verified"],
        downloaded_sources=counts["downloaded"],
        assessed_sources=counts["assessed"],
        planned_sources=counts["planned"],
        items=items,
    )




@app.get(
    "/api/v1/interventions",
    response_model=InterventionCatalogueResponse,
    tags=["planning"],
)
def interventions() -> InterventionCatalogueResponse:
    """Return generic intervention reference material, not local feasibility claims."""
    return get_intervention_catalogue()


@app.get("/api/v1/boundary", response_model=BoundaryResponse, tags=["spatial"])
def boundary() -> BoundaryResponse:
    """Return Blantyre ward geometry only after structural validation."""
    return get_boundary()


def main() -> None:
    """Run the local development API."""
    import uvicorn

    uvicorn.run("heatadapt.api:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
