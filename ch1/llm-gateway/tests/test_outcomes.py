"""上线运营结果指标 outcomes 测试（只读聚合；不改表/不改既有接口）。"""

from __future__ import annotations

import json
import time
from types import SimpleNamespace

import pytest

from app.storage.metrics_store import MetricsStore
from cli.gateway_cli import (
    _build_snapshot,
    _compare_outcomes,
    _load_baseline,
    _outcomes,
    _pct_reduction,
    build_parser,
)

from .test_api import _headers


async def _seed(store: MetricsStore) -> None:
    await store.record_usage(
        billing_id="o1", trace_id="ot1", provider="p1", model="m1",
        prompt_tokens=10, completion_tokens=5, latency_ms=100.0,
        ttft_ms=50.0, cost_usd=0.01, stream=True, fallback_used=False,
    )
    await store.record_usage(
        billing_id="o2", trace_id="ot2", provider="p1", model="m1",
        prompt_tokens=20, completion_tokens=10, latency_ms=300.0,
        ttft_ms=150.0, cost_usd=0.02, stream=False, fallback_used=True,
    )
    await store.record_usage(
        billing_id="o3", trace_id="ot3", provider="p2", model="m2",
        prompt_tokens=5, completion_tokens=5, latency_ms=200.0,
        ttft_ms=100.0, cost_usd=0.0, stream=True, estimated=True,
    )
    await store.record_error("ot1", "p1", "upstream_error", "boom", model="m1")
    await store.record_error("ot2", "p1", "upstream_timeout", "slow", model="m1")
    await store.record_error("ot3", "p2", "upstream_error", "boom", model="m2")
    await store.record_error("ot4", "p3", "upstream_error", "boom", model="m3")


async def test_query_outcomes_aggregates(tmp_path):
    store = MetricsStore(str(tmp_path / "outcomes.db"))
    await store.initialize()
    try:
        await _seed(store)
        r = await store.query_outcomes(days=30)

        assert r["period"] == {
            "days": 30,
            "requests": 3,
            "errors": 4,
            "total_requests": 7,
            "error_rate": round(4 / 7, 6),
        }
        assert r["traffic"]["avg_qps"] == pytest.approx(3 / (30 * 86400), abs=1e-9)
        daily = r["traffic"]["daily_requests"]
        assert sum(d["requests"] for d in daily) == 3
        assert sum(d["errors"] for d in daily) == 4
        assert sum(d["total_requests"] for d in daily) == 7
        assert sum(d["fallback_requests"] for d in daily) == 1
        assert sum(d["cost_usd"] for d in daily) == pytest.approx(0.03)

        assert r["fallback"] == {
            "fallback_requests": 1,
            "fallback_rate": round(1 / 3, 6),
        }
        latency = r["latency"]
        assert latency["avg_latency_ms"] == 200.0
        assert latency["p50_latency_ms"] == 200.0
        assert latency["p95_latency_ms"] == 300.0
        assert latency["p99_latency_ms"] == 300.0
        # TTFT 仅统计 stream=1 样本：[50, 100]
        assert latency["avg_ttft_ms"] == 75.0
        assert latency["p95_ttft_ms"] == 100.0

        assert r["cost"]["total_cost_usd"] == pytest.approx(0.03)
        assert r["cost"]["avg_cost_per_request_usd"] == pytest.approx(0.01)

        by_key = {(b["provider"], b["model"]): b for b in r["breakdown"]}
        p1 = by_key[("p1", "m1")]
        assert p1["requests"] == 2
        assert p1["errors"] == 2
        assert p1["total_requests"] == 4
        assert p1["error_rate"] == 0.5
        assert p1["fallback_requests"] == 1
        assert p1["fallback_rate"] == 0.5
        assert p1["avg_latency_ms"] == 200.0
        assert p1["cost_usd"] == pytest.approx(0.03)
        assert p1["avg_cost_per_request_usd"] == pytest.approx(0.015)

        p3 = by_key[("p3", "m3")]
        assert p3["requests"] == 0
        assert p3["errors"] == 1
        assert p3["total_requests"] == 1
        assert p3["error_rate"] == 1.0

        # provider/model 过滤同时作用于 period/traffic/fallback/latency/cost/breakdown
        filtered = await store.query_outcomes(days=30, provider="p1", model="m1")
        assert filtered["period"]["requests"] == 2
        assert filtered["period"]["errors"] == 2
        assert filtered["period"]["total_requests"] == 4
        assert filtered["fallback"]["fallback_requests"] == 1
        assert filtered["latency"]["p95_latency_ms"] == 300.0
        assert [b["provider"] for b in filtered["breakdown"]] == ["p1"]
    finally:
        await store.close()


async def test_query_outcomes_empty_and_window(tmp_path):
    store = MetricsStore(str(tmp_path / "outcomes_window.db"))
    await store.initialize()
    try:
        empty = await store.query_outcomes(days=30)
        assert empty["period"]["requests"] == 0
        assert empty["period"]["errors"] == 0
        assert empty["period"]["error_rate"] == 0.0
        assert empty["latency"]["avg_latency_ms"] == 0.0
        assert empty["latency"]["p95_latency_ms"] is None
        assert empty["latency"]["p95_ttft_ms"] is None
        assert empty["cost"]["avg_cost_per_request_usd"] == 0.0
        assert empty["traffic"]["daily_requests"] == []
        assert empty["breakdown"] == []

        with pytest.raises(ValueError):
            await store.query_outcomes(days=0)
        with pytest.raises(ValueError):
            await store.query_outcomes(days=366)

        await store.record_usage(
            billing_id="recent", trace_id="tr", provider="p1", model="m1",
            prompt_tokens=1, completion_tokens=1, latency_ms=100.0, cost_usd=0.01,
        )
        await store.record_usage(
            billing_id="old", trace_id="to", provider="p1", model="m1",
            prompt_tokens=1, completion_tokens=1, latency_ms=900.0, cost_usd=0.02,
        )
        db = store._require_db()  # noqa: SLF001
        await db.execute(
            "UPDATE usage_metrics SET created_at = ? WHERE billing_id = 'old'",
            (time.time() - 10 * 86400,),
        )
        await db.commit()

        recent = await store.query_outcomes(days=1)
        assert recent["period"]["requests"] == 1
        assert recent["cost"]["total_cost_usd"] == pytest.approx(0.01)
        assert recent["latency"]["p95_latency_ms"] == 100.0

        both = await store.query_outcomes(days=30)
        assert both["period"]["requests"] == 2
        assert both["cost"]["total_cost_usd"] == pytest.approx(0.03)
    finally:
        await store.close()


async def test_admin_outcomes_endpoint(gateway):
    ctx = gateway["ctx"]
    await _seed(ctx.store)

    r = await gateway["client"].get(
        "/v1/admin/outcomes?days=30", headers=_headers()
    )
    assert r.status_code == 200
    data = r.json()
    assert data["period"]["requests"] == 3
    assert data["period"]["errors"] == 4
    assert data["period"]["total_requests"] == 7
    assert data["latency"]["p95_latency_ms"] == 300.0
    assert data["fallback"]["fallback_requests"] == 1
    assert data["cost"]["avg_cost_per_request_usd"] == pytest.approx(0.01)

    r_filtered = await gateway["client"].get(
        "/v1/admin/outcomes?days=30&provider=p1&model=m1", headers=_headers()
    )
    assert r_filtered.status_code == 200
    assert r_filtered.json()["period"]["requests"] == 2

    r_invalid = await gateway["client"].get(
        "/v1/admin/outcomes?days=0", headers=_headers()
    )
    assert r_invalid.status_code == 400
    assert r_invalid.json()["error"]["code"] == "invalid_request"

    r_unauth = await gateway["client"].get("/v1/admin/outcomes")
    assert r_unauth.status_code == 401


def test_cli_outcomes_parser():
    parser = build_parser()
    a = parser.parse_args([
        "outcomes", "--days", "30", "--provider", "p1", "--model", "m1", "--json",
    ])
    assert (a.days, a.provider, a.model, a.as_json) == (30, "p1", "m1", True)


async def test_cli_outcomes_json_text_and_validation(tmp_path, capsys):
    db_path = tmp_path / "cli-outcomes.db"
    store = MetricsStore(str(db_path))
    await store.initialize()
    await _seed(store)
    await store.close()

    await _outcomes(SimpleNamespace(
        db=str(db_path), days=30, provider=None, model=None, as_json=True
    ))
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["period"]["requests"] == 3
    assert parsed["latency"]["p95_latency_ms"] == 300.0

    await _outcomes(SimpleNamespace(
        db=str(db_path), days=30, provider=None, model=None, as_json=False
    ))
    out = capsys.readouterr().out
    assert "p95_latency_ms" in out
    assert "fallback_requests" in out
    assert "daily_requests:" in out
    assert "breakdown:" in out

    await _outcomes(SimpleNamespace(
        db=str(db_path), days=0, provider=None, model=None, as_json=False
    ))
    err = capsys.readouterr().err
    assert "days must be between 1 and 365" in err


# ─────────────────────────────────────────────────────────────
# 成本基线对比（--snapshot / --compare，A% 降本）
# ─────────────────────────────────────────────────────────────
def test_pct_reduction_edges():
    assert _pct_reduction(0.015, 0.005) == 66.67
    assert _pct_reduction(0.005, 0.015) == -200.0
    assert _pct_reduction(0, 0.005) is None
    assert _pct_reduction(None, 0.005) is None
    assert _pct_reduction(0.005, None) is None


def test_outcomes_snapshot_compare_parser_and_mutual_exclusion():
    parser = build_parser()
    snap_args = parser.parse_args([
        "outcomes", "--days", "30", "--snapshot", "baseline.json",
    ])
    assert snap_args.snapshot == "baseline.json"
    assert snap_args.compare is None

    cmp_args = parser.parse_args(["outcomes", "--compare", "baseline.json"])
    assert cmp_args.compare == "baseline.json"
    assert cmp_args.snapshot is None

    with pytest.raises(SystemExit):
        parser.parse_args([
            "outcomes", "--snapshot", "a.json", "--compare", "b.json",
        ])


async def test_cli_outcomes_snapshot_and_compare(tmp_path, capsys):
    base_db = tmp_path / "base.db"
    store = MetricsStore(str(base_db))
    await store.initialize()
    await store.record_usage(
        billing_id="b1", trace_id="b1", provider="p1", model="m1",
        prompt_tokens=1, completion_tokens=1, latency_ms=300.0,
        cost_usd=0.015, fallback_used=True,
    )
    await store.close()

    snap_path = tmp_path / "baseline.json"
    await _outcomes(SimpleNamespace(
        db=str(base_db), days=30, provider=None, model=None,
        as_json=False, snapshot=str(snap_path), compare=None,
    ))
    out = capsys.readouterr().out
    assert "snapshot saved:" in out
    raw_snapshot = snap_path.read_text(encoding="utf-8")
    snapshot = json.loads(raw_snapshot)
    assert snapshot["schema_version"] == 1
    assert snapshot["days"] == 30
    assert snapshot["outcomes"]["cost"]["avg_cost_per_request_usd"] == pytest.approx(0.015)
    # 快照仅聚合指标：不含原文/密钥
    assert "api_key" not in raw_snapshot.lower()
    assert "messages" not in raw_snapshot
    assert "content" not in raw_snapshot

    cur_db = tmp_path / "cur.db"
    store = MetricsStore(str(cur_db))
    await store.initialize()
    await store.record_usage(
        billing_id="c1", trace_id="c1", provider="p1", model="m1",
        prompt_tokens=1, completion_tokens=1, latency_ms=200.0,
        cost_usd=0.005,
    )
    await store.close()

    await _outcomes(SimpleNamespace(
        db=str(cur_db), days=30, provider=None, model=None,
        as_json=True, snapshot=None, compare=str(snap_path),
    ))
    comp = json.loads(capsys.readouterr().out)
    assert comp["cost_reduction_pct"] == 66.67
    assert comp["latency_reduction_pct"] == pytest.approx(33.33)
    assert comp["baseline"]["avg_cost_per_request_usd"] == pytest.approx(0.015)
    assert comp["current"]["avg_cost_per_request_usd"] == pytest.approx(0.005)
    assert comp["delta"]["avg_cost_per_request_usd"] == pytest.approx(-0.01)
    assert comp["delta"]["requests"] == 0
    assert comp["delta"]["fallback_requests"] == -1
    row = next(
        item for item in comp["breakdown"]
        if (item["provider"], item["model"]) == ("p1", "m1")
    )
    assert row["baseline_avg_cost_per_request_usd"] == pytest.approx(0.015)
    assert row["current_avg_cost_per_request_usd"] == pytest.approx(0.005)
    assert row["cost_reduction_pct"] == 66.67

    # 人类可读对比输出
    await _outcomes(SimpleNamespace(
        db=str(cur_db), days=30, provider=None, model=None,
        as_json=False, snapshot=None, compare=str(snap_path),
    ))
    out = capsys.readouterr().out
    assert "cost_reduction_pct" in out
    assert "66.67%" in out
    assert "breakdown:" in out


async def test_cli_outcomes_compare_invalid_baseline(tmp_path, capsys):
    db_path = tmp_path / "invalid-compare.db"
    store = MetricsStore(str(db_path))
    await store.initialize()
    await store.close()

    bad_path = tmp_path / "bad-baseline.json"
    bad_path.write_text('{"foo": 1}', encoding="utf-8")
    await _outcomes(SimpleNamespace(
        db=str(db_path), days=30, provider=None, model=None,
        as_json=False, snapshot=None, compare=str(bad_path),
    ))
    err = capsys.readouterr().err
    assert "invalid baseline snapshot" in err

    await _outcomes(SimpleNamespace(
        db=str(db_path), days=30, provider=None, model=None,
        as_json=False, snapshot=None, compare=str(tmp_path / "missing.json"),
    ))
    err = capsys.readouterr().err
    assert "cannot read baseline snapshot" in err


def test_snapshot_loader_accepts_raw_outcomes_and_build_snapshot(tmp_path):
    raw = {
        "period": {"days": 7, "requests": 1, "errors": 0, "total_requests": 1, "error_rate": 0.0},
        "fallback": {"fallback_requests": 0, "fallback_rate": 0.0},
        "latency": {"avg_latency_ms": 100.0, "p95_latency_ms": 100.0, "p95_ttft_ms": None},
        "cost": {"total_cost_usd": 0.01, "avg_cost_per_request_usd": 0.01},
        "traffic": {"avg_qps": 0.0, "daily_requests": []},
        "breakdown": [],
    }
    snapshot = _build_snapshot(raw, days=7, provider=None, model="m1")
    assert snapshot["schema_version"] == 1
    assert snapshot["outcomes"] is raw

    # 直接传入 query_outcomes 原始结果亦可被基线加载器兼容
    raw_path = tmp_path / "raw-outcomes.json"
    raw_path.write_text(json.dumps(raw), encoding="utf-8")
    loaded = _load_baseline(str(raw_path))
    assert loaded["days"] is None
    assert loaded["outcomes"] == raw
