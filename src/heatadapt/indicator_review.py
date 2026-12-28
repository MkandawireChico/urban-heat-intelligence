"""Structured review gates for area-level heat and vulnerability indicators.

A completed review records a screening decision. It does not certify truth,
policy suitability, legal authority or clinical validity.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

CRITERIA = {
    "source_authority",
    "construct_validity",
    "geographic_allocation",
    "temporal_relevance",
    "denominator_integrity",
    "privacy_and_ethics",
    "uncertainty_and_missingness",
    "representativeness",
    "transferability",
    "decision_relevance",
}
VERDICTS = {"pass", "concern", "fail", "not_assessed"}
CRITICAL_CRITERIA = {
    "source_authority",
    "construct_validity",
    "geographic_allocation",
    "denominator_integrity",
    "privacy_and_ethics",
}


class IndicatorReviewError(ValueError):
    """Raised when an indicator review is incomplete or inconsistent."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def assess_indicator_reviews(
    profile_path: str | Path,
    review_path: str | Path,
) -> dict[str, Any]:
    """Assess submitted indicator reviews against the profile's exact manifest."""
    profile_file = Path(profile_path).resolve()
    review_file = Path(review_path).resolve()
    try:
        profile_bytes = profile_file.read_bytes()
        profile = json.loads(profile_bytes)
        review_bytes = review_file.read_bytes()
        review_manifest = json.loads(review_bytes)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise IndicatorReviewError(f"Cannot read review inputs: {error}") from error
    if (
        not isinstance(profile, dict)
        or profile.get("record_type") != "multi_source_heat_vulnerability_profile"
    ):
        raise IndicatorReviewError("Profile is not a supported indicator profile")
    if not isinstance(review_manifest, dict) or review_manifest.get("schema_version") != "1.0":
        raise IndicatorReviewError("Review manifest schema_version must be 1.0")
    expected_profile_hash = review_manifest.get("profile_sha256")
    actual_profile_hash = _sha256(profile_file)
    if expected_profile_hash != actual_profile_hash:
        raise IndicatorReviewError("Profile checksum does not match review manifest")
    profile_ids = {
        item.get("indicator_id") for item in profile.get("indicators", []) if isinstance(item, dict)
    }
    raw_reviews = review_manifest.get("reviews")
    if not isinstance(raw_reviews, list):
        raise IndicatorReviewError("Review manifest requires a reviews array")
    reviews_by_id: dict[str, dict[str, Any]] = {}
    for review in raw_reviews:
        if not isinstance(review, dict):
            raise IndicatorReviewError("Each indicator review must be an object")
        indicator_id = review.get("indicator_id")
        if not isinstance(indicator_id, str) or not indicator_id.strip():
            raise IndicatorReviewError("Each review requires an indicator_id")
        if indicator_id in reviews_by_id:
            raise IndicatorReviewError(f"Duplicate review for {indicator_id}")
        if indicator_id not in profile_ids:
            raise IndicatorReviewError(f"Review references unknown indicator {indicator_id}")
        reviews_by_id[indicator_id] = review

    results: list[dict[str, Any]] = []
    for indicator in profile.get("indicators", []):
        indicator_id = indicator["indicator_id"]
        review = reviews_by_id.get(indicator_id)
        if review is None:
            results.append(
                {
                    "indicator_id": indicator_id,
                    "status": "review_required",
                    "criteria": {},
                    "missing_criteria": sorted(CRITERIA),
                    "reviewer": None,
                    "review_date": None,
                    "rationale": "No review submitted for this indicator.",
                }
            )
            continue
        raw_criteria = review.get("criteria")
        if not isinstance(raw_criteria, dict):
            raise IndicatorReviewError(f"{indicator_id} criteria must be an object")
        unknown = set(raw_criteria) - CRITERIA
        if unknown:
            raise IndicatorReviewError(f"{indicator_id} has unknown criteria: {sorted(unknown)}")
        criteria_results: dict[str, dict[str, Any]] = {}
        for criterion in sorted(CRITERIA):
            item = raw_criteria.get(criterion)
            if not isinstance(item, dict):
                criteria_results[criterion] = {
                    "verdict": "not_assessed",
                    "evidence_reference": None,
                    "notes": "",
                }
                continue
            verdict = item.get("verdict")
            if verdict not in VERDICTS:
                raise IndicatorReviewError(
                    f"{indicator_id}.{criterion} verdict must be one of {sorted(VERDICTS)}"
                )
            notes = item.get("notes", "")
            evidence = item.get("evidence_reference")
            if not isinstance(notes, str) or not isinstance(evidence, (str, type(None))):
                raise IndicatorReviewError(
                    f"{indicator_id}.{criterion} notes/evidence have invalid types"
                )
            if verdict in {"pass", "concern", "fail"} and not notes.strip():
                raise IndicatorReviewError(
                    f"{indicator_id}.{criterion} requires notes for verdict {verdict}"
                )
            if verdict == "pass" and not evidence:
                raise IndicatorReviewError(
                    f"{indicator_id}.{criterion} requires an evidence_reference to pass"
                )
            criteria_results[criterion] = {
                "verdict": verdict,
                "evidence_reference": evidence,
                "notes": notes.strip(),
            }
        verdicts = {key: value["verdict"] for key, value in criteria_results.items()}
        failed_critical = sorted(key for key in CRITICAL_CRITERIA if verdicts[key] == "fail")
        missing = sorted(key for key, verdict in verdicts.items() if verdict == "not_assessed")
        concerns = sorted(key for key, verdict in verdicts.items() if verdict == "concern")
        failures = sorted(key for key, verdict in verdicts.items() if verdict == "fail")
        reviewer = review.get("reviewer")
        review_date = review.get("review_date")
        rationale = review.get("rationale", "")
        if reviewer is not None and (not isinstance(reviewer, str) or not reviewer.strip()):
            raise IndicatorReviewError(f"{indicator_id} reviewer must be non-empty text")
        if review_date is not None:
            if not isinstance(review_date, str):
                raise IndicatorReviewError(f"{indicator_id} review_date must be ISO date text")
            try:
                parsed_date = date.fromisoformat(review_date)
            except ValueError as error:
                raise IndicatorReviewError(
                    f"{indicator_id} review_date must be ISO date"
                ) from error
            if parsed_date > date.today():
                raise IndicatorReviewError(f"{indicator_id} review_date cannot be in the future")
        if not isinstance(rationale, str):
            raise IndicatorReviewError(f"{indicator_id} rationale must be text")
        if failed_critical:
            status = "rejected"
        elif (
            missing
            or concerns
            or failures
            or not reviewer
            or not review_date
            or not rationale.strip()
        ):
            status = "review_required"
        else:
            status = "approved_for_screening"
        results.append(
            {
                "indicator_id": indicator_id,
                "status": status,
                "criteria": criteria_results,
                "missing_criteria": missing,
                "concern_criteria": concerns,
                "failed_criteria": failures,
                "failed_critical_criteria": failed_critical,
                "reviewer": reviewer,
                "review_date": review_date,
                "rationale": rationale.strip(),
            }
        )

    summary = {
        "approved_for_screening": sum(
            item["status"] == "approved_for_screening" for item in results
        ),
        "review_required": sum(item["status"] == "review_required" for item in results),
        "rejected": sum(item["status"] == "rejected" for item in results),
    }
    overall = (
        "rejected"
        if summary["rejected"]
        else "review_required"
        if summary["review_required"]
        else "approved_for_screening"
    )
    return {
        "record_type": "indicator_review_assessment",
        "schema_version": "1.0",
        "status": overall,
        "profile_sha256": actual_profile_hash,
        "review_manifest_sha256": hashlib.sha256(review_bytes).hexdigest(),
        "indicator_count": len(results),
        "summary": summary,
        "criteria_definitions": {
            "source_authority": "Source identity, custodian, authority, licence and version are documented.",
            "construct_validity": "The measure operationalises the stated concept and does not overclaim it.",
            "geographic_allocation": "The method assigning values to areas is transparent and defensible.",
            "temporal_relevance": "Reference period and update frequency fit the intended decision.",
            "denominator_integrity": "Numerators, denominators, eligibility and zero/missing rules are explicit.",
            "privacy_and_ethics": "Disclosure, consent, sensitivity and aggregation risks have been reviewed.",
            "uncertainty_and_missingness": "Uncertainty, coverage and missingness are quantified or described.",
            "representativeness": "Coverage, sampling and exclusions are assessed for the target population.",
            "transferability": "Context differences and limits on transfer to the study geography are documented.",
            "decision_relevance": "The indicator informs a defined planning question without implying causality.",
        },
        "indicators": results,
        "limitations": [
            "Approval means accepted for screening only, not scientifically validated or endorsed.",
            "A reviewer verdict is an accountable judgement, not an automated quality measurement.",
            "The review does not independently verify source claims or underlying data.",
            "A failed critical criterion rejects the indicator for this profile version.",
            "A non-critical concern or unassessed criterion prevents screening approval.",
            "Review status does not authorise publication of sensitive or restricted data.",
            "Approval does not make indicators from different periods directly comparable.",
            "No composite score, ward ranking or policy recommendation is produced.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile")
    parser.add_argument("review_manifest")
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        result = assess_indicator_reviews(args.profile, args.review_manifest)
        output = Path(args.output)
        if output.exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, IndicatorReviewError) as error:
        parser.exit(1, f"Indicator review failed: {error}\n")
    print(
        json.dumps(
            {
                "status": result["status"],
                "indicator_count": result["indicator_count"],
                "summary": result["summary"],
                "output": args.output,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
