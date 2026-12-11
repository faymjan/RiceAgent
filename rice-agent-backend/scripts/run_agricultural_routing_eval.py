from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.agricultural_routing_eval_service import evaluate_engineering_routes
from app.services.auth_context_service import CurrentUserContext


def main() -> None:
    result = evaluate_engineering_routes(
        current_user=CurrentUserContext(
            user_id="engineering-routing-eval",
            org_id="org-engineering-eval",
            role="platform_admin",
            is_platform_admin=True,
            source="engineering_eval",
        )
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
