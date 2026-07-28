"""查询优化模块:查询重写 + HyDE + 问题拆分,各功能独立开关。

优化后的查询列表用于检索,原始查询用于最终 LLM 生成(避免改写影响回答语义)。
所有功能从 ``settings`` 读取开关,关闭时直接透传原始查询;
LLM 未注入(``llm is None``)时所有优化功能降级为返回原始查询。

三种优化策略(互斥优先级,取首个启用的功能):
1. 查询重写(Query Rewriting):LLM 将原始问题改写为更适合检索的形式。
2. HyDE(Hypothetical Document Embeddings):LLM 生成假设性答案文档用于向量检索。
3. 问题拆分(Query Decomposition):LLM 将复杂问题拆分为多个可独立检索的子问题。
"""

import logging

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage

from ..config import settings

logger = logging.getLogger(__name__)

# ===== Prompt 模板 =====
_REWRITE_PROMPT = """请将以下用户问题改写为更适合检索的形式,要求:
1. 补充必要的上下文,使问题更明确
2. 修正歧义,提取关键词
3. 保持原意,不要引入新信息
4. 直接输出改写后的问题,不要附加说明

原始问题:{query}
改写后的问题:"""

_HYDE_PROMPT = """请基于以下问题,生成一段可能的答案文档(100-200字),
该文档将用于向量检索以召回相关资料。要求:
1. 内容应是与问题相关的假设性解答
2. 即使不完全准确也有助于召回相关文档
3. 直接输出文档内容,不要附加说明

问题:{query}
假设性答案文档:"""

_DECOMPOSE_PROMPT = """请将以下复杂问题拆分为若干子问题,每行一个,要求:
1. 子问题应覆盖原问题的各个子主题
2. 子问题应可独立检索
3. 直接输出子问题列表,不要编号,不要附加说明

原始问题:{query}
子问题列表:"""


class QueryOptimizer:
    """查询优化器:查询重写 + HyDE + 问题拆分,各功能独立开关。

    优化后的查询列表用于检索,原始查询用于最终 LLM 生成(避免改写影响回答语义)。
    所有功能从 settings 读取开关,关闭时直接透传原始查询。
    """

    def __init__(self, llm: BaseChatModel | None = None) -> None:
        """注入 LLM 实例。

        Args:
            llm: BaseChatModel 实例(ChatOpenAI 或 ChatOllama,从 chain.build_llm 获取)。
                为 None 时所有优化功能降级为直接返回原始查询。
        """
        self._llm = llm

    def optimize(self, query: str) -> list[str]:
        """对查询进行优化,返回优化后的查询列表(可能多个)。

        优先级顺序(独立开关,互斥取首个启用的功能):
        1. QUERY_DECOMPOSE_ENABLED=true:LLM 拆分子问题,返回 [sub_q1, sub_q2, ...]
        2. HYDE_ENABLED=true:LLM 生成虚构文档,返回 [hyde_doc]
        3. QUERY_REWRITE_ENABLED=true:LLM 改写查询,返回 [rewritten_query]

        全部关闭或 llm 为 None:返回 [original_query]。
        任一启用的功能在 LLM 调用失败/空响应时,降级返回 [original_query]。

        Args:
            query: 用户原始查询。

        Returns:
            优化后的查询列表(至少含 1 项)。
        """
        logger.debug("开始查询优化:query=%s", query)

        # LLM 未注入:所有优化功能降级为返回原始查询
        if self._llm is None:
            logger.debug("LLM 未注入,降级返回原始查询")
            return [query]

        # 互斥优先级:取首个启用的功能
        if settings.QUERY_REWRITE_ENABLED:
            result = self._rewrite(query)
            logger.debug("查询优化完成:使用查询重写,返回 %d 条查询", len(result))
            return result

        if settings.QUERY_DECOMPOSE_ENABLED:
            result = self._decompose(query)
            logger.debug("查询优化完成:使用问题拆分,返回 %d 条查询", len(result))
            return result

        if settings.HYDE_ENABLED:
            result = self._hyde(query)
            logger.debug("查询优化完成:使用 HyDE,返回 %d 条查询", len(result))
            return result

        logger.debug("未启用任何查询优化功能,返回原始查询")
        return [query]

    # ------------------------------------------------------------------
    # 内部:LLM 调用与文本提取
    # ------------------------------------------------------------------

    def _invoke_llm(self, prompt: str) -> str:
        """调用 LLM 并返回响应文本。

        失败(异常或 LLM 未注入)时返回空字符串,由调用方降级处理。

        Args:
            prompt: 完整的 prompt 文本(已填入 query)。

        Returns:
            LLM 响应的content;失败时返回空字符串。
        """
        if self._llm is None:
            return ""
        try:
            response = self._llm.invoke(prompt)
        except Exception as e:  # noqa: BLE001 - LLM 失败需降级,不阻断检索流程
            logger.warning("LLM 调用失败,降级返回原始查询:%s", e)
            return ""
        return self._extract_text(response)

    @staticmethod
    def _extract_text(response) -> str:
        """
        从 LLM 响应消息中提取content。
        """
        if isinstance(response, AIMessage):
            return response.content
        return ""

    # ------------------------------------------------------------------
    # 三种优化策略
    # ------------------------------------------------------------------

    def _rewrite(self, query: str) -> list[str]:
        """查询重写:LLM 将原始问题改写为更适合检索的形式。

        失败(异常/空响应)时降级返回 [query]。

        Args:
            query: 用户原始查询。

        Returns:
            包含单个改写后查询的列表;失败时为 [query]。
        """
        # 用 replace 而非 str.format,避免 query 含 { 时抛 KeyError/IndexError
        prompt = _REWRITE_PROMPT.replace("{query}", query)
        text = self._invoke_llm(prompt)
        if not text:
            logger.warning("查询重写返回空响应,降级返回原始查询")
            return [query]
        return [text]

    def _hyde(self, query: str) -> list[str]:
        """HyDE:LLM 生成假设性答案文档用于向量检索。

        失败(异常/空响应)时降级返回 [query]。

        Args:
            query: 用户原始查询。

        Returns:
            包含单个虚构文档的列表;失败时为 [query]。
        """
        # 用 replace 而非 str.format,避免 query 含 { 时抛 KeyError/IndexError
        prompt = _HYDE_PROMPT.replace("{query}", query)
        text = self._invoke_llm(prompt)
        if not text:
            logger.warning("HyDE 返回空响应,降级返回原始查询")
            return [query]
        return [text]

    def _decompose(self, query: str) -> list[str]:
        """问题拆分:LLM 将复杂问题拆分为多个可独立检索的子问题。

        失败(异常/空响应/拆分结果为空)时降级返回 [query]。

        Args:
            query: 用户原始查询。

        Returns:
            子问题列表;失败时为 [query]。
        """
        # 用 replace 而非 str.format,避免 query 含 { 时抛 KeyError/IndexError
        prompt = _DECOMPOSE_PROMPT.replace("{query}", query)
        text = self._invoke_llm(prompt)
        if not text:
            logger.warning("问题拆分返回空响应,降级返回原始查询")
            return [query]
        # 按行 split,过滤空行,strip
        sub_questions = [line.strip() for line in text.splitlines() if line.strip()]
        if not sub_questions:
            logger.warning("问题拆分结果为空,降级返回原始查询")
            return [query]
        return sub_questions
