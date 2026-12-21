"""
TraceFreezeRecord — 基于 Pydantic v2 的"冻结式"追踪记录（G1 修复）。

设计要点（对应 SPEC §4.11 / §11-9）：
  - 创建时固化请求快照（messages / schema / budget / 链路信息）
  - 运行时指标使用独立可变容器，避免整体复制，降低 GC 压力
  - model_config extra=forbid，防止误加字段
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Optional

from pydantic import BaseModel, Field, PrivateAttr

from .spans import SpanRecorder


class TraceFreezeRecord(BaseModel):
    """不可变风格追踪记录。"""

    model_config = {"extra": "forbid"}

    # ── 创建时固化的快照 ────────────────────────────────────
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    # 计费幂等键：必须服务端生成，不得复用客户端可控的 trace_id。
    # 否则调用方重复传入同一 trace_id，会让后续请求被 INSERT OR IGNORE 静默丢弃，
    # 导致漏计费、预算累计不增长（可无限免费调用）。
    billing_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp_us: float = Field(default_factory=time.time)
    endpoint: str = "chat/completions"
    user_id: str = "anonymous"
    project_id: str = "default"
    client_ip: str = "unknown"
    model: str = ""
    provider: str = ""

    # 请求/约束快照（不落盘原文，仅元数据，SPEC §8.4）
    budget_snapshot: float = 0.0
    budget_period: str = "all"
    has_schema: bool = False
    schema_name: str = ""
    stream: bool = False

    # ── 运行时指标（可变容器，序列化时排除）────────────────────
    _runtime: dict[str, Any] = PrivateAttr(default_factory=dict)
    # 请求内轻量阶段 span 收集器（观测旁路，不参与主链路决策）
    _span_recorder: SpanRecorder = PrivateAttr(default_factory=SpanRecorder)

    def update_metric(self, key: str, value: Any) -> "TraceFreezeRecord":
        """就地追加/更新运行时指标，返回 self 支持链式调用。"""
        object.__setattr__(self, "_runtime", {**self._runtime, key: value})
        return self

    @property
    def spans(self) -> SpanRecorder:
        """请求内 span 收集器（供阶段埋点/重试状态机共享）。"""
        return self._span_recorder

    def bind_spans(self, recorder: SpanRecorder) -> None:
        """绑定请求入口阶段（鉴权/限流等早于 Trace 创建）已开始的收集器。"""
        object.__setattr__(self, "_span_recorder", recorder)

    def span(self, name: str, **attributes: Any):
        """记录一个请求内阶段 span（观测旁路，失败不影响主链路）。"""
        return self._span_recorder.span(name, **attributes)

    def snapshot(self) -> dict[str, Any]:
        """序列化视图（含运行时指标与终态 span 快照，供写入存储层）。"""
        data = self.model_dump()
        runtime = dict(self._runtime)
        try:
            spans = self._span_recorder.snapshot()
        except Exception:  # noqa: BLE001 - 观测快照失败不得影响主链路
            spans = []
        if spans:
            runtime["spans"] = spans
        data["runtime"] = runtime
        return data
