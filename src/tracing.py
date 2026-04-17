from __future__ import annotations

import copy
from collections import deque
from datetime import datetime, timezone
from threading import RLock
from time import perf_counter
from typing import Any, Dict, Optional
from uuid import uuid4


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def summarize_value(value: Any, max_length: int = 240, max_items: int = 5) -> Any:
    if value is None:
        return None

    if isinstance(value, str):
        compact = " ".join(value.split())
        return compact[:max_length] + ("..." if len(compact) > max_length else "")

    if isinstance(value, (int, float, bool)):
        return value

    if isinstance(value, list):
        preview = [summarize_value(item, max_length=80, max_items=3) for item in value[:max_items]]
        return {
            "type": "list",
            "length": len(value),
            "preview": preview,
        }

    if isinstance(value, dict):
        keys = list(value.keys())
        summary: Dict[str, Any] = {
            "type": "dict",
            "keys": keys[:max_items],
        }

        for key in (
            "current_agent",
            "selected_agent",
            "need_more_agent",
            "output_type",
            "report_type",
            "report_domain",
            "is_finished",
        ):
            if key in value:
                summary[key] = value.get(key)

        if value.get("answer"):
            summary["answer_preview"] = summarize_value(value.get("answer"), max_length=max_length)
        if value.get("report"):
            summary["report_preview"] = summarize_value(value.get("report"), max_length=max_length)
        if value.get("error"):
            summary["error"] = summarize_value(value.get("error"), max_length=max_length)
        if value.get("exception_info"):
            summary["exception"] = summarize_value(value.get("exception_info"), max_length=max_length)

        return summary

    return summarize_value(str(value), max_length=max_length)


class InMemoryTracer:
    def __init__(self, max_traces: int = 100):
        self._lock = RLock()
        self._max_traces = max_traces
        self._traces: Dict[str, Dict[str, Any]] = {}
        self._order: deque[str] = deque()
        self._timers: Dict[tuple[str, str], float] = {}

    def reset(self) -> None:
        with self._lock:
            self._traces.clear()
            self._order.clear()
            self._timers.clear()

    def has_trace(self, trace_id: Optional[str]) -> bool:
        return bool(trace_id) and trace_id in self._traces

    def start_trace(
        self,
        operation: str,
        metadata: Optional[Dict[str, Any]] = None,
        trace_id: Optional[str] = None,
    ) -> Dict[str, str]:
        with self._lock:
            actual_trace_id = trace_id or uuid4().hex
            if actual_trace_id in self._traces:
                trace = self._traces[actual_trace_id]
                return {
                    "trace_id": actual_trace_id,
                    "root_span_id": trace["root_span_id"],
                }

            root_span_id = uuid4().hex
            trace = {
                "trace_id": actual_trace_id,
                "started_at": _now_iso(),
                "ended_at": None,
                "status": "running",
                "metadata": metadata or {},
                "root_span_id": root_span_id,
                "span_map": {},
            }

            root_span = {
                "span_id": root_span_id,
                "parent_span_id": None,
                "operation": operation,
                "span_type": "request",
                "status": "running",
                "started_at": trace["started_at"],
                "ended_at": None,
                "duration_ms": None,
                "result": None,
                "error": None,
                "metadata": metadata or {},
                "children": [],
            }

            trace["span_map"][root_span_id] = root_span
            self._traces[actual_trace_id] = trace
            self._order.append(actual_trace_id)
            self._timers[(actual_trace_id, root_span_id)] = perf_counter()
            self._evict_if_needed()

            return {
                "trace_id": actual_trace_id,
                "root_span_id": root_span_id,
            }

    def start_span(
        self,
        trace_id: Optional[str],
        operation: str,
        parent_span_id: Optional[str] = None,
        span_type: str = "operation",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        if not trace_id or trace_id not in self._traces:
            return None

        with self._lock:
            trace = self._traces[trace_id]
            span_id = uuid4().hex
            parent_id = parent_span_id or trace["root_span_id"]

            span = {
                "span_id": span_id,
                "parent_span_id": parent_id,
                "operation": operation,
                "span_type": span_type,
                "status": "running",
                "started_at": _now_iso(),
                "ended_at": None,
                "duration_ms": None,
                "result": None,
                "error": None,
                "metadata": metadata or {},
                "children": [],
            }

            trace["span_map"][span_id] = span
            parent_span = trace["span_map"].get(parent_id)
            if parent_span is not None:
                parent_span["children"].append(span_id)

            self._timers[(trace_id, span_id)] = perf_counter()
            return span_id

    def finish_span(
        self,
        trace_id: Optional[str],
        span_id: Optional[str],
        result: Any = None,
        error: Optional[str] = None,
        status: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        if not trace_id or not span_id or trace_id not in self._traces:
            return

        with self._lock:
            trace = self._traces[trace_id]
            span = trace["span_map"].get(span_id)
            if span is None or span.get("ended_at") is not None:
                return

            timer_key = (trace_id, span_id)
            started = self._timers.pop(timer_key, None)
            duration_ms = round((perf_counter() - started) * 1000, 2) if started is not None else None

            span["ended_at"] = _now_iso()
            span["duration_ms"] = duration_ms
            span["status"] = status or ("error" if error else "ok")
            span["result"] = summarize_value(result)
            span["error"] = summarize_value(error) if error else None

            if metadata:
                span["metadata"].update(metadata)

    def finish_trace(
        self,
        trace_id: Optional[str],
        result: Any = None,
        error: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        if not trace_id or trace_id not in self._traces:
            return

        with self._lock:
            trace = self._traces[trace_id]
            root_span_id = trace["root_span_id"]
            self.finish_span(
                trace_id,
                root_span_id,
                result=result,
                error=error,
                status="error" if error else "ok",
                metadata=metadata,
            )

            trace["ended_at"] = trace["span_map"][root_span_id].get("ended_at")
            trace["status"] = trace["span_map"][root_span_id].get("status", "ok")
            if metadata:
                trace["metadata"].update(metadata)

    def get_trace(self, trace_id: Optional[str]) -> Optional[Dict[str, Any]]:
        if not trace_id or trace_id not in self._traces:
            return None

        with self._lock:
            trace = self._traces[trace_id]

            def build_tree(span_id: str) -> Dict[str, Any]:
                span = copy.deepcopy(trace["span_map"][span_id])
                child_ids = span.pop("children", [])
                span["children"] = [build_tree(child_id) for child_id in child_ids]
                return span

            return {
                "trace_id": trace["trace_id"],
                "started_at": trace["started_at"],
                "ended_at": trace["ended_at"],
                "status": trace["status"],
                "metadata": copy.deepcopy(trace["metadata"]),
                "root_span": build_tree(trace["root_span_id"]),
            }

    def get_trace_summary(self, trace_id: Optional[str]) -> Optional[Dict[str, Any]]:
        if not trace_id or trace_id not in self._traces:
            return None

        with self._lock:
            trace = self._traces[trace_id]
            spans = list(trace["span_map"].values())
            error_spans = [
                {
                    "operation": span["operation"],
                    "error": span.get("error"),
                }
                for span in spans
                if span.get("status") == "error"
            ]
            root_span = trace["span_map"][trace["root_span_id"]]

            return {
                "trace_id": trace["trace_id"],
                "status": trace["status"],
                "root_operation": root_span.get("operation"),
                "total_spans": len(spans),
                "error_span_count": len(error_spans),
                "duration_ms": root_span.get("duration_ms"),
                "errors": error_spans[:5],
            }

    def _evict_if_needed(self) -> None:
        while len(self._order) > self._max_traces:
            oldest_trace_id = self._order.popleft()
            trace = self._traces.pop(oldest_trace_id, None)
            if not trace:
                continue

            for span_id in list(trace["span_map"].keys()):
                self._timers.pop((oldest_trace_id, span_id), None)


in_memory_tracer = InMemoryTracer()
