from __future__ import annotations

from collections import defaultdict
from threading import Lock


def _escape(value: object) -> str:
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace('"', '\\"')
    )


def _labels(values: dict[str, object] | None) -> str:
    if not values:
        return ""
    body = ",".join(
        f'{key}="{_escape(value)}"'
        for key, value in sorted(values.items())
    )
    return "{" + body + "}"


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = Lock()
        self._counters: dict[tuple[str, tuple[tuple[str, str], ...]], float] = defaultdict(float)
        self._gauges: dict[tuple[str, tuple[tuple[str, str], ...]], float] = {}
        self._summaries: dict[
            tuple[str, tuple[tuple[str, str], ...]],
            tuple[float, int],
        ] = {}
        self._help: dict[str, tuple[str, str]] = {}

    @staticmethod
    def _key(name: str, labels: dict[str, object] | None):
        normalized = tuple(
            sorted((str(key), str(value)) for key, value in (labels or {}).items())
        )
        return name, normalized

    def describe(self, name: str, metric_type: str, help_text: str) -> None:
        with self._lock:
            self._help[name] = (metric_type, help_text)

    def increment(
        self,
        name: str,
        labels: dict[str, object] | None = None,
        amount: float = 1,
    ) -> None:
        with self._lock:
            self._counters[self._key(name, labels)] += amount

    def set_gauge(
        self,
        name: str,
        value: float,
        labels: dict[str, object] | None = None,
    ) -> None:
        with self._lock:
            self._gauges[self._key(name, labels)] = float(value)

    def observe(
        self,
        name: str,
        value: float,
        labels: dict[str, object] | None = None,
    ) -> None:
        key = self._key(name, labels)
        with self._lock:
            total, count = self._summaries.get(key, (0.0, 0))
            self._summaries[key] = (total + float(value), count + 1)

    def render(self) -> str:
        lines: list[str] = []
        with self._lock:
            names = sorted(
                {name for name, _labels_value in self._counters}
                | {name for name, _labels_value in self._gauges}
                | {name for name, _labels_value in self._summaries}
            )
            for name in names:
                metric_type, help_text = self._help.get(
                    name,
                    ("gauge", name.replace("_", " ")),
                )
                prometheus_type = (
                    "counter" if metric_type == "counter" else
                    "summary" if metric_type == "summary" else
                    "gauge"
                )
                lines.append(f"# HELP {name} {help_text}")
                lines.append(f"# TYPE {name} {prometheus_type}")
                for (metric_name, label_values), value in sorted(
                    (
                        item
                        for item in self._counters.items()
                        if item[0][0] == name
                    )
                ):
                    labels = dict(label_values)
                    lines.append(f"{metric_name}{_labels(labels)} {value:g}")
                for (metric_name, label_values), value in sorted(
                    (
                        item
                        for item in self._gauges.items()
                        if item[0][0] == name
                    )
                ):
                    labels = dict(label_values)
                    lines.append(f"{metric_name}{_labels(labels)} {value:g}")
                summary_items = [
                    item
                    for item in self._summaries.items()
                    if item[0][0] == name
                ]
                for (metric_name, label_values), (total, count) in sorted(summary_items):
                    labels = dict(label_values)
                    lines.append(f"{metric_name}_sum{_labels(labels)} {total:g}")
                    lines.append(f"{metric_name}_count{_labels(labels)} {count}")
        return "\n".join(lines) + "\n"

    def reset(self) -> None:
        with self._lock:
            self._counters.clear()
            self._gauges.clear()
            self._summaries.clear()


metrics = MetricsRegistry()

for _name, _type, _help in (
    (
        "contract_review_http_requests_total",
        "counter",
        "HTTP requests handled by the contract review API.",
    ),
    (
        "contract_review_http_request_duration_ms",
        "summary",
        "HTTP request duration in milliseconds.",
    ),
    (
        "contract_review_tasks_total",
        "counter",
        "Contract processing task outcomes.",
    ),
    (
        "contract_review_task_duration_ms",
        "summary",
        "Contract processing task duration in milliseconds.",
    ),
    (
        "contract_review_ocr_timeout_total",
        "counter",
        "OCR document timeouts.",
    ),
    (
        "contract_review_ocr_worker_duration_ms",
        "summary",
        "OCR worker duration in milliseconds.",
    ),
    (
        "contract_review_rule_findings_total",
        "counter",
        "Rule findings produced by contract type and severity.",
    ),
    (
        "contract_review_queue_length",
        "gauge",
        "Processing or RQ queue length.",
    ),
    (
        "contract_review_approvals_pending",
        "gauge",
        "Pending approval steps.",
    ),
    (
        "contract_review_errors_total",
        "counter",
        "Application errors by component.",
    ),
):
    metrics.describe(_name, _type, _help)
