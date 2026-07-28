"""文档相关 Pydantic 模型(请求/响应体)。

- ``DocumentOut``:对外文档响应,``size`` 字段对应 ORM ``Document.file_size``。
"""

from pydantic import BaseModel, ConfigDict, Field


class DocumentOut(BaseModel):
    """文档详情响应。

    ``size`` 对外字段映射自 ORM ``Document.file_size``,
    通过 ``validation_alias`` 在 ``from_attributes`` 模式下读取该属性。
    """

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    filename: str
    original_name: str
    size: int = Field(validation_alias="file_size")
    file_type: str
    status: str
    chunk_count: int
    created_at: str
    updated_at: str


class DocumentUploadResponse(BaseModel):
    """文档上传响应。"""

    id: str
    filename: str
    size: int
    status: str
    chunk_count: int
    created_at: str


class DocumentReindexResponse(BaseModel):
    """文档重建索引响应。"""

    id: str
    status: str


class ChunkOut(BaseModel):
    """文档切块详情(供文档内容查看接口返回)。

    题库场景下每块对应一道题,question/answer 为结构化字段,
    content 为原始切块文本(格式为 ``Q: {question}\nA: {answer}``)。
    """

    id: str
    document_id: str
    content: str
    question: str
    answer: str
    # 页码可空:纯文本文件无页码概念,question_parser 不写入 page
    page: int | None = None
    chunk_index: int
    created_at: str
