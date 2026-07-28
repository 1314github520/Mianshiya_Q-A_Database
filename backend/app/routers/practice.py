"""练习评估路由(随机抽题 + LLM 评估打分)。

端点列表:
- POST /api/practice/start         开始一次练习(从指定文档随机抽题)
- GET  /api/practice/{session_id}  获取会话详情(元数据 + 题目列表)
- POST /api/practice/{session_id}/submit 提交单题答案并触发评估
- GET  /api/practice/{session_id}/result 获取会话最终结果(含平均分)

设计:
- 评估调用 LLM 是同步阻塞操作,通过 ``asyncio.to_thread`` 调度到线程池,
  避免阻塞 FastAPI 事件循环。
- 端点全部使用 ``PracticeXxxOut/In`` schema 校验,自动返回 422。
- 业务异常走 ``AppException`` + 全局异常处理,自动返回结构化错误响应。
"""

import asyncio
import logging

from fastapi import APIRouter, Body, Path, Query

from ..schemas import practice as schema
from ..services import practice_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/practice", tags=["practice"])


@router.post("/start", response_model=schema.PracticeStartOut)
async def start_practice(payload: schema.PracticeStartIn = Body(...)):
    """开始一次练习:从指定文档随机抽取题目,创建会话并返回全部题目。

    字段:
    - document_id: 文档 id(必须 ready 状态)
    - question_count: 抽题数量(1-10,默认 10)
    - model: 用于后续评估的 LLM 模型 id
    - thinking: 是否启用深度思考(透传给 LLM)
    """
    return practice_service.start_practice(
        document_id=payload.document_id,
        question_count=payload.question_count,
    )


@router.get(
    "/sessions",
    response_model=schema.PracticeSessionListOut,
)
async def list_sessions(
    document_id: str = Query(..., description="文档 id,按文档过滤历史会话"),
):
    """列出指定文档的历史练习会话(每项含汇总统计)。

    必须放在 ``/{session_id}`` 之前注册,避免 FastAPI 把字面量
    "sessions" 当作 session_id 路径参数。
    """
    return practice_service.list_sessions_by_doc(document_id)


@router.post(
    "/{session_id}/submit",
    response_model=schema.PracticeSubmitOut,
)
async def submit_answer(
    payload: schema.PracticeSubmitIn = Body(...),
    session_id: str = Path(..., description="练习会话 id"),
):
    """提交单题答案并触发 LLM 评估。

    请求体(PracticeSubmitIn)字段:
    - question_id: 题目 id
    - user_answer: 用户答案(可空字符串)
    - model: 评估用的 LLM 模型 id
    - thinking: 是否启用深度思考
    """
    # 评估是阻塞 LLM 调用,丢到线程池执行
    return await asyncio.to_thread(
        practice_service.evaluate_answer,
        question_id=payload.question_id,
        user_answer=payload.user_answer,
        model_id=payload.model,
        thinking=payload.thinking,
    )


@router.get("/{session_id}", response_model=schema.PracticeSessionOut)
async def get_session(session_id: str = Path(..., description="练习会话 id")):
    """获取练习会话详情(元数据 + 全部题目,用于刷新页面后恢复状态)。"""
    return practice_service.get_session(session_id)


@router.delete(
    "/{session_id}",
    response_model=schema.PracticeDiscardOut,
)
async def discard_session_endpoint(
    session_id: str = Path(..., description="练习会话 id"),
):
    """作废一次练习:删除会话及全部题目记录。

    适用场景:用户在前端主动放弃未完成的练习(点击"重新开始"/"返回文档"等)。
    不强制校验 stage,由前端按当前 stage 决定是否调用,避免误删已完成成绩。
    """
    return practice_service.discard_session(session_id)


@router.get(
    "/{session_id}/result",
    response_model=schema.PracticeSessionResultOut,
)
async def get_session_result(
    session_id: str = Path(..., description="练习会话 id"),
):
    """获取会话最终结果(含平均分与每题评分详情)。"""
    return practice_service.get_session_result(session_id)


@router.post(
    "/{session_id}/summary",
    response_model=schema.PracticeSummaryOut,
)
async def generate_session_summary(
    payload: schema.PracticeSummaryIn = Body(...),
    session_id: str = Path(..., description="练习会话 id"),
):
    """生成/获取练习会话的整体评语(由 LLM 基于所有题汇总得到)。

    适用场景:用户答完最后一道题后由前端自动触发,用于 SessionSummary 展示。
    - 命中缓存(summary 字段已有值)时直接返回 cached=True,不消耗 LLM 配额。
    - 全新生成时写回数据库,下次再调则命中 cached 分支。
    LLM 调用是阻塞操作,经 asyncio.to_thread 调度到线程池。
    """
    return await asyncio.to_thread(
        practice_service.generate_session_summary,
        session_id=session_id,
        model_id=payload.model,
        thinking=payload.thinking,
    )
