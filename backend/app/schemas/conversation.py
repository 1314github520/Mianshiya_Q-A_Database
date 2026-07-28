"""会话相关 Pydantic 模型(请求/响应体)。

严格对齐前端 ``web/src/types/index.ts`` 的数据结构,字段与名称保持不变。
前端约定:响应直接返回业务数据本身,不要 ``{code, data, message}`` 外层包裹。
"""

from typing import Optional

from pydantic import BaseModel, Field


class ConversationOut(BaseModel):
    """会话列表项 / 新建会话响应。"""

    id: str
    title: str
    created_at: str
    updated_at: str
    pinned: bool = False


class MessageOut(BaseModel):
    """单条消息(会话详情中的 messages 元素)。

    注:前端的 Message 类型还包含可选 streaming 字段(仅前端运行时用),后端无需返回。
    """

    id: str
    role: str = Field(description="消息角色: user / assistant / system")
    content: str
    created_at: str


class ConversationDetail(BaseModel):
    """会话详情(含消息列表)。"""

    id: str
    title: str
    created_at: str
    updated_at: str
    messages: list[MessageOut]


class ConversationCreateIn(BaseModel):
    """新建会话请求体。title 可选,缺省时由后端生成默认标题。"""

    title: Optional[str] = None


class ConversationUpdateIn(BaseModel):
    """更新会话请求体(重命名/置顶)。"""

    title: Optional[str] = None
    pinned: Optional[bool] = None
