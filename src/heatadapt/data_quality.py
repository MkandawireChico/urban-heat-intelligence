"""Metadata-led data quality assessment with explicit verification boundaries."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import date
from typing import Literal

CheckStatus = Literal["pass", "warning", "fail", "not_assessed"]


@dataclass(frozen=True, slots=True)
class QualityCheck:
    """One transparent quality check and its evidence boundary."""

    check_id: str
    label: str
    status: CheckStatus
    detail: str


@dataclass(frozen=True, slots=True)
class QualityAssessment:
    """A screening report, not a certificate of analytical fitness."""

    assessment_status: Literal["metadata_assessment"]
    decision_gate: Literal["hold", "review_required"]
    dataset_id: str
    file_name: str
    file_size_bytes: int
    sha256_recorded: str
    checksum_verified: bool
    checks: tuple[QualityCheck, ...]
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "assessment_status": self.assessment_status,
            "decision_gate": self.decision_gate,
            "dataset_id": self.dataset_id,
            "file_name": self.file_name,
            "file_size_bytes": self.file_size_bytes,
            "sha256_recorded": self.sha256_recorded,
            "checksum_verified": self.checksum_verified,
            "checks": [asdict(check) for check in self.checks],
            "limitations": list(self.limitations),
        }


def assess_metadata(
    *,
    dataset_id: str,
    file_name: str,
    file_size_bytes: int,
    sha256: str,
    retrieved_date: date,
    data_start: date | None,
    data_end: date | None,
    declared_crs: str | None,
    expected_crs: str | None,
    feature_count: int | None,
    invalid_geometry_count: int | None,
    missing_required_count: int | None,
    required_value_count: int | None,
    nodata_cell_count: int | None,
    total_cell_count: int | None,
) -> QualityAssessment:
    """Assess supplied metadata and summary counts without reading the source file."""
    checks: list[QualityCheck] = []
    hard_failure = False

    checksum_valid = re.fullmatch(r"[0-9a-fA-F]{64}", sha256) is not None
    checks.append(QualityCheck(
        "checksum_format", "SHA-256 format",
        "pass" if checksum_valid else "fail",
        "A 64-character hexadecimal digest was supplied."
        if checksum_valid else "The supplied digest is not a valid SHA-256 string.",
    ))
    if not checksum_valid:
        hard_failure = True

    checks.append(QualityCheck(
        "file_size", "File size",
        "pass" if file_size_bytes > 0 else "fail",
        f"Reported file size: {file_size_bytes} bytes.",
    ))
    if file_size_bytes <= 0:
        hard_failure = True

    if data_start is None and data_end is None:
        checks.append(QualityCheck(
            "temporal_coverage", "Temporal coverage", "not_assessed",
            "No observation-period dates were supplied.",
        ))
    elif data_start is None or data_end is None:
        checks.append(QualityCheck(
            "temporal_coverage", "Temporal coverage", "warning",
            "Only one endpoint of the observation period was supplied.",
        ))
    else:
        valid_dates = data_start <= data_end and data_end <= retrieved_date
        checks.append(QualityCheck(
            "temporal_coverage", "Temporal coverage",
            "pass" if valid_dates else "fail",
            f"Reported period: {data_start.isoformat()} to {data_end.isoformat()}.",
        ))
        if not valid_dates:
            hard_failure = True

    if expected_crs is None:
        checks.append(QualityCheck(
            "coordinate_reference_system", "Coordinate reference system",
            "not_assessed", "No expected CRS was specified.",
        ))
    elif declared_crs is None:
        checks.append(QualityCheck(
            "coordinate_reference_system", "Coordinate reference system",
            "warning", "Expected CRS is known but the file CRS was not supplied.",
        ))
    else:
        crs_matches = declared_crs.strip().casefold() == expected_crs.strip().casefold()
        checks.append(QualityCheck(
            "coordinate_reference_system", "Coordinate reference system",
            "pass" if crs_matches else "fail",
            f"Declared CRS: {declared_crs}; expected CRS: {expected_crs}.",
        ))
        if not crs_matches:
            hard_failure = True

    if feature_count is not None:
        if feature_count <= 0:
            checks.append(QualityCheck(
                "feature_count", "Vector feature count", "fail",
                "No vector features were reported.",
            ))
            hard_failure = True
        else:
            checks.append(QualityCheck(
                "feature_count", "Vector feature count", "warning",
                f"{feature_count} features reported; uniqueness and completeness "
                "are not established.",
            ))
    else:
        checks.append(QualityCheck(
            "feature_count", "Vector feature count", "not_assessed",
            "No vector feature count supplied.",
        ))

    if invalid_geometry_count is not None:
        if invalid_geometry_count < 0 or (
            feature_count is not None and invalid_geometry_count > feature_count
        ):
            checks.append(QualityCheck(
                "invalid_geometries", "Invalid geometries", "fail",
                "Invalid geometry count is negative or exceeds the reported feature count.",
            ))
            hard_failure = True
        elif invalid_geometry_count > 0:
            checks.append(QualityCheck(
                "invalid_geometries", "Invalid geometries", "fail",
                f"{invalid_geometry_count} invalid geometries reported.",
            ))
            hard_failure = True
        else:
            checks.append(QualityCheck(
                "invalid_geometries", "Invalid geometries", "pass",
                "No invalid geometries reported by the supplied summary.",
            ))
    else:
        checks.append(QualityCheck(
            "invalid_geometries", "Invalid geometries", "not_assessed",
            "No geometry validation summary supplied.",
        ))

    if missing_required_count is not None or required_value_count is not None:
        if (
            missing_required_count is None
            or required_value_count is None
            or required_value_count <= 0
        ):
            checks.append(QualityCheck(
                "required_attributes", "Required attribute completeness", "warning",
                "Missing and total required-value counts must both be supplied, "
                "with a positive total.",
            ))
        elif missing_required_count > required_value_count:
            checks.append(QualityCheck(
                "required_attributes", "Required attribute completeness", "fail",
                "Missing required values exceed the reported total.",
            ))
            hard_failure = True
        else:
            missing_pct = 100 * missing_required_count / required_value_count
            checks.append(QualityCheck(
                "required_attributes", "Required attribute completeness",
                "pass" if missing_required_count == 0 else "warning",
                f"{missing_required_count} of {required_value_count} required values "
                f"missing ({missing_pct:.1f}%).",
            ))
    else:
        checks.append(QualityCheck(
            "required_attributes", "Required attribute completeness", "not_assessed",
            "No required-attribute completeness counts supplied.",
        ))

    if nodata_cell_count is not None or total_cell_count is not None:
        if nodata_cell_count is None or total_cell_count is None or total_cell_count <= 0:
            checks.append(QualityCheck(
                "raster_nodata", "Raster NoData coverage", "warning",
                "NoData and total-cell counts must both be supplied, with a positive total.",
            ))
        elif nodata_cell_count > total_cell_count:
            checks.append(QualityCheck(
                "raster_nodata", "Raster NoData coverage", "fail",
                "NoData cell count exceeds the reported total cell count.",
            ))
            hard_failure = True
        else:
            nodata_pct = 100 * nodata_cell_count / total_cell_count
            checks.append(QualityCheck(
                "raster_nodata", "Raster NoData coverage",
                "pass" if nodata_cell_count == 0 else "warning",
                f"{nodata_cell_count} of {total_cell_count} cells are NoData ({nodata_pct:.1f}%).",
            ))
    else:
        checks.append(QualityCheck(
            "raster_nodata", "Raster NoData coverage", "not_assessed",
            "No raster cell counts supplied.",
        ))

    return QualityAssessment(
        assessment_status="metadata_assessment",
        decision_gate="hold" if hard_failure else "review_required",
        dataset_id=dataset_id,
        file_name=file_name,
        file_size_bytes=file_size_bytes,
        sha256_recorded=sha256.lower(),
        checksum_verified=False,
        checks=tuple(checks),
        limitations=(
            "The API assessed submitted metadata and summary counts; "
            "it did not read or inspect the file.",
            "The SHA-256 digest format was checked, but the digest was not "
            "recomputed from file bytes.",
            "A passing check does not establish source authority, licence compliance, "
            "positional accuracy, topology, completeness or fitness for a "
            "particular analysis.",
            "No automated verification or promotion to the verified catalogue state occurs.",
        ),
    )
