"""CrossEncoder 重排序模型实例工厂。

提供 ``get_reranker`` 工厂函数,基于 ``Qwen/Qwen3-Reranker-0.6B`` 构造
``sentence_transformers.CrossEncoder`` 实例,并通过模块级单例缓存避免重复加载。
混合检索(Hybrid Retriever)返回的 Top-N 候选通过本模型精排得到最终 Top-K 结果。

模型本地缓存路径优先级:
1. ``settings.RERANKER_CACHE_DIR``(.env 显式配置,如 ``D:\\AI\\models\\reranker``)
2. ``config.RERANKER_DEFAULT_CACHE_DIR``(默认 ``backend/models/reranker``)

加载时无需联网;设备检测优先使用 CUDA(``RERANKER_DEVICE=auto`` 时自动检测),
GPU 不可用时回退到 CPU 并打印 WARNING 日志。

依赖 ``torch`` 与 ``sentence_transformers``;若未安装,导入本模块将失败,
需先执行 ``pip install torch sentence-transformers``。
"""

import logging
from typing import Optional

import torch
from sentence_transformers import CrossEncoder

from ..config import RERANKER_DEFAULT_CACHE_DIR, settings

logger = logging.getLogger(__name__)

# 模块级单例缓存:首次加载后复用,避免重复实例化带来的开销与显存占用
_reranker: Optional[CrossEncoder] = None


def _resolve_device() -> str:
    """解析重排序模型设备设置。

    ``RERANKER_DEVICE=auto`` 时自动检测 CUDA 可用性:有 GPU 返回 ``"cuda"``,
    无 GPU 回退到 ``"cpu"`` 并打印 WARNING 日志(性能较慢);显式指定
    ``cuda`` 或 ``cpu`` 时原样返回。

    Returns:
        设备字符串,``"cuda"`` 或 ``"cpu"``。
    """
    device = settings.RERANKER_DEVICE
    if device == "auto":
        if torch.cuda.is_available():
            logger.info("Reranker 使用 CUDA 加速")
            return "cuda"
        logger.warning("Reranker CUDA 不可用,回退到 CPU")
        return "cpu"
    return device  # 显式 cuda 或 cpu


def _resolve_cache_dir() -> str:
    """解析模型缓存目录。

    优先使用 ``settings.RERANKER_CACHE_DIR``(用户 .env 显式配置);
    为空时回退到 ``RERANKER_DEFAULT_CACHE_DIR``(``backend/models/reranker``)。

    Returns:
        模型缓存目录绝对路径。
    """
    return settings.RERANKER_CACHE_DIR or RERANKER_DEFAULT_CACHE_DIR


def get_reranker() -> Optional[CrossEncoder]:
    """获取 CrossEncoder 重排序模型实例(单例)。

    - ``RERANKER_ENABLED=false`` 时返回 ``None``。
    - 模型从本地缓存加载(``settings.RERANKER_CACHE_DIR`` 或默认路径),无需联网。
    - 设备检测:``RERANKER_DEVICE=auto`` 时优先 CUDA,否则 CPU + WARNING。
    - 模块级单例缓存,避免重复加载。
    - 加载采用惰性策略:仅在首次调用时触发,不在模块导入时加载,
      避免拖慢应用启动。
    - 加载失败(如模型文件缺失)时打印 ERROR 日志并抛出异常,不会静默返回 ``None``。

    Returns:
        CrossEncoder 实例,或 ``None``(重排序禁用时)。
    """
    global _reranker

    # 单例懒加载模式
    # _reranker 存在则直接返回
    if _reranker is not None:
        return _reranker

    if not settings.RERANKER_ENABLED:
        logger.info("Reranker 已禁用(RERANKER_ENABLED=false)")
        return None

    device = _resolve_device()
    cache_dir = _resolve_cache_dir()
    try:
        _reranker = CrossEncoder(
            settings.RERANKER_MODEL,
            cache_folder=cache_dir,
            device=device,
            local_files_only=True,  # 避免联网校验,消除 HF Hub 警告
        )
    except Exception as exc:
        logger.error(
            "Reranker 加载失败: model=%s, cache_dir=%s, device=%s, error=%s",
            settings.RERANKER_MODEL,
            cache_dir,
            device,
            exc,
        )
        raise

    logger.info(
        "Reranker模型 加载完成: model = %s, device = %s, cache_dir = %s",
        settings.RERANKER_MODEL,
        device,
        cache_dir,
    )
    return _reranker
