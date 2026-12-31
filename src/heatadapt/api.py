"""Project API for metadata, data quality and transparent planning assessments.

The API exposes catalogue metadata and validated spatial inputs. Planning
assessments use explicit analyst-supplied evidence and do not invent measurements.
"""

from __future__ import annotations

import asyncio
import base64
import csv
import gzip
import hashlib
import io
import json
import math
import os
import re
import secrets
import tempfile
import threading
import uuid
import zlib
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal, TypedDict, cast
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

import ijson
from fastapi import FastAPI, File, Form, Header, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator
from shapely import set_precision as shapely_set_precision
from shapely.geometry import mapping as shapely_mapping
from shapely.geometry import shape as shapely_shape

from heatadapt.admin_governance_store import (
    AdminGovernanceConflict,
    AdminGovernanceNotFound,
    AdminGovernanceUnavailable,
    accept_invitation,
    approve_succession_request,
    bootstrap_first_platform_admin,
    complete_recovery_with_auth_update,
    complete_succession_with_auth_update,
    create_invitation,
    create_recovery_request,
    create_succession_request,
    expire_due_invitations,
    get_account_state,
    get_invitation,
    get_recovery_request_by_token,
    get_succession_request,
    list_admin_audit_events,
    list_invitations,
    list_recovery_requests,
    list_succession_requests,
    read_reviewer_role_audit,
    record_reviewer_role_change,
    run_with_governance_lock,
    transition_account_state_with_auth_update,
    transition_invitation,
    transition_recovery_request,
    transition_succession_request,
)
from heatadapt.artifact_intake import (
    PROFILES,
    compare_raster_grids,
    compare_raster_validity_support,
    inspect_artifact,
    validate_dataset_profile,
)
from heatadapt.catalogue import load_catalogue
from heatadapt.data_quality import (
    UnifiedAssessmentError,
    assess_metadata,
    compile_unified_assessment,
)
from heatadapt.dataset_storage import import_repository_dataset_assets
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
from heatadapt.feasibility import FeasibilityAssessmentError, assess_intervention_feasibility
from heatadapt.geojson import inspect_boundary_geojson, validate_boundary_geojson
from heatadapt.models import InterventionOption, PlanningArea, ScoringWeights
from heatadapt.monitoring import MonitoringError, assess_monitoring_plan
from heatadapt.monitoring_alerts import build_monitoring_alerts
from heatadapt.monitoring_evidence import (
    MAX_ATTACHMENT_BYTES,
    MonitoringEvidenceConflict,
    MonitoringEvidenceError,
    build_evidence_integrity_report,
    capture_plan_evidence_snapshot,
    list_observation_attachments,
    read_observation_attachment,
    register_observation_attachment,
)
from heatadapt.monitoring_export import MonitoringExportError, build_monitoring_audit_export
from heatadapt.monitoring_import import (
    MonitoringImportError,
    preview_monitoring_csv,
    select_import_rows,
)
from heatadapt.monitoring_report import build_monitoring_pdf_report
from heatadapt.monitoring_store import (
    MonitoringRecordConflict,
    cancel_monitoring_import,
    commit_monitoring_import_record,
    create_monitoring_record,
    get_monitoring_history,
    get_monitoring_import,
    get_monitoring_record,
    get_monitoring_snapshot,
    list_monitoring_alert_reviews,
    list_monitoring_records,
    record_monitoring_alert_review,
    stage_monitoring_import,
    update_monitoring_record,
    verify_monitoring_history,
)
from heatadapt.monitoring_verification import apply_observation_review
from heatadapt.portfolio import PortfolioError, optimise_portfolios
from heatadapt.portfolio_stress import PortfolioStressError, stress_test_portfolios
from heatadapt.postgres_store import (
    DatabaseConnectionError,
    check_database_connection,
    delete_private_dataset_asset,
    postgres_enabled,
    publish_dataset_asset,
    register_dataset_asset,
)
from heatadapt.scoring import compare_weight_scenarios

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CATALOGUE_PATH = PROJECT_ROOT / "data" / "catalogue_current.json"
INTERVENTIONS_PATH = PROJECT_ROOT / "data" / "interventions.json"
EVIDENCE_PATH = PROJECT_ROOT / "data" / "evidence_register.json"
SOURCE_PROVENANCE_PATH = PROJECT_ROOT / "data" / "source_provenance_current.json"
SOURCE_IDENTITY_MAP_PATH = PROJECT_ROOT / "data" / "source_identity_map.json"
DEFAULT_INTAKE_DIR = PROJECT_ROOT / "data" / "intake" / "uploads"
INTAKE_STORAGE_PATH = Path(os.getenv("HEATADAPT_INTAKE_DIR", str(DEFAULT_INTAKE_DIR)))
MAX_GEOJSON_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_ARTIFACT_UPLOAD_BYTES = 50 * 1024 * 1024
ARTIFACT_INTAKE_PATH = INTAKE_STORAGE_PATH / "artifacts"
ARTIFACT_REVIEW_PATH = INTAKE_STORAGE_PATH / "artifact_reviews"
ARTIFACT_REVIEW_LOCK = threading.Lock()

DEFAULT_BOUNDARY_PATH = (
    PROJECT_ROOT / "data" / "boundaries" / "processed" / "blantyre_wards_2018.geojson"
)
DEFAULT_STUDY_BOUNDARY_PATH = (
    PROJECT_ROOT / "data" / "boundaries" / "processed" / "blantyre_city_2018.geojson"
)

def _resolve_published_dataset_path(local_path: Path, group: str) -> Path:
    """Use a local dataset first, then resolve a published Supabase Storage object."""
    local_path = local_path.expanduser()
    if local_path.is_file():
        return local_path

    bucket = os.getenv("HEATADAPT_STORAGE_BUCKET")
    if not bucket or group not in {
        "boundaries", "integrated", "sentinel2", "worldcover", "osm"
    }:
        return local_path

    project_url = (
        os.getenv("HEATADAPT_SUPABASE_URL")
        or os.getenv("SUPABASE_URL")
        or "https://vkpurosmomfwuegsjfsz.supabase.co"
    ).rstrip("/")
    publishable_key = (
        os.getenv("HEATADAPT_SUPABASE_PUBLISHABLE_KEY")
        or os.getenv("SUPABASE_PUBLISHABLE_KEY")
        or "sb_publishable_RGf6r7Qi3KQmki0VkCjHfA_wA56RYbw"
    )
    parsed = urlparse(project_url)
    if parsed.scheme != "https" or not parsed.netloc or not publishable_key.startswith(
        "sb_publishable_"
    ):
        raise HTTPException(status_code=503, detail="Dataset storage access is not configured")

    headers = {
        "apikey": publishable_key,
        "Authorization": f"Bearer {publishable_key}",
        "Accept": "application/json",
    }
    prefix = f"published/{group}"
    list_request = Request(
        f"{project_url}/storage/v1/object/list/{quote(bucket, safe='')}",
        data=json.dumps(
            {
                "prefix": prefix,
                "limit": 100,
                "offset": 0,
                "sortBy": {"column": "updated_at", "order": "desc"},
            }
        ).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(list_request, timeout=12) as response:
            objects = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise HTTPException(
            status_code=503, detail="Published dataset storage could not be listed"
        ) from error
    except (URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=503, detail="Published dataset storage is temporarily unavailable"
        ) from error

    if not isinstance(objects, list):
        raise HTTPException(status_code=503, detail="Published dataset listing is invalid")
    expected_name = local_path.name
    candidates = [
        item
        for item in objects
        if isinstance(item, dict)
        and isinstance(item.get("name"), str)
        and (
            item["name"] == expected_name
            or item["name"].endswith(f"-{expected_name}")
        )
    ]
    if not candidates:
        return local_path

    object_name = candidates[0]["name"]
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,220}", object_name):
        raise HTTPException(status_code=503, detail="Published dataset object name is invalid")
    digest_prefix = object_name.split("-", 1)[0] if object_name != expected_name else None
    if digest_prefix is not None and not re.fullmatch(r"[0-9a-f]{64}", digest_prefix):
        raise HTTPException(status_code=503, detail="Published dataset checksum name is invalid")
    object_path = f"{prefix}/{object_name}"
    cache_root = Path(
        os.getenv(
            "HEATADAPT_STORAGE_CACHE_DIR",
            str(Path(tempfile.gettempdir()) / "uhi-dataset-cache"),
        )
    )
    cached_path = cache_root / group / expected_name
    marker_path = cached_path.with_name(f".{cached_path.name}.source")
    if (
        cached_path.is_file()
        and cached_path.stat().st_size > 0
        and marker_path.is_file()
        and marker_path.read_text(encoding="utf-8") == object_name
    ):
        return cached_path

    download_url = (
        f"{project_url}/storage/v1/object/authenticated/"
        f"{quote(bucket, safe='')}/{quote(object_path, safe='/')}"
    )
    download_request = Request(download_url, headers=headers, method="GET")
    try:
        with urlopen(download_request, timeout=30) as response:
            payload = response.read()
    except HTTPError as error:
        raise HTTPException(
            status_code=503, detail="Published dataset object could not be downloaded"
        ) from error
    except (URLError, TimeoutError, OSError) as error:
        raise HTTPException(
            status_code=503, detail="Published dataset download is temporarily unavailable"
        ) from error

    if not payload:
        raise HTTPException(status_code=503, detail="Published dataset object is empty")
    if digest_prefix and hashlib.sha256(payload).hexdigest() != digest_prefix:
        raise HTTPException(status_code=422, detail="Published dataset checksum does not match")
    try:
        cached_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = cached_path.with_name(f".{cached_path.name}.tmp")
        temporary_path.write_bytes(payload)
        temporary_path.replace(cached_path)
        marker_path.write_text(object_name, encoding="utf-8")
    except OSError as error:
        raise HTTPException(
            status_code=503, detail="Published dataset cache is not writable"
        ) from error
    return cached_path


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


class DatasetStorageRegisterRequest(BaseModel):
    """Metadata for one private object uploaded through the administrator workspace."""

    model_config = ConfigDict(extra="forbid")

    group: Literal[
        "boundaries", "worldpop", "landsat", "sentinel2",
        "worldcover", "osm", "integrated", "other"
    ]
    filename: str = Field(min_length=1, max_length=180, pattern=r"^[A-Za-z0-9._-]+$")
    object_path: str = Field(min_length=1, max_length=300)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    media_type: str = Field(min_length=1, max_length=120)
    file_size_bytes: int = Field(gt=0, le=45 * 1024 * 1024)

    @model_validator(mode="after")
    def validate_storage_object_path(self) -> DatasetStorageRegisterRequest:
        expected = f"incoming/{self.group}/{self.sha256}-{self.filename}"
        if self.object_path != expected:
            raise ValueError("Object path must match the selected group, checksum and filename")
        return self


class DatasetStoragePublishRequest(BaseModel):
    """A validated move from private intake to the public-read prefix."""

    model_config = ConfigDict(extra="forbid")

    source_path: str = Field(min_length=1, max_length=300)
    destination_path: str = Field(min_length=1, max_length=300)

    @model_validator(mode="after")
    def validate_publish_paths(self) -> DatasetStoragePublishRequest:
        source = self.source_path.split("/")
        destination = self.destination_path.split("/")
        if (
            len(source) != 3
            or len(destination) != 3
            or source[0] != "incoming"
            or destination[0] != "published"
            or source[1] != destination[1]
            or source[2] != destination[2]
            or not re.fullmatch(r"[0-9a-f]{64}-[A-Za-z0-9._-]{1,180}", source[2])
        ):
            raise ValueError("Source and destination must identify the same dataset object")
        return self


class DatasetStorageDeleteRequest(BaseModel):
    """A request to remove one object from private intake."""

    model_config = ConfigDict(extra="forbid")

    object_path: str = Field(min_length=1, max_length=300)

    @field_validator("object_path")
    @classmethod
    def validate_private_intake_path(cls, value: str) -> str:
        parts = value.split("/")
        if (
            len(parts) != 3
            or parts[0] != "incoming"
            or not re.fullmatch(r"[a-z0-9_-]+", parts[1])
            or not re.fullmatch(r"[0-9a-f]{64}-[A-Za-z0-9._-]{1,180}", parts[2])
        ):
            raise ValueError("Only a valid private intake object path is accepted")
        return value


class SourceProvenanceEntry(BaseModel):
    """One explicitly recorded acquisition and review event for a catalogue source."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=1, max_length=120)
    source_version: str | None = Field(default=None, min_length=1, max_length=200)
    acquired_at: datetime | None = None
    source_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    artifact_reference: str | None = Field(default=None, min_length=1, max_length=500)
    validation_status: Literal["not_started", "passed", "failed", "not_applicable"] = "not_started"
    validation_report_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    reviewed_at: datetime | None = None
    reviewer: str | None = Field(default=None, min_length=1, max_length=200)
    review_notes: str | None = Field(default=None, min_length=1, max_length=4000)

    @field_validator(
        "dataset_id",
        "source_version",
        "artifact_reference",
        "reviewer",
        "review_notes",
        mode="before",
    )
    @classmethod
    def reject_blank_provenance_text(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            raise ValueError("Provenance text fields must not be blank")
        return value

    @model_validator(mode="after")
    def validate_provenance_event(self) -> SourceProvenanceEntry:
        for field_name in ("acquired_at", "reviewed_at"):
            value = getattr(self, field_name)
            if value is not None and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError(f"{field_name} must include a timezone")
        if self.artifact_reference:
            path = Path(self.artifact_reference)
            if path.is_absolute() or ".." in path.parts or not self.artifact_reference.strip():
                raise ValueError(
                    "artifact_reference must be a safe relative repository or storage reference"
                )
        if self.validation_status == "passed" and not self.validation_report_sha256:
            raise ValueError("A passed validation requires a validation report SHA-256")
        if self.reviewed_at and not self.reviewer:
            raise ValueError("A review timestamp requires a reviewer")
        if self.reviewer and not self.reviewed_at:
            raise ValueError("A reviewer requires a review timestamp")
        return self


class SourceProvenanceRecord(BaseModel):
    """One product-level acquisition, discovery candidate or explicit review event."""

    provenance_dataset_id: str
    catalogue_source_id: str
    relationship: str
    record_status: str
    provider: str | None
    licence: str | None
    source_url: str | None
    source_version: str | None
    acquired_at: str | None
    retrieved_at: str | None
    recorded_sha256: str | None
    checksum_scope: str | None
    artifact_references: list[str]
    notes: str | None
    record_details: dict[str, Any]


class SourceProvenanceItem(BaseModel):
    dataset_id: str
    title: str
    catalogue_status: Status
    provenance_status: Literal["not_recorded", "partial", "complete"]
    source_version: str | None
    acquired_at: datetime | None
    source_sha256: str | None
    artifact_reference: str | None
    validation_status: Literal["not_started", "passed", "failed", "not_applicable"]
    validation_report_sha256: str | None
    reviewed_at: datetime | None
    reviewer: str | None
    review_notes: str | None
    missing_fields: list[str]
    source_record_count: int
    source_record_ids: list[str]


class SourceProvenanceResponse(BaseModel):
    schema_version: Literal["1.0.0"]
    status: Literal["source_provenance_register"]
    notice: str
    total_sources: int
    recorded_sources: int
    complete_sources: int
    unrecognized_record_count: int
    source_record_count: int
    source_records: list[SourceProvenanceRecord]
    items: list[SourceProvenanceItem]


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


class FeasibilityAssessmentRequest(BaseModel):
    """One site-specific assessment with explicit evidence and cost assumptions."""

    manifest: dict[str, Any]


class PortfolioOptimisationRequest(BaseModel):
    """Budget, constraints and reviewed candidate assumptions for portfolio screening."""

    manifest: dict[str, Any]


class PortfolioStressTestRequest(BaseModel):
    """Base portfolio request and declared stress scenarios."""

    manifest: dict[str, Any]


class InterventionMonitoringRequest(BaseModel):
    """Monitoring plan and observations supplied for validation and summary."""

    manifest: dict[str, Any]


class MonitoringImportCancellationRequest(BaseModel):
    reviewer: str = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=1, max_length=4000)


class MonitoringImportCommitRequest(BaseModel):
    """Selected CSV rows and optimistic version precondition."""

    selected_row_numbers: list[int] = Field(min_length=1, max_length=1000)
    expected_version: int = Field(ge=1)
    reviewer: str = Field(min_length=1, max_length=200)
    approval_note: str = Field(min_length=1, max_length=2000)


class MonitoringAlertReviewRequest(BaseModel):
    """Reviewer disposition for a currently active monitoring alert."""

    alert_id: str = Field(min_length=1, max_length=500)
    plan_id: str = Field(min_length=1, max_length=200)
    indicator_id: str = Field(min_length=1, max_length=200)
    disposition: Literal["reviewed", "action_required", "not_applicable"]
    reviewer: str = Field(min_length=1, max_length=200)
    notes: str = Field(min_length=1, max_length=4000)


class MonitoringRecordUpdateRequest(BaseModel):
    """Monitoring manifest replacement with optimistic concurrency control."""

    manifest: dict[str, Any]
    expected_version: int = Field(ge=1)


class ObservationEvidenceChecklist(BaseModel):
    """Reviewer attestations about the source material inspected."""

    model_config = ConfigDict(extra="forbid")

    source_material_examined: StrictBool
    site_and_date_match: StrictBool
    indicator_and_unit_match: StrictBool
    method_matches_indicator: StrictBool
    transcription_reconciled: StrictBool


class MonitoringObservationReviewRequest(BaseModel):
    """Reviewer decision for one saved observation."""

    action: Literal["accept", "reject", "correct"]
    review_checklist: ObservationEvidenceChecklist | None = None
    reviewer: str = Field(min_length=1, max_length=200)
    notes: str = Field(min_length=1, max_length=4000)
    expected_version: int = Field(ge=1)
    corrected_value: float | None = None
    corrected_source_reference: str | None = Field(default=None, max_length=1000)
    corrected_method: str | None = Field(default=None, max_length=2000)
    reviewed_attachment_ids: list[str] = Field(default_factory=list, max_length=10)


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


class UnifiedQualityCheckInput(BaseModel):
    """One reviewed, operator-supplied quality attestation."""

    check_id: str = Field(min_length=1, max_length=120)
    category: Literal[
        "boundary",
        "raster_compatibility",
        "provenance",
        "temporal",
        "units",
        "coverage",
        "analytical_fitness",
    ]
    status: Literal["passed", "review_required", "hold", "not_assessed"]
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    summary: str = Field(min_length=1, max_length=2000)
    limitations: list[str] = Field(default_factory=list, max_length=50)
    reviewed_by: str | None = Field(default=None, max_length=200)
    reviewed_at: str | None = Field(default=None, max_length=10)


class UnifiedQualityAssessmentRequest(BaseModel):
    """Seven-category assessment manifest submitted for conservative compilation."""

    checks: list[UnifiedQualityCheckInput] = Field(max_length=7)


def _supabase_identity_from_authorization(
    authorization: str | None, *, required: bool = True
) -> dict[str, Any] | None:
    """Verify a Supabase access token against the project's Auth user endpoint."""
    if not authorization:
        if getattr(app.state, "test_auth_bypass", False):
            return {
                "subject": "00000000-0000-4000-8000-000000000000",
                "email": "legacy-test@example.org",
                "roles": ["platform_admin", "artifact_reviewer", "artifact_approver"],
                "mfa": {"verified": True},
            }
        if required:
            raise HTTPException(
                status_code=401, detail="Sign in with the project Supabase account first"
            )
        return None
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Use a Supabase Bearer access token")
    access_token = authorization[7:].strip()
    if not access_token or len(access_token) > 8192:
        raise HTTPException(status_code=401, detail="Supabase access token is malformed")

    project_url = os.getenv(
        "HEATADAPT_SUPABASE_URL", "https://vkpurosmomfwuegsjfsz.supabase.co"
    ).rstrip("/")
    publishable_key = os.getenv(
        "HEATADAPT_SUPABASE_PUBLISHABLE_KEY",
        "sb_publishable_RGf6r7Qi3KQmki0VkCjHfA_wA56RYbw",
    )
    parsed = urlparse(project_url)
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or not publishable_key.startswith("sb_publishable_")
    ):
        raise HTTPException(status_code=503, detail="Supabase Auth verification is not configured")

    request = Request(
        f"{project_url}/auth/v1/user",
        headers={
            "apikey": publishable_key,
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urlopen(request, timeout=8) as response:
            user = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        if error.code in {400, 401, 403}:
            raise HTTPException(
                status_code=401, detail="Supabase session is invalid, expired or revoked"
            ) from error
        raise HTTPException(
            status_code=503, detail="Supabase Auth could not verify the session"
        ) from error
    except (URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=503, detail="Supabase Auth verification is temporarily unavailable"
        ) from error

    if not isinstance(user, dict) or user.get("is_anonymous") is True:
        raise HTTPException(status_code=401, detail="A registered Supabase account is required")
    subject = user.get("id")
    try:
        uuid.UUID(subject)
    except (ValueError, TypeError, AttributeError) as error:
        raise HTTPException(
            status_code=401, detail="Supabase returned an invalid account identity"
        ) from error

    banned_until = user.get("banned_until")
    if banned_until is not None:
        if not isinstance(banned_until, str) or not banned_until.strip():
            raise HTTPException(status_code=401, detail="Supabase account status is invalid")
        try:
            ban_expiry = datetime.fromisoformat(banned_until.replace("Z", "+00:00"))
            if ban_expiry.tzinfo is None or ban_expiry.utcoffset() is None:
                raise ValueError("Supabase ban expiry must be timezone-aware")
            if ban_expiry > datetime.now(UTC):
                raise HTTPException(status_code=401, detail="This Supabase account is suspended")
        except ValueError as error:
            raise HTTPException(
                status_code=401, detail="Supabase account status is invalid"
            ) from error

    app_metadata = user.get("app_metadata")
    app_metadata = app_metadata if isinstance(app_metadata, dict) else {}
    configured_roles = app_metadata.get("heatadapt_roles", [])
    allowed_roles = {"artifact_reviewer", "artifact_approver", "platform_admin"}
    if not isinstance(configured_roles, list) or any(
        not isinstance(role, str) or role not in allowed_roles for role in configured_roles
    ):
        raise HTTPException(status_code=403, detail="Supabase reviewer role metadata is invalid")
    if (set(configured_roles) & allowed_roles) or app_metadata.get(
        "heatadapt_account_suspended"
    ) is True:
        try:
            account_state = get_account_state(str(subject))
        except AdminGovernanceUnavailable as error:
            raise HTTPException(
                status_code=503, detail="Administrator account state could not be verified"
            ) from error
        if account_state.get("status") == "suspended":
            raise HTTPException(status_code=403, detail="This administrator account is suspended")
    return {
        "subject": str(subject),
        "email": user.get("email"),
        "email_confirmed_at": user.get("email_confirmed_at"),
        "app_metadata": app_metadata,
        "roles": sorted(set(configured_roles)),
    }


class AdministratorInvitationCreateRequest(BaseModel):
    """Invitation request restricted to non-privileged artifact roles."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=5, max_length=320)
    roles: list[Literal["artifact_reviewer", "artifact_approver"]] = Field(
        min_length=1, max_length=2
    )
    expires_in_hours: int = Field(default=72, ge=1, le=168)

    @field_validator("email")
    @classmethod
    def validate_email_address(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
            raise ValueError("A valid email address is required")
        return normalized

    @field_validator("roles")
    @classmethod
    def validate_unique_roles(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("Invitation roles must be unique")
        return value


class AdministratorSuccessionCreateRequest(BaseModel):
    """Create a platform administrator succession proposal."""

    model_config = ConfigDict(extra="forbid")

    outgoing_user_id: uuid.UUID
    incoming_user_id: uuid.UUID
    reason: str = Field(min_length=10, max_length=2000)
    expires_in_hours: int = Field(default=72, ge=1, le=168)


class AdministratorSuccessionApproveRequest(BaseModel):
    """Record one independent approval against a versioned proposal."""

    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)


class AdministratorSuccessionDecisionRequest(BaseModel):
    """Reject or cancel a succession proposal."""

    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=10, max_length=2000)


class AdministratorSuccessionCompleteRequest(BaseModel):
    """Execute a fully approved succession proposal."""

    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)


class AdministratorRecoveryInitiateRequest(BaseModel):
    """Platform-admin initiated recovery for an existing privileged account."""

    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    reason: str = Field(min_length=10, max_length=2000)


class AdministratorRecoveryVerifyRequest(BaseModel):
    """One-time email proof submitted by the account holder."""

    model_config = ConfigDict(extra="forbid")

    recovery_token: str = Field(min_length=32, max_length=512)
    email: str = Field(min_length=5, max_length=320)


class AdministratorRecoveryCompleteRequest(BaseModel):
    """Verified recovery token and replacement password."""

    model_config = ConfigDict(extra="forbid")

    recovery_token: str = Field(min_length=32, max_length=512)
    email: str = Field(min_length=5, max_length=320)
    new_password: str = Field(min_length=12, max_length=256)


class AdministratorRecoveryRevokeRequest(BaseModel):
    """Reasoned cancellation of an outstanding recovery request."""

    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=10, max_length=2000)


class AdministratorAccountStateRequest(BaseModel):
    """Reasoned account suspension or reinstatement with optimistic versioning."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=10, max_length=2000)
    expected_version: int = Field(ge=0)


class AdministratorInvitationRevokeRequest(BaseModel):
    """Reason required to revoke an outstanding invitation."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=10, max_length=2000)


class AdministratorInvitationResendRequest(BaseModel):
    """Expiry window for issuing a replacement invitation token."""

    model_config = ConfigDict(extra="forbid")

    expires_in_hours: int = Field(default=72, ge=1, le=168)


class AdministratorInvitationAcceptRequest(BaseModel):
    """One-time invitation token submitted by an authenticated account."""

    model_config = ConfigDict(extra="forbid")

    invitation_token: str = Field(min_length=32, max_length=512)


class ReviewerRoleAssignmentRequest(BaseModel):
    """Administrative assignment or revocation of artifact-review roles."""

    model_config = ConfigDict(extra="forbid")

    roles: list[Literal["artifact_reviewer", "artifact_approver"]] = Field(max_length=2)

    @field_validator("roles")
    @classmethod
    def validate_roles(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("Reviewer roles must be unique")
        return value


class ArtifactReviewRequest(BaseModel):
    """Role-authorized decision on one immutable raster comparison snapshot."""

    model_config = ConfigDict(extra="forbid")

    disposition: Literal[
        "approve_screening_evidence", "reject_screening_evidence", "request_revision"
    ]
    reason: str = Field(min_length=10, max_length=4000)
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_version: int = Field(ge=0)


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


class GeoJSONIntakeListItem(BaseModel):
    """Persisted upload manifest and current stored-byte integrity result."""

    dataset_id: str
    original_filename: str
    stored_filename: str
    file_size_bytes: int
    sha256: str
    source_version: str = "not_recorded"
    source_name: str
    source_url: str
    licence: str
    intended_use: str
    inspected_at_utc: str
    intake_status: Literal["uploaded_pending_review"]
    catalogue_promoted: Literal[False]
    integrity_status: Literal["stored_bytes_match", "stored_file_missing", "stored_bytes_mismatch"]


class GeoJSONIntakeListResponse(BaseModel):
    count: int
    records: list[GeoJSONIntakeListItem]
    notice: str


class GeoJSONIntakeResponse(BaseModel):
    """File-aware upload result. Upload never confers source authority or analytical approval."""

    intake_status: Literal["uploaded_pending_review"]
    decision_gate: Literal["hold", "review_required"]
    dataset_id: str
    original_filename: str
    stored_filename: str
    file_size_bytes: int
    sha256: str
    source_version: str
    feature_count: int
    geometry_types: list[str]
    bounds_wgs84: tuple[float, float, float, float]
    unique_id_count: int
    missing_id_count: int
    missing_name_count: int
    duplicate_ids: list[str]
    id_field: str
    name_field: str
    source_name: str
    source_url: str
    licence: str
    intended_use: str
    inspected_at_utc: str
    stored_bytes_verified: Literal[True] = True
    authority_confirmed: Literal[False] = False
    catalogue_promoted: Literal[False] = False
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


class AnalyticalScreeningResponse(BaseModel):
    """Published descriptive spatial indicators with traceable source hashes."""

    record_type: Literal["planning_area_analytical_screening_dataset"]
    geographic_unit: Literal["planning_area"]
    ward_equivalence_confirmed: Literal[False]
    schema_version: str
    overall_status: Literal["ready_for_review", "review_required", "hold"]
    area_count: int = Field(ge=0)
    area_id_field: str = Field(min_length=1, max_length=100)
    grid: dict[str, Any]
    provenance: dict[str, str]
    records: list[dict[str, Any]]
    readiness_assessment: dict[str, Any] | None = None
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_screening_records(self) -> AnalyticalScreeningResponse:
        if len(self.records) != self.area_count:
            raise ValueError("Area count does not match screening record count")
        identifiers = [record.get(self.area_id_field) for record in self.records]
        if any(not isinstance(value, str) or not value for value in identifiers):
            raise ValueError("Every screening record must contain a non-empty area identifier")
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Screening area identifiers must be unique")
        for key in (
            "grid_sha256",
            "boundary_sha256",
            "population_sha256",
            "population_sidecar_sha256",
            "lst_sha256",
            "lst_sidecar_sha256",
            "lst_coverage_sha256",
        ):
            digest = self.provenance.get(key)
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError(f"Screening provenance is missing a valid {key}")
        return self


def load_sentinel3_screening_artifact() -> dict[str, Any] | None:
    """Load the separately published Sentinel-3 evidence artifact when valid."""
    path = PROJECT_ROOT / "web" / "public" / "data" / "sentinel3_slstr_lst_2025_planning_areas.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or payload.get("record_type") != "sentinel3_slstr_lst_planning_area_screening" or payload.get("status") != "review_required" or payload.get("observation_count") != 11 or payload.get("planning_areas_with_observations") != 26 or not isinstance(payload.get("planning_area_summary"), list) or len(payload["planning_area_summary"]) != 26:
        return None
    return payload


def get_catalogue() -> list[DatasetResponse]:
    """Load registered sources and include validated, separately published evidence."""
    records = load_catalogue(CATALOGUE_PATH)
    response = [DatasetResponse(**asdict(record)) for record in records]
    if load_sentinel3_screening_artifact() is not None:
        response.append(DatasetResponse(
            dataset_id="sentinel3-slstr-lst",
            title="Copernicus Sentinel-3 SLSTR Level-2 Land Surface Temperature",
            provider="European Union Copernicus Programme / European Space Agency",
            source_url="https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-3-slstr-lst-l2-netcdf",
            licence="Copernicus Sentinel data access policy; verify product attribution requirements before external redistribution.",
            spatial_resolution="Approximately 1 km nominal SLSTR LST grid",
            temporal_coverage="11 daytime scenes acquired 1 September to 29 October 2025",
            intended_use="Coarse morning land-surface-temperature context across Blantyre planning areas, separate from the held Landsat analysis.",
            limitations="Morning snapshots are not daily maximum heat or near-surface air temperature. The 1 km grid is too coarse for 30 m neighbourhood interpretation. Planning-area summaries require independent review and are not personal exposure or clinical risk.",
            status="assessed",
        ))
    return response


def get_source_provenance() -> SourceProvenanceResponse:
    """Join product-level provenance records to catalogue families without losing identity."""
    try:
        payload = json.loads(SOURCE_PROVENANCE_PATH.read_text(encoding="utf-8"))
        identity_map = json.loads(SOURCE_IDENTITY_MAP_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=503, detail="Source provenance or identity map is unavailable"
        ) from error
    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=503, detail="Source provenance or identity map cannot be read"
        ) from error
    if (
        not isinstance(payload, dict)
        or payload.get("schema_version") != "1.0.0"
        or not isinstance(payload.get("records"), list)
        or not isinstance(identity_map, dict)
        or identity_map.get("schema_version") != "1.0.0"
        or not isinstance(identity_map.get("provenance_records"), list)
    ):
        raise HTTPException(
            status_code=422, detail="Source provenance or identity map envelope is invalid"
        )

    catalogue = get_catalogue()
    catalogue_by_id = {record.dataset_id: record for record in catalogue}
    raw_by_id: dict[str, dict[str, Any]] = {}
    for raw in payload["records"]:
        if not isinstance(raw, dict):
            raise HTTPException(status_code=422, detail="Source provenance record must be an object")
        record_id = raw.get("dataset_id")
        if not isinstance(record_id, str) or not record_id.strip():
            raise HTTPException(status_code=422, detail="Source provenance record requires a dataset ID")
        if record_id in raw_by_id:
            raise HTTPException(status_code=422, detail="Source provenance contains duplicate dataset IDs")
        raw_by_id[record_id] = raw

    mapping_by_id = {
        item.get("provenance_dataset_id"): item
        for item in identity_map["provenance_records"]
        if isinstance(item, dict) and isinstance(item.get("provenance_dataset_id"), str)
    }
    source_records: list[SourceProvenanceRecord] = []
    grouped: dict[str, list[SourceProvenanceRecord]] = {}
    explicit_events: dict[str, SourceProvenanceEntry] = {}
    unrecognized_record_count = 0

    for record_id, raw in raw_by_id.items():
        mapping = mapping_by_id.get(record_id)
        if mapping is None:
            if record_id not in catalogue_by_id:
                raise HTTPException(
                    status_code=422,
                    detail=f"Source provenance record has no canonical identity mapping: {record_id}",
                )
            try:
                event = SourceProvenanceEntry.model_validate(raw)
            except Exception as error:
                raise HTTPException(
                    status_code=422,
                    detail=f"Unmapped provenance record {record_id} is not a valid catalogue review event: {error}",
                ) from error
            explicit_events[record_id] = event
            source_record = SourceProvenanceRecord(
                provenance_dataset_id=record_id,
                catalogue_source_id=record_id,
                relationship="explicit_catalogue_review_event",
                record_status="review_event",
                provider=None,
                licence=None,
                source_url=None,
                source_version=event.source_version,
                acquired_at=event.acquired_at.isoformat() if event.acquired_at else None,
                retrieved_at=None,
                recorded_sha256=event.source_sha256,
                checksum_scope="source_file" if event.source_sha256 else None,
                artifact_references=[event.artifact_reference] if event.artifact_reference else [],
                notes=event.review_notes,
                record_details=raw,
            )
        else:
            catalogue_source_id = mapping.get("catalogue_source_id")
            if catalogue_source_id not in catalogue_by_id:
                raise HTTPException(
                    status_code=422,
                    detail=f"Identity map references unknown catalogue source: {catalogue_source_id}",
                )
            recorded_sha = (
                raw.get("file_sha256")
                or raw.get("source_file_sha256")
                or raw.get("clipped_raster_sha256")
            )
            checksum_scope = (
                "derived_clipped_raster" if raw.get("clipped_raster_sha256")
                else "source_file" if raw.get("file_sha256") or raw.get("source_file_sha256")
                else "downloaded_asset_set" if raw.get("downloaded_asset_checksums")
                else None
            )
            artifact_references: list[str] = []
            for field_name in ("summary_artifact", "processed_summary_artifact", "processed_summary_artifacts", "area_summary_artifacts"):
                value = raw.get(field_name)
                if isinstance(value, str):
                    artifact_references.append(value)
                elif isinstance(value, list):
                    artifact_references.extend(item for item in value if isinstance(item, str))
            source_record = SourceProvenanceRecord(
                provenance_dataset_id=record_id,
                catalogue_source_id=catalogue_source_id,
                relationship=str(mapping.get("relationship", "unspecified")),
                record_status=(
                    "candidate_only"
                    if mapping.get("relationship") == "catalogue_candidate_discovery"
                    else "acquisition_or_processing_record"
                ),
                provider=raw.get("provider") if isinstance(raw.get("provider"), str) else None,
                licence=raw.get("licence") if isinstance(raw.get("licence"), str) else None,
                source_url=(
                    raw.get("source_catalogue_url")
                    if isinstance(raw.get("source_catalogue_url"), str)
                    else raw.get("metadata_url") if isinstance(raw.get("metadata_url"), str)
                    else None
                ),
                source_version=next(
                    (raw[key] for key in ("version", "release", "product_version", "processing_baseline")
                     if isinstance(raw.get(key), str)),
                    None,
                ),
                acquired_at=raw.get("acquired_at") if isinstance(raw.get("acquired_at"), str) else None,
                retrieved_at=next(
                    (raw[key] for key in ("retrieved_at_utc", "discovery_retrieved_date")
                     if isinstance(raw.get(key), str)),
                    None,
                ),
                recorded_sha256=recorded_sha if isinstance(recorded_sha, str) else None,
                checksum_scope=checksum_scope,
                artifact_references=artifact_references,
                notes=raw.get("notes") if isinstance(raw.get("notes"), str) else None,
                record_details=raw,
            )
        source_records.append(source_record)
        grouped.setdefault(source_record.catalogue_source_id, []).append(source_record)

    artifact = load_sentinel3_screening_artifact()
    if artifact is not None and "sentinel3-slstr-lst" in catalogue_by_id and "sentinel3-slstr-lst" not in grouped:
        observations = artifact.get("observations", [])
        acquired_at_values = [
            item.get("acquired_at")
            for item in observations
            if isinstance(item, dict) and isinstance(item.get("acquired_at"), str)
        ] if isinstance(observations, list) else []
        sentinel3_record = SourceProvenanceRecord(
            provenance_dataset_id="sentinel3-slstr-lst",
            catalogue_source_id="sentinel3-slstr-lst",
            relationship="dynamic_screening_artifact",
            record_status="acquisition_or_processing_record",
            provider="European Union Copernicus Programme / European Space Agency",
            licence="Copernicus Sentinel data access policy; verify product attribution requirements before external redistribution.",
            source_url="https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-3-slstr-lst-l2-netcdf",
            source_version=str(artifact.get("processing_baseline", "SL__LST.004.08.00")),
            acquired_at=max(acquired_at_values, default=None),
            retrieved_at=None,
            recorded_sha256=None,
            checksum_scope=None,
            artifact_references=["web/public/data/sentinel3_slstr_lst_2025_planning_areas.json"],
            notes="Eleven daytime scenes were screened. Per-scene asset SHA-256 values are embedded in the published artifact. Independent scientific and spatial review is pending.",
            record_details={
                "record_type": artifact.get("record_type"),
                "status": artifact.get("status"),
                "observation_count": artifact.get("observation_count"),
                "planning_areas_with_observations": artifact.get("planning_areas_with_observations"),
                "processing_baseline": artifact.get("processing_baseline"),
            },
        )
        source_records.append(sentinel3_record)
        grouped.setdefault("sentinel3-slstr-lst", []).append(sentinel3_record)

    required = (
        "source_version", "acquired_at", "source_sha256", "artifact_reference",
        "validation_status", "reviewed_at", "reviewer", "review_notes",
    )
    items: list[SourceProvenanceItem] = []
    for record in catalogue:
        related = grouped.get(record.dataset_id, [])
        event = explicit_events.get(record.dataset_id)
        if event:
            values = event.model_dump()
        elif len(related) == 1:
            product_record = related[0]
            values = {
                "source_version": product_record.source_version,
                "acquired_at": product_record.acquired_at,
                "source_sha256": (
                    product_record.recorded_sha256
                    if product_record.checksum_scope == "source_file"
                    else None
                ),
                "artifact_reference": (
                    product_record.artifact_references[0]
                    if product_record.artifact_references
                    else None
                ),
                "validation_status": "not_started",
                "validation_report_sha256": None,
                "reviewed_at": None,
                "reviewer": None,
                "review_notes": product_record.notes,
            }
        else:
            values = {}
        missing = [
            field_name for field_name in required
            if values.get(field_name) is None
            or (field_name == "validation_status" and values.get(field_name) == "not_started")
        ]
        complete = bool(event) and not missing and values.get("validation_status") in {"passed", "not_applicable"}
        items.append(
            SourceProvenanceItem(
                dataset_id=record.dataset_id,
                title=record.title,
                catalogue_status=record.status,
                provenance_status="complete" if complete else ("partial" if related else "not_recorded"),
                source_version=(
                    values.get("source_version")
                    or (related[0].source_version if len(related) == 1 else None)
                ),
                acquired_at=(
                    values.get("acquired_at")
                    or (
                        datetime.fromisoformat(related[0].acquired_at.replace("Z", "+00:00"))
                        if len(related) == 1 and related[0].acquired_at
                        else None
                    )
                ),
                source_sha256=(
                    values.get("source_sha256")
                    or (
                        related[0].recorded_sha256
                        if len(related) == 1 and related[0].checksum_scope == "source_file"
                        else None
                    )
                ),
                artifact_reference=(
                    values.get("artifact_reference")
                    or (
                        related[0].artifact_references[0]
                        if len(related) == 1 and related[0].artifact_references
                        else None
                    )
                ),
                validation_status=values.get("validation_status", "not_started"),
                validation_report_sha256=values.get("validation_report_sha256"),
                reviewed_at=values.get("reviewed_at"),
                reviewer=values.get("reviewer"),
                review_notes=values.get("review_notes") or (
                    related[0].notes if len(related) == 1 else None
                ),
                missing_fields=missing,
                source_record_count=len(related),
                source_record_ids=[item.provenance_dataset_id for item in related],
            )
        )

    return SourceProvenanceResponse(
        schema_version="1.0.0",
        status="source_provenance_register",
        notice=(
            "Catalogue source families are joined to product-level acquisition and discovery records "
            "through the explicit source identity map. Product records remain separate when several "
            "belong to one source family. Candidate discovery is not proof of binary acquisition. "
            "A source family is complete only when a separate review event records all required "
            "fields and reviewer history. Stored analytical artifacts are reconciled separately."
        ),
        total_sources=len(items),
        recorded_sources=sum(item.provenance_status != "not_recorded" for item in items),
        complete_sources=sum(item.provenance_status == "complete" for item in items),
        unrecognized_record_count=unrecognized_record_count,
        source_record_count=len(source_records),
        source_records=source_records,
        items=items,
    )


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
    """Resolve the provisional planning-area polygons used by area-level analyses."""
    configured = os.getenv("HEATADAPT_BOUNDARY_GEOJSON") or os.getenv(
        "HEATADAPT_PLANNING_AREAS_GEOJSON"
    )
    return _resolve_published_dataset_path(
        Path(configured).expanduser() if configured else DEFAULT_BOUNDARY_PATH,
        "boundaries",
    )


def get_planning_areas_path() -> Path:
    """Resolve the polygon set used for zonal statistics."""
    configured = os.getenv("HEATADAPT_PLANNING_AREAS_GEOJSON") or os.getenv(
        "HEATADAPT_BOUNDARY_GEOJSON"
    )
    return _resolve_published_dataset_path(
        Path(configured).expanduser() if configured else DEFAULT_BOUNDARY_PATH,
        "boundaries",
    )


def get_study_boundary_path() -> Path:
    """Resolve the dissolved city outline used to clip source datasets."""
    configured = os.getenv("HEATADAPT_STUDY_BOUNDARY_GEOJSON")
    return _resolve_published_dataset_path(
        Path(configured).expanduser() if configured else DEFAULT_STUDY_BOUNDARY_PATH,
        "boundaries",
    )


def get_analytical_screening_path() -> Path:
    """Resolve the published analytical-screening report path."""
    configured = os.getenv("HEATADAPT_ANALYTICAL_SCREENING_PATH")
    return _resolve_published_dataset_path(
        Path(configured).expanduser()
        if configured
        else PROJECT_ROOT / "data" / "processed" / "planning_area_analytical_screening.json",
        "integrated",
    )


def get_integrated_dataset_path() -> Path:
    """Resolve the canonical 26-area integrated dataset JSON."""
    configured = os.getenv("HEATADAPT_INTEGRATED_DATASET_PATH")
    return _resolve_published_dataset_path(
        Path(configured).expanduser()
        if configured
        else PROJECT_ROOT / "data" / "processed" / "blantyre_26_area_integrated_dataset.json",
        "integrated",
    )


def get_indicator_profile_path() -> Path:
    configured = os.getenv("HEATADAPT_INDICATOR_PROFILE_PATH")
    return _resolve_published_dataset_path(
        Path(configured).expanduser()
        if configured
        else PROJECT_ROOT / "data" / "processed" / "indicators" / "indicator_profile.json",
        "integrated",
    )


def get_indicator_review_path() -> Path:
    configured = os.getenv("HEATADAPT_INDICATOR_REVIEW_PATH")
    return _resolve_published_dataset_path(
        Path(configured).expanduser()
        if configured
        else PROJECT_ROOT / "data" / "processed" / "indicators" / "indicator_review_report.json",
        "integrated",
    )


def get_indicator_readiness_path() -> Path:
    configured = os.getenv("HEATADAPT_INDICATOR_READINESS_PATH")
    return _resolve_published_dataset_path(
        Path(configured).expanduser()
        if configured
        else PROJECT_ROOT / "data" / "processed" / "indicators" / "analytical_readiness.json",
        "integrated",
    )


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def get_analytical_screening() -> AnalyticalScreeningResponse:
    """Return a compiled report only when its boundary matches the active boundary."""
    report_path = get_analytical_screening_path()
    boundary_path = get_boundary_path()
    if not report_path.is_file():
        raise HTTPException(
            status_code=503,
            detail="No compiled analytical screening report is published",
        )
    if not boundary_path.is_file():
        raise HTTPException(
            status_code=503,
            detail="The configured boundary required to verify screening provenance is unavailable",
        )
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        report = AnalyticalScreeningResponse.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        raise HTTPException(
            status_code=422,
            detail="The published analytical screening report failed validation",
        ) from error
    if report.provenance["boundary_sha256"] != _file_sha256(boundary_path):
        raise HTTPException(
            status_code=409,
            detail="Published screening report uses a different boundary version",
        )
    return report


def get_integrated_dataset() -> dict[str, Any]:
    """Return the canonical 26-area integrated analytical dataset."""
    path = get_integrated_dataset_path()
    boundary_path = get_boundary_path()
    if not path.is_file():
        raise HTTPException(
            status_code=503,
            detail="No canonical integrated planning-area dataset is published",
        )
    if not boundary_path.is_file():
        raise HTTPException(
            status_code=503,
            detail="Active boundary unavailable for integrated dataset validation",
        )
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=422,
            detail="Integrated planning-area dataset failed JSON validation",
        ) from error
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Integrated dataset must be a JSON object")
    if payload.get("record_type") != "blantyre_planning_area_integrated_dataset":
        raise HTTPException(status_code=422, detail="Unsupported integrated dataset record type")
    if payload.get("area_id_field") != "ID_" or payload.get("area_count") != 26:
        raise HTTPException(
            status_code=422, detail="Integrated dataset must contain 26 ID_ records"
        )
    records = payload.get("records")
    if not isinstance(records, list) or len(records) != 26:
        raise HTTPException(status_code=422, detail="Integrated dataset record count is invalid")
    identifiers = [row.get("ID_") for row in records if isinstance(row, dict)]
    if (
        any(not isinstance(identifier, str) or not identifier.strip() for identifier in identifiers)
        or len(identifiers) != 26
        or len(set(identifiers)) != 26
    ):
        raise HTTPException(
            status_code=422, detail="Integrated dataset IDs are missing or duplicated"
        )
    if payload.get("overall_status") != "review_required":
        raise HTTPException(
            status_code=422, detail="Integrated dataset has an unsupported overall status"
        )

    for row in records:
        if not isinstance(row, dict):
            raise HTTPException(
                status_code=422, detail="Integrated dataset contains an invalid record"
            )
        for key, value in row.items():
            if isinstance(value, bool):
                continue
            if isinstance(value, (int, float)) and (not math.isfinite(value)):
                raise HTTPException(
                    status_code=422,
                    detail=f"Integrated dataset contains a non-finite numeric value: {key}",
                )
            if isinstance(value, dict):
                for nested_key, nested_value in value.items():
                    if isinstance(nested_value, (int, float)) and not math.isfinite(nested_value):
                        raise HTTPException(
                            status_code=422,
                            detail=(
                                "Integrated dataset contains a non-finite nested "
                                f"numeric value: {key}.{nested_key}"
                            ),
                        )

    csv_path = path.with_suffix(".csv")
    if csv_path.is_file():
        try:
            with csv_path.open(newline="", encoding="utf-8") as stream:
                csv_rows = list(csv.DictReader(stream))
        except (OSError, csv.Error) as error:
            raise HTTPException(
                status_code=422,
                detail="Integrated dataset CSV failed validation",
            ) from error
        csv_ids = [row.get("ID_") for row in csv_rows]
        if (
            len(csv_rows) != 26
            or len(csv_ids) != len(set(csv_ids))
            or set(csv_ids) != set(identifiers)
        ):
            raise HTTPException(
                status_code=422,
                detail="Integrated JSON and CSV planning-area IDs do not reconcile",
            )

    public_sources: dict[str, Any] = {}
    sources = payload.get("sources")
    if isinstance(sources, dict):
        for name, source in sources.items():
            if not isinstance(source, dict):
                continue
            source_path = source.get("path")
            source_sha256 = source.get("sha256")
            if (
                isinstance(source_path, str)
                and source_path
                and isinstance(source_sha256, str)
                and re.fullmatch(r"[a-f0-9]{64}", source_sha256)
            ):
                resolved_source = PROJECT_ROOT / source_path
                if not resolved_source.is_file():
                    raise HTTPException(
                        status_code=503,
                        detail=f"Integrated source file is unavailable: {name}",
                    )
                if _file_sha256(resolved_source) != source_sha256:
                    raise HTTPException(
                        status_code=409,
                        detail=f"Integrated source checksum mismatch: {name}",
                    )
            public_sources[str(name)] = {
                "sha256": source.get("sha256"),
                "metadata": source.get("metadata"),
            }
    response = dict(payload)
    response["sources"] = public_sources
    return response


def get_integrated_planning_area(area_id: str) -> dict[str, Any]:
    """Return one integrated planning-area record with an exact ID match."""
    report = get_integrated_dataset()
    clean_id = area_id.strip()
    if not clean_id:
        raise HTTPException(status_code=422, detail="Planning-area ID must not be blank")
    matches = [
        row for row in report["records"] if isinstance(row, dict) and row.get("ID_") == clean_id
    ]
    if len(matches) != 1:
        raise HTTPException(status_code=404, detail="Planning area not found")
    return {
        "record_type": "blantyre_integrated_planning_area_detail",
        "schema_version": "1.0",
        "area_id": clean_id,
        "record": matches[0],
        "overall_status": report["overall_status"],
        "limitations": report["limitations"],
        "sources": report["sources"],
    }


def get_indicator_profile() -> dict[str, Any]:
    """Return the published indicator profile and preserve its checksum-bound structure."""
    path = get_indicator_profile_path()
    if not path.is_file():
        raise HTTPException(status_code=503, detail="No indicator profile is published")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=422, detail="Indicator profile failed JSON validation"
        ) from error
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Indicator profile must be a JSON object")
    if payload.get("record_type") != "multi_source_heat_vulnerability_profile":
        raise HTTPException(status_code=422, detail="Unsupported indicator profile record type")
    if payload.get("indicator_count") != 15 or not isinstance(payload.get("indicators"), list):
        raise HTTPException(status_code=422, detail="Indicator profile must contain 15 indicators")
    if payload.get("composite_score") is not None:
        raise HTTPException(status_code=422, detail="Composite indicator scores are not permitted")
    records = payload.get("records")
    if not isinstance(records, list) or len(records) != 26:
        raise HTTPException(status_code=422, detail="Indicator profile record count is invalid")
    indicators = payload["indicators"]
    indicator_ids = [item.get("indicator_id") for item in indicators if isinstance(item, dict)]
    if (
        len(indicator_ids) != 15
        or len(set(indicator_ids)) != 15
        or any(
            not isinstance(identifier, str) or not identifier.strip()
            for identifier in indicator_ids
        )
    ):
        raise HTTPException(
            status_code=422, detail="Indicator profile contains missing or duplicate indicators"
        )
    profile_ids = [
        row.get(payload["boundary"]["id_field"]) for row in records if isinstance(row, dict)
    ]
    if (
        len(profile_ids) != 26
        or len(set(profile_ids)) != 26
        or any(
            not isinstance(identifier, str) or not identifier.strip() for identifier in profile_ids
        )
    ):
        raise HTTPException(
            status_code=422, detail="Indicator profile planning-area IDs are invalid"
        )
    boundary = payload.get("boundary")
    if not isinstance(boundary, dict):
        raise HTTPException(
            status_code=422, detail="Indicator profile boundary metadata is missing"
        )
    boundary_hash = boundary.get("sha256")
    boundary_path = get_boundary_path()
    if (
        not isinstance(boundary_hash, str)
        or not re.fullmatch(r"[a-f0-9]{64}", boundary_hash)
        or not boundary_path.is_file()
        or _file_sha256(boundary_path) != boundary_hash
    ):
        raise HTTPException(
            status_code=409, detail="Indicator profile uses a stale or invalid boundary"
        )
    for indicator in indicators:
        source_sha256 = indicator.get("source_sha256")
        if not isinstance(source_sha256, str) or not re.fullmatch(r"[a-f0-9]{64}", source_sha256):
            raise HTTPException(status_code=422, detail="Indicator source checksum is invalid")
        source_file = indicator.get("source_file")
        if not isinstance(source_file, str) or not source_file.strip():
            raise HTTPException(status_code=422, detail="Indicator source file is missing")
        source_path = path.parent / source_file
        if not source_path.is_file():
            raise HTTPException(status_code=503, detail="Indicator source CSV is unavailable")
        if _file_sha256(source_path) != source_sha256:
            raise HTTPException(status_code=409, detail="Indicator source checksum mismatch")
    return payload


def get_indicator_review() -> dict[str, Any]:
    """Return the published indicator review assessment."""
    path = get_indicator_review_path()
    if not path.is_file():
        raise HTTPException(status_code=503, detail="No indicator review assessment is published")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=422, detail="Indicator review failed JSON validation"
        ) from error
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Indicator review must be a JSON object")
    if payload.get("record_type") != "indicator_review_assessment":
        raise HTTPException(status_code=422, detail="Unsupported indicator review record type")
    if payload.get("indicator_count") != 15:
        raise HTTPException(status_code=422, detail="Indicator review must contain 15 indicators")
    review_items = payload.get("indicators")
    if not isinstance(review_items, list) or len(review_items) != 15:
        raise HTTPException(status_code=422, detail="Indicator review item count is invalid")
    review_ids = [item.get("indicator_id") for item in review_items if isinstance(item, dict)]
    if len(review_ids) != 15 or len(set(review_ids)) != 15:
        raise HTTPException(
            status_code=422, detail="Indicator review IDs are missing or duplicated"
        )
    allowed_statuses = {"approved_for_screening", "review_required", "rejected"}
    if any(item.get("status") not in allowed_statuses for item in review_items):
        raise HTTPException(status_code=422, detail="Indicator review contains an invalid status")
    summary = payload.get("summary")
    if not isinstance(summary, dict):
        raise HTTPException(status_code=422, detail="Indicator review summary is missing")
    if (
        sum(
            summary.get(key, 0) for key in ("approved_for_screening", "review_required", "rejected")
        )
        != 15
    ):
        raise HTTPException(status_code=422, detail="Indicator review summary does not reconcile")
    profile_path = get_indicator_profile_path()
    if not profile_path.is_file():
        raise HTTPException(
            status_code=503, detail="Indicator review profile snapshot is unavailable"
        )
    if payload.get("profile_sha256") != _file_sha256(profile_path):
        raise HTTPException(
            status_code=409, detail="Indicator review is not bound to the published profile"
        )
    return payload


def get_indicator_readiness() -> dict[str, Any]:
    """Return the published categorical indicator analytical-readiness report."""
    path = get_indicator_readiness_path()
    if not path.is_file():
        raise HTTPException(
            status_code=503, detail="No indicator analytical-readiness report is published"
        )
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=422, detail="Indicator readiness failed JSON validation"
        ) from error
    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Indicator readiness must be a JSON object")
    if payload.get("record_type") != "blantyre_indicator_analytical_readiness":
        raise HTTPException(status_code=422, detail="Unsupported indicator readiness record type")
    if payload.get("indicator_count") != 15 or payload.get("area_count") != 26:
        raise HTTPException(status_code=422, detail="Indicator readiness counts are invalid")
    audit_items = payload.get("indicators")
    if not isinstance(audit_items, list) or len(audit_items) != 15:
        raise HTTPException(
            status_code=422, detail="Indicator readiness audit item count is invalid"
        )
    audit_ids = [item.get("indicator_id") for item in audit_items if isinstance(item, dict)]
    if len(audit_ids) != 15 or len(set(audit_ids)) != 15:
        raise HTTPException(
            status_code=422, detail="Indicator readiness IDs are missing or duplicated"
        )
    if payload.get("status") != "review_required":
        raise HTTPException(
            status_code=422, detail="Indicator readiness has an unsupported overall status"
        )
    provenance = payload.get("provenance")
    if not isinstance(provenance, dict):
        raise HTTPException(status_code=422, detail="Indicator readiness provenance is missing")
    profile_path = get_indicator_profile_path()
    review_path = get_indicator_review_path()
    integrated_path = get_integrated_dataset_path()
    boundary_path = get_boundary_path()
    expected = {
        "profile_sha256": profile_path,
        "review_sha256": review_path,
        "integrated_csv_sha256": integrated_path.with_suffix(".csv"),
        "boundary_sha256": boundary_path,
    }
    for key, source_path in expected.items():
        value = provenance.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
            raise HTTPException(
                status_code=422, detail=f"Indicator readiness provenance is invalid: {key}"
            )
        if not source_path.is_file():
            raise HTTPException(
                status_code=503, detail=f"Indicator readiness source unavailable: {key}"
            )
        if _file_sha256(source_path) != value:
            raise HTTPException(
                status_code=409, detail=f"Indicator readiness checksum mismatch: {key}"
            )
    return payload


class OSMAreaIndicatorsResponse(BaseModel):
    """Mapped OSM context indicators, always held for independent review."""

    record_type: Literal["planning_area_osm_context_indicators"]
    schema_version: Literal["1.0"]
    geographic_unit: Literal["planning_area"]
    area_id_field: str = Field(min_length=1, max_length=100)
    area_count: int = Field(gt=0)
    planning_area_coverage_fraction: float | None = Field(default=None, ge=0, le=1)
    planning_area_coverage_status: Literal[
        "complete_within_osm_study_boundary", "partial_or_gapped_within_osm_study_boundary"
    ]
    overall_status: Literal["review_required"]
    provenance: dict[str, Any]
    records: list[dict[str, Any]]
    method: dict[str, Any]
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_osm_indicator_records(self) -> OSMAreaIndicatorsResponse:
        if len(self.records) != self.area_count:
            raise ValueError("OSM area count does not match record count")
        identifiers = [row.get(self.area_id_field) for row in self.records]
        if any(not isinstance(value, str) or not value.strip() for value in identifiers):
            raise ValueError("Every OSM indicator record needs a planning-area identifier")
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("OSM indicator area identifiers must be unique")
        for key in (
            "osm_geojson_sha256",
            "osm_metadata_sha256",
            "planning_areas_sha256",
            "planning_areas_metadata_sha256",
            "osm_study_boundary_sha256",
        ):
            value = self.provenance.get(key)
            if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
                raise ValueError(f"OSM indicator provenance is missing valid {key}")
        if self.provenance.get("osm_attribution") != "© OpenStreetMap contributors":
            raise ValueError("OSM attribution is missing")
        if self.provenance.get("osm_licence") != "Open Database License (ODbL)":
            raise ValueError("OSM licence declaration is missing")
        if any(
            row.get("osm_completeness_status") != "unknown_volunteered_geographic_information"
            for row in self.records
        ):
            raise ValueError("OSM completeness must remain explicitly unknown")
        return self


def get_vegetation_indicators_path() -> Path:
    configured = os.getenv("HEATADAPT_VEGETATION_INDICATORS_PATH")
    return _resolve_published_dataset_path(
        Path(configured).expanduser()
        if configured
        else (
            PROJECT_ROOT / "data" / "processed" / "sentinel2" / "ndvi_20251016_planning_areas.json"
        ),
        "sentinel2",
    )


def get_vegetation_indicators() -> dict[str, Any]:
    """Serve reviewed NDVI summaries only when their source boundary is current."""
    report_path = get_vegetation_indicators_path()
    study_boundary_path = get_study_boundary_path()
    planning_areas_path = get_planning_areas_path()
    if not report_path.is_file():
        raise HTTPException(
            status_code=503, detail="No Sentinel-2 vegetation indicator report is published"
        )
    if not study_boundary_path.is_file() or not planning_areas_path.is_file():
        raise HTTPException(
            status_code=503,
            detail="Study boundary or planning-area geometry is unavailable for vegetation provenance",
        )
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=422, detail="Vegetation indicator report is unreadable"
        ) from error
    if (
        not isinstance(report, dict)
        or report.get("record_type") != "sentinel2_planning_area_ndvi_summary"
        or report.get("schema_version") != "1.0"
        or report.get("status") != "review_required"
        or report.get("geographic_unit") != "planning_area"
        or not isinstance(report.get("records"), list)
        or report.get("area_count") != len(report.get("records", []))
        or not isinstance(report.get("area_id_field"), str)
        or not isinstance(report.get("provenance"), dict)
    ):
        raise HTTPException(status_code=422, detail="Vegetation report structure failed validation")
    provenance = report["provenance"]
    for key in (
        "ndvi_raster_sha256",
        "ndvi_processing_report_sha256",
        "planning_areas_sha256",
        "planning_areas_metadata_sha256",
        "boundary_sha256",
        "boundary_metadata_sha256",
    ):
        value = provenance.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise HTTPException(
                status_code=422, detail="Vegetation report provenance hashes are invalid"
            )
    if provenance["boundary_sha256"] != _file_sha256(study_boundary_path):
        raise HTTPException(
            status_code=409, detail="Vegetation indicators use a different study-boundary version"
        )
    study_sidecar = _resolve_published_dataset_path(
        study_boundary_path.with_suffix(study_boundary_path.suffix + ".json"), "boundaries"
    )
    planning_sidecar = _resolve_published_dataset_path(
        planning_areas_path.with_suffix(planning_areas_path.suffix + ".json"), "boundaries"
    )
    if not study_sidecar.is_file() or not planning_sidecar.is_file():
        raise HTTPException(
            status_code=503, detail="Study-boundary or planning-area metadata is unavailable"
        )
    if provenance["boundary_metadata_sha256"] != _file_sha256(study_sidecar):
        raise HTTPException(
            status_code=409, detail="Vegetation indicators use stale study-boundary metadata"
        )
    if provenance["planning_areas_metadata_sha256"] != _file_sha256(planning_sidecar):
        raise HTTPException(
            status_code=409, detail="Vegetation indicators use stale planning-area metadata"
        )
    try:
        planning_metadata = json.loads(planning_sidecar.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=422, detail="Planning-area metadata is unreadable"
        ) from error
    if not isinstance(planning_metadata, dict):
        raise HTTPException(status_code=422, detail="Planning-area metadata must be a JSON object")
    processing = planning_metadata.get("processing")
    registered_hash = processing.get("output_sha256") if isinstance(processing, dict) else None
    legacy_registration = planning_metadata.get("planning_areas")
    if not registered_hash and isinstance(legacy_registration, dict):
        registered_hash = legacy_registration.get("output_sha256")
    if not isinstance(registered_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", registered_hash):
        raise HTTPException(
            status_code=503,
            detail="Planning-area metadata does not register a valid output checksum",
        )
    if provenance["planning_areas_sha256"] != registered_hash or provenance[
        "planning_areas_sha256"
    ] != _file_sha256(planning_areas_path):
        raise HTTPException(
            status_code=409,
            detail="Vegetation indicators use a different planning-area geometry version",
        )
    identifiers: list[str] = []
    for row in report["records"]:
        if not isinstance(row, dict):
            raise HTTPException(
                status_code=422, detail="Vegetation report contains an invalid record"
            )
        identifier = row.get(report["area_id_field"])
        if not isinstance(identifier, str) or not identifier.strip():
            raise HTTPException(
                status_code=422, detail="Vegetation report contains a missing planning-area ID"
            )
        if row.get("status") not in {"review_required", "no_valid_ndvi_pixels"}:
            raise HTTPException(
                status_code=422, detail="Vegetation record has an unsupported review state"
            )
        valid_count, polygon_count = row.get("valid_pixel_count"), row.get("polygon_pixel_count")
        if (
            type(valid_count) is not int
            or type(polygon_count) is not int
            or valid_count < 0
            or polygon_count < 0
            or valid_count > polygon_count
        ):
            raise HTTPException(
                status_code=422, detail="Vegetation pixel support counts are invalid"
            )
        support = row.get("valid_pixel_fraction")
        expected_support = valid_count / polygon_count if polygon_count else None
        if support is not None and (
            not isinstance(support, (int, float))
            or not math.isfinite(support)
            or not 0 <= support <= 1
        ):
            raise HTTPException(
                status_code=422, detail="Vegetation valid-pixel fraction is invalid"
            )
        if (support is None and expected_support is not None) or (
            support is not None
            and (
                expected_support is None
                or not math.isclose(support, expected_support, rel_tol=1e-6, abs_tol=1e-6)
            )
        ):
            raise HTTPException(
                status_code=422, detail="Vegetation valid-pixel fraction does not reconcile"
            )
        statistics: dict[str, float | None] = {}
        for key in ("ndvi_mean", "ndvi_median", "ndvi_p10", "ndvi_p90"):
            value = row.get(key)
            if value is not None and (
                not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not -1 <= value <= 1
            ):
                raise HTTPException(
                    status_code=422, detail="Vegetation report contains an invalid NDVI statistic"
                )
            statistics[key] = float(value) if value is not None else None
        if valid_count == 0:
            if row.get("status") != "no_valid_ndvi_pixels" or any(
                value is not None for value in statistics.values()
            ):
                raise HTTPException(
                    status_code=422,
                    detail="Empty vegetation records need a consistent no-data state",
                )
        else:
            ndvi_p10 = statistics["ndvi_p10"]
            ndvi_median = statistics["ndvi_median"]
            ndvi_p90 = statistics["ndvi_p90"]
            if (
                row.get("status") != "review_required"
                or any(value is None for value in statistics.values())
                or ndvi_p10 is None
                or ndvi_median is None
                or ndvi_p90 is None
                or not ndvi_p10 <= ndvi_median <= ndvi_p90
            ):
                raise HTTPException(
                    status_code=422, detail="Vegetation statistics or pixel support do not reconcile"
                )
        identifiers.append(identifier)
    if len(identifiers) != len(set(identifiers)):
        raise HTTPException(
            status_code=422, detail="Vegetation report contains duplicate planning-area IDs"
        )
    return report


def get_worldcover_indicators_path() -> Path:
    configured = os.getenv("HEATADAPT_WORLDCOVER_INDICATORS_PATH")
    return _resolve_published_dataset_path(
        Path(configured).expanduser()
        if configured
        else (
            PROJECT_ROOT
            / "data"
            / "processed"
            / "worldcover"
            / "worldcover_2021_planning_areas.json"
        ),
        "worldcover",
    )


def get_worldcover_indicators() -> dict[str, Any]:
    """Serve class-area proportions only when raster and boundary lineage validate."""
    report_path = get_worldcover_indicators_path()
    study_boundary_path = get_study_boundary_path()
    planning_areas_path = get_planning_areas_path()
    if not report_path.is_file():
        raise HTTPException(
            status_code=503, detail="No ESA WorldCover planning-area summary is published"
        )
    if not study_boundary_path.is_file() or not planning_areas_path.is_file():
        raise HTTPException(
            status_code=503,
            detail="Study boundary or planning-area geometry is unavailable for WorldCover provenance",
        )
    study_metadata_path = _resolve_published_dataset_path(
        study_boundary_path.with_suffix(study_boundary_path.suffix + ".json"), "boundaries"
    )
    planning_metadata_path = planning_areas_path.with_suffix(planning_areas_path.suffix + ".json")
    if not study_metadata_path.is_file() or not planning_metadata_path.is_file():
        raise HTTPException(
            status_code=503, detail="Study-boundary or planning-area metadata is unavailable"
        )
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=422, detail="WorldCover summary is unreadable") from error
    if (
        not isinstance(report, dict)
        or report.get("record_type") != "esa_worldcover_planning_area_summary"
        or report.get("schema_version") != "1.0"
        or report.get("status") != "review_required"
        or report.get("geographic_unit") != "planning_area"
        or not isinstance(report.get("records"), list)
        or report.get("area_count") != len(report.get("records", []))
        or not isinstance(report.get("area_id_field"), str)
        or not isinstance(report.get("class_legend"), dict)
        or report.get("reference_year") != 2021
        or report.get("product_version") != "v200"
        or not isinstance(report.get("provenance"), dict)
    ):
        raise HTTPException(
            status_code=422, detail="WorldCover summary structure failed validation"
        )
    provenance = report["provenance"]
    for key in (
        "clipped_raster_sha256",
        "clipped_report_sha256",
        "planning_areas_sha256",
        "planning_areas_metadata_sha256",
        "boundary_sha256",
        "boundary_metadata_sha256",
    ):
        value = provenance.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise HTTPException(
                status_code=422, detail="WorldCover summary provenance hashes are invalid"
            )
    if provenance["boundary_sha256"] != _file_sha256(study_boundary_path):
        raise HTTPException(
            status_code=409, detail="WorldCover summary uses a different study-boundary version"
        )
    if provenance["boundary_metadata_sha256"] != _file_sha256(study_metadata_path):
        raise HTTPException(
            status_code=409, detail="WorldCover summary uses different study-boundary metadata"
        )
    if provenance["planning_areas_metadata_sha256"] != _file_sha256(planning_metadata_path):
        raise HTTPException(
            status_code=409, detail="WorldCover summary uses different planning-area metadata"
        )
    try:
        planning_metadata = json.loads(planning_metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=422, detail="Planning-area metadata is unreadable"
        ) from error
    if not isinstance(planning_metadata, dict):
        raise HTTPException(status_code=422, detail="Planning-area metadata must be a JSON object")
    processing = planning_metadata.get("processing")
    registered_areas_hash = (
        processing.get("output_sha256") if isinstance(processing, dict) else None
    )
    legacy_registration = planning_metadata.get("planning_areas")
    if not registered_areas_hash and isinstance(legacy_registration, dict):
        registered_areas_hash = legacy_registration.get("output_sha256")
    if not isinstance(registered_areas_hash, str) or not re.fullmatch(
        r"[0-9a-f]{64}", registered_areas_hash
    ):
        raise HTTPException(
            status_code=503,
            detail="Planning-area metadata does not register a valid output checksum",
        )
    if provenance["planning_areas_sha256"] != registered_areas_hash or provenance[
        "planning_areas_sha256"
    ] != _file_sha256(planning_areas_path):
        raise HTTPException(
            status_code=409,
            detail="WorldCover summary uses a different planning-area geometry version",
        )
    if report["area_count"] < 1 or not report["area_id_field"].strip():
        raise HTTPException(
            status_code=422, detail="WorldCover summary must contain identified planning areas"
        )
    legend = {str(code) for code in (10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 100)}
    if set(report["class_legend"]) != legend or any(
        not isinstance(label, str) or not label.strip() for label in report["class_legend"].values()
    ):
        raise HTTPException(
            status_code=422, detail="WorldCover class legend is incomplete or unsupported"
        )
    identifiers: list[str] = []
    for row in report["records"]:
        if not isinstance(row, dict):
            raise HTTPException(
                status_code=422, detail="WorldCover summary contains an invalid record"
            )
        identifier = row.get(report["area_id_field"])
        if not isinstance(identifier, str) or not identifier.strip():
            raise HTTPException(
                status_code=422, detail="WorldCover record lacks a planning-area identifier"
            )
        fractions = row.get("class_fraction")
        areas = row.get("class_area_km2")
        if (
            not isinstance(fractions, dict)
            or not isinstance(areas, dict)
            or set(fractions) != legend
            or set(areas) != legend
        ):
            raise HTTPException(
                status_code=422, detail="WorldCover class-area fields do not match the class legend"
            )
        for count_key in (
            "valid_pixel_count",
            "nodata_pixel_count",
            "unsupported_class_pixel_count",
            "polygon_pixel_count",
        ):
            count = row.get(count_key)
            if type(count) is not int or count < 0:
                raise HTTPException(
                    status_code=422, detail="WorldCover pixel support counts are invalid"
                )
        if (
            row["valid_pixel_count"]
            + row["nodata_pixel_count"]
            + row["unsupported_class_pixel_count"]
            != row["polygon_pixel_count"]
        ):
            raise HTTPException(
                status_code=422, detail="WorldCover pixel support counts do not reconcile"
            )
        support = row.get("valid_pixel_fraction")
        if support is not None and (
            not isinstance(support, (int, float))
            or not math.isfinite(support)
            or not 0 <= support <= 1
        ):
            raise HTTPException(
                status_code=422, detail="WorldCover valid-pixel fraction is invalid"
            )
        expected_support = (
            row["valid_pixel_count"] / row["polygon_pixel_count"]
            if row["polygon_pixel_count"]
            else None
        )
        if (support is None and expected_support is not None) or (
            support is not None
            and (
                expected_support is None
                or not math.isclose(support, expected_support, rel_tol=1e-6, abs_tol=1e-6)
            )
        ):
            raise HTTPException(
                status_code=422,
                detail="WorldCover valid-pixel fraction does not match pixel counts",
            )
        for code in legend:
            fraction, area = fractions[code], areas[code]
            if fraction is not None and (
                not isinstance(fraction, (int, float))
                or not math.isfinite(fraction)
                or not 0 <= fraction <= 1
            ):
                raise HTTPException(status_code=422, detail="WorldCover class fraction is invalid")
            if not isinstance(area, (int, float)) or not math.isfinite(area) or area < 0:
                raise HTTPException(status_code=422, detail="WorldCover class area is invalid")
        valid_area = row.get("valid_classified_area_km2")
        if (
            not isinstance(valid_area, (int, float))
            or not math.isfinite(valid_area)
            or valid_area < 0
        ):
            raise HTTPException(
                status_code=422, detail="WorldCover valid classified area is invalid"
            )
        if not math.isclose(sum(areas.values()), valid_area, rel_tol=1e-5, abs_tol=1e-8):
            raise HTTPException(
                status_code=422,
                detail="WorldCover class areas do not reconcile with valid classified area",
            )
        fraction_values = [fractions[code] for code in legend]
        if all(value is None for value in fraction_values):
            if (
                row.get("status") != "no_valid_land_cover_pixels"
                or row["valid_pixel_count"] != 0
                or valid_area != 0
            ):
                raise HTTPException(
                    status_code=422,
                    detail="Empty WorldCover fractions need a consistent no-data state",
                )
        elif (
            any(value is None for value in fraction_values)
            or row.get("status") != "review_required"
            or row["valid_pixel_count"] == 0
            or not math.isclose(sum(fraction_values), 1.0, rel_tol=1e-5, abs_tol=1e-5)
        ):
            raise HTTPException(
                status_code=422,
                detail="WorldCover class fractions must sum to one for valid pixels",
            )
        if valid_area > 0:
            for code in legend:
                if not math.isclose(
                    areas[code] / valid_area, fractions[code], rel_tol=1e-5, abs_tol=1e-5
                ):
                    raise HTTPException(
                        status_code=422,
                        detail="WorldCover class area and fraction values do not reconcile",
                    )
        identifiers.append(identifier)
    if len(identifiers) != len(set(identifiers)):
        raise HTTPException(
            status_code=422, detail="WorldCover summary contains duplicate planning-area IDs"
        )
    return report


_OSM_CONTEXT_MAX_UNCOMPRESSED_BYTES = 256 * 1024 * 1024
_OSM_CONTEXT_MAX_RESPONSE_BYTES = 8 * 1024 * 1024
_OSM_CONTEXT_ROAD_SIMPLIFICATION_DEGREES = 0.00008
_OSM_CONTEXT_AMENITY_SIMPLIFICATION_DEGREES = 0.00002
_OSM_CONTEXT_COORDINATE_GRID_DEGREES = 0.00001
_OSM_CONTEXT_CACHE_LOCK = threading.Lock()
_OSM_CONTEXT_CACHE_KEY: tuple[Any, ...] | None = None
_OSM_CONTEXT_CACHE_VALUE: dict[str, Any] | None = None


class _OSMContextExtractTooLarge(ValueError):
    pass


class _OSMHashingReader:
    """Hash a decompressed GeoJSON stream while enforcing a byte ceiling."""

    def __init__(self, stream: Any, max_bytes: int) -> None:
        self.stream = stream
        self.max_bytes = max_bytes
        self.bytes_read = 0
        self.digest = hashlib.sha256()

    def _record(self, chunk: Any) -> None:
        if not chunk:
            return
        self.bytes_read += len(chunk)
        if self.bytes_read > self.max_bytes:
            raise _OSMContextExtractTooLarge
        self.digest.update(chunk)

    def read(self, size: int = -1) -> bytes:
        chunk = cast(bytes, self.stream.read(size))
        self._record(chunk)
        return chunk

    def readinto(self, buffer: Any) -> int | None:
        count = cast(int | None, self.stream.readinto(buffer))
        if count:
            self._record(memoryview(buffer)[:count])
        return count

    def __getattr__(self, name: str) -> Any:
        return getattr(self.stream, name)


def _read_osm_context_extract(path: Path) -> tuple[dict[str, Any], str]:
    """Stream the raw extract and return a compact roads-and-amenities map layer."""
    opener = gzip.open if path.suffix.lower() == ".gz" else open
    features: list[dict[str, Any]] = []
    raw_category_counts: dict[str, int] = {}
    map_category_counts: dict[str, int] = {}
    source_feature_count = 0

    allowed_tags = {
        "highway", "name", "ref", "surface", "service", "bridge", "tunnel",
        "amenity", "healthcare", "emergency", "operator", "shop", "leisure",
    }
    supported_geometry_types = {
        "Point", "LineString", "MultiLineString", "Polygon", "MultiPolygon",
    }

    with opener(path, "rb") as stream:
        reader = _OSMHashingReader(stream, _OSM_CONTEXT_MAX_UNCOMPRESSED_BYTES)
        try:
            for feature in ijson.items(reader, "features.item", use_float=True):
                source_feature_count += 1
                if not isinstance(feature, dict) or feature.get("type") != "Feature":
                    raise ValueError("OSM extract contains a malformed GeoJSON feature")
                properties = feature.get("properties")
                if not isinstance(properties, dict):
                    raise ValueError("OSM feature properties must be an object")

                categories = properties.get("categories")
                if not isinstance(categories, list) or not categories:
                    raise ValueError("OSM feature categories are missing")
                for category in categories:
                    if not isinstance(category, str) or not category.strip():
                        raise ValueError("OSM feature category is invalid")
                    raw_category_counts[category] = raw_category_counts.get(category, 0) + 1

                tags = properties.get("tags")
                if not isinstance(tags, dict):
                    continue
                is_road = isinstance(tags.get("highway"), str)
                is_amenity = isinstance(tags.get("amenity"), str)
                is_healthcare = isinstance(tags.get("healthcare"), str)
                if not (is_road or is_amenity or is_healthcare):
                    continue

                raw_geometry = feature.get("geometry")
                _validate_osm_geometry(raw_geometry)
                try:
                    geometry = shapely_shape(raw_geometry)
                    if geometry.is_empty:
                        continue
                    tolerance = (
                        _OSM_CONTEXT_ROAD_SIMPLIFICATION_DEGREES
                        if is_road
                        else _OSM_CONTEXT_AMENITY_SIMPLIFICATION_DEGREES
                    )
                    if geometry.geom_type != "Point":
                        geometry = geometry.simplify(tolerance, preserve_topology=True)
                    geometry = shapely_set_precision(
                        geometry, grid_size=_OSM_CONTEXT_COORDINATE_GRID_DEGREES
                    )
                    if geometry.is_empty or geometry.geom_type not in supported_geometry_types:
                        continue
                    simplified_geometry = json.loads(json.dumps(shapely_mapping(geometry), allow_nan=False))
                except Exception as error:
                    raise ValueError("OSM map feature geometry could not be simplified") from error

                filtered_tags = {
                    key: value
                    for key, value in tags.items()
                    if key in allowed_tags and isinstance(value, str)
                }
                osm_reference = properties.get("osm_reference", feature.get("id"))
                output_properties: dict[str, Any] = {"tags": filtered_tags}
                if isinstance(osm_reference, (str, int, float)) and not isinstance(osm_reference, bool):
                    output_properties["osm_reference"] = str(osm_reference)
                served_categories = [
                    category for category in categories
                    if category in {"highway", "amenity", "healthcare"}
                ]
                if served_categories:
                    output_properties["categories"] = served_categories
                for category in served_categories:
                    map_category_counts[category] = map_category_counts.get(category, 0) + 1
                features.append({
                    "type": "Feature",
                    "properties": output_properties,
                    "geometry": simplified_geometry,
                })
        except ijson.common.JSONError as error:
            cause: BaseException | None = error
            while cause is not None:
                if isinstance(cause, _OSMContextExtractTooLarge):
                    raise cause from error
                cause = cause.__cause__ or cause.__context__
            raise ValueError("OSM extract is not valid streaming GeoJSON") from error

        while reader.read(1024 * 1024):
            pass
        extract_sha256 = reader.digest.hexdigest()

    document = {
        "type": "FeatureCollection",
        "features": features,
        "source_feature_count": source_feature_count,
        "source_category_feature_counts": dict(sorted(raw_category_counts.items())),
        "map_category_feature_counts": dict(sorted(map_category_counts.items())),
        "omitted_building_feature_count": raw_category_counts.get("building", 0),
        "simplification_tolerance_degrees": {
            "roads": _OSM_CONTEXT_ROAD_SIMPLIFICATION_DEGREES,
            "amenities": _OSM_CONTEXT_AMENITY_SIMPLIFICATION_DEGREES,
        },
    }
    response_size = len(
        json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    )
    if response_size > _OSM_CONTEXT_MAX_RESPONSE_BYTES:
        raise _OSMContextExtractTooLarge
    return document, extract_sha256


def _osm_timestamp_is_aware(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return timestamp.tzinfo is not None and timestamp.utcoffset() is not None


def _validate_osm_context_sidecar(
    metadata: Any,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if not isinstance(metadata, dict):
        raise ValueError("OSM metadata must be an object")

    source = metadata.get("source")
    results = metadata.get("results")
    if not isinstance(source, dict) or not isinstance(results, dict):
        raise ValueError("OSM metadata source and results must be objects")
    if (
        metadata.get("record_type") != "openstreetmap_context_extract"
        or metadata.get("status")
        != "downloaded_spatially_clipped_pending_source_and_completeness_review"
        or source.get("attribution") != "© OpenStreetMap contributors"
        or source.get("licence") != "Open Database License (ODbL)"
        or source.get("boundary_status") != "provisional_not_authoritative"
        or not re.fullmatch(r"[a-f0-9]{64}", str(source.get("boundary_sha256", "")))
        or not _osm_timestamp_is_aware(source.get("osm_base_timestamp"))
        or not _osm_timestamp_is_aware(metadata.get("retrieved_at_utc"))
        or not re.fullmatch(r"[a-f0-9]{64}", str(results.get("output_sha256", "")))
        or type(results.get("features_written")) is not int
        or results["features_written"] < 1
    ):
        raise ValueError("OSM extract provenance or required fields failed validation")

    category_counts = results.get("category_feature_counts")
    limitations = metadata.get("limitations")
    if (
        not isinstance(category_counts, dict)
        or not category_counts
        or any(
            not isinstance(category, str)
            or not category.strip()
            or type(count) is not int
            or count < 0
            for category, count in category_counts.items()
        )
        or not isinstance(limitations, list)
        or not limitations
        or any(not isinstance(item, str) or not item.strip() for item in limitations)
    ):
        raise ValueError("OSM extract categories or limitations failed validation")
    return source, results


def _validate_osm_position(position: Any) -> None:
    if not isinstance(position, list) or len(position) < 2:
        raise ValueError("GeoJSON positions must contain longitude and latitude")
    ordinates: list[float] = []
    for ordinate in position:
        if isinstance(ordinate, bool) or not isinstance(ordinate, (int, float)):
            raise ValueError("GeoJSON position ordinates must be finite numbers")
        try:
            number = float(ordinate)
        except OverflowError as error:
            raise ValueError("GeoJSON position ordinates must be finite numbers") from error
        if not math.isfinite(number):
            raise ValueError("GeoJSON position ordinates must be finite numbers")
        ordinates.append(number)
    if not -180 <= ordinates[0] <= 180 or not -90 <= ordinates[1] <= 90:
        raise ValueError("GeoJSON positions must use WGS84 longitude/latitude ranges")


def _validate_osm_line(coordinates: Any, minimum_positions: int) -> None:
    if not isinstance(coordinates, list) or len(coordinates) < minimum_positions:
        raise ValueError("GeoJSON line coordinates contain too few positions")
    for position in coordinates:
        _validate_osm_position(position)


def _validate_osm_polygon_rings(coordinates: Any) -> None:
    if not isinstance(coordinates, list) or not coordinates:
        raise ValueError("GeoJSON polygons must contain at least one ring")
    for ring in coordinates:
        _validate_osm_line(ring, 4)
        if ring[0] != ring[-1]:
            raise ValueError("GeoJSON polygon rings must be closed")


def _validate_osm_geometry(geometry: Any) -> None:
    if not isinstance(geometry, dict):
        raise ValueError("GeoJSON feature geometry must be an object")
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if geometry_type == "Point":
        _validate_osm_position(coordinates)
    elif geometry_type == "MultiPoint":
        if not isinstance(coordinates, list) or not coordinates:
            raise ValueError("GeoJSON MultiPoint coordinates must not be empty")
        for position in coordinates:
            _validate_osm_position(position)
    elif geometry_type == "LineString":
        _validate_osm_line(coordinates, 2)
    elif geometry_type == "MultiLineString":
        if not isinstance(coordinates, list) or not coordinates:
            raise ValueError("GeoJSON MultiLineString coordinates must not be empty")
        for line in coordinates:
            _validate_osm_line(line, 2)
    elif geometry_type == "Polygon":
        _validate_osm_polygon_rings(coordinates)
    elif geometry_type == "MultiPolygon":
        if not isinstance(coordinates, list) or not coordinates:
            raise ValueError("GeoJSON MultiPolygon coordinates must not be empty")
        for polygon in coordinates:
            _validate_osm_polygon_rings(polygon)
    elif geometry_type == "GeometryCollection":
        geometries = geometry.get("geometries")
        if not isinstance(geometries, list) or not geometries:
            raise ValueError("GeoJSON GeometryCollection must contain geometries")
        for child in geometries:
            _validate_osm_geometry(child)
    else:
        raise ValueError("GeoJSON geometry type is unsupported")


def _validate_osm_feature_collection(document: Any, expected_count: int) -> list[dict[str, Any]]:
    raw_features = document.get("features") if isinstance(document, dict) else None
    if (
        not isinstance(document, dict)
        or document.get("type") != "FeatureCollection"
        or not isinstance(raw_features, list)
        or len(raw_features) != expected_count
    ):
        raise ValueError("OSM extract must be a matching GeoJSON FeatureCollection")

    features: list[dict[str, Any]] = []
    for feature in raw_features:
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise ValueError("OSM extract contains a malformed GeoJSON feature")
        properties = feature.get("properties")
        if properties is not None and not isinstance(properties, dict):
            raise ValueError("GeoJSON feature properties must be an object or null")
        feature_id = feature.get("id")
        if feature_id is not None and (
            isinstance(feature_id, bool)
            or not isinstance(feature_id, (str, int, float))
            or isinstance(feature_id, float) and not math.isfinite(feature_id)
        ):
            raise ValueError("GeoJSON feature id must be a string or finite number")
        _validate_osm_geometry(feature.get("geometry"))
        features.append(feature)
    return features


def get_osm_context_extract_path() -> Path:
    """Resolve the separately acquired, clipped OSM GeoJSON extract."""
    configured = os.getenv("HEATADAPT_OSM_CONTEXT_EXTRACT_PATH")
    return _resolve_published_dataset_path(
        Path(configured).expanduser()
        if configured
        else PROJECT_ROOT / "data" / "raw" / "blantyre_osm_context.geojson.gz",
        "osm",
    )


def _osm_context_sidecar_path(extract_path: Path) -> Path:
    """Resolve the sidecar beside the uncompressed GeoJSON name."""
    data_path = (
        extract_path.with_suffix("")
        if extract_path.suffix.lower() == ".gz"
        else extract_path
    )
    return data_path.with_name(f"{data_path.name}.json")


def get_osm_context_extract() -> dict[str, Any]:
    """Return a cached, simplified road and amenity layer after provenance checks."""
    global _OSM_CONTEXT_CACHE_KEY, _OSM_CONTEXT_CACHE_VALUE

    path = get_osm_context_extract_path()
    sidecar_path = _resolve_published_dataset_path(
        _osm_context_sidecar_path(path), "osm"
    )
    boundary_path = get_study_boundary_path()
    if not path.is_file() or not sidecar_path.is_file():
        raise HTTPException(status_code=503, detail="No acquired OSM geometry extract is published")
    if not boundary_path.is_file():
        raise HTTPException(
            status_code=503, detail="Active boundary is unavailable for OSM provenance"
        )
    try:
        metadata = json.loads(sidecar_path.read_text(encoding="utf-8"))
    except (
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        RecursionError,
    ) as error:
        raise HTTPException(
            status_code=422, detail="OSM metadata is unreadable"
        ) from error
    try:
        source, results = _validate_osm_context_sidecar(metadata)
    except ValueError as error:
        raise HTTPException(
            status_code=422, detail="OSM metadata structure failed validation"
        ) from error

    boundary_sha256 = _file_sha256(boundary_path)
    if source["boundary_sha256"] != boundary_sha256:
        raise HTTPException(
            status_code=409, detail="OSM extract uses a different active boundary version"
        )
    try:
        cache_key = (
            str(path.resolve()),
            path.stat().st_size,
            path.stat().st_mtime_ns,
            _file_sha256(sidecar_path),
            boundary_sha256,
        )
    except OSError as error:
        raise HTTPException(status_code=503, detail="OSM extract files are unavailable") from error

    with _OSM_CONTEXT_CACHE_LOCK:
        if _OSM_CONTEXT_CACHE_KEY == cache_key and _OSM_CONTEXT_CACHE_VALUE is not None:
            return _OSM_CONTEXT_CACHE_VALUE

        try:
            document, extract_sha256 = _read_osm_context_extract(path)
        except _OSMContextExtractTooLarge as error:
            raise HTTPException(
                status_code=503,
                detail=(
                    "OSM geometry overlay exceeds the memory-safe payload limit on this runtime; "
                    "area-level OSM indicators remain available"
                ),
            ) from error
        except (
            OSError,
            EOFError,
            UnicodeDecodeError,
            ValueError,
            RecursionError,
            zlib.error,
        ) as error:
            raise HTTPException(
                status_code=422, detail="OSM extract is unreadable"
            ) from error

        if results["output_sha256"] != extract_sha256:
            raise HTTPException(
                status_code=422, detail="OSM extract provenance or checksum failed validation"
            )
        if document["source_feature_count"] != results["features_written"]:
            raise HTTPException(
                status_code=422, detail="OSM source feature count does not match its sidecar"
            )
        if document["source_category_feature_counts"] != results["category_feature_counts"]:
            raise HTTPException(
                status_code=422, detail="OSM source category counts do not match its sidecar"
            )
        try:
            features = _validate_osm_feature_collection(document, len(document["features"]))
        except (ValueError, RecursionError) as error:
            raise HTTPException(
                status_code=422, detail="OSM map geometry structure failed validation"
            ) from error

        limitations = list(metadata["limitations"])
        limitations.extend([
            "Interactive geometry contains simplified road, amenity and healthcare features only.",
            "Individual building footprints are omitted from the geometry overlay; use the area-level OSM building indicators.",
            "Road and amenity geometries are simplified for city-scale display and are not authoritative navigation data.",
        ])
        response = {
            "record_type": "openstreetmap_context_geometry",
            "status": "review_required",
            "type": "FeatureCollection",
            "features": features,
            "feature_count": len(features),
            "provenance": {
                "osm_extract_sha256": extract_sha256,
                "osm_metadata_sha256": cache_key[3],
                "boundary_sha256": source["boundary_sha256"],
                "osm_base_timestamp": source["osm_base_timestamp"],
                "attribution": source["attribution"],
                "licence": source["licence"],
                "retrieved_at_utc": metadata["retrieved_at_utc"],
                "category_feature_counts": results["category_feature_counts"],
                "map_category_feature_counts": document["map_category_feature_counts"],
                "source_feature_count": document["source_feature_count"],
                "omitted_building_feature_count": document["omitted_building_feature_count"],
                "simplification_tolerance_degrees": document["simplification_tolerance_degrees"],
            },
            "limitations": limitations,
        }
        _OSM_CONTEXT_CACHE_KEY = cache_key
        _OSM_CONTEXT_CACHE_VALUE = response
        return response


def get_osm_area_indicators_path() -> Path:
    """Resolve the separately published OSM context indicator report."""
    configured = os.getenv("HEATADAPT_OSM_AREA_INDICATORS_PATH")
    return _resolve_published_dataset_path(
        Path(configured).expanduser()
        if configured
        else (PROJECT_ROOT / "data" / "processed" / "osm" / "blantyre_osm_area_indicators.json"),
        "osm",
    )


def get_osm_area_indicators() -> OSMAreaIndicatorsResponse:
    """Read OSM indicators only when their acquisition boundary matches the active boundary."""
    report_path = get_osm_area_indicators_path()
    study_boundary_path = get_study_boundary_path()
    planning_areas_path = get_planning_areas_path()
    if not report_path.is_file():
        raise HTTPException(status_code=503, detail="No OSM context indicator report is published")
    if not study_boundary_path.is_file() or not planning_areas_path.is_file():
        raise HTTPException(
            status_code=503,
            detail="Study boundary or planning-area geometry is unavailable for OSM provenance",
        )
    study_sidecar = study_boundary_path.with_suffix(study_boundary_path.suffix + ".json")
    planning_sidecar = planning_areas_path.with_suffix(planning_areas_path.suffix + ".json")
    if not study_sidecar.is_file() or not planning_sidecar.is_file():
        raise HTTPException(
            status_code=503,
            detail="Study-boundary or planning-area metadata is unavailable for OSM provenance",
        )
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        report = OSMAreaIndicatorsResponse.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        raise HTTPException(
            status_code=422, detail="The OSM context indicator report failed validation"
        ) from error
    if report.provenance["osm_study_boundary_sha256"] != _file_sha256(study_boundary_path):
        raise HTTPException(
            status_code=409, detail="OSM indicators use a different study-boundary version"
        )
    if report.provenance["planning_areas_metadata_sha256"] != _file_sha256(planning_sidecar):
        raise HTTPException(
            status_code=409, detail="OSM indicators use stale planning-area metadata"
        )
    if report.provenance["planning_areas_sha256"] != _file_sha256(planning_areas_path):
        raise HTTPException(
            status_code=409, detail="OSM indicators use a different planning-area geometry version"
        )
    return report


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


@app.on_event("startup")
def bootstrap_configured_first_platform_admin() -> None:
    """Run an explicitly configured, one-time first-admin bootstrap on the API server.

    This path is controlled only by private Render environment variables. It
    exposes no public bootstrap endpoint and becomes inert after the database
    singleton marker has been completed.
    """
    subject = os.getenv("HEATADAPT_FIRST_ADMIN_BOOTSTRAP_SUBJECT", "").strip()
    email = os.getenv("HEATADAPT_FIRST_ADMIN_BOOTSTRAP_EMAIL", "").strip().lower()
    operator_reference = os.getenv(
        "HEATADAPT_FIRST_ADMIN_BOOTSTRAP_OPERATOR_REFERENCE", ""
    ).strip()
    if not subject and not email and not operator_reference:
        return
    if not subject or not email or not operator_reference:
        raise RuntimeError("First-admin bootstrap environment is incomplete")

    try:
        account = _supabase_admin_request("GET", f"users/{subject}")
        if not isinstance(account, dict) or account.get("id") != subject:
            raise RuntimeError("Configured first-admin account was not found")
        if str(account.get("email", "")).strip().lower() != email:
            raise RuntimeError("Configured first-admin email does not match the Auth account")
        if not account.get("email_confirmed_at"):
            raise RuntimeError("First-admin account email is not confirmed")
        if _supabase_account_is_currently_banned(account):
            raise RuntimeError("A suspended or banned account cannot be bootstrapped")

        metadata = account.get("app_metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        roles = metadata.get("heatadapt_roles", [])
        allowed_roles = {"platform_admin", "artifact_reviewer", "artifact_approver"}
        if not isinstance(roles, list) or any(
            not isinstance(role, str) or role not in allowed_roles for role in roles
        ):
            raise RuntimeError("First-admin account role metadata is invalid")
        if "platform_admin" in roles:
            print("First platform administrator bootstrap already completed; no change made.")
            return

        page = 1
        while True:
            page_result = _supabase_admin_request(
                "GET", f"users?page={page}&per_page=1000"
            )
            users = page_result.get("users") if isinstance(page_result, dict) else page_result
            if not isinstance(users, list):
                raise RuntimeError("Supabase returned an invalid Auth user listing")
            for user in users:
                if not isinstance(user, dict):
                    raise RuntimeError("Supabase returned an invalid Auth user record")
                user_metadata = user.get("app_metadata")
                user_metadata = user_metadata if isinstance(user_metadata, dict) else {}
                user_roles = user_metadata.get("heatadapt_roles", [])
                if isinstance(user_roles, list) and "platform_admin" in user_roles:
                    print("First platform administrator bootstrap already completed; no change made.")
                    return
            if len(users) < 1000:
                break
            page += 1
            if page > 100:
                raise RuntimeError("Auth user listing exceeded the bootstrap safety limit")

        def provision_auth_role() -> None:
            latest = _supabase_admin_request("GET", f"users/{subject}")
            if (
                not isinstance(latest, dict)
                or latest.get("id") != subject
                or str(latest.get("email", "")).strip().lower() != email
                or not latest.get("email_confirmed_at")
                or _supabase_account_is_currently_banned(latest)
            ):
                raise RuntimeError("First-admin account changed before role provisioning")
            latest_metadata = latest.get("app_metadata")
            latest_metadata = latest_metadata if isinstance(latest_metadata, dict) else {}
            latest_roles = latest_metadata.get("heatadapt_roles", [])
            if (
                not isinstance(latest_roles, list)
                or any(not isinstance(role, str) or role not in allowed_roles for role in latest_roles)
                or "platform_admin" in latest_roles
            ):
                raise RuntimeError("First-admin role metadata changed before provisioning")
            _supabase_admin_request(
                "PUT",
                f"users/{subject}",
                payload={
                    "app_metadata": {
                        **latest_metadata,
                        "heatadapt_roles": sorted(set(latest_roles) | {"platform_admin"}),
                    }
                },
            )
            verified = _supabase_admin_request("GET", f"users/{subject}")
            verified_metadata = verified.get("app_metadata") if isinstance(verified, dict) else None
            verified_roles = (
                verified_metadata.get("heatadapt_roles", [])
                if isinstance(verified_metadata, dict)
                else []
            )
            if not isinstance(verified_roles, list) or "platform_admin" not in verified_roles:
                raise RuntimeError("Supabase did not confirm the platform administrator role")

        bootstrap_first_platform_admin(
            auth_subject=subject,
            email=email,
            operator_reference=operator_reference,
            provision_auth_role=provision_auth_role,
        )
        print("First platform administrator bootstrap completed and audited.")
    except AdminGovernanceConflict as error:
        if "already been provisioned" in str(error):
            print("First platform administrator bootstrap already completed; no change made.")
            return
        print("First platform administrator bootstrap deferred due to a governance conflict.")
    except Exception as error:
        print(
            "First platform administrator bootstrap deferred; API startup will continue "
            f"({type(error).__name__})."
        )


PLANNING_AUTH_PATHS = (
    "/api/v1/equity/metrics",
    "/api/v1/scenarios",
    "/api/v1/decisions",
    "/api/v1/monitoring-plans",
    "/api/v1/monitoring-imports",
    "/api/v1/monitoring-alerts",
    "/api/v1/monitoring-alert-reviews",
    "/api/v1/monitoring-evidence",
    "/api/v1/data-intake/artifacts",
    "/api/v1/data-intake/geojson",
    "/api/v1/interventions/monitoring-assess",
    "/api/v1/interventions/feasibility-assess",
    "/api/v1/interventions/portfolio-optimise",
    "/api/v1/interventions/portfolio-stress-test",
)


def _production_storage_block(path: str) -> dict[str, str] | None:
    """Fail closed rather than persisting operational records to ephemeral Render disk."""
    is_render = bool(os.getenv("RENDER_SERVICE_ID")) or os.getenv("RENDER", "").lower() == "true"
    if not is_render:
        return None

    normalised_path = path.rstrip("/")
    evidence_path = (
        normalised_path.startswith("/api/v1/monitoring-evidence")
        or normalised_path.endswith("/evidence")
    )
    if evidence_path:
        return {
            "code": "durable_evidence_storage_unavailable",
            "message": (
                "Monitoring evidence attachments are disabled on this deployment until "
                "a durable object store is configured. No attachment was saved."
            ),
        }

    artifact_paths = (
        "/api/v1/data-intake/artifacts",
        "/api/v1/data-intake/geojson",
    )
    if any(
        normalised_path == prefix or normalised_path.startswith(prefix + "/")
        for prefix in artifact_paths
    ):
        return {
            "code": "durable_artifact_storage_unavailable",
            "message": (
                "Data-intake uploads and review manifests are disabled on this deployment "
                "until durable object storage is configured. No file was saved."
            ),
        }

    database_paths = (
        "/api/v1/decisions",
        "/api/v1/monitoring-plans",
        "/api/v1/monitoring-imports",
        "/api/v1/monitoring-alerts",
        "/api/v1/monitoring-alert-reviews",
    )
    if any(
        normalised_path == prefix or normalised_path.startswith(prefix + "/")
        for prefix in database_paths
    ) and not postgres_enabled():
        return {
            "code": "durable_database_storage_unavailable",
            "message": (
                "Planning records are disabled until PostgreSQL persistence is enabled. "
                "The application will not write operational records to local SQLite storage."
            ),
        }
    return None


@app.middleware("http")
async def require_planning_workspace_session(request: Any, call_next: Any) -> Any:
    """Require verified sessions and durable storage for shared planning APIs."""
    path = request.url.path
    protected = any(
        path == prefix or path.startswith(prefix + "/") for prefix in PLANNING_AUTH_PATHS
    )
    if (
        protected
        and request.method != "OPTIONS"
        and not getattr(request.app.state, "test_auth_bypass", False)
    ):
        from starlette.concurrency import run_in_threadpool

        try:
            await run_in_threadpool(
                _supabase_identity_from_authorization,
                request.headers.get("authorization"),
            )
        except HTTPException as error:
            return JSONResponse(
                status_code=error.status_code,
                content={"detail": error.detail},
                headers=error.headers,
            )
        storage_block = _production_storage_block(path)
        if storage_block is not None:
            return JSONResponse(status_code=503, content={"detail": storage_block["message"], "code": storage_block["code"]})
    return await call_next(request)


allowed_origins = [
    origin.strip()
    for origin in os.getenv("HEATADAPT_CORS_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=[
        "X-Content-SHA256",
        "X-Evidence-Status",
        "X-Monitoring-Snapshot-ID",
        "X-Monitoring-Record-Version",
        "X-Monitoring-Record-Hash",
        "X-Monitoring-Evidence-Snapshot-ID",
        "X-Monitoring-Report-Snapshot-ID",
    ],
)


@app.get("/", tags=["operations"])
def service_root() -> dict[str, str]:
    """Expose a small service landing response for platform probes and operators."""
    return {
        "service": "urban-heat-intelligence-api",
        "status": "ok",
        "health": "/health",
        "documentation": "/docs",
        "openapi": "/openapi.json",
    }


@app.get("/health", tags=["operations"])
def health() -> dict[str, str]:
    """Return service health without claiming that data pipelines are ready."""
    return {"status": "ok", "service": "urban-heat-intelligence-api"}


@app.get("/health/database", tags=["operations"])
def database_health() -> dict[str, Any]:
    """Verify Supabase connectivity and return a safe diagnostic on failure."""
    try:
        check_database_connection()
    except DatabaseConnectionError as error:
        detail: dict[str, str] = {
            "message": "Database connection unavailable",
            "reason": error.reason,
        }
        if error.sqlstate:
            detail["sqlstate"] = error.sqlstate
        if error.__cause__ is not None:
            detail["error_type"] = type(error.__cause__).__name__
        raise HTTPException(status_code=503, detail=detail) from error
    except (RuntimeError, OSError) as error:
        raise HTTPException(
            status_code=503,
            detail={"message": "Database connection unavailable", "reason": "configuration_error"},
        ) from error
    is_render_runtime = bool(os.getenv("RENDER_SERVICE_ID") or os.getenv("RENDER"))
    persistence_enabled = postgres_enabled()
    return {
        "status": "ok",
        "database": "connected",
        "schema": "uhi",
        "application_role": "uhi_app",
        "persistence_enabled": persistence_enabled,
        "planning_record_store": (
            "postgres"
            if persistence_enabled
            else "blocked_on_render"
            if is_render_runtime
            else "sqlite_demo"
        ),
        "evidence_attachment_store": (
            "disabled_on_render" if is_render_runtime else "local_filesystem"
        ),
        "data_intake_storage": (
            "disabled_on_render" if is_render_runtime else "local_filesystem"
        ),
    }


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


def _require_dataset_storage_admin(authorization: str | None) -> dict[str, Any]:
    """Match the platform-admin claim used by the Storage object policies."""
    principal = _supabase_identity_from_authorization(authorization)
    assert principal is not None
    if "platform_admin" not in principal["roles"]:
        raise HTTPException(status_code=403, detail="Platform administrator role required")
    return principal


@app.post("/api/v1/dataset-storage/import-repository", tags=["data"])
def import_repository_datasets(
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Copy the fixed allowlist of compact repository products into private intake."""
    principal = _require_dataset_storage_admin(authorization)
    assert authorization is not None
    try:
        return import_repository_dataset_assets(
            authorization[7:].strip(),
            created_by=str(principal["subject"]),
        )
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=(
                "Repository dataset import could not be completed; "
                "check storage and database connectivity."
            ),
        ) from error


@app.post("/api/v1/dataset-storage/register", status_code=201, tags=["data"])
def register_uploaded_dataset(
    payload: DatasetStorageRegisterRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, str]:
    """Register a browser-uploaded object as acquired and awaiting review."""
    principal = _require_dataset_storage_admin(authorization)
    bucket = os.getenv("HEATADAPT_STORAGE_BUCKET", "uhi-datasets")
    try:
        dataset_id = register_dataset_asset(
            {
                "dataset_key": f"{payload.group}:{payload.filename}",
                "version": f"sha256:{payload.sha256}",
                "title": payload.filename,
                "theme": payload.group,
                "data_role": "processed",
                "bucket_id": bucket,
                "object_path": payload.object_path,
                "media_type": payload.media_type,
                "file_size_bytes": payload.file_size_bytes,
                "checksum_sha256": payload.sha256,
                "lifecycle_status": "acquired",
                "review_status": "review_required",
                "visibility": "private",
                "is_current": True,
                "created_by": str(principal["subject"]),
                "metadata": {
                    "upload_method": "administrator_browser_upload",
                    "original_filename": payload.filename,
                    "intake_group": payload.group,
                    "sha256": payload.sha256,
                },
            }
        )
    except Exception as error:
        raise HTTPException(
            status_code=503, detail="Dataset metadata could not be registered"
        ) from error
    return {"dataset_id": dataset_id, "status": "review_required"}


@app.post("/api/v1/dataset-storage/publish", tags=["data"])
def publish_dataset_storage_object(
    payload: DatasetStoragePublishRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Record publication access separately from scientific approval."""
    _require_dataset_storage_admin(authorization)
    bucket = os.getenv("HEATADAPT_STORAGE_BUCKET", "uhi-datasets")
    try:
        dataset_id = publish_dataset_asset(
            bucket, payload.source_path, payload.destination_path
        )
    except Exception as error:
        raise HTTPException(
            status_code=503, detail="Dataset publication metadata could not be updated"
        ) from error
    return {
        "published": True,
        "registry_updated": dataset_id is not None,
        "dataset_id": dataset_id,
        "scientific_review_status": "review_required" if dataset_id else None,
    }


@app.post("/api/v1/dataset-storage/delete", tags=["data"])
def delete_dataset_storage_metadata(
    payload: DatasetStorageDeleteRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Remove a private intake registry row after its Storage object is deleted."""
    _require_dataset_storage_admin(authorization)
    bucket = os.getenv("HEATADAPT_STORAGE_BUCKET", "uhi-datasets")
    try:
        dataset_id = delete_private_dataset_asset(bucket, payload.object_path)
    except Exception as error:
        raise HTTPException(
            status_code=503, detail="Dataset intake metadata could not be deleted"
        ) from error
    return {"deleted": True, "registry_updated": dataset_id is not None}


@app.get("/api/v1/source-provenance", response_model=SourceProvenanceResponse, tags=["data"])
def source_provenance() -> SourceProvenanceResponse:
    """Return acquisition lineage and review completeness for every catalogue source."""
    return get_source_provenance()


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
        if record.dataset_id == "landsat-collection-2-level-2":
            label = "Assessed · held"
            note = (
                "Landsat screening is held: 362 post-QA cells (0.1378%) from 262,667 study-grid "
                "cells, below the user-stated 0.990% coverage target. No common valid cells "
                "remain across all five scenes."
            )
        elif record.dataset_id == "sentinel-2-level-2a":
            label = "Downloaded · review required"
            note = (
                "Four NDVI summaries are registered. September and October are in the current "
                "26-area integrated join; November summaries are not integrated. All require review."
            )
        elif record.dataset_id == "worldpop-population":
            label = "Downloaded · review required"
            note = (
                "2024 R2025A v1 alpha population estimates were technically validated. The "
                "26-area summary remains review_required and uses provisional geography."
            )
        elif record.dataset_id == "openstreetmap-malawi":
            label = "Downloaded · review required"
            note = (
                "A dated 2026-12-26 snapshot supports 26-area indicators and a simplified optional "
                "overlay. Completeness and positional accuracy are unknown."
            )
        elif record.dataset_id == "esa-worldcover-2021":
            label = "Downloaded · review required"
            note = (
                "The 2021 v200 summary reports full classified-pixel support, not local thematic "
                "accuracy. Independent reference validation is pending."
            )
        elif record.dataset_id == "world-bank-malawi-city-extents":
            label = "Downloaded · review required"
            note = (
                "The 2018 source contains 26 structurally inspected polygons. Legal authority, "
                "currency and an NSO ward crosswalk are not established."
            )
        elif record.dataset_id == "sentinel3-slstr-lst":
            label = "Assessed · review required"
            note = "Eleven daytime scenes provide approximately 1 km morning LST observations across 26 planning areas; independent review is pending."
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
    "/api/v1/data-quality/compile",
    tags=["data"],
)
def compile_unified_data_quality(
    request: UnifiedQualityAssessmentRequest,
) -> dict[str, object]:
    """Compile seven-category review attestations without inspecting source files."""
    try:
        return compile_unified_assessment([check.model_dump() for check in request.checks])
    except UnifiedAssessmentError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/v1/data-intake/artifacts", tags=["data"])
def list_artifact_intake() -> dict[str, Any]:
    """List CSV and raster artifact manifests and recheck stored bytes."""
    records: list[dict[str, Any]] = []
    if ARTIFACT_INTAKE_PATH.is_dir():
        for manifest_path in sorted(ARTIFACT_INTAKE_PATH.glob("*.json")):
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                filename = manifest.get("stored_filename")
                digest = manifest.get("sha256")
                suffix = manifest.get("suffix")
                if (
                    not isinstance(filename, str)
                    or not isinstance(digest, str)
                    or not re.fullmatch(r"[0-9a-f]{64}", digest)
                    or suffix not in {".csv", ".tif", ".tiff"}
                    or filename != f"{digest}{suffix}"
                ):
                    raise ValueError("Unsafe artifact manifest reference")
                stored_path = ARTIFACT_INTAKE_PATH / filename
                if not stored_path.is_file():
                    integrity = "stored_file_missing"
                else:
                    integrity = (
                        "stored_bytes_match"
                        if hashlib.sha256(stored_path.read_bytes()).hexdigest() == digest
                        else "stored_bytes_mismatch"
                    )
                manifest["integrity_status"] = integrity
                records.append(manifest)
            except (OSError, ValueError, TypeError) as error:
                raise HTTPException(
                    status_code=500, detail="Unable to read artifact intake manifest"
                ) from error
    return {
        "count": len(records),
        "records": records,
        "available_profiles": PROFILES,
        "notice": "Uploads remain pending independent review. Structural inspection does not validate scientific suitability or promote the catalogue.",
    }


def _artifact_review_history(dataset_id: str) -> dict[str, Any]:
    """Read and verify immutable reviewer events for one artifact."""
    directory = ARTIFACT_REVIEW_PATH / dataset_id
    events: list[dict[str, Any]] = []
    previous_hash = "0" * 64
    if directory.exists():
        if not directory.is_dir() or directory.is_symlink():
            raise HTTPException(status_code=409, detail="Artifact review history path is invalid")
        for event_path in sorted(directory.glob("*.json")):
            try:
                event = json.loads(event_path.read_text(encoding="utf-8"))
                digest = event.pop("event_sha256")
                expected_name = f"{event.get('version', 0):08d}-{digest}.json"
                calculated = hashlib.sha256(
                    json.dumps(event, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest()
                if (
                    event_path.name != expected_name
                    or digest != calculated
                    or event.get("version") != len(events) + 1
                    or event.get("previous_event_sha256") != previous_hash
                    or event.get("dataset_id") != dataset_id
                ):
                    raise ValueError("Review event hash chain is inconsistent")
                event["event_sha256"] = digest
                events.append(event)
                previous_hash = digest
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
                raise HTTPException(
                    status_code=409, detail="Artifact review history failed integrity verification"
                ) from error
    return {
        "dataset_id": dataset_id,
        "verified": True,
        "current_version": len(events),
        "latest_event_sha256": previous_hash if events else None,
        "events": events,
        "notice": "Reviewer identity and roles are verified from a signed, short-lived deployment-issued token. The event hash chain is not a digital signature or trusted timestamp.",
    }


@app.get("/api/v1/data-intake/artifacts/{dataset_id}/reviews", tags=["data"])
def get_artifact_reviews(dataset_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}", dataset_id):
        raise HTTPException(status_code=422, detail="Invalid dataset_id")
    manifest_path = ARTIFACT_INTAKE_PATH / f"{dataset_id}.json"
    if not manifest_path.is_file():
        raise HTTPException(status_code=404, detail="Artifact dataset not found")
    with ARTIFACT_REVIEW_LOCK:
        return _artifact_review_history(dataset_id)


@app.post("/api/v1/data-intake/artifacts/{dataset_id}/reviews", status_code=201, tags=["data"])
def create_artifact_review(
    dataset_id: str,
    request: ArtifactReviewRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Append a role-authorized decision tied to exact artifact and evidence hashes."""
    principal = _supabase_identity_from_authorization(authorization)
    assert principal is not None
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}", dataset_id):
        raise HTTPException(status_code=422, detail="Invalid dataset_id")
    manifest_path = ARTIFACT_INTAKE_PATH / f"{dataset_id}.json"
    if not manifest_path.is_file():
        raise HTTPException(status_code=404, detail="Artifact dataset not found")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        filename = manifest.get("stored_filename")
        digest = manifest.get("sha256")
        if (
            not isinstance(filename, str)
            or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or filename != f"{digest}{manifest.get('suffix')}"
        ):
            raise ValueError("Unsafe artifact reference")
        stored_path = ARTIFACT_INTAKE_PATH / filename
        if not stored_path.is_file() or _file_sha256(stored_path) != digest:
            raise HTTPException(
                status_code=409, detail="Stored artifact bytes are missing or changed"
            )
        evidence_items = (
            manifest.get("grid_compatibility", {}).get("comparisons", [])
            if isinstance(manifest.get("grid_compatibility"), dict)
            else []
        )
        matching = [
            item.get("validation_evidence")
            for item in evidence_items
            if isinstance(item, dict)
            and isinstance(item.get("validation_evidence"), dict)
            and item["validation_evidence"].get("evidence_sha256") == request.evidence_sha256
        ]
        if len(matching) != 1:
            raise HTTPException(
                status_code=409, detail="Evidence snapshot is missing, stale or ambiguous"
            )
        evidence = matching[0]
        if not isinstance(evidence, dict):
            raise HTTPException(
                status_code=409, detail="Stored review evidence is malformed"
            )
        if (
            evidence.get("candidate", {}).get("dataset_id") != dataset_id
            or evidence.get("candidate", {}).get("sha256") != digest
            or request.candidate_sha256 != digest
            or evidence.get("evidence_status") != "screening_evidence_only"
            or evidence.get("approval_granted") is not False
        ):
            raise HTTPException(
                status_code=409, detail="Review request does not match the stored evidence snapshot"
            )
        submitter = manifest.get("submitted_by", "not_recorded")
        if manifest.get("submitter_identity_verified") is not True or submitter == "not_recorded":
            raise HTTPException(
                status_code=409,
                detail="A verified uploader identity is required before reviewer decisions",
            )
        if principal["subject"] == submitter:
            raise HTTPException(
                status_code=403,
                detail="Separation of duties: the uploader cannot review their own artifact",
            )
        if request.disposition == "approve_screening_evidence":
            if "artifact_approver" not in principal["roles"]:
                raise HTTPException(
                    status_code=403, detail="Approval requires the artifact_approver role"
                )
            profile_report = manifest.get("profile_report", {})
            if profile_report.get("status") == "hold":
                raise HTTPException(
                    status_code=409, detail="A held artifact cannot receive an approval disposition"
                )
        elif not ({"artifact_reviewer", "artifact_approver"} & set(principal["roles"])):
            raise HTTPException(
                status_code=403,
                detail="Review or revision decisions require the artifact_reviewer role",
            )
        with ARTIFACT_REVIEW_LOCK:
            history = _artifact_review_history(dataset_id)
            if request.expected_version != history["current_version"]:
                raise HTTPException(
                    status_code=409, detail="Review history changed; reload before submitting"
                )
            prior_same_evidence = [
                item
                for item in history["events"]
                if item.get("evidence_sha256") == request.evidence_sha256
            ]
            if request.disposition == "approve_screening_evidence" and not prior_same_evidence:
                raise HTTPException(
                    status_code=409,
                    detail="A reviewer must record an independent review before approval",
                )
            if (
                request.disposition == "approve_screening_evidence"
                and prior_same_evidence[-1].get("reviewer_subject") == principal["subject"]
            ):
                raise HTTPException(
                    status_code=403,
                    detail="The approver must differ from the previous reviewer of this evidence",
                )
            version = history["current_version"] + 1
            event = {
                "schema_version": "1.0",
                "dataset_id": dataset_id,
                "version": version,
                "reviewed_at_utc": datetime.now(UTC).isoformat(),
                "reviewer": principal["subject"],
                "reviewer_subject": principal["subject"],
                "reviewer_roles": principal["roles"],
                "identity_verified": True,
                "disposition": request.disposition,
                "reason": request.reason.strip(),
                "evidence_sha256": request.evidence_sha256,
                "candidate_sha256": digest,
                "reference_dataset_id": evidence.get("reference", {}).get("dataset_id"),
                "reference_sha256": evidence.get("reference", {}).get("sha256"),
                "intended_use": manifest.get("intended_use"),
                "previous_event_sha256": history["latest_event_sha256"] or "0" * 64,
            }
            event_digest = hashlib.sha256(
                json.dumps(event, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()
            persisted_event = {**event, "event_sha256": event_digest}
            directory = ARTIFACT_REVIEW_PATH / dataset_id
            directory.mkdir(parents=True, exist_ok=True)
            final_path = directory / f"{version:08d}-{event_digest}.json"
            temporary_path: Path | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", dir=directory, prefix=".review-", delete=False
                ) as handle:
                    temporary_path = Path(handle.name)
                    handle.write(json.dumps(persisted_event, indent=2) + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
                os.link(temporary_path, final_path)
            except FileExistsError as error:
                raise HTTPException(
                    status_code=409, detail="Review event already exists"
                ) from error
            except OSError as error:
                raise HTTPException(
                    status_code=500, detail="Unable to persist reviewer decision"
                ) from error
            finally:
                if temporary_path is not None:
                    temporary_path.unlink(missing_ok=True)
        return {
            "dataset_id": dataset_id,
            "version": version,
            "disposition": request.disposition,
            "event_sha256": event_digest,
            "verified": True,
            "catalogue_promoted": False,
            "scientific_approval_granted": False,
            "identity_verified": True,
            "reviewer_subject": principal["subject"],
            "reviewer_roles": principal["roles"],
            "notice": "The authenticated reviewer identity and assigned role are recorded. The disposition applies only to this screening-evidence snapshot and intended use; it does not establish scientific validity or source authenticity.",
        }
    except HTTPException:
        raise
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=500, detail="Unable to validate artifact review target"
        ) from error


def _supabase_admin_request(
    method: str, path: str, *, payload: dict[str, Any] | None = None
) -> Any:
    """Call Supabase Auth Admin API with a server-only secret key."""
    project_url = os.getenv(
        "HEATADAPT_SUPABASE_URL", "https://vkpurosmomfwuegsjfsz.supabase.co"
    ).rstrip("/")
    secret_key = os.getenv("HEATADAPT_SUPABASE_SERVICE_ROLE_KEY", "")
    parsed = urlparse(project_url)
    if parsed.scheme != "https" or not parsed.netloc or not secret_key:
        raise HTTPException(
            status_code=503,
            detail="Reviewer administration is not configured on the API service",
        )
    body = None if payload is None else json.dumps(payload, separators=(",", ":")).encode()
    request = Request(
        f"{project_url}/auth/v1/admin/{path.lstrip('/')}",
        data=body,
        headers={
            "apikey": secret_key,
            "Authorization": f"Bearer {secret_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method=method,
    )
    try:
        with urlopen(request, timeout=10) as response:
            raw = response.read()
            return json.loads(raw.decode("utf-8")) if raw else {}
    except HTTPError as error:
        if error.code in {400, 404}:
            raise HTTPException(
                status_code=error.code, detail="Supabase account request was rejected"
            ) from error
        if error.code in {401, 403}:
            raise HTTPException(
                status_code=503, detail="Supabase administrative credentials were rejected"
            ) from error
        raise HTTPException(
            status_code=503, detail="Supabase account administration is unavailable"
        ) from error
    except (URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=503, detail="Supabase account administration is temporarily unavailable"
        ) from error


def _admin_mfa_status(authorization: str | None) -> dict[str, Any]:
    """Read AAL from an Auth-validated JWT and verified factors from Auth Admin API."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="A Supabase Bearer session is required")
    token = authorization[7:].strip()
    segments = token.split(".")
    if len(segments) != 3:
        raise HTTPException(status_code=401, detail="Supabase access token is malformed")
    try:
        payload_segment = segments[1]
        payload_bytes = base64.urlsafe_b64decode(
            payload_segment + "=" * (-len(payload_segment) % 4)
        )
        claims = json.loads(payload_bytes.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=401, detail="Supabase access token claims are malformed"
        ) from error
    if not isinstance(claims, dict):
        raise HTTPException(status_code=401, detail="Supabase access token claims are invalid")

    # The identity verifier has already submitted this exact bearer token to
    # Supabase Auth /user, which validates its signature, expiry and session.
    aal = claims.get("aal", "aal1")
    if aal not in {"aal1", "aal2"}:
        raise HTTPException(status_code=401, detail="Supabase session assurance claim is invalid")
    user_id = claims.get("sub")
    try:
        user_id = str(uuid.UUID(user_id))
    except (ValueError, TypeError, AttributeError) as error:
        raise HTTPException(
            status_code=401, detail="Supabase access token subject is invalid"
        ) from error

    # Use the Auth Admin endpoint with the server-only service-role key.
    # The user-scoped REST path can be unavailable when the auth schema is
    # not exposed through PostgREST, even though Auth itself is healthy.
    factor_payload = _supabase_admin_request("GET", f"users/{user_id}/factors")
    factors = (
        factor_payload.get("factors")
        if isinstance(factor_payload, dict)
        else factor_payload
    )
    if not isinstance(factors, list):
        raise HTTPException(
            status_code=503, detail="Supabase returned an invalid MFA factor response"
        )
    verified = [
        factor
        for factor in factors
        if isinstance(factor, dict)
        and factor.get("status") == "verified"
        and factor.get("factor_type") in {"totp", "phone"}
    ]
    # Return only the identifiers and display metadata needed to recover an
    # incomplete enrollment in the browser. Never expose factor secrets.
    unverified = [
        {
            "id": factor["id"],
            "factor_type": factor["factor_type"],
            "friendly_name": factor.get("friendly_name"),
        }
        for factor in factors
        if isinstance(factor, dict)
        and factor.get("status") == "unverified"
        and factor.get("factor_type") in {"totp", "phone"}
        and isinstance(factor.get("id"), str)
        and factor["id"]
    ]
    return {
        "aal": aal,
        "aal2_verified": aal == "aal2",
        "has_verified_factor": bool(verified),
        "verified_factor_types": sorted({factor["factor_type"] for factor in verified}),
        "factor_count": len(verified),
        "unverified_factors": unverified,
    }

def _require_admin_mfa(authorization: str | None) -> dict[str, Any]:
    """Fail closed unless the current platform-admin session has verified MFA."""
    status = _admin_mfa_status(authorization)
    if status["aal"] != "aal2" or not status["has_verified_factor"]:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "admin_mfa_required",
                "message": "Platform administrator actions require a verified MFA factor and an aal2 session.",
                "aal": status["aal"],
                "has_verified_factor": status["has_verified_factor"],
                "next_step": "Enroll and verify an MFA factor, then refresh the Supabase session.",
            },
        )
    return status


def _validated_administrator_recovery_email(account: Any) -> str:
    """Validate the current privileged account before issuing or completing recovery."""
    if not isinstance(account, dict):
        raise HTTPException(status_code=502, detail="Supabase returned an invalid account record")
    metadata = account.get("app_metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    roles = metadata.get("heatadapt_roles", [])
    allowed_roles = {"platform_admin", "artifact_reviewer", "artifact_approver"}
    if (
        not isinstance(roles, list)
        or not roles
        or any(not isinstance(role, str) or role not in allowed_roles for role in roles)
    ):
        raise HTTPException(
            status_code=409, detail="The account no longer has an eligible administrator role"
        )
    email = account.get("email")
    if not isinstance(email, str) or not email.strip() or not account.get("email_confirmed_at"):
        raise HTTPException(
            status_code=409, detail="The administrator account has no confirmed recovery email"
        )
    if _supabase_account_is_currently_banned(account):
        raise HTTPException(
            status_code=409, detail="Suspended accounts must be reinstated before recovery"
        )
    return email.strip().lower()


def _supabase_account_is_currently_banned(account: dict[str, Any]) -> bool:
    """Return whether a Supabase account ban is still active; reject malformed status."""
    banned_until = account.get("banned_until")
    if banned_until is None:
        return False
    if not isinstance(banned_until, str) or not banned_until.strip():
        raise HTTPException(
            status_code=502, detail="Supabase returned an invalid account ban expiry"
        )
    try:
        expiry = datetime.fromisoformat(banned_until.replace("Z", "+00:00"))
        if expiry.tzinfo is None or expiry.utcoffset() is None:
            raise ValueError("Ban expiry must include a timezone")
    except ValueError as error:
        raise HTTPException(
            status_code=502, detail="Supabase returned an invalid account ban expiry"
        ) from error
    return expiry > datetime.now(UTC)


def _require_platform_admin(authorization: str | None) -> dict[str, Any]:
    principal = _supabase_identity_from_authorization(authorization)
    assert principal is not None
    if "platform_admin" not in principal["roles"]:
        raise HTTPException(status_code=403, detail="Platform administrator role required")
    principal["mfa"] = _require_admin_mfa(authorization)
    return principal


@app.get("/api/v1/admin/mfa/status", tags=["administration"])
def administrator_mfa_status(
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Return MFA readiness without requiring AAL2, so admins can complete setup."""
    principal = _supabase_identity_from_authorization(authorization)
    assert principal is not None
    if "platform_admin" not in principal["roles"]:
        raise HTTPException(status_code=403, detail="Platform administrator role required")
    status = _admin_mfa_status(authorization)
    return {
        "required": True,
        **status,
        "ready": status["aal"] == "aal2" and status["has_verified_factor"],
        "next_step": None
        if status["aal"] == "aal2" and status["has_verified_factor"]
        else "Enroll and verify an MFA factor, then refresh the Supabase session.",
    }


@app.get("/api/v1/admin/succession-requests", tags=["administration"])
def list_administrator_succession_requests(
    limit: int = 100,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """List recent succession proposals and their approval state."""
    _require_platform_admin(authorization)
    try:
        rows = list_succession_requests(limit=limit)
        return {"requests": rows, "returned": len(rows), "limit": limit}
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator succession storage is unavailable"
        ) from error


@app.post("/api/v1/admin/succession-requests", tags=["administration"], status_code=201)
def create_administrator_succession(
    request: AdministratorSuccessionCreateRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Propose a transfer from one current platform administrator to another account."""
    actor = _require_platform_admin(authorization)
    outgoing_id, incoming_id = str(request.outgoing_user_id), str(request.incoming_user_id)
    if outgoing_id == incoming_id:
        raise HTTPException(status_code=422, detail="Outgoing and incoming accounts must differ")
    try:
        outgoing = _supabase_admin_request("GET", f"users/{outgoing_id}")
        incoming = _supabase_admin_request("GET", f"users/{incoming_id}")
        if not isinstance(outgoing, dict) or not isinstance(incoming, dict):
            raise HTTPException(status_code=404, detail="A succession account was not found")
        if outgoing.get("id") != outgoing_id or incoming.get("id") != incoming_id:
            raise HTTPException(
                status_code=502,
                detail="Supabase returned an account identity which did not match the requested succession account",
            )
        outgoing_meta = outgoing.get("app_metadata")
        incoming_meta = incoming.get("app_metadata")
        outgoing_meta = outgoing_meta if isinstance(outgoing_meta, dict) else {}
        incoming_meta = incoming_meta if isinstance(incoming_meta, dict) else {}
        outgoing_roles = outgoing_meta.get("heatadapt_roles", [])
        incoming_roles = incoming_meta.get("heatadapt_roles", [])
        allowed_admin_roles = {"platform_admin", "artifact_reviewer", "artifact_approver"}
        if (
            not isinstance(outgoing_roles, list)
            or any(
                not isinstance(role, str) or role not in allowed_admin_roles
                for role in outgoing_roles
            )
            or "platform_admin" not in outgoing_roles
        ):
            raise HTTPException(
                status_code=409, detail="Outgoing account is not a valid platform administrator"
            )
        if not isinstance(incoming_roles, list) or any(
            not isinstance(role, str) or role not in allowed_admin_roles for role in incoming_roles
        ):
            raise HTTPException(status_code=409, detail="Incoming account role metadata is invalid")
        if "platform_admin" in incoming_roles:
            raise HTTPException(
                status_code=409, detail="Incoming account is already a platform administrator"
            )
        if not incoming.get("email_confirmed_at"):
            raise HTTPException(
                status_code=409, detail="Incoming account must have a confirmed email"
            )
        if _supabase_account_is_currently_banned(incoming) or _supabase_account_is_currently_banned(
            outgoing
        ):
            raise HTTPException(
                status_code=409, detail="Banned accounts cannot participate in succession"
            )
        outgoing_state = get_account_state(outgoing_id)
        incoming_state = get_account_state(incoming_id)
        if (
            outgoing_state.get("status") == "suspended"
            or incoming_state.get("status") == "suspended"
        ):
            raise HTTPException(
                status_code=409, detail="Suspended accounts cannot participate in succession"
            )
        created = create_succession_request(
            outgoing_subject=outgoing_id,
            incoming_subject=incoming_id,
            actor_subject=actor["subject"],
            reason=request.reason.strip(),
            expires_at=datetime.now(UTC) + timedelta(hours=request.expires_in_hours),
            validate_participants=lambda: _validate_succession_participants(
                outgoing_id, incoming_id, actor["subject"]
            ),
        )
        return {
            "succession": created,
            "message": "Succession proposed. Two independent platform administrators must approve before execution.",
        }
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator succession storage is unavailable"
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/v1/admin/succession-requests/{succession_id}", tags=["administration"])
def read_administrator_succession(
    succession_id: uuid.UUID,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    _require_platform_admin(authorization)
    try:
        return {"succession": get_succession_request(succession_id)}
    except AdminGovernanceNotFound as error:
        raise HTTPException(status_code=404, detail="Succession request was not found") from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator succession storage is unavailable"
        ) from error


@app.post("/api/v1/admin/succession-requests/{succession_id}/approve", tags=["administration"])
def approve_administrator_succession(
    succession_id: uuid.UUID,
    request: AdministratorSuccessionApproveRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    actor = _require_platform_admin(authorization)

    def validate_current_approver() -> None:
        account = _supabase_admin_request("GET", f"users/{actor['subject']}")
        if not isinstance(account, dict) or account.get("id") != actor["subject"]:
            raise HTTPException(
                status_code=502, detail="Supabase returned an invalid approver account"
            )
        metadata = account.get("app_metadata")
        roles = metadata.get("heatadapt_roles", []) if isinstance(metadata, dict) else None
        allowed_roles = {"platform_admin", "artifact_reviewer", "artifact_approver"}
        if (
            not isinstance(roles, list)
            or any(not isinstance(role, str) or role not in allowed_roles for role in roles)
            or "platform_admin" not in roles
        ):
            raise HTTPException(
                status_code=403,
                detail="Current platform administrator authority is required to approve succession",
            )
        if _supabase_account_is_currently_banned(account):
            raise HTTPException(status_code=403, detail="Banned accounts cannot approve succession")
        current_state = get_account_state(actor["subject"])
        if current_state.get("status") == "suspended":
            raise HTTPException(
                status_code=403, detail="Suspended accounts cannot approve succession"
            )

    try:
        approved = approve_succession_request(
            succession_id,
            expected_version=request.expected_version,
            approver_subject=actor["subject"],
            validate_approver=validate_current_approver,
        )
        return {
            "succession": approved,
            "message": "Approval recorded. A second distinct administrator approval is required."
            if approved["status"] != "approved"
            else "Two independent approvals recorded. The outgoing administrator or requester must execute the transfer.",
        }
    except AdminGovernanceNotFound as error:
        raise HTTPException(status_code=404, detail="Succession request was not found") from error
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator succession storage is unavailable"
        ) from error


@app.post("/api/v1/admin/succession-requests/{succession_id}/complete", tags=["administration"])
def _validate_recovery_issuance(
    actor_subject: str,
    target_subject: str,
    expected_email: str,
) -> None:
    """Revalidate recovery issuer and target while the governance lock is held."""
    _revalidate_platform_admin_subject(actor_subject)
    target = _supabase_admin_request("GET", f"users/{target_subject}")
    if not isinstance(target, dict) or target.get("id") != target_subject:
        raise HTTPException(
            status_code=409, detail="Recovery target account changed before token issuance"
        )
    current_email = _validated_administrator_recovery_email(target)
    if current_email != expected_email:
        raise HTTPException(
            status_code=409, detail="Recovery target email changed before token issuance"
        )
    if get_account_state(target_subject).get("status") == "suspended":
        raise HTTPException(
            status_code=409, detail="Suspended accounts must be reinstated before recovery"
        )


def _validate_succession_participants(
    outgoing_subject: str,
    incoming_subject: str,
    actor_subject: str,
) -> None:
    """Recheck all succession participants while the governance lock is held."""
    _revalidate_platform_admin_subject(actor_subject)
    outgoing = _supabase_admin_request("GET", f"users/{outgoing_subject}")
    incoming = _supabase_admin_request("GET", f"users/{incoming_subject}")
    if (
        not isinstance(outgoing, dict)
        or outgoing.get("id") != outgoing_subject
        or not isinstance(incoming, dict)
        or incoming.get("id") != incoming_subject
    ):
        raise HTTPException(
            status_code=409, detail="Succession account records changed before proposal creation"
        )
    allowed_roles = {"platform_admin", "artifact_reviewer", "artifact_approver"}
    outgoing_metadata = outgoing.get("app_metadata")
    incoming_metadata = incoming.get("app_metadata")
    outgoing_roles = (
        outgoing_metadata.get("heatadapt_roles", [])
        if isinstance(outgoing_metadata, dict)
        else None
    )
    incoming_roles = (
        incoming_metadata.get("heatadapt_roles", [])
        if isinstance(incoming_metadata, dict)
        else None
    )
    if (
        not isinstance(outgoing_roles, list)
        or any(not isinstance(role, str) or role not in allowed_roles for role in outgoing_roles)
        or "platform_admin" not in outgoing_roles
    ):
        raise HTTPException(
            status_code=409, detail="Outgoing account is no longer a valid platform administrator"
        )
    if (
        not isinstance(incoming_roles, list)
        or any(not isinstance(role, str) or role not in allowed_roles for role in incoming_roles)
        or "platform_admin" in incoming_roles
    ):
        raise HTTPException(
            status_code=409, detail="Incoming account role metadata is no longer eligible"
        )
    if not incoming.get("email_confirmed_at"):
        raise HTTPException(status_code=409, detail="Incoming account email is no longer confirmed")
    if _supabase_account_is_currently_banned(outgoing) or _supabase_account_is_currently_banned(
        incoming
    ):
        raise HTTPException(
            status_code=409, detail="Banned accounts cannot participate in succession"
        )
    if (
        get_account_state(outgoing_subject).get("status") == "suspended"
        or get_account_state(incoming_subject).get("status") == "suspended"
    ):
        raise HTTPException(
            status_code=409, detail="Suspended accounts cannot participate in succession"
        )


def _revalidate_platform_admin_subject(subject: str) -> None:
    """Refresh an administrator's authority and governance status before a write."""
    account = _supabase_admin_request("GET", f"users/{subject}")
    if not isinstance(account, dict) or account.get("id") != subject:
        raise HTTPException(
            status_code=409, detail="Administrator account changed before the succession decision"
        )
    metadata = account.get("app_metadata")
    roles = metadata.get("heatadapt_roles", []) if isinstance(metadata, dict) else None
    allowed_roles = {"platform_admin", "artifact_reviewer", "artifact_approver"}
    if (
        not isinstance(roles, list)
        or any(not isinstance(role, str) or role not in allowed_roles for role in roles)
        or "platform_admin" not in roles
    ):
        raise HTTPException(
            status_code=403, detail="Current platform administrator authority is required"
        )
    if _supabase_account_is_currently_banned(account):
        raise HTTPException(
            status_code=403, detail="Banned accounts cannot make succession decisions"
        )
    if get_account_state(subject).get("status") == "suspended":
        raise HTTPException(
            status_code=403, detail="Suspended accounts cannot make succession decisions"
        )


def _validate_current_succession_approvers(
    succession: dict[str, Any],
    allowed_admin_roles: set[str],
) -> None:
    """Require both recorded approvers to retain active platform-admin authority."""
    approvers = {
        succession.get("first_approver"),
        succession.get("second_approver"),
    }
    if len(approvers) != 2 or any(
        not isinstance(subject, str) or not subject for subject in approvers
    ):
        raise HTTPException(status_code=409, detail="Succession approval records are incomplete")
    for approver_subject in approvers:
        if not isinstance(approver_subject, str) or not approver_subject:
            raise HTTPException(status_code=409, detail="Succession approver identity is invalid")
        approver = _supabase_admin_request("GET", f"users/{approver_subject}")
        if not isinstance(approver, dict) or approver.get("id") != approver_subject:
            raise HTTPException(
                status_code=409, detail="A succession approver account is unavailable"
            )
        metadata = approver.get("app_metadata")
        roles = metadata.get("heatadapt_roles", []) if isinstance(metadata, dict) else None
        if (
            not isinstance(roles, list)
            or any(not isinstance(role, str) or role not in allowed_admin_roles for role in roles)
            or "platform_admin" not in roles
        ):
            raise HTTPException(
                status_code=409,
                detail="A succession approver no longer has platform administrator authority",
            )
        if _supabase_account_is_currently_banned(approver):
            raise HTTPException(
                status_code=409, detail="Banned accounts cannot validate succession approvals"
            )
        if get_account_state(approver_subject).get("status") == "suspended":
            raise HTTPException(
                status_code=409, detail="Suspended accounts cannot validate succession approvals"
            )


def complete_administrator_succession(
    succession_id: uuid.UUID,
    request: AdministratorSuccessionCompleteRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    actor = _require_platform_admin(authorization)
    try:
        succession = get_succession_request(succession_id)
        outgoing_id, incoming_id = succession["outgoing_subject"], succession["incoming_subject"]
        outgoing = _supabase_admin_request("GET", f"users/{outgoing_id}")
        incoming = _supabase_admin_request("GET", f"users/{incoming_id}")
        if not isinstance(outgoing, dict) or not isinstance(incoming, dict):
            raise HTTPException(status_code=404, detail="A succession account was not found")
        outgoing_meta = outgoing.get("app_metadata")
        incoming_meta = incoming.get("app_metadata")
        outgoing_meta = outgoing_meta if isinstance(outgoing_meta, dict) else {}
        incoming_meta = incoming_meta if isinstance(incoming_meta, dict) else {}
        outgoing_roles = outgoing_meta.get("heatadapt_roles", [])
        incoming_roles = incoming_meta.get("heatadapt_roles", [])
        allowed_admin_roles = {"platform_admin", "artifact_reviewer", "artifact_approver"}
        if (
            not isinstance(outgoing_roles, list)
            or any(
                not isinstance(role, str) or role not in allowed_admin_roles
                for role in outgoing_roles
            )
            or "platform_admin" not in outgoing_roles
        ):
            raise HTTPException(
                status_code=409, detail="Outgoing administrator role changed after proposal"
            )
        if not isinstance(incoming_roles, list) or any(
            not isinstance(role, str) or role not in allowed_admin_roles for role in incoming_roles
        ):
            raise HTTPException(
                status_code=409, detail="Incoming administrator role metadata is invalid"
            )
        if "platform_admin" in incoming_roles:
            raise HTTPException(
                status_code=409,
                detail="Incoming account already has platform administrator authority",
            )
        if _supabase_account_is_currently_banned(incoming) or _supabase_account_is_currently_banned(
            outgoing
        ):
            raise HTTPException(
                status_code=409, detail="Banned accounts cannot complete succession"
            )
        if not incoming.get("email_confirmed_at"):
            raise HTTPException(
                status_code=409, detail="Incoming account email is no longer confirmed"
            )
        if (
            get_account_state(outgoing_id).get("status") == "suspended"
            or get_account_state(incoming_id).get("status") == "suspended"
        ):
            raise HTTPException(
                status_code=409, detail="Suspended accounts cannot complete succession"
            )

        def update_auth(outgoing_subject: str, incoming_subject: str) -> None:
            # Refresh both Auth records inside the governance transaction. The
            # shared database lock prevents concurrent account-state changes.
            current_outgoing = _supabase_admin_request("GET", f"users/{outgoing_subject}")
            current_incoming = _supabase_admin_request("GET", f"users/{incoming_subject}")
            if (
                not isinstance(current_outgoing, dict)
                or current_outgoing.get("id") != outgoing_subject
                or not isinstance(current_incoming, dict)
                or current_incoming.get("id") != incoming_subject
            ):
                raise HTTPException(
                    status_code=409, detail="Succession account records changed before execution"
                )
            outgoing_latest_meta = current_outgoing.get("app_metadata")
            incoming_latest_meta = current_incoming.get("app_metadata")
            if not isinstance(outgoing_latest_meta, dict) or not isinstance(
                incoming_latest_meta, dict
            ):
                raise HTTPException(status_code=409, detail="Succession role metadata is invalid")
            outgoing_latest_roles = outgoing_latest_meta.get("heatadapt_roles", [])
            incoming_latest_roles = incoming_latest_meta.get("heatadapt_roles", [])
            if (
                not isinstance(outgoing_latest_roles, list)
                or any(
                    not isinstance(role, str) or role not in allowed_admin_roles
                    for role in outgoing_latest_roles
                )
                or set(outgoing_latest_roles) != set(outgoing_roles)
                or "platform_admin" not in outgoing_latest_roles
            ):
                raise HTTPException(
                    status_code=409, detail="Outgoing administrator roles changed before execution"
                )
            if (
                not isinstance(incoming_latest_roles, list)
                or any(
                    not isinstance(role, str) or role not in allowed_admin_roles
                    for role in incoming_latest_roles
                )
                or set(incoming_latest_roles) != set(incoming_roles)
                or "platform_admin" in incoming_latest_roles
            ):
                raise HTTPException(
                    status_code=409, detail="Incoming account roles changed before execution"
                )
            if not current_incoming.get("email_confirmed_at"):
                raise HTTPException(
                    status_code=409, detail="Incoming account email is no longer confirmed"
                )
            if _supabase_account_is_currently_banned(
                current_incoming
            ) or _supabase_account_is_currently_banned(current_outgoing):
                raise HTTPException(
                    status_code=409, detail="Banned accounts cannot complete succession"
                )
            if (
                get_account_state(outgoing_subject).get("status") == "suspended"
                or get_account_state(incoming_subject).get("status") == "suspended"
            ):
                raise HTTPException(
                    status_code=409, detail="Suspended accounts cannot complete succession"
                )
            _validate_current_succession_approvers(succession, allowed_admin_roles)
            # Grant first to avoid leaving the service without an administrator.
            _supabase_admin_request(
                "PUT",
                f"users/{incoming_subject}",
                payload={
                    "app_metadata": {
                        **incoming_latest_meta,
                        "heatadapt_roles": sorted(set(incoming_latest_roles) | {"platform_admin"}),
                    }
                },
            )
            _supabase_admin_request(
                "PUT",
                f"users/{outgoing_subject}",
                payload={
                    "app_metadata": {
                        **outgoing_latest_meta,
                        "heatadapt_roles": sorted(set(outgoing_latest_roles) - {"platform_admin"}),
                    }
                },
            )

        completed = complete_succession_with_auth_update(
            succession_id,
            expected_version=request.expected_version,
            actor_subject=actor["subject"],
            update_auth=update_auth,
        )
        return {
            "succession": completed,
            "message": "Administrator authority transferred. Both users should refresh their sessions.",
        }
    except AdminGovernanceNotFound as error:
        raise HTTPException(status_code=404, detail="Succession request was not found") from error
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator succession storage is unavailable"
        ) from error


@app.post("/api/v1/admin/succession-requests/{succession_id}/reject", tags=["administration"])
def reject_administrator_succession(
    succession_id: uuid.UUID,
    request: AdministratorSuccessionDecisionRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    actor = _require_platform_admin(authorization)
    try:
        result = transition_succession_request(
            succession_id,
            expected_version=request.expected_version,
            new_status="rejected",
            actor_subject=actor["subject"],
            reason=request.reason.strip(),
            validate_actor=lambda: _revalidate_platform_admin_subject(actor["subject"]),
        )
        return {"succession": result}
    except AdminGovernanceNotFound as error:
        raise HTTPException(status_code=404, detail="Succession request was not found") from error
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator succession storage is unavailable"
        ) from error


@app.post("/api/v1/admin/succession-requests/{succession_id}/expire", tags=["administration"])
def expire_administrator_succession(
    succession_id: uuid.UUID,
    request: AdministratorSuccessionDecisionRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Mark an overdue succession proposal expired."""
    actor = _require_platform_admin(authorization)
    try:
        result = transition_succession_request(
            succession_id,
            expected_version=request.expected_version,
            new_status="expired",
            actor_subject=actor["subject"],
            reason=request.reason.strip(),
            validate_actor=lambda: _revalidate_platform_admin_subject(actor["subject"]),
        )
        return {"succession": result}
    except AdminGovernanceNotFound as error:
        raise HTTPException(status_code=404, detail="Succession request was not found") from error
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator succession storage is unavailable"
        ) from error


@app.post("/api/v1/admin/succession-requests/{succession_id}/cancel", tags=["administration"])
def cancel_administrator_succession(
    succession_id: uuid.UUID,
    request: AdministratorSuccessionDecisionRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    actor = _require_platform_admin(authorization)
    try:
        result = transition_succession_request(
            succession_id,
            expected_version=request.expected_version,
            new_status="cancelled",
            actor_subject=actor["subject"],
            reason=request.reason.strip(),
            validate_actor=lambda: _revalidate_platform_admin_subject(actor["subject"]),
        )
        return {"succession": result}
    except AdminGovernanceNotFound as error:
        raise HTTPException(status_code=404, detail="Succession request was not found") from error
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator succession storage is unavailable"
        ) from error


@app.get("/api/v1/admin/recovery-requests", tags=["administration"])
def list_administrator_recovery_requests(
    limit: int = 100,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """List recent recovery request metadata; token material is never returned."""
    _require_platform_admin(authorization)
    try:
        rows = list_recovery_requests(limit=limit)
        return {"requests": rows, "returned": len(rows), "limit": limit}
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator recovery storage is unavailable"
        ) from error


@app.post("/api/v1/admin/recovery-requests", tags=["administration"], status_code=201)
def initiate_administrator_recovery(
    request: AdministratorRecoveryInitiateRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Create a short-lived recovery token for an existing administrator account."""
    actor = _require_platform_admin(authorization)
    try:
        target = _supabase_admin_request("GET", f"users/{request.user_id}")
        if not isinstance(target, dict):
            raise HTTPException(
                status_code=502, detail="Supabase returned an invalid account record"
            )
        email = _validated_administrator_recovery_email(target)
        state = get_account_state(str(request.user_id))
        if state.get("status") == "suspended":
            raise HTTPException(
                status_code=409, detail="Suspended accounts must be reinstated before recovery"
            )
        raw_token = secrets.token_urlsafe(48)
        expires_at = datetime.now(UTC) + timedelta(minutes=30)
        recovery = create_recovery_request(
            auth_subject=str(request.user_id),
            email=email,
            raw_token=raw_token,
            expires_at=expires_at,
            request_context={
                "created_by": actor["subject"],
                "reason": request.reason.strip(),
                "delivery": "manual_verified_out_of_band",
            },
            validate_request=lambda: _validate_recovery_issuance(
                actor["subject"], str(request.user_id), email
            ),
        )
        return {
            "recovery": recovery,
            "recovery_token": raw_token,
            "token_disclosure": "Shown once. Deliver only to the account's previously confirmed email through a verified out-of-band channel.",
            "expires_at": expires_at.isoformat(),
        }
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator recovery storage is unavailable"
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/v1/admin/recovery-requests/verify", tags=["administration"])
def verify_administrator_recovery(
    request: AdministratorRecoveryVerifyRequest,
) -> dict[str, Any]:
    """Verify possession of the one-time recovery token and registered email."""
    try:
        recovery = get_recovery_request_by_token(request.recovery_token)
        if recovery["normalized_email"] != request.email.strip().lower():
            raise HTTPException(status_code=404, detail="Recovery proof is invalid")
        if recovery["status"] != "pending":
            raise HTTPException(
                status_code=409, detail="Recovery proof has already been used or revoked"
            )
        if recovery["expires_at"] <= datetime.now(UTC):
            transition_recovery_request(
                recovery["recovery_id"],
                expected_version=recovery["version"],
                new_status="expired",
                actor_subject="system:recovery-expiry",
                reason="Recovery verification token expired",
            )
            raise HTTPException(status_code=410, detail="Recovery proof has expired")
        verified = transition_recovery_request(
            recovery["recovery_id"],
            expected_version=recovery["version"],
            new_status="verified",
            actor_subject=f"recovery-email-proof:{recovery['auth_subject']}",
            reason="One-time recovery token and registered email verified",
        )
        return {
            "recovery": verified,
            "message": "Email proof verified. Submit the same token and registered email with a new password to complete recovery.",
        }
    except AdminGovernanceNotFound as error:
        raise HTTPException(status_code=404, detail="Recovery proof is invalid") from error
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator recovery storage is unavailable"
        ) from error


@app.post("/api/v1/admin/recovery-requests/complete", tags=["administration"])
def complete_administrator_recovery(
    request: AdministratorRecoveryCompleteRequest,
) -> dict[str, Any]:
    """Set a new password after one-time recovery proof has been verified."""
    try:
        recovery = get_recovery_request_by_token(request.recovery_token)
        if recovery["normalized_email"] != request.email.strip().lower():
            raise HTTPException(status_code=404, detail="Recovery proof is invalid")
        if recovery["status"] != "verified":
            raise HTTPException(
                status_code=409,
                detail="Recovery proof has not been verified or is no longer actionable",
            )
        if recovery["expires_at"] <= datetime.now(UTC):
            transition_recovery_request(
                recovery["recovery_id"],
                expected_version=recovery["version"],
                new_status="expired",
                actor_subject="system:recovery-expiry",
                reason="Verified recovery token expired before completion",
            )
            raise HTTPException(status_code=410, detail="Recovery proof has expired")
        subject = recovery["auth_subject"]
        state = get_account_state(subject)
        if state.get("status") == "suspended":
            raise HTTPException(
                status_code=403, detail="Suspended administrator accounts cannot complete recovery"
            )
        target = _supabase_admin_request("GET", f"users/{subject}")
        current_email = _validated_administrator_recovery_email(target)
        if current_email != recovery["normalized_email"]:
            raise HTTPException(
                status_code=409,
                detail="The registered account identity no longer matches the recovery request",
            )

        def update_password() -> None:
            # Recheck account eligibility while the shared governance lock is held.
            # A suspension or role change cannot race this password update.
            current_state = get_account_state(subject)
            if current_state.get("status") == "suspended":
                raise HTTPException(
                    status_code=403,
                    detail="Suspended administrator accounts cannot complete recovery",
                )
            current_account = _supabase_admin_request("GET", f"users/{subject}")
            if not isinstance(current_account, dict) or current_account.get("id") != subject:
                raise HTTPException(
                    status_code=502, detail="Supabase returned an invalid recovery account"
                )
            current_email = _validated_administrator_recovery_email(current_account)
            if current_email != recovery["normalized_email"]:
                raise HTTPException(
                    status_code=409,
                    detail="The registered account identity no longer matches the recovery request",
                )
            _supabase_admin_request(
                "PUT",
                f"users/{subject}",
                payload={"password": request.new_password},
            )

        completed = complete_recovery_with_auth_update(
            recovery["recovery_id"],
            expected_version=recovery["version"],
            actor_subject=f"recovery:{subject}",
            reason="Account password reset after verified one-time recovery proof",
            update_auth=update_password,
        )
        return {
            "recovery": completed,
            "message": "Password updated. Sign in again. Existing sessions are not guaranteed to be revoked by the password update.",
        }
    except AdminGovernanceNotFound as error:
        raise HTTPException(status_code=404, detail="Recovery proof is invalid") from error
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator recovery storage is unavailable"
        ) from error


@app.post("/api/v1/admin/recovery-requests/{recovery_id}/revoke", tags=["administration"])
def revoke_administrator_recovery(
    recovery_id: uuid.UUID,
    request: AdministratorRecoveryRevokeRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Revoke a pending or verified recovery request."""
    actor = _require_platform_admin(authorization)
    try:
        recovery = transition_recovery_request(
            recovery_id,
            expected_version=request.expected_version,
            new_status="revoked",
            actor_subject=actor["subject"],
            reason=request.reason.strip(),
            validate_actor=lambda: _revalidate_platform_admin_subject(actor["subject"]),
        )
        return {"recovery": recovery}
    except AdminGovernanceNotFound as error:
        raise HTTPException(status_code=404, detail="Recovery request was not found") from error
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator recovery storage is unavailable"
        ) from error


@app.get("/api/v1/admin/accounts/{user_id}/state", tags=["administration"])
def get_administrator_account_state(
    user_id: uuid.UUID,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Return durable suspension state and version for an Auth account."""
    _require_platform_admin(authorization)
    try:
        state = get_account_state(str(user_id))
        return {"account": state}
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator governance storage is unavailable"
        ) from error


def _fresh_governance_account_metadata(
    auth_subject: str,
    expected_email: str,
    expected_roles: list[str],
) -> dict[str, Any]:
    """Fetch current Auth metadata and reject account or role changes since the initial read."""
    account = _supabase_admin_request("GET", f"users/{auth_subject}")
    if not isinstance(account, dict) or account.get("id") != auth_subject:
        raise HTTPException(status_code=502, detail="Supabase returned an invalid account record")
    email = account.get("email")
    if not isinstance(email, str) or email.strip().lower() != expected_email.strip().lower():
        raise HTTPException(
            status_code=409, detail="The account email changed during the governance operation"
        )
    metadata = account.get("app_metadata")
    if not isinstance(metadata, dict):
        raise HTTPException(status_code=409, detail="The target account role metadata is invalid")
    roles = metadata.get("heatadapt_roles", [])
    allowed_roles = {"artifact_reviewer", "artifact_approver", "platform_admin"}
    if not isinstance(roles, list) or any(
        not isinstance(role, str) or role not in allowed_roles for role in roles
    ):
        raise HTTPException(status_code=409, detail="The target account role metadata is invalid")
    if set(roles) != set(expected_roles):
        raise HTTPException(
            status_code=409,
            detail="The target account roles changed during the governance operation",
        )
    return metadata


def _assert_another_active_platform_admin(target_subject: str) -> None:
    """Fail closed unless another currently active platform administrator exists."""
    remaining = 0
    for page in range(1, 1001):
        page_result = _supabase_admin_request("GET", f"users?page={page}&per_page=100")
        page_users = page_result.get("users", []) if isinstance(page_result, dict) else None
        if not isinstance(page_users, list):
            raise HTTPException(status_code=502, detail="Supabase returned an invalid account list")
        for account in page_users:
            if not isinstance(account, dict) or not isinstance(account.get("id"), str):
                raise HTTPException(
                    status_code=502, detail="Supabase returned an invalid account record"
                )
            if account["id"] == target_subject:
                continue
            account_metadata = account.get("app_metadata")
            if not isinstance(account_metadata, dict):
                raise HTTPException(
                    status_code=502, detail="Supabase returned invalid account role metadata"
                )
            account_roles = account_metadata.get("heatadapt_roles", [])
            if not isinstance(account_roles, list):
                raise HTTPException(
                    status_code=502, detail="Supabase returned invalid account role metadata"
                )
            if "platform_admin" not in account_roles:
                continue
            state = get_account_state(account["id"])
            if state.get("status") != "suspended" and not _supabase_account_is_currently_banned(
                account
            ):
                remaining += 1
        if len(page_users) < 100:
            break
    else:
        raise HTTPException(
            status_code=503, detail="Unable to verify the complete platform administrator roster"
        )
    if remaining < 1:
        raise HTTPException(
            status_code=409, detail="The last active platform administrator cannot be suspended"
        )


@app.post("/api/v1/admin/accounts/{user_id}/suspend", tags=["administration"])
def suspend_administrator_account(
    user_id: uuid.UUID,
    request: AdministratorAccountStateRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Suspend an administrator account, remove roles and apply a Supabase ban."""
    actor = _require_platform_admin(authorization)
    target_subject = str(user_id)
    if target_subject == actor["subject"]:
        raise HTTPException(
            status_code=409, detail="You cannot suspend your own platform administrator account"
        )
    try:
        target = _supabase_admin_request("GET", f"users/{target_subject}")
        if not isinstance(target, dict):
            raise HTTPException(
                status_code=502, detail="Supabase returned an invalid account record"
            )
        metadata = target.get("app_metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        roles = metadata.get("heatadapt_roles", [])
        allowed_roles = {"artifact_reviewer", "artifact_approver", "platform_admin"}
        if (
            not isinstance(roles, list)
            or not roles
            or any(not isinstance(role, str) or role not in allowed_roles for role in roles)
        ):
            raise HTTPException(
                status_code=409, detail="The target account has no valid administrator roles"
            )
        if "platform_admin" in roles:
            _assert_another_active_platform_admin(target_subject)

        def update_auth(new_status: str, restored_roles: list[str]) -> None:
            if new_status == "suspended" and "platform_admin" in roles:
                # The transition store holds a transaction advisory lock here.
                _assert_another_active_platform_admin(target_subject)
            current_metadata = _fresh_governance_account_metadata(
                target_subject, str(target.get("email") or ""), roles
            )
            next_metadata = {
                **current_metadata,
                "heatadapt_roles": restored_roles,
                "heatadapt_account_suspended": new_status == "suspended",
            }
            _supabase_admin_request(
                "PUT",
                f"users/{target_subject}",
                payload={
                    "app_metadata": next_metadata,
                    "ban_duration": "876000h" if new_status == "suspended" else "none",
                },
            )

        state = transition_account_state_with_auth_update(
            target_subject,
            email=str(target.get("email") or ""),
            status="suspended",
            actor_subject=actor["subject"],
            reason=request.reason.strip(),
            roles_before_suspension=roles,
            update_auth=update_auth,
            expected_version=request.expected_version,
        )
        return {
            "account": state,
            "message": "Account suspended. Existing access tokens remain valid until expiry, but authenticated API requests are denied by the account-state check.",
        }
    except AdminGovernanceNotFound as error:
        raise HTTPException(
            status_code=404, detail="Administrator account was not found"
        ) from error
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator governance storage is unavailable"
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/v1/admin/accounts/{user_id}/reinstate", tags=["administration"])
def reinstate_administrator_account(
    user_id: uuid.UUID,
    request: AdministratorAccountStateRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Reinstate an account and restore its saved roles and Supabase sign-in."""
    actor = _require_platform_admin(authorization)
    target_subject = str(user_id)
    try:
        target = _supabase_admin_request("GET", f"users/{target_subject}")
        if not isinstance(target, dict):
            raise HTTPException(
                status_code=502, detail="Supabase returned an invalid account record"
            )
        metadata = target.get("app_metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        current_roles = metadata.get("heatadapt_roles", [])
        if not isinstance(current_roles, list) or any(
            not isinstance(role, str) for role in current_roles
        ):
            raise HTTPException(
                status_code=409, detail="The target account role metadata is invalid"
            )

        def update_auth(new_status: str, restored_roles: list[str]) -> None:
            current_metadata = _fresh_governance_account_metadata(
                target_subject, str(target.get("email") or ""), []
            )
            _supabase_admin_request(
                "PUT",
                f"users/{target_subject}",
                payload={
                    "app_metadata": {
                        **current_metadata,
                        "heatadapt_roles": restored_roles,
                        "heatadapt_account_suspended": False,
                    },
                    "ban_duration": "none",
                },
            )

        state = transition_account_state_with_auth_update(
            target_subject,
            email=str(target.get("email") or ""),
            status="active",
            actor_subject=actor["subject"],
            reason=request.reason.strip(),
            roles_before_suspension=current_roles,
            update_auth=update_auth,
            expected_version=request.expected_version,
        )
        return {
            "account": state,
            "message": "Account reinstated. The user must refresh or sign in again to receive restored roles.",
        }
    except AdminGovernanceNotFound as error:
        raise HTTPException(
            status_code=404, detail="Administrator account was not found"
        ) from error
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator governance storage is unavailable"
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/v1/admin/invitations", tags=["administration"], status_code=201)
def create_administrator_invitation(
    request: AdministratorInvitationCreateRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Create a digest-only, time-limited invitation for permitted artifact roles."""
    actor = _require_platform_admin(authorization)
    try:
        expire_due_invitations(limit=200, actor_subject="system:invitation-expiry")
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator invitation storage is unavailable"
        ) from error
    audit_status = read_reviewer_role_audit()
    if not audit_status["verified"]:
        raise HTTPException(
            status_code=409,
            detail="Administrator audit history must be repaired before invitations are created",
        )
    token = secrets.token_urlsafe(48)
    expires_at = datetime.now(UTC) + timedelta(hours=request.expires_in_hours)
    try:
        invitation = create_invitation(
            email=request.email,
            roles=request.roles,
            raw_token=token,
            actor_subject=actor["subject"],
            expires_at=expires_at,
            validate_actor=lambda: _revalidate_platform_admin_subject(actor["subject"]),
        )
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator invitation storage is unavailable"
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "invitation": invitation,
        "invitation_token": token,
        "token_disclosure": "This token is shown once. Copy it into the approved invitation delivery channel.",
        "acceptance_path": "/admin/invitations/accept",
    }


@app.post("/api/v1/admin/invitations/expire-due", tags=["administration"])
def expire_due_administrator_invitations(
    authorization: Annotated[str | None, Header()] = None,
    limit: int = 200,
) -> dict[str, Any]:
    """Run a bounded expiry sweep; also suitable for a protected scheduler call."""
    actor = _require_platform_admin(authorization)
    try:
        return expire_due_invitations(limit=limit, actor_subject=actor["subject"])
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator invitation storage is unavailable"
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/v1/admin/invitations/{invitation_id}/revoke", tags=["administration"])
def revoke_administrator_invitation(
    invitation_id: uuid.UUID,
    request: AdministratorInvitationRevokeRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Revoke a pending invitation and record the administrator's reason."""
    actor = _require_platform_admin(authorization)
    try:
        expire_due_invitations(limit=200, actor_subject="system:invitation-expiry")
        current = get_invitation(invitation_id)
        if current is None:
            raise AdminGovernanceNotFound("Invitation was not found")
        revoked = transition_invitation(
            invitation_id,
            expected_version=current["version"],
            new_status="revoked",
            actor_subject=actor["subject"],
            reason=request.reason.strip(),
            validate_actor=lambda: _revalidate_platform_admin_subject(actor["subject"]),
        )
        return {"invitation": revoked}
    except AdminGovernanceNotFound as error:
        raise HTTPException(status_code=404, detail="Invitation was not found") from error
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator invitation storage is unavailable"
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/v1/admin/invitations/{invitation_id}/resend", tags=["administration"])
def resend_administrator_invitation(
    invitation_id: uuid.UUID,
    request: AdministratorInvitationResendRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Rotate the invitation token and return the replacement token once."""
    actor = _require_platform_admin(authorization)
    token = secrets.token_urlsafe(48)
    expires_at = datetime.now(UTC) + timedelta(hours=request.expires_in_hours)
    try:
        expire_due_invitations(limit=200, actor_subject="system:invitation-expiry")
        current = get_invitation(invitation_id)
        if current is None:
            raise AdminGovernanceNotFound("Invitation was not found")
        resent = transition_invitation(
            invitation_id,
            expected_version=current["version"],
            new_status="pending",
            actor_subject=actor["subject"],
            new_token=token,
            new_expiry=expires_at,
            validate_actor=lambda: _revalidate_platform_admin_subject(actor["subject"]),
        )
    except AdminGovernanceNotFound as error:
        raise HTTPException(status_code=404, detail="Invitation was not found") from error
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator invitation storage is unavailable"
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "invitation": resent,
        "invitation_token": token,
        "token_disclosure": "The replacement token is shown once. The previous token is invalid.",
    }


@app.post("/api/v1/admin/invitations/accept", tags=["administration"])
def accept_administrator_invitation(
    request: AdministratorInvitationAcceptRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Accept a one-time invitation for the authenticated, confirmed email identity."""
    principal = _supabase_identity_from_authorization(authorization)
    assert principal is not None
    email = principal.get("email")
    if not isinstance(email, str) or not email.strip():
        raise HTTPException(status_code=403, detail="A verified email address is required")
    if not principal.get("email_confirmed_at"):
        raise HTTPException(
            status_code=403,
            detail="Confirm the Supabase account email before accepting an invitation",
        )

    def provision_roles(roles: list[str]) -> None:
        subject = principal["subject"]
        account_state = get_account_state(subject)
        if account_state.get("status") == "suspended":
            raise HTTPException(
                status_code=409, detail="Suspended accounts cannot accept administrator invitations"
            )

        current_account = _supabase_admin_request("GET", f"users/{subject}")
        if not isinstance(current_account, dict) or current_account.get("id") != subject:
            raise HTTPException(
                status_code=502, detail="Supabase returned an invalid invitation account"
            )
        current_email = current_account.get("email")
        if (
            not isinstance(current_email, str)
            or current_email.strip().lower() != email.strip().lower()
            or not current_account.get("email_confirmed_at")
        ):
            raise HTTPException(
                status_code=409,
                detail="The confirmed account email changed before invitation acceptance",
            )
        if _supabase_account_is_currently_banned(current_account):
            raise HTTPException(
                status_code=409, detail="Suspended accounts cannot accept administrator invitations"
            )

        current_metadata = current_account.get("app_metadata")
        if not isinstance(current_metadata, dict):
            raise HTTPException(status_code=403, detail="Supabase role metadata is invalid")
        existing_roles = current_metadata.get("heatadapt_roles", [])
        if not isinstance(existing_roles, list) or any(
            not isinstance(role, str)
            or role not in {"artifact_reviewer", "artifact_approver", "platform_admin"}
            for role in existing_roles
        ):
            raise HTTPException(status_code=403, detail="Supabase role metadata is invalid")
        merged_roles = sorted(set(existing_roles) | set(roles))
        _supabase_admin_request(
            "PUT",
            f"users/{subject}",
            payload={"app_metadata": {**current_metadata, "heatadapt_roles": merged_roles}},
        )

    try:
        accepted = accept_invitation(
            request.invitation_token,
            auth_subject=principal["subject"],
            authenticated_email=email,
            provision_auth_roles=provision_roles,
        )
    except AdminGovernanceNotFound as error:
        raise HTTPException(status_code=404, detail="Invitation token is invalid") from error
    except AdminGovernanceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator invitation storage is unavailable"
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "invitation": accepted,
        "assigned_roles": accepted["assigned_roles"],
        "message": "Invitation accepted. Sign out and sign in again if the current session does not reflect the updated roles.",
    }


@app.get("/api/v1/admin/invitations", tags=["administration"])
def get_administrator_invitations(
    authorization: Annotated[str | None, Header()] = None,
    limit: int = 100,
    before_created_at: datetime | None = None,
) -> dict[str, Any]:
    """List invitation metadata with a bounded timestamp cursor."""
    _require_platform_admin(authorization)
    try:
        expire_due_invitations(limit=200, actor_subject="system:invitation-expiry")
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator invitation storage is unavailable"
        ) from error
    if before_created_at is not None and (
        before_created_at.tzinfo is None or before_created_at.utcoffset() is None
    ):
        raise HTTPException(status_code=422, detail="before_created_at must include a timezone")
    try:
        return list_invitations(limit=limit, before_created_at=before_created_at)
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator invitation storage is unavailable"
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/v1/admin/audit-events", tags=["administration"])
def get_administrator_audit_events(
    limit: int = 100,
    before_event_id: int | None = None,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Return a bounded, hash-verified page from the durable governance audit chain."""
    _require_platform_admin(authorization)
    try:
        result = list_admin_audit_events(limit=limit, before_event_id=before_event_id)
        result["returned"] = len(result["events"])
        result["limit"] = limit
        return result
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator audit storage is unavailable"
        ) from error


@app.get("/api/v1/admin/reviewer-role-audit", tags=["administration"])
def get_reviewer_role_audit(
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Return and verify the durable PostgreSQL reviewer-role audit chain."""
    _require_platform_admin(authorization)
    try:
        return read_reviewer_role_audit()
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503,
            detail="Durable reviewer role audit storage is unavailable",
        ) from error
    except (OSError, ValueError, TypeError) as error:
        raise HTTPException(
            status_code=503,
            detail="Unable to read reviewer role audit history",
        ) from error


def _list_administrator_accounts(
    *,
    page: int,
    per_page: int,
) -> dict[str, Any]:
    """Return one bounded Supabase Auth page and a one-record lookahead."""
    if page < 1 or page > 10000 or per_page < 1 or per_page > 100:
        raise HTTPException(
            status_code=422,
            detail="page must be between 1 and 10000; per_page must be between 1 and 100",
        )
    result = _supabase_admin_request("GET", f"users?page={page}&per_page={per_page}")
    users = result.get("users", []) if isinstance(result, dict) else []
    if not isinstance(users, list):
        raise HTTPException(status_code=502, detail="Supabase returned an invalid user list")
    accounts = []
    allowed_roles = {"artifact_reviewer", "artifact_approver", "platform_admin"}
    for user in users:
        if not isinstance(user, dict) or not isinstance(user.get("id"), str):
            continue
        metadata = user.get("app_metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        roles = metadata.get("heatadapt_roles", [])
        if not isinstance(roles, list) or any(
            not isinstance(role, str) or role not in allowed_roles for role in roles
        ):
            raise HTTPException(
                status_code=502,
                detail="Supabase returned invalid administrator role metadata",
            )
        banned_until = user.get("banned_until")
        banned_active = False
        if isinstance(banned_until, str) and banned_until:
            try:
                ban_expiry = datetime.fromisoformat(banned_until.replace("Z", "+00:00"))
                banned_active = ban_expiry.tzinfo is None or ban_expiry > datetime.now(UTC)
            except ValueError:
                banned_active = True
        accounts.append(
            {
                "user_id": user["id"],
                "email": user.get("email"),
                "created_at": user.get("created_at"),
                "last_sign_in_at": user.get("last_sign_in_at"),
                "email_confirmed_at": user.get("email_confirmed_at"),
                "disabled": banned_active or metadata.get("heatadapt_account_suspended") is True,
                "banned_until": banned_until,
                "roles": sorted(set(roles)),
                "is_platform_admin": "platform_admin" in roles,
            }
        )

    has_more = False
    if len(users) >= per_page and page < 10000:
        lookahead = _supabase_admin_request("GET", f"users?page={page + 1}&per_page=1")
        next_users = lookahead.get("users", []) if isinstance(lookahead, dict) else []
        if not isinstance(next_users, list):
            raise HTTPException(
                status_code=502, detail="Supabase returned an invalid pagination response"
            )
        has_more = bool(next_users)

    pagination = {
        "page": page,
        "per_page": per_page,
        "returned": len(accounts),
        "has_more": has_more,
        "next_page": page + 1 if has_more else None,
        "previous_page": page - 1 if page > 1 else None,
    }
    return {"accounts": accounts, **pagination, "pagination": pagination}


@app.get("/api/v1/admin/accounts", tags=["administration"])
def list_administrator_accounts(
    authorization: Annotated[str | None, Header()] = None,
    page: int = 1,
    per_page: int = 50,
) -> dict[str, Any]:
    """List all administrator and reviewer accounts with bounded pagination."""
    _require_platform_admin(authorization)
    return _list_administrator_accounts(page=page, per_page=per_page)


@app.get("/api/v1/admin/reviewer-accounts", tags=["administration"])
def list_reviewer_accounts(
    authorization: Annotated[str | None, Header()] = None,
    page: int = 1,
    per_page: int = 50,
) -> dict[str, Any]:
    """Backward-compatible alias for the paginated administrator directory."""
    _require_platform_admin(authorization)
    return _list_administrator_accounts(page=page, per_page=per_page)


@app.put("/api/v1/admin/reviewer-accounts/{user_id}/roles", tags=["administration"])
def update_reviewer_account_roles(
    user_id: str,
    request: ReviewerRoleAssignmentRequest,
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Assign or revoke reviewer roles under the shared governance lock."""
    actor = _require_platform_admin(authorization)
    audit_status = get_reviewer_role_audit(authorization)
    if not audit_status["verified"]:
        raise HTTPException(
            status_code=409,
            detail="Reviewer role audit history must be repaired before role changes",
        )
    try:
        normalized_user_id = str(uuid.UUID(user_id))
    except (ValueError, TypeError, AttributeError) as error:
        raise HTTPException(status_code=422, detail="Invalid Supabase user ID") from error
    if normalized_user_id == actor["subject"]:
        raise HTTPException(
            status_code=409, detail="Administrators cannot change their own reviewer roles"
        )

    def apply_role_change() -> dict[str, Any]:
        _revalidate_platform_admin_subject(actor["subject"])
        user = _supabase_admin_request("GET", f"users/{normalized_user_id}")
        if not isinstance(user, dict) or user.get("id") != normalized_user_id:
            raise HTTPException(status_code=404, detail="Supabase account not found")
        metadata = user.get("app_metadata")
        if not isinstance(metadata, dict):
            raise HTTPException(
                status_code=409, detail="The target account role metadata is invalid"
            )
        previous = metadata.get("heatadapt_roles", [])
        allowed_roles = {"platform_admin", "artifact_reviewer", "artifact_approver"}
        if not isinstance(previous, list) or any(
            not isinstance(role, str) or role not in allowed_roles for role in previous
        ):
            raise HTTPException(
                status_code=409, detail="The target account role metadata is invalid"
            )
        if get_account_state(normalized_user_id).get("status") == "suspended":
            raise HTTPException(
                status_code=409, detail="Reinstate the account before changing reviewer roles"
            )
        previous_roles = sorted(set(previous) & {"artifact_reviewer", "artifact_approver"})
        new_roles: list[str] = sorted(set(request.roles))
        preserved_roles = sorted(
            set(new_roles) | ({"platform_admin"} if "platform_admin" in previous else set())
        )
        updated_metadata = {**metadata, "heatadapt_roles": preserved_roles}
        target_email = user.get("email") if isinstance(user.get("email"), str) else None
        try:
            record_reviewer_role_change(
                actor_subject=actor["subject"],
                actor_email=actor.get("email"),
                target_subject=normalized_user_id,
                target_email=target_email,
                previous_roles=previous_roles,
                new_roles=new_roles,
                phase="requested",
                outcome="succeeded",
            )
        except (AdminGovernanceUnavailable, OSError, ValueError) as error:
            raise HTTPException(
                status_code=503,
                detail="Reviewer role changes are disabled because durable audit storage is unavailable",
            ) from error
        try:
            _supabase_admin_request(
                "PUT", f"users/{normalized_user_id}", payload={"app_metadata": updated_metadata}
            )
        except HTTPException:
            try:
                record_reviewer_role_change(
                    actor_subject=actor["subject"],
                    actor_email=actor.get("email"),
                    target_subject=normalized_user_id,
                    target_email=target_email,
                    previous_roles=previous_roles,
                    new_roles=new_roles,
                    phase="completed",
                    outcome="failed",
                    reason="Supabase Auth role update failed",
                )
            except (AdminGovernanceUnavailable, OSError, ValueError):
                pass
            raise
        try:
            record_reviewer_role_change(
                actor_subject=actor["subject"],
                actor_email=actor.get("email"),
                target_subject=normalized_user_id,
                target_email=target_email,
                previous_roles=previous_roles,
                new_roles=new_roles,
                phase="completed",
                outcome="succeeded",
            )
        except (AdminGovernanceUnavailable, OSError, ValueError) as error:
            raise HTTPException(
                status_code=503,
                detail="Supabase accepted the reviewer role update, but the completion audit event was not confirmed. Reconcile the account before retrying.",
            ) from error
        return {
            "user_id": normalized_user_id,
            "roles": new_roles,
            "revoked_all_reviewer_roles": not new_roles,
            "updated": True,
        }

    try:
        result = run_with_governance_lock(apply_role_change)
        if not isinstance(result, dict):
            raise AdminGovernanceUnavailable("Reviewer role update returned an invalid result")
        return result
    except AdminGovernanceUnavailable as error:
        raise HTTPException(
            status_code=503, detail="Administrator governance storage is unavailable"
        ) from error


@app.post("/api/v1/data-intake/artifacts", status_code=201, tags=["data"])
async def intake_data_artifact(
    file: Annotated[UploadFile, File()],
    dataset_id: Annotated[str, Form(min_length=1, max_length=120)],
    source_name: Annotated[str, Form(min_length=1, max_length=200)],
    source_url: Annotated[str, Form(min_length=12, max_length=2048)],
    licence: Annotated[str, Form(min_length=1, max_length=120)],
    source_version: Annotated[str, Form(min_length=1, max_length=200)],
    intended_use: Annotated[str, Form(min_length=1, max_length=500)],
    profile: Annotated[str, Form()] = "generic",
    source_product: Annotated[str, Form()] = "",
    data_year: Annotated[str, Form()] = "",
    spatial_resolution: Annotated[str, Form()] = "",
    raster_variable: Annotated[str, Form()] = "",
    band_asset: Annotated[str, Form()] = "",
    units: Annotated[str, Form()] = "",
    nodata_value: Annotated[str, Form()] = "",
    boundary_sha256: Annotated[str, Form()] = "",
    population_type: Annotated[str, Form()] = "",
    scene_id: Annotated[str, Form()] = "",
    acquired_at: Annotated[str, Form()] = "",
    platform: Annotated[str, Form()] = "",
    qa_assets: Annotated[str, Form()] = "",
    stac_collection: Annotated[str, Form()] = "",
    index_definition: Annotated[str, Form()] = "",
    red_asset: Annotated[str, Form()] = "",
    nir_asset: Annotated[str, Form()] = "",
    cloud_mask_asset: Annotated[str, Form()] = "",
    classification_year: Annotated[str, Form()] = "",
    worldcover_version: Annotated[str, Form()] = "",
    class_scheme: Annotated[str, Form()] = "",
    authorization: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Store a CSV or TIFF candidate with dataset-specific structural checks."""
    uploader = await asyncio.to_thread(_supabase_identity_from_authorization, authorization)
    if not source_version.strip():
        await file.close()
        raise HTTPException(status_code=422, detail="source_version must not be blank")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}", dataset_id):
        raise HTTPException(status_code=422, detail="Invalid dataset_id")
    parsed_url = urlparse(source_url)
    if parsed_url.scheme != "https" or not parsed_url.netloc:
        raise HTTPException(status_code=422, detail="source_url must be a valid HTTPS URL")
    original_name = (file.filename or "upload").split("/")[-1].split("\\")[-1]
    suffix = Path(original_name).suffix.casefold()
    if suffix not in {".csv", ".tif", ".tiff"}:
        raise HTTPException(status_code=415, detail="Only CSV and GeoTIFF files are accepted")
    raw = await file.read(MAX_ARTIFACT_UPLOAD_BYTES + 1)
    await file.close()
    if not raw:
        raise HTTPException(status_code=422, detail="Uploaded file is empty")
    if len(raw) > MAX_ARTIFACT_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Artifact upload exceeds the 50 MiB limit")
    try:
        inspection = inspect_artifact(raw, suffix)
        active_boundary_geojson = None
        active_boundary_sha256 = None
        if profile.endswith("_raster"):
            boundary_response = get_boundary()
            boundary_path = get_boundary_path()
            if (
                boundary_response.status == "available"
                and boundary_response.geojson is not None
                and boundary_path.is_file()
            ):
                active_boundary_geojson = boundary_response.geojson
                active_boundary_sha256 = _file_sha256(boundary_path)
        profile_report = validate_dataset_profile(
            raw,
            suffix,
            profile,
            {
                "source_product": source_product,
                "data_year": data_year,
                "spatial_resolution": spatial_resolution,
                "raster_variable": raster_variable,
                "band_asset": band_asset,
                "units": units,
                "nodata_value": nodata_value,
                "boundary_sha256": boundary_sha256,
                "population_type": population_type,
                "scene_id": scene_id,
                "acquired_at": acquired_at,
                "platform": platform,
                "qa_assets": qa_assets,
                "stac_collection": stac_collection,
                "index_definition": index_definition,
                "red_asset": red_asset,
                "nir_asset": nir_asset,
                "cloud_mask_asset": cloud_mask_asset,
                "classification_year": classification_year,
                "worldcover_version": worldcover_version,
                "class_scheme": class_scheme,
            },
            inspection,
            boundary_geojson=active_boundary_geojson,
            active_boundary_sha256=active_boundary_sha256,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=422, detail=f"Artifact inspection failed: {error}"
        ) from error

    grid_compatibility: dict[str, Any] | None = None
    if profile.endswith("_raster") and inspection.get("raster_metadata") is not None:
        candidate_boundary_hash = boundary_sha256.strip().lower()
        boundary_check = next(
            (
                item
                for item in profile_report.get("checks", [])
                if item.get("check") == "active_boundary_checksum"
            ),
            None,
        )
        comparisons: list[dict[str, Any]] = []
        excluded_references = 0
        candidate_checks = {
            item.get("check"): item.get("status") for item in profile_report.get("checks", [])
        }
        candidate_grid_valid = (
            candidate_checks.get("finite_affine_transform") == "pass"
            and candidate_checks.get("north_up_square_pixel_grid") == "pass"
        )
        if (
            boundary_check
            and boundary_check.get("status") == "pass"
            and candidate_boundary_hash
            and candidate_grid_valid
        ):
            manifests = (
                sorted(ARTIFACT_INTAKE_PATH.glob("*.json")) if ARTIFACT_INTAKE_PATH.is_dir() else []
            )
            for reference_path in manifests[:100]:
                if len(comparisons) >= 25:
                    break
                try:
                    reference_manifest = json.loads(reference_path.read_text(encoding="utf-8"))
                    reference_profile = reference_manifest.get("profile", "")
                    reference_report = reference_manifest.get("profile_report", {})
                    reference_inspection = reference_manifest.get("inspection", {})
                    reference_checksum = next(
                        (
                            item
                            for item in reference_report.get("checks", [])
                            if item.get("check") == "active_boundary_checksum"
                        ),
                        None,
                    )
                    reference_grid_checks = {
                        item.get("check"): item.get("status")
                        for item in reference_report.get("checks", [])
                    }
                    reference_grid_valid = (
                        reference_grid_checks.get("finite_affine_transform") == "pass"
                        and reference_grid_checks.get("north_up_square_pixel_grid") == "pass"
                    )
                    reference_filename = reference_manifest.get("stored_filename")
                    reference_digest = reference_manifest.get("sha256")
                    reference_suffix = reference_manifest.get("suffix")
                    if not isinstance(reference_profile, str) or not reference_profile.endswith(
                        "_raster"
                    ):
                        continue
                    if (
                        reference_checksum is None
                        or reference_checksum.get("status") != "pass"
                        or not reference_grid_valid
                        or reference_checksum.get("expected") != candidate_boundary_hash
                        or not isinstance(reference_filename, str)
                        or not isinstance(reference_digest, str)
                        or not re.fullmatch(r"[0-9a-f]{64}", reference_digest)
                        or reference_suffix not in {".tif", ".tiff"}
                        or reference_filename != f"{reference_digest}{reference_suffix}"
                    ):
                        excluded_references += 1
                        continue
                    reference_file = ARTIFACT_INTAKE_PATH / reference_filename
                    if (
                        not reference_file.is_file()
                        or _file_sha256(reference_file) != reference_digest
                    ):
                        excluded_references += 1
                        continue
                    reference_metadata = reference_inspection.get("raster_metadata")
                    if not isinstance(reference_metadata, dict):
                        excluded_references += 1
                        continue
                    comparison = compare_raster_grids(
                        inspection["raster_metadata"], reference_metadata
                    )
                    if comparison.get("grid_aligned") and comparison.get("spatial_overlap", True):
                        try:
                            comparison["validity_support"] = compare_raster_validity_support(
                                raw, reference_file.read_bytes()
                            )
                        except Exception as error:
                            comparison["validity_support"] = {
                                "status": "hold_comparison_error",
                                "reason": type(error).__name__,
                            }
                    evidence_snapshot = {
                        "schema_version": "1.0",
                        "captured_at_utc": datetime.now(UTC).isoformat(),
                        "evidence_status": "screening_evidence_only",
                        "approval_granted": False,
                        "candidate": {
                            "dataset_id": dataset_id,
                            "sha256": inspection["sha256"],
                            "source_version": source_version.strip(),
                            "profile": profile,
                            "profile_status": profile_report.get("status"),
                            "raster_metadata_status": inspection.get("raster_metadata_status"),
                            "boundary_sha256": candidate_boundary_hash,
                            "checks": profile_report.get("checks", []),
                        },
                        "reference": {
                            "dataset_id": reference_manifest.get("dataset_id"),
                            "sha256": reference_digest,
                            "source_version": reference_manifest.get("source_version"),
                            "profile": reference_profile,
                            "profile_status": reference_report.get("status"),
                            "raster_metadata_status": reference_inspection.get(
                                "raster_metadata_status"
                            ),
                            "boundary_sha256": reference_checksum.get("expected"),
                            "checks": reference_report.get("checks", []),
                        },
                        "grid_comparison": {
                            "status": comparison.get("status"),
                            "grid_aligned": comparison.get("grid_aligned"),
                            "spatial_overlap": comparison.get("spatial_overlap"),
                        },
                        "validity_support": comparison.get("validity_support"),
                        "limitations": [
                            "The evidence snapshot records file-derived screening and manifest declarations only.",
                            "A matching checksum does not establish publisher authenticity or scientific suitability.",
                            "Grid and valid-data-mask agreement do not establish temporal or semantic comparability.",
                            "No independent reviewer approval is represented by this snapshot.",
                        ],
                    }
                    evidence_snapshot["evidence_sha256"] = hashlib.sha256(
                        json.dumps(evidence_snapshot, sort_keys=True, separators=(",", ":")).encode(
                            "utf-8"
                        )
                    ).hexdigest()
                    comparisons.append(
                        {
                            "dataset_id": reference_manifest.get("dataset_id"),
                            "profile": reference_profile,
                            "validation_evidence": evidence_snapshot,
                            **comparison,
                        }
                    )
                except (OSError, ValueError, TypeError, AttributeError):
                    excluded_references += 1
        grid_compatibility = {
            "status": "compared"
            if comparisons
            else "no_verified_comparison_available"
            if candidate_grid_valid
            else "candidate_grid_metadata_invalid",
            "boundary_sha256": candidate_boundary_hash or None,
            "compared_dataset_count": len(comparisons),
            "excluded_reference_count": excluded_references,
            "comparison_limit": 25,
            "reference_scan_limit": 100,
            "comparisons": comparisons,
            "notice": "Only checksum-verified raster artifacts with a matching validated study-boundary checksum are compared. No reprojection, resampling or pixel-value combination is performed.",
        }

    ARTIFACT_INTAKE_PATH.mkdir(parents=True, exist_ok=True)
    manifest_path = ARTIFACT_INTAKE_PATH / f"{dataset_id}.json"
    stored_filename = f"{inspection['sha256']}{suffix}"
    stored_path = ARTIFACT_INTAKE_PATH / stored_filename
    if manifest_path.exists() or stored_path.exists():
        raise HTTPException(
            status_code=409, detail="Dataset ID or identical artifact content already exists"
        )
    manifest = {
        "dataset_id": dataset_id,
        "original_filename": original_name,
        "stored_filename": stored_filename,
        "suffix": suffix,
        "file_size_bytes": len(raw),
        "sha256": inspection["sha256"],
        "source_name": source_name.strip(),
        "source_url": source_url,
        "licence": licence.strip(),
        "source_version": source_version.strip(),
        "intended_use": intended_use.strip(),
        "profile": profile,
        "submitted_by": uploader["subject"] if uploader else "not_recorded",
        "submitter_identity_verified": uploader is not None,
        "profile_report": profile_report,
        "inspection": inspection,
        "grid_compatibility": grid_compatibility,
        "inspected_at_utc": datetime.now(UTC).isoformat(),
        "intake_status": "uploaded_pending_review",
        "catalogue_promoted": False,
    }
    temporary_file: Path | None = None
    temporary_manifest: Path | None = None
    stored_created = False
    manifest_created = False
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=ARTIFACT_INTAKE_PATH, prefix=".artifact-", delete=False
        ) as handle:
            temporary_file = Path(handle.name)
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        if hashlib.sha256(temporary_file.read_bytes()).hexdigest() != inspection["sha256"]:
            raise OSError("Stored artifact checksum differs from inspected bytes")
        os.link(temporary_file, stored_path)
        stored_created = True
        temporary_file.unlink()
        temporary_file = None
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=ARTIFACT_INTAKE_PATH, prefix=".manifest-", delete=False
        ) as handle:
            temporary_manifest = Path(handle.name)
            handle.write(json.dumps(manifest, indent=2) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        with manifest_path.open("x", encoding="utf-8") as handle:
            manifest_created = True
            handle.write(temporary_manifest.read_text(encoding="utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        temporary_manifest.unlink(missing_ok=True)
        temporary_manifest = None
    except FileExistsError as error:
        if stored_created:
            stored_path.unlink(missing_ok=True)
        if manifest_created:
            manifest_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=409, detail="Dataset ID or identical artifact content already exists"
        ) from error
    except OSError as error:
        if stored_created:
            stored_path.unlink(missing_ok=True)
        if manifest_created:
            manifest_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=500, detail="Unable to persist and verify artifact"
        ) from error
    finally:
        if temporary_file is not None:
            temporary_file.unlink(missing_ok=True)
        if temporary_manifest is not None:
            temporary_manifest.unlink(missing_ok=True)
    return {
        **manifest,
        "stored_bytes_verified": True,
        "decision_gate": "hold"
        if inspection["decision_gate"] == "hold" or profile_report["status"] == "hold"
        else "review_required",
        "profile_report": profile_report,
        "grid_compatibility": grid_compatibility,
        "limitations": [
            "CSV checks cover encoding, headers, row widths and blank cells only; units, keys, missing-value codes and geographic joins need dataset-specific review.",
            "GeoTIFF metadata is inspected. Dataset-specific profiles also read band 1 values at pixel centres inside the active boundary to count NoData and non-finite cells and screen selected value domains. Other bands, calibration, QA masks, scene identity and scientific suitability are not validated.",
            "Checksum agreement confirms stored-byte consistency, not publisher authenticity.",
            "Catalogue status remains unchanged and independent review is required before analytical use.",
        ],
    }


@app.get(
    "/api/v1/data-intake/geojson",
    response_model=GeoJSONIntakeListResponse,
    tags=["data"],
)
def list_geojson_intake() -> GeoJSONIntakeListResponse:
    """List persisted GeoJSON upload manifests without promoting catalogue status."""
    if not INTAKE_STORAGE_PATH.is_dir():
        records: list[GeoJSONIntakeListItem] = []
    else:
        records = []
        for manifest_path in sorted(INTAKE_STORAGE_PATH.glob("*.json")):
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                if not isinstance(manifest, dict):
                    raise ValueError("Intake manifest must be an object")
                stored_filename = manifest.get("stored_filename")
                expected_digest = manifest.get("sha256")
                if (
                    not isinstance(stored_filename, str)
                    or not re.fullmatch(r"[0-9a-f]{64}\.geojson", stored_filename)
                    or not isinstance(expected_digest, str)
                    or not re.fullmatch(r"[0-9a-f]{64}", expected_digest)
                    or stored_filename != f"{expected_digest}.geojson"
                ):
                    raise ValueError("Intake manifest contains an unsafe stored-file reference")
                stored_path = INTAKE_STORAGE_PATH / stored_filename
                if not stored_path.is_file():
                    integrity_status = "stored_file_missing"
                else:
                    actual_digest = hashlib.sha256(stored_path.read_bytes()).hexdigest()
                    integrity_status = (
                        "stored_bytes_match"
                        if actual_digest == expected_digest
                        else "stored_bytes_mismatch"
                    )
                manifest.setdefault("source_version", "not_recorded")
                manifest["integrity_status"] = integrity_status
                records.append(GeoJSONIntakeListItem.model_validate(manifest))
            except (OSError, ValueError) as error:
                raise HTTPException(
                    status_code=500,
                    detail=f"Unable to read intake manifest {manifest_path.name}",
                ) from error
    return GeoJSONIntakeListResponse(
        count=len(records),
        records=records,
        notice=(
            "All listed uploads remain pending independent review. "
            "Listing does not verify authority or promote catalogue status."
        ),
    )


@app.post(
    "/api/v1/data-intake/geojson",
    response_model=GeoJSONIntakeResponse,
    tags=["data"],
)
async def intake_geojson(
    file: Annotated[UploadFile, File()],
    dataset_id: Annotated[str, Form(min_length=1, max_length=120)],
    source_name: Annotated[str, Form(min_length=1, max_length=200)],
    source_url: Annotated[str, Form(min_length=12, max_length=2048)],
    licence: Annotated[str, Form(min_length=1, max_length=120)],
    source_version: Annotated[str, Form(min_length=1, max_length=200)],
    intended_use: Annotated[str, Form(min_length=1, max_length=500)],
    id_field: Annotated[str, Form(max_length=120)] = "source_id",
    name_field: Annotated[str, Form(max_length=120)] = "ward_name",
    authorization: Annotated[str | None, Header()] = None,
) -> GeoJSONIntakeResponse:
    """Store an uploaded polygon GeoJSON by content hash after structural inspection."""
    await asyncio.to_thread(_supabase_identity_from_authorization, authorization)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}", dataset_id):
        raise HTTPException(
            status_code=422,
            detail="dataset_id must use letters, numbers, dots, underscores or hyphens",
        )
    parsed_url = urlparse(source_url)
    if parsed_url.scheme != "https" or not parsed_url.netloc:
        raise HTTPException(status_code=422, detail="source_url must be a valid HTTPS URL")
    if not source_version.strip():
        await file.close()
        raise HTTPException(status_code=422, detail="source_version must not be blank")
    if not id_field.strip() or not name_field.strip():
        raise HTTPException(status_code=422, detail="Identifier and name fields must not be blank")
    original_name = (file.filename or "uploaded.geojson").replace("\\", "/").rsplit("/", 1)[-1]
    if Path(original_name).suffix.casefold() not in {".geojson", ".json"}:
        raise HTTPException(status_code=415, detail="Upload must use a .geojson or .json filename")
    raw = await file.read(MAX_GEOJSON_UPLOAD_BYTES + 1)
    await file.close()
    if not raw:
        raise HTTPException(status_code=422, detail="Uploaded GeoJSON file is empty")
    if len(raw) > MAX_GEOJSON_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="GeoJSON upload exceeds the 10 MiB limit")

    INTAKE_STORAGE_PATH.mkdir(parents=True, exist_ok=True)
    metadata_path = INTAKE_STORAGE_PATH / f"{dataset_id}.json"
    with tempfile.TemporaryDirectory(prefix="uhi-geojson-") as temporary_directory:
        temporary_path = Path(temporary_directory) / "upload.geojson"
        temporary_path.write_bytes(raw)
        try:
            inspection = inspect_boundary_geojson(
                temporary_path, id_field=id_field, name_field=name_field
            )
        except (OSError, ValueError) as error:
            raise HTTPException(
                status_code=422,
                detail=f"GeoJSON inspection failed: {error}",
            ) from error

    stored_filename = f"{inspection.sha256}.geojson"
    stored_path = INTAKE_STORAGE_PATH / stored_filename
    if metadata_path.exists():
        raise HTTPException(
            status_code=409,
            detail="dataset_id already has an intake record",
        )
    if stored_path.exists():
        raise HTTPException(
            status_code=409,
            detail="Identical file content has already been ingested",
        )

    inspected_at = datetime.now(UTC).isoformat()
    manifest = {
        "dataset_id": dataset_id,
        "original_filename": original_name,
        "stored_filename": stored_filename,
        "file_size_bytes": inspection.file_size_bytes,
        "sha256": inspection.sha256,
        "source_version": source_version.strip(),
        "source_name": source_name.strip(),
        "source_url": source_url,
        "licence": licence.strip(),
        "intended_use": intended_use.strip(),
        "id_field": id_field,
        "name_field": name_field,
        "inspected_at_utc": inspected_at,
        "intake_status": "uploaded_pending_review",
        "catalogue_promoted": False,
    }
    temporary_file: Path | None = None
    temporary_manifest: Path | None = None
    stored_created = False
    metadata_created = False
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=INTAKE_STORAGE_PATH, prefix=".intake-", suffix=".tmp", delete=False
        ) as handle:
            temporary_file = Path(handle.name)
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        stored_digest = hashlib.sha256(temporary_file.read_bytes()).hexdigest()
        if stored_digest != inspection.sha256:
            raise OSError("Stored upload checksum does not match the inspected upload")
        if stored_path.exists():
            raise HTTPException(
                status_code=409, detail="Identical file content has already been ingested"
            )
        os.link(temporary_file, stored_path)
        stored_created = True
        temporary_file.unlink()
        temporary_file = None
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=INTAKE_STORAGE_PATH,
            prefix=".manifest-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_manifest = Path(handle.name)
            handle.write(json.dumps(manifest, indent=2) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        with metadata_path.open("x", encoding="utf-8") as handle:
            metadata_created = True
            handle.write(temporary_manifest.read_text(encoding="utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        temporary_manifest.unlink(missing_ok=True)
        temporary_manifest = None
    except HTTPException:
        if temporary_file is not None:
            temporary_file.unlink(missing_ok=True)
        if temporary_manifest is not None:
            temporary_manifest.unlink(missing_ok=True)
        if stored_created:
            stored_path.unlink(missing_ok=True)
        if metadata_created:
            metadata_path.unlink(missing_ok=True)
        raise
    except OSError as error:
        if temporary_file is not None:
            temporary_file.unlink(missing_ok=True)
        if temporary_manifest is not None:
            temporary_manifest.unlink(missing_ok=True)
        if stored_created:
            stored_path.unlink(missing_ok=True)
        if metadata_created:
            metadata_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=500,
            detail="Unable to persist and verify the intake record",
        ) from error

    has_identifier_issues = bool(
        inspection.missing_id_count or inspection.missing_name_count or inspection.duplicate_ids
    )
    limitations = [
        (
            "Structural inspection checked Polygon and MultiPolygon rings and "
            "WGS84 coordinate ranges."
        ),
        "Coordinate ranges do not prove the source CRS or positional accuracy.",
        (
            "The upload does not establish source authority, licence compliance or "
            "legal boundary status."
        ),
        (
            "Topology, overlaps, gaps and completeness against an authoritative "
            "boundary were not assessed."
        ),
        (
            "The dataset catalogue was not promoted; independent review is required "
            "before analytical use."
        ),
    ]
    return GeoJSONIntakeResponse(
        intake_status="uploaded_pending_review",
        decision_gate="hold" if has_identifier_issues else "review_required",
        dataset_id=dataset_id,
        original_filename=original_name,
        stored_filename=stored_filename,
        file_size_bytes=inspection.file_size_bytes,
        sha256=inspection.sha256,
        source_version=source_version.strip(),
        feature_count=inspection.feature_count,
        geometry_types=list(inspection.geometry_types),
        bounds_wgs84=inspection.bounds_wgs84,
        unique_id_count=inspection.unique_id_count,
        missing_id_count=inspection.missing_id_count,
        missing_name_count=inspection.missing_name_count,
        duplicate_ids=list(inspection.duplicate_ids),
        id_field=id_field,
        name_field=name_field,
        source_name=source_name.strip(),
        source_url=source_url,
        licence=licence.strip(),
        intended_use=intended_use.strip(),
        inspected_at_utc=inspected_at,
        limitations=limitations,
    )


@app.post(
    "/api/v1/scenarios/rank-sensitivity",
    response_model=RankSensitivityResponse,
    tags=["planning"],
)
def rank_sensitivity(request: RankSensitivityRequest) -> RankSensitivityResponse:
    """Return ranking variation across user-declared alternative weight sets."""
    return run_rank_sensitivity(request)


@app.post(
    "/api/v1/interventions/feasibility-assess",
    response_model=dict[str, Any],
    tags=["planning"],
)
def assess_feasibility(request: FeasibilityAssessmentRequest) -> dict[str, Any]:
    """Assess a proposed site without asserting approval or measured benefits."""
    try:
        return assess_intervention_feasibility(request.manifest)
    except FeasibilityAssessmentError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post(
    "/api/v1/interventions/portfolio-optimise",
    response_model=dict[str, Any],
    tags=["planning"],
)
def optimise_intervention_portfolios(
    request: PortfolioOptimisationRequest,
) -> dict[str, Any]:
    """Enumerate reviewed portfolio alternatives under explicit constraints."""
    try:
        return optimise_portfolios(request.manifest)
    except PortfolioError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post(
    "/api/v1/interventions/portfolio-stress-test",
    response_model=dict[str, Any],
    tags=["planning"],
)
def stress_test_intervention_portfolios(
    request: PortfolioStressTestRequest,
) -> dict[str, Any]:
    """Compare portfolio frontiers under analyst-declared stress scenarios."""
    try:
        return stress_test_portfolios(request.manifest)
    except PortfolioStressError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post(
    "/api/v1/monitoring-plans",
    response_model=dict[str, Any],
    status_code=201,
    tags=["monitoring"],
)
def create_monitoring_plan(request: InterventionMonitoringRequest) -> dict[str, Any]:
    """Persist a validated monitoring plan and immutable version-one event."""
    try:
        return create_monitoring_record(request.manifest)
    except MonitoringRecordConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except MonitoringError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get(
    "/api/v1/monitoring-plans",
    response_model=list[dict[str, Any]],
    tags=["monitoring"],
)
def list_monitoring_plans() -> list[dict[str, Any]]:
    """List current monitoring plan versions."""
    return list_monitoring_records()


@app.post(
    "/api/v1/monitoring-imports/preview",
    response_model=dict[str, Any],
    tags=["monitoring"],
)
async def preview_monitoring_import(
    file: Annotated[UploadFile, File()],
) -> dict[str, Any]:
    """Preview and persist a CSV import batch without changing observations."""
    if not file.filename or Path(file.filename).suffix.lower() != ".csv":
        raise HTTPException(status_code=422, detail="Upload a .csv file")
    content = await file.read(5 * 1024 * 1024 + 1)
    try:
        preview = preview_monitoring_csv(content, list_monitoring_records())
    except MonitoringImportError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    batch_id = str(uuid.uuid4())
    if preview["plan_id"] and preview["valid_row_count"]:
        try:
            staged = stage_monitoring_import(
                batch_id,
                preview["plan_id"],
                preview["csv_sha256"],
                preview,
            )
        except MonitoringError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        preview["batch_id"] = batch_id
        preview["expires_at"] = staged["expires_at"]
    else:
        preview["batch_id"] = None
    return preview


@app.get(
    "/api/v1/monitoring-imports/{batch_id}",
    response_model=dict[str, Any],
    tags=["monitoring"],
)
def read_monitoring_import(batch_id: str) -> dict[str, Any]:
    """Retrieve a staged CSV preview and its consumption status."""
    batch = get_monitoring_import(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Monitoring import batch not found")
    return batch


@app.post(
    "/api/v1/monitoring-imports/{batch_id}/cancel",
    response_model=dict[str, Any],
    tags=["monitoring"],
)
def cancel_monitoring_import_batch(
    batch_id: str,
    request: MonitoringImportCancellationRequest,
) -> dict[str, Any]:
    """Cancel a pending CSV preview with reviewer-attributed reason."""
    try:
        return cancel_monitoring_import(batch_id, request.reviewer, request.reason)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Monitoring import batch not found") from error
    except MonitoringRecordConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except MonitoringError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post(
    "/api/v1/monitoring-imports/{batch_id}/commit",
    response_model=dict[str, Any],
    tags=["monitoring"],
)
def commit_monitoring_import(
    batch_id: str,
    request: MonitoringImportCommitRequest,
) -> dict[str, Any]:
    """Append selected previewed rows as unverified observations."""
    batch = get_monitoring_import(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Monitoring import batch not found")
    if batch["status"] == "cancelled":
        raise HTTPException(status_code=409, detail="Import batch has been cancelled")
    if batch["status"] == "expired":
        raise HTTPException(
            status_code=409, detail="Import batch has expired; create a fresh preview"
        )
    if batch["status"] == "superseded":
        raise HTTPException(
            status_code=409, detail="Monitoring plan changed after preview; create a fresh preview"
        )
    if batch["status"] != "ready_for_review":
        raise HTTPException(status_code=409, detail="Import batch has already been committed")
    record = get_monitoring_record(batch["plan_id"])
    if record is None:
        raise HTTPException(status_code=404, detail="Monitoring plan no longer exists")
    if not request.reviewer.strip() or not request.approval_note.strip():
        raise HTTPException(
            status_code=422,
            detail="Reviewer and approval note must be non-empty",
        )
    if request.expected_version != batch["preview"]["plan_version"]:
        raise HTTPException(
            status_code=409,
            detail="Expected version must match the version captured by the CSV preview",
        )
    if record["version"] != request.expected_version:
        raise HTTPException(
            status_code=409,
            detail="Monitoring plan changed after preview; create a fresh preview",
        )
    if not verify_monitoring_history(batch["plan_id"]):
        raise HTTPException(
            status_code=409,
            detail="Monitoring plan history failed integrity verification; import is blocked",
        )
    try:
        selected = select_import_rows(batch["preview"], request.selected_row_numbers)
        manifest = record["manifest"]
        indicators = {item["indicator_id"]: item for item in manifest["indicators"]}
        for row in selected:
            indicator = indicators.get(row["indicator_id"])
            if indicator is None:
                raise MonitoringImportError(
                    f"Indicator {row['indicator_id']} no longer exists in the plan"
                )
            if any(item["date"] == row["date"] for item in indicator["observations"]):
                raise MonitoringImportError(
                    f"Observation date {row['date']} already exists for {row['indicator_id']}"
                )
        selected_counts: dict[str, int] = {}
        for row in selected:
            indicator_id = row["indicator_id"]
            selected_counts[indicator_id] = selected_counts.get(indicator_id, 0) + 1
        for indicator_id, count in selected_counts.items():
            if len(indicators[indicator_id]["observations"]) + count > 500:
                raise MonitoringImportError(
                    f"Selected rows exceed the 500-observation limit for {indicator_id}"
                )
        for row in selected:
            indicator = indicators[row["indicator_id"]]
            indicator["observations"].append(
                {
                    "date": row["date"],
                    "value": row["value"],
                    "verification_status": "recorded_unverified",
                    "source_reference": row["source_reference"],
                    "verification_method": (
                        f"CSV import {batch_id} (SHA-256 {batch['csv_sha256']}); "
                        f"{row['verification_method']}"
                    ),
                    "verified_by": None,
                    "notes": (
                        f"CSV row {row['row_number']} approved by {request.reviewer}: "
                        f"{request.approval_note}. {row['notes'] or ''}"
                    ).strip(),
                }
            )
            indicator["observations"].sort(key=lambda item: item["date"])
        saved = commit_monitoring_import_record(
            batch["plan_id"],
            manifest,
            request.expected_version,
            batch_id,
            request.reviewer,
            request.approval_note,
            request.selected_row_numbers,
        )
    except MonitoringImportError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except MonitoringRecordConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except MonitoringError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "status": "committed",
        "batch_id": batch_id,
        "plan_id": saved["plan_id"],
        "version": saved["version"],
        "record_hash": saved["record_hash"],
        "imported_observation_count": len(selected),
        "verification_status": "recorded_unverified",
        "approved_by": request.reviewer,
        "approval_note": request.approval_note,
        "message": (
            "Imported rows were appended as unverified observations. "
            "Reviewer verification is still required."
        ),
    }


@app.get(
    "/api/v1/monitoring-alerts",
    response_model=dict[str, Any],
    tags=["monitoring"],
)
def monitoring_alerts(as_of: date | None = None) -> dict[str, Any]:
    """Return administrative follow-up flags from latest saved monitoring plans."""
    return build_monitoring_alerts(list_monitoring_records(), as_of=as_of)


@app.get(
    "/api/v1/monitoring-alert-reviews",
    response_model=list[dict[str, Any]],
    tags=["monitoring"],
)
def monitoring_alert_reviews() -> list[dict[str, Any]]:
    """Return the latest append-only reviewer disposition for each alert."""
    return list_monitoring_alert_reviews()


@app.post(
    "/api/v1/monitoring-alert-reviews",
    response_model=dict[str, Any],
    status_code=201,
    tags=["monitoring"],
)
def review_monitoring_alert(request: MonitoringAlertReviewRequest) -> dict[str, Any]:
    """Append a reviewer disposition for an alert which is still active."""
    active = build_monitoring_alerts(list_monitoring_records())
    match = next((item for item in active["alerts"] if item["alert_id"] == request.alert_id), None)
    if match is None:
        raise HTTPException(status_code=404, detail="Active monitoring alert not found")
    if match["plan_id"] != request.plan_id or match["indicator_id"] != request.indicator_id:
        raise HTTPException(
            status_code=422, detail="Alert identity does not match the active alert"
        )
    try:
        return record_monitoring_alert_review(
            request.alert_id,
            request.plan_id,
            request.indicator_id,
            request.disposition,
            request.reviewer,
            request.notes,
        )
    except MonitoringError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get(
    "/api/v1/monitoring-plans/{plan_id}",
    response_model=dict[str, Any],
    tags=["monitoring"],
)
def read_monitoring_plan(plan_id: str) -> dict[str, Any]:
    """Read the latest persisted monitoring plan."""
    record = get_monitoring_record(plan_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Monitoring plan not found")
    return record


@app.put(
    "/api/v1/monitoring-plans/{plan_id}",
    response_model=dict[str, Any],
    tags=["monitoring"],
)
def revise_monitoring_plan(
    plan_id: str,
    request: MonitoringRecordUpdateRequest,
) -> dict[str, Any]:
    """Append a new monitoring version using optimistic concurrency."""
    try:
        return update_monitoring_record(plan_id, request.manifest, request.expected_version)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Monitoring plan not found") from error
    except MonitoringRecordConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except MonitoringError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get(
    "/api/v1/monitoring-evidence/integrity",
    response_model=dict[str, Any],
    tags=["monitoring"],
)
def get_monitoring_evidence_integrity() -> dict[str, Any]:
    """Summarise attachment integrity and observation evidence coverage."""
    try:
        return build_evidence_integrity_report()
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.post(
    "/api/v1/monitoring-plans/{plan_id}/observations/{indicator_id}/{observation_date}/evidence",
    response_model=dict[str, Any],
    status_code=201,
    tags=["monitoring"],
)
async def upload_observation_evidence(
    plan_id: str,
    indicator_id: str,
    observation_date: str,
    file: Annotated[UploadFile, File()],
    source_description: str = Form(..., min_length=1, max_length=1000),
    uploaded_by: str = Form(..., min_length=1, max_length=200),
    expected_version: int = Form(..., ge=1),
) -> dict[str, Any]:
    """Attach bounded source material to the exact plan version shown to the uploader."""
    content = await file.read(MAX_ATTACHMENT_BYTES + 1)
    if len(content) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(status_code=413, detail="Attachment exceeds 10 MiB")
    try:
        return register_observation_attachment(
            plan_id,
            indicator_id,
            observation_date,
            file.filename or "",
            file.content_type or "",
            content,
            source_description,
            uploaded_by,
            expected_version,
        )
    except MonitoringEvidenceConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except MonitoringEvidenceError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get(
    "/api/v1/monitoring-plans/{plan_id}/observations/{indicator_id}/{observation_date}/evidence",
    response_model=list[dict[str, Any]],
    tags=["monitoring"],
)
def get_observation_evidence(
    plan_id: str,
    indicator_id: str,
    observation_date: str,
) -> list[dict[str, Any]]:
    """List provenance metadata for attachments linked to one observation."""
    return list_observation_attachments(plan_id, indicator_id, observation_date)


@app.get(
    "/api/v1/monitoring-evidence/{attachment_id}/content",
    tags=["monitoring"],
)
def download_observation_evidence(attachment_id: str) -> Response:
    """Return a checksum-verified attachment as a non-inline download."""
    try:
        result = read_observation_attachment(attachment_id)
    except MonitoringEvidenceError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Evidence attachment not found")
    metadata, content = result
    return Response(
        content=content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{metadata["filename"]}"',
            "X-Content-SHA256": metadata["sha256"],
            "X-Evidence-Status": metadata["evidence_status"],
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.post(
    "/api/v1/monitoring-plans/{plan_id}/observations/{indicator_id}/{observation_date}/review",
    response_model=dict[str, Any],
    tags=["monitoring"],
)
def review_monitoring_observation(
    plan_id: str,
    indicator_id: str,
    observation_date: str,
    request: MonitoringObservationReviewRequest,
) -> dict[str, Any]:
    """Review one observation and append an immutable monitoring version."""
    record = get_monitoring_record(plan_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Monitoring plan not found")
    if not verify_monitoring_history(plan_id):
        raise HTTPException(
            status_code=409,
            detail="Monitoring plan history failed integrity verification; review is blocked",
        )
    if record["version"] != request.expected_version:
        raise HTTPException(
            status_code=409,
            detail="Monitoring plan changed; reload before reviewing this observation",
        )
    try:
        if len(set(request.reviewed_attachment_ids)) != len(request.reviewed_attachment_ids):
            raise MonitoringError("reviewed_attachment_ids must be unique")
        available = {
            item["attachment_id"]: item
            for item in list_observation_attachments(plan_id, indicator_id, observation_date)
        }
        reviewed_attachments: list[dict[str, Any]] = []
        for attachment_id in request.reviewed_attachment_ids:
            if attachment_id not in available:
                raise MonitoringError(
                    f"Attachment {attachment_id} is not linked to this observation"
                )
            verified_attachment = read_observation_attachment(attachment_id)
            if verified_attachment is None:
                raise MonitoringEvidenceError("Selected attachment no longer exists")
            metadata, _content = verified_attachment
            reviewed_attachments.append(
                {
                    "attachment_id": metadata["attachment_id"],
                    "filename": metadata["filename"],
                    "media_type": metadata["media_type"],
                    "sha256": metadata["sha256"],
                    "checksum_verified_at": datetime.now(UTC).isoformat(),
                }
            )
        revised = apply_observation_review(
            record["manifest"],
            indicator_id,
            observation_date,
            request.action,
            request.reviewer,
            request.notes,
            request.corrected_value,
            request.corrected_source_reference,
            request.corrected_method,
            request.review_checklist.model_dump() if request.review_checklist is not None else None,
            reviewed_attachments,
        )
        saved = update_monitoring_record(
            plan_id,
            revised,
            request.expected_version,
            allow_observation_review=True,
        )
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Indicator or observation not found") from error
    except MonitoringEvidenceError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except MonitoringRecordConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except MonitoringError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        **saved,
        "review_action": request.action,
        "reviewer": request.reviewer.strip(),
        "review_note": request.notes.strip(),
        "reviewed_attachment_count": len(reviewed_attachments),
    }


@app.get(
    "/api/v1/monitoring-plans/{plan_id}/report.pdf",
    tags=["monitoring"],
)
def download_monitoring_report(plan_id: str) -> Response:
    """Download a point-in-time PDF report with separately identified plan/evidence snapshots."""
    snapshot = get_monitoring_snapshot(plan_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Monitoring plan not found")
    manifest = snapshot["record"]["manifest"]
    observation_refs = {
        (indicator["indicator_id"], observation["date"])
        for indicator in manifest["indicators"]
        for observation in indicator["observations"]
    }
    try:
        evidence_snapshot = capture_plan_evidence_snapshot(
            plan_id,
            snapshot["snapshot_id"],
            observation_refs,
        )
    except (MonitoringEvidenceError, OSError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    record = {
        **snapshot["record"],
        "snapshot_id": snapshot["snapshot_id"],
        "snapshot_captured_at": snapshot["captured_at"],
        "evidence_snapshot_id": evidence_snapshot["evidence_snapshot_id"],
        "evidence_snapshot_captured_at": evidence_snapshot["captured_at"],
        "report_snapshot_id": evidence_snapshot["report_snapshot_id"],
    }
    history = snapshot["history"]
    history_verified = snapshot["history_verified"]
    attachments = evidence_snapshot["attachments"]
    attachment_refs = {
        (item["indicator_id"], item["observation_date"])
        for item in attachments
        if item["observation_reference_exists"]
    }
    observations = [
        (indicator, observation)
        for indicator in manifest["indicators"]
        for observation in indicator["observations"]
    ]
    verified = sum(
        observation["verification_status"] == "verified" for _indicator, observation in observations
    )
    rejected = sum(
        observation["verification_status"] == "rejected" for _indicator, observation in observations
    )
    unverified = sum(
        observation["verification_status"] == "recorded_unverified"
        for _indicator, observation in observations
    )
    evidence_counts = evidence_snapshot["counts"]
    scoped_integrity = {
        "status": "review_required",
        "generated_at": evidence_snapshot["captured_at"],
        "snapshot_id": evidence_snapshot["evidence_snapshot_id"],
        "attachment_integrity": {
            "attachments": evidence_counts["attachments"],
            "intact": evidence_counts["intact"],
            "missing_objects": evidence_counts["missing_objects"],
            "checksum_failures": evidence_counts["checksum_failures"],
            "duplicate_files": evidence_counts["duplicate_files"],
            "unsupported_types": evidence_counts["unsupported_types"],
            "missing_metadata_events": sum(
                item["metadata_integrity_status"] == "missing_event" for item in attachments
            ),
            "metadata_chain_failures": sum(
                item["metadata_integrity_status"] == "invalid_event" for item in attachments
            ),
            "metadata_mismatches": sum(
                item["metadata_integrity_status"] == "metadata_mismatch" for item in attachments
            ),
            "unreadable_objects": evidence_counts["unreadable_objects"],
            "oversized_objects": evidence_counts["oversized_objects"],
            "capture_limit_exceeded": evidence_counts["capture_limit_exceeded"],
            "orphan_attachments": evidence_counts["orphan_attachments"],
        },
        "attachment_inventory": [
            {key: value for key, value in item.items() if key != "content_bytes"}
            for item in attachments
        ],
        "plan_snapshot_id": evidence_snapshot["plan_snapshot_id"],
        "evidence_snapshot_id": evidence_snapshot["evidence_snapshot_id"],
        "report_snapshot_id": evidence_snapshot["report_snapshot_id"],
        "observation_coverage": {
            "observations": len(observations),
            "observations_with_attachments": sum(
                (indicator["indicator_id"], observation["date"]) in attachment_refs
                for indicator, observation in observations
            ),
            "observations_without_attachments": sum(
                (indicator["indicator_id"], observation["date"]) not in attachment_refs
                for indicator, observation in observations
            ),
            "observations_awaiting_measurement_review": unverified,
            "verified_observations": verified,
            "rejected_observations": rejected,
        },
        "limitations": evidence_snapshot["limitations"],
    }
    alert_reviews = snapshot["alert_reviews"]
    try:
        pdf = build_monitoring_pdf_report(
            record,
            history,
            history_verified,
            alert_reviews,
            scoped_integrity,
            import_batches=snapshot["import_batches"],
        )
    except (KeyError, TypeError, ValueError) as error:
        raise HTTPException(
            status_code=409,
            detail=f"Monitoring report could not be generated: {error}",
        ) from error
    safe_id = re.sub(r"[^A-Za-z0-9._-]", "_", plan_id)[:100] or "plan"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="monitoring-report-{safe_id}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "X-Monitoring-Snapshot-ID": snapshot["snapshot_id"],
            "X-Monitoring-Record-Version": str(record["version"]),
            "X-Monitoring-Record-Hash": record["record_hash"],
            "X-Monitoring-Evidence-Snapshot-ID": evidence_snapshot["evidence_snapshot_id"],
            "X-Monitoring-Report-Snapshot-ID": evidence_snapshot["report_snapshot_id"],
        },
    )


@app.get(
    "/api/v1/monitoring-plans/{plan_id}/report-consistency",
    tags=["monitoring"],
)
def read_monitoring_report_consistency(plan_id: str) -> dict[str, Any]:
    """Compare one frozen plan snapshot with a separately captured evidence snapshot."""
    snapshot = get_monitoring_snapshot(plan_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Monitoring plan not found")
    manifest = snapshot["record"]["manifest"]
    observations = [
        {
            "indicator_id": indicator["indicator_id"],
            "date": observation["date"],
            "verification_status": observation["verification_status"],
        }
        for indicator in manifest["indicators"]
        for observation in indicator["observations"]
    ]
    observation_refs = {(item["indicator_id"], item["date"]) for item in observations}
    try:
        evidence_snapshot = capture_plan_evidence_snapshot(
            plan_id,
            snapshot["snapshot_id"],
            observation_refs,
        )
    except (MonitoringEvidenceError, OSError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    attachments = evidence_snapshot["attachments"]
    assessment_summary = snapshot["record"]["assessment"].get("summary", {})
    observed_verified = sum(item["verification_status"] == "verified" for item in observations)
    observed_rejected = sum(item["verification_status"] == "rejected" for item in observations)
    assessment_count_mismatches = []
    for field, observed in (
        ("verified_observation_count", observed_verified),
        ("rejected_observation_count", observed_rejected),
    ):
        if assessment_summary.get(field) != observed:
            assessment_count_mismatches.append(
                {
                    "field": field,
                    "assessment_value": assessment_summary.get(field),
                    "observation_inventory_value": observed,
                }
            )
    discrepancies = [
        {
            "attachment_id": item["attachment_id"],
            "type": "orphan_attachment_reference",
            "indicator_id": item["indicator_id"],
            "observation_date": item["observation_date"],
        }
        for item in attachments
        if not item["observation_reference_exists"]
    ]
    discrepancies.extend(
        {"type": "assessment_observation_count_mismatch", **item}
        for item in assessment_count_mismatches
    )
    discrepancies.extend(
        {
            "attachment_id": item["attachment_id"],
            "type": "attachment_integrity_issue",
            "integrity_status": item["integrity_status"],
            "metadata_integrity_status": item["metadata_integrity_status"],
        }
        for item in attachments
        if item["integrity_status"] != "intact"
        or item["metadata_integrity_status"] != "intact"
        or item["duplicate_checksum"]
    )
    counts = {
        "observations": len(observations),
        "verified": observed_verified,
        "unverified": sum(
            item["verification_status"] == "recorded_unverified" for item in observations
        ),
        "rejected": observed_rejected,
        **evidence_snapshot["counts"],
        "attachments_intact": evidence_snapshot["counts"]["intact"],
        "attachments_missing": evidence_snapshot["counts"]["missing_objects"],
        "attachment_checksum_failures": evidence_snapshot["counts"]["checksum_failures"],
        "attachment_metadata_issues": evidence_snapshot["counts"]["metadata_issues"],
        "alert_review_dispositions": len(snapshot["alert_reviews"]),
    }
    return {
        "report_type": "monitoring_report_consistency_snapshot",
        "status": (
            "consistent_snapshot"
            if snapshot["history_verified"] and not discrepancies
            else "review_required"
        ),
        "snapshot_id": snapshot["snapshot_id"],
        "captured_at": snapshot["captured_at"],
        "evidence_snapshot_id": evidence_snapshot["evidence_snapshot_id"],
        "evidence_captured_at": evidence_snapshot["captured_at"],
        "report_snapshot_id": evidence_snapshot["report_snapshot_id"],
        "plan_id": plan_id,
        "record_version": snapshot["record"]["version"],
        "record_hash": snapshot["record"]["record_hash"],
        "history_chain_verified": snapshot["history_verified"],
        "assessment_count_mismatches": assessment_count_mismatches,
        "counts": counts,
        "alert_reviews": snapshot["alert_reviews"],
        "observations": observations,
        "attachments": [
            {key: value for key, value in item.items() if key != "content_bytes"}
            for item in attachments
        ],
        "discrepancies": discrepancies,
        "limitations": [
            "The plan record, event history, alert reviews and import batches share one monitoring-database snapshot.",
            "Evidence metadata and metadata events share a separate evidence-database read transaction.",
            "Attachment bytes are read once and hashed; file-system changes during or after capture are not locked.",
            "The combined report snapshot ID binds the plan snapshot ID to the captured evidence inventory digest.",
            "The plan and evidence databases do not share an atomic transaction.",
            "A checksum does not prove source authenticity, authorship or measurement accuracy.",
            "No CSV report export is currently included in this consistency contract.",
        ],
    }


@app.get(
    "/api/v1/monitoring-plans/{plan_id}/audit-export",
    tags=["monitoring"],
)
def export_monitoring_plan_audit(plan_id: str) -> Response:
    """Download a portable ZIP audit package for one monitoring plan."""
    try:
        snapshot = get_monitoring_snapshot(plan_id)
        if snapshot is None:
            raise KeyError(plan_id)
        manifest = snapshot["record"]["manifest"]
        observation_refs = {
            (indicator["indicator_id"], observation["date"])
            for indicator in manifest["indicators"]
            for observation in indicator["observations"]
        }
        evidence_snapshot = capture_plan_evidence_snapshot(
            plan_id,
            snapshot["snapshot_id"],
            observation_refs,
        )
        filename, package = build_monitoring_audit_export(
            plan_id,
            snapshot=snapshot,
            evidence_snapshot=evidence_snapshot,
        )
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Monitoring plan not found") from error
    except (MonitoringExportError, MonitoringEvidenceError, OSError, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return Response(
        content=package,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "X-Monitoring-Snapshot-ID": snapshot["snapshot_id"],
            "X-Monitoring-Record-Version": str(snapshot["record"]["version"]),
            "X-Monitoring-Record-Hash": snapshot["record"]["record_hash"],
            "X-Monitoring-Evidence-Snapshot-ID": evidence_snapshot["evidence_snapshot_id"],
            "X-Monitoring-Report-Snapshot-ID": evidence_snapshot["report_snapshot_id"],
        },
    )


@app.get(
    "/api/v1/monitoring-plans/{plan_id}/history",
    response_model=dict[str, Any],
    tags=["monitoring"],
)
def read_monitoring_plan_history(plan_id: str) -> dict[str, Any]:
    """Return immutable plan versions and hash-chain verification status."""
    events = get_monitoring_history(plan_id)
    if events is None:
        raise HTTPException(status_code=404, detail="Monitoring plan not found")
    return {
        "plan_id": plan_id,
        "verified": verify_monitoring_history(plan_id),
        "events": events,
    }


@app.post(
    "/api/v1/interventions/monitoring-assess",
    response_model=dict[str, Any],
    tags=["planning"],
)
def assess_intervention_monitoring(
    request: InterventionMonitoringRequest,
) -> dict[str, Any]:
    """Validate a monitoring plan without asserting delivery or intervention impact."""
    try:
        return assess_monitoring_plan(request.manifest)
    except MonitoringError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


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


@app.get("/api/v1/integrated-dataset", tags=["integrated"])
def integrated_dataset() -> dict[str, Any]:
    """Return the canonical 26-area cross-source analytical dataset."""
    return get_integrated_dataset()


@app.get("/api/v1/planning-areas/{area_id}", tags=["integrated"])
def integrated_planning_area(area_id: str) -> dict[str, Any]:
    """Return one exact planning-area record from the integrated dataset."""
    return get_integrated_planning_area(area_id)


@app.get("/api/v1/indicator-catalogue", tags=["indicators"])
def indicator_catalogue() -> dict[str, Any]:
    """Return the 15 registered indicator definitions and review statuses."""
    profile = get_indicator_profile()
    review = get_indicator_review()
    review_by_id = {
        item["indicator_id"]: item for item in review["indicators"] if isinstance(item, dict)
    }
    return {
        "record_type": "blantyre_indicator_catalogue",
        "schema_version": "1.0",
        "area_count": profile["boundary"]["area_count"],
        "indicator_count": profile["indicator_count"],
        "overall_review_status": review["status"],
        "indicators": [
            {
                **indicator,
                "review_status": (
                    review_by_id.get(indicator["indicator_id"], {}).get("status")
                    or "review_required"
                ),
            }
            for indicator in profile["indicators"]
        ],
        "limitations": profile["limitations"],
    }


@app.get("/api/v1/indicator-review", tags=["indicators"])
def indicator_review() -> dict[str, Any]:
    """Return the evidence-gated indicator review assessment."""
    return get_indicator_review()


@app.get("/api/v1/indicator-readiness", tags=["indicators"])
def indicator_readiness() -> dict[str, Any]:
    """Return analytical readiness and comparison eligibility."""
    return get_indicator_readiness()


@app.get("/api/v1/integrated-dataset.csv", tags=["integrated"])
def download_integrated_dataset_csv() -> Response:
    """Export the validated integrated planning-area CSV."""
    report = get_integrated_dataset()
    buffer = io.StringIO(newline="")
    records = report["records"]
    fields = list(records[0].keys()) if records else ["ID_"]
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="raise")
    writer.writeheader()
    for row in records:
        writer.writerow(
            {
                key: json.dumps(value, sort_keys=True) if isinstance(value, (dict, list)) else value
                for key, value in row.items()
            }
        )
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="blantyre_26_area_integrated_dataset.csv"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Integrated-Status": "review_required",
        },
    )


@app.get(
    "/api/v1/analytical-screening",
    response_model=AnalyticalScreeningResponse,
    tags=["spatial"],
)
def analytical_screening() -> AnalyticalScreeningResponse:
    """Return the published ward screening dataset when provenance checks pass."""
    return get_analytical_screening()


@app.get("/api/v1/worldcover-indicators", tags=["spatial"])
def worldcover_indicators() -> dict[str, Any]:
    """Return boundary-checked ESA WorldCover class-area proportions."""
    return get_worldcover_indicators()


@app.get("/api/v1/worldcover-indicators.csv", tags=["spatial"])
def download_worldcover_indicators_csv() -> Response:
    """Export class areas and fractions in a spreadsheet-safe long-form CSV."""
    report = get_worldcover_indicators()
    fields = [
        report["area_id_field"],
        "reference_year",
        "product_version",
        "class_code",
        "class_name",
        "class_area_km2",
        "class_fraction",
        "valid_classified_area_km2",
        "valid_pixel_count",
        "nodata_pixel_count",
        "unsupported_class_pixel_count",
        "polygon_pixel_count",
        "valid_pixel_fraction",
        "status",
    ]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="raise")
    writer.writeheader()
    for record in report["records"]:
        raw_identifier = str(record[report["area_id_field"]])
        safe_identifier = (
            "'" + raw_identifier
            if raw_identifier.lstrip().startswith(("=", "+", "-", "@", "\t", "\r"))
            else raw_identifier
        )
        for code, class_name in report["class_legend"].items():
            writer.writerow(
                {
                    report["area_id_field"]: safe_identifier,
                    "reference_year": report["reference_year"],
                    "product_version": report["product_version"],
                    "class_code": code,
                    "class_name": class_name,
                    "class_area_km2": record["class_area_km2"][code],
                    "class_fraction": record["class_fraction"][code],
                    "valid_classified_area_km2": record["valid_classified_area_km2"],
                    "valid_pixel_count": record["valid_pixel_count"],
                    "nodata_pixel_count": record["nodata_pixel_count"],
                    "unsupported_class_pixel_count": record["unsupported_class_pixel_count"],
                    "polygon_pixel_count": record["polygon_pixel_count"],
                    "valid_pixel_fraction": record["valid_pixel_fraction"],
                    "status": record["status"],
                }
            )
    attribution = (
        "Copyright ESA WorldCover project 2021; "
        "Contains modified Copernicus Sentinel data (2021), processed by ESA WorldCover consortium"
    )
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="blantyre_worldcover_2021_class_areas.csv"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Screening-Boundary-SHA256": report["provenance"]["boundary_sha256"],
            "X-Data-Attribution": attribution,
            "X-Data-Licence": "CC BY 4.0",
        },
    )


@app.get("/api/v1/vegetation-indicators", tags=["spatial"])
def vegetation_indicators() -> dict[str, Any]:
    """Return boundary-checked Sentinel-2 NDVI planning-area summaries."""
    return get_vegetation_indicators()


@app.get("/api/v1/vegetation-indicators.csv", tags=["spatial"])
def download_vegetation_indicators_csv() -> Response:
    """Export NDVI planning-area statistics with pixel support and scene provenance."""
    report = get_vegetation_indicators()
    fields = [
        report["area_id_field"],
        "ndvi_mean",
        "ndvi_median",
        "ndvi_p10",
        "ndvi_p90",
        "valid_pixel_count",
        "polygon_pixel_count",
        "valid_pixel_fraction",
        "status",
        "scene_id",
        "acquired_at",
        "boundary_sha256",
    ]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="raise")
    writer.writeheader()
    for record in report["records"]:
        raw_identifier = str(record[report["area_id_field"]])
        safe_identifier = (
            "'" + raw_identifier
            if raw_identifier.lstrip().startswith(("=", "+", "-", "@", "\t", "\r"))
            else raw_identifier
        )
        writer.writerow(
            {
                report["area_id_field"]: safe_identifier,
                "ndvi_mean": record["ndvi_mean"],
                "ndvi_median": record["ndvi_median"],
                "ndvi_p10": record["ndvi_p10"],
                "ndvi_p90": record["ndvi_p90"],
                "valid_pixel_count": record["valid_pixel_count"],
                "polygon_pixel_count": record["polygon_pixel_count"],
                "valid_pixel_fraction": record["valid_pixel_fraction"],
                "status": record["status"],
                "scene_id": report["provenance"].get("scene_id"),
                "acquired_at": report["provenance"].get("acquired_at"),
                "boundary_sha256": report["provenance"]["boundary_sha256"],
            }
        )
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="blantyre_sentinel2_ndvi_planning_areas.csv"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Screening-Boundary-SHA256": report["provenance"]["boundary_sha256"],
            "X-Data-Source": "Sentinel-2 Level-2A",
            "X-Index-Definition": "(B08 - B04) / (B08 + B04)",
            "X-Interpretation-Limit": "Spectral vegetation greenness; not canopy, shade, cooling or heat risk",
        },
    )


@app.get("/api/v1/osm-context-geometry", tags=["spatial"])
def osm_context_geometry() -> dict[str, Any]:
    """Return the clipped OSM feature geometry for optional map overlays."""
    return get_osm_context_extract()


@app.get("/api/v1/osm-area-indicators", response_model=OSMAreaIndicatorsResponse, tags=["spatial"])
def osm_area_indicators() -> OSMAreaIndicatorsResponse:
    """Return mapped OSM context indicators with boundary and provenance checks."""
    return get_osm_area_indicators()


@app.get("/api/v1/osm-area-indicators.csv", tags=["spatial"])
def download_osm_area_indicators_csv() -> Response:
    """Export the same boundary-checked OSM indicator records as CSV."""
    report = get_osm_area_indicators()
    fields = list(report.records[0]) if report.records else [report.area_id_field]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="raise")
    writer.writeheader()
    for row in report.records:
        writer.writerow(
            {
                key: json.dumps(value, sort_keys=True) if isinstance(value, (dict, list)) else value
                for key, value in row.items()
            }
        )
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="blantyre_osm_context_indicators.csv"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Screening-Boundary-SHA256": report.provenance["osm_study_boundary_sha256"],
            "X-OSM-Attribution": "Copyright OpenStreetMap contributors",
        },
    )


@app.get("/api/v1/analytical-screening.csv", tags=["spatial"])
def download_analytical_screening_csv() -> Response:
    """Export the same provenance-checked screening records as a CSV download."""
    report = get_analytical_screening()
    fields = list(report.records[0]) if report.records else [report.area_id_field]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="raise")
    writer.writeheader()
    writer.writerows(report.records)
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="blantyre_analytical_screening.csv"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Screening-Boundary-SHA256": report.provenance["boundary_sha256"],
            "X-Null-Value-Semantics": "empty CSV cells; use JSON for explicit null values",
        },
    )


def main() -> None:
    """Run the local development API."""
    import uvicorn

    uvicorn.run("heatadapt.api:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
