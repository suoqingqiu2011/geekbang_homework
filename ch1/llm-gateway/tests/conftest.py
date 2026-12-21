"""pytest 公共夹具：mock 上游服务 + 网关应用。"""

from __future__ import annotations

import asyncio
import os
import socket
import sys
import threading
from pathlib import Path
from typing import Any, AsyncIterator

import httpx
import pytest_asyncio
import uvicorn
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import create_app  # noqa: E402

from .mock_upstream import build_mock_app  # noqa: E402

# 测试隔离：显式固定网关级 API keys 环境变量。
# 注意：app.main 的 lifespan 启动时会执行 load_dotenv() 加载用户 .env，
# 而 config_manager.get_api_keys() 优先读取环境变量 GATEWAY_API_KEYS。
# 故此处须显式设置（而非 pop），使 load_dotenv(override=False) 不会用 .env 覆盖。
os.environ["GATEWAY_API_KEYS"] = "sk-test"
# 测试刻意使用弱 Key，固定为 dev profile，避免 developer 的 .env 设置了
# GATEWAY_ENV=production 时启动自检直接拒绝（生产环境会拒绝弱口令）。
os.environ["GATEWAY_ENV"] = "dev"


# ─────────────────────────────────────────────────────────────
# Session-scoped mock upstream server
# ─────────────────────────────────────────────────────────────
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest_asyncio.fixture(scope="session")
async def mock_url() -> AsyncIterator[str]:
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(build_mock_app(), host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        await asyncio.sleep(0.02)
    url = f"http://127.0.0.1:{port}"
    yield url
    server.should_exit = True
    thread.join(timeout=5)


# ─────────────────────────────────────────────────────────────
# Test gateway configuration factory
# ─────────────────────────────────────────────────────────────
def write_test_config(path: Path, mock_url: str, *, rate: dict[str, float] | None = None,
                      model_limit: float | None = None, bucket_capacity: float | None = None,
                      api_keys: list | None = None) -> None:
    providers = {
        "fail": {
            "api_base_url": mock_url + "/v1",
            "api_key_env": "MOCK_KEY",
            "cost_per_million_tokens": 1.0,
            "thinking_capability": 0.5,
            "capacity": 10,
            "timeout": 10.0,
            "model_aliases": {"fail500": "err500", "failauth": "errauth"},
        },
        "ok": {
            "api_base_url": mock_url + "/v1",
            "api_key_env": "MOCK_KEY",
            "cost_per_million_tokens": 3.0,
            # 分价：0.4*1.5 + 0.6*4.0 = 3.0，加权均价与单一均价一致，避免改变既有路由排序
            "cost_prompt_per_million_tokens": 1.5,
            "cost_completion_per_million_tokens": 4.0,
            "thinking_capability": 0.7,
            "capacity": 10,
            "timeout": 10.0,
            "model_aliases": {"ok": "ok", "broken": "broken", "badjson": "badjson", "badnan": "badnan", "jsonprefix": "jsonprefix", "nousage": "nousage", "slowstream": "slowstream", "rf400": "rf400", "jsonstream": "jsonstream"},
        },
        "timeout": {
            "api_base_url": mock_url + "/v1",
            "api_key_env": "MOCK_KEY",
            "cost_per_million_tokens": 4.0,
            "thinking_capability": 0.6,
            "capacity": 10,
            # 故意远小于 http_pool.read_timeout(3s)：验证 provider 级超时真正生效
            "timeout": 0.3,
            "model_aliases": {"slow": "timeout"},
        },
        "anthropic": {
            "api_base_url": mock_url,
            "api_key_env": "MOCK_KEY",
            "cost_per_million_tokens": 5.0,
            "thinking_capability": 0.9,
            "capacity": 10,
            "timeout": 10.0,
            "model_aliases": {"claude-ok": "claude-ok"},
        },
    }
    models = [
        {"name": "ok", "provider": "ok", "routing_weight": 1.0},
        {"name": "fail500", "provider": "fail", "routing_weight": 1.0},
        {"name": "failauth", "provider": "fail", "routing_weight": 1.0},
        {"name": "broken", "provider": "ok", "routing_weight": 1.0},
        {"name": "badjson", "provider": "ok", "routing_weight": 1.0},
        {"name": "nousage", "provider": "ok", "routing_weight": 1.0},
        {"name": "slowstream", "provider": "ok", "routing_weight": 1.0},
        {"name": "rf400", "provider": "ok", "routing_weight": 1.0},
        {"name": "jsonstream", "provider": "ok", "routing_weight": 1.0},
        {"name": "slow", "provider": "timeout", "routing_weight": 1.0},
        {"name": "claude-ok", "provider": "anthropic", "routing_weight": 1.0},
        {"name": "jsonprefix", "provider": "ok", "routing_weight": 1.0},
        {"name": "badnan", "provider": "ok", "routing_weight": 1.0},
    ]
    cfg = {
        "server": {"host": "0.0.0.0", "port": 8000, "workers": 1, "log_level": "WARNING"},
        "storage": {"db_path": str(path.parent / "test_metrics.db"), "tracing_ttl": 3600.0},
        "rate_limit": {
            "refill_rate": 100.0,
            "bucket_capacity": bucket_capacity if bucket_capacity is not None else 500.0,
            "per_model": model_limit if model_limit is not None else 10000.0,
            "per_endpoint": (rate or {}).get("endpoint", 10000.0),
            "per_project": (rate or {}).get("project", 10000.0),
            "per_user": (rate or {}).get("user", 10000.0),
        },
        "circuit_breaker": {"failure_threshold": 2, "recovery_timeout": 30.0, "half_open_max_calls": 2},
        "http_pool": {
            "max_connections": 100, "max_keepalive": 20,
            "connect_timeout": 2.0, "read_timeout": 3.0,
        },
        "api_keys": api_keys if api_keys is not None else ["sk-test"],
        "providers": providers,
        "available_models": models,
        "task_routing": {
            "types": {"code": ["claude-ok", "ok"], "cheap": ["ok"]},
            "tags": {"premium": ["claude-ok"], "fast": ["ok"]},
        },
    }
    path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")


@pytest_asyncio.fixture
async def gateway(tmp_path, mock_url):
    """启动一个指向 mock 上游的网关（每测试独立）。"""
    cfg_path = tmp_path / "gateway.yaml"
    write_test_config(cfg_path, mock_url)
    os.environ["GATEWAY_CONFIG_FILE"] = str(cfg_path)
    os.environ["GATEWAY_DB_PATH"] = str(tmp_path / "test_metrics.db")
    os.environ["MOCK_KEY"] = "sk-test"

    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        # 缩短重试策略，保证测试速度
        app.state.ctx.retry.policy.max_attempts = 2
        app.state.ctx.retry.policy.base_backoff = 0.01
        async with httpx.AsyncClient(
            transport=transport, base_url="http://gateway-test", timeout=20.0
        ) as client:
            yield {"client": client, "app": app, "ctx": app.state.ctx, "cfg_path": cfg_path}


# ─────────────────────────────────────────────────────────────
# Adapter 测试专用配置：覆盖 6 个 provider
# ─────────────────────────────────────────────────────────────
# 说明：openai / deepseek / kimi / qwen / ollama 共用 OpenAICompatAdapter
#（Bearer 鉴权 + POST {base}/chat/completions），anthropic 用 AnthropicAdapter
#（x-api-key 鉴权 + POST {base}/v1/messages）。
# 每个 provider 的 model_aliases 指向 mock_upstream 中不同的行为模型，
# 从而验证路由到正确 provider + 正确协议 + 正确的错误映射。
def write_multi_provider_config(path: Path, mock_url: str) -> None:
    providers = {
        "openai": {
            "api_base_url": mock_url + "/v1",
            "api_key_env": "MOCK_KEY",
            "cost_per_million_tokens": 10.0,
            "thinking_capability": 0.9,
            "capacity": 10,
            "timeout": 10.0,
            "structured_output": "json_schema",
            "model_aliases": {"gpt-4o": "ok", "streamopt400": "streamopt400", "gpt-429": "err429"},
        },
        "deepseek": {
            "api_base_url": mock_url + "/v1",
            "api_key_env": "MOCK_KEY",
            "cost_per_million_tokens": 1.0,
            "thinking_capability": 0.8,
            "capacity": 10,
            "timeout": 10.0,
            "model_aliases": {"deepseek-chat": "ok"},
        },
        "kimi": {
            "api_base_url": mock_url + "/v1",
            "api_key_env": "MOCK_KEY",
            "cost_per_million_tokens": 2.0,
            "thinking_capability": 0.85,
            "capacity": 10,
            "timeout": 10.0,
            "model_aliases": {"kimi-k2": "errauth"},
        },
        "qwen": {
            "api_base_url": mock_url + "/v1",
            "api_key_env": "MOCK_KEY",
            "cost_per_million_tokens": 1.5,
            "thinking_capability": 0.75,
            "capacity": 10,
            "timeout": 10.0,
            "model_aliases": {"qwen-max": "err500"},
        },
        "ollama": {
            "api_base_url": mock_url + "/v1",
            "api_key_env": "MOCK_KEY",
            "cost_per_million_tokens": 0.0,
            "thinking_capability": 0.4,
            "capacity": 3,
            # 故意远小于 http_pool.read_timeout(3s)：验证 provider 级超时真正生效
            "timeout": 0.3,
            "model_aliases": {"ollama-llama3": "timeout"},
        },
        "anthropic": {
            "api_base_url": mock_url,
            "api_key_env": "MOCK_KEY",
            "cost_per_million_tokens": 15.0,
            "thinking_capability": 0.95,
            "capacity": 5,
            "timeout": 10.0,
            "structured_output": "none",
            "model_aliases": {"claude-3-5-sonnet": "claude-3-5-sonnet", "claude-nousage": "claude-nousage", "claude-json": "claude-json", "claude-err500": "err500"},
        },
    }
    models = [
        {"name": "gpt-4o", "provider": "openai", "routing_weight": 1.0},
        {"name": "streamopt400", "provider": "openai", "routing_weight": 1.0},
        {"name": "gpt-429", "provider": "openai", "routing_weight": 1.0},
        {"name": "deepseek-chat", "provider": "deepseek", "routing_weight": 1.0},
        {"name": "kimi-k2", "provider": "kimi", "routing_weight": 1.0},
        {"name": "qwen-max", "provider": "qwen", "routing_weight": 1.0},
        {"name": "ollama-llama3", "provider": "ollama", "routing_weight": 1.0},
        {"name": "claude-3-5-sonnet", "provider": "anthropic", "routing_weight": 1.0},
        {"name": "claude-nousage", "provider": "anthropic", "routing_weight": 1.0},
        {"name": "claude-json", "provider": "anthropic", "routing_weight": 1.0},
        {"name": "claude-err500", "provider": "anthropic", "routing_weight": 1.0},
    ]
    cfg = {
        "server": {"host": "0.0.0.0", "port": 8000, "workers": 1, "log_level": "WARNING"},
        "storage": {"db_path": str(path.parent / "multi_metrics.db"), "tracing_ttl": 3600.0},
        "rate_limit": {
            "refill_rate": 100.0,
            "bucket_capacity": 500.0,
            "per_model": 10000.0,
            "per_endpoint": 10000.0,
            "per_project": 10000.0,
            "per_user": 10000.0,
        },
        "circuit_breaker": {"failure_threshold": 2, "recovery_timeout": 30.0, "half_open_max_calls": 2},
        "http_pool": {
            "max_connections": 100, "max_keepalive": 20,
            "connect_timeout": 2.0, "read_timeout": 3.0,
        },
        "api_keys": ["sk-test"],
        "providers": providers,
        "available_models": models,
    }
    path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")


@pytest_asyncio.fixture
async def multi_gateway(tmp_path, mock_url):
    """启动一个包含全部 6 个 provider（openai/deepseek/kimi/qwen/ollama/anthropic）
    指向 mock 上游的网关，用于 adapter 协议测试。"""
    cfg_path = tmp_path / "gateway_multi.yaml"
    write_multi_provider_config(cfg_path, mock_url)
    os.environ["GATEWAY_CONFIG_FILE"] = str(cfg_path)
    os.environ["GATEWAY_DB_PATH"] = str(tmp_path / "multi_metrics.db")
    os.environ["MOCK_KEY"] = "sk-test"

    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with app.router.lifespan_context(app):
        app.state.ctx.retry.policy.max_attempts = 2
        app.state.ctx.retry.policy.base_backoff = 0.01
        async with httpx.AsyncClient(
            transport=transport, base_url="http://gateway-test", timeout=20.0
        ) as client:
            yield {"client": client, "app": app, "ctx": app.state.ctx, "cfg_path": cfg_path}
