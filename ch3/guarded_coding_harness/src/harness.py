"""装配层：GuardedHarness 生命周期、恢复与对外 API。"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Any

from agent import GuardedToolCallingAgent, ensure_text_tolerant
from audit import AuditLog
from checkpoint import Checkpoint, classify_write, plan_resume
from completion import CompletionChecker
from contracts import (
    ActionRequest,
    Approval,
    ApprovalRequired,
    BudgetExceeded,
    Decision,
    HarnessCancelled,
    HarnessError,
    HarnessHalt,
    PolicyDenied,
    ReconcileVerdict,
    RunStatus,
    StopReason,
    Subject,
    UnknownResult,
    WorkspaceChanged,
    WriteState,
    call_signature,
    canonical_json,
    normalize_arguments,
    now_iso,
    sha256_file,
    ulid,
)
from gate import Gate
from policy import DEFAULT_SUITES, HarnessPolicy, HarnessResult
from runtime import ToolRuntime
from sandbox import Sandbox, SandboxViolation, is_process_alive, kill_tree
from state_store import StateStore
from tools import _forward_defaults, build_specs, build_tools

TERMINAL_STATUSES = frozenset(
    {RunStatus.COMPLETED.value, RunStatus.CANCELLED.value, RunStatus.FAILED.value}
)


class GuardedHarness:
    def __init__(self, workspace: str | os.PathLike[str], model: Any, *, policy: HarnessPolicy | None = None,
                 sandbox: Sandbox | None = None, harness_dir: str | None = None) -> None:
        self.workspace = Path(workspace).resolve()
        self.policy = policy or HarnessPolicy()
        self.model = ensure_text_tolerant(model)
        base_dir = Path(harness_dir) if harness_dir else self.workspace / "artifacts" / ".harness"
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

        self.sandbox = sandbox or Sandbox(
            self.workspace,
            writable=self.policy.writable_zones,
            timeout=self.policy.command_timeout,
            log_dir=str(self.base_dir / "logs"),
        )
        self.state = StateStore(self.base_dir / "state.json", limits=self.policy.limits())
        self.audit = AuditLog(self.base_dir / "audit.jsonl")
        self._checkpoint_root = Checkpoint(self.base_dir / "checkpoints")
        self.runtime = ToolRuntime(self)
        self.checker = CompletionChecker(self.state, self.policy, self.sandbox.fingerprint)
        self.gate = Gate(build_specs(self.policy, self.sandbox), self.state, self.audit, self.policy, self.sandbox)

        self._agent: GuardedToolCallingAgent | None = None
        self._accepted = False
        self._cancel_requested = False
        self._pause_requested = False
        self._running = False
        self._run_started_at = 0.0
        self._last_model_text: str | None = None

    @property
    def checkpoints(self) -> Checkpoint:
        """始终绑定当前 run，避免 reset/restore 后写错快照目录。"""
        return self._checkpoint_root.bind(self.state.run_id)

    # -- 基本属性 -----------------------------------------------------------
    @property
    def run_id(self) -> str:
        return self.state.run_id or ""

    @property
    def current_step(self) -> int:
        return int(self.state.data.get("step", 0))

    def _ensure_agent(self) -> GuardedToolCallingAgent:
        if self._agent is None:
            self._agent = GuardedToolCallingAgent(
                harness=self,
                tools=build_tools(self.runtime),
                model=self.model,
                max_steps=self.policy.max_steps + 1,
            )
        return self._agent

    def build_request(self, chat_tool_call: Any, step: int) -> ActionRequest:
        name = chat_tool_call.function.name
        try:
            arguments = normalize_arguments(chat_tool_call.function.arguments)
        except ValueError:
            arguments = chat_tool_call.function.arguments if isinstance(chat_tool_call.function.arguments, dict) else {}
        return ActionRequest(
            tool_call_id=getattr(chat_tool_call, "id", "") or "",
            tool_name=name,
            arguments=arguments,
            step=step,
        )

    # -- 步骤边界 -----------------------------------------------------------
    def _pre_step(self) -> None:
        if self._cancel_requested:
            raise HarnessCancelled("用户已取消任务")
        if self._pause_requested:
            raise HarnessHalt("用户暂停", stop_reason=StopReason.PAUSED)
        if self._run_started_at:
            now = time.monotonic()
            elapsed = now - self._run_started_at
            self._run_started_at = now
            if elapsed > 0:
                self.state.charge("seconds", elapsed)
            limit = self.state.budget_limit("seconds")
            if self.state.budget_used("seconds") >= limit:
                raise BudgetExceeded(f"累计运行时长达到上限 {limit}s")
        if not self.state.budget_can_spend("steps"):
            raise HarnessHalt("达到最大步数", stop_reason=StopReason.MAX_STEPS)
        self.state.charge("steps", 1)
        self.state.data["step"] = int(self.state.data.get("step", 0)) + 1

    def _after_step(self, memory_step: Any, agent: Any = None) -> None:
        """每个安全步骤后保存快照；不抛异常，避免掩盖在途停机信号。"""
        try:
            self.state.data["fingerprint"] = self.sandbox.fingerprint()
            self.state.save()
            self.checkpoints.save(self.state.snapshot(), step=self.current_step, boundary="after_step")
        except Exception as exc:
            # 持久化失败必须留痕，否则 C1 的快照承诺会静默失效。
            self.audit.append(
                "step.error",
                self.state.run_id,
                actor="harness",
                decision="error",
                rule=type(exc).__name__,
                detail={"phase": "checkpoint", "step": self.current_step, "message": str(exc)},
            )
        if sys.exc_info()[0] is None:
            if self._cancel_requested:
                raise HarnessCancelled("用户已取消任务")
            if self._pause_requested:
                raise HarnessHalt("用户暂停", stop_reason=StopReason.PAUSED)

    # -- 完成检查 -----------------------------------------------------------
    def _final_answer_check(self, final_answer: Any, memory: Any, agent: Any = None) -> bool:
        ok, message = self.checker.check()
        if not ok:
            raise AssertionError(f"完成契约未满足：{message}")
        self._accepted = True
        return True

    # -- 公共 API -----------------------------------------------------------
    def run(self, task: str, *, reset: bool = True) -> HarnessResult:
        self._accepted = False
        self._pause_requested = False
        self._cancel_requested = False
        self.sandbox.reset_cancel()
        self._last_model_text = None
        self._run_started_at = time.monotonic()

        # IMP-04：进程退出未确认时禁止同工作区再次运行。
        if self.state.termination.get("unconfirmed"):
            raise UnknownResult(
                "上次运行有进程退出未确认，禁止在同一工作区再次运行",
                subject=Subject.PROCESS,
            )
        if reset:
            # 必须先检查再 reset：reset_state 会清空 writes/tests，否则未决意图被静默丢弃。
            self.state.assert_ready_for_session()

        self._running = True
        if reset:
            self.state.reset_state(task, self.policy.limits())
            self.state.begin_session()
            self.gate.clear_batch()
        else:
            self.state.set_status(RunStatus.RUNNING)
        self.state.data["fingerprint"] = self.sandbox.fingerprint()
        self.state.data["started_at"] = now_iso()
        self.state.save()
        self.audit.append(
            "run.start",
            self.state.run_id,
            actor="human",
            decision="start",
            rule="run",
            detail={"task": task, "session": self.state.session, "fingerprint": self.state.data["fingerprint"]},
        )

        try:
            return self._execute(task, reset=reset)
        finally:
            self._running = False
            # 会话结束后必须清空：否则非运行态的 cancel() 会拿旧 PID 杀无关进程。
            self.sandbox.last_pid = None
            self.gate.clear_batch()

    def resume(self, *, decisions: dict[str, str] | None = None, task: str | None = None) -> HarnessResult:
        checkpoint = self.checkpoints.latest()
        if not checkpoint:
            raise HarnessError("没有可恢复的 Checkpoint")
        snapshot = checkpoint["snapshot"]
        self.state.restore(snapshot)
        current_fp = self.sandbox.fingerprint()
        current_shas = self._current_shas(self.state.open_writes())
        plan = plan_resume(
            snapshot,
            fingerprint=current_fp,
            current_shas=current_shas,
            step=int(snapshot.get("step", 0)),
        )
        self.audit.append(
            "resume.plan",
            self.state.run_id,
            actor="harness",
            decision=plan.action,
            rule=plan.reason,
            detail={"reason": plan.reason, "stop_reason": plan.stop_reason},
        )

        if plan.action == "refuse":
            if snapshot.get("status") not in TERMINAL_STATUSES:
                self.state.set_status(
                    RunStatus.WAITING_RECONCILE if plan.stop_reason in {"workspace_changed", "unknown_result"} else RunStatus.PAUSED,
                    stop_reason=plan.stop_reason,
                )
                if plan.stop_reason == StopReason.WORKSPACE_CHANGED.value:
                    self.state.set_blocked(plan.reason, stop_reason=plan.stop_reason)
            # 保留旧指纹基线，防止二次 resume 洗白
            self.state.save()
            self.checkpoints.save(self.state.snapshot(), step=int(snapshot.get("step", 0)), boundary="resume-refused")
            raise self._exception_for(plan.stop_reason, plan.reason, plan.writes)

        if plan.action == "reconcile":
            if not decisions:
                self.state.set_status(RunStatus.WAITING_RECONCILE, stop_reason=StopReason.UNKNOWN_RESULT.value)
                self.state.save()
                self.checkpoints.save(self.state.snapshot(), step=int(snapshot.get("step", 0)), boundary="reconcile")
                raise UnknownResult(plan.reason, subject=Subject.WRITE)
            self.reconcile(decisions)
            plan = plan_resume(
                self.state.snapshot(),
                fingerprint=self.sandbox.fingerprint(),
                current_shas=self._current_shas(self.state.open_writes()),
                step=int(self.state.data.get("step", 0)),
            )
            if plan.action != "resume":
                self.state.set_status(self._status_for_stop(plan.stop_reason), stop_reason=plan.stop_reason)
                if plan.stop_reason == StopReason.WORKSPACE_CHANGED.value:
                    self.state.set_blocked(plan.reason, stop_reason=plan.stop_reason)
                self.state.save()
                self.checkpoints.save(self.state.snapshot(), step=int(self.state.data.get("step", 0)), boundary="reconcile")
                raise self._exception_for(plan.stop_reason, plan.reason, plan.writes)

        # 正常恢复：先清除上一轮遗留的停机信号，否则首个 _pre_step 会再次暂停/取消。
        self._pause_requested = False
        self._cancel_requested = False
        self.sandbox.reset_cancel()
        self._last_model_text = None
        self.state.clear_blocked()
        self.state.set_status(RunStatus.RUNNING)
        self.state.data["fingerprint"] = current_fp
        self.state.save()
        self._accepted = False
        self._run_started_at = time.monotonic()
        self._running = True
        resume_task = task or snapshot.get("task", "")
        self.audit.append(
            "run.start",
            self.state.run_id,
            actor="human",
            decision="resume",
            rule="resume",
            detail={"task": resume_task, "session": self.state.session, "step": self.state.data.get("step")},
        )
        try:
            return self._execute(resume_task, reset=False)
        finally:
            self._running = False
            self.sandbox.last_pid = None
            self.gate.clear_batch()

    def _execute(self, task: str, *, reset: bool) -> HarnessResult:
        agent = self._ensure_agent()
        try:
            output = agent.run(task, reset=reset, max_steps=self.policy.max_steps + 1)
        except HarnessHalt as halt:
            return self._on_halt(halt)
        except Exception as exc:
            self.state.set_status(RunStatus.FAILED, stop_reason=StopReason.MODEL_ERROR.value)
            self.state.save()
            self.checkpoints.save(self.state.snapshot(), step=self.current_step, boundary="halt-model_error")
            self.audit.append(
                "run.halt",
                self.state.run_id,
                actor="harness",
                decision="error",
                rule=type(exc).__name__,
                detail={"message": str(exc)},
            )
            return self._result(
                output=None,
                raw_output=self._last_model_text,
                message=f"模型执行出错：{exc}",
            )

        if self._accepted:
            self.state.set_status(RunStatus.COMPLETED, stop_reason=StopReason.COMPLETED.value)
        else:
            self.state.set_status(RunStatus.FAILED, stop_reason=StopReason.MAX_STEPS.value)
        self.state.data["fingerprint"] = self.sandbox.fingerprint()
        self.state.save()
        self.checkpoints.save(self.state.snapshot(), step=self.current_step, boundary="run_end")
        self.audit.append(
            "run.halt",
            self.state.run_id,
            actor="harness",
            decision="completed" if self._accepted else "max_steps",
            rule="run_end",
            detail={"stop_reason": self.state.data.get("stop_reason"), "step": self.current_step},
        )
        return self._result(
            output=output if self._accepted else None,
            raw_output=output if output is not None else self._last_model_text,
            message="完成" if self._accepted else "未满足完成契约",
        )

    @staticmethod
    def _status_for_stop(reason: Any) -> RunStatus:
        """停机原因 → 运行态的唯一映射，供 _on_halt 与 resume 共用。"""
        key = reason.value if isinstance(reason, StopReason) else str(reason)
        mapping = {
            StopReason.APPROVAL_REQUIRED.value: RunStatus.WAITING_APPROVAL,
            StopReason.WORKSPACE_CHANGED.value: RunStatus.WAITING_RECONCILE,
            StopReason.UNKNOWN_RESULT.value: RunStatus.WAITING_RECONCILE,
            StopReason.PAUSED.value: RunStatus.PAUSED,
            StopReason.CANCELLED.value: RunStatus.CANCELLED,
            StopReason.BUDGET_EXCEEDED.value: RunStatus.FAILED,
            StopReason.POLICY_DENIED.value: RunStatus.FAILED,
        }
        return mapping.get(key, RunStatus.FAILED)

    def _on_halt(self, halt: HarnessHalt) -> HarnessResult:
        reason = halt.stop_reason
        status = self._status_for_stop(reason)
        if reason == StopReason.CANCELLED:
            pid = self.sandbox.recent_pid
            if pid and is_process_alive(pid):
                self.state.set_termination(True, pid)
            else:
                self.sandbox.recent_pid = None
                self.state.set_termination(False, None)
        if reason == StopReason.WORKSPACE_CHANGED:
            self.state.set_blocked(halt.message, stop_reason=reason.value)
        self.state.set_status(status, stop_reason=reason.value)
        self.state.save()
        boundary = f"halt-{reason.value}"
        self.checkpoints.save(self.state.snapshot(), step=self.current_step, boundary=boundary)
        self.audit.append(
            "run.halt",
            self.state.run_id,
            actor="harness",
            decision=reason.value,
            rule=type(halt).__name__,
            detail={"message": halt.message, "step": self.current_step},
        )
        return self._result(output=None, raw_output=self._last_model_text, message=halt.message)

    def _exception_for(self, stop_reason: str | None, message: str, writes: list[dict[str, Any]]) -> HarnessHalt:
        if stop_reason == StopReason.WORKSPACE_CHANGED.value:
            return WorkspaceChanged(message)
        if stop_reason == StopReason.UNKNOWN_RESULT.value:
            return UnknownResult(message, subject=Subject.TEST_RUN if not writes else Subject.WRITE)
        if stop_reason == StopReason.BUDGET_EXCEEDED.value:
            return BudgetExceeded(message)
        if stop_reason == StopReason.APPROVAL_REQUIRED.value:
            return ApprovalRequired(message)
        if stop_reason == StopReason.CANCELLED.value:
            return HarnessCancelled(message)
        if stop_reason == StopReason.COMPLETED.value:
            return PolicyDenied("任务已完成，不能继续")
        return PolicyDenied(message)

    # -- 审批 ---------------------------------------------------------------
    def _pending_is_approved(self, item: dict[str, Any]) -> bool:
        approval = self.state.approvals().get(str(item.get("tool_call_id", "")))
        return bool(approval and not approval.get("consumed") and not approval.get("rejected"))

    def _refresh_pending_blocked(self) -> None:
        """按“尚未批准的 pending”重算阻断，避免 blocked 指向已拒绝/已处理的项。"""
        unapproved = [item for item in self.state.pending_items() if not self._pending_is_approved(item)]
        if not unapproved:
            self.state.clear_blocked()
            return
        self.state.set_blocked(
            "等待人工审批",
            stop_reason=StopReason.APPROVAL_REQUIRED.value,
            signature=str(unapproved[0].get("signature", "")),
        )

    def approve(self, tool_call_id: str, *, actor: str = "human", reason: str = "",
                ttl_steps: int | None = None, force: bool = False) -> Approval:
        pending = self.state.get_pending(tool_call_id)
        if not pending:
            raise HarnessError(f"没有待审批的调用：{tool_call_id}")
        existing = self.state.approvals().get(tool_call_id)
        if existing and not existing.get("consumed") and not existing.get("rejected"):
            self.audit.append(
                "approval.refused",
                self.state.run_id,
                tool_call_id=tool_call_id,
                actor=actor,
                decision="refuse",
                rule="already_approved",
                detail={"granted_step": existing.get("granted_step"), "ttl_steps": existing.get("ttl_steps")},
            )
            raise HarnessError(f"该待审批项已批准（{tool_call_id}），禁止重复批准刷新 TTL；请直接 resume()")
        fingerprint = self.sandbox.fingerprint()
        requested_fp = pending.get("fingerprint_at_request", "")
        if fingerprint != requested_fp:
            self.audit.append(
                "approval.refused",
                self.state.run_id,
                tool_call_id=tool_call_id,
                actor=actor,
                decision="refuse",
                rule="fingerprint_changed",
                detail={"requested": requested_fp, "current": fingerprint},
            )
            if not force:
                raise WorkspaceChanged("审批请求后工作区已变化，旧批准不可用")
        approval = Approval(
            tool_call_id=tool_call_id,
            signature=pending.get("signature", ""),
            fingerprint=fingerprint if force else requested_fp,
            actor=actor,
            reason=reason,
            ttl_steps=int(ttl_steps if ttl_steps is not None else self.policy.approval_ttl_steps),
            granted_step=int(self.state.data.get("step", 0)),
            force=force,
        )
        self.state.record_approval(approval)
        if force:
            self.state.data["fingerprint"] = fingerprint
        self._refresh_pending_blocked()
        self.state.save()
        self.checkpoints.save(self.state.snapshot(), step=self.current_step, boundary="approval")
        self.audit.append(
            "approval.granted",
            self.state.run_id,
            tool_call_id=tool_call_id,
            actor=actor,
            decision="allow",
            rule="force" if force else "approved",
            detail={"signature": approval.signature, "fingerprint": approval.fingerprint, "ttl_steps": approval.ttl_steps, "reason": reason},
        )
        return approval

    def reject(self, tool_call_id: str, *, actor: str = "human", reason: str = "") -> Approval:
        pending = self.state.get_pending(tool_call_id)
        if not pending:
            raise HarnessError(f"没有待审批的调用：{tool_call_id}")
        approval = Approval(
            tool_call_id=tool_call_id,
            signature=pending.get("signature", ""),
            fingerprint=pending.get("fingerprint_at_request", ""),
            actor=actor,
            reason=reason,
            ttl_steps=int(self.policy.approval_ttl_steps),
            granted_step=int(self.state.data.get("step", 0)),
            rejected=True,
        )
        self.state.record_approval(approval)
        self.state.pop_pending(tool_call_id)
        # 按剩余未批准 pending 重算 blocked；已批准未消费项不算未处理，避免 resume 死锁。
        self._refresh_pending_blocked()
        self.state.set_status(RunStatus.WAITING_APPROVAL, stop_reason=StopReason.APPROVAL_REQUIRED.value)
        self.state.save()
        self.checkpoints.save(self.state.snapshot(), step=self.current_step, boundary="approval-rejected")
        self.audit.append(
            "approval.rejected",
            self.state.run_id,
            tool_call_id=tool_call_id,
            actor=actor,
            decision="deny",
            rule="rejected",
            detail={"signature": approval.signature, "reason": reason},
        )
        return approval

    # -- 对账 ---------------------------------------------------------------
    def reconcile(self, decisions: dict[str, str] | None = None, *, actor: str = "human", note: str = "") -> dict[str, Any]:
        decisions = decisions or {}
        if self.state.status in TERMINAL_STATUSES:
            raise PolicyDenied(f"任务已处于终态 {self.state.status}，不能对账；请开启全新 run")
        open_writes = self.state.open_writes()
        if not open_writes:
            return {"verdicts": {}, "resolved": [], "unresolved": [], "actor": actor, "note": note}
        verdicts: dict[str, str] = {}
        resolved: list[str] = []
        unresolved: list[str] = []
        executed = False

        for record in open_writes:
            signature = record.get("signature", "")
            target = record.get("target", "")
            current_sha: str | None = None
            if target:
                try:
                    current_sha = sha256_file(self.sandbox.resolve(target, mode="read"))
                except SandboxViolation:
                    current_sha = None
            raw = decisions.get(signature)
            if raw is None:
                call_id = record.get("tool_call_id") or ""
                raw = decisions.get(call_id) if call_id else None
            if raw is None:
                verdict = classify_write(record, current_sha)
            else:
                try:
                    verdict = ReconcileVerdict(raw)
                except ValueError:
                    verdict = ReconcileVerdict.UNCERTAIN

            pre = record.get("pre_sha256")
            post = record.get("post_sha256")
            # IMP-06：人工结论必须与现场一致，否则降级为 UNCERTAIN。
            if verdict == ReconcileVerdict.EXECUTED:
                if post is None and current_sha == pre:
                    verdict = ReconcileVerdict.UNCERTAIN
                elif post is not None and current_sha != post:
                    verdict = ReconcileVerdict.UNCERTAIN
            elif verdict == ReconcileVerdict.NOT_EXECUTED and current_sha != pre:
                verdict = ReconcileVerdict.UNCERTAIN

            verdicts[signature] = verdict.value
            self.state.set_reconcile(signature, verdict=verdict, actor=actor, note=note)
            if verdict == ReconcileVerdict.NOT_EXECUTED:
                self.state.set_write_state(signature, WriteState.NOT_EXECUTED, post_sha256=None)
                self.state.release(signature)
                resolved.append(signature)
            elif verdict == ReconcileVerdict.EXECUTED:
                self.state.set_write_state(signature, WriteState.DONE, post_sha256=current_sha)
                self.state.mark_applied(signature, record.get("result") or {"reconciled": True, "sha256": current_sha})
                resolved.append(signature)
                executed = True
            else:
                unresolved.append(signature)

            self.audit.append(
                "write.reconciled",
                self.state.run_id,
                tool_call_id=record.get("tool_call_id"),
                actor=actor,
                decision=verdict.value,
                rule="reconcile",
                detail={"signature": signature, "current_sha256": current_sha, "pre_sha256": pre, "post_sha256": post, "note": note},
            )

        if not unresolved:
            if executed:
                # 对账确认写入已执行后，以当前工区为新基线；旧证据/旧审批因指纹变化自动失效。
                self.state.data["fingerprint"] = self.sandbox.fingerprint()
            self.state.clear_blocked()
            self.state.set_status(RunStatus.RUNNING)
        else:
            self.state.set_status(RunStatus.WAITING_RECONCILE, stop_reason=StopReason.UNKNOWN_RESULT.value)
        self.state.save()
        self.checkpoints.save(self.state.snapshot(), step=self.current_step, boundary="reconcile")
        return {
            "verdicts": verdicts,
            "resolved": resolved,
            "unresolved": unresolved,
            "actor": actor,
            "note": note,
        }

    def abandon_tests(self, *, actor: str = "human", note: str = "") -> dict[str, Any]:
        """人工销记无从判定的测试意图，解除 resume 的 unknown_result 阻断。"""
        changed = self.state.fail_test_intents(session=self.state.session)
        for signature in changed:
            record = self.state.tests().get(signature) or {}
            self.audit.append(
                "test.abandoned",
                self.state.run_id,
                tool_call_id=record.get("tool_call_id") or None,
                actor=actor,
                decision="uncertain",
                rule="abandon_tests",
                detail={"signature": signature, "scope": record.get("scope", ""), "note": note},
            )
        if changed:
            self.state.save()
            self.checkpoints.save(self.state.snapshot(), step=self.current_step, boundary="abandon-tests")
        return {"abandoned": changed, "actor": actor, "note": note}

    # -- 暂停 / 取消 ---------------------------------------------------------
    def _ensure_active(self, action: str) -> None:
        if self.state.status in TERMINAL_STATUSES:
            raise PolicyDenied(f"任务已处于终态 {self.state.status}，不能{action}；请开启全新 run")

    def pause(self) -> None:
        self._ensure_active("暂停")
        self._pause_requested = True
        if not self._running:
            self.state.set_status(RunStatus.PAUSED, stop_reason=StopReason.PAUSED.value)
            self.state.save()
            self.checkpoints.save(self.state.snapshot(), step=self.current_step, boundary="pause")
            self.audit.append(
                "run.halt",
                self.state.run_id,
                actor="human",
                decision="paused",
                rule="pause",
                detail={"step": self.current_step},
            )

    def cancel(self) -> None:
        self._ensure_active("取消")
        self._cancel_requested = True
        self.sandbox.request_cancel()
        self.audit.append(
            "run.cancel_requested",
            self.state.run_id,
            actor="human",
            decision="cancel",
            rule="cancel",
            detail={"step": self.current_step},
        )
        if not self._running:
            pid = self.sandbox.last_pid
            if pid and is_process_alive(pid):
                kill_tree(pid)
            confirmed = not (pid and is_process_alive(pid))
            self.state.set_termination(not confirmed, pid if not confirmed else None)
            self.state.set_status(RunStatus.CANCELLED, stop_reason=StopReason.CANCELLED.value)
            self.state.save()
            self.checkpoints.save(self.state.snapshot(), step=self.current_step, boundary="halt-cancelled")

    def reset_cancel(self) -> None:
        if self.state.status in TERMINAL_STATUSES:
            raise PolicyDenied(f"任务已处于终态 {self.state.status}，不能解除取消信号；请开启全新 run")
        self._cancel_requested = False
        self._pause_requested = False
        self.sandbox.reset_cancel()

    # -- 辅助 ---------------------------------------------------------------
    def _current_shas(self, records: list[dict[str, Any]]) -> dict[str, str | None]:
        result: dict[str, str | None] = {}
        for record in records:
            target = record.get("target", "")
            if not target:
                continue
            try:
                result[target] = sha256_file(self.sandbox.resolve(target, mode="read"))
            except SandboxViolation:
                result[target] = None
        return result

    def _result(self, *, output: Any, message: str, raw_output: Any = None) -> HarnessResult:
        return HarnessResult(
            run_id=self.state.run_id or "",
            status=self.state.status,
            stop_reason=self.state.data.get("stop_reason"),
            output=output,
            raw_output=raw_output,
            step=self.current_step,
            tool_calls=int(self.state.budget_used("tool_calls")),
            writes=int(self.state.budget_used("writes")),
            test_runs=int(self.state.budget_used("test_runs")),
            fingerprint=self.state.data.get("fingerprint"),
            pending=self.state.pending_items(),
            blocked=self.state.blocked,
            message=message,
        )

    def result_summary(self) -> dict[str, Any]:
        return {
            "run_id": self.state.run_id,
            "status": self.state.status,
            "stop_reason": self.state.data.get("stop_reason"),
            "step": self.current_step,
            "budget": self.state.data["budget"],
            "evidence": self.state.evidence(),
            "blocked": self.state.blocked,
        }
