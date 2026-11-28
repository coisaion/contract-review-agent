from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.parsers.document_parser import parse_document
from app.services.redaction import validate_real_dataset_payload


MAX_SOURCE_BYTES = 20 * 1024 * 1024
DEFAULT_OUTPUT = (
    Path(__file__).resolve().parents[1]
    / "evaluation"
    / "real-redacted-approved.json"
)


def _load_text(case: dict, manifest_dir: Path, *, ocr_enabled: bool) -> str:
    if case.get("text"):
        return str(case["text"]).strip()
    relative = case.get("file")
    if not relative:
        raise ValueError(f"案例 {case.get('id')} 缺少 text 或 file")
    path = (manifest_dir / str(relative)).resolve()
    if manifest_dir not in path.parents:
        raise ValueError(f"案例 {case.get('id')} 的文件路径越界")
    if not path.exists() or not path.is_file():
        raise ValueError(f"案例 {case.get('id')} 的文件不存在")
    if path.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError(f"案例 {case.get('id')} 的文件超过 20 MB")
    mime_type = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".txt": "text/plain",
    }.get(path.suffix.lower())
    if mime_type is None:
        raise ValueError(f"案例 {case.get('id')} 的文件类型不受支持")
    document = parse_document(
        path,
        path.name,
        mime_type,
        ocr_enabled=ocr_enabled,
        max_document_pages=300,
        max_ocr_pages=100,
        max_docx_uncompressed_mb=100,
        max_docx_members=2000,
    )
    return document.full_text.strip()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Import an authorized real-contract dataset into evaluation JSON."
    )
    parser.add_argument("manifest", help="Path to the source authorization manifest")
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT),
        help="Output JSON path. The output is gitignored by default.",
    )
    parser.add_argument(
        "--ocr",
        action="store_true",
        help="Enable local OCR for scanned PDF sources.",
    )
    args = parser.parse_args()
    manifest_path = Path(args.manifest).resolve()
    manifest_dir = manifest_path.parent
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 1
    cases = []
    try:
        for raw_case in manifest.get("cases", []):
            case = dict(raw_case)
            case["text"] = _load_text(
                case,
                manifest_dir,
                ocr_enabled=args.ocr,
            )
            case.pop("file", None)
            cases.append(case)
        payload = {
            "dataset_id": manifest.get("dataset_id"),
            "dataset_kind": "real_redacted",
            "source_authorization_ref": manifest.get("source_authorization_ref"),
            "consent_confirmed": manifest.get("consent_confirmed"),
            "redaction_verified": manifest.get("redaction_verified"),
            "description": manifest.get("description", ""),
            "cases": cases,
        }
        validate_real_dataset_payload(payload)
    except (OSError, ValueError) as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 1
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"IMPORTED: {output} / {len(cases)} cases")
    return 0


if __name__ == "__main__":
    sys.exit(main())
