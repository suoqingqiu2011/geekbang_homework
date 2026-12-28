"""step3 端到端：MockEmbedding / MockLLM + 临时语料跑通 A1–A8。"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any


def test_step3_full_flow_passes_a2_to_a8(
    step3_env: SimpleNamespace, capsys: Any
) -> None:
    exit_code = step3_env.run_cli()

    out = capsys.readouterr().out
    assert exit_code == 0
    assert "替换处数: 2" in out
    assert "✅ A1 更新前可召回旧值" in out
    for assertion in (
        "A2 新索引 §6 无旧值",
        "A3 新索引 §6 含新值",
        "A4 检索结果 §6 无旧值",
        "A5 检索结果 §6 有新值",
        "A6 节点数一致",
        "A7 回答使用新值",
        "A8 引用指向新分块",
    ):
        assert f"✅ {assertion}" in out
    assert "登录会话的有效期为 20 分钟" in out
    assert "全部断言通过" in out

    report = (step3_env.tmp_path / "output" / "step3_update_verify.md").read_text(encoding="utf-8")
    assert "替换处数: 2" in report
    assert "✅ A8 引用指向新分块" in report
    assert "全部断言通过" in report
    assert "❌" not in report

    text = step3_env.target.read_text(encoding="utf-8")
    assert "**20 分钟**" in text
    assert "15 分钟" not in text

    pointer = json.loads((step3_env.settings.storage_dir / "current.json").read_text(encoding="utf-8"))
    assert pointer["dir"] != step3_env.old_index_id
