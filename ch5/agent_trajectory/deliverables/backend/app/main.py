"""FastAPI 应用入口：应用工厂、中间件、统一异常处理器、路由与静态托管挂载。

实现范围（DES-001 / DES-002）：
- 中间件：CORS 白名单、请求体大小限制（413 PAYLOAD_TOO_LARGE）、请求日志（仅记录方法、路径、
  状态码与耗时，不记录请求体与轨迹原文）；
- 异常处理：AppError / StarletteHTTPException / RequestValidationError / Exception 兜底
  → 统一错误体 {"error": {"code", "message", "details"?}}；
- 路由：GET /api/v1/health、GET /api/v1/dataset、POST /api/v1/sessions/import、
  DELETE /api/v1/sessions/{session_id}（业务逻辑位于 services）；
- 静态托管：存在 FRONTEND_DIST_DIR 时托管前端构建产物并提供 SPA 回退，缺失时仅提供 API。
"""

import logging
import time
from collections.abc import Awaitable, Callable, Iterable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import AppError, error_response

logger = logging.getLogger("app")

_BODY_LIMIT_METHODS = frozenset({"POST", "PUT", "PATCH"})
_LOCATION_PREFIXES = frozenset({"body", "query", "path", "header", "cookie"})
_MAX_VALIDATION_DETAILS = 50


def _configure_logging(log_level: str) -> None:
    """按 LOG_LEVEL 配置日志级别；仅输出方法、路径、状态码等元信息，不记录请求体。"""
    level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logger.setLevel(level)


def _format_validation_path(loc: Iterable[Any]) -> str:
    """将 Pydantic 错误 loc 转为字段路径（如 sessions[0].calls[1].startTime）。"""
    parts: list[str] = []
    for index, item in enumerate(loc):
        if isinstance(item, int):
            if parts:
                parts[-1] = f"{parts[-1]}[{item}]"
            else:
                parts.append(f"[{item}]")
        else:
            text = str(item)
            if index == 0 and text in _LOCATION_PREFIXES:
                continue
            parts.append(text)
    return ".".join(parts) or "$"


def _map_http_error(status_code: int) -> tuple[str, str]:
    """将框架层 HTTP 异常状态码映射到最接近的稳定错误码与可读消息。"""
    if status_code == 404:
        return "NOT_FOUND", "接口路径不存在"
    if status_code == 405:
        return "NOT_FOUND", "请求方法不被允许"
    if status_code == 413:
        return "PAYLOAD_TOO_LARGE", "请求体大小超过限制"
    if status_code == 422:
        return "VALIDATION_ERROR", "请求参数校验失败"
    if status_code >= 500:
        return "INTERNAL_ERROR", "服务内部错误"
    return "NOT_FOUND", "请求无法处理"


async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    """领域异常 -> 统一错误体。"""
    return error_response(exc.status_code, exc.code, exc.message, exc.details)


async def _handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """框架层 HTTP 异常（404/405 等）-> 统一错误体。"""
    code, message = _map_http_error(exc.status_code)
    return error_response(exc.status_code, code, message)


async def _handle_request_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """请求参数校验失败 -> 422 VALIDATION_ERROR，details 由 loc/msg 生成且最多 50 条。"""
    errors = exc.errors()
    details = [
        {
            "path": _format_validation_path(error.get("loc", ())),
            "message": str(error.get("msg", "参数校验失败")),
        }
        for error in errors[:_MAX_VALIDATION_DETAILS]
    ]
    message = "请求参数校验失败"
    if len(errors) > _MAX_VALIDATION_DETAILS:
        message = (
            f"请求参数校验失败（错误数量超过 {_MAX_VALIDATION_DETAILS} 条，"
            f"仅返回前 {_MAX_VALIDATION_DETAILS} 条）"
        )
    return error_response(422, "VALIDATION_ERROR", message, details)


async def _handle_unexpected_exception(request: Request, exc: Exception) -> JSONResponse:
    """未预期异常兜底 -> 500 INTERNAL_ERROR，不向客户端泄漏堆栈与内部路径。"""
    logger.error("未处理异常: %s %s", request.method, request.url.path, exc_info=exc)
    return error_response(500, "INTERNAL_ERROR", "服务内部错误")


def _mount_frontend(app: FastAPI, dist_dir: Path) -> None:
    """前端构建产物存在时托管静态资源并提供 SPA 回退；不存在则跳过且不报错。"""
    index_file = dist_dir / "index.html"
    if not (dist_dir.is_dir() and index_file.is_file()):
        logger.info("未找到前端构建产物目录，跳过静态托管，仅提供 API：%s", dist_dir)
        return

    dist_root = dist_dir.resolve()
    app.mount(
        "/assets",
        StaticFiles(directory=dist_dir / "assets", check_dir=False),
        name="assets",
    )

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str) -> Response:
        if full_path == "api" or full_path.startswith("api/"):
            return error_response(404, "NOT_FOUND", "接口路径不存在")
        if full_path:
            candidate = (dist_root / full_path).resolve()
            # 仅托管 dist 目录内真实存在的文件，防止路径穿越；其余非 /api 路径回退 SPA 入口
            if candidate.is_file() and candidate.is_relative_to(dist_root):
                return FileResponse(candidate)
        return FileResponse(index_file)


def create_app() -> FastAPI:
    """应用工厂：装配中间件、异常处理器、路由与静态托管。"""
    settings: Settings = get_settings()
    _configure_logging(settings.log_level)

    app = FastAPI(title="Agent Trajectory Visualizer API", version=__version__)

    @app.middleware("http")
    async def limit_request_body(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        # 请求体大小限制：在路由与 JSON 解析之前依据 Content-Length 判定；
        # 路由层读取请求体后还会按实际字节数再次校验（覆盖无 Content-Length 的流式请求）。
        if request.method in _BODY_LIMIT_METHODS:
            content_length = request.headers.get("content-length")
            if content_length is not None:
                try:
                    length = int(content_length)
                except ValueError:
                    length = 0
                # 一键转换端点接收 DSH 原始日志包，使用独立的更大上限
                is_convert = request.url.path.rstrip("/").endswith("/sessions/convert")
                limit_bytes = (
                    settings.max_convert_bytes if is_convert else settings.max_import_bytes
                )
                if length > limit_bytes:
                    logger.warning("请求体超过大小限制: %s %s", request.method, request.url.path)
                    message = (
                        f"请求体大小超过 {limit_bytes // (1024 * 1024)}MB 限制"
                        if is_convert
                        else "请求体大小超过 5MB 限制"
                    )
                    return error_response(
                        413,
                        "PAYLOAD_TOO_LARGE",
                        message,
                        [
                            {
                                "path": "$",
                                "message": f"请求体大小超过 {limit_bytes} 字节上限",
                            }
                        ],
                    )
        return await call_next(request)

    @app.middleware("http")
    async def log_request(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        # 请求日志：仅记录方法、路径、状态码与耗时等元信息，不记录请求体、轨迹原文与 Token。
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            elapsed_ms = (time.perf_counter() - started) * 1000
            logger.error("请求处理异常: %s %s %.1fms", request.method, request.url.path, elapsed_ms)
            raise
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.info(
            "请求完成: %s %s -> %s %.1fms",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response

    # CORS 在请求体大小与请求日志中间件之后注册，位于最外层，保证 413 等错误响应同样携带 CORS 头。
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(RequestValidationError, _handle_request_validation_error)
    app.add_exception_handler(Exception, _handle_unexpected_exception)

    app.include_router(api_router)
    _mount_frontend(app, settings.frontend_dist_dir)

    return app


app = create_app()
