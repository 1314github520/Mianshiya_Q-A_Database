"""聊天路由:流式对话(POST /api/chat/stream)与重新生成(POST /api/chat/regenerate)。

职责划分:
- 路由层负责:会话存在性校验、conversation_id 缺省时新建会话、首条消息更新标题。
- RAG 服务层负责:写 user/assistant 消息、流式产出 SSE、touch 会话、regenerate 删旧 assistant。
  (详见 rag/chain.py,路由层不重复写库)
"""

import logging

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from ..schemas.chat import ChatStreamIn, RecommendIn, RecommendOut, RegenerateIn
from ..services.conversation_service import ConversationService
from ..services.rag_service import recommend_questions, regenerate_response, stream_agent_response

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["chat"])

# SSE 响应头:禁用缓存与代理缓冲,保证流式实时性
_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
    "Connection": "keep-alive",
}


@router.post("/chat/stream")
async def chat_stream(body: ChatStreamIn):
    """流式对话。

    - conversation_id 为空时新建会话(其 id 通过 done 事件回传前端)。
    - 首条消息时用消息前 20 字更新会话标题。
    - SSE 流由 stream_agent_response 产出(delta / source / done / error)。
    """
    conversation_id = body.conversation_id

    # 1. 无 conversation_id → 新建会话
    if not conversation_id:
        conv = ConversationService.create_conversation()
        conversation_id = conv["id"]
    else:
        # 校验会话存在(不存在时 ConversationService 抛 NotFoundException)
        ConversationService.get_conversation(conversation_id)

    # 2. 首条消息 → 用消息前 20 字更新标题(无需额外 LLM 调用)
    if ConversationService.count_messages(conversation_id) == 0:
        title = body.message.strip().replace("\n", " ")[:20]
        if title:
            ConversationService.update_title(conversation_id, title)

    # 3. 透传 RAG 服务的 SSE 流(写库由 rag/chain 负责)
    return StreamingResponse(
        stream_agent_response(
            conversation_id=conversation_id,
            message=body.message,
            model=body.model,
            thinking=body.thinking,
        ),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


@router.post("/chat/regenerate")
async def chat_regenerate(body: RegenerateIn):
    """重新生成最后一条助手回复。

    - 校验会话存在(不存在时 ConversationService 抛 NotFoundException)。
    - SSE 流由 regenerate_response 产出(删旧 assistant + 重新生成 + 写新 assistant)。
    """
    ConversationService.get_conversation(body.conversation_id)

    return StreamingResponse(
        regenerate_response(
            conversation_id=body.conversation_id,
            model=body.model,
            thinking=body.thinking,
        ),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


@router.post("/chat/recommend", response_model=RecommendOut)
async def chat_recommend(body: RecommendIn):
    """推荐相似题目:基于用户提供的 query,检索向量库返回 Top-5 相似题目。

    - 校验会话存在(不存在时 ConversationService 抛 NotFoundException)。
    - 使用前端传来的 query 作为检索关键词。
    - 调用 recommend_questions 执行 RAG 检索流水线。
    - 返回推荐题目列表(含题目、答案、来源文档、相似度分数)。
    """
    # 1. 校验会话存在
    ConversationService.get_conversation(body.conversation_id)

    # 2. 使用前端传来的 query 执行 RAG 检索,返回 Top-5 推荐题目
    try:
        questions = recommend_questions(body.query, top_k=5)
        return RecommendOut(questions=questions)
    except Exception as e:
        logger.error("推荐题目失败: %s", e, exc_info=True)
        # 返回空列表而非 500,避免前端崩溃
        return RecommendOut(questions=[])
