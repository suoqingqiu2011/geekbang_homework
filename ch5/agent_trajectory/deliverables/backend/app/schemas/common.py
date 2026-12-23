"""通用模型：统一错误体与健康检查响应。"""

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    """字段级错误明细。"""

    path: str
    message: str


class ErrorBody(BaseModel):
    """错误主体：稳定错误码、可读消息与可选明细列表。"""

    code: str
    message: str
    details: list[ErrorDetail] | None = None


class ErrorResponse(BaseModel):
    """统一错误响应外壳：{"error": {...}}。"""

    error: ErrorBody


class HealthResponse(BaseModel):
    """健康检查响应示例。"""

    status: str
    service: str
    version: str
