"""混合检索模块:稠密 + 稀疏多路召回,RRF 融合排序。

提供 ``HybridRetriever`` 类,将 ``VectorStore``(稠密检索)与 ``SparseRetriever``
(稀疏检索)的结果通过 RRF(Reciprocal Rank Fusion)算法融合排序。

- RRF 公式:``score = Σ 1 / (k + rank)``,rank 从 1 开始(第 1 名 rank=1)
- 融合常数 k 从 ``settings.RRF_K`` 读取(默认 60)
- 同一 chunk_id 在两路结果中去重合并,metadata 优先取稠密检索(含 page 字段)
- 仅提供同步 ``search`` 接口(retrieve_questions 子 agent 在 agent.stream()
  的同步线程内执行,无需异步接口;两路检索本身延迟低,顺序调用足够)
"""

import logging
from typing import TYPE_CHECKING

from ..config import settings

if TYPE_CHECKING:
    from .sparse_retriever import SparseRetriever
    from .vectorstore import VectorStore

logger = logging.getLogger(__name__)


class HybridRetriever:
    """混合检索器:稠密 + 稀疏多路召回,RRF 融合排序。"""

    def __init__(
        self,
        vector_store: "VectorStore",
        sparse_retriever: "SparseRetriever",
    ) -> None:
        """注入稠密与稀疏检索器实例。

        Args:
            vector_store: Milvus 稠密检索器。
            sparse_retriever: BM25 稀疏检索器。
        """
        self._vector_store = vector_store
        self._sparse_retriever = sparse_retriever

    def search(
        self,
        query: str,
        top_n: int | None = None,
        dense_top_n: int | None = None,
        sparse_top_n: int | None = None,
    ) -> list[dict]:
        """混合检索:顺序调用两路检索 → RRF 融合 → 返回 Top-N。

        三个数量配置相互独立,各司其职:
        - ``dense_top_n``  :稠密检索召回数量,缺省读 ``settings.DENSE_TOP_N``
        - ``sparse_top_n`` :稀疏检索召回数量,缺省读 ``settings.SPARSE_TOP_N``
        - ``top_n``        :RRF 融合后返回数量,缺省读 ``settings.HYBRID_TOP_N``

        Args:
            query: 查询文本。
            top_n: 融合后返回数量,缺省读 ``settings.HYBRID_TOP_N``。
            dense_top_n: 稠密检索召回数量,缺省读 ``settings.DENSE_TOP_N``。
            sparse_top_n: 稀疏检索召回数量,缺省读 ``settings.SPARSE_TOP_N``。

        Returns:
            候选列表,每项为字典:
            {
                "chunk_text": str,
                "doc_id": str,
                "chunk_id": str,
                "page": int | None,
                "score": float,  # RRF 融合分数
                "retrieval_method": "hybrid",
            }
            按 score 降序排列,取 Top-N。
        """
        # 三个数量配置各司其职:稠密/稀疏召回数 + 融合后返回数
        if dense_top_n is None:
            dense_top_n = settings.DENSE_TOP_N
        if sparse_top_n is None:
            sparse_top_n = settings.SPARSE_TOP_N
        if top_n is None:
            top_n = settings.HYBRID_TOP_N

        # 1. 顺序调用两路检索(两路都很快,无需并行),各路使用各自的 top_n
        import time as _time

        t_dense = _time.perf_counter()
        dense_results = self._vector_store.search(query, top_n=dense_top_n)
        t_dense_end = _time.perf_counter()
        logger.debug(
            "混合检索-稠密检索完成:query=%s,返回=%d,耗时=%.0fms",
            query,
            len(dense_results),
            (t_dense_end - t_dense) * 1000,
        )

        t_sparse = _time.perf_counter()
        sparse_results = self._sparse_retriever.search(query, top_n=sparse_top_n)
        t_sparse_end = _time.perf_counter()
        logger.debug(
            "混合检索-稀疏检索完成:query=%s,返回=%d,耗时=%.0fms",
            query,
            len(sparse_results),
            (t_sparse_end - t_sparse) * 1000,
        )

        # 2. 两路均为空:直接返回空列表
        if not dense_results and not sparse_results:
            logger.debug("混合检索:两路结果均为空,query=%s", query)
            return []

        # 3. 一路为空:另一路直接返回(补充 retrieval_method 与缺失的 page 字段)
        if not dense_results:
            logger.debug(
                "混合检索:稠密检索为空,直接返回稀疏结果,数量=%d",
                len(sparse_results),
            )
            return self._normalize_single_path(sparse_results, top_n)
        if not sparse_results:
            logger.debug(
                "混合检索:稀疏检索为空,直接返回稠密结果,数量=%d",
                len(dense_results),
            )
            return self._normalize_single_path(dense_results, top_n)

        # 4. RRF 融合:以 chunk_id 去重,计算倒数秩融合分数
        fused = self._rrf_fuse(dense_results, sparse_results, settings.RRF_K)

        # 5. 按 RRF 分数降序排列,取 Top-N(融合后返回数)
        fused.sort(key=lambda x: x["score"], reverse=True)
        result = fused[:top_n]

        logger.debug(
            "混合检索完成:dense_top_n=%d(返回%d), sparse_top_n=%d(返回%d), "
            "融合后=%d, 最终返回=%d",
            dense_top_n,
            len(dense_results),
            sparse_top_n,
            len(sparse_results),
            len(fused),
            len(result),
        )
        return result

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_single_path(results: list[dict], top_n: int) -> list[dict]:
        """单路结果归一化:补充 retrieval_method 与缺失的 page 字段,取 Top-N。

        稀疏检索结果无 page 字段,此处统一补为 None,保证返回结构一致。
        同时透传 question/answer 字段(题库场景的结构化题目-答案对)。

        Args:
            results: 单路检索结果列表。
            top_n: 返回数量上限。

        Returns:
            归一化后的候选列表,每项含 retrieval_method="hybrid" 与 question/answer。
        """
        normalized: list[dict] = []
        for item in results[:top_n]:
            normalized.append(
                {
                    "chunk_text": item.get("chunk_text", ""),
                    "doc_id": item.get("doc_id", ""),
                    "chunk_id": item.get("chunk_id", ""),
                    "page": item.get("page"),
                    "score": item.get("score", 0.0),
                    "retrieval_method": "hybrid",
                    "question": item.get("question", ""),
                    "answer": item.get("answer", ""),
                    "doc_name": item.get("doc_name", ""),
                }
            )
        return normalized

    @staticmethod
    def _rrf_fuse(
        dense_results: list[dict],
        sparse_results: list[dict],
        k: int,
    ) -> list[dict]:
        """RRF 融合:合并两路检索结果,按倒数秩融合计算分数。

        RRF 公式:``score = Σ 1 / (k + rank)``,rank 从 1 开始。
        RRF 用 rank 而非 score 融合,故稠密(0~1)与稀疏(0~10)分数的量级差异
        不会影响融合结果,无需归一化。

        同一 chunk_id 在两路结果中去重,metadata 优先取稠密检索(含 page 字段),
        稀疏检索补充稠密中缺失的 chunk_id。

        Args:
            dense_results: 稠密检索结果列表(含 chunk_id/page)。
            sparse_results: 稀疏检索结果列表(无 page)。
            k: RRF 融合常数(来自 settings.RRF_K)。

        Returns:
            融合后的候选列表,每项含 retrieval_method="hybrid",score 为 RRF 分数。
        """
        # 构建 chunk_id → rank 映射(rank 从 1 开始,排名即出现顺序)
        dense_rank: dict[str, int] = {}
        for rank, item in enumerate(dense_results, start=1):
            chunk_id = item.get("chunk_id")
            if chunk_id:
                dense_rank[chunk_id] = rank

        sparse_rank: dict[str, int] = {}
        for rank, item in enumerate(sparse_results, start=1):
            chunk_id = item.get("chunk_id")
            if chunk_id:
                sparse_rank[chunk_id] = rank

        # 合并 metadata:优先稠密检索(含 page),稀疏检索补充缺失项
        chunk_meta: dict[str, dict] = {}
        for item in dense_results:
            chunk_id = item.get("chunk_id")
            if chunk_id and chunk_id not in chunk_meta:
                chunk_meta[chunk_id] = item
        for item in sparse_results:
            chunk_id = item.get("chunk_id")
            if chunk_id and chunk_id not in chunk_meta:
                chunk_meta[chunk_id] = item

        # 计算 RRF 融合分数:对每个 chunk_id 累加 1/(k + rank)
        all_chunk_ids = set(dense_rank.keys()) | set(sparse_rank.keys())
        fused: list[dict] = []
        for chunk_id in all_chunk_ids:
            score = 0.0
            if chunk_id in dense_rank:
                score += 1.0 / (k + dense_rank[chunk_id])
            if chunk_id in sparse_rank:
                score += 1.0 / (k + sparse_rank[chunk_id])

            meta = chunk_meta[chunk_id]
            fused.append(
                {
                    "chunk_text": meta.get("chunk_text", ""),
                    "doc_id": meta.get("doc_id", ""),
                    "chunk_id": chunk_id,
                    "page": meta.get("page"),
                    "score": score,
                    "retrieval_method": "hybrid",
                    "question": meta.get("question", ""),
                    "answer": meta.get("answer", ""),
                    "doc_name": meta.get("doc_name", ""),
                }
            )

        return fused
