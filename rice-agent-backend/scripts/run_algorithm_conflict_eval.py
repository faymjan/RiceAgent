from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.algorithm_conflict_eval_service import evaluate_engineering_conflicts


def main() -> None:
    print(json.dumps(evaluate_engineering_conflicts(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
