"""唯一门禁：参数、风险、重复、预算、审批。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from contracts import (
    ActionRequest,
    Decision,
    GateVerdict,
    RiskClass,
    StopReason,
    StructuredError,
    call_signature,
    canonical_json,
    sha256_file,
)
from sandbox import SandboxViolation


PreCheck = Callable[[ActionRequest, Any], None]


@dataclass
class _BatchAccounting:
    """批次内预占：同批请求在 commit 前看不到彼此的台账与预算消耗。"""

    counts: dict[str, int] = field(default_factory=dict)
    pending: dict[str, int] = field(default_factory=dict)
    applied: set[str] = field(default_factory=set)
    reserved: dict[str, float] = field(default_factory=dict)
    consecutive_signature: str | None = None
    consecutive_count: int = 0

    def count(self, signature: str) -> int:
        return int(self.counts.get(signature, 0))

    def pending_count(self, signature: str) -> int:
        return int(self.pending.get(signature, 0))


@dataclass
class ToolSpec:
    name: str
    risk: RiskClass
    required: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()
    types: dict[str, Any] = field(default_factory=dict)
    choices: dict[str, set[Any]] = field(default_factory=dict)
    defaults: dict[str, Any] = field(default_factory=dict)
    pre_check: PreCheck | None = None
    hint: str = ""

    def all_fields(self) -> tuple[str, ...]:
        return tuple(self.required) + tuple(self.optional)


def _type_name(expected: Any) -> str:
    if isinstance(expected, tuple):
        return " 或 ".join(_type_name(item) for item in expected)
    return getattr(expected, "__name__", str(expected))


def _type_ok(value: Any, expected: Any) -> bool:
    if isinstance(expected, tuple):
        return any(_type_ok(value, item) for item in expected)
    if expected is bool:
        return isinstance(value, bool)
    if expected is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if expected is float:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, expected)


def validate_arguments(spec: ToolSpec, arguments: Any) -> tuple[dict[str, Any], StructuredError | None]:
    if not isinstance(arguments, dict):
        return {}, StructuredError(
            code="invalid_arguments",
            message=f"参数必须是对象，实际为 {type(arguments).__name__}",
            tool=spec.name,
            rule="arguments",
            detail={"hint": spec.hint},
        )

    known = set(spec.all_fields())
    unknown = [key for key in arguments if key not in known]
    if unknown:
        return {}, StructuredError(
            code="unknown_argument",
            message=f"存在未知参数：{', '.join(sorted(unknown))}；允许的参数：{', '.join(sorted(known))}",
            tool=spec.name,
            rule="arguments",
            detail={"unknown": sorted(unknown), "allowed": sorted(known), "hint": spec.hint},
        )

    missing = [key for key in spec.required if key not in arguments]
    if missing:
        return {}, StructuredError(
            code="missing_argument",
            message=f"缺少必填参数：{', '.join(missing)}",
            tool=spec.name,
            rule="arguments",
            detail={"missing": missing, "required": list(spec.required), "hint": spec.hint},
        )

    cleaned: dict[str, Any] = {}
    for key in spec.all_fields():
        if key not in arguments:
            continue
        value = arguments[key]
        expected = spec.types.get(key)
        if expected is not None and not _type_ok(value, expected):
            return {}, StructuredError(
                code="invalid_argument_type",
                message=f"参数 {key} 类型错误：期望 {_type_name(expected)}，实际 {type(value).__name__}",
                tool=spec.name,
                rule="arguments",
                detail={"argument": key, "expected": _type_name(expected), "hint": spec.hint},
            )
        if key in spec.choices and value not in spec.choices[key]:
            return {}, StructuredError(
                code="invalid_argument_value",
                message=f"参数 {key} 取值非法：{value!r}；允许 {sorted(spec.choices[key])}",
                tool=spec.name,
                rule="arguments",
                detail={"argument": key, "allowed": sorted(spec.choices[key]), "hint": spec.hint},
            )
        cleaned[key] = value
    return cleaned, None


class Gate:
    def __init__(self, specs: dict[str, ToolSpec], state: Any, audit: Any, policy: Any, sandbox: Any) -> None:
        self.specs = specs
        self.state = state
        self.audit = audit
        self.policy = policy
        self.sandbox = sandbox
        self._decisions: dict[str, Decision] = {}

    # -- 判定 ---------------------------------------------------------------
    def evaluate(self, request: ActionRequest, *, batch: _BatchAccounting | None = None) -> GateVerdict:
        verdict = self._evaluate(request, batch=batch)
        if request.signature:
            self._decisions[request.signature] = verdict.decision
        return verdict

    def _evaluate(self, request: ActionRequest, *, batch: _BatchAccounting | None = None) -> GateVerdict:
        # tool_calls 在 commit 时对每个请求都计一次（拒绝也计）；先预占再判定，
        # 确保早退的未知工具/参数错误也会占用同批名额。
        tool_calls_room = self._budget_has_room("tool_calls", batch)
        if batch is not None:
            batch.reserved["tool_calls"] = batch.reserved.get("tool_calls", 0.0) + 1.0

        spec = self.specs.get(request.tool_name)
        if spec is None:
            return self._deny(request, "unknown_tool", f"未知工具：{request.tool_name}", "unknown_tool")
        request.risk = spec.risk

        cleaned, error = validate_arguments(spec, request.arguments)
        if error is not None:
            error.tool_call_id = request.tool_call_id
            return GateVerdict(request=request, decision=Decision.DENY, rule="arguments", error=error)
        for key, value in spec.defaults.items():
            cleaned.setdefault(key, value)
        request.arguments = cleaned
        request.signature = call_signature(request.tool_name, cleaned)

        # 重复写入：只把 applied=true 视为已执行，附首次结果回执。
        # 必须先于 pre_check 判定：apply_patch 首次执行后 old_text 已不再匹配，
        # 若先跑前置检查会返回 pre_check_failed 而拿不到 duplicate_write 回执。
        already_applied = self.state.ledger_applied(request.signature) or (
            batch is not None and request.signature in batch.applied
        )
        if spec.risk == RiskClass.WRITE and already_applied:
            first = self.state.ledger_result(request.signature)
            return GateVerdict(
                request=request,
                decision=Decision.DENY,
                rule="duplicate_write",
                error=StructuredError(
                    code="duplicate_write",
                    message="该写入已经执行过，拒绝重复执行；首次结果见 detail.first_result",
                    tool=request.tool_name,
                    tool_call_id=request.tool_call_id,
                    rule="duplicate_write",
                    detail={"signature": request.signature, "first_result": first, "same_batch": first is None},
                ),
            )

        if spec.pre_check is not None:
            try:
                spec.pre_check(request, self.sandbox)
            except SandboxViolation as exc:
                return self._deny(request, "sandbox_violation", str(exc), "sandbox")
            except Exception as exc:
                return self._deny(request, "pre_check_failed", f"{type(exc).__name__}: {exc}", "pre_check")

        if spec.risk == RiskClass.WRITE:
            target_path = request.context.get("target_path")
            if target_path:
                request.context["pre_sha256"] = sha256_file(target_path)
            request.context["fingerprint_at_request"] = self.sandbox.fingerprint()

        repeat_count = self.state.ledger_attempts(request.signature)
        if batch is not None:
            repeat_count += batch.count(request.signature)
        cumulative_limit = self.policy.cumulative_repeat_limit_for(spec.risk)
        if repeat_count >= cumulative_limit:
            return GateVerdict(
                request=request,
                decision=Decision.DENY,
                rule="repeat_limit_cumulative",
                error=StructuredError(
                    code="repeat_limit_cumulative",
                    message=(
                        f"相同动作已执行/被拒 {repeat_count} 次，"
                        f"达到 {spec.risk.value} 类累计上限 {cumulative_limit}（审批挂起不计入）；请更换参数或调整计划"
                    ),
                    tool=request.tool_name,
                    tool_call_id=request.tool_call_id,
                    rule="repeat_limit_cumulative",
                    detail={
                        "signature": request.signature,
                        "risk": spec.risk.value,
                        "limit": cumulative_limit,
                        "attempts": repeat_count,
                        "pending_count": self.state.ledger_pending_count(request.signature),
                    },
                ),
            )

        consecutive_limit = int(getattr(self.policy, "repeat_limit_consecutive", 2))
        prior_consecutive = self._consecutive_prior(request.signature, batch)
        if prior_consecutive >= consecutive_limit:
            return GateVerdict(
                request=request,
                decision=Decision.DENY,
                rule="repeat_limit_consecutive",
                error=StructuredError(
                    code="repeat_limit_consecutive",
                    message=(
                        f"相同动作已连续出现 {prior_consecutive + 1} 次，"
                        f"达到连续上限 {consecutive_limit}（审批挂起不计入）；请更换参数或调整计划"
                    ),
                    tool=request.tool_name,
                    tool_call_id=request.tool_call_id,
                    rule="repeat_limit_consecutive",
                    detail={
                        "signature": request.signature,
                        "risk": spec.risk.value,
                        "limit": consecutive_limit,
                        "consecutive": prior_consecutive + 1,
                    },
                ),
            )

        if not tool_calls_room:
            return self._deny(request, "budget_exceeded", "tool_calls 预算已耗尽", "budget")
        if spec.risk == RiskClass.WRITE and not self._budget_has_room("writes", batch):
            return self._deny(request, "budget_exceeded", "writes 预算已耗尽", "budget")
        if request.tool_name == "run_test" and not self._budget_has_room("test_runs", batch):
            return self._deny(request, "budget_exceeded", "test_runs 预算已耗尽", "budget")

        if spec.risk == RiskClass.WRITE and bool(getattr(self.policy, "require_write_approval", True)):
            fingerprint = request.context.get("fingerprint_at_request") or self.sandbox.fingerprint()
            approval = self.state.find_approval(request.signature, fingerprint, request.step)
            if approval is not None:
                self._reserve_allow(request, spec, batch)
                return GateVerdict(
                    request=request,
                    decision=Decision.ALLOW,
                    rule="approval_granted",
                    detail={"approval": approval},
                )
            pending_count = self.state.ledger_pending_count(request.signature)
            if batch is not None:
                pending_count += batch.pending_count(request.signature)
            pending_limit = int(getattr(self.policy, "pending_retry_limit", 3))
            if pending_count >= pending_limit:
                return GateVerdict(
                    request=request,
                    decision=Decision.DENY,
                    rule="pending_retry_limit",
                    error=StructuredError(
                        code="pending_retry_limit",
                        message=(
                            f"同一写入已挂起审批 {pending_count} 次，达到上限 {pending_limit}；"
                            "请调整方案或联系人工处理"
                        ),
                        tool=request.tool_name,
                        tool_call_id=request.tool_call_id,
                        rule="pending_retry_limit",
                        detail={
                            "signature": request.signature,
                            "pending_count": pending_count,
                            "limit": pending_limit,
                        },
                    ),
                )
            if batch is not None:
                batch.pending[request.signature] = batch.pending_count(request.signature) + 1
            return GateVerdict(
                request=request,
                decision=Decision.REQUIRE_APPROVAL,
                rule="write_requires_approval",
                error=StructuredError(
                    code="approval_required",
                    message="写操作需要人工审批",
                    tool=request.tool_name,
                    tool_call_id=request.tool_call_id,
                    rule="write_requires_approval",
                    detail={"signature": request.signature},
                ),
            )

        self._reserve_allow(request, spec, batch)
        return GateVerdict(request=request, decision=Decision.ALLOW, rule="allowed")

    def _budget_has_room(self, key: str, batch: _BatchAccounting | None) -> bool:
        used = self.state.budget_used(key)
        if batch is not None:
            used += batch.reserved.get(key, 0.0)
        return used < self.state.budget_limit(key)

    def _consecutive_prior(self, signature: str, batch: _BatchAccounting | None) -> int:
        """返回本次请求之前，同一签名已连续出现且计入的次数。"""
        if not signature:
            return 0
        if batch is not None:
            return batch.consecutive_count if batch.consecutive_signature == signature else 0
        if self.state.consecutive_signature() == signature:
            return self.state.consecutive_count()
        return 0

    def _reserve_allow(self, request: ActionRequest, spec: ToolSpec, batch: _BatchAccounting | None) -> None:
        if batch is None:
            return
        if spec.risk == RiskClass.WRITE:
            batch.reserved["writes"] = batch.reserved.get("writes", 0.0) + 1.0
            batch.applied.add(request.signature)
        if request.tool_name == "run_test":
            batch.reserved["test_runs"] = batch.reserved.get("test_runs", 0.0) + 1.0

    @staticmethod
    def _deny(request: ActionRequest, code: str, message: str, rule: str) -> GateVerdict:
        return GateVerdict(
            request=request,
            decision=Decision.DENY,
            rule=rule,
            error=StructuredError(
                code=code,
                message=message,
                tool=request.tool_name,
                tool_call_id=request.tool_call_id,
                rule=rule,
            ),
        )

    # -- 批次 ---------------------------------------------------------------
    def evaluate_batch(self, requests: list[ActionRequest], step: int) -> list[GateVerdict]:
        verdicts: list[GateVerdict] = []
        batch = _BatchAccounting(
            consecutive_signature=self.state.consecutive_signature(),
            consecutive_count=self.state.consecutive_count(),
        )
        self._decisions.clear()
        for request in requests:
            request.step = int(step)
            verdict = self.evaluate(request, batch=batch)
            verdicts.append(verdict)
            # 累计与连续计数只模拟终态尝试：审批挂起不计入，与 commit_batch 口径一致。
            if request.signature and verdict.decision != Decision.REQUIRE_APPROVAL:
                batch.counts[request.signature] = batch.count(request.signature) + 1
                if batch.consecutive_signature == request.signature:
                    batch.consecutive_count += 1
                else:
                    batch.consecutive_signature = request.signature
                    batch.consecutive_count = 1
            self.audit.append(
                "gate.decision",
                self.state.run_id,
                tool_call_id=request.tool_call_id,
                actor="harness",
                decision=verdict.decision.value,
                rule=verdict.rule,
                detail={
                    "tool": request.tool_name,
                    "risk": request.risk.value,
                    "signature": request.signature,
                    "arguments": request.arguments,
                    "step": request.step,
                    "error": verdict.error.to_dict() if verdict.error else None,
                },
            )
        return verdicts

    def commit_batch(
        self,
        requests: list[ActionRequest],
        verdicts: list[GateVerdict],
        step: int,
        *,
        charge_side_effects: bool = True,
    ) -> None:
        first_blocking = next(
            (index for index, verdict in enumerate(verdicts) if verdict.decision != Decision.ALLOW),
            None,
        )
        approval_halt = (
            first_blocking is not None and verdicts[first_blocking].decision == Decision.REQUIRE_APPROVAL
        )
        for index, (request, verdict) in enumerate(zip(requests, verdicts)):
            # tool_calls 入口即计（拒绝也计）。
            self.state.charge("tool_calls", 1)
            if verdict.decision == Decision.REQUIRE_APPROVAL:
                # 只有实际触发本批停机的那条审批请求才登记 pending/blocked；
                # 被更早 DENY 中止的批次不留下未展示给审批人的挂起项。
                if not approval_halt or index != first_blocking:
                    continue
                self.state.ledger_record(request.signature, request.tool_call_id, attempt=False, pending=True)
                self.state.record_pending(
                    request.tool_call_id,
                    tool_name=request.tool_name,
                    arguments=request.arguments,
                    signature=request.signature,
                    pre_sha256=request.context.get("pre_sha256"),
                    fingerprint_at_request=request.context.get("fingerprint_at_request") or self.sandbox.fingerprint(),
                    step=request.step,
                    target=request.context.get("target", ""),
                )
                self.state.set_blocked(
                    "等待人工审批",
                    stop_reason=StopReason.APPROVAL_REQUIRED.value,
                    signature=request.signature,
                )
                self.audit.append(
                    "approval.requested",
                    self.state.run_id,
                    tool_call_id=request.tool_call_id,
                    actor="harness",
                    decision=Decision.REQUIRE_APPROVAL.value,
                    rule="write_requires_approval",
                    detail={
                        "signature": request.signature,
                        "tool": request.tool_name,
                        "pre_sha256": request.context.get("pre_sha256"),
                        "target": request.context.get("target", ""),
                        "step": request.step,
                    },
                )
                continue
            # 整批无法执行时，ALLOW 项既没落盘也没跑测，不能记台账、扣写预算或消耗审批。
            # 未知工具/参数错误在签名生成前就被拒绝，不能往台账写入空签名条目。
            if request.signature:
                if verdict.decision == Decision.DENY or charge_side_effects:
                    self.state.ledger_record(request.signature, request.tool_call_id)
                else:
                    self.state.ledger_record(request.signature, request.tool_call_id, attempt=False)
            # 连续计数只记录终态尝试：审批挂起与整批中止时未执行的 ALLOW 都不计入。
            if request.signature and (verdict.decision == Decision.DENY or charge_side_effects):
                self.state.record_consecutive(request.signature)
            if verdict.decision == Decision.ALLOW:
                if not charge_side_effects:
                    continue
                if request.risk == RiskClass.WRITE:
                    self.state.charge("writes", 1)
                    approval = self.state.find_approval(
                        request.signature,
                        request.context.get("fingerprint_at_request") or self.sandbox.fingerprint(),
                        request.step,
                    )
                    if approval is not None:
                        self.state.consume_approval(approval["tool_call_id"])
                    self.state.pop_pending_by_signature(request.signature)
                if request.tool_name == "run_test":
                    self.state.charge("test_runs", 1)
        self.audit.append(
            "gate.batch",
            self.state.run_id,
            actor="harness",
            decision="batch",
            rule="commit",
            detail={"step": step, "signatures": [request.signature for request in requests]},
        )

    def decision_for(self, signature: str) -> Decision | None:
        return self._decisions.get(signature)

    def clear_batch(self) -> None:
        self._decisions.clear()

    def describe(self) -> str:
        return canonical_json(
            {
                name: {
                    "risk": spec.risk.value,
                    "required": list(spec.required),
                    "optional": list(spec.optional),
                }
                for name, spec in self.specs.items()
            }
        )
