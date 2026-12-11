from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.adapters import algorithm_registry_store
from app.services.algorithm_scientific_validity_service import annotate_result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Annotate Results Registry records without deleting results or artifacts."
    )
    parser.add_argument("--apply", action="store_true", help="write annotations; default is dry-run")
    args = parser.parse_args()

    payload = algorithm_registry_store.load_results()
    counts: dict[str, int] = {}
    changes = 0
    for result_id, raw in list(payload["results"].items()):
        if not isinstance(raw, dict):
            continue
        updated = annotate_result(raw)
        status = str(updated["scientific_validity"])
        counts[status] = counts.get(status, 0) + 1
        if updated != raw:
            changes += 1
            payload["results"][result_id] = updated
    if args.apply and changes:
        algorithm_registry_store.save_results(payload)
    print(json.dumps({"applied": args.apply, "changes": changes, "counts": counts}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
