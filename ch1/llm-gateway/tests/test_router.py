"""Router 单元测试（成本/延迟/thinking 评分 + 预算 + 熔断过滤）。"""

from __future__ import annotations

import pytest

from app.core.circuit_breaker import CircuitBreakerManager
from app.core.config_manager import ProviderConfig
from app.core.router import Candidate, Router
from app.errors import BudgetExhaustedError, ModelUnavailableError


def _providers() -> dict[str, ProviderConfig]:
    return {
        "cheap": ProviderConfig(
            name="cheap", api_base_url="http://x/v1", cost_per_million_tokens=1.0,
            thinking_capability=0.5, capacity=10, timeout=10.0,
            model_aliases={"cheap-a": "cheap-a"},
        ),
        "pricey": ProviderConfig(
            name="pricey", api_base_url="http://y/v1", cost_per_million_tokens=10.0,
            thinking_capability=0.9, capacity=10, timeout=10.0,
            model_aliases={"pricey-a": "pricey-a"},
        ),
    }


def _models() -> list:
    from app.core.config_manager import ModelEntry

    return [
        ModelEntry(name="cheap-a", provider="cheap", routing_weight=1.0),
        ModelEntry(name="pricey-a", provider="pricey", routing_weight=1.0),
    ]


async def test_scoring_cost_first():
    router = Router(CircuitBreakerManager())
    cands = router.build_candidates(_models(), _providers())
    ordered = router.score_candidates(cands, thinking_required=False)
    assert ordered[0].model_name == "cheap-a"  # 成本低优先
    assert ordered[0].score < ordered[1].score


async def test_scoring_thinking_boost():
    router = Router(CircuitBreakerManager())
    cands = router.build_candidates(_models(), _providers())
    ordered = router.score_candidates(cands, thinking_required=True)
    assert ordered[0].model_name == "pricey-a"  # thinking 权重提升解决能力


async def test_requested_model_only():
    router = Router(CircuitBreakerManager())
    cands = await router.route(
        None, _models(), _providers(), requested_model="pricey-a"
    )
    assert len(cands) == 1 and cands[0].model_name == "pricey-a"


async def test_unknown_model_raises():
    router = Router(CircuitBreakerManager())
    with pytest.raises(ModelUnavailableError):
        await router.route(None, _models(), _providers(), requested_model="nope")


async def test_budget_exhausted():
    router = Router(CircuitBreakerManager())
    with pytest.raises(BudgetExhaustedError):
        await router.route(
            None, _models(), _providers(), budget_usd=1e-10, spent_usd=0.0
        )


# ─────────────────────────────────────────────────────────────
# ★ 缺陷C 回归：预算按候选最大可能成本核算，而非仅 1 token 最小成本
# ─────────────────────────────────────────────────────────────
async def test_budget_filters_pricey_candidate_keeps_cheap():
    """预算覆盖便宜候选的预估最大成本(2048t)，但不够贵候选 → 只保留便宜候选。"""
    router = Router(CircuitBreakerManager())
    cands = await router.route(
        None, _models(), _providers(), budget_usd=0.003, spent_usd=0.0
    )
    # cheap est=2048/1e6*1.0=0.002048 ≤ 0.003；pricey est=2048/1e6*10=0.02048 > 0.003
    assert [c.model_name for c in cands] == ["cheap-a"]


async def test_budget_max_tokens_reduces_est_cost():
    """指定 max_tokens 后按实际预估上限核算：max_tokens=100 时预算 0.0005 仍够 cheap。"""
    router = Router(CircuitBreakerManager())
    cands = await router.route(
        None, _models(), _providers(), budget_usd=0.0005, spent_usd=0.0, max_tokens=100
    )
    # cheap est=100/1e6*1.0=0.0001 ≤ 0.0005；pricey est=100/1e6*10=0.001 > 0.0005
    assert [c.model_name for c in cands] == ["cheap-a"]


async def test_budget_spent_usd_filters_all_when_exhausted():
    """累计花费 spent_usd 计入核算：预算被历史花费占满后无候选可留 → BudgetExhaustedError。"""
    router = Router(CircuitBreakerManager())
    with pytest.raises(BudgetExhaustedError):
        await router.route(
            None, _models(), _providers(), budget_usd=0.003, spent_usd=0.0029
        )


async def test_circuit_filter(tmp_path):
    from app.storage.metrics_store import MetricsStore

    store = MetricsStore(str(tmp_path / "cb.db"))
    await store.initialize()
    circuit = CircuitBreakerManager(failure_threshold=2, recovery_timeout=30.0, half_open_max_calls=2)
    try:
        # 打满 cheap 的熔断
        await circuit.record_failure(store, "cheap")
        await circuit.record_failure(store, "cheap")

        router = Router(circuit)
        cands = await router.route(store, _models(), _providers())
        assert all(c.provider != "cheap" for c in cands)
        assert cands[0].provider == "pricey"
    finally:
        await store.close()


# ─────────────────────────────────────────────────────────────
# ★ M7 回归：候选池为空时必须报"无可用模型"(503)，而非"预算超支"(402)
# ─────────────────────────────────────────────────────────────
async def test_all_circuits_open_with_budget_raises_model_unavailable(tmp_path):
    """全熔断 + 带 budget → ModelUnavailableError；预算块不得先于可用性检查拦截。"""
    from app.storage.metrics_store import MetricsStore

    store = MetricsStore(str(tmp_path / "cb_budget.db"))
    await store.initialize()
    circuit = CircuitBreakerManager(
        failure_threshold=2, recovery_timeout=30.0, half_open_max_calls=2
    )
    try:
        for name in ("cheap", "pricey"):
            await circuit.record_failure(store, name)
            await circuit.record_failure(store, name)

        router = Router(circuit)
        with pytest.raises(ModelUnavailableError):
            await router.route(store, _models(), _providers(), budget_usd=1e-10)
    finally:
        await store.close()


async def test_empty_model_list_with_budget_raises_model_unavailable():
    """模型列表为空 + 带 budget → ModelUnavailableError（而非 BudgetExhaustedError）。"""
    router = Router(CircuitBreakerManager())
    with pytest.raises(ModelUnavailableError):
        await router.route(None, [], _providers(), budget_usd=1e-10)


# ─────────────────────────────────────────────────────────────
# ★ 无 Key provider 过滤：api_key_env 已配置但环境变量缺失 = 静态不可用
# ─────────────────────────────────────────────────────────────
async def _providers_with_keyless():
    from app.core.config_manager import ModelEntry  # noqa: F401

    providers = _providers()
    providers["keyless"] = ProviderConfig(
        name="keyless", api_base_url="http://z/v1", api_key_env="GATEWAY_UNSET_KEY_XYZ",
        cost_per_million_tokens=0.5, thinking_capability=0.5, capacity=10, timeout=10.0,
        model_aliases={"keyless-a": "keyless-a"},
    )
    models = _models() + [ModelEntry(name="keyless-a", provider="keyless", routing_weight=1.0)]
    return providers, models


async def test_candidate_filtered_when_api_key_missing():
    """无 Key 的 provider 不应出现在候选链（避免非法空 Bearer 头/无效重试/误开熔断）。"""
    router = Router(CircuitBreakerManager())
    providers, models = await _providers_with_keyless()
    cands = await router.route(None, models, providers)
    assert cands  # keyless 被剔除，其余候选保留
    assert all(c.provider != "keyless" for c in cands)


async def test_all_candidates_missing_key_raises():
    """全部候选都缺 Key → ModelUnavailableError（无可用候选）。"""
    router = Router(CircuitBreakerManager())
    providers, _ = await _providers_with_keyless()
    # 把现有候选也改成缺 Key
    for p in providers.values():
        if p.name != "keyless":
            p.api_key_env = "GATEWAY_UNSET_KEY_XYZ"
    with pytest.raises(ModelUnavailableError):
        await router.route(None, _models(), providers)


# ─────────────────────────────────────────────────────────────
# ★ 按任务类型 / 任务标签选择候选链
# ─────────────────────────────────────────────────────────────
_TASK_TYPES = {
    "code": ["pricey-a", "cheap-a"],
    "only_cheap": ["cheap-a"],
    "missing": ["no-such-model", "cheap-a"],
    "all_missing": ["no-such-model"],
}
_TASK_TAGS = {
    "premium": ["pricey-a"],
    "budget": ["cheap-a", "pricey-a"],
}


async def test_task_type_selects_chain_in_order():
    """task_type 命中后只保留链内候选，并保持链内声明顺序（贵模型在前也优先）。"""
    router = Router(CircuitBreakerManager())
    cands = await router.route(
        None, _models(), _providers(),
        task_type="code", task_type_routes=_TASK_TYPES,
    )
    assert [c.model_name for c in cands] == ["pricey-a", "cheap-a"]


async def test_task_type_limits_candidates_to_chain():
    """链只列出一个模型时，链外模型不会进入候选。"""
    router = Router(CircuitBreakerManager())
    cands = await router.route(
        None, _models(), _providers(),
        task_type="only_cheap", task_type_routes=_TASK_TYPES,
    )
    assert [c.model_name for c in cands] == ["cheap-a"]


async def test_task_tag_selects_chain():
    router = Router(CircuitBreakerManager())
    cands = await router.route(
        None, _models(), _providers(),
        task_tags=["premium"], task_tag_routes=_TASK_TAGS,
    )
    assert [c.model_name for c in cands] == ["pricey-a"]


async def test_task_type_and_tags_merge_dedupe():
    """task_type 链在前，task_tags 依次追加并去重。"""
    router = Router(CircuitBreakerManager())
    cands = await router.route(
        None, _models(), _providers(),
        task_type="code", task_tags=["budget", "premium"],
        task_type_routes=_TASK_TYPES, task_tag_routes=_TASK_TAGS,
    )
    # code: [pricey-a, cheap-a] + budget: [cheap-a, pricey-a] + premium: [pricey-a]
    assert [c.model_name for c in cands] == ["pricey-a", "cheap-a"]


async def test_unknown_task_falls_back_to_default_scoring():
    """未配置的 task_type / tag 不报错，回退默认评分路由（成本优先）。"""
    router = Router(CircuitBreakerManager())
    cands = await router.route(
        None, _models(), _providers(),
        task_type="nope", task_type_routes=_TASK_TYPES,
    )
    assert [c.model_name for c in cands] == ["cheap-a", "pricey-a"]

    cands2 = await router.route(
        None, _models(), _providers(),
        task_tags=["unknown-tag"], task_tag_routes=_TASK_TAGS,
    )
    assert [c.model_name for c in cands2] == ["cheap-a", "pricey-a"]


async def test_task_chain_skips_unknown_models():
    """链内未配置的模型名被跳过；仍有可用模型时按链继续。"""
    router = Router(CircuitBreakerManager())
    cands = await router.route(
        None, _models(), _providers(),
        task_type="missing", task_type_routes=_TASK_TYPES,
    )
    assert [c.model_name for c in cands] == ["cheap-a"]


async def test_task_chain_all_unknown_falls_back():
    """链内模型全不存在 → 回退默认评分路由，而非 503。"""
    router = Router(CircuitBreakerManager())
    cands = await router.route(
        None, _models(), _providers(),
        task_type="all_missing", task_type_routes=_TASK_TYPES,
    )
    assert [c.model_name for c in cands] == ["cheap-a", "pricey-a"]


async def test_requested_model_wins_over_task_route():
    """显式 model 优先于 task_type/task_tags。"""
    router = Router(CircuitBreakerManager())
    cands = await router.route(
        None, _models(), _providers(),
        requested_model="cheap-a", task_type="code", task_type_routes=_TASK_TYPES,
    )
    assert [c.model_name for c in cands] == ["cheap-a"]


async def test_task_chain_composes_with_budget_filter():
    """任务链顺序保留，同时仍受预算等硬约束过滤（贵候选被剔除后保留链内便宜候选）。"""
    router = Router(CircuitBreakerManager())
    cands = await router.route(
        None, _models(), _providers(),
        task_type="code", task_type_routes=_TASK_TYPES,
        budget_usd=0.003, spent_usd=0.0,
    )
    assert [c.model_name for c in cands] == ["cheap-a"]
