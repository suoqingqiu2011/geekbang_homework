"""健康检查端点：GET /api/v1/health。"""

from fastapi import APIRouter

from app import __version__
from app.schemas.common import HealthResponse

router = APIRouter()

SERVICE_NAME = "agent-trajectory-api"


@router.get("/health", response_model=HealthResponse, summary="健康检查")
def health_check() -> HealthResponse:
    """返回服务存活状态、服务名与版本号（不读取任何数据文件）。"""
    return HealthResponse(status="ok", service=SERVICE_NAME, version=__version__)
