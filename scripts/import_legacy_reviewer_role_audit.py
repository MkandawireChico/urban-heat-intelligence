"""One-time importer for the former local reviewer-role JSONL audit file.

Run after applying the administrator governance migration and before enabling
reviewer-role mutations against the new PostgreSQL audit repository.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from heatadapt.admin_governance_store import import_legacy_reviewer_role_events


def load_and_verify_legacy_events(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"Legacy reviewer audit file was not found: {path}")
    events: list[dict[str, Any]] = []
    previous_hash: str | None = None
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            event = json.loads(raw_line)
        except json.JSONDecodeError as error:
            raise ValueError(f"Invalid JSON in legacy audit line {line_number}") from error
        if not isinstance(event, dict):
            raise ValueError(f"Legacy audit line {line_number} is not an object")
        digest = event.get("event_sha256")
        payload = {key: value for key, value in event.items() if key != "event_sha256"}
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        expected = hashlib.sha256(canonical).hexdigest()
        if digest != expected or event.get("previous_event_sha256") != previous_hash:
            raise ValueError(
                f"Legacy reviewer audit chain failed verification at line {line_number}"
            )
        for field in ("actor_subject", "target_subject"):
            if not isinstance(event.get(field), str) or not event[field]:
                raise ValueError(f"Legacy audit line {line_number} has invalid {field}")
        events.append(event)
        previous_hash = digest
    return events


def main() -> int:
    intake_dir = Path(os.getenv("HEATADAPT_INTAKE_DIR", "data/intake/uploads"))
    legacy_path = intake_dir / "admin" / "reviewer_role_audit.jsonl"
    events = load_and_verify_legacy_events(legacy_path)
    result = import_legacy_reviewer_role_events(events)
    print(
        f"Legacy reviewer audit import complete: "
        f"{result['imported']} imported, {result['skipped']} already present."
    )
    print("The legacy file is retained. Archive it only after verifying the PostgreSQL audit.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
