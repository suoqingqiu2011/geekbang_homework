"""压测脚本纯计算 / 参数解析单测（不启动服务器，不作为默认性能压测）。"""

from __future__ import annotations

import pytest

from scripts.benchmark import (
    _build_payload,
    _percentile,
    _summarize_results,
    build_parser,
)


def test_percentile_nearest_rank():
    assert _percentile([], 95) is None
    assert _percentile([100.0, 200.0, 300.0], 50) == 200.0
    assert _percentile([100.0, 200.0, 300.0], 95) == 300.0
    assert _percentile([10.0, 20.0, 30.0, 40.0], 50) == 20.0
    assert _percentile([10.0, 20.0, 30.0, 40.0], 95) == 40.0


def test_summarize_results_rates_and_latency():
    result = _summarize_results(
        total=10,
        success=8,
        latencies=[10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0],
        elapsed=2.0,
    )
    summary = result["summary"]
    latency = result["latency_ms"]
    assert summary["total_requests"] == 10
    assert summary["success_requests"] == 8
    assert summary["errors"] == 2
    assert summary["error_rate"] == 0.2
    assert summary["achieved_qps"] == 5.0
    assert summary["success_qps"] == 4.0
    assert latency == {
        "avg": 45.0,
        "p50": 40.0,
        "p95": 80.0,
        "p99": 80.0,
        "max": 80.0,
    }


def test_summarize_results_empty():
    result = _summarize_results(total=0, success=0, latencies=[], elapsed=1.0)
    assert result["summary"]["error_rate"] == 0.0
    assert result["summary"]["achieved_qps"] == 0.0
    assert result["latency_ms"] == {
        "avg": None, "p50": None, "p95": None, "p99": None, "max": None,
    }


def test_build_payload_and_parser_defaults():
    auto_payload = _build_payload(None, 32)
    assert "model" not in auto_payload
    assert auto_payload["max_tokens"] == 32
    assert auto_payload["stream"] is False
    assert _build_payload("bench-model", 16)["model"] == "bench-model"

    parser = build_parser()
    args = parser.parse_args(["--mock", "--concurrency", "10", "--duration", "2.5", "--rate", "50"])
    assert args.mock is True
    assert args.concurrency == 10
    assert args.duration == 2.5
    assert args.rate == 50.0
    assert args.output is None


def test_main_rejects_invalid_args():
    from scripts.benchmark import main

    with pytest.raises(SystemExit):
        main(["--concurrency", "0"])
    with pytest.raises(SystemExit):
        main(["--rate", "-1"])
