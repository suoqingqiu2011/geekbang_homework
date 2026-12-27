"""受控 Agent：唯一拦截缝与纯文本容忍适配。"""

from __future__ import annotations

from typing import Any

from smolagents.agents import ToolCallingAgent
from smolagents.memory import ActionStep, ToolCall
from smolagents.monitoring import LogLevel
from smolagents.tools import Tool
from smolagents.utils import AgentToolCallError

from contracts import ApprovalRequired, BudgetExceeded, Decision, canonical_json


def ensure_text_tolerant(model: Any) -> Any:
    """让「模型只回纯文本」不再触发解析异常。

    smolagents 在 tool_calls 为空时会调用 model.parse_tool_calls，默认实现要求文本
    内含 JSON blob，否则抛 AgentParsingError 并在日志刷错误。真实模型（尤其带思考
    模式）常先输出一段纯文本，这不该中断 Run：Harness 在空批次分支给出明确反馈，
    完成态仍由 final_answer 契约把关。
    """
    if getattr(model, "_harness_text_tolerant", False):
        return model
    original = model.parse_tool_calls

    def parse_tool_calls(message: Any) -> Any:
        if getattr(message, "tool_calls", None):
            return original(message)
        return message

    model.parse_tool_calls = parse_tool_calls
    model._harness_text_tolerant = True
    return model


class GuardedToolCallingAgent(ToolCallingAgent):
    """唯一拦截缝：覆写 process_tool_calls，执行段继续复用 super()。"""

    def __init__(self, *, harness: "GuardedHarness", tools: list[Tool], model: Any, max_steps: int) -> None:
        self._harness = harness
        super().__init__(
            tools=tools,
            model=model,
            max_steps=max_steps,
            max_tool_threads=1,
            final_answer_checks=[harness._final_answer_check],
            step_callbacks=[harness._after_step],
            verbosity_level=LogLevel.ERROR,
        )

    def process_tool_calls(self, chat_message: Any, memory_step: ActionStep):
        harness = self._harness
        # 在 _pre_step 可能抛停机信号之前记录模型最后一条非空文本，供 raw_output 留档。
        content = getattr(chat_message, "content", None)
        if isinstance(content, str) and content.strip():
            harness._last_model_text = content.strip()
        calls = list(chat_message.tool_calls or [])
        harness._pre_step()
        if not calls:
            text = str(getattr(chat_message, "content", "") or "").strip()
            memory_step.tool_calls = None
            memory_step.observations = (
                "未检测到工具调用：纯文本不会被接受为交付或完成。"
                "请继续调用工具；若任务确实已完成，请调用 final_answer(answer=...)。"
            )
            harness.audit.append(
                "model.text_only",
                harness.run_id,
                actor="model",
                decision="ignore",
                rule="no_tool_call",
                detail={"step": harness.current_step, "content": text[:500]},
            )
            return
        requests = [harness.build_request(call, harness.current_step) for call in calls]
        verdicts = harness.gate.evaluate_batch(requests, harness.current_step)
        harness.runtime.register_calls(requests)
        all_allow = all(verdict.decision == Decision.ALLOW for verdict in verdicts)
        # 只有整批都能执行时才扣写/测试预算、消耗审批；否则整批会在下面中止。
        harness.gate.commit_batch(
            requests, verdicts, harness.current_step, charge_side_effects=all_allow
        )

        for request, verdict in zip(requests, verdicts):
            if verdict.decision == Decision.REQUIRE_APPROVAL:
                memory_step.tool_calls = [ToolCall(name=c.function.name, arguments=c.function.arguments, id=c.id) for c in calls]
                message = verdict.error.message if verdict.error else "写操作需要人工审批"
                harness.gate.clear_batch()
                raise ApprovalRequired(message, tool_call_id=request.tool_call_id)
            if verdict.decision == Decision.DENY:
                memory_step.tool_calls = [ToolCall(name=c.function.name, arguments=c.function.arguments, id=c.id) for c in calls]
                harness.audit.append(
                    "step.error",
                    harness.run_id,
                    tool_call_id=request.tool_call_id,
                    actor="harness",
                    decision="deny",
                    rule=verdict.rule or (verdict.error.code if verdict.error else "denied"),
                    detail={
                        "tool": request.tool_name,
                        "step": harness.current_step,
                        "error": verdict.error.to_dict() if verdict.error else {"code": "denied"},
                    },
                )
                harness.gate.clear_batch()
                if verdict.error and verdict.error.code == "budget_exceeded":
                    raise BudgetExceeded(verdict.error.message)
                raise AgentToolCallError(
                    canonical_json(verdict.error.to_dict() if verdict.error else {"code": "denied"}),
                    self.logger,
                )

        try:
            yield from super().process_tool_calls(chat_message, memory_step)
        except Exception as exc:
            harness.audit.append(
                "step.error",
                harness.run_id,
                tool_call_id=requests[0].tool_call_id if requests else None,
                actor="harness",
                decision="error",
                rule=type(exc).__name__,
                detail={"message": str(exc), "step": harness.current_step},
            )
            raise
        finally:
            harness.gate.clear_batch()
