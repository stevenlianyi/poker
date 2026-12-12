"""FastAPI 应用装配：生命周期、请求号、错误映射、CORS、静态托管占位。

分层纪律（01 §2）：本文件只做装配，不写业务判断、不碰 SQL、不改房态。
"""

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from common.bizCommon import BizError
from common.loggingCommon import (
    get_logger,
    newRequestID,
    requestIDOf,
    resetRequestID,
    setRequestID,
    setup_logging,
)
from common.mysqlHandle import DBUnavailableError
from config.basicSettings import API_PREFIX, VERSION
from config.localSettings import settings
from main.api.router import api_router
from main import ws
from processor import accountService
from realtime.manager import room_manager
from schemas.common import apiErrorContent

logger = get_logger("poker.main")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.ensure_dirs()
    setup_logging()
    logger.info(
        "好友扑克后端已启动，版本 %s：env=%s，api=%s，static=%s，日志目录=%s",
        VERSION,
        settings.app_env,
        API_PREFIX,
        settings.public_url,
        settings.log_dir,
    )
    # 残留房清理（S6）：内存房态随进程消失，库里还 OPEN/PLAYING 的房一律收掉，
    # 避免出现「能进不能玩」的幽灵房（01 §9.2、S6 验收）
    try:
        await room_manager.recover_on_startup()
    except Exception as error:  # noqa: BLE001 启动清理失败不能拖住进程
        logger.warning("启动清理未完成：%s", error)
    # 账号服务只做可达性提示（短超时、绝不抛异常）：下游挂了不能拖住启动
    try:
        reachable, note = accountService.checkService()
    except Exception as error:  # noqa: BLE001 探活失败不影响启动
        reachable, note = False, f"探活异常：{type(error).__name__}"
    if reachable:
        logger.info("账号服务可达：%s（%s）", settings.account_base_url, note)
    else:
        logger.warning(
            "账号服务不可达：%s（%s）；登录/注册/找回将返回 503，已有 JWT 不受影响",
            settings.account_base_url,
            note,
        )
    yield
    room_manager.reset()
    logger.info("好友扑克后端已停止，版本 %s", VERSION)


app = FastAPI(
    title="好友扑克",
    version=VERSION,
    lifespan=lifespan,
    description="服务端权威的三族牌局：升级(双扣) / 拱猪 / 掼蛋",
)

if settings.cors_origin_list:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.middleware("http")
async def requestContext(request: Request, callNext):
    """每个请求生成 request_id：写入日志上下文与响应头 `X-Request-Id`（01 §4.1）。"""
    requestID = request.headers.get("X-Request-Id") or newRequestID()
    token = setRequestID(requestID)
    startedAt = time.perf_counter()
    statusCode = 500
    try:
        response = await callNext(request)
        statusCode = response.status_code
        response.headers["X-Request-Id"] = requestID
        return response
    finally:
        elapsedMs = (time.perf_counter() - startedAt) * 1000
        logger.info(
            "%s %s -> %s (%.1fms)",
            request.method,
            request.url.path,
            statusCode,
            elapsedMs,
        )
        resetRequestID(token)


@app.exception_handler(BizError)
async def bizErrorHandler(_: Request, exc: BizError) -> JSONResponse:
    """业务异常统一输出 04 §1 的错误体。"""
    return JSONResponse(
        status_code=exc.httpStatus,
        content=apiErrorContent(exc.code, exc.message),
    )


@app.exception_handler(RequestValidationError)
async def validationErrorHandler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Pydantic 校验失败 -> 400 BAD_REQUEST（不把内部字段结构原样抛给前端）。"""
    logger.warning("参数校验失败：%s", exc.errors()[:3])
    return JSONResponse(status_code=400, content=apiErrorContent("BAD_REQUEST"))


@app.exception_handler(DBUnavailableError)
async def dbUnavailableHandler(_: Request, exc: DBUnavailableError) -> JSONResponse:
    """数据库不可用 -> 503 DB_UNAVAILABLE（01 §8.1、04 §10.1），不把连接细节抛给前端。"""
    logger.error("数据库不可用：%s", exc)
    return JSONResponse(status_code=503, content=apiErrorContent("DB_UNAVAILABLE"))


@app.exception_handler(StarletteHTTPException)
async def httpErrorHandler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """未知 `/api/*` 路径必须返回 JSON 404（`code=NOT_FOUND`），不能是 HTML。"""
    isApi = request.url.path == API_PREFIX or request.url.path.startswith(f"{API_PREFIX}/")
    code = "NOT_FOUND" if exc.status_code == 404 else "BAD_REQUEST"
    detail = "接口不存在" if (isApi and exc.status_code == 404) else str(exc.detail or "")
    if not isApi:
        code = "NOT_FOUND" if exc.status_code == 404 else "BAD_REQUEST"
    return JSONResponse(status_code=exc.status_code, content=apiErrorContent(code, detail))


@app.exception_handler(Exception)
async def unhandledErrorHandler(_: Request, exc: Exception) -> JSONResponse:
    """兜底：未捕获异常只记日志，不回显堆栈。"""
    logger.exception("未捕获异常 requestID=%s：%s", requestIDOf(), exc)
    return JSONResponse(status_code=500, content=apiErrorContent("INTERNAL"))


app.include_router(api_router)
app.include_router(ws.router)

# 前端产物 code/frontend/dist：本地开发才挂载，生产由 Nginx 托管；
# 目录不存在时跳过挂载，API 不受影响（01 §4.1）。
_distDir = settings.frontend_dist
if _distDir.is_dir():
    app.mount(settings.public_url, StaticFiles(directory=_distDir, html=True), name="frontend")
