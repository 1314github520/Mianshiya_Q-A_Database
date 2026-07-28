"""稀疏检索模块:BM25 + jieba 中文分词,索引持久化。

提供 ``SparseRetriever`` 类,基于 ``bm25s`` 实现 BM25 关键词检索,
使用 ``jieba`` 进行中文分词。索引持久化到 ``settings.BM25_INDEX_PATH``,
支持增量添加(``add_chunks``)与按文档删除(``delete_by_doc``)。

bm25s 不原生支持真增量索引与按文档删除,本模块自行维护:
- ``self._corpus``:每项含 text/doc_id/chunk_id/page,索引位置即 chunk 序号
- ``self._doc_chunk_map``:doc_id → chunk 在 corpus 中的索引列表
- ``self._bm25``:当前 BM25 实例(无数据时为 None)
增删后全量重建 BM25 索引(语料规模可接受,重建成本低)。
"""

import json
import logging
import os

import bm25s
import jieba

from .. import config
from ..config import settings

logger = logging.getLogger(__name__)

# doc_chunk_map 单独保存的文件名(bm25s 不保存该映射,需本模块自行持久化)
_DOC_CHUNK_MAP_FILENAME = "doc_chunk_map.json"


class SparseRetriever:
    """稀疏检索器:BM25 + jieba 中文分词,索引持久化。"""

    def __init__(self) -> None:
        """初始化 BM25 索引。

        - 从 settings.BM25_INDEX_PATH 加载持久化索引(若存在)。
        - 无索引时初始化空索引(等待 add_chunks 填充)。
        - 内部维护 corpus 与 doc_id 映射,支持按 doc_id 删除。
        """
        self._corpus: list[dict] = []
        self._doc_chunk_map: dict[str, list[int]] = {}
        self._bm25: bm25s.BM25 | None = None

        # 解析索引路径(相对路径基于 backend 目录)
        self._index_path: str = self._resolve_index_path()

        # 无索引目录时直接初始化空索引
        if not os.path.isdir(self._index_path):
            logger.debug("索引目录不存在,初始化空索引:路径=%s", self._index_path)
            return

        # 加载 doc_chunk_map(若存在)
        self._doc_chunk_map = self._load_doc_chunk_map(self._index_path)

        # 加载 BM25 索引(若存在有效索引文件)
        try:
            self._bm25 = bm25s.BM25.load(self._index_path, load_corpus=True)
            # corpus 由 bm25s.save(corpus=...) 持久化,加载后挂在 retriever.corpus
            self._corpus = (
                list(self._bm25.corpus) if self._bm25.corpus is not None else []
            )
            # corpus 加载后若 doc_chunk_map 缺失则按 corpus 重建
            if not self._doc_chunk_map and self._corpus:
                self._rebuild_doc_chunk_map()
            logger.info(
                "BM25 索引加载成功:路径=%s,语料数=%d",
                self._index_path,
                len(self._corpus),
            )
        except Exception as e:  # noqa: BLE001 - 无索引文件或加载失败需降级为空索引
            # 无 BM25 索引文件或加载失败,初始化空索引
            logger.debug("BM25 索引加载失败,初始化空索引:%s", e)
            self._corpus = []
            self._doc_chunk_map = {}
            self._bm25 = None

    # ------------------------------------------------------------------
    # 路径解析
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_index_path() -> str:
        """解析 BM25 索引路径,相对路径基于 backend 目录解析。

        与 uploads 目录处理一致:相对路径拼接到 config.BASE_DIR,
        再取绝对路径。
        """
        path = settings.BM25_INDEX_PATH
        if not os.path.isabs(path):
            path = os.path.join(config.BASE_DIR, path)
        return os.path.abspath(path)

    # ------------------------------------------------------------------
    # 分词
    # ------------------------------------------------------------------

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        """使用 jieba 精确模式分词,过滤空白 token。

        Args:
            text: 待分词的文本。

        Returns:
            分词后的 token 列表(已去除空白项)。
        """
        tokens = jieba.cut(text, cut_all=False)
        return [t.strip() for t in tokens if t.strip()]

    # ------------------------------------------------------------------
    # 索引重建
    # ------------------------------------------------------------------

    def _rebuild_index(self) -> None:
        """全量重建 BM25 索引。

        bm25s 不支持真增量,每次 add/delete 后全量重建。
        corpus 为空时将 _bm25 置为 None,避免空索引调用 retrieve 报错。

        注意：创建 BM25 实例时必须传入 corpus 参数，这样 retrieve 返回的
        才是 corpus 中的文档（dict），而不是索引（numpy.int64）。
        """
        if not self._corpus:
            self._bm25 = None
            logger.debug("corpus 为空,BM25 索引置为 None")
            return

        # 对每个 chunk 的 text 分词,构造 list[list[str]]
        corpus_tokens = [self._tokenize(item["text"]) for item in self._corpus]
        # 创建 BM25 实例时传入 corpus，这样 retrieve 返回的是文档 dict 而非索引
        self._bm25 = bm25s.BM25(corpus=self._corpus)
        self._bm25.index(corpus_tokens)
        logger.debug("BM25 索引重建完成:语料数=%d", len(self._corpus))

    def _rebuild_doc_chunk_map(self) -> None:
        """根据当前 corpus 全量重建 doc_id → chunk 索引列表映射。"""
        mapping: dict[str, list[int]] = {}
        for idx, item in enumerate(self._corpus):
            doc_id = item.get("doc_id", "")
            mapping.setdefault(doc_id, []).append(idx)
        self._doc_chunk_map = mapping

    # ------------------------------------------------------------------
    # 公共接口
    # ------------------------------------------------------------------

    def add_chunks(self, doc_id: str, chunks: list[dict]) -> None:
        """增量添加题库切块到 BM25 索引(每道题一个 chunk)。

        Args:
            doc_id: 文档唯一标识。
            chunks: 切块列表,每项含 text、chunk_id、page(可选)、chunk_index、
                question(可选)、answer(可选)。
        jieba 分词后加入索引,关联 doc_id 与 chunk_id,并保留 question/answer 供检索回溯。
        """
        if not chunks:
            logger.debug("add_chunks 收到空 chunks 列表,跳过:doc_id=%s", doc_id)
            return

        # 追加到 corpus(保留 text/doc_id/chunk_id/page/question/answer 六个字段)
        for chunk in chunks:
            item = {
                "text": chunk.get("text", ""),
                "doc_id": doc_id,
                "chunk_id": chunk.get("chunk_id", ""),
                "page": chunk.get("page"),
                "question": chunk.get("question", ""),
                "answer": chunk.get("answer", ""),
            }
            self._corpus.append(item)

        # 重建 doc_id 映射与 BM25 索引
        self._rebuild_doc_chunk_map()
        self._rebuild_index()
        logger.info(
            "BM25 索引增量添加完成:doc_id=%s,新增块数=%d",
            doc_id,
            len(chunks),
        )

    def delete_by_doc(self, doc_id: str) -> None:
        """按 doc_id 删除该文档的所有 token 记录。"""
        if doc_id not in self._doc_chunk_map:
            logger.debug("delete_by_doc 未找到 doc_id=%s,无需删除", doc_id)
            return

        # 收集待删除索引(降序删除避免索引偏移)
        indices_to_delete = sorted(self._doc_chunk_map[doc_id], reverse=True)
        for idx in indices_to_delete:
            if 0 <= idx < len(self._corpus):
                del self._corpus[idx]

        removed_count = len(indices_to_delete)
        # 重建 doc_id 映射与 BM25 索引
        self._rebuild_doc_chunk_map()
        self._rebuild_index()
        logger.info(
            "BM25 索引删除完成:doc_id=%s,删除块数=%d",
            doc_id,
            removed_count,
        )

    def search(self, query: str, top_n: int | None = None) -> list[dict]:
        """BM25 检索:返回 Top-N 候选。

        Args:
            query: 查询文本。
            top_n: 返回数量,缺省读 settings.SPARSE_TOP_N。

        Returns:
            候选列表,每项为字典:
            {
                "chunk_text": str,
                "doc_id": str,
                "chunk_id": str,
                "score": float,
            }
            按 score 降序排列。
        """
        # 空索引直接返回空列表(避免调用 bm25s.retrieve 报错)
        if not self._corpus or self._bm25 is None:
            logger.debug("BM25 索引为空,search 直接返回空列表")
            return []

        # 空查询直接返回空列表
        if not query.strip():
            return []

        # top_n 缺省读 settings.SPARSE_TOP_N,并限制不超过 corpus 大小
        k = top_n if top_n is not None else settings.SPARSE_TOP_N
        k = min(k, len(self._corpus))
        if k <= 0:
            return []

        # jieba 分词查询
        query_tokens = self._tokenize(query)
        if not query_tokens:
            return []

        # bm25s.retrieve 期望 query_tokens 为 list[list[str]](二维嵌套)
        # query_tokens 已经是 list[str],包装成 [query_tokens] 符合 batch 格式
        # 返回 results/scores 均为 shape=(n_queries, k) 的二维数组
        # results[0, i] 为第 0 个查询的第 i 个结果(corpus 中的 dict)
        # scores[0, i] 为对应的 BM25 分数
        results, scores = self._bm25.retrieve([query_tokens], k=k)

        candidates: list[dict] = []
        for i in range(results.shape[1]):
            item = results[0, i]
            score = scores[0, i]
            # item 是 corpus 中的 dict,包含 text/doc_id/chunk_id/question/answer 等字段
            candidates.append(
                {
                    "chunk_text": item.get("text", ""),
                    "doc_id": item.get("doc_id", ""),
                    "chunk_id": item.get("chunk_id", ""),
                    "score": float(score),
                    "question": item.get("question", ""),
                    "answer": item.get("answer", ""),
                }
            )

        # 按 score 降序排列(bm25s 通常已排序,保险起见再排一次)
        candidates.sort(key=lambda x: x["score"], reverse=True)
        logger.debug("BM25 检索完成:查询=%s,返回数=%d", query, len(candidates))
        return candidates

    def save(self) -> None:
        """持久化索引到磁盘(settings.BM25_INDEX_PATH)。"""
        os.makedirs(self._index_path, exist_ok=True)

        if self._bm25 is not None and self._corpus:
            # 保存 BM25 索引与 corpus(bm25s 接受任意 JSON-able 列表,可存 dict 列表)
            self._bm25.save(self._index_path, corpus=self._corpus)
        else:
            # 空索引:仅创建目录,不写入 BM25 索引文件
            logger.debug("BM25 索引为空,跳过索引文件写入")

        # doc_chunk_map 单独保存为 JSON(bm25s 不保存该映射)
        self._save_doc_chunk_map(self._index_path)
        logger.info(
            "BM25 索引持久化完成:路径=%s,语料数=%d",
            self._index_path,
            len(self._corpus),
        )

    # ------------------------------------------------------------------
    # doc_chunk_map 持久化
    # ------------------------------------------------------------------

    def _save_doc_chunk_map(self, index_path: str) -> None:
        """将 doc_id → chunk 索引映射保存为 JSON 文件。

        Args:
            index_path: 索引目录绝对路径。
        """
        map_path = os.path.join(index_path, _DOC_CHUNK_MAP_FILENAME)
        with open(map_path, "w", encoding="utf-8") as f:
            json.dump(self._doc_chunk_map, f, ensure_ascii=False, indent=2)

    @staticmethod
    def _load_doc_chunk_map(index_path: str) -> dict[str, list[int]]:
        """从 JSON 文件加载 doc_id → chunk 索引映射。

        Args:
            index_path: 索引目录绝对路径。

        Returns:
            doc_id → chunk 索引列表的映射字典;文件不存在或格式异常时返回空字典。
        """
        map_path = os.path.join(index_path, _DOC_CHUNK_MAP_FILENAME)
        if not os.path.isfile(map_path):
            return {}
        try:
            with open(map_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return {}
            return data
        except (json.JSONDecodeError, OSError) as e:
            logger.warning("doc_chunk_map 加载失败,返回空映射:%s", e)
            return {}
