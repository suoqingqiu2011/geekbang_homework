"""轨迹领域 Pydantic 模型（camelCase 字段，schema v1.0）。

依据：design/03-database-design.md §3（实体与字段定义）、§5（派生字段与视图模型）、
design/04-api-design.md §4/§5/§6（接口响应结构）、design/05-frontend-design.md §5.2。

约定（TD-11）：Python 属性使用 snake_case，通过 alias 映射为 JSON camelCase；
`model_dump(by_alias=True, exclude_unset=True)` 仅输出输入中出现过的字段，
从而保留原始字段集合、忽略 `source` 等附加字段并不写入派生字段。
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

# JSON number（整数或浮点数）；约束（有限数、≥0、整数毫秒等）由 validation_service 校验
JsonNumber = int | float


class CallType(StrEnum):
    """调用类型：用户输入 / 模型调用 / 工具调用 / 系统事件。"""

    user = "user"
    llm = "llm"
    tool = "tool"
    system = "system"


class CallStatus(StrEnum):
    """调用状态：成功 / 失败 / 已取消 / 进行中。"""

    success = "success"
    error = "error"
    cancelled = "cancelled"
    running = "running"


class SessionStatus(StrEnum):
    """会话状态；会话失败为 failed，调用失败为 error，二者不可混用。"""

    success = "success"
    failed = "failed"
    cancelled = "cancelled"
    running = "running"


class SessionSource(StrEnum):
    """API 派生字段 Session.source：内置示例 / 本地导入（不持久化）。"""

    sample = "sample"
    imported = "imported"


class _Model(BaseModel):
    """公共模型配置：忽略未知附加字段，允许按字段名或 alias 构造。"""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class ErrorInfo(_Model):
    """调用错误信息；status=error 时必填。"""

    code: str
    message: str
    detail: str | None = None


class TokenUsage(_Model):
    """Token 用量；若提供 tokenUsage 则 total 必填。"""

    input: JsonNumber | None = None
    output: JsonNumber | None = None
    total: JsonNumber


class Timing(_Model):
    """请求计时；各子字段均可选。"""

    time_to_first_token_ms: JsonNumber | None = Field(
        default=None, alias="timeToFirstTokenMs"
    )
    generation_ms: JsonNumber | None = Field(default=None, alias="generationMs")
    throughput_tok_per_sec: JsonNumber | None = Field(
        default=None, alias="throughputTokPerSec"
    )


class Round(_Model):
    """轮次概览（可选）；用于展示轮次标题与一致性检查。"""

    round: int
    title: str | None = None
    start_time: str | None = Field(default=None, alias="startTime")
    end_time: str | None = Field(default=None, alias="endTime")
    call_ids: list[str] | None = Field(default=None, alias="callIds")


class Call(_Model):
    """单次调用记录。"""

    id: str
    parent_id: str | None = Field(alias="parentId")
    round: int
    turn: int | None = None
    seq: int
    type: CallType
    name: str
    status: CallStatus
    start_time: str = Field(alias="startTime")
    end_time: str | None = Field(default=None, alias="endTime")
    duration_ms: JsonNumber | None = Field(default=None, alias="durationMs")
    summary: str
    preview: str | None = None
    raw: dict[str, Any] | str | None = None
    error: ErrorInfo | None = None
    token_usage: TokenUsage | None = Field(default=None, alias="tokenUsage")
    timing: Timing | None = None


class Session(_Model):
    """会话记录（数据文件与导入请求中的原生字段）。"""

    id: str
    workspace_id: str = Field(alias="workspaceId")
    title: str
    agent: str
    model: str
    status: SessionStatus
    start_time: str = Field(alias="startTime")
    end_time: str = Field(alias="endTime")
    total_duration_ms: JsonNumber | None = Field(default=None, alias="totalDurationMs")
    rounds: list[Round] | None = None
    calls: list[Call]


class SessionWithSource(Session):
    """GET /api/v1/dataset 响应中的会话：原始字段 + API 派生字段 source。"""

    source: SessionSource


class Workspace(_Model):
    """工作区。"""

    id: str
    name: str


class Dataset(_Model):
    """顶层数据集（示例文件、导入文件与导入请求体结构）。"""

    schema_version: str = Field(alias="schemaVersion")
    generated_at: str = Field(alias="generatedAt")
    workspaces: list[Workspace]
    sessions: list[Session]


class DatasetResponse(_Model):
    """GET /api/v1/dataset 响应结构（会话含派生 source）。"""

    schema_version: str = Field(alias="schemaVersion")
    generated_at: str = Field(alias="generatedAt")
    workspaces: list[Workspace]
    sessions: list[SessionWithSource]


class ImportResponse(_Model):
    """POST /api/v1/sessions/import 成功响应（201 Created）。"""

    import_id: str = Field(alias="importId")
    imported_count: int = Field(alias="importedCount")
    imported_session_ids: list[str] = Field(alias="importedSessionIds")
    imported_workspace_ids: list[str] = Field(alias="importedWorkspaceIds")


class ConvertResponse(ImportResponse):
    """POST /api/v1/sessions/convert 成功响应（201）：导入结果 + 生成的 schema v1.0 数据集。"""

    dataset: dict[str, Any]


class DeleteResponse(_Model):
    """DELETE /api/v1/sessions/{session_id} 成功响应（200 OK）。"""

    deleted: bool
    session_id: str = Field(alias="sessionId")
