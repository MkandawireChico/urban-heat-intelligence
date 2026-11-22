"""Read-only API for project metadata and data readiness.

The API exposes catalogue metadata and validated spatial inputs. It does not
invent analytical measurements or infer that downloaded data is verified.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any, Literal, TypedDict
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from heatadapt.catalogue import load_catalogue
from heatadapt.data_quality import assess_metadata
from heatadapt.decision_log import (
    DecisionConflictError,
    DecisionRecordError,
    create_decision_record,
    get_decision_history,
    get_decision_record,
    list_decision_records,
    update_decision_record,
    verify_decision_history,
)
from heatadapt.equity import EquityObservation, calculate_equity_metric
from heatadapt.geojson import validate_boundary_geojson
from heatadapt.models import InterventionOption, PlanningArea, ScoringWeights
from heatadapt.scoring import compare_weight_scenarios

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CATALOGUE_PATH = PROJECT_ROOT / "data" / "catalogue.json"
INTERVENTIONS_PATH = PROJECT_ROOT / "data" / "interventions.json"
EVIDENCE_PATH = PROJECT_ROOT / "data" / "evidence_register.json"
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






class PlanningAreaInput(BaseModel):
    """User-entered normalised planning assumptions for a scenario."""

    area_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    heat_exposure: float = Field(ge=0, le=1, allow_inf_nan=False)
    population_exposure: float = Field(ge=0, le=1, allow_inf_nan=False)
    social_vulnerability: float = Field(ge=0, le=1, allow_inf_nan=False)
    data_confidence: float = Field(default=1.0, ge=0, le=1, allow_inf_nan=False)


class InterventionOptionInput(BaseModel):
    """User-entered intervention assumptions, not measured benefits or costs."""

    option_id: str = Field(min_length=1, max_length=100)
    area_id: str = Field(min_length=1, max_length=100)
    intervention_type: str = Field(min_length=1, max_length=120)
    capital_cost: float = Field(ge=0, allow_inf_nan=False)
    annual_maintenance_cost: float = Field(ge=0, allow_inf_nan=False)
    benefit_potential: float = Field(ge=0, le=1, allow_inf_nan=False)
    feasibility: float = Field(ge=0, le=1, allow_inf_nan=False)
    co_benefit: float = Field(default=0, ge=0, le=1, allow_inf_nan=False)


class ScoringWeightsInput(BaseModel):
    """Non-negative user-selected weights for a single scenario."""

    heat: float = Field(default=0.30, ge=0, allow_inf_nan=False)
    population: float = Field(default=0.20, ge=0, allow_inf_nan=False)
    vulnerability: float = Field(default=0.25, ge=0, allow_inf_nan=False)
    feasibility: float = Field(default=0.15, ge=0, allow_inf_nan=False)
    co_benefit: float = Field(default=0.10, ge=0, allow_inf_nan=False)


class RankSensitivityRequest(BaseModel):
    """Explicitly supplied alternatives for a non-probabilistic sensitivity check."""

    planning_areas: list[PlanningAreaInput] = Field(min_length=1, max_length=100)
    options: list[InterventionOptionInput] = Field(min_length=1, max_length=200)
    scenarios: dict[str, ScoringWeightsInput] = Field(min_length=2, max_length=20)
    maintenance_years: int = Field(default=5, ge=0, le=50)
    cost_unit: str = Field(default="user-defined units", min_length=1, max_length=40)


class RankSensitivityItem(BaseModel):
    option_id: str
    area_id: str
    intervention_type: str
    evidence_confidence: float
    scenario_ranks: dict[str, int]
    scenario_scores: dict[str, float]
    best_rank: int
    worst_rank: int
    mean_rank: float
    top_rank_count: int
    lifecycle_cost: float


class RankSensitivityResponse(BaseModel):
    status: Literal["scenario_estimate"]
    method_notice: str
    scenario_count: int
    maintenance_years: int
    cost_unit: str
    results: list[RankSensitivityItem]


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





class EquityMetricRequest(BaseModel):
    """Declared metric inputs and review gates; values are not fetched from source files."""

    metric_id: Literal["EQ-01", "EQ-02", "EQ-03", "EQ-04", "EQ-05", "EQ-06", "EQ-07"]
    numerator: float | None = Field(default=None, allow_inf_nan=False)
    denominator: float | None = Field(default=None, allow_inf_nan=False)
    comparison_numerator: float | None = Field(default=None, allow_inf_nan=False)
    comparison_denominator: float | None = Field(default=None, allow_inf_nan=False)
    unit: str = Field(default="proportion", min_length=1, max_length=40)
    source_ids: list[str] = Field(min_length=1, max_length=20)
    source_versions: list[str] = Field(min_length=1, max_length=20)
    geography: str = Field(min_length=1, max_length=200)
    boundary_version: str = Field(min_length=1, max_length=120)
    reference_period: str = Field(min_length=1, max_length=80)
    quality_gate_passed: bool = False
    privacy_reviewed: bool = False
    spatial_temporal_compatibility_confirmed: bool = False

    @model_validator(mode="after")
    def validate_provenance_cardinality(self) -> EquityMetricRequest:
        if len(self.source_ids) != len(self.source_versions):
            raise ValueError("Each source ID must have a corresponding source version")
        if len(set(self.source_ids)) != len(self.source_ids):
            raise ValueError("Source IDs must be unique")
        return self


class EquityMetricResponse(BaseModel):
    metric_id: str
    status: Literal[
        "blocked_missing_data",
        "blocked_quality_gate",
        "not_calculable",
        "calculated_provisional",
    ]
    value: float | None
    unit: str
    formula: str
    explanation: str
    source_ids: list[str]
    source_versions: list[str]
    geography: str
    boundary_version: str
    reference_period: str
    limitations: list[str]



class DecisionRecordWrite(BaseModel):
    """Complete schema-validated decision record submitted for creation."""

    record: dict[str, Any]


class DecisionRecordUpdate(BaseModel):
    """Complete replacement record with optimistic version precondition."""

    record: dict[str, Any]
    expected_version: int = Field(ge=1)


class DecisionRecordEnvelope(BaseModel):
    decision_id: str
    version: int
    record_hash: str
    record: dict[str, Any]


class DecisionHistoryEvent(BaseModel):
    version: int
    action: Literal["created", "updated"]
    record: dict[str, Any]
    previous_hash: str
    event_hash: str
    recorded_at: str


class DecisionHistoryResponse(BaseModel):
    decision_id: str
    verified: bool
    events: list[DecisionHistoryEvent]


class DataQualityAssessmentRequest(BaseModel):
    """User-submitted file metadata and quality summary; not a file upload."""

    dataset_id: str = Field(min_length=1, max_length=120)
    file_name: str = Field(min_length=1, max_length=255)
    file_size_bytes: int = Field(gt=0, le=10**13)
    sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    retrieved_date: date
    data_start: date | None = None
    data_end: date | None = None
    declared_crs: str | None = Field(default=None, max_length=80)
    expected_crs: str | None = Field(default=None, max_length=80)
    feature_count: int | None = Field(default=None, ge=0, le=100_000_000)
    invalid_geometry_count: int | None = Field(default=None, ge=0, le=100_000_000)
    missing_required_count: int | None = Field(default=None, ge=0, le=10**12)
    required_value_count: int | None = Field(default=None, ge=0, le=10**12)
    nodata_cell_count: int | None = Field(default=None, ge=0, le=10**15)
    total_cell_count: int | None = Field(default=None, ge=0, le=10**15)


class QualityCheckResponse(BaseModel):
    check_id: str
    label: str
    status: Literal["pass", "warning", "fail", "not_assessed"]
    detail: str


class DataQualityAssessmentResponse(BaseModel):
    assessment_status: Literal["metadata_assessment"]
    decision_gate: Literal["hold", "review_required"]
    dataset_id: str
    file_name: str
    file_size_bytes: int
    sha256_recorded: str
    checksum_verified: bool
    checks: list[QualityCheckResponse]
    limitations: list[str]


class EvidenceRecordResponse(BaseModel):
    """Traceable publication record with separate appraisal and local-relevance fields."""

    evidence_id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=500)
    authors: list[str]
    publication_year: int | None = Field(default=None, ge=1800, le=2100)
    publisher: str
    source_url: str = Field(min_length=12, max_length=2048)
    evidence_type: str
    geography: str
    climate_context: str
    spatial_temporal_scope: str
    method_summary: str
    population_or_setting: str
    findings_summary: str
    limitations: list[str]
    relevance_to_blantyre: Literal["direct", "contextual", "uncertain", "not_assessed"]
    review_status: Literal["unreviewed", "screened", "appraised", "excluded"]
    linked_decisions: list[str]
    source_version: str
    last_reviewed: date | None = None
    reviewer_notes: str

    @field_validator("source_url")
    @classmethod
    def require_https_source(cls, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("source_url must be a valid HTTPS URL")
        return value

    @model_validator(mode="after")
    def validate_appraisal_record(self) -> EvidenceRecordResponse:
        if self.review_status == "appraised":
            if self.last_reviewed is None or not self.reviewer_notes.strip():
                raise ValueError(
                    "Appraised records require last_reviewed and documented reviewer_notes"
                )
        if self.last_reviewed is not None and self.last_reviewed > date.today():
            raise ValueError("last_reviewed cannot be in the future")
        if self.relevance_to_blantyre == "direct" and "blantyre" not in self.geography.casefold():
            raise ValueError(
                "Direct Blantyre relevance requires evidence geographically situated in Blantyre"
            )
        return self


class EvidenceRegisterResponse(BaseModel):
    """Evidence register and governance notice."""

    schema_version: str
    status: Literal["evidence_register"]
    notice: str
    records: list[EvidenceRecordResponse]

    @model_validator(mode="after")
    def require_unique_evidence_ids(self) -> EvidenceRegisterResponse:
        identifiers = [record.evidence_id for record in self.records]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Evidence record IDs must be unique")
        return self


def get_evidence_register() -> EvidenceRegisterResponse:
    """Load source records without inventing or automatically appraising evidence."""
    payload = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
    return EvidenceRegisterResponse.model_validate(payload)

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






def run_rank_sensitivity(
    request: RankSensitivityRequest,
) -> RankSensitivityResponse:
    """Compare option ranks across declared, equally counted weight scenarios."""
    areas = [PlanningArea(**item.model_dump()) for item in request.planning_areas]
    options = [InterventionOption(**item.model_dump()) for item in request.options]
    scenarios = {
        scenario_id: ScoringWeights(**weights.model_dump())
        for scenario_id, weights in request.scenarios.items()
    }
    try:
        results = compare_weight_scenarios(
            areas,
            options,
            scenarios,
            maintenance_years=request.maintenance_years,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    return RankSensitivityResponse(
        status="scenario_estimate",
        method_notice=(
            "Results use only user-supplied normalised indicators, option assumptions "
            "and weight alternatives. Scenario counts are not probabilities. Scores "
            "are screening indices, not measured cooling, health or causal effects. "
            "Lifecycle costs are undiscounted and use the supplied cost unit."
        ),
        scenario_count=len(scenarios),
        maintenance_years=request.maintenance_years,
        cost_unit=request.cost_unit,
        results=[
            RankSensitivityItem(
                option_id=item.option_id,
                area_id=item.area_id,
                intervention_type=item.intervention_type,
                evidence_confidence=item.evidence_confidence,
                scenario_ranks=item.scenario_ranks,
                scenario_scores=item.scenario_scores,
                best_rank=item.best_rank,
                worst_rank=item.worst_rank,
                mean_rank=item.mean_rank,
                top_rank_count=item.top_rank_count,
                lifecycle_cost=item.lifecycle_cost,
            )
            for item in results
        ],
    )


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
        "source_url": (
            "https://datacatalog.worldbank.org/search/dataset/0042046/malawi-city-extents"
        ),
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
    allow_methods=["GET", "POST"],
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








@app.post(
    "/api/v1/equity/metrics/calculate",
    response_model=EquityMetricResponse,
    tags=["equity"],
)
def calculate_equity(request: EquityMetricRequest) -> EquityMetricResponse:
    """Calculate a provisional metric from explicitly supplied, gated inputs."""
    observation = EquityObservation(
        metric_id=request.metric_id,
        numerator=request.numerator,
        denominator=request.denominator,
        comparison_numerator=request.comparison_numerator,
        comparison_denominator=request.comparison_denominator,
        unit=request.unit,
        source_ids=tuple(request.source_ids),
        source_versions=tuple(request.source_versions),
        geography=request.geography,
        boundary_version=request.boundary_version,
        reference_period=request.reference_period,
        quality_gate_passed=request.quality_gate_passed,
        privacy_reviewed=request.privacy_reviewed,
        spatial_temporal_compatibility_confirmed=request.spatial_temporal_compatibility_confirmed,
    )
    result = calculate_equity_metric(observation)
    return EquityMetricResponse(
        metric_id=result.metric_id,
        status=result.status,
        value=result.value,
        unit=result.unit,
        formula=result.formula,
        explanation=result.explanation,
        source_ids=list(result.source_ids),
        source_versions=list(result.source_versions),
        geography=result.geography,
        boundary_version=result.boundary_version,
        reference_period=result.reference_period,
        limitations=list(result.limitations),
    )



@app.post(
    "/api/v1/decisions",
    response_model=DecisionRecordEnvelope,
    status_code=201,
    tags=["decisions"],
)
def create_decision(request: DecisionRecordWrite) -> dict[str, Any]:
    """Create a schema-validated decision and immutable version-one event."""
    try:
        return create_decision_record(request.record)
    except DecisionConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except DecisionRecordError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get(
    "/api/v1/decisions",
    response_model=list[DecisionRecordEnvelope],
    tags=["decisions"],
)
def list_decisions() -> list[dict[str, Any]]:
    """List current decision versions."""
    return list_decision_records()


@app.get(
    "/api/v1/decisions/{decision_id}",
    response_model=DecisionRecordEnvelope,
    tags=["decisions"],
)
def read_decision(decision_id: str) -> dict[str, Any]:
    """Read the latest version of one decision record."""
    record = get_decision_record(decision_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Decision record not found")
    return record


@app.put(
    "/api/v1/decisions/{decision_id}",
    response_model=DecisionRecordEnvelope,
    tags=["decisions"],
)
def revise_decision(
    decision_id: str,
    request: DecisionRecordUpdate,
) -> dict[str, Any]:
    """Append a new version; prior audit events are preserved."""
    try:
        return update_decision_record(
            decision_id,
            request.record,
            request.expected_version,
        )
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Decision record not found") from error
    except DecisionConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except DecisionRecordError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get(
    "/api/v1/decisions/{decision_id}/history",
    response_model=DecisionHistoryResponse,
    tags=["decisions"],
)
def read_decision_history(decision_id: str) -> dict[str, Any]:
    """Return the version history and whether its hash chain verifies."""
    events = get_decision_history(decision_id)
    if events is None:
        raise HTTPException(status_code=404, detail="Decision record not found")
    return {
        "decision_id": decision_id,
        "verified": verify_decision_history(decision_id),
        "events": events,
    }


@app.post(
    "/api/v1/data-quality/assess",
    response_model=DataQualityAssessmentResponse,
    tags=["data"],
)
def data_quality_assess(
    request: DataQualityAssessmentRequest,
) -> DataQualityAssessmentResponse:
    """Assess submitted QA metadata without claiming to inspect the source file."""
    report = assess_metadata(**request.model_dump())
    return DataQualityAssessmentResponse.model_validate(report.to_dict())


@app.post(
    "/api/v1/scenarios/rank-sensitivity",
    response_model=RankSensitivityResponse,
    tags=["planning"],
)
def rank_sensitivity(request: RankSensitivityRequest) -> RankSensitivityResponse:
    """Return ranking variation across user-declared alternative weight sets."""
    return run_rank_sensitivity(request)


@app.get(
    "/api/v1/interventions",
    response_model=InterventionCatalogueResponse,
    tags=["planning"],
)
def interventions() -> InterventionCatalogueResponse:
    """Return generic intervention reference material, not local feasibility claims."""
    return get_intervention_catalogue()


@app.get("/api/v1/evidence", response_model=EvidenceRegisterResponse, tags=["governance"])
def evidence() -> EvidenceRegisterResponse:
    """Return traceable evidence metadata and explicit appraisal states."""
    return get_evidence_register()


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
