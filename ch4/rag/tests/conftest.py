"""让 tests/ 下的用例可以直接 import rag_core，并提供 step3 端到端测试夹具。"""

from __future__ import annotations

import re
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Sequence

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STEP3_DOC_15 = """## 6. 会话有效期

登录成功后，`src/services/auth-service.ts` 会调用 `issueAccessToken` 签发访问令牌。
该访问令牌对应的登录会话有效期为 **15 分钟**。

- 有效期起点：`POST /api/login` 返回 `accessToken` 的时刻。
- 有效期终点：超过 15 分钟后，客户端必须重新登录以获取新的 `accessToken`。
"""


@pytest.fixture
def step3_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """临时语料 + MockEmbedding/MockLLM 的 step3 公开入口测试环境（已预建 15 分钟旧索引）。"""
    from llama_index.core.base.llms.types import ChatMessage, ChatResponse, MessageRole
    from llama_index.core.embeddings.mock_embed_model import MockEmbedding
    from llama_index.core.llms.mock import MockLLM

    import rag_core.providers as providers
    from rag_core.config import load_settings
    from rag_core.corpus import build_corpus
    from rag_core.indexer import build_index
    from scripts import step3_update_verify as step3

    class _EvidenceCitationMockLLM(MockLLM):
        """从 prompt 证据中挑出含「20 分钟」的编号来引用，不假设目标节点固定排第 1。"""

        def chat(self, messages: Sequence[ChatMessage], **kwargs: Any) -> ChatResponse:
            prompt = "\n".join(str(message.content) for message in messages)
            citation = 1
            matches = list(re.finditer(r"\[(\d+)\]\s*来源:", prompt))
            for index, match in enumerate(matches):
                end = matches[index + 1].start() if index + 1 < len(matches) else len(prompt)
                if "20 分钟" in prompt[match.start():end]:
                    citation = int(match.group(1))
                    break
            return ChatResponse(
                message=ChatMessage(
                    role=MessageRole.ASSISTANT,
                    content=f"登录会话的有效期为 20 分钟 [{citation}]。",
                )
            )

    data_dir = tmp_path / "data"
    target = data_dir / "artifacts" / "login-flow.md"
    target.parent.mkdir(parents=True)
    target.write_bytes(STEP3_DOC_15.encode("utf-8"))
    (data_dir / "README_login_demo.md").write_bytes(
        "# Login Demo\n\n- `src/routes/login.ts`: 登录入口，`POST /api/login`\n".encode("utf-8")
    )

    base = load_settings("embed")
    settings = replace(
        base,
        data_dir=data_dir,
        storage_dir=tmp_path / "storage",
        output_dir=tmp_path / "output",
        embed_backend="local",
        embed_model="mock-embed",
        embed_dim=8,
        embed_key_env="",
        embed_base_url="",
        # 临时语料只有 2 个节点：候选深度同步调小，满足 bm25s 的 k <= 文档数约束，
        # 同时保证两路检索都覆盖全部节点，让 A1–A8 的断言不受 MockEmbedding 随机排序干扰。
        top_k=2,
        candidate_k=2,
        question="登录会话的有效期是多少分钟？",
    )
    model = MockEmbedding(embed_dim=8)
    llm = _EvidenceCitationMockLLM()
    old_index_id, _ = build_index(settings, model, build_corpus(settings))

    monkeypatch.setattr(step3, "load_settings", lambda *args, **kwargs: settings)
    monkeypatch.setattr(step3, "get_embed_model", lambda _settings: model)
    monkeypatch.setattr(step3, "get_llm", lambda _config: llm)
    monkeypatch.setattr(step3, "REPORT", tmp_path / "output" / "step3_update_verify.md")
    monkeypatch.setattr(step3, "REPORT_RESTORE", tmp_path / "output" / "step3_restore.md")
    monkeypatch.setattr(providers, "get_llm", lambda _config: llm)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")

    def run_cli(*argv: str) -> int:
        monkeypatch.setattr(sys, "argv", ["step3_update_verify.py", *argv])
        monkeypatch.setattr(step3, "ensure_utf8_stdio", lambda: None)
        return step3.main()

    return SimpleNamespace(
        step3=step3,
        settings=settings,
        target=target,
        model=model,
        old_index_id=old_index_id,
        tmp_path=tmp_path,
        run_cli=run_cli,
    )
