"""SSE 事件格式化工具。

前端(web/src/services/sse.ts)按 \\n\\n 分割事件块,每块解析 event: 与 data: 行。
本模块统一生成符合该格式的字符串。

事件类型约定(AGENTS.md 4.8 节):
    - delta:  增量文本片段 {"content": "string"}
    - source: 引用来源 {"sources": [{"doc": "...", "page": 0, "text": "...", "score": 0.0}]}
    - done:   流式结束 {"conversation_id": "...", "message_id": "..."}
    - error:  错误 {"message": "string"}
    - tool_use: 工具使用事件
"""

import json


def sse_event(event: str, data: dict) -> str:
    """生成一个 SSE 事件块。

    格式:
        event: <event>
        data: <json>

    末尾以空行(\\n\\n)分隔,前端据此切分事件块。
    """
    # ensure_ascii=False 保留中文,提升可读性与流式体验
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def sse_delta(content: str) -> str:
    """增量文本片段事件(可多次发送)。"""
    return sse_event("delta", {"content": content})


def sse_source(sources: list[dict]) -> str:
    """生成引用来源事件。

    Args:
        sources: 引用来源列表,每项含 doc、page、text、score 等字段。

    Returns:
        符合 SSE 格式的 source 事件字符串。
    """
    return f"event: source\ndata: {json.dumps({'sources': sources}, ensure_ascii=False)}\n\n"


def sse_done(data: dict) -> str:
    """流结束事件。data 可含 conversation_id 与 message_id(均可选)。"""
    return sse_event("done", data)


def sse_error(message: str) -> str:
    """错误事件。"""
    return sse_event("error", {"message": message})


def sse_tool_use(
    tool_name: str,
    page_count: int = 0,
    results: list[dict] | None = None,
) -> str:
    """工具使用事件。

    - tool_name: 工具名称(如 "retrieve_questions")
    - page_count: 搜索到的网页数(非搜索工具为 0)
    - results: 搜索结果列表,每项含 title 与 url(可选,仅搜索类工具有)
    """
    data: dict = {"tool_name": tool_name, "page_count": page_count}
    if results:
        data["results"] = results
    return sse_event("tool_use", data)
