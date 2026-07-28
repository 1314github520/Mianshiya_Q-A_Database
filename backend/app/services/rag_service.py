"""RAG 服务层:封装 RAG Chain 的流式对话能力。

作为 ``routers/chat.py`` 与 ``rag/chain.py`` 之间的服务层入口,
后续可在此扩展检索增强、查询优化等业务逻辑。

当前阶段仅 re-export ``rag/chain.py`` 的对外接口,保持分层架构完整:
路由层 -> 服务层 -> RAG 组件层。
"""

from ..rag.chain import (
    recommend_questions,
    regenerate_response,
    stream_agent_response,
)
