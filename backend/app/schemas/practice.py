"""练习评估相关 Pydantic 模型(请求/响应体)。

模块职责:
- ``PracticeStartIn``:开始练习请求体(文档 id + 抽题数量)。
- ``PracticeStartOut``:开始练习响应(会话 id + 全部题目列表)。
- ``PracticeSessionOut``:获取会话详情响应(会话元数据 + 题目列表)。
- ``PracticeSubmitIn``:提交单题答案请求(题目 id + 用户答案)。
- ``PracticeSubmitOut``:评估完成响应(分数 + 评语)。
- ``PracticeSessionResultOut``:会话最终结果(汇总分数 + 每题详情)。
"""

from pydantic import BaseModel, Field


# ===== 抽题数量上限 =====
# 一次练习最多 10 道题(前端硬限制,后端兜底校验)
MAX_PRACTICE_QUESTIONS: int = 10
MIN_PRACTICE_QUESTIONS: int = 1


class PracticeQuestionOut(BaseModel):
    """练习题目详情(响应)。

    包含题目文本、参考答案、用户答案、LLM 评分与评语。
    user_answer / score / feedback 在评估前为 None(前端据此判断是否已答)。
    """

    id: str
    session_id: str
    chunk_id: str
    question: str
    reference_answer: str
    user_answer: str | None = None
    score: int | None = None
    feedback: str | None = None
    question_index: int
    created_at: str
    completed_at: str | None = None


class PracticeStartIn(BaseModel):
    """开始练习请求体。

    字段:
    - document_id: 选定文档的 id(必须为 ready 状态且有题目)。
    - question_count: 抽题数量(1-10,默认 10)。
    - model: 用于评估的 LLM 模型 id(与对话模型一致,前端从 GET /api/models 选)。
    """

    document_id: str
    question_count: int = Field(default=10, ge=MIN_PRACTICE_QUESTIONS, le=MAX_PRACTICE_QUESTIONS)
    model: str
    thinking: bool = False


class PracticeStartOut(BaseModel):
    """开始练习响应体(返回会话元数据 + 全部题目列表,前端缓存至 store)。"""

    session_id: str
    document_id: str
    document_name: str
    total_questions: int
    questions: list[PracticeQuestionOut]


class PracticeSessionOut(BaseModel):
    """获取会话详情响应体(包含元数据 + 题目列表,用于刷新页面后恢复状态)。

    包含 ``summary`` 字段:练习未完成时为 None,完成后由
    generate_session_summary 写入整体评语(也允许为 None 表示"已完成但
    尚未生成评语",前端可按需触发)。
    """

    session_id: str
    document_id: str
    document_name: str
    total_questions: int
    created_at: str
    completed_at: str | None = None
    summary: str | None = None
    questions: list[PracticeQuestionOut]


class PracticeSubmitIn(BaseModel):
    """提交单题答案请求体。

    字段:
    - question_id: 练习题目 id(必填,标识被评估的题)。
    - user_answer: 用户提交的答案原文(可空字符串,前端会做"提交前必须作答"校验)。
    - model: 评估使用的 LLM 模型 id(前端传入,允许每题用不同模型)。
    - thinking: 是否启用深度思考(透传给 LLM)。
    """

    question_id: str
    user_answer: str = ""
    model: str
    thinking: bool = False


class PracticeSubmitOut(BaseModel):
    """评估完成响应体(单题评估结果)。"""

    question_id: str
    score: int
    feedback: str
    completed_at: str


class PracticeSessionResultOut(BaseModel):
    """会话最终结果(汇总)。

    包含会话元数据 + 每题评估结果 + 整体统计(平均分、已完成数)。
    ``summary`` 字段:None 表示"未生成",有值表示整体评语已生成并缓存。
    """

    session_id: str
    document_id: str
    document_name: str
    total_questions: int
    completed_count: int
    average_score: float | None = None
    created_at: str
    completed_at: str | None = None
    summary: str | None = None
    questions: list[PracticeQuestionOut]


class PracticeSessionListItem(BaseModel):
    """练习会话列表项(历史记录用,不包含题目明细,只含汇总统计)。

    用于文档管理/练习页展示某文档的历史练习,点击可加载详情。
    ``has_summary`` 标记是否已生成整体评语(避免前端重复触发总结接口)。
    """

    session_id: str
    document_id: str
    document_name: str
    total_questions: int
    completed_count: int
    average_score: float | None = None
    created_at: str
    completed_at: str | None = None
    has_summary: bool = False


class PracticeSessionListOut(BaseModel):
    """练习会话列表响应(按文档 id 过滤历史记录)。"""

    document_id: str
    sessions: list[PracticeSessionListItem]


class PracticeSummaryOut(BaseModel):
    """生成整体评语的响应。

    cached=True 表示服务端已有缓存(直接返回),cached=False 表示本次
    新生成(写入数据库)。前端据此决定是否显示"新生成"提示。
    """

    session_id: str
    summary: str
    cached: bool = False


class PracticeSummaryIn(BaseModel):
    """生成整体评语请求体(只需要 model 与 thinking 即可,会话 id 走路径)。"""

    model: str
    thinking: bool = False


class PracticeDiscardOut(BaseModel):
    """作废练习响应(删除会话及题目)。

    discarded=False 时表示该 session 不存在(可能已被清理或从未创建)。
    """

    session_id: str
    discarded: bool
