"""完成契约检查：只认当前指纹下的最新真实测试证据。"""

from __future__ import annotations

from typing import Any

from contracts import Evidence
from policy import HarnessPolicy
from state_store import StateStore


class CompletionChecker:
    def __init__(self, state: StateStore, policy: HarnessPolicy, fingerprint_fn: Any) -> None:
        self.state = state
        self.policy = policy
        self.fingerprint_fn = fingerprint_fn

    def issues(self) -> list[str]:
        current = self.fingerprint_fn()
        problems: list[str] = []
        open_writes = self.state.open_writes()
        if open_writes:
            problems.append(f"存在未对账的写入意图（{len(open_writes)} 条），需先 reconcile 后再完成")
        open_tests = self.state.open_tests()
        if open_tests:
            problems.append(f"存在未销记的测试意图（{len(open_tests)} 条），需先 abandon_tests 后再完成")
        for scope in self.policy.required_scopes:
            item = self.latest_acceptance(scope)
            if item is None:
                problems.append(
                    f"缺少 scope={scope} 的测试证据：自报记录不是交付物，必须运行对应测试套件"
                )
                continue
            evidence = Evidence.from_dict(item)
            if not evidence.is_passing():
                problems.append(f"scope={scope} 的最新测试证据未通过（{evidence.kind}）")
            if evidence.fingerprint != current:
                problems.append(f"scope={scope} 的测试证据已过期：工区已变化，需重跑当前版本")
        return problems

    def latest_acceptance(self, scope: str) -> dict[str, Any] | None:
        items = [
            item
            for item in self.state.evidence()
            if item.get("scope") == scope and Evidence.from_dict(item).is_acceptance()
        ]
        if not items:
            return None
        return max(items, key=lambda item: int(item.get("seq", 0)))

    def missing(self) -> list[str]:
        return self.issues()

    def check(self) -> tuple[bool, str]:
        problems = self.issues()
        if problems:
            return False, "；".join(problems)
        return True, "ok"

    def rejections(self) -> list[str]:
        return self.issues()
