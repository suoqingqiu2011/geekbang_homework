"""
gateway-cli — SQLite 指标/追踪/模板查询工具（SPEC §13 / M5）。

用法示例：
    python -m cli.gateway_cli summary
    python -m cli.gateway_cli summary --group-by provider_model --days 30
    python -m cli.gateway_cli traces --limit 10 --status error --provider deepseek --model deepseek-chat
    python -m cli.gateway_cli daily --days 7 --provider deepseek --model deepseek-chat
    python -m cli.gateway_cli outcomes --days 30
    python -m cli.gateway_cli outcomes --days 30 --json
    python -m cli.gateway_cli outcomes --days 30 --snapshot baseline.json
    python -m cli.gateway_cli outcomes --days 30 --compare baseline.json
    python -m cli.gateway_cli circuit
    python -m cli.gateway_cli templates upsert --id demo --name Demo --content "你是助手，请回答：{{ question }}"
    python -m cli.gateway_cli templates list
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# 允许从项目根目录直接运行
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.storage.metrics_store import MetricsStore  # noqa: E402


def _store(args) -> MetricsStore:
    db_path = args.db or os.environ.get("GATEWAY_DB_PATH", "data/metrics.db")
    return MetricsStore(db_path)


async def _summary(args) -> None:
    store = _store(args)
    await store.initialize()
    try:
        result = await store.query_summary(
            group_by=getattr(args, "group_by", None),
            days=getattr(args, "days", 0),
        )
        if result.get("group_by") is None:
            print(f"days               {result.get('days') or 0}")
            print(f"requests           {result.get('requests') or 0}")
            print(f"total_requests     {result.get('total_requests') or 0}")
            print(f"errors             {result.get('errors') or 0}")
            print(f"error_rate         {result.get('error_rate') or 0.0:.4f}")
            print(f"prompt_tokens      {result.get('prompt_tokens') or 0}")
            print(f"completion_tokens  {result.get('completion_tokens') or 0}")
            print(f"total_tokens       {result.get('total_tokens') or 0}")
            print(f"total_cost         ${result.get('total_cost') or 0.0:.4f}")
            print(f"avg_latency_ms     {result.get('avg_latency_ms') or 0.0:.1f}")
            print(f"avg_ttft_ms        {result.get('avg_ttft_ms') or 0.0:.1f}")
            print(f"providers          {result.get('providers') or 0}")
            return

        print(f"group_by={result['group_by']} days={result['days']}")
        print(
            f"{'provider':<14} {'model':<20} {'req':>6} {'prompt':>10} "
            f"{'completion':>10} {'tokens':>10} {'cost':>10} {'errors':>7} {'avg_ms':>10}"
        )
        for item in result["items"]:
            print(
                f"{item.get('provider', '-'):<14} {item.get('model', '-'):<20} "
                f"{item['requests']:>6} {item['prompt_tokens']:>10} "
                f"{item['completion_tokens']:>10} {item['total_tokens']:>10} "
                f"${item['cost_usd']:>9.4f} {item['errors']:>7} "
                f"{item['avg_latency_ms']:>10.1f}"
            )
        totals = result["totals"]
        print(
            f"totals: requests={totals.get('requests') or 0} "
            f"total_requests={totals.get('total_requests') or 0} "
            f"tokens={totals.get('total_tokens') or 0} "
            f"cost=${totals.get('total_cost') or 0.0:.4f} "
            f"errors={totals.get('errors') or 0} "
            f"error_rate={totals.get('error_rate') or 0.0:.4f}"
        )
    finally:
        await store.close()


async def _traces(args) -> None:
    store = _store(args)
    await store.initialize()
    try:
        rows = await store.query_recent_traces(
            limit=args.limit,
            status=args.status,
            provider=getattr(args, "provider", None),
            model=getattr(args, "model", None),
            days=getattr(args, "days", 0),
        )
        for r in rows:
            print(json.dumps(r, ensure_ascii=False, default=str))
    finally:
        await store.close()


async def _daily(args) -> None:
    store = _store(args)
    await store.initialize()
    try:
        rows = await store.query_daily_aggregates(
            days=args.days,
            provider=args.provider,
            model=getattr(args, "model", None),
        )
        if not rows:
            print("(no data)")
        for r in rows:
            print(
                f"{r['day']}  {r['provider']:<12} {r['model']:<20} "
                f"req={r['requests']:<6} err={r['errors']:<4} "
                f"prompt={r['prompt_tokens']:<8} completion={r['completion_tokens']:<8} "
                f"tokens={r['total_tokens']:<10} cost=${r['cost_usd']:.4f} "
                f"avg_latency={r['total_latency_ms'] / max(r['requests'], 1):.1f}ms"
            )
    finally:
        await store.close()


def _fmt_optional_ms(value: Any) -> str:
    return "-" if value is None else f"{float(value):.1f}"


_OUTCOME_METRIC_FIELDS = (
    "requests",
    "errors",
    "total_requests",
    "error_rate",
    "fallback_requests",
    "fallback_rate",
    "avg_latency_ms",
    "p95_latency_ms",
    "p95_ttft_ms",
    "total_cost_usd",
    "avg_cost_per_request_usd",
)
_OUTCOME_DELTA_DIGITS = {
    "error_rate": 6,
    "fallback_rate": 6,
    "avg_latency_ms": 3,
    "p95_latency_ms": 3,
    "p95_ttft_ms": 3,
    "total_cost_usd": 8,
    "avg_cost_per_request_usd": 8,
}
_OUTCOME_DISPLAY_DIGITS = {
    "error_rate": 4,
    "fallback_rate": 4,
    "avg_latency_ms": 1,
    "p95_latency_ms": 1,
    "p95_ttft_ms": 1,
    "total_cost_usd": 8,
    "avg_cost_per_request_usd": 8,
}


def _outcome_metrics(outcomes: dict[str, Any]) -> dict[str, Any]:
    period = outcomes.get("period") or {}
    fallback = outcomes.get("fallback") or {}
    latency = outcomes.get("latency") or {}
    cost = outcomes.get("cost") or {}
    return {
        "requests": period.get("requests", 0),
        "errors": period.get("errors", 0),
        "total_requests": period.get("total_requests", 0),
        "error_rate": period.get("error_rate", 0.0),
        "fallback_requests": fallback.get("fallback_requests", 0),
        "fallback_rate": fallback.get("fallback_rate", 0.0),
        "avg_latency_ms": latency.get("avg_latency_ms", 0.0),
        "p95_latency_ms": latency.get("p95_latency_ms"),
        "p95_ttft_ms": latency.get("p95_ttft_ms"),
        "total_cost_usd": cost.get("total_cost_usd", 0.0),
        "avg_cost_per_request_usd": cost.get("avg_cost_per_request_usd", 0.0),
    }


def _pct_reduction(baseline: Optional[float], current: Optional[float]) -> Optional[float]:
    """成本/延迟下降百分比：(baseline - current) / baseline * 100。"""
    if baseline is None or current is None or baseline == 0:
        return None
    return round((baseline - current) / baseline * 100.0, 2)


def _build_snapshot(
    outcomes: dict[str, Any],
    *,
    days: int,
    provider: Optional[str],
    model: Optional[str],
) -> dict[str, Any]:
    """构建基线快照（仅聚合指标与查询元数据，不含 Key/原文）。"""
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "days": days,
        "provider": provider,
        "model": model,
        "outcomes": outcomes,
    }


def _load_baseline(path_str: str) -> dict[str, Any]:
    path = Path(path_str)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read baseline snapshot '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("invalid baseline snapshot: expected JSON object")
    outcomes = data.get("outcomes")
    if outcomes is None and {"period", "cost", "latency"} <= set(data):
        # 兼容直接传入 query_outcomes 原始结果的情况
        outcomes = data
    if not isinstance(outcomes, dict) or not {"period", "cost", "latency"} <= set(outcomes):
        raise ValueError("invalid baseline snapshot: missing outcomes metrics")
    return {
        "schema_version": data.get("schema_version"),
        "generated_at": data.get("generated_at"),
        "days": data.get("days"),
        "provider": data.get("provider"),
        "model": data.get("model"),
        "outcomes": outcomes,
    }


def _compare_outcomes(
    current: dict[str, Any],
    baseline: dict[str, Any],
    compare_path: str,
    *,
    provider: Optional[str] = None,
    model: Optional[str] = None,
) -> dict[str, Any]:
    """对比当前结果指标与基线快照，输出 A% 降本与指标差异。"""
    base_outcomes = baseline["outcomes"]
    base_metrics = _outcome_metrics(base_outcomes)
    cur_metrics = _outcome_metrics(current)

    delta: dict[str, Any] = {}
    for field in _OUTCOME_METRIC_FIELDS:
        base_value = base_metrics[field]
        cur_value = cur_metrics[field]
        if base_value is None or cur_value is None:
            delta[field] = None
        else:
            digits = _OUTCOME_DELTA_DIGITS.get(field)
            delta[field] = (
                round(cur_value - base_value, digits)
                if digits is not None
                else cur_value - base_value
            )

    base_map = {
        (str(item.get("provider", "")), str(item.get("model", ""))): item
        for item in (base_outcomes.get("breakdown") or [])
    }
    cur_map = {
        (str(item.get("provider", "")), str(item.get("model", ""))): item
        for item in (current.get("breakdown") or [])
    }
    breakdown: list[dict[str, Any]] = []
    for key in sorted(set(base_map) | set(cur_map)):
        base_row = base_map.get(key) or {}
        cur_row = cur_map.get(key) or {}
        base_avg = base_row.get("avg_cost_per_request_usd")
        cur_avg = cur_row.get("avg_cost_per_request_usd")
        base_cost = float(base_row.get("cost_usd", 0.0) or 0.0)
        cur_cost = float(cur_row.get("cost_usd", 0.0) or 0.0)
        breakdown.append({
            "provider": key[0],
            "model": key[1],
            "baseline_requests": int(base_row.get("requests", 0) or 0),
            "current_requests": int(cur_row.get("requests", 0) or 0),
            "baseline_cost_usd": round(base_cost, 8),
            "current_cost_usd": round(cur_cost, 8),
            "delta_cost_usd": round(cur_cost - base_cost, 8),
            "baseline_avg_cost_per_request_usd": base_avg,
            "current_avg_cost_per_request_usd": cur_avg,
            "cost_reduction_pct": _pct_reduction(base_avg, cur_avg),
        })
    breakdown.sort(
        key=lambda item: (
            abs(item["baseline_cost_usd"]) + abs(item["current_cost_usd"]),
            abs(item["delta_cost_usd"]),
        ),
        reverse=True,
    )

    base_period = base_outcomes.get("period") or {}
    cur_period = current.get("period") or {}
    return {
        "baseline": {
            "path": compare_path,
            "generated_at": baseline.get("generated_at"),
            "days": base_period.get("days", baseline.get("days")),
            "provider": baseline.get("provider"),
            "model": baseline.get("model"),
            **base_metrics,
        },
        "current": {
            "days": cur_period.get("days"),
            "provider": provider,
            "model": model,
            **cur_metrics,
        },
        "delta": delta,
        "cost_reduction_pct": _pct_reduction(
            base_metrics["avg_cost_per_request_usd"],
            cur_metrics["avg_cost_per_request_usd"],
        ),
        "latency_reduction_pct": _pct_reduction(
            base_metrics["p95_latency_ms"],
            cur_metrics["p95_latency_ms"],
        ),
        "breakdown": breakdown,
    }


def _fmt_outcome_value(field: str, value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    digits = _OUTCOME_DISPLAY_DIGITS.get(field)
    return f"{float(value):.{digits}f}" if digits is not None else str(value)


def _print_comparison(comparison: dict[str, Any]) -> None:
    base = comparison["baseline"]
    current = comparison["current"]
    delta = comparison["delta"]
    print(
        f"baseline: path={base['path']} generated_at={base.get('generated_at')} "
        f"days={base.get('days')} provider={base.get('provider')} model={base.get('model')}"
    )
    print(
        f"current : days={current.get('days')} provider={current.get('provider')} "
        f"model={current.get('model')}"
    )
    reduction = comparison["cost_reduction_pct"]
    latency_reduction = comparison["latency_reduction_pct"]
    print(f"cost_reduction_pct    {'-' if reduction is None else f'{reduction:.2f}%'}")
    print(
        "latency_reduction_pct "
        f"{'-' if latency_reduction is None else f'{latency_reduction:.2f}%'}"
    )
    print(f"{'metric':<28} {'baseline':>14} {'current':>14} {'delta':>14}")
    for field in _OUTCOME_METRIC_FIELDS:
        print(
            f"{field:<28} "
            f"{_fmt_outcome_value(field, base.get(field)):>14} "
            f"{_fmt_outcome_value(field, current.get(field)):>14} "
            f"{_fmt_outcome_value(field, delta.get(field)):>14}"
        )
    breakdown = comparison["breakdown"]
    print("breakdown:")
    if not breakdown:
        print("  (no data)")
        return
    print(
        f"  {'provider':<12} {'model':<20} {'b_req':>5} {'c_req':>5} "
        f"{'b_cost':>12} {'c_cost':>12} {'b_avg':>12} {'c_avg':>12} {'reduction':>10}"
    )
    for row in breakdown:
        reduction_text = (
            "-" if row["cost_reduction_pct"] is None
            else f"{row['cost_reduction_pct']:.2f}%"
        )
        print(
            f"  {row['provider']:<12} {row['model']:<20} "
            f"{row['baseline_requests']:>5} {row['current_requests']:>5} "
            f"${row['baseline_cost_usd']:>11.8f} ${row['current_cost_usd']:>11.8f} "
            f"${row['baseline_avg_cost_per_request_usd'] or 0.0:>11.8f} "
            f"${row['current_avg_cost_per_request_usd'] or 0.0:>11.8f} "
            f"{reduction_text:>10}"
        )


async def _outcomes(args) -> None:
    store = _store(args)
    await store.initialize()
    try:
        as_json = getattr(args, "as_json", False)
        snapshot_path = getattr(args, "snapshot", None)
        compare_path = getattr(args, "compare", None)
        try:
            result = await store.query_outcomes(
                days=args.days,
                provider=getattr(args, "provider", None),
                model=getattr(args, "model", None),
            )
            if snapshot_path:
                snapshot = _build_snapshot(
                    result,
                    days=args.days,
                    provider=getattr(args, "provider", None),
                    model=getattr(args, "model", None),
                )
                snap_file = Path(snapshot_path)
                snap_file.parent.mkdir(parents=True, exist_ok=True)
                snap_file.write_text(
                    json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
            comparison = None
            if compare_path:
                baseline = _load_baseline(compare_path)
                comparison = _compare_outcomes(
                    result,
                    baseline,
                    compare_path,
                    provider=getattr(args, "provider", None),
                    model=getattr(args, "model", None),
                )
        except (ValueError, OSError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return
        if comparison is not None:
            if as_json:
                print(json.dumps(comparison, ensure_ascii=False, indent=2))
            else:
                _print_comparison(comparison)
            return
        if as_json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
            if snapshot_path:
                print(f"snapshot saved: {snapshot_path}", file=sys.stderr)
            return
        _print_outcomes(result)
        if snapshot_path:
            print(f"snapshot saved: {snapshot_path}")
    finally:
        await store.close()


def _print_outcomes(result: dict[str, Any]) -> None:
    period = result["period"]
    traffic = result["traffic"]
    fallback = result["fallback"]
    latency = result["latency"]
    cost = result["cost"]

    print(f"days                 {period['days']}")
    print(f"requests             {period['requests']}")
    print(f"errors               {period['errors']}")
    print(f"total_requests       {period['total_requests']}")
    print(f"error_rate           {period['error_rate']:.4f}")
    print(f"avg_qps              {traffic['avg_qps']:.6f}")
    print(f"fallback_requests    {fallback['fallback_requests']}")
    print(f"fallback_rate        {fallback['fallback_rate']:.4f}")
    print(f"avg_latency_ms       {latency['avg_latency_ms']:.1f}")
    print(f"p50_latency_ms       {_fmt_optional_ms(latency['p50_latency_ms'])}")
    print(f"p95_latency_ms       {_fmt_optional_ms(latency['p95_latency_ms'])}")
    print(f"p99_latency_ms       {_fmt_optional_ms(latency['p99_latency_ms'])}")
    print(f"avg_ttft_ms          {latency['avg_ttft_ms']:.1f}")
    print(f"p95_ttft_ms          {_fmt_optional_ms(latency['p95_ttft_ms'])}")
    print(f"total_cost           ${cost['total_cost_usd']:.8f}")
    print(f"avg_cost_per_request ${cost['avg_cost_per_request_usd']:.8f}")

    daily = traffic["daily_requests"]
    print("daily_requests:")
    if not daily:
        print("  (no data)")
    else:
        print(
            f"  {'day':<12} {'req':>6} {'err':>6} {'total':>6} "
            f"{'fallback':>8} {'cost':>12}"
        )
        for item in daily:
            print(
                f"  {item['day']:<12} {item['requests']:>6} {item['errors']:>6} "
                f"{item['total_requests']:>6} {item['fallback_requests']:>8} "
                f"${item['cost_usd']:>11.8f}"
            )

    breakdown = result["breakdown"]
    print("breakdown:")
    if not breakdown:
        print("  (no data)")
    else:
        print(
            f"  {'provider':<12} {'model':<20} {'req':>6} {'err':>6} "
            f"{'fallback':>8} {'avg_ms':>9} {'cost':>12} {'avg_cost':>12}"
        )
        for item in breakdown:
            print(
                f"  {item['provider']:<12} {item['model']:<20} "
                f"{item['requests']:>6} {item['errors']:>6} "
                f"{item['fallback_requests']:>8} "
                f"{item['avg_latency_ms']:>9.1f} "
                f"${item['cost_usd']:>11.8f} "
                f"${item['avg_cost_per_request_usd']:>11.8f}"
            )


async def _circuit(args) -> None:
    store = _store(args)
    await store.initialize()
    try:
        cursor = await store._require_db().execute("SELECT * FROM circuit_states ORDER BY provider")  # noqa: SLF001
        rows = await cursor.fetchall()
        if not rows:
            print("(no circuit states yet)")
        for r in rows:
            print(f"{r['provider']:<12} state={r['state']:<9} failures={r['consecutive_failures']}")
    finally:
        await store.close()


async def _templates(args) -> None:
    store = _store(args)
    await store.initialize()
    try:
        if args.tpl_action == "list":
            cursor = await store._require_db().execute(  # noqa: SLF001
                "SELECT template_id, name, version, updated_at "
                "FROM prompt_templates ORDER BY template_id, version"
            )
            rows = await cursor.fetchall()
            if not rows:
                print("(no templates)")
            for r in rows:
                print(f"{r['template_id']:<24} name={r['name']:<16} v{r['version']} updated={r['updated_at']:.0f}")
        elif args.tpl_action == "get":
            rec = await store.get_template(args.template_id, version=getattr(args, "version", None))
            print(json.dumps(rec, ensure_ascii=False, indent=2) if rec else "(not found)")
        elif args.tpl_action == "upsert":
            version = await store.upsert_template(args.template_id, args.name, args.content)
            print(f"upserted: {args.template_id} (v{version})")
        elif args.tpl_action == "delete":
            await store.delete_template(args.template_id, version=getattr(args, "version", None))
            print(f"deleted: {args.template_id}")
    finally:
        await store.close()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="gateway-cli", description="LLM Gateway 运维查询 CLI")
    p.add_argument("--db", help="SQLite 数据库路径（默认 data/metrics.db）")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("summary", help="用量汇总（可选按 provider/model 分组）")
    sp.add_argument(
        "--group-by",
        choices=["provider", "model", "provider_model"],
        default=None,
        help="按 provider/model 维度分组；不传则输出全局汇总",
    )
    sp.add_argument("--days", type=int, default=0, help="回溯天数，0 表示全量")
    sp.set_defaults(func=_summary)

    sp = sub.add_parser("traces", help="最近追踪记录")
    sp.add_argument("--limit", type=int, default=20)
    sp.add_argument(
        "--status",
        choices=["success", "error", "partial_failed", "cancelled"],
    )
    sp.add_argument("--provider")
    sp.add_argument("--model")
    sp.add_argument("--days", type=int, default=0, help="回溯天数，0 表示全量")
    sp.set_defaults(func=_traces)

    sp = sub.add_parser("daily", help="按日聚合报表")
    sp.add_argument("--days", type=int, default=7)
    sp.add_argument("--provider")
    sp.add_argument("--model")
    sp.set_defaults(func=_daily)

    sp = sub.add_parser(
        "outcomes", help="上线运营结果指标（P95/fallback/日调用/成本均值）"
    )
    sp.add_argument("--days", type=int, default=30, help="回溯天数（1~365，默认 30）")
    sp.add_argument("--provider")
    sp.add_argument("--model")
    sp.add_argument("--json", action="store_true", dest="as_json", help="以 JSON 输出")
    snap_grp = sp.add_mutually_exclusive_group()
    snap_grp.add_argument(
        "--snapshot",
        metavar="PATH",
        help="保存当前结果指标基线快照到 JSON（仅聚合指标，不含 Key/原文）",
    )
    snap_grp.add_argument(
        "--compare",
        metavar="PATH",
        help="与基线快照 JSON 对比，计算成本下降比例（A%%）与指标差异",
    )
    sp.set_defaults(func=_outcomes)

    sp = sub.add_parser("circuit", help="熔断器状态")
    sp.set_defaults(func=_circuit)

    sp = sub.add_parser("templates", help="提示词模板管理")
    tsub = sp.add_subparsers(dest="tpl_action", required=True)
    tsub.add_parser("list").set_defaults(func=_templates)
    tget = tsub.add_parser("get")
    tget.add_argument("template_id")
    tget.add_argument("--version", type=int, default=None)
    tget.set_defaults(func=_templates)
    tup = tsub.add_parser("upsert")
    tup.add_argument("--id", dest="template_id", required=True)
    tup.add_argument("--name", required=True)
    tup.add_argument("--content", required=True)
    tup.set_defaults(func=_templates)
    tdel = tsub.add_parser("delete")
    tdel.add_argument("template_id")
    tdel.add_argument("--version", type=int, default=None)
    tdel.set_defaults(func=_templates)

    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        asyncio.run(args.func(args))
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
