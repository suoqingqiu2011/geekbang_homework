"""会话日志转换器包：按 Agent 日志格式拆分（DSH / Pi v3 / Qoder / Codex）。

对外仅暴露转换入口 `convert_bytes` 与 `DEFAULT_RAW_LIMIT`。
"""

from app.services.converters.common import DEFAULT_RAW_LIMIT
from app.services.converters.pipeline import convert_bytes

__all__ = ["DEFAULT_RAW_LIMIT", "convert_bytes"]
