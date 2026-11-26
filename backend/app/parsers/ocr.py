from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


class OcrError(RuntimeError):
    pass


class OcrTimeoutError(OcrError):
    pass


@dataclass
class OcrResult:
    text: str
    confidence: float
    line_count: int


@lru_cache(maxsize=1)
def _engine():
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:  # pragma: no cover - dependency failure
        raise OcrError("OCR 引擎未安装") from exc
    return RapidOCR()


def ocr_image_bytes(image_bytes: bytes) -> OcrResult:
    if not image_bytes:
        return OcrResult(text="", confidence=0.0, line_count=0)
    try:
        result, _elapsed = _engine()(image_bytes)
    except Exception as exc:  # pragma: no cover - model/runtime failure
        raise OcrError(f"OCR 识别失败：{exc}") from exc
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


def ocr_image_bytes_hard_timeout(
    image_bytes: bytes,
    timeout_seconds: float,
    *,
    test_delay_seconds: float = 0.0,
) -> OcrResult:
    if timeout_seconds <= 0:
        raise OcrTimeoutError("OCR 单页处理超时")
    worker_path = Path(__file__).with_name("ocr_worker.py")
    with tempfile.TemporaryDirectory(prefix="contract-ocr-") as temp_dir:
        image_path = Path(temp_dir) / "page.png"
        output_path = Path(temp_dir) / "result.json"
        image_path.write_bytes(image_bytes)
        command = [
            sys.executable,
            str(worker_path),
            str(image_path),
            str(output_path),
        ]
        if test_delay_seconds > 0:
            command.extend(["--test-delay", str(test_delay_seconds)])
        process = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            _stdout, stderr = process.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            process.communicate()
            raise OcrTimeoutError(
                f"OCR 单页处理超过 {timeout_seconds:.2f} 秒，已强制终止"
            ) from exc
        if process.returncode != 0:
            message = (stderr or "").strip()[-500:]
            raise OcrError(f"OCR 子进程失败：{message or process.returncode}")
        if not output_path.exists():
            raise OcrError("OCR 子进程未生成结果")
        payload = json.loads(output_path.read_text(encoding="utf-8"))
        return OcrResult(
            text=str(payload.get("text", "")),
            confidence=float(payload.get("confidence", 0.0)),
            line_count=int(payload.get("line_count", 0)),
        )
