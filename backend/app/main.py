"""FastAPI 应用入口。

- 启动时初始化数据库表与 LangGraph agent(SqliteSaver checkpoint)。
- 开启 CORS 允许前端 http://localhost:3000。
- 挂载会话、模型、聊天、文档四组路由(均挂在 /api 前缀下)。
- 注册全局业务异常处理器,统一错误响应格式。
- lifespan 中按顺序初始化全部 RAG 组件并填充全局容器(container),
  各组件失败不阻断启动(仅打印 ERROR 日志),database.init_db 失败除外。
"""

import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import config, database, rag
from .core.exceptions import AppException
from .rag import container
from .rag import chain  # noqa: F401 - 触发模块加载,使 rag.chain 可作为属性访问
from .routers import chat, conversations, documents, models, practice
from .utils.logger import setup_logging

# 配置日志系统(必须在所有业务模块初始化前调用,确保日志格式统一)
setup_logging()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期:启动时初始化资源,关闭时释放。

    初始化顺序:
    1. database.init_db() —— 建表(失败则应用终止)
    2. 预热 Embedding(DashScopeEmbeddings 实例化,模块单例缓存)
    3. VectorStore(Milvus 持久化客户端)
    4. SparseRetriever(BM25 + jieba,加载持久化索引)
    5. HybridRetriever(注入 VectorStore + SparseRetriever)
    6. Reranker(CrossEncoder;RERANKER_ENABLED=false 时 model=None)
    7. QueryOptimizer(注入 LLM)
    8. init_agent(checkpointer + retrieve_questions 工具)

    关闭顺序:
    1. 持久化 BM25 索引(sparse_retriever.save())
    2. close_agent(清空缓存并关闭共享 sqlite 连接)

    各 RAG 组件初始化失败时不阻断应用启动,仅打印 ERROR 日志,
    container 中对应变量保持 None,后续 DocumentService 调用时会抛
    RuntimeError 提示。database.init_db() 失败除外,会终止启动。
    """
    # ===== 启动 =====

    # 1. 建表(必须成功,否则应用无法启动)
    database.init_db()
    logger.info("数据库表初始化完成")

    # 2. 预热 Embedding(按 EMBEDDING_PROVIDER 分发:dashscope 或 ollama,结果由模块单例缓存)
    try:
        from .core.embedding import get_embedding

        logger.info(
            "开始初始化 Embedding 模型(provider=%s)", config.settings.EMBEDDING_PROVIDER
        )
        get_embedding()
        logger.info("Embedding 模型初始化完成")
    except Exception as exc:  # noqa: BLE001 - 预热失败不阻断启动
        logger.error("Embedding 初始化失败:%s", exc)

    # 3. 初始化全局 VectorStore(Milvus 持久化客户端)
    try:
        from .rag.vectorstore import VectorStore

        logger.info("开始初始化 VectorStore(Milvus)")
        container.vector_store = VectorStore()
        logger.info("VectorStore 初始化完成")
    except Exception as exc:  # noqa: BLE001 - 失败不阻断启动,container 保持 None
        logger.error("VectorStore 初始化失败:%s", exc)

    # 4. 初始化全局 SparseRetriever(BM25 + jieba,加载持久化索引，用于稀疏检索)
    try:
        from .rag.sparse_retriever import SparseRetriever

        logger.info("开始初始化 SparseRetriever(BM25)")
        container.sparse_retriever = SparseRetriever()
        logger.info("SparseRetriever 初始化完成")
    except Exception as exc:  # noqa: BLE001 - 失败不阻断启动,container 保持 None
        logger.error("SparseRetriever 初始化失败:%s", exc)

    # 5. 初始化全局 HybridRetriever(注入 VectorStore + SparseRetriever)
    if container.vector_store is not None and container.sparse_retriever is not None:
        try:
            from .rag.hybrid_retriever import HybridRetriever

            logger.info("开始初始化 HybridRetriever(稠密 + 稀疏 + RRF)")
            container.hybrid_retriever = HybridRetriever(
                container.vector_store, container.sparse_retriever
            )
            logger.info("HybridRetriever 初始化完成")
        except Exception as exc:  # noqa: BLE001 - 失败不阻断启动
            logger.error("HybridRetriever 初始化失败:%s", exc)
    else:
        logger.warning(
            "跳过 HybridRetriever 初始化:前置 VectorStore/SparseRetriever 未就绪"
        )

    # 6. 初始化 Reranker模型 —— 同步加载
    try:
        from .core.reranker import get_reranker
        from .rag.reranker import Reranker

        cross_encoder = get_reranker()  # RERANKER_ENABLED=false 时返回 None
        if cross_encoder is not None:
            container.reranker = Reranker(cross_encoder)
        else:
            container.reranker = Reranker(None)
            logger.info("Reranker 已禁用(RERANKER_ENABLED=false)，使用降级透传")
    except Exception as exc:  # noqa: BLE001 - 加载失败不阻断服务
        logger.error("Reranker 加载失败，使用降级透传:%s", exc, exc_info=True)
        container.reranker = Reranker(None)

    # 7. 初始化 QueryOptimizer(注入 LLM;LLM 构建失败时不注入,llm=None 降级)
    try:
        from .rag.chain import build_llm
        from .rag.query_optimizer import QueryOptimizer

        logger.info("开始初始化 QueryOptimizer")
        llm = None
        try:
            llm = build_llm(config.DEFAULT_MODEL_ID)
        except Exception as exc:  # noqa: BLE001 - LLM 构建失败时降级为 None
            logger.warning("LLM 构建失败,QueryOptimizer 降级为透传:%s", exc)
        container.query_optimizer = QueryOptimizer(llm)
        if llm is not None:
            logger.info("QueryOptimizer 初始化完成 (LLM 已注入)")
        else:
            logger.info("QueryOptimizer 初始化完成 (LLM 注入失败,降级透传)")
    except Exception as exc:  # noqa: BLE001 - 失败不阻断启动
        logger.error("QueryOptimizer 初始化失败:%s", exc)

    # 8. 初始化 Agent(checkpointer + retrieve_questions 工具 + create_agent)
    try:
        rag.chain.init_agent()
        logger.info("Agent 初始化完成")
    except Exception as exc:  # noqa: BLE001 - agent 失败不阻断 HTTP 服务启动
        logger.error("Agent 初始化失败:%s", exc)

    yield

    # ===== 关闭 =====

    # 1. 持久化 BM25 索引(失败仅打印日志,不影响后续关闭)
    if container.sparse_retriever is not None:
        try:
            container.sparse_retriever.save()
            logger.info("BM25 索引持久化完成")
        except Exception as exc:  # noqa: BLE001 - 关闭阶段异常不应传播
            logger.error("BM25 索引持久化失败:%s", exc)

    # 2. 关闭 agent(清空缓存并关闭共享 sqlite 连接,幂等)
    try:
        rag.chain.close_agent()
        logger.info("Agent 已关闭,sqlite 连接已释放")
    except Exception as exc:  # noqa: BLE001 - 关闭阶段异常不应传播
        logger.error("Agent 关闭失败:%s", exc)

    # 3. 释放 CUDA 显存(避免进程退出时 PyTorch CUDA 清理阻塞)
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            logger.info("CUDA 显存已释放")
    except Exception:  # noqa: BLE001 - torch 未安装或无 CUDA 时静默跳过
        pass


app = FastAPI(title="Agent API", version="1.0.0", lifespan=lifespan)

# CORS:允许前端访问(经 Vite proxy 转发时同源,但直连场景需要)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载路由(各 router 已带 prefix="/api")
app.include_router(conversations.router)
app.include_router(models.router)
app.include_router(chat.router)
app.include_router(documents.router)
app.include_router(practice.router)


@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    """全局业务异常处理器:统一错误响应格式。

    Service 层抛出的 ``AppException`` 由本处理器捕获,返回统一结构:

        {"code": "NOT_FOUND", "message": "文档不存在: xxx", "detail": null}
    """
    return JSONResponse(
        status_code=exc.status,
        content={"code": exc.code, "message": exc.message, "detail": None},
    )


@app.get("/")
def root():
    """根路径健康检查。"""
    return {"msg": "Agent API", "status": "ok", "docs": "/docs"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8080)
