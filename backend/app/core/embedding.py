"""Embedding 模型实例工厂。

提供 ``get_embedding`` 工厂函数,按 ``settings.EMBEDDING_PROVIDER`` 分发:
- ``dashscope``:DashScope ``text-embedding-v3``(在线 API,需 DASHSCOPE_API_KEY)
- ``ollama``:本地 Ollama ``qwen3-embedding:0.6b``(离线,需本地 Ollama 服务)

两种 provider 均通过 LangChain ``Embeddings`` 接口对外暴露,
向量库(VectorStore)与 RAG 组件通过本模块获取统一的 Embedding 实例,
用于文档向量化与查询向量化。

依赖:
- dashscope provider:``langchain_community.embeddings.DashScopeEmbeddings``
- ollama provider:``langchain_ollama.OllamaEmbeddings``
"""

from langchain_core.embeddings import Embeddings

from ..config import settings

# 模块级单例缓存:首次实例化后复用,避免重复创建带来的开销与配置漂移
_embedding: Embeddings | None = None


def get_embedding() -> Embeddings:
    """获取 Embedding 单例实例(按 EMBEDDING_PROVIDER 分发)。

    首次调用时根据 ``settings.EMBEDDING_PROVIDER`` 选择实现:
    - ``dashscope``:构造 ``DashScopeEmbeddings``,读取 EMBEDDING_MODEL 与 DASHSCOPE_API_KEY
    - ``ollama``:构造 ``OllamaEmbeddings``,读取 OLLAMA_BASE_URL、OLLAMA_EMBEDDING_MODEL、
      OLLAMA_EMBEDDING_DIM(dimensions 参数,控制输出维度)

    后续调用直接返回缓存实例,避免重复创建。

    Returns:
        配置好的 Embeddings 单例实例(DashScopeEmbeddings 或 OllamaEmbeddings)。
    """
    global _embedding

    if _embedding is not None:
        return _embedding

    provider = settings.EMBEDDING_PROVIDER.strip().lower()
    if provider == "ollama":
        # 延迟导入:仅在选用 ollama 时才要求 langchain_ollama 已安装
        from langchain_ollama import OllamaEmbeddings

        _embedding = OllamaEmbeddings(
            base_url=settings.OLLAMA_BASE_URL,
            model=settings.OLLAMA_EMBEDDING_MODEL,
            # dimensions 参数控制输出向量维度,需与 Milvus collection 维度一致
            dimensions=settings.OLLAMA_EMBEDDING_DIM,
        )
    else:
        # 默认 dashscope provider(保留原有实现)
        from langchain_community.embeddings import DashScopeEmbeddings

        _embedding = DashScopeEmbeddings(
            model=settings.EMBEDDING_MODEL,
            dashscope_api_key=settings.DASHSCOPE_API_KEY,
        )

    return _embedding
