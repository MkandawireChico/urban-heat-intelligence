"""Verify SHA-256 checksums in an exported Supabase Storage bucket.

Export the bucket with object paths preserved, then run:
    python scripts/verify_storage_export.py --export-dir /path/to/uhi-datasets-export

The script is read-only. It never contacts or modifies Supabase.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SNAPSHOT = ROOT / "data/storage_inventory_snapshot.json"


def verify_export(
    export_dir: Path,
    snapshot_path: Path = DEFAULT_SNAPSHOT,
) -> dict[str, Any]:
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    root = export_dir.resolve()
    results: list[dict[str, Any]] = []

    for item in snapshot["objects"]:
        relative_path = Path(item["name"])
        candidate = (root / relative_path).resolve()
        if root not in candidate.parents:
            raise ValueError(f"Storage path escapes export directory: {item['name']}")

        expected_sha256 = item.get("registry_checksum_sha256")
        expected_size = item.get("registry_size_bytes")
        if expected_sha256 is None and item.get("registry_match"):
            raise ValueError(f"Registered object has no checksum: {item['name']}")

        if not candidate.is_file():
            results.append(
                {
                    "storage_path": item["name"],
                    "status": "missing",
                    "expected_sha256": expected_sha256,
                    "expected_size_bytes": expected_size,
                    "actual_sha256": None,
                    "actual_size_bytes": None,
                }
            )
            continue

        digest = hashlib.sha256()
        size = 0
        with candidate.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)

        actual_sha256 = digest.hexdigest()
        checksum_matches = (
            actual_sha256 == expected_sha256
            if expected_sha256 is not None
            else None
        )
        size_matches = (
            size == expected_size if expected_size is not None else None
        )

        if expected_sha256 is None:
            status = "present_unregistered"
        elif checksum_matches and size_matches:
            status = "verified"
        else:
            status = "mismatch"

        results.append(
            {
                "storage_path": item["name"],
                "status": status,
                "expected_sha256": expected_sha256,
                "actual_sha256": actual_sha256,
                "checksum_matches": checksum_matches,
                "expected_size_bytes": expected_size,
                "actual_size_bytes": size,
                "size_matches": size_matches,
            }
        )

    summary = {
        "object_count": len(results),
        "verified": sum(row["status"] == "verified" for row in results),
        "mismatched": sum(row["status"] == "mismatch" for row in results),
        "missing": sum(row["status"] == "missing" for row in results),
        "present_unregistered": sum(
            row["status"] == "present_unregistered" for row in results
        ),
    }
    return {
        "schema_version": "1.0.0",
        "record_type": "storage_export_byte_verification",
        "export_directory": str(root),
        "summary": summary,
        "objects": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-dir", required=True, type=Path)
    parser.add_argument(
        "--snapshot",
        type=Path,
        default=DEFAULT_SNAPSHOT,
        help="Storage inventory snapshot JSON path.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional JSON report output path.",
    )
    args = parser.parse_args()

    report = verify_export(args.export_dir, args.snapshot)
    rendered = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered)

    return 1 if report["summary"]["mismatched"] or report["summary"]["missing"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
