"""轨迹数据端点：GET /dataset、POST /sessions/import、DELETE /sessions/{session_id}。

依据：design/04-api-design.md §4/§5/§6、plans/DES-001（读接口）、plans/DES-002（写接口）。
路由只做请求读取与响应构造，业务逻辑位于 services（dataset_service / validation_service /
storage_service）；错误统一抛出领域异常，由 main.py 的异常处理器转换为统一错误体。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from app.schemas.trajectory import (
    ConvertResponse,
    DatasetResponse,
    DeleteResponse,
    ImportResponse,
)
from app.services import dataset_service

router = APIRouter()


@router.get(
    "/dataset",
    summary="获取合并后的轨迹数据集",
    response_model=None,
    responses={
        200: {
            "model": DatasetResponse,
            "description": "合并后的数据集（会话含派生 source）",
        }
    },
)
def get_dataset() -> dict[str, Any]:
    """返回内置示例 + 导入数据合并后的数据集，会话附加派生字段 source。"""
    return dataset_service.get_dataset()


@router.post(
    "/sessions/import",
    status_code=201,
    response_model=ImportResponse,
    summary="导入轨迹数据集",
)
async def import_sessions(request: Request) -> dict[str, Any]:
    """接收 Dataset JSON 请求体，边界校验通过后原子持久化到 data/imported/。"""
    raw_body = await request.body()
    return dataset_service.import_dataset(raw_body)


@router.post(
    "/sessions/convert",
    status_code=201,
    response_model=ConvertResponse,
    summary="一键转换 DeepSeek Harness / Pi v3 / Qoder / Codex 会话日志并导入",
)
async def convert_session_log(request: Request, filename: str = "") -> dict[str, Any]:
    """接收 DSH / Pi v3 / Qoder / Codex 会话日志原始字节，转为 schema v1.0 并导入。"""
    raw_body = await request.body()
    return dataset_service.convert_and_import_log(raw_body, filename)


@router.delete(
    "/sessions/{session_id}",
    response_model=DeleteResponse,
    summary="删除导入会话",
)
def delete_session(session_id: str) -> dict[str, Any]:
    """删除指定导入会话；内置示例会话只读（403），不存在返回 404。"""
    return dataset_service.delete_session(session_id)
