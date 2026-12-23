"""领域异常与统一错误响应体构造。

依据：design/04-api-design.md §7（错误码与错误响应）、design/02-system-architecture.md §6.3/§6.4。
"""

from typing import Any

from fastapi.responses import JSONResponse


class AppError(Exception):
    """领域异常基类，携带 HTTP 状态码、稳定错误码、可读消息与可选字段级明细。"""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


class InvalidJsonError(AppError):
    """请求体为空、非合法 UTF-8、JSON 语法错误或顶层非对象（400 INVALID_JSON）。"""

    def __init__(
        self,
        message: str = "请求体不是合法的 JSON",
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(400, "INVALID_JSON", message, details)


class PayloadTooLargeError(AppError):
    """导入请求体超过 MAX_IMPORT_BYTES 上限（413 PAYLOAD_TOO_LARGE）。"""

    def __init__(
        self,
        message: str = "请求体大小超过 5MB 限制",
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(413, "PAYLOAD_TOO_LARGE", message, details)


class ValidationFailedError(AppError):
    """导入数据结构/字段/枚举/时间/引用校验失败（422 VALIDATION_ERROR）。"""

    def __init__(
        self,
        message: str = "轨迹数据校验失败",
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(422, "VALIDATION_ERROR", message, details)


class DuplicateSessionIdError(AppError):
    """导入的 session.id 与示例、已导入数据或本次请求内其他会话重复（409）。"""

    def __init__(
        self,
        message: str = "会话 ID 已存在",
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(409, "DUPLICATE_SESSION_ID", message, details)


class ReadonlySessionError(AppError):
    """内置示例会话只读，不可删除（403 READONLY_SESSION）。"""

    def __init__(self, message: str = "内置示例会话为只读，不可删除") -> None:
        super().__init__(403, "READONLY_SESSION", message)


class SessionNotFoundError(AppError):
    """删除目标会话不存在（404 SESSION_NOT_FOUND）。"""

    def __init__(self, message: str = "会话不存在或已被删除") -> None:
        super().__init__(404, "SESSION_NOT_FOUND", message)


class ConversionFailedError(AppError):
    """DeepSeek Harness 会话日志无法解析或转换失败（422 CONVERSION_FAILED）。"""

    def __init__(
        self,
        message: str = "DeepSeek Harness 日志转换失败",
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(422, "CONVERSION_FAILED", message, details)


class StorageError(AppError):
    """数据文件读取/解析/原子写入/删除失败（500 STORAGE_ERROR）。"""

    def __init__(self, message: str = "轨迹数据存储读取或写入失败") -> None:
        super().__init__(500, "STORAGE_ERROR", message)


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, str]] | None = None,
) -> JSONResponse:
    """构造统一错误体 {"error": {"code", "message", "details"?}}；details 为空时省略该键。"""
    error: dict[str, Any] = {"code": code, "message": message}
    if details:
        error["details"] = details
    return JSONResponse(status_code=status_code, content={"error": error})
