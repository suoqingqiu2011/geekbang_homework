"""验收脚本纯函数 / 参数解析单测（不启动服务器）。"""

from __future__ import annotations

import pytest

from scripts.verify import (
    _CheckResult,
    _parse_sse_events,
    _summarize,
    build_parser,
    main,
)


def test_parse_sse_events_with_done_and_json():
    text = (
        'data: {"choices":[{"delta":{"content":"hi"}}]}\n\n'
        'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n'
        "data: [DONE]\n\n"
    )
    events = _parse_sse_events(text)
    assert len(events) == 3
    assert events[0]["choices"][0]["delta"]["content"] == "hi"
    assert events[1]["choices"][0]["finish_reason"] == "stop"
    assert events[-1] == {"type": "[DONE]"}


def test_parse_sse_events_ignores_non_data_lines():
    assert _parse_sse_events(": keep-alive\n\nevent: ping\n\n") == []
    assert _parse_sse_events("") == []


def test_summarize_counts():
    results = [
        _CheckResult("a", "PASS", "ok", 1.0),
        _CheckResult("b", "FAIL", "bad", 2.0),
        _CheckResult("c", "SKIP", "why", 0.5),
    ]
    assert _summarize(results) == {"PASS": 1, "FAIL": 1, "SKIP": 1, "total": 3}
    assert _summarize([]) == {"PASS": 0, "FAIL": 0, "SKIP": 0, "total": 0}


def test_parser_defaults_and_external_args():
    parser = build_parser()
    args = parser.parse_args([])
    assert args.url is None
    assert args.mock is False
    assert args.rate_limit_attempts == 10
    assert args.timeout == 15.0

    args = parser.parse_args([
        "--url", "http://127.0.0.1:8000",
        "--model", "deepseek-chat",
        "--rate-limit-model", "deepseek-chat",
        "--fault-task-type", "verify-retry",
    ])
    assert args.url == "http://127.0.0.1:8000"
    assert args.model == "deepseek-chat"
    assert args.rate_limit_model == "deepseek-chat"
    assert args.fault_task_type == "verify-retry"


def test_main_rejects_mock_and_url_together_and_invalid_args():
    with pytest.raises(SystemExit):
        main(["--mock", "--url", "http://127.0.0.1:8000"])
    with pytest.raises(SystemExit):
        main(["--mock", "--rate-limit-attempts", "0"])
    with pytest.raises(SystemExit):
        main(["--mock", "--timeout", "0"])
