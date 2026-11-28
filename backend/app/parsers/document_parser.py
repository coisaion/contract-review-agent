from __future__ import annotations

import re
import tempfile
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import fitz
from docx import Document

from app.parsers.ocr import (
    OcrError,
    OcrTimeoutError,
    configure_ocr_concurrency,
    ocr_pdf_pages,
)


class DocumentParseError(ValueError):
    pass


@dataclass
class ParsedDocument:
    filename: str
    mime_type: str
    parse_mode: str
    page_count: int
    pages: list[dict]
    full_text: str
    clauses: list[dict]
    ocr_confidence: float | None = None
    ocr_page_count: int = 0
    warnings: list[str] | None = None


CLAUSE_HEADING_RE = re.compile(
    r"^\s*(?:"
    r"第[一二三四五六七八九十百千万零〇\d]+条(?:\s*[：:]?\s*.*)?"
    r"|第[一二三四五六七八九十百千万零〇\d]+部分(?:\s*[：:]?\s*.*)?"
    r"|[一二三四五六七八九十]+[、.]\s*.*"
    r"|\d+(?:\.\d+){0,3}[、.\s]\s*.*"
    r")\s*$"
)
SENTENCE_RE = re.compile(r"[^。；;\n]{2,}?(?:[。；;]|$)")
DOCX_PAGE_CHAR_LIMIT = 2200


def _check_deadline(deadline: float | None) -> None:
    if deadline is not None and time.monotonic() > deadline:
        raise DocumentParseError("文档处理超时")


def _normalise_text(text: str) -> str:
    text = text.replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _page_for_offset(pages: list[dict], offset: int) -> int:
    current = 0
    for page in pages:
        next_offset = current + len(page["text"]) + 2
        if offset < next_offset:
            return int(page["page"])
        current = next_offset
    return int(pages[-1]["page"]) if pages else 1


def _split_long_paragraph(text: str, limit: int = DOCX_PAGE_CHAR_LIMIT) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    remaining = text
    while len(remaining) > limit:
        window = remaining[:limit]
        split_at = max(window.rfind(mark) for mark in ("。", "；", "\n", "，"))
        if split_at < int(limit * 0.55):
            split_at = limit - 1
        chunks.append(remaining[: split_at + 1])
        remaining = remaining[split_at + 1 :]
    if remaining:
        chunks.append(remaining)
    return chunks


def _split_docx_pages(paragraphs: list[str]) -> list[dict]:
    if not paragraphs:
        return [{"page": 1, "text": ""}]

    pages: list[dict] = []
    current: list[str] = []
    current_chars = 0
    page_no = 1
    for paragraph in paragraphs:
        for segment in _split_long_paragraph(paragraph):
            if current and current_chars + len(segment) > DOCX_PAGE_CHAR_LIMIT:
                pages.append({"page": page_no, "text": "\n".join(current).strip()})
                page_no += 1
                current = []
                current_chars = 0
            current.append(segment)
            current_chars += len(segment) + 1
    if current:
        pages.append({"page": page_no, "text": "\n".join(current).strip()})
    return pages


def _extract_docx(
    path: Path,
    *,
    max_uncompressed_bytes: int = 100 * 1024 * 1024,
    max_members: int = 2000,
    deadline: float | None = None,
) -> tuple[list[dict], str]:
    _check_deadline(deadline)
    try:
        with zipfile.ZipFile(path) as archive:
            members = archive.infolist()
            if len(members) > max_members:
                raise DocumentParseError("DOCX 内部文件数量超过安全上限")
            uncompressed_size = sum(item.file_size for item in members)
            if uncompressed_size > max_uncompressed_bytes:
                raise DocumentParseError("DOCX 解压后体积超过安全上限")
    except zipfile.BadZipFile as exc:
        raise DocumentParseError("DOCX 文件已损坏或无法读取") from exc
    try:
        document = Document(path)
    except Exception as exc:
        raise DocumentParseError("DOCX 文件已损坏或无法读取") from exc
    paragraphs: list[str] = []
    try:
        for paragraph in document.paragraphs:
            _check_deadline(deadline)
            text = _normalise_text(paragraph.text)
            if text:
                paragraphs.append(text)
        for table in document.tables:
            for row in table.rows:
                _check_deadline(deadline)
                cells = [_normalise_text(cell.text) for cell in row.cells if cell.text.strip()]
                if cells:
                    paragraphs.append(" | ".join(cells))
    except DocumentParseError:
        raise
    except Exception as exc:
        raise DocumentParseError("DOCX 内容结构已损坏，无法解析") from exc
    if not paragraphs:
        raise DocumentParseError("DOCX 中没有可解析的文字")
    _check_deadline(deadline)
    pages = _split_docx_pages(paragraphs)
    full_text = "\n\n".join(page["text"] for page in pages)
    return pages, full_text


def _extract_pdf(
    path: Path,
    *,
    ocr_enabled: bool = True,
    min_chars: int = 20,
    max_pages: int = 300,
    max_ocr_pages: int = 100,
    ocr_timeout_seconds: float = 180.0,
    deadline: float | None = None,
    document_id: str | None = None,
) -> tuple[list[dict], str, float | None, int, list[str]]:
    pages: list[dict] = []
    ocr_page_numbers: list[int] = []
    warnings: list[str] = []
    try:
        document = fitz.open(path)
    except Exception as exc:  # pragma: no cover - library-specific errors
        raise DocumentParseError(f"无法打开 PDF：{exc}") from exc

    try:
        if document.needs_pass:
            raise DocumentParseError("PDF 已加密，请先解除密码保护")
        if document.page_count > max_pages:
            raise DocumentParseError(f"PDF 页数超过安全上限（{max_pages} 页）")
        for index, page in enumerate(document, start=1):
            _check_deadline(deadline)
            text = _normalise_text(page.get_text("text"))
            if len(text) < min_chars and ocr_enabled:
                ocr_page_numbers.append(index)
            pages.append(
                {
                    "page": index,
                    "text": text,
                    "ocr_applied": False,
                    "ocr_confidence": None,
                    "low_confidence": False,
                    "_needs_ocr": len(text) < min_chars and ocr_enabled,
                }
            )
    finally:
        document.close()

    if len(ocr_page_numbers) > max_ocr_pages:
        raise DocumentParseError(
            f"需 OCR 的页数超过安全上限（{max_ocr_pages} 页）"
        )

    ocr_scores: list[float] = []
    ocr_page_count = 0
    if ocr_page_numbers:
        if deadline is None:
            ocr_budget = ocr_timeout_seconds
        else:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise OcrTimeoutError("OCR 文档处理超时")
            ocr_budget = min(remaining, ocr_timeout_seconds)
        with tempfile.TemporaryDirectory(prefix="contract-ocr-batch-") as temp_dir:
            output_path = Path(temp_dir) / "ocr-results.json"
            try:
                results = ocr_pdf_pages(
                    path,
                    ocr_page_numbers,
                    output_path,
                    ocr_budget,
                    document_id=document_id,
                )
            except OcrTimeoutError as exc:
                raise DocumentParseError(str(exc)) from exc
            except OcrError as exc:
                raise DocumentParseError(f"OCR worker 失败：{exc}") from exc
        for page_no in ocr_page_numbers:
            result = results.get(page_no)
            page_record = pages[page_no - 1]
            if result is None:
                warnings.append(f"第 {page_no} 页缺少 OCR 结果")
            elif result.error:
                warnings.append(f"第 {page_no} 页 OCR 失败：{result.error}")
            elif not result.text.strip():
                warnings.append(f"第 {page_no} 页 OCR 未识别出文字")
            else:
                page_record["text"] = _normalise_text(result.text)
                page_record["ocr_applied"] = True
                page_record["ocr_confidence"] = round(result.confidence, 3)
                page_record["low_confidence"] = result.confidence < 0.72
                ocr_scores.append(result.confidence)
                ocr_page_count += 1

    for page_record in pages:
        page_record.pop("_needs_ocr", None)

    if not pages or not any(page["text"] for page in pages):
        raise DocumentParseError("PDF 未包含可提取文字，OCR 也未识别出合同内容")
    full_text = "\n\n".join(page["text"] for page in pages)
    confidence = round(sum(ocr_scores) / len(ocr_scores), 3) if ocr_scores else None
    return pages, full_text, confidence, ocr_page_count, warnings


def _fallback_clauses(full_text: str, pages: list[dict]) -> list[dict]:
    clauses: list[dict] = []
    offset = 0
    for paragraph in re.split(r"\n{2,}", full_text):
        text = paragraph.strip()
        if not text:
            continue
        start = full_text.find(text, offset)
        if start < 0:
            start = offset
        offset = start + len(text)
        clauses.append(
            {
                "id": f"C{len(clauses) + 1:02d}",
                "title": text[:36],
                "text": text,
                "page": _page_for_offset(pages, start),
                "start_char": start,
                "end_char": start + len(text),
            }
        )
    return clauses


def _split_clauses(full_text: str, pages: list[dict]) -> list[dict]:
    lines = full_text.splitlines()
    clauses: list[dict] = []
    current_lines: list[str] = []
    current_start = 0
    offset = 0
    heading = ""

    def flush(end_offset: int) -> None:
        nonlocal current_lines, current_start, heading
        text = "\n".join(current_lines).strip()
        if not text:
            return
        if heading:
            title = heading
        else:
            title = "合同前言"
        clauses.append(
            {
                "id": f"C{len(clauses) + 1:02d}",
                "title": re.sub(r"\s+", " ", title)[:120],
                "text": text,
                "page": _page_for_offset(pages, current_start),
                "start_char": current_start,
                "end_char": end_offset,
            }
        )
        current_lines = []
        heading = ""

    for line in lines:
        stripped = line.strip()
        if not stripped:
            if current_lines:
                current_lines.append("")
            offset += len(line) + 1
            continue
        if CLAUSE_HEADING_RE.match(stripped):
            flush(offset)
            current_start = offset
            heading = stripped
            current_lines = [stripped]
        else:
            if not current_lines:
                current_start = offset
            current_lines.append(stripped)
        offset += len(line) + 1

    flush(offset)
    if len(clauses) < 2:
        return _fallback_clauses(full_text, pages)
    return clauses


def _guess_mime_type(filename: str, suffix: str) -> str:
    if suffix == ".pdf":
        return "application/pdf"
    if suffix == ".docx":
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return "application/octet-stream"


def parse_document(
    path: Path,
    filename: str,
    declared_mime: str | None = None,
    *,
    ocr_enabled: bool = True,
    ocr_min_chars: int = 20,
    max_document_pages: int = 300,
    max_ocr_pages: int = 100,
    max_docx_uncompressed_mb: int = 100,
    max_docx_members: int = 2000,
    ocr_timeout_seconds: float = 180.0,
    ocr_worker_concurrency: int = 1,
    deadline: float | None = None,
    document_id: str | None = None,
) -> ParsedDocument:
    suffix = path.suffix.lower() or Path(filename).suffix.lower()
    if suffix not in {".pdf", ".docx"}:
        raise DocumentParseError("仅支持 PDF 与 DOCX 文件")
    configure_ocr_concurrency(ocr_worker_concurrency)

    if suffix == ".pdf":
        pages, full_text, ocr_confidence, ocr_page_count, warnings = _extract_pdf(
            path,
            ocr_enabled=ocr_enabled,
            min_chars=ocr_min_chars,
            max_pages=max_document_pages,
            max_ocr_pages=max_ocr_pages,
            ocr_timeout_seconds=ocr_timeout_seconds,
            deadline=deadline,
            document_id=document_id,
        )
        if ocr_page_count == len(pages):
            parse_mode = "PDF_OCR"
        elif ocr_page_count > 0:
            parse_mode = "PDF_MIXED"
        else:
            parse_mode = "PDF_TEXT"
    else:
        pages, full_text = _extract_docx(
            path,
            max_uncompressed_bytes=max_docx_uncompressed_mb * 1024 * 1024,
            max_members=max_docx_members,
            deadline=deadline,
        )
        parse_mode = "DOCX_TEXT"
        ocr_confidence = None
        ocr_page_count = 0
        warnings = []

    full_text = _normalise_text(full_text)
    _check_deadline(deadline)
    if len(pages) > max_document_pages:
        raise DocumentParseError(f"文档页数超过安全上限（{max_document_pages} 页）")
    if len(full_text) < 20:
        raise DocumentParseError("合同文字过少，无法形成有效审阅结果")
    clauses = _split_clauses(full_text, pages)
    mime_type = declared_mime or _guess_mime_type(filename, suffix)
    return ParsedDocument(
        filename=filename,
        mime_type=mime_type,
        parse_mode=parse_mode,
        page_count=max(1, len(pages)),
        pages=pages,
        full_text=full_text,
        clauses=clauses,
        ocr_confidence=ocr_confidence,
        ocr_page_count=ocr_page_count,
        warnings=warnings,
    )


def parse_plain_text(text: str, filename: str = "evaluation.txt") -> ParsedDocument:
    normalised = _normalise_text(text)
    if len(normalised) < 20:
        raise DocumentParseError("评测文本过短")
    pages = [{"page": 1, "text": normalised}]
    clauses = _split_clauses(normalised, pages)
    return ParsedDocument(
        filename=filename,
        mime_type="text/plain",
        parse_mode="PLAIN_TEXT",
        page_count=1,
        pages=pages,
        full_text=normalised,
        clauses=clauses,
        warnings=[],
    )
