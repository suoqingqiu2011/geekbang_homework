"""WP-001 示例数据集自检：结构、规模、覆盖要点、时间自洽与脱敏。"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.schemas.trajectory import Dataset

SAMPLE_PATH = Path(__file__).resolve().parents[1] / "data" / "samples" / "dataset.json"


@pytest.fixture(scope="module")
def sample_raw() -> dict[str, Any]:
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def sample(sample_raw: dict[str, Any]) -> Dataset:
    return Dataset.model_validate(sample_raw)


@pytest.fixture(scope="module")
def sessions_by_id(sample_raw: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {session["id"]: session for session in sample_raw["sessions"]}


def _dt(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    assert parsed.tzinfo is not None
    return parsed


def _ms_between(start: str, end: str) -> int:
    return int((_dt(end) - _dt(start)).total_seconds() * 1000)


def _assert_self_consistent(session: dict[str, Any]) -> None:
    """会话级自洽：时长 = 结束 - 开始；调用落在会话范围内；时长/序号/轮次/摘要合法。"""
    session_start = _dt(session["startTime"])
    session_end = _dt(session["endTime"])
    assert session_end >= session_start
    if "totalDurationMs" in session:
        assert session["totalDurationMs"] == _ms_between(
            session["startTime"], session["endTime"]
        )

    calls = session["calls"]
    call_ids = [call["id"] for call in calls]
    assert len(call_ids) == len(set(call_ids)), "会话内 call.id 必须唯一"
    seqs = sorted(call["seq"] for call in calls)
    assert seqs == list(range(1, len(calls) + 1)), "seq 必须为 1..N 唯一递增"
    rounds = sorted({call["round"] for call in calls})
    assert rounds == list(range(1, len(rounds) + 1)), "round 必须从 1 起连续编号"

    by_seq = sorted(calls, key=lambda call: call["seq"])
    starts_by_seq = [_dt(call["startTime"]) for call in by_seq]
    assert starts_by_seq == sorted(starts_by_seq), "seq 顺序应与开始时间一致"

    for call in calls:
        start = _dt(call["startTime"])
        assert session_start <= start <= session_end, f"{call['id']} 开始时间越界"
        if call.get("endTime") is not None:
            end = _dt(call["endTime"])
            assert end >= start, f"{call['id']} endTime 早于 startTime"
            assert end <= session_end, f"{call['id']} 结束时间越界"
        if call.get("durationMs") is not None and call.get("endTime") is not None:
            assert call["durationMs"] == _ms_between(call["startTime"], call["endTime"])
        summary = call["summary"]
        assert "\n" not in summary and len(summary) <= 200
        if call["status"] == "error":
            assert call["error"]["code"] and call["error"]["message"]


def test_top_level_structure(sample: Dataset, sample_raw: dict[str, Any]) -> None:
    assert sample.schema_version == "1.0"
    assert _dt(sample.generated_at).tzinfo is not None
    assert [ws["id"] for ws in sample_raw["workspaces"]] == ["ws-1", "ws-2"]
    assert [s["id"] for s in sample_raw["sessions"]] == [
        "sess-main",
        "sess-error",
        "sess-quick",
    ]
    for session in sample_raw["sessions"]:
        assert session["workspaceId"] in {"ws-1", "ws-2"}


def test_sess_main_coverage(sessions_by_id: dict[str, dict[str, Any]]) -> None:
    session = sessions_by_id["sess-main"]
    _assert_self_consistent(session)

    assert session["workspaceId"] == "ws-1"
    assert session["status"] == "success"
    assert session["totalDurationMs"] == 112000
    calls = session["calls"]
    assert len(calls) == 22
    assert [item["round"] for item in session["rounds"]] == [1, 2, 3]
    assert Counter(call["type"] for call in calls) == {
        "user": 3,
        "llm": 6,
        "tool": 10,
        "system": 3,
    }
    assert Counter(call["status"] for call in calls)["error"] == 1

    # rounds[].callIds 与调用 round 一致
    for round_item in session["rounds"]:
        expected = [call["id"] for call in calls if call["round"] == round_item["round"]]
        assert round_item["callIds"] == expected
        assert round_item["title"]
        assert _dt(round_item["endTime"]) >= _dt(round_item["startTime"])

    calls_by_id = {call["id"]: call for call in calls}
    # 父子调用：parentId 指向同会话更早开始的调用，且存在 LLM → 工具父子
    parent_child_pairs = 0
    for call in calls:
        parent_id = call["parentId"]
        if parent_id is None:
            continue
        parent = calls_by_id[parent_id]
        assert _dt(parent["startTime"]) < _dt(call["startTime"])
        parent_child_pairs += 1
    assert parent_child_pairs >= 2
    assert any(
        calls_by_id[call["parentId"]]["type"] == "llm" and call["type"] == "tool"
        for call in calls
        if call["parentId"] is not None
    )

    # 并行调用：至少一组时间重叠
    intervals = [
        (_dt(call["startTime"]), _dt(call["endTime"]))
        for call in calls
        if call.get("endTime") is not None
    ]
    has_overlap = any(
        start_a < end_b and start_b < end_a
        for index, (start_a, end_a) in enumerate(intervals)
        for start_b, end_b in intervals[index + 1 :]
    )
    assert has_overlap, "主示例会话应包含至少一组时间重叠的并行调用"

    # 错误后重试成功
    error_calls = [call for call in calls if call["status"] == "error"]
    assert len(error_calls) == 1
    error_call = error_calls[0]
    assert error_call["error"]["code"] == "TOOL_TIMEOUT"
    assert error_call["error"]["message"]
    assert error_call["error"].get("detail")
    retries = [
        call
        for call in calls
        if call["name"] == error_call["name"]
        and call["status"] == "success"
        and _dt(call["startTime"]) > _dt(error_call["startTime"])
    ]
    assert retries, "错误调用之后应有同名工具重试成功"

    # LLM 调用均包含 tokenUsage 与 timing
    for call in calls:
        if call["type"] != "llm":
            continue
        usage = call["tokenUsage"]
        assert usage["input"] > 0 and usage["output"] > 0
        assert usage["total"] == usage["input"] + usage["output"]
        timing = call["timing"]
        assert timing["timeToFirstTokenMs"] >= 0
        assert timing["generationMs"] >= 0
        assert timing["throughputTokPerSec"] > 0

    # 关键调用提供 preview / raw
    assert sum(1 for call in calls if "preview" in call) >= 6
    assert sum(1 for call in calls if "raw" in call) >= 10


def test_sess_error_coverage(sessions_by_id: dict[str, dict[str, Any]]) -> None:
    session = sessions_by_id["sess-error"]
    _assert_self_consistent(session)

    assert session["workspaceId"] == "ws-1"
    assert session["status"] == "failed"
    assert session["totalDurationMs"] == 18000
    assert len(session["calls"]) == 10
    assert [item["round"] for item in session["rounds"]] == [1, 2]
    failed_calls = [call for call in session["calls"] if call["status"] == "error"]
    assert failed_calls
    for call in failed_calls:
        assert call["error"]["code"] == "DB_WRITE_TIMEOUT"
        assert call["error"]["message"]


def test_sess_quick_coverage(sessions_by_id: dict[str, dict[str, Any]]) -> None:
    session = sessions_by_id["sess-quick"]
    _assert_self_consistent(session)

    assert session["workspaceId"] == "ws-2"
    assert session["status"] == "running"
    assert session["totalDurationMs"] == 4000
    assert len(session["calls"]) == 5
    assert [item["round"] for item in session["rounds"]] == [1]

    running_calls = [call for call in session["calls"] if call["status"] == "running"]
    assert len(running_calls) == 1
    running_call = running_calls[0]
    assert "endTime" not in running_call
    assert "durationMs" not in running_call
    assert _dt(session["startTime"]) <= _dt(running_call["startTime"]) <= _dt(
        session["endTime"]
    )


def test_sample_has_no_real_secrets(sample_raw: dict[str, Any]) -> None:
    text = json.dumps(sample_raw, ensure_ascii=False)
    assert re.findall(r"sk-[A-Za-z0-9]{8,}", text) == [], "示例数据不得包含真实 API Key"
    assert (
        re.findall(r"Bearer (?!<REDACTED>)[A-Za-z0-9._-]{8,}", text) == []
    ), "Authorization 仅允许使用 <REDACTED> 占位符"
    assert "sk-****" in text
    assert "Bearer <REDACTED>" in text


def test_sample_time_range_matches_declared_total(
    sessions_by_id: dict[str, dict[str, Any]],
) -> None:
    expected_totals = {"sess-main": 112000, "sess-error": 18000, "sess-quick": 4000}
    for session_id, expected in expected_totals.items():
        session = sessions_by_id[session_id]
        delta = _dt(session["endTime"]) - _dt(session["startTime"])
        assert delta == timedelta(milliseconds=expected)
        assert session["totalDurationMs"] == expected
