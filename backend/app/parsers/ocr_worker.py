from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.parsers.ocr import ocr_image_bytes  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("image")
    parser.add_argument("output")
    parser.add_argument("--test-delay", type=float, default=0.0)
    args = parser.parse_args()
    if args.test_delay > 0:
        time.sleep(args.test_delay)
    result = ocr_image_bytes(Path(args.image).read_bytes())
    Path(args.output).write_text(
        json.dumps(
            {
                "text": result.text,
                "confidence": result.confidence,
                "line_count": result.line_count,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
