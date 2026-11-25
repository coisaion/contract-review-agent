from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import fitz
from docx import Document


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


CLAUSE_HEADING_RE = re.compile(
    r"^\s*(?:"
    r"第[一二三四五六七八九十百千万零〇\d]+条(?:\s*[：:]?\s*.*)?"
    r"|第[一二三四五六七八九十百千万零〇\d]+部分(?:\s*[：:]?\s*.*)?"
    r"|[一二三四五六七八九十]+[、.]\s*.*"
    r"|\d+(?:\.\d+){0,3}[、.\s]\s*.*"
    r")\s*$"
)
SENTENCE_RE = re.compile(r"[^。；;\n]{2,}?(?:[。；;]|$)")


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


def _page_for_text(pages: list[dict], text: str) -> int:
    needle = re.sub(r"\s+", "", text)[:80]
    if not needle:
        return 1
    for page in pages:
        haystack = re.sub(r"\s+", "", page["text"])
        if needle in haystack:
            return int(page["page"])
    return 1


def _split_docx_pages(paragraphs: list[str]) -> list[dict]:
    if not paragraphs:
        return [{"page": 1, "text": ""}]

    pages: list[dict] = []
    current: list[str] = []
    current_chars = 0
    page_no = 1
    for paragraph in paragraphs:
        if current and current_chars + len(paragraph) > 2200:
            pages.append({"page": page_no, "text": "\n".join(current).strip()})
            page_no += 1
            current = []
            current_chars = 0
        current.append(paragraph)
        current_chars += len(paragraph) + 1
    if current:
        pages.append({"page": page_no, "text": "\n".join(current).strip()})
    return pages


def _extract_docx(path: Path) -> tuple[list[dict], str]:
    document = Document(path)
    paragraphs: list[str] = []
    for paragraph in document.paragraphs:
        text = _normalise_text(paragraph.text)
        if text:
            paragraphs.append(text)
    for table in document.tables:
        for row in table.rows:
            cells = [_normalise_text(cell.text) for cell in row.cells if cell.text.strip()]
            if cells:
                paragraphs.append(" | ".join(cells))
    if not paragraphs:
        raise DocumentParseError("DOCX 中没有可解析的文字")
    pages = _split_docx_pages(paragraphs)
    full_text = "\n\n".join(page["text"] for page in pages)
    return pages, full_text


def _extract_pdf(path: Path) -> tuple[list[dict], str]:
    pages: list[dict] = []
    try:
        document = fitz.open(path)
    except Exception as exc:  # pragma: no cover - library-specific errors
        raise DocumentParseError(f"无法打开 PDF：{exc}") from exc

    try:
        if document.needs_pass:
            raise DocumentParseError("PDF 已加密，请先解除密码保护")
        for index, page in enumerate(document, start=1):
            text = _normalise_text(page.get_text("text"))
            pages.append({"page": index, "text": text})
    finally:
        document.close()

    if not pages or not any(page["text"] for page in pages):
        raise DocumentParseError("PDF 未包含可提取文字；扫描件 OCR 暂不支持")
    full_text = "\n\n".join(page["text"] for page in pages)
    return pages, full_text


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


def parse_document(path: Path, filename: str, declared_mime: str | None = None) -> ParsedDocument:
    suffix = path.suffix.lower() or Path(filename).suffix.lower()
    if suffix not in {".pdf", ".docx"}:
        raise DocumentParseError("仅支持 PDF 与 DOCX 文件")

    if suffix == ".pdf":
        pages, full_text = _extract_pdf(path)
        parse_mode = "PDF_TEXT"
    else:
        pages, full_text = _extract_docx(path)
        parse_mode = "DOCX_TEXT"

    full_text = _normalise_text(full_text)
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
    )


def estimated_pages(text: str) -> int:
    return max(1, math.ceil(len(text) / 2200))


def excerpt(text: str, limit: int = 160) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else f"{text[: limit - 1]}…"
