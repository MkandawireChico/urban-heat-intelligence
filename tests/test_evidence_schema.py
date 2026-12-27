"""Evidence register schema and appraisal governance tests."""

import pytest
from pydantic import ValidationError

from heatadapt.api import EvidenceRecordResponse, EvidenceRegisterResponse


def valid_record(**overrides: object) -> dict[str, object]:
    record: dict[str, object] = {
        "evidence_id": "source-001",
        "title": "A documented research source",
        "authors": ["Research Team"],
        "publication_year": 2024,
        "publisher": "Journal Publisher",
        "source_url": "https://example.org/paper",
        "evidence_type": "observational",
        "geography": "Southern Africa",
        "climate_context": "Subtropical highland",
        "spatial_temporal_scope": "City scale, 2020-2022",
        "method_summary": "Cross-sectional observational analysis",
        "population_or_setting": "Urban residents",
        "findings_summary": "Summary recorded from the original source.",
        "limitations": ["Limited transferability"],
        "relevance_to_blantyre": "contextual",
        "review_status": "screened",
        "linked_decisions": ["indicator selection"],
        "source_version": "Version of record",
        "last_reviewed": None,
        "reviewer_notes": "",
    }
    record.update(overrides)
    return record


def test_evidence_record_rejects_non_https_source_urls() -> None:
    with pytest.raises(ValidationError, match="valid HTTPS URL"):
        EvidenceRecordResponse.model_validate(valid_record(source_url="http://example.org/paper"))


def test_appraised_record_requires_review_date_and_notes() -> None:
    with pytest.raises(ValidationError, match="last_reviewed"):
        EvidenceRecordResponse.model_validate(valid_record(review_status="appraised"))


def test_appraised_record_accepts_documented_review() -> None:
    record = EvidenceRecordResponse.model_validate(
        valid_record(
            review_status="appraised",
            last_reviewed="2026-11-22",
            reviewer_notes="Methods and limitations reviewed against the original publication.",
        )
    )
    assert record.review_status == "appraised"


def test_direct_local_relevance_requires_blantyre_geography() -> None:
    with pytest.raises(ValidationError, match="geographically situated in Blantyre"):
        EvidenceRecordResponse.model_validate(
            valid_record(relevance_to_blantyre="direct", geography="Lilongwe, Malawi")
        )


def test_evidence_register_rejects_duplicate_ids() -> None:
    record = EvidenceRecordResponse.model_validate(valid_record())
    with pytest.raises(ValidationError, match="IDs must be unique"):
        EvidenceRegisterResponse.model_validate(
            {
                "schema_version": "1.0.0",
                "status": "evidence_register",
                "notice": "Test register.",
                "records": [record, record],
            }
        )


def test_evidence_record_rejects_implausible_publication_year() -> None:
    with pytest.raises(ValidationError):
        EvidenceRecordResponse.model_validate(valid_record(publication_year=1600))


def test_evidence_record_rejects_future_review_date() -> None:
    with pytest.raises(ValidationError, match="cannot be in the future"):
        EvidenceRecordResponse.model_validate(valid_record(last_reviewed="2099-01-01"))
