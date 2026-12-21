"""
SpanRecorder — 请求内轻量阶段 span 收集器（观测旁路）。

约束：
  - 只在内存中收集 span 元数据（阶段名、相对起点偏移、耗时、状态、少量标量属性），
    由 TraceFreezeRecord.snapshot() 在请求终态一次性写入 traces.payload.runtime.spans；
    不新增/改造 traces 表结构，保持单行终态模型。
  - 不记录 prompt/response 原文、请求头、API Key、异常 message 等敏感信息。
  - 任何采集异常都不影响主链路；span 数据不参与计费、错误率统计、路由/重试/熔断决策。

使用方式（开发）：
    from app.core.spans import SpanRecorder

    recorder = SpanRecorder()
    with recorder.span("stage", attempt=1) as sp:
        ...
        sp.set_attribute("valid", True)
    spans = recorder.snapshot()  # list[dict]，按创建/开始顺序，JSON 可序列化

在请求管道中 TraceFreezeRecord 默认自带 SpanRecorder，并支持绑定入口阶段收集器：
    trace.bind_spans(recorder)   # 合并鉴权/限流等早于 Trace 创建阶段的 span
    with trace.span("route"):
        ...
    trace.snapshot()             # 非空时注入 runtime["spans"]，随 traces.payload 落库

payload.spans 字段与解析：
  - traces.payload 是 JSON 字符串，顶层为 runtime 字段（status/provider/model/
    budget_period 等）；spans 是其中的数组（无 span 的旧 trace 可能不含该键）。
  - 单条 span：span_id、parent_span_id、name、start_ms（相对请求入口起点）、
    duration_ms、status（ok/error/cancelled）、attributes（仅标量元数据）。
  - 解析方式：
        payload = json.loads(row["payload"] or "{}")
        spans = payload.get("spans", [])
        for sp in sorted(spans, key=lambda s: s["start_ms"]):
            print(sp["name"], sp["start_ms"], sp["duration_ms"], sp["status"],
                  sp["attributes"])
    `GET /v1/admin/traces` 与 `cli.gateway_cli traces` 返回的 `payload` 通常仍是
    JSON 字符串，需要先 json.loads 一次；README「请求内阶段 span（轻量）」有完整
    查看/解析脚本与输出示例。
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Optional

_MAX_ATTRS = 32
_MAX_ATTR_LEN = 200
_MAX_SPANS = 256


def _clean_attr(value: Any) -> Any:
    """把属性值收敛为 JSON 安全的标量并截断字符串，避免属性膨胀/泄漏原文。"""
    try:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return value
        if value is None:
            return None
        text = str(value)
        if len(text) > _MAX_ATTR_LEN:
            return text[:_MAX_ATTR_LEN] + "..."
        return text
    except Exception:  # noqa: BLE001 - 观测属性清洗失败不得影响主链路
        return type(value).__name__


def _is_cancel_exc(exc: BaseException) -> bool:
    """识别客户端取消/断连（不依赖 cancellation 模块，避免循环依赖）。"""
    if isinstance(exc, (asyncio.CancelledError, GeneratorExit)):
        return True
    if type(exc).__name__ in ("ClientDisconnected", "CancelledError"):
        return True
    if isinstance(exc, BaseExceptionGroup):
        return any(_is_cancel_exc(item) for item in exc.exceptions)
    return False


class Span:
    """单个阶段 span 的上下文管理器（同步 with，可包裹 await）。"""

    __slots__ = ("_recorder", "_record", "_span_id", "_started")

    def __init__(
        self,
        recorder: "SpanRecorder",
        record: Optional[dict[str, Any]],
        span_id: Optional[str],
    ) -> None:
        self._recorder = recorder
        self._record = record
        self._span_id = span_id
        self._started = time.monotonic()

    def set_attribute(self, key: str, value: Any) -> "Span":
        try:
            if self._record is not None and len(self._record["attributes"]) < _MAX_ATTRS:
                self._record["attributes"][str(key)[:64]] = _clean_attr(value)
        except Exception:  # noqa: BLE001
            pass
        return self

    def set_status(self, status: str) -> "Span":
        try:
            if self._record is not None:
                self._record["status"] = status
        except Exception:  # noqa: BLE001
            pass
        return self

    def __enter__(self) -> "Span":
        if self._record is not None:
            self._recorder._push_active(self._record["span_id"])  # noqa: SLF001
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        try:
            if self._record is not None:
                duration_ms = (time.monotonic() - self._started) * 1000.0
                self._record["duration_ms"] = round(max(duration_ms, 0.0), 3)
                if exc is not None and not isinstance(exc, StopAsyncIteration):
                    if _is_cancel_exc(exc):
                        self._record["status"] = "cancelled"
                    else:
                        self._record["status"] = "error"
                        code = getattr(exc, "code", None)
                        self._record["attributes"].setdefault(
                            "error_code", _clean_attr(code or type(exc).__name__)
                        )
        except Exception:  # noqa: BLE001 - 观测失败不得覆盖主异常
            pass
        finally:
            if self._record is not None and self._span_id is not None:
                self._recorder._pop_active(self._span_id)  # noqa: SLF001
        return False


class SpanRecorder:
    """请求内 span 收集器：单请求一个实例，仅在内存中累计，终态快照一次。"""

    def __init__(self, max_spans: int = _MAX_SPANS) -> None:
        self._origin = time.monotonic()
        self._spans: list[dict[str, Any]] = []
        self._active: list[str] = []
        self._next_id = 1
        self._max_spans = max_spans

    def span(self, name: str, **attributes: Any) -> Span:
        """创建并登记一个 span（需配合 with 使用以计算耗时/状态）。"""
        try:
            if len(self._spans) >= self._max_spans:
                return Span(self, None, None)
            span_id = f"s{self._next_id}"
            self._next_id += 1
            attrs: dict[str, Any] = {}
            for key, value in list(attributes.items())[:_MAX_ATTRS]:
                attrs[str(key)[:64]] = _clean_attr(value)
            record = {
                "span_id": span_id,
                "parent_span_id": self._active[-1] if self._active else None,
                "name": str(name),
                "start_ms": round((time.monotonic() - self._origin) * 1000.0, 3),
                "duration_ms": 0.0,
                "status": "ok",
                "attributes": attrs,
            }
            self._spans.append(record)
            return Span(self, record, span_id)
        except Exception:  # noqa: BLE001 - 观测失败不得影响主链路
            return Span(self, None, None)

    def _push_active(self, span_id: str) -> None:
        self._active.append(span_id)

    def _pop_active(self, span_id: str) -> None:
        if self._active and self._active[-1] == span_id:
            self._active.pop()
        else:
            try:
                self._active.remove(span_id)
            except ValueError:
                pass

    def snapshot(self) -> list[dict[str, Any]]:
        """返回 JSON 可序列化的 span 列表（按创建/开始顺序）。"""
        return [
            {
                "span_id": item["span_id"],
                "parent_span_id": item["parent_span_id"],
                "name": item["name"],
                "start_ms": item["start_ms"],
                "duration_ms": item["duration_ms"],
                "status": item["status"],
                "attributes": dict(item["attributes"]),
            }
            for item in self._spans
        ]

    def __len__(self) -> int:
        return len(self._spans)
