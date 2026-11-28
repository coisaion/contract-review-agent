from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.services.redaction import validate_real_dataset_payload


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate an authorized real-contract redacted evaluation dataset."
    )
    parser.add_argument("dataset", help="Path to the normalized dataset JSON")
    args = parser.parse_args()
    path = Path(args.dataset).resolve()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        validate_real_dataset_payload(payload)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 1
    print(
        f"VALID: {payload['dataset_id']} / {len(payload['cases'])} cases / "
        f"authorization {payload['source_authorization_ref']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
