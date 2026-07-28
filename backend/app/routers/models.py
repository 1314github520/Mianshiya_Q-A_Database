"""模型列表路由(对应前端 GET /api/models)。"""

from fastapi import APIRouter

from ..config import MODELS
from ..schemas.chat import ModelOut

router = APIRouter(prefix="/api", tags=["models"])


@router.get("/models", response_model=list[ModelOut])
async def list_models() -> list[dict]:
    """返回可用模型列表。"""
    return MODELS
