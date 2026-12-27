"""Expire due administrator invitations from a scheduled job.

Run with the API environment's restricted PostgreSQL connection:
    PYTHONPATH=src python scripts/expire_admin_invitations.py --limit 200
"""

from __future__ import annotations

import argparse
import json

from heatadapt.admin_governance_store import expire_due_invitations


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=200)
    args = parser.parse_args()
    result = expire_due_invitations(
        limit=args.limit,
        actor_subject="system:invitation-expiry",
    )
    print(json.dumps(result, default=str, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
