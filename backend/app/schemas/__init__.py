"""Schema 层:Pydantic 请求/响应数据模型定义。

注意:创建本包后,Python 包目录会遮蔽同名模块 ``app/schemas.py``,
因此 ``__init__`` 需重新导出原有 schema 名称,保证现有 routers 的
``from ..schemas import XXX`` 导入继续可用。
"""

from .chat import ChatStreamIn, ModelOut, RegenerateIn
from .conversation import (
    ConversationCreateIn,
    ConversationDetail,
    ConversationOut,
    ConversationUpdateIn,
    MessageOut,
)
from .document import (
    ChunkOut,
    DocumentOut,
    DocumentReindexResponse,
    DocumentUploadResponse,
)

__all__ = [
    # conversation
    "ConversationOut",
    "MessageOut",
    "ConversationDetail",
    "ConversationCreateIn",
    "ConversationUpdateIn",
    # chat
    "ModelOut",
    "ChatStreamIn",
    "RegenerateIn",
    # document
    "DocumentOut",
    "DocumentUploadResponse",
    "DocumentReindexResponse",
    "ChunkOut",
]
