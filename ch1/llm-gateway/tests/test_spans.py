"""请求内轻量阶段 span 测试（观测旁路，不改 traces 单行终态模型/计费/错误口径）。"""

from __future__ import annotations

import asyncio
import json

import pytest

from app.core.spans import SpanRecorder

from .test_api import _headers


# ─────────────────────────────────────────────────────────────
# SpanRecorder 单元测试
# ─────────────────────────────────────────────────────────────
def test_span_recorder_nested_attributes_and_error():
    rec = SpanRecorder()
    with rec.span("outer", provider="ok"):
        with rec.span("inner", attempt=1) as sp:
            sp.set_attribute("valid", True)

    with pytest.raises(ValueError):
        with rec.span("failure"):
            raise ValueError("sensitive detail should not be recorded")

    spans = rec.snapshot()
    assert [s["name"] for s in spans] == ["outer", "inner", "failure"]
    assert spans[0]["parent_span_id"] is None
    assert spans[1]["parent_span_id"] == spans[0]["span_id"]
    assert spans[1]["attributes"] == {"attempt": 1, "valid": True}
    assert spans[2]["status"] == "error"
    assert spans[2]["attributes"]["error_code"] == "ValueError"
    assert "sensitive detail" not in json.dumps(spans)
    assert all(s["duration_ms"] >= 0 for s in spans)
    assert spans[0]["start_ms"] <= spans[1]["start_ms"] <= spans[2]["start_ms"]


def test_span_recorder_marks_cancelled():
    rec = SpanRecorder()
    with pytest.raises(asyncio.CancelledError):
        with rec.span("cancelled"):
            raise asyncio.CancelledError()
    assert rec.snapshot()[0]["status"] == "cancelled"


async def _trace_runtime(ctx, trace_id: str) -> dict:
    row = await (
        await ctx.store._require_db().execute(
            "SELECT payload FROM traces WHERE trace_id = ?", (trace_id,)
        )
    ).fetchone()
    assert row is not None, f"trace {trace_id} not found"
    return json.loads(row["payload"])


# ─────────────────────────────────────────────────────────────
# E2E：非流式 / 流式 / 失败重试 的 span 埋点
# ─────────────────────────────────────────────────────────────
async def test_nonstream_trace_contains_stage_spans(gateway):
    ctx = gateway["ctx"]
    trace_id = "spans-nonstream"
    r = await gateway["client"].post(
        "/v1/chat/completions",
        json={
            "model": "ok",
            "messages": [{"role": "user", "content": "hello"}],
            "trace_id": trace_id,
        },
        headers=_headers(),
    )
    assert r.status_code == 200

    runtime = await _trace_runtime(ctx, trace_id)
    assert runtime["status"] == "success"
    spans = runtime["spans"]
    names = [s["name"] for s in spans]
    for expected in (
        "auth",
        "rate_limit",
        "prompt_injection",
        "route",
        "upstream_attempt",
        "persist_usage",
    ):
        assert expected in names, f"missing span {expected}: {names}"

    assert all(s["status"] == "ok" for s in spans)
    assert all(s["duration_ms"] >= 0 for s in spans)
    assert [s["start_ms"] for s in spans] == sorted(s["start_ms"] for s in spans)
    assert all(
        {"span_id", "parent_span_id", "name", "start_ms", "duration_ms", "status", "attributes"}
        <= set(s)
        for s in spans
    )

    attempt = next(s for s in spans if s["name"] == "upstream_attempt")
    assert attempt["attributes"]["provider"] == "ok"
    assert attempt["attributes"]["model"] == "ok"
    assert attempt["attributes"]["attempt"] == 1
    assert attempt["attributes"]["stream"] is False
    # 观测元数据不落 prompt 原文
    assert "hello" not in json.dumps(spans, ensure_ascii=False)


async def test_stream_trace_contains_attempt_and_persist_spans(gateway):
    ctx = gateway["ctx"]
    trace_id = "spans-stream"
    r = await gateway["client"].post(
        "/v1/chat/completions",
        json={
            "model": "ok",
            "messages": [{"role": "user", "content": "hi"}],
            "stream": True,
            "trace_id": trace_id,
        },
        headers=_headers(),
    )
    assert r.status_code == 200
    assert "data: [DONE]" in r.text

    runtime = await _trace_runtime(ctx, trace_id)
    assert runtime["status"] == "success"
    spans = runtime["spans"]
    names = [s["name"] for s in spans]
    for expected in ("auth", "rate_limit", "route", "upstream_attempt", "persist_usage"):
        assert expected in names, f"missing span {expected}: {names}"
    attempt = next(s for s in spans if s["name"] == "upstream_attempt")
    assert attempt["attributes"]["stream"] is True
    assert attempt["status"] == "ok"


async def test_retry_backoff_spans(gateway):
    """可重试错误（500）重试时记录 upstream_attempt × 2 与 retry_backoff。"""
    ctx = gateway["ctx"]
    trace_id = "spans-retry-backoff"
    body = {
        "model": "fail500",
        "messages": [{"role": "user", "content": "hello"}],
        "trace_id": trace_id,
    }
    r = await gateway["client"].post(
        "/v1/chat/completions", json=body, headers=_headers()
    )
    assert r.status_code >= 500
    assert r.json()["error"]["code"] == "upstream_error"

    runtime = await _trace_runtime(ctx, trace_id)
    assert runtime["status"] == "error"
    spans = runtime["spans"]

    attempts = [s for s in spans if s["name"] == "upstream_attempt"]
    assert len(attempts) == 2  # gateway fixture: max_attempts=2
    assert [a["attributes"]["attempt"] for a in attempts] == [1, 2]
    assert all(a["status"] == "error" for a in attempts)
    assert all(a["attributes"]["error_code"] == "upstream_error" for a in attempts)

    backoffs = [s for s in spans if s["name"] == "retry_backoff"]
    assert len(backoffs) == 1
    assert backoffs[0]["attributes"]["attempt"] == 1
    assert backoffs[0]["attributes"]["backoff_ms"] > 0
    assert backoffs[0]["status"] == "ok"

    # 观测旁路：不改变原有计费口径（失败请求无 usage_metrics 行）
    row = await (
        await ctx.store._require_db().execute(
            "SELECT COUNT(*) AS c FROM usage_metrics WHERE trace_id = ?", (trace_id,)
        )
    ).fetchone()
    assert row["c"] == 0


async def test_structured_validation_error_span(gateway):
    """结构化校验失败：validation span 错误并嵌套于 upstream_attempt 之下。"""
    ctx = gateway["ctx"]
    trace_id = "spans-validation-fail"
    body = {
        "model": "badjson",
        "messages": [{"role": "user", "content": "hello"}],
        "trace_id": trace_id,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "intent",
                "schema": {
                    "type": "object",
                    "properties": {"intent": {"type": "string"}},
                    "required": ["intent"],
                },
            },
        },
    }
    r = await gateway["client"].post(
        "/v1/chat/completions", json=body, headers=_headers()
    )
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "structured_output_failed"

    runtime = await _trace_runtime(ctx, trace_id)
    assert runtime["status"] == "error"
    assert runtime["error_code"] == "structured_output_failed"
    spans = runtime["spans"]

    attempts = [s for s in spans if s["name"] == "upstream_attempt"]
    assert len(attempts) == 1
    assert attempts[0]["status"] == "error"
    assert attempts[0]["attributes"]["error_code"] == "structured_output_failed"

    validations = [s for s in spans if s["name"] == "structured_validation"]
    assert len(validations) == 1
    assert validations[0]["status"] == "error"
    assert validations[0]["attributes"]["valid"] is False
    assert validations[0]["attributes"]["error_code"] == "structured_output_failed"
    assert validations[0]["parent_span_id"] == attempts[0]["span_id"]


async def test_structured_validation_repaired_span(gateway):
    """平衡块修复通过时 span 标记 valid=True 且 repaired=True，响应内容已回写。"""
    ctx = gateway["ctx"]
    trace_id = "spans-validation-repaired"
    body = {
        "model": "jsonprefix",
        "messages": [{"role": "user", "content": "hello"}],
        "trace_id": trace_id,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "intent",
                "schema": {
                    "type": "object",
                    "properties": {
                        "intent": {"type": "string"},
                        "items": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["intent"],
                },
            },
        },
    }
    r = await gateway["client"].post(
        "/v1/chat/completions", json=body, headers=_headers()
    )
    assert r.status_code == 200
    content = r.json()["choices"][0]["message"]["content"]
    assert json.loads(content) == {"intent": "greeting", "items": ["a", "b"]}

    runtime = await _trace_runtime(ctx, trace_id)
    validations = [
        s for s in runtime["spans"] if s["name"] == "structured_validation"
    ]
    assert len(validations) == 1
    assert validations[0]["status"] == "ok"
    assert validations[0]["attributes"]["valid"] is True
    assert validations[0]["attributes"]["repaired"] is True


async def test_auto_route_records_budget_and_model_rate_limit_spans(gateway):
    ctx = gateway["ctx"]
    trace_id = "spans-auto"
    r = await gateway["client"].post(
        "/v1/chat/completions",
        json={
            "messages": [{"role": "user", "content": "hello"}],
            "task_tags": ["fast"],
            "project": "spans-auto-project",
            "budget_usd": 1.0,
            "trace_id": trace_id,
        },
        headers=_headers(),
    )
    assert r.status_code == 200
    assert r.json()["model"] == "ok"

    runtime = await _trace_runtime(ctx, trace_id)
    spans = runtime["spans"]
    names = [s["name"] for s in spans]
    assert "budget_query" in names
    assert "rate_limit_model" in names
    budget_span = next(s for s in spans if s["name"] == "budget_query")
    assert budget_span["attributes"]["budget_period"] == "all"
