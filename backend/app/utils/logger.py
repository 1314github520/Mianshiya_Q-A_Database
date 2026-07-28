"""日志配置模块。

统一配置根 logger,将日志输出到控制台,格式包含时间、级别、模块名、消息。
默认级别 INFO(生产环境推荐),DEBUG 模式下输出 DEBUG 级别日志。

第三方库日志级别调整:
- uvicorn.access:保留 INFO(显示 HTTP 请求日志)
- sentence_transformers:设为 WARNING(避免加载模型时的进度条刷屏)
- chromadb:设为 WARNING(避免内部 DEBUG 日志干扰)
- bm25s:设为 WARNING

大段内容日志抑制:
- dashscope:会打印完整 embedding 向量(数千浮点数),降级到 WARNING
- openai / openai._base_client:会打印完整 HTTP 请求体(messages+tools),降级到 WARNING
- httpx / httpcore:会打印请求/响应详情,降级到 WARNING
- langchain:会打印链路执行细节,降级到 WARNING
业务代码自身的 DEBUG 日志只输出摘要(数量、长度),不输出完整内容。
"""

import logging
import sys

from ..config import settings

# 需要降级到 WARNING 的第三方库 logger 名称(含子 logger 会自动处理)
# 这些库的 DEBUG 日志会输出大段内容(embedding 向量、HTTP 请求体、链路详情等),
# 严重刷屏且无助于业务调试,统一降级到 WARNING
_THIRD_PARTY_LOGGERS_TO_SUPPRESS: tuple[str, ...] = (
    # 模型加载/推理相关
    "sentence_transformers",
    "chromadb",
    "bm25s",
    "transformers",
    "torchvision",
    # DashScope SDK:打印完整 embedding/LLM 响应
    "dashscope",
    # OpenAI 客户端:打印完整 HTTP 请求体(messages + tools 定义)
    "openai",
    "openai._base_client",
    "openai._client",
    # HTTP 请求库:打印请求/响应详情
    "httpx",
    "httpcore",
    "urllib3",
    "requests",
    # langchain 调试日志:链路执行细节
    "langchain",
    "langchain_core",
    "langchain_community",
    # mineru SDK 内部日志
    "mineru",
    # io 模块(可能打印文件内容)
    "asyncio",
)

# 允许输出 INFO 级别日志的第三方库(不降级)
# uvicorn.access:显示 HTTP 请求日志,如 "POST /api/chat/stream 200 OK"
_ALLOWED_INFO_LOGGERS: tuple[str, ...] = (
    "uvicorn.access",
    "uvicorn.error",
    "uvicorn",
)


def _suppress_third_party_loggers() -> None:
    """降级第三方库 logger 到 WARNING,避免大段内容日志刷屏。

    对 _THIRD_PARTY_LOGGERS_TO_SUPPRESS 中列出的 logger 显式设置 WARNING 级别。
    同时遍历当前已注册的所有 logger,对以这些前缀开头的子 logger 也统一降级
    (某些库如 openai 会在内部创建子 logger 并可能显式设置级别)。
    """
    # 1. 显式设置已知的 logger
    for name in _THIRD_PARTY_LOGGERS_TO_SUPPRESS:
        logging.getLogger(name).setLevel(logging.WARNING)

    # 2. 允许 INFO 的 logger(覆盖前面的降级,确保 uvicorn 正常)
    for name in _ALLOWED_INFO_LOGGERS:
        logging.getLogger(name).setLevel(logging.INFO)

    # 3. 遍历所有已注册的 logger,对以抑制前缀开头的子 logger 统一降级
    # 这能捕获库在运行时动态创建的子 logger(如 openai._base_client)
    manager = logging.Logger.manager
    for name in list(manager.loggerDict.keys()):
        # 检查是否以需要抑制的前缀开头
        for prefix in _THIRD_PARTY_LOGGERS_TO_SUPPRESS:
            if name == prefix or name.startswith(prefix + "."):
                logging.getLogger(name).setLevel(logging.WARNING)
                break


def setup_logging() -> None:
    """配置全局日志。

    在应用启动时调用一次即可,所有模块通过 ``logging.getLogger(__name__)``
    获取的 logger 都会继承此配置。

    配置内容:
    - 控制台输出(StreamHandler,stderr)
    - 日志格式:时间 | 级别 | 模块名 | 消息
    - 根 logger 级别:DEBUG 模式下为 DEBUG,否则 INFO
    - 第三方库级别降级,避免大段内容日志刷屏
    """
    # 根据 DEBUG 配置决定日志级别
    root_level = logging.DEBUG if settings.DEBUG else logging.INFO

    # 根 logger 配置
    root_logger = logging.getLogger()
    root_logger.setLevel(root_level)

    # 清除已有 handlers(避免重复添加,uvicorn 自带 handler 会被替换)
    root_logger.handlers.clear()

    # 控制台 handler(输出到 stderr,uvicorn 的 access log 也在 stderr)
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(root_level)

    # 日志格式
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # 降级第三方库 logger(避免大段内容日志刷屏)
    _suppress_third_party_loggers()

    # 配置完成提示
    root_logger.info(
        "日志系统初始化完成:级别=%s, DEBUG=%s",
        logging.getLevelName(root_level),
        settings.DEBUG,
    )
