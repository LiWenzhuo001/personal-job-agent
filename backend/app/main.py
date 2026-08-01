"""FastAPI 应用入口——启动、中间件、健康检查。

职责：
1. 应用生命周期管理（lifespan）：建目录、连库建表、预热 embedding
2. CORS 中间件配置
3. 路由注册（/api/chat、/api/kb、/api/resume）
4. 健康检查接口（/health）
"""

import asyncio
import os
import time
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from contextlib import asynccontextmanager

from app.config import settings
from app.api import chat, knowledge, resume
from app.db import init_db, async_engine
from app.core.logging_config import get_logger, new_request_id
from app.core.metrics import metrics
from app.core.context import set_current_user, reset_current_user, get_current_user
from sqlalchemy import text as sql_text

log = get_logger("api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(settings.raw_dir, exist_ok=True)
    # 等待 Postgres 就绪并建表（含 pgvector 扩展与 HNSW 索引）；
    # 若仍连不上则告警但不阻断启动
    app.state.db_ready = False
    try:
        await init_db()
        app.state.db_ready = True
    except Exception as e:  # noqa: BLE001
        print(f"[WARNING] PostgreSQL 初始化失败，数据库相关功能将不可用：{e}")

    # 预热 embedding 模型：本地模型首次加载需读盘（必要时经镜像下载），
    # 提前在启动阶段完成，避免首个聊天请求被阻塞到网关超时。
    if settings.embedding_provider == "local":
        try:
            from app.core.embed import get_embeddings

            await asyncio.to_thread(get_embeddings)
            print("[INFO] embedding 模型预热完成")
        except Exception as e:  # noqa: BLE001
            print(f"[WARNING] embedding 模型预热失败：{e}")

    # 预热 cross-encoder 重排模型：首次启用会下载（走 HF_ENDPOINT 镜像）。
    # 提前加载，避免首个检索请求被大模型下载阻塞；失败仅告警，不阻断启动。
    if settings.enable_reranker:
        try:
            from app.core.rerank import get_reranker

            await asyncio.to_thread(get_reranker)
            print(f"[INFO] reranker 模型预热完成（{settings.reranker_model}）")
        except Exception as e:  # noqa: BLE001
            print(f"[WARNING] reranker 模型预热失败（检索将回退为重排关闭）：{e}")
    yield


app = FastAPI(title="李文卓求职 Agent", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """为每个请求分配 request_id，记录方法/路径/状态码/耗时（毫秒），并埋点错误计数。

    注意：不读取响应体，避免破坏 SSE 流式（/api/chat）传输。
    """

    async def dispatch(self, request: Request, call_next):
        rid = new_request_id()
        request.state.request_id = rid
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            metrics.error()
            log.error("request.failed", request_id=rid, path=request.url.path)
            raise
        duration_ms = (time.perf_counter() - start) * 1000
        metrics.record_latency("request", duration_ms)
        if response.status_code >= 500:
            metrics.error()
        log.info(
            "request.handled",
            request_id=rid,
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            latency_ms=round(duration_ms, 1),
        )
        response.headers["X-Request-ID"] = rid
        return response


class AuthMiddleware(BaseHTTPMiddleware):
    """可选的 Bearer Token 鉴权 + 多租户 user_id 注入。

    - 未配置 API_TOKENS（默认）：关闭鉴权，user_id 统一取默认用户，行为与旧版一致。
    - 已配置：要求 Authorization: Bearer <token>，令牌前缀（user:token 的 user）即
      user_id，写入请求级 ContextVar 供数据层做行级隔离；/health、/metrics 免鉴权。
    """

    _PUBLIC_PATHS = {"/health", "/metrics"}

    async def dispatch(self, request: Request, call_next):
        if not settings.auth_enabled or request.url.path in self._PUBLIC_PATHS:
            token = set_current_user(settings.default_user)
            try:
                return await call_next(request)
            finally:
                reset_current_user(token)

        auth = request.headers.get("Authorization", "")
        user_id = None
        if auth.startswith("Bearer "):
            bearer = auth[7:].strip()
            for uid, tok in settings.api_tokens.items():
                if bearer == tok:
                    user_id = uid
                    break
        if not user_id:
            return JSONResponse(
                status_code=401,
                content={"detail": "未授权：缺少或无效的 API Token"},
            )

        token = set_current_user(user_id)
        try:
            response = await call_next(request)
            response.headers["X-User-ID"] = user_id
            return response
        finally:
            reset_current_user(token)


app.add_middleware(AuthMiddleware)
app.add_middleware(RequestLoggingMiddleware)

app.include_router(chat.router, prefix="/api")
app.include_router(knowledge.router, prefix="/api")
app.include_router(resume.router, prefix="/api")


@app.get("/health")
async def health():
    db_ok = getattr(app.state, "db_ready", False)
    if db_ok:
        try:
            async with async_engine.connect() as conn:
                await conn.execute(sql_text("SELECT 1"))
        except Exception:
            db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "unavailable",
        "message": "个人求职 Agent 服务正常" if db_ok else "数据库不可用",
    }


@app.get("/metrics")
async def metrics_endpoint():
    """暴露进程内基础观测指标（计数 + 延迟分位），供简单监控/自测使用。"""
    return JSONResponse(metrics.snapshot())

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8001,
        reload=False,  # 开发想要热重载可改成 True
    )
