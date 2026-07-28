"""练习评估服务层。

职责:
- 抽题:从指定文档的 chunk 中随机抽取 N 道题,创建练习会话。
- 单题评估:用纯算法(embedding 相似度 + 关键词覆盖)对用户答案评分,**不调 LLM**。
- 整体评语:练习全部完成后调 LLM 生成总结(保留 LLM,因为自然语言总结
  难以用纯规则做到「像人话」)。
- 会话查询:获取会话详情、最终结果(汇总)、历史列表、作废。

设计要点:
- 单题评分 = 0.7 × embedding 余弦相似度 + 0.3 × 关键词覆盖率(0-100 分)。
- 不调 LLM、不调 RAG 检索,延迟从 3-10s 降到 200-700ms。
- 评语由模板根据分数档位 + 命中/未命中关键词动态生成,避免固定话术。
- 整体评语仍调 LLM(语义生成场景规则难做),仅在「全部答完」后触发一次。
- ``evaluate_answer`` / ``generate_session_summary`` 同步实现,路由层用
  ``asyncio.to_thread`` 调度以避免阻塞事件循环。
"""

import logging
import math
import random
import re
from collections import Counter

import jieba
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from .. import database
from ..core.embedding import get_embedding
from ..core.exceptions import (
    NotFoundException,
    RAGError,
    ValidationError,
)
from ..rag.chain import build_llm

logger = logging.getLogger(__name__)


# ===== 单题评分:评分公式权重 =====
# 经验值:embedding 相似度考虑整体语义,关键词覆盖关注具体要点。
# 二者互补,公式:final = SIMILARITY_WEIGHT * sim + KEYWORD_WEIGHT * kw_coverage
SIMILARITY_WEIGHT: float = 0.7  # embedding 相似度权重
KEYWORD_WEIGHT: float = 0.3     # 关键词覆盖权重

# 关键词抽取相关参数
_KEYWORD_TOP_K: int = 12        # 从参考答案中抽取的关键词数
_KEYWORD_MIN_LEN: int = 2       # 过滤长度小于此的词(单字噪声大)

# 中文常用停用词(精简版,避免引入大型停用词表;覆盖率足够)
_STOPWORDS: frozenset[str] = frozenset({
    # 虚词 / 连词 / 介词
    "的", "了", "是", "在", "和", "与", "或", "及", "以及",
    "也", "都", "并", "而", "但", "却", "如", "若", "可", "能",
    "我", "你", "他", "她", "它", "我们", "你们", "他们",
    "这", "那", "这个", "那个", "这些", "那些",
    "对", "以", "为", "从", "到", "向", "由", "被", "让",
    "上", "下", "中", "里", "外", "前", "后", "内",
    "不", "没", "无", "非", "未", "再", "又", "还",
    "就", "才", "只", "便", "即", "使", "因", "所",
    "把", "将", "给", "跟", "比", "按", "据",
    # 标点与空白
    ",", ".", "。", "、", "?", "!", "?", "!", " ", "\n", "\t",
    ":", ";", ":", ";", "(", ")", "(", ")", "[", "]", "【", "】",
    # 数字与量词
    "一", "二", "三", "四", "五", "六", "七", "八", "九", "十",
    "个", "些", "种", "类", "项", "次", "点",
})


# ===== 整体评语 prompt(练习结束后生成) =====
# 角色:资深面试官/教练,基于每道题的分数+评语,给出整体表现总结与改进建议
# 输出:Markdown 格式,200-500 字,分 3 段(整体表现 / 优势 / 待改进)
SESSION_SUMMARY_SYSTEM_PROMPT: str = (
    "你是一位资深的技术面试教练,负责基于候选人在一次模拟练习中的逐题表现,"
    "输出一份整体评语总结。\n"
    "输入:每道题包含题目、参考答案、候选人答案、0-100 分、单项评语。\n"
    "输出要求:\n"
    "- 用中文,Markdown 格式,200-500 字之间\n"
    "- 分为三段,使用二级标题:## 整体表现 / ## 主要优势 / ## 待改进方向\n"
    "- 不要逐题复述,聚焦「模式」与「趋势」(哪些类型题答得好/差)\n"
    "- 改进方向要具体可执行,避免空泛口号\n"
    "- 不需要输出其他前言或结语,直接给三段 Markdown\n"
    "严格按格式输出,不要包裹在代码块里。"
)

SESSION_SUMMARY_USER_PROMPT_TEMPLATE: str = (
    "【练习文档】{document_name}\n"
    "【平均分】{average_score} / 100(共 {total_questions} 道题,完成 {completed_count} 道)\n\n"
    "【逐题表现】\n{items}\n\n"
    "请基于上述表现输出整体评语。"
)


def _select_random_chunks(
    chunks: list[dict], count: int
) -> list[dict]:
    """从 chunk 列表中随机抽取指定数量的题目(无放回)。

    题目数量不足时返回全部(由上层决定是否抛错)。

    Args:
        chunks: 文档全部 chunk 字典列表(每项含 question/answer/id)。
        count: 期望抽取数量。

    Returns:
        抽取的 chunk 列表(已随机打乱顺序,实际数量 = min(count, len(chunks)))。
    """
    if count >= len(chunks):
        return list(chunks)
    return random.sample(chunks, count)


def _cosine_similarity(v1: list[float], v2: list[float]) -> float:
    """计算两个向量的余弦相似度。

    返回值范围 ``[-1, 1]``:1 表示完全同向,0 表示正交,-1 表示完全反向。
    任一向量为零向量时返回 0(避免除零)。

    Args:
        v1: 向量 1(同维度,已归一化更佳)。
        v2: 向量 2(同维度,已归一化更佳)。

    Returns:
        余弦相似度。
    """
    if len(v1) != len(v2):
        # 维度不一致按 0 处理(比抛错更安全:embed_documents 偶发长度异常)
        logger.warning(
            "embedding 维度不一致(v1=%d, v2=%d),相似度按 0 计算",
            len(v1), len(v2),
        )
        return 0.0
    dot = sum(a * b for a, b in zip(v1, v2))
    n1 = math.sqrt(sum(a * a for a in v1))
    n2 = math.sqrt(sum(b * b for b in v2))
    if n1 == 0 or n2 == 0:
        return 0.0
    return dot / (n1 * n2)


def _extract_keywords(text: str, top_k: int = _KEYWORD_TOP_K) -> list[str]:
    """从文本中抽取 top-K 关键词(jieba 分词 + 停用词 + 词频统计)。

    策略:
    1. jieba 精确模式分词
    2. 过滤:停用词、纯数字、纯标点、长度 < _KEYWORD_MIN_LEN
    3. 按词频降序取 top_k

    Args:
        text: 输入文本(可空字符串,空时返回空列表)。
        top_k: 返回的关键词数量上限。

    Returns:
        关键词列表(去重,按词频降序)。
    """
    if not text or not text.strip():
        return []
    tokens = [
        t.strip() for t in jieba.cut(text)
        if len(t.strip()) >= _KEYWORD_MIN_LEN
        and t.strip() not in _STOPWORDS
        and not re.fullmatch(r"[\d\W]+", t.strip())  # 纯数字 / 纯标点
    ]
    if not tokens:
        return []
    counter = Counter(tokens)
    return [word for word, _ in counter.most_common(top_k)]


def _keyword_coverage(
    reference: str, user: str, top_k: int = _KEYWORD_TOP_K
) -> tuple[float, set[str], set[str]]:
    """计算用户答案对参考答案关键词的覆盖度。

    流程:
    1. 从参考答案抽取 top_k 关键词
    2. 用户答案同样分词(不过滤词频),看哪些关键词出现在用户答案中
    3. 返回(覆盖率, 命中集合, 未命中集合)

    Args:
        reference: 参考答案原文。
        user: 用户答案原文。
        top_k: 参考答案关键词数量。

    Returns:
        ``(coverage, matched, missing)``:
        - coverage: 命中率(0-1,无关键词时返回 0)
        - matched: 命中的关键词集合
        - missing: 未命中的关键词集合
    """
    keywords = _extract_keywords(reference, top_k=top_k)
    if not keywords:
        return 0.0, set(), set()
    if not user or not user.strip():
        return 0.0, set(), set(keywords)
    # 用户答案的分词(用 set 去重后判断包含)
    user_tokens = set(
        t.strip() for t in jieba.cut(user)
        if len(t.strip()) >= _KEYWORD_MIN_LEN
    )
    matched = {kw for kw in keywords if kw in user_tokens}
    missing = {kw for kw in keywords if kw not in user_tokens}
    coverage = len(matched) / len(keywords)
    return coverage, matched, missing


def _format_algorithmic_feedback(
    score: int,
    similarity: float,
    matched: set[str],
    missing: set[str],
) -> str:
    """根据分数档位 + 命中/未命中关键词生成评语文本。

    评语结构(共 3 段):
    1. 总评:按分数档位给一句定性评语
    2. 命中要点:列出用户覆盖到的关键概念
    3. 待补充:列出未覆盖的关键概念(最多 6 个,避免太长)

    Args:
        score: 最终得分(0-100)。
        similarity: embedding 相似度(0-1,已 max(0, _) 处理过)。
        matched: 命中关键词集合。
        missing: 未命中关键词集合。

    Returns:
        评语 Markdown 文本(已含换行)。
    """
    # 1. 总评档位
    if score >= 90:
        level = "优秀"
        comment = "回答与参考答案高度一致,要点和语义都覆盖到位。"
    elif score >= 75:
        level = "良好"
        comment = "回答整体准确,核心要点已覆盖,部分细节可进一步补充。"
    elif score >= 60:
        level = "及格"
        comment = "回答基本切题,但关键要点覆盖度有限,建议再补充一些核心概念。"
    elif score >= 40:
        level = "偏弱"
        comment = "回答与参考答案差异较大,关键要点缺失较多,建议结合文档重新梳理。"
    else:
        level = "不足"
        comment = "回答与参考答案语义差距明显,建议先通读相关文档章节再尝试作答。"

    lines: list[str] = [f"**总评:{level}({score} / 100)** — {comment}"]

    # 2. 命中要点(去空集时跳过)
    if matched:
        matched_text = "、".join(sorted(matched))
        lines.append(f"**已覆盖要点**({len(matched)} 个):{matched_text}")

    # 3. 待补充(最多列 6 个,避免评语过长)
    if missing:
        sample = sorted(missing)
        if len(sample) > 6:
            sample = sample[:6] + [f"等 {len(missing) - 6} 项"]
        missing_text = "、".join(sample)
        lines.append(f"**待补充要点**:{missing_text}")

    # 4. 语义相似度辅助说明(给用户直观参考)
    sim_pct = round(similarity * 100)
    lines.append(f"(语义相似度参考:{sim_pct}%)")

    return "\n\n".join(lines)


def start_practice(
    document_id: str, question_count: int
) -> dict:
    """开始一次练习:从指定文档随机抽题 + 写入会话表。

    Args:
        document_id: 文档 id(必须为 ready 状态)。
        question_count: 抽题数量(由 Pydantic schema 校验 1-10)。

    Returns:
        字典,字段对齐 ``PracticeStartOut``:
        session_id / document_id / document_name / total_questions / questions。

    Raises:
        NotFoundException: 文档不存在时抛出。
        ValidationError: 文档状态非 ready 或题目数为 0 时抛出。
    """
    # 1. 校验文档存在 + 状态为 ready
    doc = database.get_document(document_id)
    if doc is None:
        raise NotFoundException("文档", document_id)
    if doc["status"] != "ready":
        raise ValidationError(
            f"文档状态为 {doc['status']},无法开始练习(仅 ready 状态可练习)",
            code="DOCUMENT_NOT_READY",
        )

    # 2. 获取文档全部 chunk
    chunks = database.list_chunks_by_doc(document_id)
    # 过滤掉空题(无 question 文本的 chunk 不应被抽中)
    valid_chunks = [c for c in chunks if c.get("question", "").strip()]
    if not valid_chunks:
        raise ValidationError(
            "该文档没有可用题目,无法开始练习",
            code="NO_QUESTIONS",
        )

    # 3. 随机抽题(无放回,不足则取全部)
    selected = _select_random_chunks(valid_chunks, question_count)

    # 4. 写会话表
    session = database.create_practice_session(
        document_id=document_id,
        document_name=doc["original_name"],
        total_questions=len(selected),
    )

    # 5. 写题目表(用 chunk.id 作为关联)
    questions_payload = [
        {
            "chunk_id": c["id"],
            "question": c["question"],
            "reference_answer": c.get("answer", ""),
            "question_index": idx,
        }
        for idx, c in enumerate(selected)
    ]
    database.add_practice_questions(session["id"], questions_payload)

    # 6. 读取并组装响应(包含会话元数据 + 题目列表)
    question_rows = database.list_practice_questions(session["id"])
    return {
        "session_id": session["id"],
        "document_id": document_id,
        "document_name": doc["original_name"],
        "total_questions": session["total_questions"],
        "questions": question_rows,
    }


def evaluate_answer(
    question_id: str,
    user_answer: str,
    model_id: str = "",  # 保留参数以兼容路由层签名(纯算法不使用)
    thinking: bool = False,
) -> dict:
    """评估单道题的答案:**纯算法实现,不调 LLM**。

    算法流程:
    1. 校验题目存在,写入用户答案(无论后续是否成功,先持久化输入)。
    2. 对「参考答案 + 用户答案」调 embedding 模型取向量。
    3. 计算余弦相似度(裁剪到 [0, 1])。
    4. jieba 抽取参考答案关键词,统计用户答案覆盖率。
    5. 加权得分 = SIMILARITY_WEIGHT × sim + KEYWORD_WEIGHT × kw_coverage。
    6. 用模板根据分数 + 命中/未命中关键词生成评语,写回数据库。

    Args:
        question_id: 练习题目 id。
        user_answer: 用户答案原文(可空字符串)。
        model_id: 兼容参数,纯算法不调 LLM,实际忽略;保留是为路由层签名稳定。
        thinking: 兼容参数,纯算法不使用。

    Returns:
        字典,字段对齐 ``PracticeSubmitOut``:
        question_id / score / feedback / completed_at。

    Raises:
        NotFoundException: 题目不存在时抛出。
        RAGError: embedding 调用失败时抛出。
    """
    # 1. 校验题目存在
    question = database.get_practice_question(question_id)
    if question is None:
        raise NotFoundException("练习题目", question_id)

    # 2. 写入用户答案(无论后续评估是否成功,先持久化用户的输入)
    if user_answer is not None:
        database.update_practice_answer(question_id, user_answer)

    reference = (question.get("reference_answer") or "").strip()
    user_text = (user_answer or "").strip()

    # 3. embedding 取向量(参考答案 + 用户答案)
    #    边界:用户答案为空时,sim 与 coverage 都按 0 处理,跳过 embedding 调用
    try:
        if user_text:
            emb = get_embedding()
            vectors = emb.embed_documents([reference, user_text])
            sim = max(0.0, _cosine_similarity(vectors[0], vectors[1]))
        else:
            sim = 0.0
    except Exception as e:
        logger.error("评估 embedding 调用失败: %s", e, exc_info=True)
        raise RAGError(f"评估 embedding 调用失败: {e}") from e

    # 4. 关键词覆盖(参考答案抽取 + 用户答案分词匹配)
    coverage, matched, missing = _keyword_coverage(reference, user_text)

    # 5. 加权得分(0-100 整数)
    raw = SIMILARITY_WEIGHT * sim * 100 + KEYWORD_WEIGHT * coverage * 100
    score = max(0, min(100, int(round(raw))))

    # 6. 模板生成评语 + 写回
    feedback = _format_algorithmic_feedback(
        score=score, similarity=sim, matched=matched, missing=missing
    )
    database.update_practice_score(question_id, score, feedback)

    # 7. 读出已写入的 completed_at(由 update_practice_score 自动设置)
    updated = database.get_practice_question(question_id)
    return {
        "question_id": question_id,
        "score": score,
        "feedback": feedback,
        "completed_at": updated.get("completed_at") if updated else None,
    }


def get_session(session_id: str) -> dict:
    """获取练习会话详情(元数据 + 全部题目列表)。

    Args:
        session_id: 会话 id。

    Returns:
        字典,字段对齐 ``PracticeSessionOut``。

    Raises:
        NotFoundException: 会话不存在时抛出。
    """
    session = database.get_practice_session(session_id)
    if session is None:
        raise NotFoundException("练习会话", session_id)
    questions = database.list_practice_questions(session_id)
    return {
        "session_id": session["id"],
        "document_id": session["document_id"],
        "document_name": session["document_name"],
        "total_questions": session["total_questions"],
        "created_at": session["created_at"],
        "completed_at": session.get("completed_at"),
        "summary": session.get("summary"),
        "questions": questions,
    }


def get_session_result(session_id: str) -> dict:
    """获取会话最终结果(含汇总分数)。

    Args:
        session_id: 会话 id。

    Returns:
        字典,字段对齐 ``PracticeSessionResultOut``:
        含 completed_count(已完成评估的题目数)与 average_score(平均分,无则为 null)。

    Raises:
        NotFoundException: 会话不存在时抛出。
    """
    session = database.get_practice_session(session_id)
    if session is None:
        raise NotFoundException("练习会话", session_id)
    questions = database.list_practice_questions(session_id)

    # 计算汇总统计
    scored = [q for q in questions if q.get("score") is not None]
    completed_count = len(scored)
    if completed_count > 0:
        average_score = round(
            sum(q["score"] for q in scored) / completed_count, 2
        )
    else:
        average_score = None

    return {
        "session_id": session["id"],
        "document_id": session["document_id"],
        "document_name": session["document_name"],
        "total_questions": session["total_questions"],
        "completed_count": completed_count,
        "average_score": average_score,
        "created_at": session["created_at"],
        "completed_at": session.get("completed_at"),
        "summary": session.get("summary"),
        "questions": questions,
    }


def list_sessions_by_doc(document_id: str) -> dict:
    """列出指定文档的历史练习会话(按时间倒序,每项含汇总统计)。

    用于前端"历史练习"侧栏展示。题目明细不在此接口返回(避免大 payload),
    需要时调 ``get_session_result(session_id)`` 获取。

    Args:
        document_id: 文档 id。

    Returns:
        字典,字段对齐 ``PracticeSessionListOut``:
        document_id / sessions。

    Raises:
        NotFoundException: 文档不存在时抛出。
    """
    # 1. 校验文档存在(返回空列表语义不强,显式抛错更明确)
    doc = database.get_document(document_id)
    if doc is None:
        raise NotFoundException("文档", document_id)

    # 2. 读取会话列表(DB 层按 created_at DESC 排序)
    sessions = database.list_practice_sessions_by_doc(document_id)

    # 3. 补全每项的 completed_count / average_score(读取题目表)
    #    N+1 风险:练习量小可接受,大量数据时可改为 SQL JOIN 一次查完
    items: list[dict] = []
    for s in sessions:
        questions = database.list_practice_questions(s["id"])
        scored = [q for q in questions if q.get("score") is not None]
        completed_count = len(scored)
        if completed_count > 0:
            average_score = round(
                sum(q["score"] for q in scored) / completed_count, 2
            )
        else:
            average_score = None
        items.append({
            "session_id": s["id"],
            "document_id": s["document_id"],
            "document_name": s["document_name"],
            "total_questions": s["total_questions"],
            "completed_count": completed_count,
            "average_score": average_score,
            "created_at": s["created_at"],
            "completed_at": s.get("completed_at"),
            "has_summary": bool(s.get("summary")),
        })

    return {
        "document_id": document_id,
        "sessions": items,
    }


def generate_session_summary(
    session_id: str, model_id: str, thinking: bool = False
) -> dict:
    """生成练习会话的整体评语(由所有题汇总得到)。

    流程:
    1. 读会话 + 全部题目;若会话不存在抛 NotFoundException。
    2. 若服务端已有 summary(``s.get("summary")`` 非空),直接返回 cached=True。
    3. 否则构建 LLM,基于"平均分 + 每题(question/answer/user_answer/score/feedback)"
       调用 LLM 输出 Markdown 整体评语;写回数据库。

    Args:
        session_id: 练习会话 id。
        model_id: 用于生成评语的 LLM 模型 id(与评估一致)。
        thinking: 是否启用深度思考(透传给 LLM)。

    Returns:
        字典,字段对齐 ``PracticeSummaryOut``: session_id / summary / cached。

    Raises:
        NotFoundException: 会话不存在时抛出。
        RAGError: LLM 调用失败时抛出。
        ValidationError: 全部题目未评估完成时抛出(避免给空总结)。
    """
    # 1. 读会话与题目
    session = database.get_practice_session(session_id)
    if session is None:
        raise NotFoundException("练习会话", session_id)
    questions = database.list_practice_questions(session_id)

    # 2. 命中缓存则直接返回,避免重复 LLM 调用与扣费
    cached_summary = session.get("summary")
    if cached_summary:
        return {
            "session_id": session_id,
            "summary": cached_summary,
            "cached": True,
        }

    # 3. 校验:全部题必须完成评估,否则没意义做总结
    scored = [q for q in questions if q.get("score") is not None]
    if not scored:
        raise ValidationError(
            "尚无已评估的题目,无法生成整体评语",
            code="NO_SCORED_QUESTIONS",
        )
    if len(scored) < len(questions):
        # 部分题未完成也允许总结,但提示用户有遗漏
        logger.info(
            "练习会话 %s 有 %d/%d 题未完成评估,仍生成整体评语",
            session_id, len(questions) - len(scored), len(questions),
        )

    # 4. 计算平均分
    average_score = round(
        sum(q["score"] for q in scored) / len(scored), 2
    )

    # 5. 构造"逐题表现"文本(按 question_index 排序)
    items_text = "\n".join(
        f"- 题 {q.get('question_index', i) + 1}: 分数={q.get('score')}, "
        f"题目={q.get('question', '').strip()[:80]}, "
        f"用户答案={(q.get('user_answer') or '(未作答)')[:120]}, "
        f"单项评语={(q.get('feedback') or '').strip()[:200]}"
        for i, q in enumerate(sorted(
            scored, key=lambda x: x.get("question_index", 0)
        ))
    )

    # 6. 构建 LLM 并调用
    try:
        llm: BaseChatModel = build_llm(model_id)
    except Exception as e:
        logger.error("构建总结 LLM 失败: %s", e, exc_info=True)
        raise RAGError(f"总结模型构建失败: {e}") from e

    user_prompt = SESSION_SUMMARY_USER_PROMPT_TEMPLATE.format(
        document_name=session.get("document_name", "未知文档"),
        average_score=average_score,
        total_questions=len(questions),
        completed_count=len(scored),
        items=items_text,
    )
    messages = [
        SystemMessage(content=SESSION_SUMMARY_SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ]
    try:
        response = llm.invoke(messages)
    except Exception as e:
        logger.error("LLM 总结调用失败: %s", e, exc_info=True)
        raise RAGError(f"整体评语生成失败: {e}") from e

    raw_content = response.content if hasattr(response, "content") else str(response)
    summary_text = str(raw_content).strip()
    if not summary_text:
        # 兜底:LLM 返回空也给一个最小评语,避免前端空白
        summary_text = "整体评语生成失败,无法给出总结。请重试或检查模型配置。"

    # 7. 写回数据库(下次再调本接口则命中 cached 分支)
    database.update_practice_summary(session_id, summary_text)

    return {
        "session_id": session_id,
        "summary": summary_text,
        "cached": False,
    }


def discard_session(session_id: str) -> dict:
    """作废一次练习:删除会话及其全部题目记录。

    适用场景:用户在前端主动点击"退出"/"重新开始"放弃未完成的练习。
    已完成(``completed_at`` 已设置)的会话理论上不应被作废,但此处不强制校验,
    由前端按 stage 决定是否调用此接口,避免历史成绩被误删。

    Args:
        session_id: 练习会话 id。

    Returns:
        字典,字段对齐 ``PracticeDiscardOut``: session_id / discarded。
        若 session 不存在,discarded=False(不抛错,前端可忽略)。
    """
    ok = database.delete_practice_session(session_id)
    return {
        "session_id": session_id,
        "discarded": ok,
    }
