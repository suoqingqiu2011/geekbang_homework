#!/usr/bin/env python3
"""
benchmark.py — LLM Gateway 轻量压测脚本（QPS / 并发 / P95 证据）。

特点：
  - 只依赖项目已有依赖（httpx/uvicorn/fastapi/pyyaml），不进入网关运行路径，
    不作为默认 pytest 用例；
  - 两种模式：
      * 外部模式（默认）：请求已运行的网关（--url / --api-key / --model）；
      * 自包含 mock 模式（--mock）：启动本地 mock 上游 + 网关（临时配置/SQLite），
        不消耗真实 Provider Key/费用，自动调高 rate_limit 以测通道路径。
  - 输出 JSON 报告：配置、环境（平台/CPU/Python/git commit/worker 数/上游延迟）、
    总请求/成功请求/错误率、实际 QPS、成功请求延迟 avg/P50/P95/P99/max。

用法示例：
    python scripts/benchmark.py --mock --concurrency 200 --duration 60 --rate 100 --output benchmark-report.json
    python scripts/benchmark.py --url http://127.0.0.1:8000 --api-key sk-gateway-dev \\
        --model deepseek-chat --concurrency 200 --duration 60 --output benchmark-report.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import math
import os
import platform
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Optional

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# mock 模式内置本地 Key（长度 >= 32，避免 dev 弱口令告警；不写入任何报告）
_MOCK_API_KEY = "sk-benchmark-local-0123456789abcdef"
_DEFAULT_EXTERNAL_API_KEY = "sk-gateway-dev"


# ─────────────────────────────────────────────────────────────
# 纯计算辅助（可单测）
# ─────────────────────────────────────────────────────────────
def _percentile(values: list[float], p: float) -> Optional[float]:
    """nearest-rank 分位：排序后取第 ceil(n * p/100) 个样本，无样本返回 None。"""
    if not values:
        return None
    ordered = sorted(values)
    rank = math.ceil(len(ordered) * p / 100.0)
    idx = min(max(rank - 1, 0), len(ordered) - 1)
    return ordered[idx]


def _round_opt(value: Optional[float], digits: int = 3) -> Optional[float]:
    return None if value is None else round(float(value), digits)


def _summarize_results(
    total: int, success: int, latencies: list[float], elapsed: float
) -> dict[str, Any]:
    """把原始压测计数整理为 summary + latency_ms（延迟仅统计成功请求）。"""
    errors = max(total - success, 0)
    avg = (sum(latencies) / len(latencies)) if latencies else None
    summary = {
        "elapsed_s": round(elapsed, 3),
        "total_requests": total,
        "success_requests": success,
        "errors": errors,
        "error_rate": round(errors / total, 6) if total else 0.0,
        "achieved_qps": round(total / elapsed, 3) if elapsed > 0 else 0.0,
        "success_qps": round(success / elapsed, 3) if elapsed > 0 else 0.0,
    }
    latency_ms = {
        "avg": _round_opt(avg),
        "p50": _round_opt(_percentile(latencies, 50)),
        "p95": _round_opt(_percentile(latencies, 95)),
        "p99": _round_opt(_percentile(latencies, 99)),
        "max": round(max(latencies), 3) if latencies else None,
    }
    return {"summary": summary, "latency_ms": latency_ms}


class _RateGate:
    """轻量恒定 QPS 调度器（单事件循环内无锁，给 worker 分配下一个发送时刻）。"""

    def __init__(self, rate_qps: float) -> None:
        self._interval = 1.0 / rate_qps
        self._next_at = 0.0

    async def wait(self, deadline: float) -> bool:
        now = time.perf_counter()
        if now >= deadline:
            return False
        slot = max(now, self._next_at)
        if slot >= deadline:
            return False
        self._next_at = slot + self._interval
        delay = slot - time.perf_counter()
        if delay > 0:
            await asyncio.sleep(delay)
        return time.perf_counter() < deadline


def _build_payload(model: Optional[str], max_tokens: int) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": max_tokens,
        "stream": False,
    }
    if model:
        payload["model"] = model
    return payload


# ─────────────────────────────────────────────────────────────
# 压测执行
# ─────────────────────────────────────────────────────────────
async def run_benchmark(
    *,
    url: str,
    api_key: str,
    payload: dict[str, Any],
    concurrency: int,
    duration: float,
    rate_qps: float,
    timeout: float,
) -> dict[str, Any]:
    endpoint = url.rstrip("/") + "/v1/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    limits = httpx.Limits(
        max_connections=max(concurrency + 10, 20),
        max_keepalive_connections=max(concurrency, 10),
    )
    timeout_cfg = httpx.Timeout(timeout)
    gate = _RateGate(rate_qps) if rate_qps > 0 else None

    total = 0
    success = 0
    latencies: list[float] = []
    status_counts: Counter[str] = Counter()
    error_types: Counter[str] = Counter()

    async with httpx.AsyncClient(
        timeout=timeout_cfg, limits=limits, trust_env=False
    ) as client:
        deadline = time.perf_counter() + duration
        start = time.perf_counter()

        async def worker() -> None:
            nonlocal total, success
            while True:
                if gate is not None and not await gate.wait(deadline):
                    return
                if time.perf_counter() >= deadline:
                    return
                t0 = time.perf_counter()
                try:
                    resp = await client.post(endpoint, headers=headers, json=payload)
                    latency_ms = (time.perf_counter() - t0) * 1000.0
                    total += 1
                    status_counts[str(resp.status_code)] += 1
                    if resp.status_code == 200:
                        success += 1
                        latencies.append(latency_ms)
                    else:
                        error_types[f"http_{resp.status_code}"] += 1
                except httpx.TimeoutException as exc:
                    total += 1
                    key = type(exc).__name__
                    error_types[key] += 1
                    status_counts[key] += 1
                except Exception as exc:  # noqa: BLE001 - 压测统计所有请求异常
                    total += 1
                    key = type(exc).__name__
                    error_types[key] += 1
                    status_counts[key] += 1

        await asyncio.gather(*(worker() for _ in range(concurrency)))
        elapsed = max(time.perf_counter() - start, 1e-9)

    result = _summarize_results(total, success, latencies, elapsed)
    result["status_counts"] = dict(sorted(status_counts.items()))
    result["errors_by_type"] = dict(sorted(error_types.items()))
    return result


# ─────────────────────────────────────────────────────────────
# 自包含 mock 模式：本地 mock 上游 + 网关（临时配置/SQLite）
# ─────────────────────────────────────────────────────────────
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_uvicorn(app: Any, port: int, label: str) -> tuple[Any, threading.Thread]:
    import uvicorn

    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(
        target=server.run, name=f"benchmark-{label}", daemon=True
    )
    thread.start()
    return server, thread


async def _wait_started(server: Any, label: str, timeout: float = 15.0) -> None:
    t0 = time.monotonic()
    while not server.started:
        if time.monotonic() - t0 > timeout:
            raise RuntimeError(f"{label} did not start within {timeout}s")
        await asyncio.sleep(0.02)


def _stop_uvicorn(server: Any, thread: threading.Thread) -> None:
    try:
        server.should_exit = True
    finally:
        thread.join(timeout=5.0)


@asynccontextmanager
async def _mock_stack(
    args: argparse.Namespace, api_key: str
) -> AsyncIterator[tuple[str, int]]:
    """启动 mock 上游与网关（临时配置/SQLite），退出时清理并恢复环境变量。"""
    import yaml

    from app.main import create_app
    from tests.mock_upstream import build_mock_app

    temp_dir = tempfile.TemporaryDirectory(prefix="llm-benchmark-")
    cfg_path = Path(temp_dir.name) / "gateway.yaml"
    db_path = Path(temp_dir.name) / "metrics.db"
    mock_port = _free_port()
    gateway_port = _free_port()
    mock_url = f"http://127.0.0.1:{mock_port}"
    gateway_url = f"http://127.0.0.1:{gateway_port}"

    mock_app = build_mock_app()
    delay_s = args.mock_upstream_delay_ms / 1000.0
    if delay_s > 0:
        @mock_app.middleware("http")
        async def _mock_delay(request, call_next):  # noqa: ANN001
            await asyncio.sleep(delay_s)
            return await call_next(request)

    max_conn = max(args.concurrency + 20, 100)
    cfg = {
        "server": {
            "host": "127.0.0.1",
            "port": gateway_port,
            "workers": 1,
            "log_level": "WARNING",
        },
        "storage": {"db_path": str(db_path), "tracing_ttl": 3600.0},
        "rate_limit": {
            "refill_rate": 100000.0,
            "bucket_capacity": 100000.0,
            "per_model": 100000.0,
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
            "max_connections": max_conn,
            "max_keepalive": max_conn,
            "connect_timeout": 5.0,
            "read_timeout": 30.0,
        },
        "api_keys": [api_key],
        "providers": {
            "mock": {
                "api_base_url": mock_url + "/v1",
                "api_key_env": "MOCK_KEY",
                "cost_per_million_tokens": 0.0,
                "thinking_capability": 0.5,
                "capacity": 100,
                "timeout": 30.0,
                "structured_output": "json_object",
                "model_aliases": {"bench-model": "ok"},
            }
        },
        "available_models": [
            {"name": "bench-model", "provider": "mock", "routing_weight": 1.0}
        ],
    }
    cfg_path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")

    env_keys = [
        "GATEWAY_CONFIG_FILE",
        "GATEWAY_DB_PATH",
        "GATEWAY_API_KEYS",
        "GATEWAY_ENV",
        "MOCK_KEY",
        "GATEWAY_RATE_MODEL",
        "GATEWAY_RATE_ENDPOINT",
        "GATEWAY_RATE_PROJECT",
        "GATEWAY_RATE_USER",
        "GATEWAY_RATE_REFILL",
        "GATEWAY_RATE_BUCKET",
    ]
    saved = {key: os.environ.get(key) for key in env_keys}
    # 显式设置 env（优先级最高），避免项目 .env 中的限流/Key/DB 配置干扰压测
    os.environ.update({
        "GATEWAY_CONFIG_FILE": str(cfg_path),
        "GATEWAY_DB_PATH": str(db_path),
        "GATEWAY_API_KEYS": api_key,
        "GATEWAY_ENV": "dev",
        "MOCK_KEY": "sk-mock-local-key",
        "GATEWAY_RATE_MODEL": "100000",
        "GATEWAY_RATE_ENDPOINT": "100000",
        "GATEWAY_RATE_PROJECT": "100000",
        "GATEWAY_RATE_USER": "100000",
        "GATEWAY_RATE_REFILL": "100000",
        "GATEWAY_RATE_BUCKET": "100000",
    })

    mock_server: Any = None
    mock_thread: Optional[threading.Thread] = None
    gw_server: Any = None
    gw_thread: Optional[threading.Thread] = None
    try:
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

        yield gateway_url, mock_port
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
# 报告与 CLI
# ─────────────────────────────────────────────────────────────
def _git_commit() -> Optional[str]:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=2,
        )
        return proc.stdout.strip() or None if proc.returncode == 0 else None
    except Exception:  # noqa: BLE001 - git 不可用时报告为 None
        return None


def _build_report(
    args: argparse.Namespace,
    *,
    base_url: str,
    model: Optional[str],
    result: dict[str, Any],
) -> dict[str, Any]:
    environment = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "git_commit": _git_commit(),
        "gateway_mode": "mock" if args.mock else "external",
        "gateway_url": base_url,
        "gateway_workers": 1 if args.mock else args.gateway_workers,
        "mock_upstream_delay_ms": (
            args.mock_upstream_delay_ms if args.mock else None
        ),
    }
    config = {
        "url": base_url,
        "model": model or "auto",
        "concurrency": args.concurrency,
        "duration_s": args.duration,
        "target_rate_qps": args.rate if args.rate > 0 else None,
        "timeout_s": args.timeout,
        "max_tokens": args.max_tokens,
    }
    return {
        "environment": environment,
        "config": config,
        **result,
    }


def _print_human(report: dict[str, Any]) -> None:
    env = report["environment"]
    cfg = report["config"]
    summary = report["summary"]
    latency = report["latency_ms"]
    print(
        f"mode={env['gateway_mode']} url={cfg['url']} model={cfg['model']} "
        f"concurrency={cfg['concurrency']} duration={cfg['duration_s']}s "
        f"target_rate={cfg['target_rate_qps']}"
    )
    print(
        f"requests: total={summary['total_requests']} "
        f"success={summary['success_requests']} errors={summary['errors']} "
        f"error_rate={summary['error_rate']:.6f}"
    )
    print(
        f"qps: achieved={summary['achieved_qps']} "
        f"success={summary['success_qps']} "
        f"elapsed_s={summary['elapsed_s']}"
    )
    print(
        f"latency_ms(success): avg={latency['avg']} p50={latency['p50']} "
        f"p95={latency['p95']} p99={latency['p99']} max={latency['max']}"
    )
    if report.get("errors_by_type"):
        print(f"errors_by_type: {report['errors_by_type']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="LLM Gateway 压测脚本：产出 QPS / 并发 / P95 报告（不进入网关运行路径）"
    )
    parser.add_argument(
        "--url", default="http://127.0.0.1:8000", help="外部模式网关地址"
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="网关准入 Key（mock 模式缺省使用内置本地 Key；外部模式缺省 sk-gateway-dev）",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="请求 model；mock 模式缺省 bench-model，外部模式省略表示自动选路",
    )
    parser.add_argument(
        "--concurrency", type=int, default=200, help="并发 worker 数（默认 200）"
    )
    parser.add_argument(
        "--duration", type=float, default=60.0, help="压测持续时间秒（默认 60）"
    )
    parser.add_argument(
        "--rate",
        type=float,
        default=0.0,
        help="目标恒定 QPS；0 表示闭环不限速、测最大吞吐（默认 0）",
    )
    parser.add_argument(
        "--timeout", type=float, default=30.0, help="单请求超时秒（默认 30）"
    )
    parser.add_argument(
        "--max-tokens", type=int, default=32, help="请求 max_tokens（默认 32）"
    )
    parser.add_argument(
        "--output", default=None, help="JSON 报告输出路径；省略则打印到 stdout"
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="自包含 mock 模式：启动本地 mock 上游 + 网关（临时配置/SQLite，不消耗真实 Key）",
    )
    parser.add_argument(
        "--mock-upstream-delay-ms",
        type=float,
        default=0.0,
        help="mock 模式给上游注入的固定延迟毫秒（默认 0）",
    )
    parser.add_argument(
        "--gateway-workers",
        type=int,
        default=None,
        help="外部模式部署 worker 数（仅写入报告元数据）",
    )
    return parser


async def _main_async(args: argparse.Namespace) -> None:
    if args.mock:
        api_key = args.api_key or _MOCK_API_KEY
        model: Optional[str] = args.model or "bench-model"
        async with _mock_stack(args, api_key) as (base_url, _mock_port):
            payload = _build_payload(model, args.max_tokens)
            result = await run_benchmark(
                url=base_url,
                api_key=api_key,
                payload=payload,
                concurrency=args.concurrency,
                duration=args.duration,
                rate_qps=args.rate,
                timeout=args.timeout,
            )
    else:
        api_key = args.api_key or _DEFAULT_EXTERNAL_API_KEY
        model = args.model
        base_url = args.url
        payload = _build_payload(model, args.max_tokens)
        result = await run_benchmark(
            url=base_url,
            api_key=api_key,
            payload=payload,
            concurrency=args.concurrency,
            duration=args.duration,
            rate_qps=args.rate,
            timeout=args.timeout,
        )

    report = _build_report(args, base_url=base_url, model=model, result=result)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        _print_human(report)
        print(f"report saved: {out_path}")
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    # 压测期间抑制逐请求 INFO 日志，保持报告输出干净
    for name in ("httpx", "httpcore", "watchfiles", "llm-gateway", "uvicorn.access"):
        logging.getLogger(name).setLevel(logging.WARNING)
    if args.concurrency < 1:
        parser.error("--concurrency must be >= 1")
    if args.duration <= 0:
        parser.error("--duration must be > 0")
    if args.rate < 0:
        parser.error("--rate must be >= 0")
    if args.timeout <= 0:
        parser.error("--timeout must be > 0")
    if args.max_tokens < 1:
        parser.error("--max-tokens must be >= 1")
    if args.mock_upstream_delay_ms < 0:
        parser.error("--mock-upstream-delay-ms must be >= 0")
    try:
        asyncio.run(_main_async(args))
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
