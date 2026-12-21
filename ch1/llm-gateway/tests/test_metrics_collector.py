"""GatewayMetrics Prometheus 文本指标与延迟 histogram 单测。"""

from __future__ import annotations

import re

from app.core.metrics_collector import GatewayMetrics


def _bucket_counts(text: str, endpoint: str = "chat/completions") -> dict[str, int]:
    pattern = re.compile(
        r'llm_gateway_request_latency_seconds_bucket\{endpoint="'
        + re.escape(endpoint)
        + r'",le="([^"]+)"\} (\d+)'
    )
    return {m.group(1): int(m.group(2)) for m in pattern.finditer(text)}


def test_histogram_buckets_and_existing_summary_coexist():
    metrics = GatewayMetrics()
    for duration, status in (
        (0.004, "success"),
        (0.02, "success"),
        (0.2, "rate_limit_exceeded"),
    ):
        metrics.record_request("chat/completions", status, duration)

    text = metrics.render(config_version=1, uptime_s=10.0)

    # 既有 summary 指标保持原名与类型不变
    assert "# TYPE llm_gateway_request_duration_seconds summary" in text
    assert (
        'llm_gateway_request_duration_seconds_count{endpoint="chat/completions"} 3'
        in text
    )

    # 新 histogram 使用独立指标名（不与 summary 同名冲突）
    assert "# TYPE llm_gateway_request_latency_seconds histogram" in text
    assert "# TYPE llm_gateway_request_duration_seconds histogram" not in text

    buckets = _bucket_counts(text)
    assert buckets["0.005"] == 1
    assert buckets["0.01"] == 1
    assert buckets["0.025"] == 2
    assert buckets["0.05"] == 2
    assert buckets["0.1"] == 2
    assert buckets["0.25"] == 3
    assert buckets["+Inf"] == 3
    # 累积桶单调不减
    values = list(buckets.values())
    assert values == sorted(values)

    assert (
        'llm_gateway_request_latency_seconds_count{endpoint="chat/completions"} 3'
        in text
    )
    m = re.search(
        r'llm_gateway_request_latency_seconds_sum\{endpoint="chat/completions"\} ([0-9.]+)',
        text,
    )
    assert m is not None
    assert abs(float(m.group(1)) - 0.224) < 1e-9


def test_histogram_empty_and_custom_buckets():
    metrics = GatewayMetrics(latency_buckets=(0.1, 1.0))
    empty_text = metrics.render(config_version=1, uptime_s=1.0)
    assert "# TYPE llm_gateway_request_latency_seconds histogram" in empty_text
    assert "llm_gateway_request_latency_seconds_bucket" not in empty_text

    metrics.record_request("e1", "success", 0.5)
    metrics.record_request("e1", "success", 2.0)
    text = metrics.render(config_version=1, uptime_s=1.0)
    buckets = _bucket_counts(text, "e1")
    assert buckets == {"0.1": 0, "1": 1, "+Inf": 2}
    # 负耗时按 0 处理，计入所有桶
    metrics.record_request("e1", "success", -1.0)
    buckets2 = _bucket_counts(metrics.render(config_version=1, uptime_s=1.0), "e1")
    assert buckets2 == {"0.1": 1, "1": 2, "+Inf": 3}
