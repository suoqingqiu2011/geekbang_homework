"""配置热更新原子性单元测试（G17 / M4）。"""

from __future__ import annotations

import yaml

from app.core.config_manager import ConfigurationManager
from app.core.http_client_pool import SharedHttpClientPool


def _write(path, providers=None, api_keys=None):
    path.write_text(
        yaml.safe_dump(
            {
                "server": {"host": "0.0.0.0", "port": 8000, "workers": 4, "log_level": "INFO"},
                "providers": providers or {
                    "p1": {
                        "api_base_url": "http://p1/v1",
                        "cost_per_million_tokens": 1.0,
                        "thinking_capability": 0.5,
                        "capacity": 5,
                    }
                },
                "api_keys": api_keys or ["k1"],
                "available_models": [{"name": "m1", "provider": "p1", "routing_weight": 1.0}],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )


async def test_reload_success(tmp_path):
    p = tmp_path / "c.yaml"
    _write(p)
    cm = ConfigurationManager(config_path=str(p))
    ok = await cm.reload()
    assert ok
    v1 = cm.version
    assert cm.config.loaded
    assert cm.config.providers["p1"].api_base_url == "http://p1/v1"

    # 热更新：新增 provider
    _write(p, providers={
        "p1": {"api_base_url": "http://p1/v1", "cost_per_million_tokens": 1.0, "thinking_capability": 0.5, "capacity": 5},
        "p2": {"api_base_url": "http://p2/v1", "cost_per_million_tokens": 2.0, "thinking_capability": 0.8, "capacity": 5},
    })
    ok = await cm.reload()
    assert ok
    assert cm.version == v1 + 1
    assert "p2" in cm.config.providers


async def test_reload_tolerates_null_price_fields(tmp_path):
    """显式空值（YAML `key:` / null）按“未配置”处理，不再让整次 reload 失败。"""
    p = tmp_path / "c.yaml"
    _write(p)
    cm = ConfigurationManager(config_path=str(p))
    await cm.reload()
    v1 = cm.version

    _write(p, providers={
        "p1": {
            "api_base_url": "http://p1/v1",
            "cost_per_million_tokens": 2.0,
            "cost_prompt_per_million_tokens": None,
            "cost_completion_per_million_tokens": None,
            "thinking_capability": None,
            "capacity": 5,
        }
    })
    ok = await cm.reload()
    assert ok and cm.version == v1 + 1
    prov = cm.config.providers["p1"]
    # 分价为 null → 回退单一均价；其他 null 数值 → 取缺省
    assert prov.resolve_effective_costs() == (2.0, 2.0)
    assert prov.thinking_capability == 0.5


async def test_reload_failure_keeps_old(tmp_path):
    p = tmp_path / "c.yaml"
    _write(p)
    cm = ConfigurationManager(config_path=str(p))
    await cm.reload()
    v1 = cm.version
    old_providers = dict(cm.config.providers)

    # 写入损坏 YAML
    p.write_text("providers: [unclosed\n  bad", encoding="utf-8")
    ok = await cm.reload()
    assert ok is False
    assert cm.version == v1  # 版本不变
    assert cm.config.providers.keys() == old_providers.keys()  # 旧配置保留


async def test_env_override(tmp_path, monkeypatch):
    p = tmp_path / "c.yaml"
    _write(p)
    monkeypatch.setenv("GATEWAY_PORT", "9999")
    cm = ConfigurationManager(config_path=str(p))
    await cm.reload()
    assert cm.config.port == 9999


async def test_api_keys_env_override(tmp_path, monkeypatch):
    p = tmp_path / "c.yaml"
    _write(p)
    monkeypatch.setenv("GATEWAY_API_KEYS", "env-key-1,env-key-2")
    cm = ConfigurationManager(config_path=str(p))
    await cm.reload()
    assert cm.get_api_keys() == ["env-key-1", "env-key-2"]


# ─────────────────────────────────────────────────────────────
# ★ providers.*.timeout 已接线：显式配置覆盖池级读取超时
# ─────────────────────────────────────────────────────────────
def _write_with_timeout(path, provider_timeout, pool_read_timeout=60.0):
    path.write_text(
        yaml.safe_dump(
            {
                "http_pool": {"read_timeout": pool_read_timeout},
                "providers": {
                    "p1": {
                        "api_base_url": "http://p1/v1",
                        "cost_per_million_tokens": 1.0,
                        "capacity": 5,
                        "timeout": provider_timeout,
                    }
                },
                "api_keys": ["k1"],
                "available_models": [
                    {"name": "m1", "provider": "p1", "routing_weight": 1.0}
                ],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )


async def test_provider_timeout_is_parsed_and_effective(tmp_path, caplog):
    """provider.timeout 原样解析，且不再产生"不会生效"告警。"""
    p = tmp_path / "c.yaml"
    _write_with_timeout(p, provider_timeout=0.001, pool_read_timeout=60.0)
    cm = ConfigurationManager(config_path=str(p))
    with caplog.at_level("WARNING"):
        assert await cm.reload()

    provider = cm.config.providers["p1"]
    assert provider.timeout == 0.001
    assert provider.resolve_read_timeout(cm.config.http_pool.read_timeout) == 0.001
    assert cm.config.http_pool.read_timeout == 60.0
    assert not any("不会生效" in r.message for r in caplog.records), caplog.text


async def test_provider_timeout_absent_falls_back_to_pool(tmp_path):
    """未配置 timeout 时继承 http_pool.read_timeout。"""
    p = tmp_path / "c.yaml"
    _write(p)
    cm = ConfigurationManager(config_path=str(p))
    assert await cm.reload()

    provider = cm.config.providers["p1"]
    assert provider.timeout is None
    assert provider.resolve_read_timeout(cm.config.http_pool.read_timeout) == 60.0


def _write_task_config(path, *, types=None, tags=None):
    path.write_text(
        yaml.safe_dump(
            {
                "providers": {
                    "p1": {"api_base_url": "http://p1/v1", "cost_per_million_tokens": 1.0},
                },
                "available_models": [
                    {"name": "m1", "provider": "p1"},
                    {"name": "m2", "provider": "p1"},
                ],
                "task_routing": {"types": types or {}, "tags": tags or {}},
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )


async def test_task_routing_parsed_with_valid_models(tmp_path):
    """task_routing 解析为任务类型/标签 → 有序链；字符串写法等价单元素链，非法条目忽略。"""
    p = tmp_path / "c.yaml"
    _write_task_config(
        p,
        types={"code": ["m2", "m1"], "solo": "m1", "empty": [], "bad": 123},
        tags={"fast": ["m1"], "bad": None},
    )
    cm = ConfigurationManager(config_path=str(p))
    assert await cm.reload()

    assert cm.config.task_type_routes == {"code": ["m2", "m1"], "solo": ["m1"]}
    assert cm.config.task_tag_routes == {"fast": ["m1"]}


async def test_task_routing_unknown_model_rejected_and_old_config_kept(tmp_path, caplog):
    """引用未在 available_models 声明的模型 → 热更新失败并完整保留旧配置。"""
    p = tmp_path / "c.yaml"
    _write_task_config(p, types={"code": ["m1"]}, tags={"fast": ["m2"]})
    cm = ConfigurationManager(config_path=str(p))
    assert await cm.reload()
    v1 = cm.version

    _write_task_config(
        p,
        types={"code": ["m1", "ghost"]},
        tags={"fast": ["m2", "phantom"]},
    )
    with caplog.at_level("ERROR"):
        ok = await cm.reload()

    assert ok is False
    assert cm.version == v1
    assert cm.config.task_type_routes == {"code": ["m1"]}  # 旧配置保留
    assert cm.config.task_tag_routes == {"fast": ["m2"]}
    text = caplog.text
    assert "ghost" in text and "phantom" in text
    assert "types.code" in text and "tags.fast" in text


async def test_task_routing_unknown_model_blocks_first_load(tmp_path):
    """首次加载即引用未知模型 → 配置未加载（启动阶段据此拒绝启动）。"""
    p = tmp_path / "c.yaml"
    _write_task_config(p, tags={"fast": ["ghost"]})
    cm = ConfigurationManager(config_path=str(p))
    assert await cm.reload() is False
    assert cm.config.loaded is False


def _write_binding_config(path, *, budget_usd=1.0, budget_period=None):
    item = {"key": "k-bound", "user": "u1", "project": "p1", "budget_usd": budget_usd}
    if budget_period is not None:
        item["budget_period"] = budget_period
    path.write_text(
        yaml.safe_dump(
            {
                "providers": {
                    "p1": {"api_base_url": "http://p1/v1", "cost_per_million_tokens": 1.0},
                },
                "api_keys": [item],
                "available_models": [{"name": "m1", "provider": "p1"}],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )


async def test_key_binding_budget_period_parsed(tmp_path):
    """绑定 Key 的 budget_period 解析并归一化小写；缺省/None → all。"""
    p = tmp_path / "c.yaml"
    _write_binding_config(p, budget_period="Week")
    cm = ConfigurationManager(config_path=str(p))
    assert await cm.reload()
    binding = cm.get_key_binding("k-bound")
    assert binding is not None
    assert binding.budget_usd == 1.0
    assert binding.budget_period == "week"

    _write_binding_config(p, budget_period=None)
    assert await cm.reload()
    assert cm.get_key_binding("k-bound").budget_period == "all"


async def test_key_binding_invalid_budget_period_rejected_and_old_kept(tmp_path, caplog):
    """非法 budget_period → 热更新失败并完整保留旧配置。"""
    p = tmp_path / "c.yaml"
    _write_binding_config(p, budget_period="day")
    cm = ConfigurationManager(config_path=str(p))
    assert await cm.reload()
    v1 = cm.version

    _write_binding_config(p, budget_period="year")
    with caplog.at_level("ERROR"):
        ok = await cm.reload()

    assert ok is False
    assert cm.version == v1
    assert cm.get_key_binding("k-bound").budget_period == "day"
    assert "budget_period" in caplog.text


async def test_key_binding_invalid_budget_period_blocks_first_load(tmp_path):
    p = tmp_path / "c.yaml"
    _write_binding_config(p, budget_period="quarter")
    cm = ConfigurationManager(config_path=str(p))
    assert await cm.reload() is False
    assert cm.config.loaded is False


def test_pool_timeout_for_overrides_read_only():
    """provider 覆盖只作用于 read，connect/write/pool 仍用池级配置。"""
    pool = SharedHttpClientPool(
        max_connections=10, max_keepalive=3, connect_timeout=5.0, read_timeout=60.0
    )
    timeout = pool.timeout_for(1.5)
    assert timeout.read == 1.5
    assert timeout.connect == 5.0
    assert timeout.write == 5.0
    assert timeout.pool == 5.0


# ─────────────────────────────────────────────────────────────
# ★ 缺陷B 回归：连接池参数热更新——旧客户端关闭重建，新参数生效
# ─────────────────────────────────────────────────────────────
async def test_http_pool_update_params_rebuilds_clients():
    pool = SharedHttpClientPool(
        max_connections=10, max_keepalive=3, connect_timeout=1.0, read_timeout=2.0
    )
    await pool.initialize()
    try:
        c1 = await pool.get_client("http://a")
        assert pool._url_clients["http://a"] is c1

        # 热更新：参数刷新 + 旧客户端全部关闭重建（httpx 参数在创建时固化）
        await pool.update_params(50, 10, 3.0, 9.0)
        assert pool.max_connections == 50
        assert pool.max_keepalive == 10
        assert pool.connect_timeout == 3.0
        assert pool.read_timeout == 9.0
        assert pool._url_clients == {}  # 旧客户端已从池中移除

        # 重新获取：按新参数惰性重建（新实例 + 新 timeout 生效）
        c2 = await pool.get_client("http://a")
        assert c2 is not c1
        assert c2.timeout.connect == 3.0
        assert c2.timeout.read == 9.0
        # 未更新的 URL 也重建为同一新实例
        c3 = await pool.get_client("http://a")
        assert c3 is c2
    finally:
        await pool.close()
