#!/usr/bin/env python3
"""
verify.py — LLM Gateway 一键功能验收脚本（CLI）。

覆盖 7 项功能点：
  1. nonstream        非流式对话
  2. sse              SSE 流式输出
  3. json_schema      结构化输出（json_schema + 校验修复回写）
  4. template_version 提示词模板版本引用
  5. admin_summary    /v1/admin/summary 汇总查询
  6. rate_limit_429   分层限流 429
  7. retry_fallback   故障注入重试 / fallback

两种模式：
  - 自包含 mock 模式（默认 / --mock）：启动本地 mock 上游 + 临时网关
    （临时配置/SQLite，不消耗真实 Provider Key/费用），7 项检查均可确定性验证；
  - 外部模式（--url）：对已运行网关执行。非流式 / SSE / json_schema / 模板 /
    admin 汇总直接可用；429 需配合 --rate-limit-model，故障注入需配合
    --fault-task-type，未提供时该项标记 SKIP。

用法示例：
    python scripts/verify.py --mock
    python scripts/verify.py --url http://127.0.0.1:8000 --api-key sk-gateway-dev --model deepseek-chat
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
import tempfile
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, AsyncIterator, Optional

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.benchmark import (  # noqa: E402 - 复用 mock 栈启停辅助
    _free_port,
    _start_uvicorn,
    _stop_uvicorn,
    _wait_started,
)

# mock 模式内置本地 Key（不写入任何报告）
_MOCK_API_KEY = "sk-verify-local-0123456789abcdef0123"
_DEFAULT_EXTERNAL_API_KEY = "sk-gateway-dev"

_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string"},
        "items": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["intent"],
}

# mock 栈中通过 env 显式写死的运行参数（保存/恢复，避免受用户环境与 .env 干扰）
_MOCK_ENV = {
    "GATEWAY_ENV": "dev",
    "MOCK_KEY": "sk-mock-local-key",
    "GATEWAY_RATE_MODEL": "1.0",
    "GATEWAY_RATE_ENDPOINT": "100000",
    "GATEWAY_RATE_PROJECT": "100000",
    "GATEWAY_RATE_USER": "100000",
    "GATEWAY_RATE_REFILL": "1.0",
    "GATEWAY_RATE_BUCKET": "0",
    "GATEWAY_CB_THRESHOLD": "1000",
    "GATEWAY_CB_RECOVERY": "30.0",
    "GATEWAY_CB_HALF_OPEN": "10",
    "GATEWAY_POOL_CONNS": "100",
    "GATEWAY_POOL_KEEPALIVE": "20",
    "GATEWAY_POOL_CONNECT_TO": "5.0",
    "GATEWAY_POOL_READ_TO": "15.0",
}


@dataclass
class _CheckResult:
    name: str
    status: str  # PASS / FAIL / SKIP
    detail: str
    elapsed_ms: float


class _SkipCheck(Exception):
    """当前环境无法验证该项（外部模式未提供对应配置参数）。"""


def _parse_sse_events(text: str) -> list[dict[str, Any]]:
    """把 SSE 文本解析为事件列表；[DONE] 归一为 {"type": "[DONE]"}，忽略注释/空行。"""
    events: list[dict[str, Any]] = []
    for line in text.splitlines():
        if not line.startswith("data: "):
            continue
        payload = line[len("data: "):]
        if payload == "[DONE]":
            events.append({"type": "[DONE]"})
        else:
            events.append(json.loads(payload))
    return events


def _summarize(results: list[_CheckResult]) -> dict[str, int]:
    counts = {"PASS": 0, "FAIL": 0, "SKIP": 0, "total": len(results)}
    for item in results:
        if item.status in counts:
            counts[item.status] += 1
    return counts


def _headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}


def _chat_body(cfg: dict[str, Any], model: Optional[str], **extra: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "messages": [{"role": "user", "content": "hello"}],
        "max_tokens": 32,
    }
    if model:
        body["model"] = model
    body.update(extra)
    return body


# ─────────────────────────────────────────────────────────────
# 7 项检查
# ─────────────────────────────────────────────────────────────
async def _check_nonstream(client: httpx.AsyncClient, cfg: dict[str, Any]) -> str:
    body = _chat_body(cfg, cfg["model"])
    r = await client.post(f"{cfg['base_url']}/v1/chat/completions", headers=_headers(cfg["api_key"]), json=body)
    assert r.status_code == 200, f"期望 200，实际 {r.status_code}: {r.text[:200]}"
    data = r.json()
    assert data.get("object") == "chat.completion", f"响应 object 异常: {data.get('object')}"
    content = data["choices"][0]["message"]["content"]
    assert isinstance(content, str) and content, "响应 content 为空"
    if cfg["mode"] == "mock":
        assert content == "Hello world", f"mock 响应 content 异常: {content!r}"
    snippet = content.replace("\n", " ")[:40]
    return f"model={data.get('model')} status=200 content={snippet!r}"


async def _check_sse(client: httpx.AsyncClient, cfg: dict[str, Any]) -> str:
    body = _chat_body(cfg, cfg["model"], stream=True)
    async with client.stream(
        "POST",
        f"{cfg['base_url']}/v1/chat/completions",
        headers=_headers(cfg["api_key"]),
        json=body,
    ) as resp:
        status = resp.status_code
        raw = await resp.aread()
    assert status == 200, f"期望 200，实际 {status}: {raw[:200]!r}"
    events = _parse_sse_events(raw.decode("utf-8", errors="replace"))
    assert events, "未解析到任何 SSE data 事件"
    assert events[-1].get("type") == "[DONE]", f"SSE 未以 [DONE] 结束: {events[-1]}"
    chunks = [
        ev for ev in events
        if isinstance(ev.get("choices"), list)
        and ev["choices"]
        and (ev["choices"][0].get("delta") or {}).get("content")
    ]
    assert chunks, "SSE 未收到任何 delta.content chunk"
    return f"chunks={len(chunks)} events={len(events)} 以 [DONE] 结束"


async def _check_json_schema(client: httpx.AsyncClient, cfg: dict[str, Any]) -> str:
    model = cfg["json_model"] if cfg["mode"] == "mock" else cfg["model"]
    body = _chat_body(
        cfg,
        model,
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "intent", "schema": _JSON_SCHEMA},
        },
    )
    r = await client.post(
        f"{cfg['base_url']}/v1/chat/completions",
        headers=_headers(cfg["api_key"]),
        json=body,
    )
    assert r.status_code == 200, f"期望 200，实际 {r.status_code}: {r.text[:200]}"
    content = r.json()["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    assert isinstance(parsed, dict), "响应 content 不是 JSON 对象"
    assert isinstance(parsed.get("intent"), str), f"缺少 schema 必需字段 intent: {parsed}"
    if cfg["mode"] == "mock":
        # mock 的 verify-json 返回带说明前后缀的 JSON：验证校验修复后已回写为纯 JSON
        assert parsed["intent"] == "greeting", f"意图字段异常: {parsed}"
        assert "Sure" not in content and "Hope" not in content, (
            f"前后缀文本未被回写去除: {content[:120]!r}"
        )
    return f"model={model} content 为合法 JSON，intent={parsed['intent']!r}"


async def _check_template_version(client: httpx.AsyncClient, cfg: dict[str, Any]) -> str:
    base = cfg["base_url"]
    headers = _headers(cfg["api_key"])
    template_id = f"verify-tpl-{uuid.uuid4().hex[:8]}"
    clear_captures = cfg.get("mock_captures")
    try:
        r = await client.post(
            f"{base}/v1/templates",
            headers=headers,
            json={"template_id": template_id, "name": "verify", "content": "VERIFY_V1 {{topic}}"},
        )
        assert r.status_code == 200 and r.json()["version"] == 1, f"创建 v1 失败: {r.text[:200]}"

        r = await client.post(
            f"{base}/v1/templates",
            headers=headers,
            json={"template_id": template_id, "name": "verify", "content": "VERIFY_V2 {{topic}}"},
        )
        assert r.status_code == 200 and r.json()["version"] == 2, f"创建 v2 失败: {r.text[:200]}"

        r = await client.get(f"{base}/v1/templates/{template_id}", params={"version": 1}, headers=headers)
        assert r.status_code == 200 and r.json()["content"] == "VERIFY_V1 {{topic}}", (
            f"按版本查询 v1 失败: {r.text[:200]}"
        )

        r = await client.post(
            f"{base}/v1/templates/{template_id}/render",
            headers=headers,
            json={"variables": {"topic": "cats"}, "version": 1},
        )
        assert r.status_code == 200 and r.json()["rendered"] == "VERIFY_V1 cats", (
            f"渲染 v1 失败: {r.text[:200]}"
        )

        if clear_captures is not None:
            clear_captures()  # 清空上游捕获，验证 chat 请求实际引用的是 v1
        body = _chat_body(
            cfg,
            cfg["model"],
            template_id=template_id,
            template_version=1,
            template_vars={"topic": "cats"},
        )
        r = await client.post(f"{base}/v1/chat/completions", headers=headers, json=body)
        assert r.status_code == 200, f"模板对话期望 200，实际 {r.status_code}: {r.text[:200]}"

        if clear_captures is not None:
            captured = clear_captures()
            all_messages = [
                str(msg.get("content", ""))
                for req in captured
                for msg in (req.get("messages") or [])
            ]
            assert any("VERIFY_V1 cats" in c for c in all_messages), (
                f"上游未收到 v1 渲染结果: {captured}"
            )
            assert not any("VERIFY_V2" in c for c in all_messages), (
                f"错误引用了 v2 版本: {captured}"
            )
    finally:
        try:
            await client.delete(f"{base}/v1/templates/{template_id}", headers=headers)
        except Exception:  # noqa: BLE001 - 清理失败不影响验收结果
            pass
    return f"模板 {template_id} 保留 v1/v2 历史，chat 指定 template_version=1 命中 v1 渲染结果"


async def _check_admin_summary(client: httpx.AsyncClient, cfg: dict[str, Any]) -> str:
    base = cfg["base_url"]
    headers = _headers(cfg["api_key"])
    r = await client.get(f"{base}/v1/admin/summary", headers=headers)
    assert r.status_code == 200, f"期望 200，实际 {r.status_code}: {r.text[:200]}"
    data = r.json()
    for key in ("requests", "total_requests", "total_tokens", "errors", "error_rate"):
        assert key in data, f"summary 缺少字段 {key}: {data}"
    assert data["requests"] >= 4, f"成功请求数应 >= 4（前面已完成 4 次调用），实际 {data['requests']}"
    assert data["total_requests"] >= data["requests"], f"total_requests 口径异常: {data}"
    if cfg["mode"] == "mock":
        assert data["total_tokens"] > 0, f"total_tokens 应大于 0: {data}"

    r2 = await client.get(
        f"{base}/v1/admin/summary", params={"group_by": "provider_model", "days": 1}, headers=headers
    )
    assert r2.status_code == 200, f"分组 summary 期望 200，实际 {r2.status_code}: {r2.text[:200]}"
    grouped = r2.json()
    assert grouped.get("group_by") == "provider_model", f"group_by 回显异常: {grouped}"
    items = grouped.get("items") or []
    assert items, "分组 summary items 为空"
    for item in items:
        for key in ("provider", "model", "requests", "errors", "fallback_requests"):
            assert key in item, f"分组条目缺少字段 {key}: {item}"
    return (
        f"requests={data['requests']} total_requests={data['total_requests']} "
        f"total_tokens={data['total_tokens']} providers={data['providers']} grouped_items={len(items)}"
    )


async def _check_rate_limit(
    client: httpx.AsyncClient, cfg: dict[str, Any], attempts: int
) -> str:
    model = cfg["limited_model"]
    if not model:
        raise _SkipCheck(
            "外部模式未指定 --rate-limit-model，无法触发限流（使用 --mock 可完整验证）"
        )
    headers = _headers(cfg["api_key"])
    passed = 0
    hit_at: Optional[int] = None
    for i in range(1, attempts + 1):
        r = await client.post(
            f"{cfg['base_url']}/v1/chat/completions",
            headers=headers,
            json=_chat_body(cfg, model, max_tokens=8),
        )
        if r.status_code == 200:
            passed += 1
            continue
        if r.status_code == 429:
            code = (r.json().get("error") or {}).get("code")
            assert code == "rate_limit_exceeded", f"429 错误码异常: {code}"
            hit_at = i
            break
        raise AssertionError(f"第 {i} 次请求返回意外状态 {r.status_code}: {r.text[:200]}")
    assert hit_at is not None, f"连续 {attempts} 次请求均未触发 429（模型 {model}）"
    if cfg["mode"] == "mock":
        assert passed >= 1, "mock 限流应先放行若干请求再触发 429"
    return f"model={model} 放行 {passed} 次后第 {hit_at} 次返回 429 rate_limit_exceeded"


async def _check_retry_fallback(client: httpx.AsyncClient, cfg: dict[str, Any]) -> str:
    task_type = cfg["fault_task_type"]
    if not task_type:
        raise _SkipCheck(
            "外部模式未指定 --fault-task-type，无法注入故障链（使用 --mock 可完整验证）"
        )
    headers = _headers(cfg["api_key"])
    clear_captures = cfg.get("mock_captures")
    if clear_captures is not None:
        clear_captures()  # 清空历史捕获，统计本次请求的上游重试/fallback
    # 不传 model：走 task_routing 有序候选链（mock 为 verify-fail → verify-ok）
    body = {
        "messages": [{"role": "user", "content": "hello"}],
        "max_tokens": 16,
        "task_type": task_type,
    }
    r = await client.post(
        f"{cfg['base_url']}/v1/chat/completions", headers=headers, json=body
    )
    assert r.status_code == 200, f"期望 fallback 后 200，实际 {r.status_code}: {r.text[:200]}"
    data = r.json()
    if cfg["mode"] == "mock":
        captured = clear_captures() if clear_captures is not None else []
        upstream_models = [str(req.get("model")) for req in captured]
        fail_hits = sum(1 for m in upstream_models if m == "err500")
        ok_hits = sum(1 for m in upstream_models if m == "ok")
        assert data.get("model") == "verify-ok", f"fallback 命中模型异常: {data.get('model')}"
        assert fail_hits >= 2, f"故障候选应至少重试一次，实际上游序列: {upstream_models}"
        assert ok_hits >= 1, f"未观察到成功候选被调用，实际上游序列: {upstream_models}"
        return f"故障候选重试 {fail_hits} 次后 fallback 成功，响应 model={data.get('model')}"
    return f"task_type={task_type} 返回 200 model={data.get('model')}（重试细节依赖现网故障注入配置）"


# ─────────────────────────────────────────────────────────────
# 检查调度与输出
# ─────────────────────────────────────────────────────────────
async def _run_checks(
    client: httpx.AsyncClient, cfg: dict[str, Any], args: argparse.Namespace
) -> list[_CheckResult]:
    plan = [
        ("nonstream", lambda: _check_nonstream(client, cfg)),
        ("sse", lambda: _check_sse(client, cfg)),
        ("json_schema", lambda: _check_json_schema(client, cfg)),
        ("template_version", lambda: _check_template_version(client, cfg)),
        ("admin_summary", lambda: _check_admin_summary(client, cfg)),
        ("rate_limit_429", lambda: _check_rate_limit(client, cfg, args.rate_limit_attempts)),
        ("retry_fallback", lambda: _check_retry_fallback(client, cfg)),
    ]
    results: list[_CheckResult] = []
    for name, fn in plan:
        t0 = time.perf_counter()
        try:
            detail = await fn()
            status = "PASS"
        except _SkipCheck as exc:
            status, detail = "SKIP", str(exc)
        except Exception as exc:  # noqa: BLE001 - 验收脚本需把任何失败汇总为 FAIL
            status, detail = "FAIL", f"{type(exc).__name__}: {exc}"
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        results.append(_CheckResult(name, status, detail, elapsed_ms))
        print(f"[{status:<4}] {name:<16} {detail} ({elapsed_ms:.0f}ms)")
    return results


def _print_summary(results: list[_CheckResult]) -> dict[str, int]:
    counts = _summarize(results)
    print(
        f"汇总: PASS={counts['PASS']} FAIL={counts['FAIL']} "
        f"SKIP={counts['SKIP']}（共 {counts['total']} 项）"
    )
    return counts


# ─────────────────────────────────────────────────────────────
# 自包含 mock 模式：本地 mock 上游 + 临时网关（临时配置/SQLite）
# ─────────────────────────────────────────────────────────────
@asynccontextmanager
async def _mock_stack(api_key: str) -> AsyncIterator[dict[str, Any]]:
    import yaml

    from app.main import create_app
    from tests.mock_upstream import build_mock_app, take_openai_requests

    temp_dir = tempfile.TemporaryDirectory(prefix="llm-verify-")
    cfg_path = Path(temp_dir.name) / "gateway.yaml"
    db_path = Path(temp_dir.name) / "metrics.db"
    mock_port = _free_port()
    gateway_port = _free_port()
    mock_url = f"http://127.0.0.1:{mock_port}"
    gateway_url = f"http://127.0.0.1:{gateway_port}"

    cfg = {
        "server": {
            "host": "127.0.0.1",
            "port": gateway_port,
            "workers": 1,
            "log_level": "WARNING",
        },
        "storage": {"db_path": str(db_path), "tracing_ttl": 3600.0},
        # bucket_capacity=0 → 每桶容量取 rate*5：per_model=1 → 模型桶容量 5，
        # 足以放行 5 次后稳定触发 429；endpoint/project/user 桶容量极大不干扰。
        "rate_limit": {
            "refill_rate": 1.0,
            "bucket_capacity": 0.0,
            "per_model": 1.0,
            "per_endpoint": 100000.0,
            "per_project": 100000.0,
            "per_user": 100000.0,
        },
        "circuit_breaker": {
            "failure_threshold": 1000,
            "recovery_timeout": 30.0,
            "half_open_max_calls": 10,
        },
        "http_pool": {
            "max_connections": 100,
            "max_keepalive": 20,
            "connect_timeout": 5.0,
            "read_timeout": 15.0,
        },
        "api_keys": [api_key],
        "providers": {
            "mock-ok": {
                "api_base_url": mock_url + "/v1",
                "api_key_env": "MOCK_KEY",
                "cost_per_million_tokens": 0.0,
                "thinking_capability": 0.5,
                "capacity": 10,
                "timeout": 10.0,
                "structured_output": "json_schema",
                "model_aliases": {
                    "verify-ok": "ok",
                    "verify-json": "jsonprefix",
                    "verify-limited": "ok",
                },
            },
            "mock-fail": {
                "api_base_url": mock_url + "/v1",
                "api_key_env": "MOCK_KEY",
                "cost_per_million_tokens": 0.0,
                "thinking_capability": 0.5,
                "capacity": 10,
                "timeout": 10.0,
                "structured_output": "json_object",
                "model_aliases": {"verify-fail": "err500"},
            },
        },
        "available_models": [
            {"name": "verify-ok", "provider": "mock-ok", "routing_weight": 1.0},
            {"name": "verify-json", "provider": "mock-ok", "routing_weight": 1.0},
            {"name": "verify-limited", "provider": "mock-ok", "routing_weight": 1.0},
            {"name": "verify-fail", "provider": "mock-fail", "routing_weight": 1.0},
        ],
        "task_routing": {"types": {"verify-retry": ["verify-fail", "verify-ok"]}},
    }
    cfg_path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")

    env_updates = {
        **_MOCK_ENV,
        "GATEWAY_CONFIG_FILE": str(cfg_path),
        "GATEWAY_DB_PATH": str(db_path),
        "GATEWAY_API_KEYS": api_key,
    }
    saved = {key: os.environ.get(key) for key in env_updates}
    os.environ.update(env_updates)

    mock_server: Any = None
    mock_thread: Any = None
    gw_server: Any = None
    gw_thread: Any = None
    try:
        mock_app = build_mock_app()
        mock_server, mock_thread = _start_uvicorn(mock_app, mock_port, "mock-upstream")
        await _wait_started(mock_server, "mock upstream")

        gw_app = create_app()
        gw_server, gw_thread = _start_uvicorn(gw_app, gateway_port, "gateway")
        await _wait_started(gw_server, "gateway")

        async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
            deadline = time.monotonic() + 10.0
            while True:
                try:
                    resp = await client.get(f"{gateway_url}/readyz")
                    if resp.status_code == 200:
                        break
                except Exception:  # noqa: BLE001 - 启动阶段轮询容错
                    pass
                if time.monotonic() >= deadline:
                    raise RuntimeError("gateway /readyz not ready within 10s")
                await asyncio.sleep(0.05)

        # 缩短故障注入重试退避，保证验收脚本快速、确定性完成
        gw_app.state.ctx.retry.policy.max_attempts = 2
        gw_app.state.ctx.retry.policy.base_backoff = 0.01

        yield {
            "mode": "mock",
            "base_url": gateway_url,
            "api_key": api_key,
            "model": "verify-ok",
            "json_model": "verify-json",
            "limited_model": "verify-limited",
            "fault_task_type": "verify-retry",
            "mock_captures": take_openai_requests,
        }
    finally:
        if gw_server is not None and gw_thread is not None:
            _stop_uvicorn(gw_server, gw_thread)
        if mock_server is not None and mock_thread is not None:
            _stop_uvicorn(mock_server, mock_thread)
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        temp_dir.cleanup()


# ─────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="LLM Gateway 一键功能验收（非流式 / SSE / 结构化输出 / 模板版本 / admin 汇总 / 429 / 重试）"
    )
    parser.add_argument(
        "--url",
        default=None,
        help="外部模式：已运行网关地址（省略则使用自包含 mock 模式）",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="自包含 mock 模式（默认；与 --url 互斥）",
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="网关准入 Key（mock 模式使用内置本地 Key；外部模式缺省 sk-gateway-dev）",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="外部模式请求 model；省略表示由网关自动选路（mock 模式忽略）",
    )
    parser.add_argument(
        "--rate-limit-model",
        default=None,
        help="外部模式触发 429 的模型名（需预先配置低 per_model 限额；mock 模式忽略）",
    )
    parser.add_argument(
        "--rate-limit-attempts",
        type=int,
        default=10,
        help="429 检查的最大连续请求次数（默认 10）",
    )
    parser.add_argument(
        "--fault-task-type",
        default=None,
        help="外部模式故障注入使用的 task_type（需配置失败→成功候选链；mock 模式忽略）",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="单请求超时秒（默认 15）",
    )
    return parser


async def _main_async(args: argparse.Namespace) -> int:
    # 限流/故障注入会触发预期的 WARNING 日志，验收输出保持干净
    logging.getLogger("llm-gateway").setLevel(logging.ERROR)
    for name in ("httpx", "httpcore", "watchfiles", "uvicorn.access"):
        logging.getLogger(name).setLevel(logging.WARNING)

    use_mock = args.mock or not args.url
    if use_mock:
        api_key = args.api_key or _MOCK_API_KEY
        stack_cfg = _mock_stack(api_key)
        async with stack_cfg as cfg:
            print(f"LLM Gateway 验收（mode=mock, url={cfg['base_url']}）")
            async with httpx.AsyncClient(timeout=args.timeout, trust_env=False) as client:
                results = await _run_checks(client, cfg, args)
            counts = _print_summary(results)
            return 0 if counts["FAIL"] == 0 else 1

    api_key = args.api_key or _DEFAULT_EXTERNAL_API_KEY
    base_url = args.url.rstrip("/")
    cfg = {
        "mode": "external",
        "base_url": base_url,
        "api_key": api_key,
        "model": args.model,
        "json_model": args.model,
        "limited_model": args.rate_limit_model,
        "fault_task_type": args.fault_task_type,
        "mock_captures": None,
    }
    async with httpx.AsyncClient(timeout=args.timeout, trust_env=False) as client:
        try:
            resp = await client.get(f"{base_url}/healthz")
        except Exception as exc:  # noqa: BLE001 - 网络不可达直接报错退出
            print(f"无法连接网关 {base_url}: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 2
        if resp.status_code != 200:
            print(f"网关健康检查失败 {base_url}/healthz: HTTP {resp.status_code}", file=sys.stderr)
            return 2
        print(f"LLM Gateway 验收（mode=external, url={base_url}）")
        results = await _run_checks(client, cfg, args)
        counts = _print_summary(results)
        return 0 if counts["FAIL"] == 0 else 1


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.mock and args.url:
        parser.error("--mock 与 --url 互斥：mock 为自包含本地栈，--url 指向已运行网关")
    if args.rate_limit_attempts < 1:
        parser.error("--rate-limit-attempts must be >= 1")
    if args.timeout <= 0:
        parser.error("--timeout must be > 0")
    try:
        return asyncio.run(_main_async(args))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
