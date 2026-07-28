"""MinerU 文档加载器:将 PDF/Word 文件解析为纯文本(Markdown)。

使用 ``langchain_mineru.MinerULoader`` 将二进制文档(PDF/DOCX/DOC)转换为文本,
再交给 ``question_parser`` 解析 Q:/A: 格式题目。

两种解析模式(通过 .env 的 MINERU_MODE 配置):
- ``flash``(默认):快速模式,无需 token,支持 .pdf / .docx
- ``precision``:精确模式,需配置 MINERU_TOKEN,额外支持 .doc / .ppt / .html 等

配置项(.env):
- MINERU_MODE: 解析模式,默认 flash
- MINERU_TOKEN: precision 模式必需的 API token(flash 模式可留空)

超时机制:
- MinerULoader.load() 是同步阻塞调用,某些 PDF(扫描件/大文件/网络问题)会无限阻塞,
  导致上传接口卡死。用 ThreadPoolExecutor + future.result(timeout) 实现超时控制,
  超时后抛 DocumentParseError,触发上层降级到其他解析方式。

参考: https://pypi.org/project/langchain-mineru/
"""

import logging
import threading

from ..config import settings
from ..core.exceptions import DocumentParseError

logger = logging.getLogger(__name__)

# 支持通过 MinerULoader 解析的文件扩展名(小写,含点)
MINERU_EXTENSIONS: set[str] = {".pdf", ".docx", ".doc"}

# MinerU 解析超时时间(秒)
# PDF 解析受文件大小、扫描件 OCR、网络状况影响,2 分钟覆盖大部分正常场景;
# 超时后视为解析失败,由上层(document_service)降级到其他解析方式
_MINERU_TIMEOUT_SECONDS: int = 120


def is_mineru_supported(file_type: str) -> bool:
    """判断文件扩展名是否支持通过 MinerULoader 解析。

    Args:
        file_type: 文件扩展名(含点,如 ".pdf")。

    Returns:
        支持返回 True,否则 False。
    """
    return file_type.lower() in MINERU_EXTENSIONS


def load_text(file_path: str) -> str:
    """使用 MinerULoader 解析文档,返回纯文本内容(Markdown)。

    根据配置的 MINERU_MODE 选择解析模式:
    - flash 模式无需 token,速度优先
    - precision 模式需要 MINERU_TOKEN,支持更多格式与 OCR/公式/表格识别

    超时控制:
    - MinerULoader.load() 在独立 daemon 线程中执行,主线程等待最多 _MINERU_TIMEOUT_SECONDS 秒
    - 超时后抛 DocumentParseError(由上层捕获并降级)
    - daemon=True 保证线程不会阻止进程退出(Ctrl+C 能正常关闭服务)
    - 注意:超时后底层线程无法强制中断(Python 线程限制),会继续在后台运行直到完成或失败,
      但不影响主流程,进程退出时由 daemon 机制自动清理

    Args:
        file_path: 文档绝对路径(支持 .pdf / .docx / .doc)。

    Returns:
        文档的纯文本内容(多个 Document 的 page_content 以空行拼接)。

    Raises:
        DocumentParseError: MinerULoader 加载失败或超时时抛出。
    """
    # 延迟导入:避免 langchain_mineru 未安装时影响整个模块加载
    from langchain_mineru import MinerULoader

    mode = settings.MINERU_MODE
    logger.info("MinerU 解析开始: file=%s, mode=%s, timeout=%ds", file_path, mode, _MINERU_TIMEOUT_SECONDS)

    # 构造加载器参数
    loader_kwargs: dict = {
        "source": file_path,
        "mode": mode,
    }
    # precision 模式需要 token(flash 模式忽略 token 参数)
    if mode == "precision":
        token = settings.MINERU_TOKEN
        if not token:
            raise DocumentParseError(
                "MinerU precision 模式需要配置 MINERU_TOKEN,请在 .env 中设置或改用 flash 模式"
            )
        loader_kwargs["token"] = token

    try:
        loader = MinerULoader(**loader_kwargs)
    except Exception as e:
        raise DocumentParseError(f"MinerU 加载器初始化失败: {e}") from e

    # 用 daemon 线程执行 loader.load(),实现超时控制
    # daemon=True:线程不会阻止进程退出,Ctrl+C 可正常关闭服务
    # (ThreadPoolExecutor 的 with 语句会阻塞等待线程完成,导致 Ctrl+C 无效,故不使用)
    result_container: dict = {"docs": None, "error": None}

    def _run_loader() -> None:
        """在 daemon 线程中执行 MinerU 解析,结果写入 result_container。"""
        try:
            result_container["docs"] = loader.load()
        except Exception as e:
            result_container["error"] = e

    thread = threading.Thread(target=_run_loader, daemon=True, name="mineru-loader")
    thread.start()
    thread.join(timeout=_MINERU_TIMEOUT_SECONDS)

    if thread.is_alive():
        # 超时:MinerU 在规定时间内未完成解析(可能是大文件/扫描件/网络问题)
        # daemon 线程会在进程退出时自动清理,此处不等待
        logger.warning(
            "MinerU 解析超时(%d 秒),file=%s。底层线程仍在后台运行,主流程将降级处理。",
            _MINERU_TIMEOUT_SECONDS,
            file_path,
        )
        raise DocumentParseError(
            f"MinerU 解析超时(超过 {_MINERU_TIMEOUT_SECONDS} 秒),"
            f"可能文件过大或为扫描件。已终止等待,请尝试改用其他格式或拆分文件。"
        )

    # 线程已结束:检查是否有异常
    if result_container["error"] is not None:
        raise DocumentParseError(f"MinerU 文档解析失败: {result_container['error']}")

    docs = result_container["docs"]

    # 拼接所有 Document 的 page_content(每段之间用空行分隔,保持段落结构)
    text = "\n\n".join(d.page_content for d in docs if d.page_content)

    logger.info("MinerU 解析完成: 文本长度=%d 字符", len(text))
    if not text.strip():
        raise DocumentParseError("MinerU 解析结果为空,请检查文件内容是否为空或格式不支持")

    return text
