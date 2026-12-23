"""API v1 聚合路由：前缀 /api/v1，挂载 health 与 trajectory 路由。"""

from fastapi import APIRouter

from app.api.v1.routes import health, trajectory

api_router = APIRouter(prefix="/api/v1", tags=["v1"])
api_router.include_router(health.router)
api_router.include_router(trajectory.router)
