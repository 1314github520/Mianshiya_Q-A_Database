"""聊天相关 Pydantic 模型(请求/响应体)。

包含流式对话、重新生成请求体,以及可用模型响应体(``ModelOut``)。
``ModelOut`` 归入此处是因为聊天请求携带 ``model`` 字段,语义上与模型列表相邻。
"""

from typing import Optional

from pydantic import BaseModel


class ModelOut(BaseModel):
    """可用模型。"""

    id: str
    name: str


class ChatStreamIn(BaseModel):
    """流式对话请求体(对应 POST /api/chat/stream)。"""

    conversation_id: Optional[str] = None
    message: str
    model: str
    thinking: bool = False


class RegenerateIn(BaseModel):
    """重新生成请求体(对应 POST /api/chat/regenerate)。"""

    conversation_id: str
    model: str
    thinking: bool = False


class RecommendIn(BaseModel):
    """推荐题目请求体(对应 POST /api/chat/recommend)。"""

    conversation_id: str
    query: str


class RecommendQuestionOut(BaseModel):
    """推荐题目响应项。"""

    doc_id: str
    doc_name: str
    question: str
    answer: str
    chunk_text: str
    score: float
    retrieval_method: str


class RecommendOut(BaseModel):
    """推荐题目响应体。"""

    questions: list[RecommendQuestionOut]
