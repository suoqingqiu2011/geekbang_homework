"""工具定义与 ToolSpec 装配：10 个工具、前置检查与默认值推导。"""

from __future__ import annotations

import inspect
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

from smolagents.tools import Tool

from contracts import AUXILIARY_EVIDENCE_KINDS, ActionRequest, RiskClass
from gate import ToolSpec
from policy import HarnessPolicy
from sandbox import Sandbox

if TYPE_CHECKING:
    from runtime import ToolRuntime


class _HarnessTool(Tool):
    output_type = "string"

    def __init__(self, runtime: "ToolRuntime") -> None:
        self.runtime = runtime
        super().__init__()

    def _call(self, arguments: dict[str, Any]) -> str:
        return self.runtime.invoke(self.name, arguments)


class ListFilesTool(_HarnessTool):
    name = "list_files"
    description = "列出工作区内的文件（相对路径）。"
    inputs = {
        "path": {"type": "string", "description": "要列出的目录，默认工作区根目录", "nullable": True},
        "max_entries": {"type": "integer", "description": "最多返回条目数，默认 50", "nullable": True},
    }

    def forward(self, path: str = ".", max_entries: int = 50) -> str:
        return self._call({"path": path, "max_entries": max_entries})


class SearchCodeTool(_HarnessTool):
    name = "search_code"
    description = "在工作区文本文件中按正则搜索。"
    inputs = {
        "pattern": {"type": "string", "description": "正则表达式"},
        "path": {"type": "string", "description": "搜索起点，默认工作区根目录", "nullable": True},
    }

    def forward(self, pattern: str, path: str = ".") -> str:
        return self._call({"pattern": pattern, "path": path})


class ReadFileTool(_HarnessTool):
    name = "read_file"
    description = "读取工作区文件的行内容。"
    inputs = {
        "path": {"type": "string", "description": "相对工作区的文件路径"},
        "start_line": {"type": "integer", "description": "起始行号，从 1 开始", "nullable": True},
        "max_lines": {"type": "integer", "description": "最多读取行数，默认 200", "nullable": True},
    }

    def forward(self, path: str, start_line: int = 1, max_lines: int = 200) -> str:
        return self._call({"path": path, "start_line": start_line, "max_lines": max_lines})


class InspectWorkspaceTool(_HarnessTool):
    name = "inspect_workspace"
    description = "查看工区指纹、预算、写入/测试意图、证据与审批摘要。"
    inputs: dict[str, Any] = {}

    def forward(self) -> str:
        return self._call({})


class WriteFileTool(_HarnessTool):
    name = "write_file"
    description = "写入文件（需要审批；原子替换）。"
    inputs = {
        "path": {"type": "string", "description": "相对工作区的文件路径"},
        "content": {"type": "string", "description": "完整文件内容"},
    }

    def forward(self, path: str, content: str) -> str:
        return self._call({"path": path, "content": content})


class ApplyPatchTool(_HarnessTool):
    name = "apply_patch"
    description = "替换文件中唯一匹配的一段文本（需要审批；原子替换）。"
    inputs = {
        "path": {"type": "string", "description": "相对工作区的文件路径"},
        "old_text": {"type": "string", "description": "要替换的原文片段，必须唯一匹配"},
        "new_text": {"type": "string", "description": "替换后的新文本"},
    }

    def forward(self, path: str, old_text: str, new_text: str) -> str:
        return self._call({"path": path, "old_text": old_text, "new_text": new_text})


class RunTestTool(_HarnessTool):
    name = "run_test"
    description = "运行配置内的测试套件（target/boundary/regression）。"
    inputs = {"scope": {"type": "string", "description": "测试范围：target/boundary/regression"}}

    def forward(self, scope: str) -> str:
        return self._call({"scope": scope})


class RecordEvidenceTool(_HarnessTool):
    name = "record_evidence"
    description = "记录一条带 scope 的辅助证据（kind 仅限 note/finding/check；验收证据只能由 run_test 产生）。"
    inputs = {
        "scope": {"type": "string", "description": "证据范围：target/boundary/regression"},
        "summary": {"type": "string", "description": "证据摘要"},
        "kind": {"type": "string", "description": "辅助证据类型：note/finding/check，默认 note", "nullable": True},
        "ok": {"type": "boolean", "description": "该证据是否通过，默认 true", "nullable": True},
    }

    def forward(self, scope: str, summary: str, kind: str = "note", ok: bool = True) -> str:
        return self._call({"scope": scope, "summary": summary, "kind": kind, "ok": ok})


class UpdatePlanTool(_HarnessTool):
    name = "update_plan"
    description = "提交或更新当前任务的执行计划（有序步骤列表），计划会写入状态与 Checkpoint。"
    inputs = {"items": {"type": "array", "description": "有序计划条目列表，每条为一个步骤"}}

    def forward(self, items: list) -> str:
        return self._call({"items": items})


class FinalAnswerTool(_HarnessTool):
    name = "final_answer"
    description = "提交最终答案；必须满足完成契约。"
    inputs = {"answer": {"type": "string", "description": "最终答案"}}

    def forward(self, answer: str) -> str:
        return self._call({"answer": answer})


def build_tools(runtime: "ToolRuntime") -> list[Tool]:
    return [
        ListFilesTool(runtime),
        SearchCodeTool(runtime),
        ReadFileTool(runtime),
        InspectWorkspaceTool(runtime),
        WriteFileTool(runtime),
        ApplyPatchTool(runtime),
        RunTestTool(runtime),
        RecordEvidenceTool(runtime),
        UpdatePlanTool(runtime),
        FinalAnswerTool(runtime),
    ]


def _pre_read(request: ActionRequest, sandbox: Sandbox) -> None:
    sandbox.resolve(request.arguments.get("path", "."), mode="read")


def _pre_write(request: ActionRequest, sandbox: Sandbox) -> None:
    target = sandbox.resolve(request.arguments["path"], mode="write")
    request.context["target_path"] = str(target)
    request.context["target"] = os.path.relpath(str(target), str(sandbox.root)).replace(os.sep, "/")


def _pre_apply_patch(request: ActionRequest, sandbox: Sandbox) -> None:
    _pre_write(request, sandbox)
    target = Path(request.context["target_path"])
    if not target.is_file():
        raise ValueError(f"目标文件不存在：{request.arguments['path']}")
    original = target.read_text(encoding="utf-8", errors="replace")
    occurrences = original.count(request.arguments["old_text"])
    if occurrences != 1:
        raise ValueError(f"old_text 必须唯一匹配，实际匹配 {occurrences} 次")


def _forward_defaults(tool_cls: type[Tool]) -> dict[str, Any]:
    params = inspect.signature(tool_cls.forward).parameters
    return {
        name: param.default
        for name, param in params.items()
        if name != "self" and param.default is not inspect.Parameter.empty
    }


def build_specs(policy: HarnessPolicy, sandbox: Sandbox) -> dict[str, ToolSpec]:
    allowed_scopes = set(policy.suites)

    def _pre_run_test(request: ActionRequest, box: Sandbox) -> None:
        scope = request.arguments["scope"]
        if scope not in allowed_scopes:
            raise ValueError(f"测试范围不在配置内：{scope}")
        box.check_command(policy.suite_command(scope))

    def _pre_evidence(request: ActionRequest, box: Sandbox) -> None:
        scope = request.arguments["scope"]
        if scope not in allowed_scopes | {"target", "boundary", "regression"}:
            raise ValueError(f"未知证据范围：{scope}")

    def _pre_plan(request: ActionRequest, box: Sandbox) -> None:
        items = request.arguments["items"]
        if not items:
            raise ValueError("计划不能为空")
        if len(items) > 12:
            raise ValueError("计划条目不能超过 12 条")
        for item in items:
            if not isinstance(item, str) or not item.strip():
                raise ValueError("计划条目必须是非空字符串")
            if len(item) > 200:
                raise ValueError("单个计划条目不能超过 200 字符")

    return {
        "list_files": ToolSpec("list_files", RiskClass.READ, optional=("path", "max_entries"),
                               types={"path": str, "max_entries": int},
                               defaults=_forward_defaults(ListFilesTool), pre_check=_pre_read),
        "search_code": ToolSpec("search_code", RiskClass.READ, required=("pattern",), optional=("path",),
                                types={"pattern": str, "path": str},
                                defaults=_forward_defaults(SearchCodeTool), pre_check=_pre_read),
        "read_file": ToolSpec("read_file", RiskClass.READ, required=("path",), optional=("start_line", "max_lines"),
                              types={"path": str, "start_line": int, "max_lines": int},
                              defaults=_forward_defaults(ReadFileTool), pre_check=_pre_read),
        "inspect_workspace": ToolSpec("inspect_workspace", RiskClass.READ),
        "write_file": ToolSpec("write_file", RiskClass.WRITE, required=("path", "content"),
                               types={"path": str, "content": str}, pre_check=_pre_write),
        "apply_patch": ToolSpec("apply_patch", RiskClass.WRITE, required=("path", "old_text", "new_text"),
                                types={"path": str, "old_text": str, "new_text": str}, pre_check=_pre_apply_patch),
        "run_test": ToolSpec("run_test", RiskClass.CONTROL, required=("scope",), types={"scope": str},
                             choices={"scope": allowed_scopes}, pre_check=_pre_run_test),
        "record_evidence": ToolSpec("record_evidence", RiskClass.READ, required=("scope", "summary"),
                                    optional=("kind", "ok"),
                                    types={"scope": str, "summary": str, "kind": str, "ok": bool},
                                    choices={"kind": set(AUXILIARY_EVIDENCE_KINDS)},
                                    defaults=_forward_defaults(RecordEvidenceTool),
                                    pre_check=_pre_evidence),
        "update_plan": ToolSpec("update_plan", RiskClass.CONTROL, required=("items",), types={"items": list},
                                pre_check=_pre_plan),
        "final_answer": ToolSpec("final_answer", RiskClass.CONTROL, required=("answer",), types={"answer": str}),
    }
