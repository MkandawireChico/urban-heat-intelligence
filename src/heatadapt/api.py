"""Read-only API for project metadata and data readiness.

The API exposes catalogue metadata only. It does not invent analytical
measurements or infer that a downloaded dataset has passed scientific review.
"""

from __future__ import annotations

import os
from dataclasses import asdict
from pathlib import Path
from typing import Literal, cast

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict

from heatadapt.catalogue import load_catalogue

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CATALOGUE_PATH = PROJECT_ROOT / "data" / "catalogue.json"

Status = Literal["planned", "assessed", "downloaded", "verified", "rejected"]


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


app = FastAPI(
    title="Urban Heat Intelligence API",
    version="0.1.0",
    description="Read-only project metadata and data provenance endpoints.",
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
    counts = {status: sum(record.status == status for record in records) for status in (
        "verified", "downloaded", "assessed", "planned"
    )}
    items: list[ReadinessItem] = []
    for record in records:
        label, note = readiness_label(cast(Status, record.status))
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


def main() -> None:
    """Run the local development API."""
    import uvicorn

    uvicorn.run("heatadapt.api:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
