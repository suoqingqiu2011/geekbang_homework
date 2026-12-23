"""兼容入口：会话日志转换实现已拆分到 `app/services/converters/`。

- `converters/pipeline.py`：转换流水线（`convert_bytes`）
- `converters/common.py`：公共工具（解压、解析、归一化、Session 收尾）
- `converters/dsh.py`、`pi.py`、`qoder.py`、`codex.py`：各日志格式映射

保留本模块以兼容既有导入路径（`from app.services import dsh_converter`）。
"""

from app.services.converters import DEFAULT_RAW_LIMIT, convert_bytes

__all__ = ["DEFAULT_RAW_LIMIT", "convert_bytes"]
