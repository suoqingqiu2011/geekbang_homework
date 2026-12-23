"""POST /api/v1/sessions/convert 测试：DSH 日志（jsonl / jsonl.zstd / zip）一键转换并导入。"""

from __future__ import annotations

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.services import dsh_converter

BASE_TS = 1783352050748
MODEL = "deepseek-chat"


def make_log_lines(
    *,
    session_id: str = "session-demo-1",
    title: str = "排查支付回调超时",
    cwd: str = r"C:\projet\homework\ch5\agent_trajectory",
    base: int = BASE_TS,
) -> list[dict]:
    """构造一份包含用户输入、模型响应、工具调用与 token 用量的 DSH 事件流。"""
    return [
        {"type": "session", "version": 4, "id": session_id, "createdAt": base, "cwd": cwd},
        {
            "type": "request/header",
            "seq": 1,
            "time": base + 10,
            "data": {"header": {"config": {"model": MODEL}}},
        },
        {"type": "turn/start", "seq": 2, "time": base + 20, "data": {}},
        {
            "type": "user/message",
            "seq": 3,
            "time": base + 30,
            "data": {
                "source": {"kind": "user"},
                "message": [{"type": "text", "text": "排查支付回调超时"}],
            },
        },
        {"type": "step/start", "seq": 4, "time": base + 100, "data": {}},
        {
            "type": "assistant/chunk",
            "seq": 5,
            "time": base + 150,
            "data": {"chunk": {"type": "text", "text": "我先看"}},
        },
        {
            "type": "assistant/message",
            "seq": 6,
            "time": base + 900,
            "data": {
                "message": {
                    "content": [{"type": "text", "text": "我先查看 pay_callback.py"}],
                    "source": {"model": MODEL},
                },
                "usage": {"inputTokens": 100, "outputTokens": 20, "totalTokens": 120},
            },
        },
        {
            "type": "tool/call",
            "seq": 7,
            "time": base + 1000,
            "data": {
                "callId": "tc-1",
                "toolName": "read_file",
                "arguments": json.dumps({"path": "pay_callback.py"}),
            },
        },
        {
            "type": "tool/result",
            "seq": 8,
            "time": base + 1600,
            "data": {"callId": "tc-1", "result": {"lines": 180}},
        },
        {"type": "step/end", "seq": 9, "time": base + 1700, "data": {}},
        {"type": "turn/end", "seq": 10, "time": base + 1800, "data": {}},
        {"type": "session/title", "seq": 11, "time": base + 1810, "data": {"title": title}},
    ]


def make_log_bytes(**kwargs) -> bytes:
    return "".join(
        json.dumps(line, ensure_ascii=False) + "\n" for line in make_log_lines(**kwargs)
    ).encode("utf-8")


def make_zip(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def make_pi_log_lines(
    *,
    session_id: str = "01a1f1ff-e3b6-71d2-8436-9f5ad531c2f3",
    cwd: str = r"C:\projet\homework\ch4\pi-ltm",
) -> list[dict]:
    """构造一份 Pi v3 会话日志：用户输入、带 toolCall 的助手消息、工具结果与最终回复。"""
    return [
        {
            "type": "session",
            "version": 3,
            "id": session_id,
            "timestamp": "2026-11-19T04:10:41.463Z",
            "cwd": cwd,
        },
        {
            "type": "model_change",
            "id": "m1",
            "parentId": None,
            "timestamp": "2026-11-19T04:10:41.699Z",
            "provider": "deepseek",
            "modelId": "deepseek-flash",
        },
        {
            "type": "thinking_level_change",
            "id": "t1",
            "parentId": "m1",
            "timestamp": "2026-11-19T04:10:41.700Z",
            "thinkingLevel": "high",
        },
        {
            "type": "message",
            "id": "s1",
            "parentId": "t1",
            "timestamp": "2026-11-19T04:10:59.746Z",
            "message": {"role": "system", "content": "", "timestamp": 1795061459744},
        },
        {
            "type": "message",
            "id": "u1",
            "parentId": "s1",
            "timestamp": "2026-11-19T04:10:59.746Z",
            "message": {
                "role": "user",
                "content": [{"type": "text", "text": "排查支付回调超时"}],
                "timestamp": 1795061459744,
            },
        },
        {
            "type": "message",
            "id": "a1",
            "parentId": "u1",
            "timestamp": "2026-11-19T04:11:01.000Z",
            "message": {
                "role": "assistant",
                "model": "deepseek-flash",
                "content": [
                    {"type": "thinking", "thinking": "先读取文件"},
                    {"type": "text", "text": "我先查看 pay_callback.py"},
                    {
                        "type": "toolCall",
                        "id": "call_1",
                        "name": "read",
                        "arguments": {"path": "pay_callback.py"},
                    },
                ],
                "usage": {
                    "input": 100,
                    "output": 20,
                    "cacheRead": 50,
                    "cacheWrite": 5,
                    "reasoning": 10,
                    "totalTokens": 175,
                },
                "stopReason": "toolUse",
                "timestamp": 1795061460000,
                "durationMs": 1000,
            },
        },
        {
            "type": "message",
            "id": "r1",
            "parentId": "a1",
            "timestamp": "2026-11-19T04:11:01.300Z",
            "message": {
                "role": "toolResult",
                "toolCallId": "call_1",
                "toolName": "read",
                "content": [{"type": "text", "text": "file content"}],
                "isError": False,
                "timestamp": 1795061461300,
            },
        },
        {
            "type": "message",
            "id": "a2",
            "parentId": "r1",
            "timestamp": "2026-11-19T04:11:03.000Z",
            "message": {
                "role": "assistant",
                "model": "deepseek-flash",
                "content": [{"type": "text", "text": "已定位问题"}],
                "usage": {
                    "input": 120,
                    "output": 30,
                    "cacheRead": 0,
                    "cacheWrite": 0,
                    "totalTokens": 150,
                },
                "stopReason": "stop",
                "timestamp": 1795061462000,
                "durationMs": 1000,
            },
        },
    ]


def make_pi_log_bytes(**kwargs) -> bytes:
    return "".join(
        json.dumps(line, ensure_ascii=False) + "\n" for line in make_pi_log_lines(**kwargs)
    ).encode("utf-8")


QODER_SID = "8fd1a3b0-d6af-4c0a-a4ef-160513e4e47a"
QODER_CWD = r"C:\projet\homework\ch5\qoder-demo"


def make_qoder_log_lines(
    *,
    session_id: str = QODER_SID,
    cwd: str = QODER_CWD,
) -> list[dict]:
    """构造一份 Qoder transcript：单轮里含 thinking/text/tool_use、并行工具与跳过分支。"""
    base = {
        "sessionId": session_id,
        "cwd": cwd,
        "isSidechain": False,
        "userType": "external",
        "entrypoint": "cli",
        "version": "1.1.112-hotfix.6",
    }

    def user_entry(uuid: str, parent: str | None, ts: str, **extra: object) -> dict:
        return {
            "type": "user",
            "uuid": uuid,
            "parentUuid": parent,
            "timestamp": ts,
            **base,
            **extra,
        }

    def assistant_entry(
        uuid: str,
        parent: str | None,
        ts: str,
        message_id: str,
        content: list[dict],
        stop_reason: str | None = None,
        usage: dict | None = None,
    ) -> dict:
        return {
            "type": "assistant",
            "uuid": uuid,
            "parentUuid": parent,
            "timestamp": ts,
            "message": {
                "id": message_id,
                "type": "message",
                "role": "assistant",
                "model": "auto",
                "stop_reason": stop_reason,
                "stop_sequence": None,
                "content": content,
                "usage": usage or {},
            },
            **base,
        }

    def active_leaf(leaf: str, ts_ms: int) -> dict:
        return {
            "type": "active-leaf",
            "sessionId": session_id,
            "leafUuid": leaf,
            "explicit": False,
            "timestamp": ts_ms,
        }

    return [
        {"type": "workspace-directories", "sessionId": session_id, "directories": [cwd]},
        {
            "type": "runtime-config",
            "sessionId": session_id,
            "model": "auto",
            "reasoningEffort": None,
            "contextWindow": None,
            "generation": None,
            "timestamp": 1797998829293,
        },
        user_entry(
            "u1",
            None,
            "2026-12-23T04:07:09.570Z",
            message={"role": "user", "content": [{"type": "text", "text": "排查支付回调超时"}]},
            origin={"kind": "human"},
            humanInput={"text": "排查支付回调超时", "mode": "prompt"},
        ),
        {
            "type": "attachment",
            "uuid": "att1",
            "parentUuid": "u1",
            "timestamp": "2026-12-23T04:07:09.570Z",
            "attachment": {"type": "skill_listing", "content": "skill 列表", "skillCount": 2},
            **base,
        },
        # 一次模型响应拆成三条 assistant：thinking / text / tool_use，共享 message.id 与时间戳
        assistant_entry(
            "a1t", "att1", "2026-12-23T04:07:12.446Z", "msg-1",
            [{"type": "thinking", "thinking": "先看看环境", "signature": ""}],
        ),
        assistant_entry(
            "a1x", "a1t", "2026-12-23T04:07:12.446Z", "msg-1",
            [{"type": "text", "text": "我先查看 pay_callback.py", "citations": None}],
        ),
        assistant_entry(
            "a1u", "a1x", "2026-12-23T04:07:12.446Z", "msg-1",
            [
                {
                    "type": "tool_use",
                    "id": "call_1",
                    "name": "Bash",
                    "input": {"command": "pwd && ls"},
                }
            ],
            stop_reason="tool_use",
            usage={
                "input_tokens": 100,
                "cache_creation_input_tokens": 10,
                "cache_read_input_tokens": 50,
                "output_tokens": 20,
            },
        ),
        active_leaf("a1u", 1797998832446),
        user_entry(
            "r1",
            "a1u",
            "2026-12-23T04:07:12.663Z",
            message={
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "call_1",
                        "content": "/workspace\nPython 3.14.7",
                    }
                ],
            },
            sourceToolAssistantUUID="a1u",
            toolUseResult={
                "kind": "completed",
                "exitCode": 0,
                "stdout": "/workspace\nPython 3.14.7",
                "stderr": "",
                "interrupted": False,
            },
        ),
        active_leaf("r1", 1797998832663),
        # 注入的 skill 正文（非人类输入）挂在链上，必须被忽略
        user_entry(
            "inj1",
            "r1",
            "2026-12-23T04:07:13.000Z",
            message={
                "role": "user",
                "content": "# Image generation and editing\n\nUse ImageGen...",
            },
        ),
        # 第二次模型响应含两个并行工具调用，各自一条 assistant 条目
        assistant_entry(
            "a2u1", "inj1", "2026-12-23T04:07:22.712Z", "msg-2",
            [
                {
                    "type": "tool_use",
                    "id": "call_2",
                    "name": "Read",
                    "input": {"file_path": "pay_callback.py"},
                }
            ],
        ),
        assistant_entry(
            "a2u2", "a2u1", "2026-12-23T04:07:22.712Z", "msg-2",
            [
                {
                    "type": "tool_use",
                    "id": "call_3",
                    "name": "Bash",
                    "input": {"command": "python -c \"print(1)\""},
                }
            ],
            stop_reason="tool_use",
            usage={"input_tokens": 0, "output_tokens": 0},
        ),
        active_leaf("a2u2", 1797998842712),
        # 并行工具结果：call_2 的结果是 active-leaf 链的兄弟节点，需要按 tool_use_id 补回
        user_entry(
            "r2a",
            "a2u1",
            "2026-12-23T04:07:23.110Z",
            message={
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "call_2",
                        "content": [
                            {"type": "text", "text": "Binary content provided (1 item(s))."},
                            {
                                "type": "image",
                                "source": {
                                    "type": "url",
                                    "url": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUg",
                                },
                            },
                        ],
                    }
                ],
            },
            sourceToolAssistantUUID="a2u1",
            toolUseResult={"type": "file", "file": {"name": "shot.png"}},
        ),
        active_leaf("r2a", 1797998843110),
        # 被放弃的分支：不在最后 active-leaf 回溯路径上
        assistant_entry(
            "alt1", "r2a", "2026-12-23T04:07:24.000Z", "msg-alt",
            [{"type": "text", "text": "被放弃的回答"}],
            stop_reason="end_turn",
        ),
        active_leaf("alt1", 1797998844000),
        user_entry(
            "r2b",
            "a2u2",
            "2026-12-23T04:07:23.200Z",
            message={
                "role": "user",
                "content": [{"type": "tool_result", "tool_use_id": "call_3", "content": "1"}],
            },
            sourceToolAssistantUUID="a2u2",
            toolUseResult={"kind": "completed", "exitCode": 0, "stdout": "1", "stderr": ""},
        ),
        active_leaf("r2b", 1797998843200),
        assistant_entry(
            "a3", "r2b", "2026-12-23T04:07:25.000Z", "msg-3",
            [{"type": "text", "text": "已定位问题"}],
            stop_reason="end_turn",
            usage={"input_tokens": 120, "output_tokens": 30},
        ),
        active_leaf("a3", 1797998845000),
        {"type": "last-prompt", "sessionId": session_id, "lastPrompt": "排查支付回调超时"},
    ]


def make_qoder_log_bytes(**kwargs) -> bytes:
    return "".join(
        json.dumps(line, ensure_ascii=False) + "\n" for line in make_qoder_log_lines(**kwargs)
    ).encode("utf-8")


CODEX_SID = "01a2a186-9e0e-7df0-b646-afb6bf02dc90"
CODEX_CWD = r"C:\projet\homework\ch5\codex-demo"


def make_codex_log_lines(
    *,
    session_id: str = CODEX_SID,
    cwd: str = CODEX_CWD,
) -> list[dict]:
    """构造一份 Codex 桌面版 rollout：客户端注入、带图用户输入、工具调用与失败/重试。"""
    ordinal = 0

    def entry(kind: str, ts: str, payload: dict | None = None) -> dict:
        nonlocal ordinal
        item: dict = {"timestamp": ts, "ordinal": ordinal, "type": kind}
        if payload is not None:
            item["payload"] = payload
        ordinal += 1
        return item

    def item(ts: str, payload: dict) -> dict:
        return entry("response_item", ts, payload)

    def usage_record(ts: str, usage: dict) -> dict:
        return entry(
            "token_usage_record",
            ts,
            {"thread_id": session_id, "model": "deepseek-flash", "usage": usage},
        )

    def token_count(ts: str, usage: dict) -> dict:
        return entry("event_msg", ts, {"type": "token_count", "info": {"last_token_usage": usage}})

    usage1 = {
        "input_tokens": 100,
        "cached_input_tokens": 20,
        "cache_write_input_tokens": 0,
        "output_tokens": 20,
        "reasoning_output_tokens": 5,
        "total_tokens": 120,
    }
    usage2 = {
        "input_tokens": 200,
        "cached_input_tokens": 50,
        "output_tokens": 30,
        "reasoning_output_tokens": 10,
        "total_tokens": 230,
    }
    usage3 = {
        "input_tokens": 260,
        "cached_input_tokens": 0,
        "output_tokens": 10,
        "total_tokens": 270,
    }
    usage4 = {
        "input_tokens": 300,
        "cached_input_tokens": 100,
        "output_tokens": 40,
        "total_tokens": 340,
    }
    exec_input = "const r = await tools.exec_command({cmd:\"type pay_callback.py\"});\ntext(r);"
    retry_input = 'tools.exec_command({cmd: "type logs"});'

    return [
        entry(
            "session_meta",
            "2026-12-23T06:11:30.000Z",
            {
                "account_scoped": True,
                "session_id": session_id,
                "id": session_id,
                "timestamp": "2026-12-23T06:11:23.792Z",
                "cwd": cwd,
                "runtime_workspace_roots": [r"C:\projet\homework\ch5"],
                "originator": "Codex Desktop",
                "cli_version": "0.179.0",
                "model_provider": "custom",
                "base_instructions": {"text": "You are Codex."},
            },
        ),
        entry("event_msg", "2026-12-23T06:11:31.000Z", {"type": "task_started"}),
        item(
            "2026-12-23T06:11:31.001Z",
            {
                "type": "message",
                "role": "developer",
                "content": [{"type": "input_text", "text": "<app-context>IGNORE</app-context>"}],
            },
        ),
        item(
            "2026-12-23T06:11:31.002Z",
            {
                "type": "message",
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": "<environment_context>IGNORE</environment_context>",
                    }
                ],
            },
        ),
        entry(
            "turn_context",
            "2026-12-23T06:11:31.004Z",
            {"turn_id": "t1", "cwd": cwd, "model": "deepseek-flash"},
        ),
        entry(
            "event_msg",
            "2026-12-23T06:11:31.005Z",
            {"type": "thread_settings_applied", "thread_settings": {"model": "deepseek-flash"}},
        ),
        entry("compacted", "2026-12-23T06:11:31.006Z", {"message": "IGNORE"}),
        item(
            "2026-12-23T06:11:31.010Z",
            {
                "type": "message",
                "id": "msg-u1",
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": (
                            "\n# Files mentioned by the user:\n\n## shot.png: C:/tmp/shot.png\n"
                            "Image attachment: true\n\n## My request:\n排查支付回调超时\n"
                        ),
                    },
                    {
                        "type": "input_text",
                        "text": '<image name=[Image #1] path="C:\\tmp\\shot.png">',
                    },
                    {"type": "input_image", "image_url": "data:image/png;base64,AAAA"},
                    {"type": "input_text", "text": "</image>"},
                ],
            },
        ),
        entry(
            "event_msg",
            "2026-12-23T06:11:31.011Z",
            {"type": "item_completed", "item": {"type": "UserMessage", "id": "u1"}},
        ),
        item(
            "2026-12-23T06:11:32.000Z",
            {
                "type": "reasoning",
                "id": "r1",
                "summary": [],
                "content": [{"type": "reasoning_text", "text": "先读日志再动手"}],
            },
        ),
        item(
            "2026-12-23T06:11:32.400Z",
            {
                "type": "message",
                "status": "completed",
                "id": "msg-a1",
                "role": "assistant",
                "phase": "commentary",
                "content": [{"type": "output_text", "text": "我先查看 pay_callback.py"}],
            },
        ),
        item(
            "2026-12-23T06:11:32.900Z",
            {
                "type": "custom_tool_call",
                "id": "tc-1",
                "status": "completed",
                "call_id": "call_1",
                "name": "exec",
                "input": exec_input,
            },
        ),
        usage_record("2026-12-23T06:11:32.950Z", usage1),
        item(
            "2026-12-23T06:11:34.000Z",
            {
                "type": "custom_tool_call_output",
                "id": "ctco-1",
                "call_id": "call_1",
                "output": [
                    {
                        "type": "input_text",
                        "text": "Script completed\nWall time 1.0 seconds\nOutput:\n",
                    }
                ],
            },
        ),
        token_count("2026-12-23T06:11:34.010Z", usage1),
        item(
            "2026-12-23T06:11:35.000Z",
            {"type": "reasoning", "id": "r2", "summary": [], "content": []},
        ),
        item(
            "2026-12-23T06:11:35.300Z",
            {
                "type": "message",
                "id": "msg-a2",
                "role": "assistant",
                "phase": "commentary",
                "content": [{"type": "output_text", "text": "支付回调日志显示超时"}],
            },
        ),
        item(
            "2026-12-23T06:11:35.800Z",
            {
                "type": "custom_tool_call",
                "id": "tc-2",
                "status": "completed",
                "call_id": "call_2",
                "name": "exec",
                "input": retry_input,
            },
        ),
        usage_record("2026-12-23T06:11:35.850Z", usage2),
        item(
            "2026-12-23T06:11:37.000Z",
            {
                "type": "custom_tool_call_output",
                "id": "ctco-2",
                "call_id": "call_2",
                "output": [
                    {
                        "type": "input_text",
                        "text": "Script failed\nWall time 0.1 seconds\nOutput:\nError: timeout",
                    }
                ],
            },
        ),
        token_count("2026-12-23T06:11:37.010Z", usage2),
        # 仅含工具调用的响应（模型重试，没有 reasoning / assistant message）
        item(
            "2026-12-23T06:11:38.000Z",
            {
                "type": "custom_tool_call",
                "id": "tc-3",
                "status": "completed",
                "call_id": "call_3",
                "name": "exec",
                "input": retry_input,
            },
        ),
        usage_record("2026-12-23T06:11:38.050Z", usage3),
        item(
            "2026-12-23T06:11:39.000Z",
            {
                "type": "custom_tool_call_output",
                "id": "ctco-3",
                "call_id": "call_3",
                "output": [
                    {"type": "input_text", "text": "Script completed\nOutput:\nprint('ok')"}
                ],
            },
        ),
        item(
            "2026-12-23T06:11:40.000Z",
            {"type": "reasoning", "id": "r3", "summary": [], "content": []},
        ),
        item(
            "2026-12-23T06:11:40.500Z",
            {
                "type": "message",
                "id": "msg-a3",
                "role": "assistant",
                "phase": "final_answer",
                "content": [{"type": "output_text", "text": "已定位问题：连接池耗尽"}],
            },
        ),
        usage_record("2026-12-23T06:11:40.550Z", usage4),
        token_count("2026-12-23T06:11:40.560Z", usage4),
        entry("event_msg", "2026-12-23T06:11:40.600Z", {"type": "task_complete"}),
    ]


def make_codex_log_bytes(**kwargs) -> bytes:
    return "".join(
        json.dumps(line, ensure_ascii=False) + "\n" for line in make_codex_log_lines(**kwargs)
    ).encode("utf-8")


def post_log(client: TestClient, data: bytes, filename: str):
    return client.post(
        "/api/v1/sessions/convert",
        params={"filename": filename},
        content=data,
        headers={"Content-Type": "application/octet-stream"},
    )


# ---------- 转换器单元测试 ----------


def test_convert_jsonl_maps_events_to_schema_v1() -> None:
    dataset = dsh_converter.convert_bytes(make_log_bytes(), "session.v4.jsonl")

    assert dataset["schemaVersion"] == "1.0"
    assert dataset["workspaces"][0]["id"] == "ws-dsh"
    assert dataset["workspaces"][0]["name"] == "agent_trajectory"

    session = dataset["sessions"][0]
    assert session["id"] == "session-demo-1"
    assert session["title"] == "排查支付回调超时"
    assert session["agent"] == "deepseek-harness"
    assert session["model"] == MODEL
    assert session["status"] == "success"
    assert session["startTime"] == "2026-07-06T23:34:10.768+08:00"
    assert session["totalDurationMs"] == 1580
    assert session["rounds"][0]["round"] == 1
    assert session["rounds"][0]["callIds"] == [call["id"] for call in session["calls"]]

    types = [call["type"] for call in session["calls"]]
    assert types == ["user", "llm", "tool"]
    user_call, llm_call, tool_call = session["calls"]
    assert user_call["summary"] == "排查支付回调超时"
    assert llm_call["parentId"] is None
    assert llm_call["summary"] == "我先查看 pay_callback.py"
    assert llm_call["tokenUsage"] == {"total": 120, "input": 100, "output": 20}
    assert llm_call["timing"] == {"timeToFirstTokenMs": 50}
    assert tool_call["parentId"] == llm_call["id"]
    assert tool_call["name"] == "read_file"
    assert tool_call["summary"] == "read_file pay_callback.py"
    assert tool_call["status"] == "success"
    assert tool_call["durationMs"] == 600
    assert tool_call["raw"]["arguments"] == {"path": "pay_callback.py"}
    assert tool_call["raw"]["result"] == {"lines": 180}


def test_convert_jsonl_multi_frame_zstd() -> None:
    zstd = pytest.importorskip("compression.zstd")
    raw = b"".join(
        zstd.compress((json.dumps(line, ensure_ascii=False) + "\n").encode("utf-8"))
        for line in make_log_lines()
    )

    dataset = dsh_converter.convert_bytes(raw, "session.v4.jsonl.zstd")

    session = dataset["sessions"][0]
    assert session["id"] == "session-demo-1"
    assert [call["type"] for call in session["calls"]] == ["user", "llm", "tool"]


def test_convert_zip_picks_highest_version_and_skips_non_log_files() -> None:
    zip_bytes = make_zip(
        {
            "sessions/--C-projet--/session-demo-1/session.v3.jsonl": make_log_bytes(title="旧版本"),
            "sessions/--C-projet--/session-demo-1/session.v4.jsonl": make_log_bytes(title="新版本"),
            "sessions/--C-projet--/session-demo-1/attachments/screenshot.txt": b"binary-ish",
            "notes/readme.jsonl": b"not a session log\n",
        }
    )

    dataset = dsh_converter.convert_bytes(zip_bytes, "dsh-session-session-demo-1.zip")

    assert len(dataset["sessions"]) == 1
    assert dataset["sessions"][0]["title"] == "新版本"


def test_convert_raw_limit_zero_omits_raw_fields() -> None:
    dataset = dsh_converter.convert_bytes(make_log_bytes(), "session.v4.jsonl", raw_limit=0)

    assert all("raw" not in call for call in dataset["sessions"][0]["calls"])


def test_convert_real_dsh_shapes_nested_tool_result_and_reasoning_blocks() -> None:
    """真实 v4 日志：callId 位于 data.message 内，assistant 含 reasoning/tool-call 块。"""
    base = BASE_TS
    lines = [
        {
            "type": "session",
            "version": 4,
            "id": "session-real-shape",
            "createdAt": base - 600000,
            "cwd": r"C:\Users\happy\Documents\demo1",
        },
        {"type": "turn/start", "seq": 1, "time": base, "data": {"turn": 1}},
        {"type": "step/start", "seq": 2, "time": base + 30, "data": {"turn": 1, "step": 1}},
        {
            "type": "user/message",
            "seq": 3,
            "time": base + 35,
            "data": {
                "content": [
                    {
                        "type": "image",
                        "attachment": {"attachmentId": "sha256:abc", "name": "a.jpg"},
                    },
                    {"type": "text", "text": "请提取图片中的文字并给出总结"},
                ],
                "source": {"kind": "user"},
            },
        },
        {
            "type": "assistant/message",
            "seq": 4,
            "time": base + 900,
            "data": {
                "turn": 1,
                "step": 1,
                "message": {
                    "role": "assistant",
                    "content": [
                        {"type": "reasoning", "text": "internal chain of thought"},
                        {"type": "tool-call", "id": "call_1", "name": "read_image"},
                    ],
                    "source": {"kind": "model", "model": "deepseek-flash"},
                },
                "usage": {"inputTokens": 100, "outputTokens": 20, "totalTokens": 120},
            },
        },
        {
            "type": "tool/call",
            "seq": 5,
            "time": base + 950,
            "data": {
                "turn": 1,
                "step": 1,
                "callId": "call_1",
                "name": "read_image",
                "arguments": json.dumps({"file_path": r"C:\tmp\a.jpg"}),
            },
        },
        {
            "type": "tool/result",
            "seq": 6,
            "time": base + 1200,
            "data": {
                "turn": 1,
                "step": 1,
                "message": {
                    "role": "tool",
                    "toolCallId": "call_1",
                    "source": {"kind": "tool", "callId": "call_1"},
                    "content": [{"type": "text", "text": "image loaded"}],
                    "isError": False,
                },
            },
        },
        {"type": "step/end", "seq": 7, "time": base + 1300, "data": {}},
        {
            "type": "turn/end",
            "seq": 8,
            "time": base + 1400,
            "data": {"reason": {"kind": "completed"}},
        },
        # 会话重新打开时写入的 end-seed 时间远晚于真实活动，不应影响会话时长
        {"type": "session/end-seed", "seq": 9, "time": base + 360000000, "data": {}},
    ]
    raw = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines).encode("utf-8")

    dataset = dsh_converter.convert_bytes(raw, "session.v4.jsonl")

    session = dataset["sessions"][0]
    assert session["status"] == "success"
    assert session["totalDurationMs"] == 1200
    types = [call["type"] for call in session["calls"]]
    assert types == ["user", "llm", "tool"]
    user_call, llm_call, tool_call = session["calls"]
    assert user_call["summary"] == "[图片] 请提取图片中的文字并给出总结"
    assert llm_call["summary"] == "模型发起工具调用"
    assert "preview" not in llm_call or "reasoning" not in llm_call["preview"]
    assert tool_call["status"] == "success"
    assert tool_call["summary"] == r"read_image C:\tmp\a.jpg"
    assert tool_call["durationMs"] == 250
    assert tool_call["parentId"] == llm_call["id"]


def test_convert_failed_attempt_marks_session_failed() -> None:
    header, *events = make_log_lines()
    attempt = {
        "type": "assistant/attempt",
        "seq": 6,
        "time": BASE_TS + 950,
        "data": {"error": {"code": "RATE_LIMIT", "message": "限流"}},
    }
    # 模型尝试失败后会话直接结束（其后没有任何成功调用）：末次调用为 error -> 会话 failed
    rebuilt = [event for event in events if event["seq"] <= 5]
    rebuilt.append(attempt)
    rebuilt.extend(
        [
            {"type": "step/end", "seq": 7, "time": BASE_TS + 1000, "data": {}},
            {"type": "turn/end", "seq": 8, "time": BASE_TS + 1100, "data": {}},
        ]
    )
    raw = "".join(
        json.dumps(line, ensure_ascii=False) + "\n" for line in [header, *rebuilt]
    ).encode("utf-8")

    dataset = dsh_converter.convert_bytes(raw, "session.v4.jsonl")

    session = dataset["sessions"][0]
    assert session["status"] == "failed"
    assert session["calls"][-1]["status"] == "error"
    errors = [call for call in session["calls"] if call["status"] == "error"]
    assert len(errors) == 1
    assert errors[0]["error"]["code"] == "RATE_LIMIT"


def test_convert_recovered_error_keeps_session_success() -> None:
    header, *events = make_log_lines()
    attempt = {
        "type": "assistant/attempt",
        "seq": 7,
        "time": BASE_TS + 950,
        "data": {"error": {"code": "RATE_LIMIT", "message": "限流"}},
    }
    # 中途模型尝试失败，但后续工具调用成功收尾：会话最终仍为 success，失败调用保留 error
    rebuilt = [event for event in events if event["seq"] <= 6]
    rebuilt.append(attempt)
    rebuilt.extend(
        {**event, "seq": event["seq"] + 1} for event in events if event["seq"] > 6
    )
    raw = "".join(
        json.dumps(line, ensure_ascii=False) + "\n" for line in [header, *rebuilt]
    ).encode("utf-8")

    dataset = dsh_converter.convert_bytes(raw, "session.v4.jsonl")

    session = dataset["sessions"][0]
    assert session["status"] == "success"
    assert session["calls"][-1]["status"] == "success"
    errors = [call for call in session["calls"] if call["status"] == "error"]
    assert len(errors) == 1
    assert errors[0]["error"]["code"] == "RATE_LIMIT"


# ---------- Pi v3 转换测试 ----------


def test_convert_pi_v3_jsonl_maps_messages_and_tools() -> None:
    raw = make_pi_log_bytes()

    dataset = dsh_converter.convert_bytes(
        raw, "2026-11-19T04-10-41-463Z_01a1f1ff-e3b6-71d2-8436-9f5ad531c2f3.jsonl"
    )

    assert len(dataset["workspaces"]) == 1
    assert dataset["workspaces"][0]["name"] == "pi-ltm"
    assert dataset["workspaces"][0]["id"].startswith("ws-pi-")
    session = dataset["sessions"][0]
    assert session["id"] == "01a1f1ff-e3b6-71d2-8436-9f5ad531c2f3"
    assert session["title"] == "排查支付回调超时"
    assert session["agent"] == "pi"
    assert session["model"] == "deepseek-flash"
    assert session["status"] == "success"
    assert session["startTime"] == "2026-11-19T12:10:59.744+08:00"
    assert session["endTime"] == "2026-11-19T12:11:03.000+08:00"
    assert session["totalDurationMs"] == 3256
    assert len(session["rounds"]) == 1
    assert session["rounds"][0]["callIds"] == [call["id"] for call in session["calls"]]

    types = [call["type"] for call in session["calls"]]
    assert types == ["user", "llm", "tool", "llm"]
    user_call, llm_call, tool_call, final_llm = session["calls"]
    assert user_call["summary"] == "排查支付回调超时"
    assert user_call["round"] == 1
    assert "turn" not in user_call
    assert llm_call["name"] == "deepseek-flash"
    assert llm_call["summary"] == "我先查看 pay_callback.py"
    assert llm_call["durationMs"] == 1000
    assert llm_call["tokenUsage"] == {"input": 155, "output": 20, "total": 175}
    assert "thinking" not in llm_call["summary"]
    assert tool_call["name"] == "read"
    assert tool_call["summary"] == "read pay_callback.py"
    assert tool_call["parentId"] == llm_call["id"]
    assert tool_call["status"] == "success"
    assert tool_call["durationMs"] == 300
    assert tool_call["preview"] == "file content"
    assert tool_call["raw"]["arguments"] == {"path": "pay_callback.py"}
    assert tool_call["raw"]["result"] == [{"type": "text", "text": "file content"}]
    assert final_llm["summary"] == "已定位问题"
    assert final_llm["parentId"] is None
    assert final_llm["durationMs"] == 1000


def test_convert_pi_v3_error_model_switch_and_active_branch() -> None:
    lines = [
        {
            "type": "session",
            "version": 3,
            "id": "pi-branch-1",
            "timestamp": "2026-11-19T04:10:41.463Z",
            "cwd": r"C:\projet\demo",
        },
        {
            "type": "model_change",
            "id": "m1",
            "parentId": None,
            "timestamp": "2026-11-19T04:10:41.699Z",
            "provider": "anthropic",
            "modelId": "claude-opus-5-5",
        },
        {
            "type": "message",
            "id": "u1",
            "parentId": "m1",
            "timestamp": "2026-11-19T04:10:59.746Z",
            "message": {"role": "user", "content": "第一次提问", "timestamp": 1795061459744},
        },
        {
            "type": "message",
            "id": "a-err",
            "parentId": "u1",
            "timestamp": "2026-11-19T04:11:00.578Z",
            "message": {
                "role": "assistant",
                "model": "claude-opus-5-5",
                "content": [],
                "usage": {
                    "input": 0,
                    "output": 0,
                    "cacheRead": 0,
                    "cacheWrite": 0,
                    "totalTokens": 0,
                },
                "stopReason": "error",
                "errorMessage": '403 {"error":{"type":"forbidden"}}',
                "timestamp": 1795061459767,
                "durationMs": 810,
            },
        },
        # 被放弃的分支：不在最后一条记录回溯到根的路径上
        {
            "type": "message",
            "id": "u-alt",
            "parentId": "a-err",
            "timestamp": "2026-11-19T04:11:30.000Z",
            "message": {
                "role": "user",
                "content": "被放弃的提问",
                "timestamp": 1795061490000,
            },
        },
        {
            "type": "message",
            "id": "a-alt",
            "parentId": "u-alt",
            "timestamp": "2026-11-19T04:11:31.000Z",
            "message": {
                "role": "assistant",
                "model": "deepseek-flash",
                "content": [{"type": "text", "text": "被放弃的回答"}],
                "usage": {"input": 10, "output": 5, "totalTokens": 15},
                "stopReason": "stop",
                "timestamp": 1795061490000,
            },
        },
        # 活动分支
        {
            "type": "model_change",
            "id": "m2",
            "parentId": "a-err",
            "timestamp": "2026-11-19T04:11:46.865Z",
            "provider": "deepseek",
            "modelId": "deepseek-flash",
        },
        {
            "type": "message",
            "id": "u2",
            "parentId": "m2",
            "timestamp": "2026-11-19T04:11:51.526Z",
            "message": {"role": "user", "content": "重新提问", "timestamp": 1795061511525},
        },
        {
            "type": "message",
            "id": "a2",
            "parentId": "u2",
            "timestamp": "2026-11-19T04:11:53.000Z",
            "message": {
                "role": "assistant",
                "model": "deepseek-flash",
                "content": [
                    {
                        "type": "toolCall",
                        "id": "call_x",
                        "name": "bash",
                        "arguments": {"command": "ls"},
                    }
                ],
                "usage": {"input": 50, "output": 10, "totalTokens": 60},
                "stopReason": "toolUse",
                "timestamp": 1795061512000,
                "durationMs": 1000,
            },
        },
        {
            "type": "message",
            "id": "r2",
            "parentId": "a2",
            "timestamp": "2026-11-19T04:11:53.200Z",
            "message": {
                "role": "toolResult",
                "toolCallId": "call_x",
                "toolName": "bash",
                "content": [{"type": "text", "text": "exit 1"}],
                "isError": True,
                "timestamp": 1795061513200,
            },
        },
        {
            "type": "message",
            "id": "a3",
            "parentId": "r2",
            "timestamp": "2026-11-19T04:11:54.500Z",
            "message": {
                "role": "assistant",
                "model": "deepseek-flash",
                "content": [{"type": "text", "text": "修复完成"}],
                "usage": {"input": 60, "output": 15, "totalTokens": 75},
                "stopReason": "stop",
                "timestamp": 1795061514000,
                "durationMs": 500,
            },
        },
        {
            "type": "session_info",
            "id": "info",
            "parentId": "a3",
            "timestamp": "2026-11-19T04:11:55.000Z",
            "name": "Pi 错误示例",
        },
    ]
    raw = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines).encode("utf-8")

    dataset = dsh_converter.convert_bytes(raw, "pi-session.jsonl")

    assert dataset["workspaces"][0]["name"] == "demo"
    session = dataset["sessions"][0]
    assert session["title"] == "Pi 错误示例"
    assert session["model"] == "deepseek-flash"
    # 中途 403 与工具失败已被后续重试恢复，末次调用成功 -> 会话最终成功
    assert session["status"] == "success"
    assert session["calls"][-1]["status"] == "success"
    assert session["endTime"] == "2026-11-19T12:11:54.500+08:00"
    assert session["totalDurationMs"] == 54756
    assert [round_item["round"] for round_item in session["rounds"]] == [1, 2]
    assert [len(round_item["callIds"]) for round_item in session["rounds"]] == [2, 4]

    types = [call["type"] for call in session["calls"]]
    assert types == ["user", "llm", "user", "llm", "tool", "llm"]
    summaries = [call["summary"] for call in session["calls"]]
    assert "被放弃的提问" not in summaries
    assert "被放弃的回答" not in summaries

    error_llm = session["calls"][1]
    assert error_llm["name"] == "claude-opus-5-5"
    assert error_llm["status"] == "error"
    assert error_llm["error"]["code"] == "HTTP_403"
    tool_call = session["calls"][4]
    assert tool_call["name"] == "bash"
    assert tool_call["status"] == "error"
    assert tool_call["error"]["code"] == "TOOL_CALL_FAILED"
    assert tool_call["parentId"] == session["calls"][3]["id"]
    assert tool_call["durationMs"] == 200


def test_convert_pi_v3_unresolved_tool_cancelled_and_raw_limit_zero() -> None:
    lines = [
        {
            "type": "session",
            "version": 3,
            "id": "pi-tools-1",
            "timestamp": "2026-11-19T04:10:41.463Z",
            "cwd": r"C:\projet\demo",
        },
        {
            "type": "message",
            "id": "u1",
            "parentId": None,
            "timestamp": "2026-11-19T04:10:42.000Z",
            "message": {
                "role": "user",
                "content": "并行调用两个工具",
                "timestamp": 1795061442000,
            },
        },
        {
            "type": "message",
            "id": "a1",
            "parentId": "u1",
            "timestamp": "2026-11-19T04:10:43.000Z",
            "message": {
                "role": "assistant",
                "model": "deepseek-flash",
                "content": [
                    {
                        "type": "toolCall",
                        "id": "c1",
                        "name": "read",
                        "arguments": {"path": "a.py"},
                    },
                    {
                        "type": "toolCall",
                        "id": "c2",
                        "name": "bash",
                        "arguments": {"command": "ls"},
                    },
                ],
                "usage": {"input": 10, "output": 5, "totalTokens": 15},
                "stopReason": "toolUse",
                "timestamp": 1795061442000,
            },
        },
        {
            "type": "message",
            "id": "r1",
            "parentId": "a1",
            "timestamp": "2026-11-19T04:10:43.100Z",
            "message": {
                "role": "toolResult",
                "toolCallId": "c1",
                "toolName": "read",
                "content": [{"type": "text", "text": "ok"}],
                "isError": False,
                "timestamp": 1795061443100,
            },
        },
    ]
    raw = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines).encode("utf-8")

    dataset = dsh_converter.convert_bytes(raw, "pi-tools.jsonl", raw_limit=0)

    session = dataset["sessions"][0]
    calls = session["calls"]
    assert [call["type"] for call in calls] == ["user", "llm", "tool", "tool"]
    assert calls[2]["status"] == "success"
    assert calls[3]["status"] == "cancelled"
    assert calls[3]["summary"] == "bash ls"
    assert calls[2]["parentId"] == calls[1]["id"]
    assert calls[3]["parentId"] == calls[1]["id"]
    assert all("raw" not in call for call in calls)
    assert session["status"] == "cancelled"


def test_convert_pi_v3_header_only_does_not_crash() -> None:
    raw = (
        json.dumps(
            {
                "type": "session",
                "version": 3,
                "id": "pi-empty-1",
                "timestamp": "2026-11-19T04:10:41.463Z",
                "cwd": r"C:\projet\demo",
            }
        )
        + "\n"
    ).encode("utf-8")

    dataset = dsh_converter.convert_bytes(raw, "empty.jsonl")

    session = dataset["sessions"][0]
    assert session["agent"] == "pi"
    assert session["status"] == "success"
    assert session["startTime"] == "2026-11-19T12:10:41.463+08:00"
    assert len(session["calls"]) == 1
    call = session["calls"][0]
    assert call["type"] == "system"
    assert call["summary"] == "会话无可用事件"


# ---------- Qoder transcript 转换测试 ----------


def test_convert_qoder_transcript_maps_messages_and_tools() -> None:
    raw = make_qoder_log_bytes()

    dataset = dsh_converter.convert_bytes(raw, f"{QODER_SID}.jsonl")

    assert len(dataset["workspaces"]) == 1
    assert dataset["workspaces"][0]["name"] == "qoder-demo"
    assert dataset["workspaces"][0]["id"].startswith("ws-qoder-")
    session = dataset["sessions"][0]
    assert session["id"] == QODER_SID
    assert session["title"] == "排查支付回调超时"
    assert session["agent"] == "qoder"
    assert session["model"] == "auto"
    assert session["status"] == "success"
    assert session["startTime"] == "2026-12-23T12:07:09.570+08:00"
    assert session["endTime"] == "2026-12-23T12:07:25.000+08:00"
    assert session["totalDurationMs"] == 15430
    assert len(session["rounds"]) == 1
    assert session["rounds"][0]["callIds"] == [call["id"] for call in session["calls"]]

    types = [call["type"] for call in session["calls"]]
    assert types == ["user", "llm", "tool", "llm", "tool", "tool", "llm"]
    user_call, llm1, tool1, llm2, tool2, tool3, final_llm = session["calls"]

    assert user_call["summary"] == "排查支付回调超时"
    assert user_call["round"] == 1
    assert "turn" not in user_call

    # thinking + text + tool_use 合并为同一次模型响应（message.id 相同）
    assert llm1["name"] == "auto"
    assert llm1["summary"] == "我先查看 pay_callback.py"
    assert llm1["preview"] == "我先查看 pay_callback.py"
    assert llm1["durationMs"] == 2876
    assert llm1["tokenUsage"] == {"input": 160, "output": 20, "total": 180}
    assert "thinking" not in llm1["summary"]

    assert tool1["name"] == "Bash"
    assert tool1["summary"] == "Bash pwd && ls"
    assert tool1["parentId"] == llm1["id"]
    assert tool1["status"] == "success"
    assert tool1["durationMs"] == 217
    assert tool1["preview"] == "/workspace\nPython 3.14.7"

    # 并行工具：tool_use 分属两条 assistant 条目但同属一次响应；兄弟结果按 tool_use_id 补回
    assert llm2["summary"] == "模型发起工具调用"
    assert "tokenUsage" not in llm2
    assert llm2["durationMs"] == 10049
    assert tool2["name"] == "Read"
    assert tool2["summary"] == "Read pay_callback.py"
    assert tool2["parentId"] == llm2["id"]
    assert tool2["durationMs"] == 398
    assert "[图片]" in tool2["preview"]
    assert "base64" not in json.dumps(tool2["raw"], ensure_ascii=False)
    assert tool3["name"] == "Bash"
    assert tool3["parentId"] == llm2["id"]
    assert tool3["status"] == "success"
    assert tool3["durationMs"] == 488

    assert final_llm["summary"] == "已定位问题"
    assert final_llm["parentId"] is None
    assert final_llm["durationMs"] == 1800
    assert final_llm["tokenUsage"] == {"input": 120, "output": 30, "total": 150}

    # 附件、注入的 skill 正文与被放弃的分支都不应出现
    summaries = [call["summary"] for call in session["calls"]]
    assert not any("被放弃" in text for text in summaries)
    assert not any("Image generation" in text for text in summaries)
    assert not any("skill 列表" in text for text in summaries)
    names = [call["name"] for call in session["calls"]]
    assert "session" not in names


def test_convert_qoder_error_cancel_rounds_and_unknown_result() -> None:
    sid = "qoder-err-1"
    cwd = r"C:\projet\qoder-err"
    base = {"sessionId": sid, "cwd": cwd, "isSidechain": False}

    def user(uuid: str, parent: str | None, ts: str, content: object, **extra: object) -> dict:
        return {
            "type": "user",
            "uuid": uuid,
            "parentUuid": parent,
            "timestamp": ts,
            "message": {"role": "user", "content": content},
            **base,
            **extra,
        }

    def bot(
        uuid: str,
        parent: str | None,
        ts: str,
        message_id: str,
        content: list[dict],
        stop_reason: str | None = None,
    ) -> dict:
        return {
            "type": "assistant",
            "uuid": uuid,
            "parentUuid": parent,
            "timestamp": ts,
            "message": {
                "id": message_id,
                "role": "assistant",
                "model": "auto",
                "stop_reason": stop_reason,
                "content": content,
            },
            **base,
        }

    def leaf(leaf_uuid: str, ts_ms: int) -> dict:
        return {
            "type": "active-leaf",
            "sessionId": sid,
            "leafUuid": leaf_uuid,
            "explicit": False,
            "timestamp": ts_ms,
        }

    lines = [
        {"type": "workspace-directories", "sessionId": sid, "directories": [cwd]},
        {
            "type": "runtime-config",
            "sessionId": sid,
            "model": "auto",
            "timestamp": 1797998400000,
        },
        user("u1", None, "2026-12-23T04:00:00.000Z", "第一次提问", origin={"kind": "human"}),
        bot(
            "a1",
            "u1",
            "2026-12-23T04:00:01.000Z",
            "m1",
            [{"type": "tool_use", "id": "call_x", "name": "Bash", "input": {"command": "ls"}}],
            stop_reason="tool_use",
        ),
        leaf("a1", 1),
        user(
            "r1",
            "a1",
            "2026-12-23T04:00:02.000Z",
            [{"type": "tool_result", "tool_use_id": "call_x", "content": "boom"}],
            sourceToolAssistantUUID="a1",
            toolUseResult={"kind": "completed", "exitCode": 1, "stdout": "", "stderr": "boom"},
        ),
        leaf("r1", 2),
        # 未知 tool_use_id 的结果条目应被忽略
        user(
            "orphan",
            "r1",
            "2026-12-23T04:00:03.000Z",
            [{"type": "tool_result", "tool_use_id": "call_missing", "content": "忽略"}],
        ),
        user("u2", "orphan", "2026-12-23T04:00:10.000Z", "重新提问", origin={"kind": "human"}),
        bot(
            "a2y",
            "u2",
            "2026-12-23T04:00:11.000Z",
            "m2",
            [{"type": "tool_use", "id": "call_y", "name": "Read", "input": {"file_path": "a.py"}}],
        ),
        bot(
            "a2z",
            "a2y",
            "2026-12-23T04:00:11.000Z",
            "m2",
            [{"type": "tool_use", "id": "call_z", "name": "Bash", "input": {"command": "ls"}}],
            stop_reason="tool_use",
        ),
        leaf("a2z", 3),
        user(
            "ry",
            "a2y",
            "2026-12-23T04:00:11.500Z",
            [{"type": "tool_result", "tool_use_id": "call_y", "content": "ok"}],
            sourceToolAssistantUUID="a2y",
            toolUseResult={"type": "file", "file": {}},
        ),
    ]
    raw = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines).encode("utf-8")

    dataset = dsh_converter.convert_bytes(raw, "renamed.jsonl", raw_limit=0)

    session = dataset["sessions"][0]
    assert session["id"] == sid
    # 末次调用为未收到结果的挂起工具调用（cancelled）-> 会话 cancelled；中间工具失败仍保留 error
    assert session["status"] == "cancelled"
    assert session["calls"][-1]["status"] == "cancelled"
    assert [round_item["round"] for round_item in session["rounds"]] == [1, 2]
    assert [len(round_item["callIds"]) for round_item in session["rounds"]] == [3, 4]
    calls = session["calls"]
    assert [call["type"] for call in calls] == [
        "user",
        "llm",
        "tool",
        "user",
        "llm",
        "tool",
        "tool",
    ]
    error_tool = calls[2]
    assert error_tool["status"] == "error"
    assert error_tool["error"]["code"] == "TOOL_CALL_FAILED"
    assert error_tool["parentId"] == calls[1]["id"]
    assert calls[5]["name"] == "Read"
    assert calls[5]["status"] == "success"
    assert calls[6]["name"] == "Bash"
    assert calls[6]["status"] == "cancelled"
    assert calls[6]["parentId"] == calls[4]["id"]
    assert all("raw" not in call for call in calls)


def test_convert_qoder_metadata_only_uses_placeholder_and_session_id() -> None:
    sid = "qoder-empty-1"
    raw = (
        json.dumps(
            {
                "type": "workspace-directories",
                "sessionId": sid,
                "directories": [r"C:\projet\demo"],
            }
        )
        + "\n"
        + json.dumps(
            {
                "type": "runtime-config",
                "sessionId": sid,
                "model": "gpt-5-qoder",
                "timestamp": 1797998829293,
            }
        )
        + "\n"
    ).encode("utf-8")

    dataset = dsh_converter.convert_bytes(raw, "anything.jsonl")

    assert dataset["workspaces"][0]["name"] == "demo"
    session = dataset["sessions"][0]
    assert session["id"] == sid
    assert session["agent"] == "qoder"
    assert session["model"] == "gpt-5-qoder"
    assert session["status"] == "success"
    assert session["startTime"] == "2026-12-23T12:07:09.293+08:00"
    assert len(session["calls"]) == 1
    assert session["calls"][0]["type"] == "system"
    assert session["calls"][0]["summary"] == "会话无可用事件"


# ---------- Codex rollout 转换测试 ----------


def test_convert_codex_rollout_maps_messages_and_tools() -> None:
    raw = make_codex_log_bytes()

    dataset = dsh_converter.convert_bytes(
        raw, f"rollout-2026-12-23T14-11-23-{CODEX_SID}.jsonl"
    )

    assert len(dataset["workspaces"]) == 1
    assert dataset["workspaces"][0]["name"] == "codex-demo"
    assert dataset["workspaces"][0]["id"].startswith("ws-codex-")
    session = dataset["sessions"][0]
    assert session["id"] == CODEX_SID
    assert session["title"] == "排查支付回调超时 [图片]"
    assert session["agent"] == "codex"
    assert session["model"] == "deepseek-flash"
    # 中途工具失败后经后续重试恢复，末次 llm 调用成功 -> 会话最终成功
    assert session["status"] == "success"
    assert session["calls"][-1]["status"] == "success"
    assert session["startTime"] == "2026-12-23T14:11:31.010+08:00"
    assert session["endTime"] == "2026-12-23T14:11:40.500+08:00"
    assert session["totalDurationMs"] == 9490
    assert len(session["rounds"]) == 1
    assert session["rounds"][0]["callIds"] == [call["id"] for call in session["calls"]]

    types = [call["type"] for call in session["calls"]]
    assert types == ["user", "llm", "tool", "llm", "tool", "llm", "tool", "llm"]
    user_call, llm1, tool1, llm2, tool2, llm3, tool3, final_llm = session["calls"]
    assert [call.get("turn") for call in session["calls"]] == [None, 1, 1, 2, 2, 3, 3, 4]

    assert user_call["summary"] == "排查支付回调超时 [图片]"
    assert user_call["preview"] == "排查支付回调超时\n\n\n[图片]"
    assert user_call["round"] == 1
    # raw 保留原始 payload（含附件说明），但摘要 / 预览已去掉前缀与 <image> 标签
    assert "## My request" in json.dumps(user_call["raw"], ensure_ascii=False)
    assert "## My request" not in user_call["preview"]
    assert "<image" not in user_call["preview"]
    assert "base64" not in json.dumps(user_call["raw"], ensure_ascii=False)
    assert {"type": "input_image", "image_url": "[图片]"} in user_call["raw"]["content"]

    # reasoning / assistant message / custom_tool_call 归并为同一次模型响应
    assert llm1["name"] == "deepseek-flash"
    assert llm1["summary"] == "我先查看 pay_callback.py"
    assert llm1["preview"] == "我先查看 pay_callback.py"
    assert llm1["parentId"] is None
    assert llm1["durationMs"] == 1890
    assert llm1["tokenUsage"] == {"input": 100, "output": 20, "total": 120}
    assert llm1["raw"]["message"]["phase"] == "commentary"
    assert "先读日志再动手" not in json.dumps(llm1["raw"], ensure_ascii=False)

    assert tool1["name"] == "exec"
    assert tool1["summary"] == (
        'exec const r = await tools.exec_command({cmd:"type pay_callback.py"});'
    )
    assert tool1["parentId"] == llm1["id"]
    assert tool1["status"] == "success"
    assert tool1["durationMs"] == 1100
    assert tool1["preview"].startswith("Script completed")
    assert tool1["raw"]["arguments"] == (
        'const r = await tools.exec_command({cmd:"type pay_callback.py"});\ntext(r);'
    )

    assert llm2["summary"] == "支付回调日志显示超时"
    assert llm2["durationMs"] == 1800
    assert llm2["tokenUsage"] == {"input": 200, "output": 30, "total": 230}

    # custom_tool_call_output 首行 Script failed -> 工具失败
    assert tool2["name"] == "exec"
    assert tool2["parentId"] == llm2["id"]
    assert tool2["status"] == "error"
    assert tool2["error"] == {
        "code": "TOOL_CALL_FAILED",
        "message": "Script failed Wall time 0.1 seconds Output: Error: timeout",
    }
    assert tool2["durationMs"] == 1200

    # 仅含工具调用的响应仍生成 llm 调用，摘要兜底为「模型发起工具调用」
    assert llm3["summary"] == "模型发起工具调用"
    assert "preview" not in llm3
    assert "message" not in llm3["raw"]
    assert llm3["durationMs"] == 1000
    assert llm3["tokenUsage"] == {"input": 260, "output": 10, "total": 270}
    assert tool3["parentId"] == llm3["id"]
    assert tool3["status"] == "success"
    assert tool3["durationMs"] == 1000

    assert final_llm["summary"] == "已定位问题：连接池耗尽"
    assert final_llm["durationMs"] == 1500
    assert final_llm["tokenUsage"] == {"input": 300, "output": 40, "total": 340}

    # developer / environment_context 注入、item_completed 重复条目与 reasoning 正文都不应出现
    summaries = [call["summary"] for call in session["calls"]]
    assert not any("IGNORE" in text for text in summaries)
    assert not any("先读日志再动手" in text for text in summaries)


def test_convert_codex_multi_round_token_count_fallback_and_cancel() -> None:
    sid = "codex-fallback-id"
    cwd = r"C:\projet\codex-fallback"

    def item(ts: str, payload: dict) -> dict:
        return {"timestamp": ts, "type": "response_item", "payload": payload}

    def user_msg(ts: str, text: str) -> dict:
        return item(
            ts,
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]},
        )

    def assistant_msg(ts: str, text: str) -> dict:
        return item(
            ts,
            {
                "type": "message",
                "role": "assistant",
                "content": [{"type": "output_text", "text": text}],
            },
        )

    def function_call(ts: str, call_id: str, name: str, arguments: str) -> dict:
        return item(
            ts,
            {
                "type": "function_call",
                "call_id": call_id,
                "name": name,
                "arguments": arguments,
            },
        )

    def function_output(ts: str, call_id: str, output: str, **extra: object) -> dict:
        return item(
            ts,
            {"type": "function_call_output", "call_id": call_id, "output": output, **extra},
        )

    lines = [
        {
            "timestamp": "2026-12-23T04:00:00.100Z",
            "ordinal": 0,
            "type": "session_meta",
            "payload": {"id": sid, "timestamp": "2026-12-23T04:00:00.000Z", "cwd": cwd},
        },
        {
            "timestamp": "2026-12-23T04:00:00.200Z",
            "type": "turn_context",
            "payload": {"model": "gpt-5-codex"},
        },
        user_msg("2026-12-23T04:00:00.300Z", "第一次提问"),
        assistant_msg("2026-12-23T04:00:01.000Z", "第一次响应"),
        function_call("2026-12-23T04:00:01.100Z", "fc_1", "shell", '{"command": "ls -la"}'),
        # 只有 event_msg token_count（没有 token_usage_record）：回退取 last_token_usage
        {
            "timestamp": "2026-12-23T04:00:01.200Z",
            "type": "event_msg",
            "payload": {
                "type": "token_count",
                "info": {
                    "last_token_usage": {
                        "input_tokens": 50,
                        "output_tokens": 5,
                        "total_tokens": 55,
                    }
                },
            },
        },
        function_output(
            "2026-12-23T04:00:02.000Z",
            "fc_1",
            "failed to list",
            metadata={"exit_code": 1},
        ),
        user_msg("2026-12-23T04:00:05.000Z", "重新提问"),
        assistant_msg("2026-12-23T04:00:06.000Z", "第二次响应"),
        function_call("2026-12-23T04:00:06.100Z", "fc_2", "shell", '{"command": "pwd"}'),
        {
            "timestamp": "2026-12-23T04:00:07.000Z",
            "type": "event_msg",
            "payload": {"type": "task_complete"},
        },
    ]
    raw = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines).encode("utf-8")

    dataset = dsh_converter.convert_bytes(raw, "renamed.jsonl", raw_limit=0)

    assert dataset["workspaces"][0]["name"] == "codex-fallback"
    assert dataset["workspaces"][0]["id"].startswith("ws-codex-")
    session = dataset["sessions"][0]
    assert session["id"] == sid
    assert session["agent"] == "codex"
    assert session["model"] == "gpt-5-codex"
    # 末次调用 fc_2 无输出被标记为 cancelled -> 会话 cancelled；上一轮工具失败仍保留 error
    assert session["status"] == "cancelled"
    assert session["calls"][-1]["status"] == "cancelled"
    assert [round_item["round"] for round_item in session["rounds"]] == [1, 2]
    assert [len(round_item["callIds"]) for round_item in session["rounds"]] == [3, 3]
    calls = session["calls"]
    assert [call["type"] for call in calls] == ["user", "llm", "tool", "user", "llm", "tool"]

    llm1, tool1, llm2, tool2 = calls[1], calls[2], calls[4], calls[5]
    assert llm1["summary"] == "第一次响应"
    assert llm1["durationMs"] == 800
    assert llm1["tokenUsage"] == {"input": 50, "output": 5, "total": 55}
    assert tool1["name"] == "shell"
    assert tool1["summary"] == "shell ls -la"
    assert tool1["parentId"] == llm1["id"]
    assert tool1["status"] == "error"
    assert tool1["error"]["code"] == "TOOL_CALL_FAILED"
    assert tool1["durationMs"] == 900

    assert llm2["summary"] == "第二次响应"
    assert llm2["durationMs"] == 1100
    assert "tokenUsage" not in llm2
    # 没有输出的工具调用收尾标记为 cancelled
    assert tool2["parentId"] == llm2["id"]
    assert tool2["status"] == "cancelled"
    assert tool2["durationMs"] == 900
    assert all("raw" not in call for call in calls)


def test_convert_codex_metadata_only_uses_placeholder_and_session_id() -> None:
    sid = "codex-empty-1"
    lines = [
        {
            "timestamp": "2026-12-23T06:11:30.000Z",
            "ordinal": 0,
            "type": "session_meta",
            "payload": {
                "session_id": sid,
                "timestamp": "2026-12-23T06:11:23.792Z",
                "cwd": r"C:\projet\codex-empty",
            },
        },
        {
            "timestamp": "2026-12-23T06:11:30.100Z",
            "type": "turn_context",
            "payload": {"model": "gpt-5-codex"},
        },
    ]
    raw = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines).encode("utf-8")

    dataset = dsh_converter.convert_bytes(raw, "anything.jsonl")

    assert dataset["workspaces"][0]["name"] == "codex-empty"
    session = dataset["sessions"][0]
    assert session["id"] == sid
    assert session["agent"] == "codex"
    assert session["model"] == "gpt-5-codex"
    assert session["status"] == "success"
    assert session["startTime"] == "2026-12-23T14:11:23.792+08:00"
    assert len(session["calls"]) == 1
    assert session["calls"][0]["type"] == "system"
    assert session["calls"][0]["summary"] == "会话无可用事件"


# ---------- 端点测试 ----------


def test_convert_endpoint_jsonl_imports_dataset(client: TestClient) -> None:
    response = post_log(client, make_log_bytes(), "session.v4.jsonl")

    assert response.status_code == 201
    body = response.json()
    assert body["importedCount"] == 1
    assert body["importedSessionIds"] == ["session-demo-1"]
    assert body["dataset"]["schemaVersion"] == "1.0"
    assert body["dataset"]["sessions"][0]["calls"]

    dataset_response = client.get("/api/v1/dataset")
    assert dataset_response.status_code == 200
    sessions = dataset_response.json()["sessions"]
    imported = next(item for item in sessions if item["id"] == "session-demo-1")
    assert imported["source"] == "imported"
    assert imported["title"] == "排查支付回调超时"


def test_convert_endpoint_pi_jsonl_imports_dataset(client: TestClient) -> None:
    filename = "2026-11-19T04-10-41-463Z_01a1f1ff-e3b6-71d2-8436-9f5ad531c2f3.jsonl"
    response = post_log(client, make_pi_log_bytes(), filename)

    assert response.status_code == 201
    body = response.json()
    assert body["importedCount"] == 1
    assert body["importedSessionIds"] == ["01a1f1ff-e3b6-71d2-8436-9f5ad531c2f3"]
    dataset = body["dataset"]
    assert dataset["workspaces"][0]["id"].startswith("ws-pi-")
    assert dataset["workspaces"][0]["name"] == "pi-ltm"
    assert dataset["sessions"][0]["agent"] == "pi"
    assert [call["type"] for call in dataset["sessions"][0]["calls"]] == [
        "user",
        "llm",
        "tool",
        "llm",
    ]

    dataset_response = client.get("/api/v1/dataset")
    assert dataset_response.status_code == 200
    imported = next(
        item
        for item in dataset_response.json()["sessions"]
        if item["id"] == "01a1f1ff-e3b6-71d2-8436-9f5ad531c2f3"
    )
    assert imported["source"] == "imported"
    assert imported["agent"] == "pi"


def test_convert_endpoint_qoder_jsonl_imports_dataset(client: TestClient) -> None:
    response = post_log(client, make_qoder_log_bytes(), f"{QODER_SID}.jsonl")

    assert response.status_code == 201
    body = response.json()
    assert body["importedCount"] == 1
    assert body["importedSessionIds"] == [QODER_SID]
    dataset = body["dataset"]
    assert dataset["workspaces"][0]["id"].startswith("ws-qoder-")
    assert dataset["workspaces"][0]["name"] == "qoder-demo"
    assert dataset["sessions"][0]["agent"] == "qoder"
    assert [call["type"] for call in dataset["sessions"][0]["calls"]] == [
        "user",
        "llm",
        "tool",
        "llm",
        "tool",
        "tool",
        "llm",
    ]

    dataset_response = client.get("/api/v1/dataset")
    assert dataset_response.status_code == 200
    imported = next(
        item for item in dataset_response.json()["sessions"] if item["id"] == QODER_SID
    )
    assert imported["source"] == "imported"
    assert imported["agent"] == "qoder"


def test_convert_endpoint_codex_jsonl_imports_dataset(client: TestClient) -> None:
    filename = f"rollout-2026-12-23T14-11-23-{CODEX_SID}.jsonl"
    response = post_log(client, make_codex_log_bytes(), filename)

    assert response.status_code == 201
    body = response.json()
    assert body["importedCount"] == 1
    assert body["importedSessionIds"] == [CODEX_SID]
    dataset = body["dataset"]
    assert dataset["workspaces"][0]["id"].startswith("ws-codex-")
    assert dataset["workspaces"][0]["name"] == "codex-demo"
    assert dataset["sessions"][0]["agent"] == "codex"
    assert [call["type"] for call in dataset["sessions"][0]["calls"]] == [
        "user",
        "llm",
        "tool",
        "llm",
        "tool",
        "llm",
        "tool",
        "llm",
    ]

    dataset_response = client.get("/api/v1/dataset")
    assert dataset_response.status_code == 200
    imported = next(
        item for item in dataset_response.json()["sessions"] if item["id"] == CODEX_SID
    )
    assert imported["source"] == "imported"
    assert imported["agent"] == "codex"


def test_convert_endpoint_zip_imports_all_sessions(client: TestClient) -> None:
    zip_bytes = make_zip(
        {
            "dsh-session/sessions/--slug--/session-demo-1/session.v4.jsonl": make_log_bytes(),
            "dsh-session/sessions/--slug--/session-sub-2/session.v4.jsonl": make_log_bytes(
                session_id="session-sub-2", title="子会话"
            ),
            "dsh-session/attachments/readme.txt": b"ignore me",
        }
    )

    response = post_log(client, zip_bytes, "dsh-session-session-demo-1.zip")

    assert response.status_code == 201
    body = response.json()
    assert body["importedCount"] == 2
    assert set(body["importedSessionIds"]) == {"session-demo-1", "session-sub-2"}
    assert len(body["dataset"]["sessions"]) == 2


def test_convert_endpoint_duplicate_id_is_auto_renamed(client: TestClient) -> None:
    first = post_log(client, make_log_bytes(), "session.v4.jsonl")
    second = post_log(client, make_log_bytes(), "session.v4.jsonl")

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["importedSessionIds"] == ["session-demo-1-2"]


def test_convert_endpoint_rejects_invalid_log(client: TestClient) -> None:
    response = post_log(client, b"hello world\n", "session.v4.jsonl")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "CONVERSION_FAILED"


def test_convert_endpoint_rejects_zip_without_logs(client: TestClient) -> None:
    zip_bytes = make_zip({"readme.txt": b"nothing here"})

    response = post_log(client, zip_bytes, "logs.zip")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "CONVERSION_FAILED"


def test_convert_endpoint_rejects_empty_body(client: TestClient) -> None:
    response = post_log(client, b"", "session.v4.jsonl")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "CONVERSION_FAILED"


def test_convert_endpoint_rejects_oversized_body(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "max_convert_bytes", 1024 * 1024)

    response = post_log(client, b"x" * (1024 * 1024 + 1), "session.v4.jsonl")

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
