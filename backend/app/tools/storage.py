from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import Path


ALLOWED_SUFFIXES = {".pdf", ".docx"}


@dataclass
class StoredUpload:
    path: Path
    original_filename: str
    size_bytes: int
    sha256: str
    mime_type: str


class UploadValidationError(ValueError):
    pass


def _safe_filename(filename: str) -> str:
    name = Path(filename or "contract").name
    name = re.sub(r"[^\w.\-()\u4e00-\u9fff]+", "_", name, flags=re.UNICODE)
    return name[:180] or "contract"


def store_upload(
    *,
    content: bytes,
    filename: str,
    mime_type: str | None,
    root: Path,
    contract_id: str,
    version_no: int,
    max_upload_mb: int,
) -> StoredUpload:
    if not content:
        raise UploadValidationError("上传文件为空")
    if len(content) > max_upload_mb * 1024 * 1024:
        raise UploadValidationError(f"文件大小不能超过 {max_upload_mb} MB")

    safe_name = _safe_filename(filename)
    suffix = Path(safe_name).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise UploadValidationError("仅支持 PDF 与 DOCX 文件")
    if suffix == ".pdf" and not content.startswith(b"%PDF"):
        raise UploadValidationError("文件扩展名为 PDF，但内容不是有效 PDF")
    if suffix == ".docx" and not content.startswith(b"PK"):
        raise UploadValidationError("文件扩展名为 DOCX，但内容不是有效 DOCX")

    target_dir = root / contract_id
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"v{version_no}-{uuid.uuid4().hex[:10]}{suffix}"
    target.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    if suffix == ".pdf":
        resolved_mime = "application/pdf"
    else:
        resolved_mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return StoredUpload(
        path=target,
        original_filename=safe_name,
        size_bytes=len(content),
        sha256=digest,
        mime_type=mime_type or resolved_mime,
    )
