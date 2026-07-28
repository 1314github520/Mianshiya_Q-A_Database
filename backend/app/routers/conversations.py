"""会话管理路由(对应前端 GET/POST /api/conversations、GET/DELETE /api/conversations/{id})。

路由层只做参数校验与调用 Service,业务异常由 Service 抛出、全局处理器统一返回。
"""

from fastapi import APIRouter, Response

from ..schemas.conversation import (
    ConversationCreateIn,
    ConversationDetail,
    ConversationOut,
    ConversationUpdateIn,
)
from ..services.conversation_service import ConversationService

router = APIRouter(prefix="/api", tags=["conversations"])


@router.get("/conversations", response_model=list[ConversationOut])
async def list_conversations() -> list[dict]:
    """获取会话列表(置顶在前,然后按 updated_at 倒序)。"""
    return ConversationService.list_conversations()


@router.post("/conversations", response_model=ConversationOut)
async def create_conversation(body: ConversationCreateIn) -> dict:
    """新建会话。title 缺省时使用"新对话"。"""
    return ConversationService.create_conversation(body.title)


@router.get("/conversations/{conv_id}", response_model=ConversationDetail)
async def get_conversation(conv_id: str) -> dict:
    """获取会话详情(含消息列表)。不存在时由 Service 抛 NotFoundException 返回 404。"""
    conv = ConversationService.get_conversation(conv_id)
    messages = ConversationService.get_messages(conv_id)
    return {**conv, "messages": messages}


@router.put("/conversations/{conv_id}", response_model=ConversationOut)
async def update_conversation(conv_id: str, body: ConversationUpdateIn) -> dict:
    """更新会话(重命名/置顶)。返回更新后的会话信息。

    会话不存在时由 Service 抛 NotFoundException 返回 404。
    """
    # 校验会话存在(不存在时 Service 抛 NotFoundException,交全局处理器)
    ConversationService.get_conversation(conv_id)
    if body.title is not None:
        ConversationService.update_title(conv_id, body.title)
    if body.pinned is not None:
        ConversationService.update_pinned(conv_id, body.pinned)
    return ConversationService.get_conversation(conv_id)


@router.delete("/conversations/{conv_id}")
async def delete_conversation(conv_id: str) -> Response:
    """删除会话(级联删除消息)。返回 204 No Content。

    会话不存在时由 Service 抛 NotFoundException 返回 404。
    """
    # 校验会话存在(不存在时 Service 抛 NotFoundException,交全局处理器)
    ConversationService.get_conversation(conv_id)
    ConversationService.delete_conversation(conv_id)
    return Response(status_code=204)
