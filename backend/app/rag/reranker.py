"""重排序模块:CrossEncoder 对混合检索候选精排,返回 Top-K。

提供 ``Reranker`` 类,接收 ``core.reranker.get_reranker()`` 返回的
``sentence_transformers.CrossEncoder`` 实例,对 HybridRetriever 返回的
Top-N 候选进行精排,按归一化相关性分数降序返回 Top-K。

- 原始分数通过 sigmoid 归一化到 [0, 1](CrossEncoder 默认返回 logits)。
- model 为 None 时降级:补默认 score=1.0 后透传候选(不排序、不截断),
  确保 chain.py 的 ``SIMILARITY_THRESHOLD`` 过滤不会把所有候选误杀。
- predict 调用失败时降级:打印 ERROR 日志,补默认 score=1.0 后返回原候选(不排序)。
- 不因重排序失败中断检索流程。

降级时补 score 的原因:
    RRF 融合分数公式为 1/(k+rank),k=60 时分数约 0.016,
    远低于 chain.py 中 SIMILARITY_THRESHOLD=0.3。
    若降级时不补 score,所有候选会被过滤,检索功能静默失效。
    补 score=1.0(超过阈值)确保降级场景下检索仍可用。
"""

import logging

import numpy as np
from sentence_transformers import CrossEncoder

from ..config import settings

logger = logging.getLogger(__name__)


class Reranker:
    """重排序服务:CrossEncoder 对候选精排,返回 Top-K。"""

    def __init__(self, model: CrossEncoder | None) -> None:
        """注入 CrossEncoder 实例。

        Args:
            model: CrossEncoder 实例(可为 None,表示禁用重排序,直接透传候选)。
        """
        self._model = model

    def rerank(
            self,
            query: str,
            candidates: list[dict],
            top_k: int | None = None,
    ) -> list[dict]:
        """对候选列表重排序,返回 Top-K。

        Args:
            query: 用户查询。
            candidates: 候选列表(来自 HybridRetriever),每项含 chunk_text 字段。
            top_k: 返回数量,缺省读 settings.RERANK_TOP_K。

        Returns:
            重排序后的候选列表,每项含:
            - 原候选所有字段(chunk_text/doc_id/chunk_id/page/retrieval_method)
            - score: 归一化后的相关性分数(0~1)
            按 score 降序排列,取 Top-K。
            model 为 None 时补 score=1.0 后透传(不排序,不截断,降级)。
        """
        # model 为 None:降级透传(不排序、不截断)
        # 补 score=1.0 避免下游 SIMILARITY_THRESHOLD 过滤掉所有候选
        if self._model is None:
            logger.info(
                "Reranker 模型为 None,降级透传候选(补 score=1.0):候选数=%d",
                len(candidates),
            )
            return [{**c, "score": 1.0} for c in candidates]

        # 空候选直接返回空列表
        if not candidates:
            logger.debug("rerank 收到空候选列表,直接返回 []")
            return []

        # 解析 top_k:缺省读 settings.RERANK_TOP_K
        k = top_k if top_k is not None else settings.RERANK_TOP_K

        logger.debug(
            "开始重排序:候选数=%d, batch_size=%d, top_k=%d",
            len(candidates),
            settings.RERANKER_BATCH_SIZE,
            k,
        )

        # 构造 (query, chunk_text) pair 列表
        pairs = [(query, c["chunk_text"]) for c in candidates]

        # 调用 CrossEncoder.predict 批量推理,失败时降级返回原候选(不中断检索)
        import time as _time

        t_rerank = _time.perf_counter()
        try:
            raw_scores = self._model.predict(
                pairs,
                batch_size=settings.RERANKER_BATCH_SIZE,
            )
        except Exception as exc:  # noqa: BLE001 - 重排序失败需降级,不中断检索
            logger.error(
                "Reranker predict 调用失败,降级返回原候选(补 score=1.0,不排序):%s",
                exc,
            )
            return [{**c, "score": 1.0} for c in candidates]
        t_rerank_end = _time.perf_counter()

        # 确保 scores 是 list
        if isinstance(raw_scores, np.ndarray):
            scores_list = raw_scores.tolist()
        else:
            scores_list = list(raw_scores)

        # 验证分数数量与候选数量一致
        if len(scores_list) != len(candidates):
            logger.error(
                "分数数量与候选数量不匹配: scores=%d, candidates=%d, 降级返回原候选(补 score=1.0)",
                len(scores_list),
                len(candidates),
            )
            return [{**c, "score": 1.0} for c in candidates]

        # 归一化到 [0, 1]
        normalized_scores = self._normalize_scores(scores_list)

        # 写入 score 字段(浅拷贝候选,避免修改原对象)
        reranked = [
            {**c, "score": float(s)}
            for c, s in zip(candidates, normalized_scores)
        ]

        # 按 score 降序排序
        reranked.sort(key=lambda x: x["score"], reverse=True)

        # 取 Top-K(k <= 0 时返回空列表)
        if k <= 0:
            return []
        reranked = reranked[:k]

        logger.debug(
            "重排序完成:返回数=%d,推理耗时=%.0fms",
            len(reranked),
            (t_rerank_end - t_rerank) * 1000,
        )
        return reranked

    @staticmethod
    def _normalize_scores(raw_scores: list[float]) -> list[float]:
        """将原始分数归一化到 [0, 1]。

        CrossEncoder.predict 默认返回 logits(可为任意实数),通过 sigmoid
        归一化到 [0, 1]。若所有分数已在 [0, 1] 范围内(模型已内置激活函数),
        则直接使用,避免重复归一化。

        Args:
            raw_scores: 模型输出的原始分数列表。

        Returns:
            归一化后的分数列表(0~1),与输入等长。
        """
        arr = np.asarray(raw_scores, dtype=np.float64)

        # 所有分数均在 [0, 1] 时视为已归一化(模型内置激活),直接返回
        if np.all((arr >= 0.0) & (arr <= 1.0)):
            logger.debug("重排序分数已在 [0,1] 范围,跳过 sigmoid 归一化")
            return arr.tolist()

        # sigmoid 归一化:1 / (1 + exp(-x))
        # 使用 clip 防止溢出
        arr_clipped = np.clip(arr, -500, 500)
        normalized = 1.0 / (1.0 + np.exp(-arr_clipped))

        # 数值安全:clip 到 [0, 1]
        normalized = np.clip(normalized, 0.0, 1.0)

        logger.debug(
            "sigmoid 归一化完成: min=%.4f, max=%.4f, mean=%.4f",
            np.min(normalized),
            np.max(normalized),
            np.mean(normalized),
        )

        return normalized.tolist()