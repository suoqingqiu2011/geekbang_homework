"""策略与结果对象：预算、重复上限、审批与测试套件配置。"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Any

from contracts import BudgetLimits, RiskClass

DEFAULT_SUITES: dict[str, list[str]] = {
    "target": ["tests/test_target.py"],
    "boundary": ["tests/test_boundary.py"],
    "regression": ["tests/test_regression.py"],
}


@dataclass
class HarnessPolicy:
    required_scopes: tuple[str, ...] = ("target",)
    max_steps: int = 12
    max_tool_calls: int = 40
    max_writes: int = 10
    max_test_runs: int = 8
    max_seconds: float = 180.0
    repeat_limit_write: int = 2
    repeat_limit_read: int = 6
    repeat_limit_control: int = 8
    repeat_limit_consecutive: int = 2
    pending_retry_limit: int = 3
    command_timeout: float = 30.0
    approval_ttl_steps: int = 3
    writable_zones: tuple[str, ...] = ("artifacts", "src")
    require_write_approval: bool = True
    suites: dict[str, list[str]] = field(default_factory=lambda: {k: list(v) for k, v in DEFAULT_SUITES.items()})

    def __post_init__(self) -> None:
        for name in (
            "repeat_limit_write",
            "repeat_limit_read",
            "repeat_limit_control",
            "repeat_limit_consecutive",
            "pending_retry_limit",
        ):
            if int(getattr(self, name)) <= 0:
                raise ValueError(f"{name} 必须大于 0")

    def limits(self) -> BudgetLimits:
        return BudgetLimits(
            max_steps=self.max_steps,
            max_tool_calls=self.max_tool_calls,
            max_writes=self.max_writes,
            max_test_runs=self.max_test_runs,
            max_seconds=self.max_seconds,
        )

    def cumulative_repeat_limit_for(self, risk: RiskClass) -> int:
        if risk == RiskClass.WRITE:
            return int(self.repeat_limit_write)
        if risk == RiskClass.CONTROL:
            return int(self.repeat_limit_control)
        return int(self.repeat_limit_read)

    def suite_command(self, scope: str) -> list[str]:
        if scope not in self.suites:
            raise ValueError(f"未知测试范围：{scope}；可用：{sorted(self.suites)}")
        targets = self.suites[scope]
        return [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *targets]


@dataclass
class HarnessResult:
    run_id: str
    status: str
    stop_reason: str | None
    output: Any = None
    raw_output: Any = None
    step: int = 0
    tool_calls: int = 0
    writes: int = 0
    test_runs: int = 0
    fingerprint: str | None = None
    pending: list[dict[str, Any]] = field(default_factory=list)
    blocked: dict[str, Any] | None = None
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "stop_reason": self.stop_reason,
            "output": self.output,
            "raw_output": self.raw_output,
            "step": self.step,
            "tool_calls": self.tool_calls,
            "writes": self.writes,
            "test_runs": self.test_runs,
            "fingerprint": self.fingerprint,
            "pending": self.pending,
            "blocked": self.blocked,
            "message": self.message,
        }
