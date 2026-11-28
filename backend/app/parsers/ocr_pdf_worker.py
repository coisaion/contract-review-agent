from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import fitz  # noqa: E402

from app.parsers.ocr import _engine, _normalize_result  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf")
    parser.add_argument("output")
    parser.add_argument("pages")
    parser.add_argument("--test-delay", type=float, default=0.0)
    args = parser.parse_args()
    if args.test_delay > 0:
        time.sleep(args.test_delay)

    page_numbers = json.loads(args.pages)
    results: dict[str, dict] = {}
    document = fitz.open(args.pdf)
    try:
        engine = _engine()
        for page_no in page_numbers:
            try:
                page = document[page_no - 1]
                pixmap = page.get_pixmap(matrix=fitz.Matrix(2.2, 2.2), alpha=False)
                normalized = _normalize_result(engine(pixmap.tobytes("png"))[0])
                results[str(page_no)] = {
                    "text": normalized.text,
                    "confidence": normalized.confidence,
                    "line_count": normalized.line_count,
                    "error": None,
                }
            except Exception as exc:
                results[str(page_no)] = {
                    "text": "",
                    "confidence": 0.0,
                    "line_count": 0,
                    "error": f"{type(exc).__name__}: {exc}",
                }
    except Exception:
        traceback.print_exc(file=sys.stderr)
        return 1
    finally:
        document.close()

    Path(args.output).write_text(
        json.dumps(results, ensure_ascii=False),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
