"""RAG Chain 模块:LangGraph agent 构建 + 流式 SSE 封装(面试鸭题库场景)。

本模块为"面试鸭"题库问答场景定制,采用多 agent 架构:
- 主 agent:面试问答助手,负责理解用户问题、调度子 agent 工具、生成最终回答。
- 子 agent(封装为 @tool):``retrieve_questions`` 题库检索子 agent,
  封装完整 RAG 流程(查询优化 → 混合检索 → 重排序 → 过滤),返回结构化题目-答案对。

主要特点:
1. system prompt 改用 ``core/prompts.py`` 的面试问答助手设定(多 agent 架构),
   由 ``build_system_prompt`` 提供。
2. **RAG 检索子 agent 工具化**:把题库检索流程封装为 LangChain ``@tool`` 工具
   (``retrieve_questions``),注册到主 agent。主 agent 根据问题自行判断是否调用:
   - 涉及题库内容(面试题解答、知识点查询)时调用工具执行检索,
     工具返回 JSON(含结构化 context 与 sources);_stream_agent 解析 ToolMessage
     后下发 ``source`` 事件(引用来源),LLM 基于 context 生成回答。
   - 通用闲聊场景不调用工具,零检索延迟直接对话。
3. **专注题库 RAG 检索**:题库问答场景不注册联网搜索工具,
   避免国内网络环境下的请求超时问题。
4. SSE 工具改用 ``utils/sse.py``。

设计说明:
- checkpointer(SqliteSaver,同步版)与 ``database`` 模块共用同一个 sqlite3 连接
  (SqliteSaver 用 checkpoints/writes 两张表,
   database 用 conversations/messages 表,互不冲突)。
- 会话上下文记忆由 SqliteSaver 按 thread_id=conversation_id 维护;
  messages 表用于 GET 接口展示。本模块在流式前后同步写入 messages 表
  (stream: 先写 user 再写 assistant;regenerate: 删旧 assistant 后写新 assistant),
  这样 SSE 的 done 事件可携带 message_id,且路由层无需重复写库。
- create_agent 在编译期绑定 model + system_prompt,无法按请求切换模型。
  因此按 (model_id, thinking) 缓存编译后的 agent,共享同一 checkpointer 与 tools,
  从而支持前端按请求选择模型 / 深度思考模式;切换模型不丢失会话上下文
  (上下文按 thread_id 持久化在 checkpointer 中)。
- 流式实现:经实测,同步版 SqliteSaver 不支持 ``astream_events`` 等异步方法
  (会抛 "does not support async methods"),改用 AsyncSqliteSaver 则需另起
  aiosqlite 连接、破坏与 database 共享连接的设计,且要求 init_agent 异步化。
  故采用同步 SqliteSaver + ``agent.stream(stream_mode="messages")`` 的 token 流,
  通过生产者-消费者模式跨线程传递 chunk:单个后台守护线程跑完整同步迭代,
  经 ``loop.call_soon_threadsafe(q.put_nowait, item)`` 把每个 chunk 放入
  ``asyncio.Queue``,消费者协程 ``await q.get()`` 原生异步取出。相比每个 token
  都走 ``asyncio.to_thread`` 的旧方案,线程切换从"每 token 一次"降为"整流一次",
  显著降低 SSE 推送延迟。stream_mode="messages" 产出 (AIMessageChunk, metadata)
  元组,从中提取文本 chunk 作为 delta,同时捕获 tool_calls 发出 tool_use 事件。
  retrieve_questions 工具在 agent.stream() 的同步线程内执行,故工具内使用同步版
  检索接口(hybrid.search),无需额外线程调度。
- 超时控制:配置 SSE_RESPONSE_TIMEOUT(默认 100s),整个流式响应超时时自动终止并
  向前端发送 error 事件("响应超时,请稍后重试")。
"""

import asyncio
import json
import logging
import sqlite3
import threading
from typing import AsyncGenerator

from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool
from langgraph.checkpoint.sqlite import SqliteSaver

from .. import config, database
from ..config import settings
from ..core.prompts import build_system_prompt
from ..utils import sse
from .container import (
    get_hybrid_retriever,
    get_query_optimizer,
    get_reranker,
)

# ===== 模块级单例 =====
_checkpointer: SqliteSaver | None = None
_conn = None  # sqlite3.Connection(由 database.get_conn() 提供,共享)
_tools: list = []  # 子 agent 工具列表(题库检索等)
# 按 (model_id, thinking) 缓存编译后的 agent,共享 _checkpointer 与 _tools
_agents_cache: dict[tuple[str, bool], object] = {}

# ===== 日志 =====
logger = logging.getLogger(__name__)

# ===== 超时配置 =====
SSE_RESPONSE_TIMEOUT = 100  # 秒,流式响应总超时


def _build_model(model_id: str) -> BaseChatModel:
    """按请求 model 字段构建 LLM 实例(根据 LLM_PROVIDER 分发)。

    - ``LLM_PROVIDER=aliyun``(默认):构造 ``ChatOpenAI``,对接阿里云百炼 OpenAI 兼容接口,
      使用传入的 ``model_id`` 作为模型名。
    - ``LLM_PROVIDER=ollama``:构造 ``ChatOllama``,对接本地 Ollama 服务,
      忽略传入的 ``model_id``,固定使用 ``settings.OLLAMA_LLM_MODEL``。

    使用统一 temperature(从 ``settings.LLM_TEMPERATURE`` 读取,默认 0.5),
    避免不同模块各自硬编码导致行为漂移。
    """
    provider = settings.LLM_PROVIDER.strip().lower()
    if provider == "ollama":
        # 延迟导入:仅在选用 ollama 时才要求 langchain_ollama 已安装
        from langchain_ollama import ChatOllama

        # Ollama 固定使用配置的模型,忽略前端传入的 model_id
        # (前端模型列表可能包含阿里云模型名,对 Ollama 无意义)
        return ChatOllama(
            base_url=settings.OLLAMA_BASE_URL,
            model=settings.OLLAMA_LLM_MODEL,
            temperature=settings.LLM_TEMPERATURE,
        )

    # 默认 aliyun provider(保留原有实现)
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=model_id,
        api_key=settings.ALIYUN_API_KEY,
        base_url=settings.ALIYUN_BASE_URL,
        temperature=settings.LLM_TEMPERATURE,
    )


def build_llm(model_id: str) -> BaseChatModel:
    """构建 LLM 实例(公开接口,供 main.py 等外部模块复用)。

    替代已删除的 ``core/llm.py:get_llm``,统一 LLM 构建入口,
    确保所有模块使用一致的 temperature 与 API 配置。
    """
    return _build_model(model_id)


def _build_summarization_middleware(model_id: str) -> SummarizationMiddleware:
    """构建摘要中间件。

    当会话上下文 token 数超过 SUMMARY_MAX_TOKENS_BEFORE_SUMMARY 时,
    对较早的消息做摘要压缩,只保留最近 SUMMARY_MESSAGES_TO_KEEP 条原始消息。
    摘要任务复用主对话模型,避免引入额外模型依赖。
    """
    return SummarizationMiddleware(
        model=_build_model(model_id),
        max_tokens_before_summary=config.SUMMARY_MAX_TOKENS_BEFORE_SUMMARY,
        messages_to_keep=config.SUMMARY_MESSAGES_TO_KEEP,
        summary_prompt=config.SUMMARY_PROMPT,
    )


# ===== 题库检索子 agent(封装为 @tool,由主 agent 自主调用) =====

# 工具名常量:用于 _stream_agent 中识别 retrieve_questions 的 ToolMessage
RETRIEVE_TOOL_NAME = "retrieve_questions"

# 注意:历史上曾用 contextvars.ContextVar 跨函数传递 sources,但
# retrieve_questions 工具在 producer_thread(守护线程)内执行,
# _extract_retrieve_sources 在 consumer 协程(主线程 async task)内读取,
# ContextVar 跨线程不会自动传递,导致 consumer 永远读到空列表、source 事件不下发。
# 现改为直接从 ToolMessage.content(JSON)解析 sources,无需跨线程状态传递。


def _run_retrieval(query: str) -> list[dict]:
    """执行完整 RAG 检索流水线,返回结构化题目-答案对列表。

    流程:查询优化 → 混合检索(稠密+稀疏) → RRF 融合 → CrossEncoder 重排序 → 相似度过滤。
    供 retrieve_questions 工具与推荐题目接口共用,避免代码重复。

    Args:
        query: 检索查询文本。

    Returns:
        题目-答案对列表,每项含 doc_id/doc_name/question/answer/chunk_text/score/retrieval_method。
        未检索到相关题目时返回空列表。
    """
    import time as _time

    t0 = _time.perf_counter()

    # 1. 查询优化(LLM 改写/拆分,若 QUERY_REWRITE_ENABLED=false 则原样返回)
    optimizer = get_query_optimizer()
    queries = optimizer.optimize(query)
    t1 = _time.perf_counter()
    logger.debug("RAG 检索流水线-查询优化完成,生成查询数=%d,耗时=%.0fms", len(queries), (t1 - t0) * 1000)

    # 2. 混合检索:多查询串行检索后按 chunk_id 去重合并
    hybrid = get_hybrid_retriever()
    all_candidates: list[dict] = []
    seen_chunk_ids: set[str] = set()
    for q in queries:
        candidates = hybrid.search(q)
        for c in candidates:
            cid = c.get("chunk_id")
            if cid and cid not in seen_chunk_ids:
                seen_chunk_ids.add(cid)
                all_candidates.append(c)
    t2 = _time.perf_counter()
    logger.debug("RAG 检索流水线-混合检索完成,候选数=%d,耗时=%.0fms", len(all_candidates), (t2 - t1) * 1000)

    if not all_candidates:
        return []

    # 3. 重排序(CrossEncoder 精排,用原始 query 作为 rerank 查询)
    reranker = get_reranker()
    ranked = reranker.rerank(query, all_candidates)
    # 4. 相似度过滤
    ranked = [r for r in ranked if r.get("score", 0) >= settings.SIMILARITY_THRESHOLD]
    t3 = _time.perf_counter()
    logger.debug("RAG 检索流水线-重排序+过滤完成,结果数=%d,耗时=%.0fms", len(ranked), (t3 - t2) * 1000)

    if not ranked:
        return []

    # 5. 构造结构化结果
    results: list[dict] = []
    for r in ranked:
        rid = r.get("doc_id", "")
        doc = database.get_document(rid)
        if doc:
            doc_name = doc["original_name"]
        elif r.get("doc_name"):
            doc_name = r["doc_name"]
        else:
            doc_name = "未知文档"
        results.append(
            {
                "doc_id": rid,
                "doc_name": doc_name,
                "question": r.get("question", ""),
                "answer": r.get("answer", ""),
                "chunk_text": r.get("chunk_text", ""),
                "score": r.get("score", 0),
                "retrieval_method": r.get("retrieval_method", "hybrid"),
            }
        )

    t4 = _time.perf_counter()
    logger.debug("RAG 检索流水线总耗时=%.0fms", (t4 - t0) * 1000)
    return results


@tool
def retrieve_questions(query: str) -> str:
    """题库检索子 agent:从私有题库检索相关题目-答案对。

    作为多 agent 架构中的子 agent,封装完整 RAG 流程:
    查询优化 → 混合检索(稠密+稀疏) → RRF 融合 → CrossEncoder 重排序 → 相似度过滤。
    返回结构化的题目-答案对供主 agent 生成回答。

    当用户提问涉及面试题解答、知识点查询、题库内容时调用此工具;
    对于通用闲聊等不依赖题库的场景无需调用。

    Args:
        query: 检索查询文本,应聚焦于用户问题中的关键信息。

    Returns:
        JSON 字符串,结构如下:
        {
            "context": "结构化题目-答案对(格式:【题目N】...\\n【参考答案N】...)",
            "sources": [{"doc_id": "...", "doc_name": "...", "question": "...",
                         "answer": "...", "score": 0.0,
                         "retrieval_method": "hybrid"}],
            "retrieved": true
        }
        若未检索到相关题目,retrieved=false,context 提示无结果。
    """
    logger.debug("retrieve_questions 子 agent 调用:query=%s", query)

    results = _run_retrieval(query)

    if not results:
        return json.dumps(
            {
                "context": "未检索到相关题目",
                "sources": [],
                "retrieved": False,
            },
            ensure_ascii=False,
        )

    # 构造结构化 context(题目-答案对)与 sources
    # context 格式:【题目N】{question}\n【参考答案N】{answer}\n---\n...
    # sources 直接放入返回 JSON(含 question/answer/chunk_text),
    # _extract_retrieve_sources 从 ToolMessage.content 解析,无需跨线程状态传递。
    sources: list[dict] = []
    context_parts: list[str] = []
    for idx, r in enumerate(results, start=1):
        context_part = f"【题目{idx}】{r['question']}"
        if r["answer"]:
            context_part += f"\n【参考答案{idx}】{r['answer']}"
        context_parts.append(context_part)
        sources.append(r)

    context_text = "\n\n---\n\n".join(context_parts)

    # 返回给 LLM 的 JSON:sources 含 chunk_text,_extract_retrieve_sources 直接解析
    return json.dumps(
        {
            "context": context_text,
            "sources": sources,
            "retrieved": True,
        },
        ensure_ascii=False,
    )


def recommend_questions(query: str, top_k: int = 5) -> list[dict]:
    """推荐相似题目:基于用户提问检索向量库,返回 Top-K 相似题目。

    复用 ``_run_retrieval`` 的完整 RAG 流水线(查询优化 → 混合检索 → 重排序),
    截取前 top_k 条结果返回。供 POST /api/chat/recommend 接口调用。

    Args:
        query: 用户提问文本(用作检索 query)。
        top_k: 返回的推荐题目数量上限,默认 5。

    Returns:
        推荐题目列表,每项含 doc_id/doc_name/question/answer/chunk_text/score/retrieval_method。
        未检索到相关题目时返回空列表。
    """
    results = _run_retrieval(query)
    return results[:top_k]


def retrieve_for_practice(
    query: str, document_id: str, top_k: int = 3
) -> list[dict]:
    """练习评估用检索:复用 RAG 流水线,但只保留目标文档内的候选。

    适用场景:评估单道题答案时,基于"题目文本"作为查询,从同一文档的
    其他 chunk 中检索相关片段作为补充上下文,让 LLM 在评分时除了"题目 +
    参考答案 + 用户答案"外,还能看到文档中相关背景(避免误判"参考答案
    不完整")。

    性能与实现权衡:
    - 复用 ``_run_retrieval`` 走完整流水线(查询优化 → 混合检索 → RRF → 重排序),
      然后按 doc_id 过滤,代价是检索了全库再裁剪,延迟与原 RAG 一致。
    - 不在 hybrid 层加 doc_id 过滤,因为该参数会扩散到多个检索器(稠密+稀疏),
      改动面大;而练习评估只在评估时调用,频次低(每道题一次),性能可接受。

    Args:
        query: 检索查询文本(通常用 question 文本)。
        document_id: 限定返回的文档 id(必须与练习会话的 document_id 一致)。
        top_k: 返回的候选片段数上限,默认 3(避免 prompt 过长)。

    Returns:
        候选列表,结构与 ``_run_retrieval`` 一致(已按 doc_id 过滤)。
        检索失败或无相关结果时返回空列表(调用方按空上下文继续评估)。
    """
    if not query or not document_id:
        return []
    try:
        results = _run_retrieval(query)
    except Exception as e:
        # 检索失败不应阻塞评估流程,降级为无 RAG 上下文继续
        logger.warning("练习评估 RAG 检索失败,降级为无上下文评估: %s", e)
        return []
    # 只保留目标文档内的候选,按检索分数保持原顺序
    filtered = [r for r in results if r.get("doc_id") == document_id]
    return filtered[:top_k]


def _get_agent(model_id: str, thinking: bool):
    """获取(或惰性构建并缓存)指定 (model_id, thinking) 的 compiled agent。

    所有 agent 共享同一个 checkpointer 与 tools,故会话上下文按 thread_id
    跨模型/思考模式持久化,切换不丢失历史。

    每个组合 (model_id, thinking) 会绑定一个 SummarizationMiddleware 实例,
    用于在对话变长时自动摘要压缩上下文,避免 token 溢出。

    system prompt 采用 core/prompts.py 的面试问答助手设定(多 agent 架构),
    由 build_system_prompt(thinking) 提供。
    """
    if _checkpointer is None:
        raise RuntimeError("agent 未初始化,请先调用 init_agent()")

    key = (model_id, thinking)
    cached = _agents_cache.get(key)
    if cached is not None:
        return cached

    # 面试问答助手人设(多 agent 架构,主 agent 调度 retrieve_questions 子 agent)
    system_prompt = build_system_prompt(thinking)
    agent = create_agent(
        model=_build_model(model_id),
        tools=_tools,
        system_prompt=system_prompt,
        middleware=[_build_summarization_middleware(model_id)],
        checkpointer=_checkpointer,
    )
    _agents_cache[key] = agent
    return agent


def init_agent() -> None:
    """应用启动时调用:建 sqlite 连接、SqliteSaver、构建默认 agent。

    使用独立的 sqlite 连接(SqliteSaver 与 database 模块分离),避免
    LangGraph 在 agent.stream() 同步线程内写 checkpoints/writes 表与
    FastAPI 异步路由中 database 写 conversations/messages 表的跨线程冲突。

    两个连接共享同一个 sqlite 文件(WAL 模式下支持并发读 + 串行写,
    配合 busy_timeout=5000 锁等待,显著降低锁冲突)。
    database.init_db() 由调用方(main)负责调用,本函数只管 agent。

    多 agent 架构:主 agent 注册题库检索子 agent(retrieve_questions)作为工具,
    主 agent 根据用户问题自主决定是否调用子 agent 执行 RAG 检索。
    """
    global _checkpointer, _conn, _tools

    # 1. sqlite 连接 + SqliteSaver(独立连接,与 database 模块分离)
    #    独立连接避免跨线程共用同一 sqlite3.Connection 对象导致的
    #    ProgrammingError("SQLite objects created in a thread can only be
    #    used in that same thread")。两个连接共享同一 db 文件,
    #    WAL 模式 + busy_timeout 保证并发安全。
    _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    _conn.row_factory = sqlite3.Row
    _conn.execute("PRAGMA foreign_keys = ON")
    _conn.execute("PRAGMA busy_timeout = 5000")
    _conn.execute("PRAGMA journal_mode = WAL")
    _checkpointer = SqliteSaver(_conn)
    _checkpointer.setup()  # 幂等:建 checkpoint 相关表

    # 2. 注册子 agent 工具(题库场景:仅保留 retrieve_questions 子 agent)
    #    专注题库 RAG 检索,不注册联网搜索工具,避免国内网络超时问题
    _tools = []
    _tools.append(retrieve_questions)

    # 3. 预热默认 agent(DEFAULT_MODEL_ID + thinking=False),编译后入 _agents_cache
    _get_agent(config.DEFAULT_MODEL_ID, False)


def close_agent() -> None:
    """应用关闭时调用:清空 agent 缓存并关闭 SqliteSaver 专用 sqlite 连接。

    本函数只关闭 chain 模块持有的 _conn(SqliteSaver 专用连接),
    不关闭 database 模块的全局连接(由 database 模块独立管理)。
    幂等:可被 main 与本函数重复调用。
    """
    global _checkpointer, _conn, _tools
    _agents_cache.clear()
    _checkpointer = None
    _tools = []
    if _conn is not None:
        _conn.close()
        _conn = None


# ===== 内部工具 =====


def _extract_text(content) -> str:
    """从 AIMessageChunk.content 提取纯文本。

    - 字符串:直接返回。
    - list(qwen 思考模式可能返回内容块列表):拼接 type=="text" 的 text,
      跳过 thinking/reasoning 等非文本块(深度思考链路不作为 delta 下发)。
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(block.get("text", ""))
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts)
    return ""


def _extract_retrieve_sources(content) -> list[dict]:
    """从 retrieve_questions 工具的 ToolMessage.content 解析引用来源列表。

    retrieve_questions 返回给 LLM 的 JSON 形如:
        {"context": "...", "sources": [{...}, ...], "retrieved": true}
    本函数解析其中的 sources 字段,供 _stream_agent 下发 SSE source 事件
    (前端展示题目-答案对原文与相似度分数)。

    设计说明:
    - 历史实现曾用 contextvars.ContextVar 跨函数传递 sources,但
      retrieve_questions 在 producer_thread 内执行,_extract_retrieve_sources
      在 consumer 协程内读取,ContextVar 跨线程不传递,导致 sources 永远为空。
    - 现改为直接从 ToolMessage.content 解析,天然并发安全(每个请求有独立的
      ToolMessage),且无需任何跨线程状态。

    Args:
        content: ToolMessage.content,retrieve_questions 工具返回的 JSON 字符串。

    Returns:
        引用来源列表(每项含 doc_id/doc_name/question/answer/chunk_text/score 等);
        解析失败或 sources 字段缺失时返回空列表。
    """
    if not content:
        return []
    # content 可能是 str(标准 JSON)或其他类型,统一转 str 后解析
    try:
        data = json.loads(str(content))
    except (json.JSONDecodeError, TypeError):
        logger.warning("retrieve_questions ToolMessage.content 解析失败,内容截断: %s", str(content)[:200])
        return []
    sources = data.get("sources") if isinstance(data, dict) else None
    if not isinstance(sources, list):
        return []
    return sources


def _to_langchain_messages(rows: list[dict]) -> list[BaseMessage]:
    """把 database.get_messages 的行列表转为 LangChain BaseMessage 列表。

    - user -> HumanMessage
    - assistant -> AIMessage
    - system -> SystemMessage(create_agent 已注入 system_prompt,理论上 messages
      表不存 system,这里仍兼容处理)
    """
    msgs: list[BaseMessage] = []
    for r in rows:
        role, content = r["role"], r["content"]
        if role == "user":
            msgs.append(HumanMessage(content=content))
        elif role == "assistant":
            msgs.append(AIMessage(content=content))
        elif role == "system":
            msgs.append(SystemMessage(content=content))
    return msgs


# ===== 流式生产者-消费者哨兵 =====
# 用于后台线程 → 主协程的队列通信:标记流正常结束与异常
_STREAM_END = object()  # 流正常结束
_STREAM_ERROR = object()  # 异常标记(与异常对象组成元组入队)


def _safe_queue_put(loop: asyncio.AbstractEventLoop, q: asyncio.Queue, item) -> bool:
    """线程安全地向 asyncio.Queue 放入元素。

    通过 ``loop.call_soon_threadsafe`` 把 ``q.put_nowait`` 调度到事件循环线程
    (asyncio.Queue 非线程安全,必须从事件循环线程操作)。事件循环已关闭时
    静默返回 False,让生产者自然停止。

    Args:
        loop: 事件循环(主协程持有)
        q: 目标队列
        item: 要放入的元素

    Returns:
        True 成功放入;False 事件循环已关闭(应用关闭中)。
    """
    try:
        loop.call_soon_threadsafe(q.put_nowait, item)
        return True
    except RuntimeError:
        # 事件循环已关闭(如应用关闭),停止生产
        return False


async def _stream_agent(
        agent,
        input_payload: dict,
        conversation_id: str,
        write_assistant: bool,
) -> AsyncGenerator[str, None]:
    """流式驱动 agent 并产出 SSE(生产者-消费者优化版)。

    优化说明:
    原实现每个 token 都通过 ``asyncio.to_thread(_next_or_sentinel, iterator)``
    调度到线程池,每次 next() 都有一次"任务提交 + 事件循环切换 + 线程上下文切换"
    的开销,LLM 流式输出被大幅拉慢,前端表现为卡顿/整段刷出。

    新实现在单个后台守护线程中跑完整 ``agent.stream()`` 同步迭代,通过
    ``asyncio.Queue`` 跨线程传递 chunk:
    - 生产者(后台线程):``for item in agent.stream(...): _safe_queue_put(...)``
    - 消费者(当前协程):``item = await q.get()``  # 原生异步,不阻塞事件循环

    线程切换从"每 token 一次"降为"整流一次",显著降低 SSE 推送延迟,
    每个 token 到达后立即下发,恢复打字机流式感。

    stream_mode="messages" 产出 (AIMessageChunk, metadata) 元组:
    - 文本内容作为 delta 下发
    - tool_calls 中的工具调用发出 tool_use 事件(去重)

    Args:
        agent: 已编译的 LangGraph agent
        input_payload: agent 输入,如 {"messages": [HumanMessage(...)]}
        conversation_id: 会话 ID,用作 thread_id(checkpoint 持久化键)
        write_assistant: 流结束后是否把累计 assistant 文本写入 messages 表

    Yields:
        SSE 事件字符串(delta / tool_use / done)
    """
    loop = asyncio.get_running_loop()
    q: asyncio.Queue = asyncio.Queue()
    full_text: list[str] = []
    seen_tool_call_ids: set[str] = set()  # 已发出的 tool_call id,避免重复
    runnable_config = {"configurable": {"thread_id": conversation_id}}
    _tool_return_ts: float | None = None  # retrieve_questions 子 agent 返回时间戳
    _first_token_logged = False  # 首 token 耗时只打一次

    def _producer():
        """同步生产者:在后台守护线程中跑完整 agent.stream() 迭代。

        把每个 chunk 通过 ``_safe_queue_put`` 放入 asyncio.Queue;
        异常通过 (_STREAM_ERROR, exc) 元组入队;无论成功与否最后放入 _STREAM_END。
        """
        try:
            iterator = iter(
                agent.stream(
                    input_payload, runnable_config, stream_mode="messages"
                )
            )
            for item in iterator:
                if not _safe_queue_put(loop, q, item):
                    return  # 事件循环已关闭,停止生产
        except Exception as e:
            _safe_queue_put(loop, q, (_STREAM_ERROR, e))
        finally:
            _safe_queue_put(loop, q, _STREAM_END)

    # 启动守护线程:随主进程退出而终止,不占用线程池资源
    producer_thread = threading.Thread(target=_producer, daemon=True)
    producer_thread.start()

    while True:
        item = await q.get()
        if item is _STREAM_END:
            break
        # 生产者异常:重抛给外层 try/except 处理(转 sse_error)
        if (
                isinstance(item, tuple)
                and len(item) == 2
                and item[0] is _STREAM_ERROR
        ):
            raise item[1]

        # item: (chunk, metadata)
        chunk = item[0] if isinstance(item, tuple) and len(item) >= 1 else None

        # 1. 处理 ToolMessage:
        #    题库场景仅 retrieve_questions 子 agent,解析 sources 后下发 source 事件
        if isinstance(chunk, ToolMessage):
            tool_name = getattr(chunk, "name", "") or ""
            content = getattr(chunk, "content", "")

            # 题库检索子 agent:下发引用来源(source 事件),记录返回时间戳
            if tool_name == RETRIEVE_TOOL_NAME:
                import time as _time

                _tool_return_ts = _time.perf_counter()
                sources = _extract_retrieve_sources(content)
                if sources:
                    yield sse.sse_source(sources)
            # 其他 ToolMessage(理论上不存在,兜底忽略)
            continue

        if not isinstance(chunk, AIMessageChunk):
            # 跳过 HumanMessage 等非模型输出
            continue

        # 2. 提取文本 delta
        text = _extract_text(getattr(chunk, "content", ""))
        if text:
            full_text.append(text)
            # 首 token 耗时:从 retrieve_questions 子 agent 返回 → LLM 开始输出
            if _tool_return_ts is not None and not _first_token_logged:
                import time as _time

                _first_token_logged = True
                elapsed = (_time.perf_counter() - _tool_return_ts) * 1000
                logger.debug(
                    "子 agent 返回 → LLM 首 token 耗时=%.0fms",
                    elapsed,
                )
            yield sse.sse_delta(text)

        # 3. 提取工具调用(通知前端工具名,用于显示"正在检索题库...")
        tool_calls = getattr(chunk, "tool_calls", []) or []
        for tc in tool_calls:
            if isinstance(tc, dict) and tc.get("id") and tc["id"] not in seen_tool_call_ids:
                seen_tool_call_ids.add(tc["id"])
                tool_name = tc.get("name", "")
                yield sse.sse_tool_use(tool_name, 0)

    # 写入 assistant 消息 + touch 会话
    # (消费者退出时,生产者守护线程会随 LLM 流结束自然退出,无需显式等待)
    assistant_content = "".join(full_text)
    message_id = None
    if write_assistant:
        msg = database.add_message(conversation_id, "assistant", assistant_content)
        message_id = msg["id"]
        database.touch_conversation(conversation_id)

    yield sse.sse_done(
        {"conversation_id": conversation_id, "message_id": message_id}
    )


async def _wrap_timeout(gen: AsyncGenerator[str, None]) -> AsyncGenerator[str, None]:
    """对整个流式生成器施加超时限制,超时后自动终止并发出 error 事件。"""
    try:
        async with asyncio.timeout(SSE_RESPONSE_TIMEOUT):
            async for sse_str in gen:
                yield sse_str
    except asyncio.TimeoutError:
        yield sse.sse_error("响应超时,请稍后重试")


async def stream_agent_response(
        conversation_id: str,
        message: str,
        model: str,
        thinking: bool,
) -> AsyncGenerator[str, None]:
    """流式对话:产出 SSE 事件字符串(主 agent 自主决定是否调用题库检索子 agent)。

    多 agent 架构流程:
    - 先把 user 消息写入 messages 表(展示用)。
    - 取(或构建)对应 (model, thinking) 的主 agent。
    - 用 thread_id=conversation_id 驱动主 agent(checkpoint 自动累积上下文)。
    - 主 agent 根据问题自行判断是否调用 retrieve_questions 子 agent 工具:
      * 需要检索时:子 agent 内执行 RAG 全流程(查询优化 → 混合检索 → 重排序 → 过滤),
        返回 JSON(含结构化题目-答案对 context 与 sources)给主 agent;同时 _stream_agent
        解析 ToolMessage 后下发 source 事件(引用来源)。主 agent 基于 context 生成回答。
      * 无需检索时:直接对话,零检索延迟。
    - 通过 stream_mode="messages" 取 AIMessageChunk 文本 token -> sse_delta。
    - 捕获 AIMessageChunk.tool_calls -> sse_tool_use(去重,前端显示"正在检索题库...")。
    - 结束写 assistant 消息 + touch 会话 -> sse_done(含 message_id)。
    - 异常 -> sse_error;整体受 SSE_RESPONSE_TIMEOUT 超时保护。
    """
    try:
        # 1. 写 user 消息(展示表;checkpoint 由 agent 自动维护)
        database.add_message(conversation_id, "user", message)

        # 2. 取主 agent 并流式(主 agent 自主决定是否调用 retrieve_questions 子 agent)
        agent = _get_agent(model, thinking)
        async for sse_str in _wrap_timeout(
                _stream_agent(
                    agent,
                    {"messages": [HumanMessage(content=message)]},
                    conversation_id,
                    write_assistant=True,
                )
        ):
            yield sse_str
    except Exception as e:  # noqa: BLE001 - SSE 错误需透传给前端
        yield sse.sse_error(str(e))


async def regenerate_response(
        conversation_id: str,
        model: str,
        thinking: bool,
) -> AsyncGenerator[str, None]:
    """重新生成:回退最后一条 assistant 消息后重新流式。

    流程:
    - delete_last_assistant_message:从 messages 表删除最后一条 assistant。
    - 读取剩余历史(以最后一条 user 消息结尾)。
    - 删除该 thread 的 checkpoint(SqliteSaver.delete_thread),避免重放历史时
      与既有 checkpoint 叠加导致消息重复。
    - 用完整历史作为输入重新驱动 agent(thread_id 复用),模型基于完整上下文
      重新生成回复 -> 流式 delta + tool_use。
    - 结束写新 assistant 消息 + touch 会话 -> sse_done(含 message_id)。
    - 异常 -> sse_error;整体受 SSE_RESPONSE_TIMEOUT 超时保护。

    注意:regenerate 不下发 source 事件(重新生成场景不重复推送引用来源,
    避免前端重复渲染),也不执行 RAG 检索。
    """
    try:
        # 1. 删除最后一条 assistant 消息
        deleted = database.delete_last_assistant_message(conversation_id)
        if deleted is None:
            yield sse.sse_error("没有可重新生成的回复")
            return

        # 2. 读取剩余历史(此时应以 user 消息结尾)
        rows = database.get_messages(conversation_id)
        if not rows:
            yield sse.sse_error("没有可重新生成的消息")
            return
        history = _to_langchain_messages(rows)

        # 3. 重置该会话的 checkpoint,避免重放历史与既有状态叠加
        if _checkpointer is not None:
            try:
                _checkpointer.delete_thread(conversation_id)
            except Exception:
                # 删除失败不阻断:重放历史可能产生重复,但仍可生成回复
                pass

        # 4. 取 agent 并用完整历史重新生成
        agent = _get_agent(model, thinking)
        async for sse_str in _wrap_timeout(_stream_agent(
                agent,
                {"messages": history},
                conversation_id,
                write_assistant=True,
        )):
            yield sse_str
    except Exception as e:  # noqa: BLE001 - SSE 错误需透传给前端
        yield sse.sse_error(str(e))
