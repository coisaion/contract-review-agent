from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.services.metrics import metrics


logger = logging.getLogger(__name__)


class OcrError(RuntimeError):
    pass


class OcrTimeoutError(OcrError):
    pass


@dataclass
class OcrResult:
    text: str
    confidence: float
    line_count: int
    error: str | None = None


_concurrency_lock = threading.Lock()
_ocr_concurrency = 1
_ocr_semaphore = threading.BoundedSemaphore(_ocr_concurrency)


def configure_ocr_concurrency(value: int) -> None:
    global _ocr_concurrency, _ocr_semaphore
    normalized = max(1, int(value))
    with _concurrency_lock:
        if normalized == _ocr_concurrency:
            return
        _ocr_concurrency = normalized
        _ocr_semaphore = threading.BoundedSemaphore(normalized)


@lru_cache(maxsize=1)
def _engine():
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:  # pragma: no cover - dependency failure
        raise OcrError("OCR 引擎未安装") from exc
    return RapidOCR()


def _normalize_result(result) -> OcrResult:
    if not result:
        return OcrResult(text="", confidence=0.0, line_count=0)
    lines: list[str] = []
    scores: list[float] = []
    for item in result:
        if len(item) < 3:
            continue
        text = str(item[1]).strip()
        if not text:
            continue
        lines.append(text)
        try:
            scores.append(float(item[2]))
        except (TypeError, ValueError):
            continue
    return OcrResult(
        text="\n".join(lines),
        confidence=(sum(scores) / len(scores)) if scores else 0.0,
        line_count=len(lines),
    )


def ocr_pdf_pages(
    pdf_path: Path,
    page_numbers: list[int],
    output_path: Path,
    timeout_seconds: float,
    *,
    document_id: str | None = None,
    test_delay_seconds: float = 0.0,
) -> dict[int, OcrResult]:
    if not page_numbers:
        return {}
    if timeout_seconds <= 0:
        raise OcrTimeoutError("OCR 文档处理超时")

    started = time.monotonic()
    acquired = _ocr_semaphore.acquire(timeout=timeout_seconds)
    if not acquired:
        raise OcrTimeoutError("等待 OCR worker 可用超时")
    try:
        remaining = timeout_seconds - (time.monotonic() - started)
        if remaining <= 0:
            raise OcrTimeoutError("OCR 文档处理超时")
        worker_path = Path(__file__).with_name("ocr_pdf_worker.py")
        command = [
            sys.executable,
            str(worker_path),
            str(pdf_path),
            str(output_path),
            json.dumps(page_numbers),
        ]
        if test_delay_seconds > 0:
            command.extend(["--test-delay", str(test_delay_seconds)])
        process = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        worker_pid = process.pid
        try:
            _stdout, stderr = process.communicate(timeout=remaining)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            process.communicate()
            elapsed_ms = round((time.monotonic() - started) * 1000)
            metrics.increment("contract_review_ocr_timeout_total")
            metrics.observe(
                "contract_review_ocr_worker_duration_ms",
                elapsed_ms,
            )
            logger.error(
                "ocr_document_timeout",
                extra={
                    "document_id": document_id,
                    "ocr_pages": len(page_numbers),
                    "ocr_elapsed_ms": elapsed_ms,
                    "worker_pid": worker_pid,
                    "worker_restarted": False,
                },
            )
            raise OcrTimeoutError(
                f"OCR 文档处理超过 {timeout_seconds:.2f} 秒，worker 已强制终止"
            ) from exc
        elapsed_ms = round((time.monotonic() - started) * 1000)
        if process.returncode != 0:
            metrics.increment(
                "contract_review_errors_total",
                {"component": "ocr_worker"},
            )
            message = (stderr or "").strip()[-1000:]
            raise OcrError(
                f"OCR worker 退出码 {process.returncode}：{message or '无错误输出'}"
            )
        if not output_path.exists():
            raise OcrError("OCR worker 未生成结果文件")
        payload = json.loads(output_path.read_text(encoding="utf-8"))
        results = {
            int(page_no): OcrResult(
                text=str(item.get("text", "")),
                confidence=float(item.get("confidence", 0.0)),
                line_count=int(item.get("line_count", 0)),
                error=item.get("error"),
            )
            for page_no, item in payload.items()
        }
        logger.info(
            "ocr_document_complete",
            extra={
                "document_id": document_id,
                "ocr_pages": len(page_numbers),
                "ocr_elapsed_ms": elapsed_ms,
                "worker_pid": worker_pid,
                "worker_restarted": False,
            },
        )
        metrics.observe(
            "contract_review_ocr_worker_duration_ms",
            elapsed_ms,
        )
        return results
    finally:
        _ocr_semaphore.release()
