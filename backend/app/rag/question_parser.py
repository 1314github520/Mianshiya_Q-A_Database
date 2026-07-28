"""题库文件解析器:解析 Q:/A: 格式,提取题目-答案对。

本模块为"面试鸭"题库场景定制,替代通用文档加载器(loader.py)与切块器(splitter.py)。

支持格式:
    Q: 题目内容(可跨多行)
    A: 答案内容(可跨多行)

一个文件可包含多道题,每道题由 Q: 和 A: 标记组成。遇到下一个 Q: 时视为新题开始。

格式容错:
- 大小写不敏感:Q/q 均可识别为题目标记,A/a 均可识别为答案标记
- 冒号前后空格可选:``Q:``、``Q :``、``Q:``、``Q :`` 均可
- 行首空格可选:``   Q: xxx`` 同样识别
- 非标记行(空行、注释、普通文本)追加到当前字段(题目或答案)

解析结果:
    返回 ``list[Question]``,每项含 question(题目)与 answer(答案)两个字符串字段。
    - question 必须非空(否则该题被跳过)
    - answer 可为空字符串(题目无参考答案时)
"""

import logging
import os
import re
from typing import NamedTuple

logger = logging.getLogger(__name__)


class Question(NamedTuple):
    """题库中的一道题:题目 + 参考答案。

    Attributes:
        question: 题目文本(已去除首尾空白)。
        answer: 参考答案文本(已去除首尾空白,无答案时为空字符串)。
    """

    question: str
    answer: str


# 正则:匹配 Q: 或 A: 开头的行(大小写不敏感,冒号前后可有空格,行首可有空格)
# 分组 1:Q/q/A/a(字段类型)
# 分组 2:标记后的行内容(可能为空)
_QA_LINE_PATTERN = re.compile(r"^\s*([QqAa])\s*:\s*(.*)$")


def parse(text: str) -> list[Question]:
    """解析题库文本,提取所有题目-答案对。

    解析规则:
    1. 逐行扫描,识别 ``Q:`` / ``A:`` 标记行(支持容错变体,见模块文档)。
    2. 遇到 ``Q:`` 标记:若当前已有题目在收集,先保存当前题目,再开始新题目收集。
    3. 遇到 ``A:`` 标记:切换到答案收集模式(仅当前已有题目时才生效)。
    4. 非标记行:追加到当前正在收集的字段(题目或答案),保留原始换行。
    5. 文件结束时保存最后一题。

    Args:
        text: 题库文件文本内容(通常为 UTF-8 编码读取的字符串)。

    Returns:
        题目-答案对列表。空文本或无有效标记时返回空列表。
        每项的 question 保证非空,answer 可为空字符串。
    """
    if not text or not text.strip():
        return []

    questions: list[Question] = []
    # 当前正在收集的字段:None(未开始)/ "Q"(题目)/ "A"(答案)
    current_field: str | None = None
    current_q_lines: list[str] = []  # 当前题目的文本行
    current_a_lines: list[str] = []  # 当前答案的文本行
    has_q: bool = False  # 当前是否已有题目在收集(用于判断 A 标记是否生效)

    def _flush() -> None:
        """保存当前正在收集的题目到 questions 列表。"""
        nonlocal has_q
        if has_q:
            q_text = "\n".join(current_q_lines).strip()
            a_text = "\n".join(current_a_lines).strip()
            # 题目非空才入库(避免空题目污染结果)
            if q_text:
                questions.append(Question(question=q_text, answer=a_text))
        current_q_lines.clear()
        current_a_lines.clear()
        has_q = False

    for line in text.splitlines():
        match = _QA_LINE_PATTERN.match(line)
        if match:
            field = match.group(1).upper()  # "Q" 或 "A"
            content = match.group(2)  # 标记后的行内容
            if field == "Q":
                # 遇到新题目标记:先保存上一题(若有)
                if has_q:
                    _flush()
                current_field = "Q"
                has_q = True
                current_q_lines.append(content)
            else:  # "A"
                # 答案标记:仅当已有题目时才生效(避免孤立的 A 污染结果)
                if has_q:
                    current_field = "A"
                    current_a_lines.append(content)
                # 无题目的孤立 A:忽略
        else:
            # 非标记行:追加到当前字段(保留原始内容,含空行)
            if current_field == "Q":
                current_q_lines.append(line)
            elif current_field == "A":
                current_a_lines.append(line)
            # current_field 为 None 时(文件开头的空行/注释):忽略

    # 文件结束:保存最后一题
    _flush()

    logger.debug("题库解析完成:共解析 %d 道题", len(questions))
    return questions


def parse_file(file_path: str, encoding: str = "utf-8") -> list[Question]:
    """读取题库文件并解析为题目-答案对列表。

    Args:
        file_path: 题库文件绝对路径(支持 .txt / .md)。
        encoding: 文件编码,默认 UTF-8。

    Returns:
        题目-答案对列表。

    Raises:
        FileNotFoundError: 文件不存在。
        OSError: 文件读取失败。
    """
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"题库文件不存在: {file_path}")

    with open(file_path, "r", encoding=encoding) as f:
        text = f.read()

    return parse(text)


def questions_to_chunks(questions: list[Question], doc_id: str) -> list[dict]:
    """将题目列表转换为 RAG 管线所需的 chunk 结构。

    每道题作为一个独立 chunk,chunk 结构对齐 vectorstore/sparse_retriever/document_service
    的输入约定:
    - ``text``: chunk 文本(用于向量化与 BM25 索引),格式为 ``Q: {question}\\nA: {answer}``
    - ``question``: 题目原文(存入 Milvus metadata 与 chunks 表,便于结构化展示)
    - ``answer``: 答案原文(同上)
    - ``chunk_id``: 由调用方(document_service)补充,格式 ``{doc_id}_{index}``
    - ``chunk_index``: 题目序号(从 0 开始)
    - ``page``: 固定为 None(题库无页码概念)
    - ``doc_id``: 文档唯一标识(由调用方补充)

    Args:
        questions: 题目-答案对列表。
        doc_id: 所属文档唯一标识(仅用于日志,不写入 chunk)。

    Returns:
        chunk 字典列表,每项含 text/question/answer/chunk_index/page。
    """
    chunks: list[dict] = []
    for index, q in enumerate(questions):
        # chunk_text 格式:Q: {题目}\nA: {答案}(答案为空时只保留题目行)
        if q.answer:
            text = f"Q: {q.question}\nA: {q.answer}"
        else:
            text = f"Q: {q.question}"

        chunks.append(
            {
                "text": text,
                "question": q.question,
                "answer": q.answer,
                "chunk_index": index,
                "page": None,
            }
        )

    logger.debug(
        "题目转 chunk 完成:doc_id=%s, 题目数=%d", doc_id, len(chunks)
    )
    return chunks
