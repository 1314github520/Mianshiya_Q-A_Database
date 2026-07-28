"""RAG 组件全局容器:由 main.py lifespan 初始化,供 DocumentService 与 chain.py 引用。

设计说明:
- 全局变量在应用启动时(lifespan)由 main.py 填充。
- DocumentService 与 chain.py 通过本模块获取已初始化的组件实例。
- 若未初始化(容器变量为 None),调用方应抛 RuntimeError 提示启动配置错误。
"""

from typing import Optional

from .hybrid_retriever import HybridRetriever
from .query_optimizer import QueryOptimizer
from .reranker import Reranker
from .sparse_retriever import SparseRetriever
from .vectorstore import VectorStore

# 全局组件实例(由 main.py lifespan 填充)
vector_store: Optional[VectorStore] = None
sparse_retriever: Optional[SparseRetriever] = None
hybrid_retriever: Optional[HybridRetriever] = None
reranker: Optional[Reranker] = None
query_optimizer: Optional[QueryOptimizer] = None


def get_vector_store() -> VectorStore:
    """获取全局 VectorStore 实例。未初始化时抛 RuntimeError。"""
    if vector_store is None:
        raise RuntimeError("VectorStore 未初始化,请检查 main.py lifespan")
    return vector_store


def get_sparse_retriever() -> SparseRetriever:
    """获取全局 SparseRetriever 实例。未初始化时抛 RuntimeError。"""
    if sparse_retriever is None:
        raise RuntimeError("SparseRetriever 未初始化,请检查 main.py lifespan")
    return sparse_retriever


def get_hybrid_retriever() -> HybridRetriever:
    """获取全局 HybridRetriever 实例。未初始化时抛 RuntimeError。"""
    if hybrid_retriever is None:
        raise RuntimeError("HybridRetriever 未初始化,请检查 main.py lifespan")
    return hybrid_retriever


def get_reranker() -> Reranker:
    """获取全局 Reranker 实例。未初始化时抛 RuntimeError。"""
    if reranker is None:
        raise RuntimeError("Reranker 未初始化,请检查 main.py lifespan")
    return reranker


def get_query_optimizer() -> QueryOptimizer:
    """获取全局 QueryOptimizer 实例。未初始化时抛 RuntimeError。"""
    if query_optimizer is None:
        raise RuntimeError("QueryOptimizer 未初始化,请检查 main.py lifespan")
    return query_optimizer
