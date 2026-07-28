"""文档管理路由:上传、列表、删除、重新索引(对应 /api/documents)。

所有路由均为 ``async def``,内部的同步阻塞调用(``DocumentService`` 的
upload/reindex/delete/list)通过 ``asyncio.to_thread`` 调度到线程池执行,
避免阻塞事件循环导致其他请求卡死。
- upload/reindex:含 Mineru 解析(10-60秒)+ 向量化 + BM25 索引,必须异步化
- delete:含物理文件删除与向量库/BM25 索引清理(IO 操作),异步化
- list:本地 sqlite 查询(毫秒级),为保持风格一致同样异步化
"""

import asyncio

from fastapi import APIRouter, File, UploadFile, status
from fastapi.responses import Response

from ..schemas.document import (
    ChunkOut,
    DocumentOut,
    DocumentReindexResponse,
    DocumentUploadResponse,
)
from ..services.document_service import DocumentService

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_200_OK)
async def upload_document(file: UploadFile = File(...)) -> DocumentUploadResponse:
    """上传文档:校验 → 保存 → Mineru 解析 → 切块 → 向量化 → BM25 索引 → 写库。

    完整 RAG 管线在 Service 层执行,通过 ``asyncio.to_thread`` 调度到线程池,
    避免解析/向量化阻塞事件循环。文件大小/类型校验失败或解析失败时由
    Service 抛出对应业务异常(InvalidFileTypeError/FileTooLargeError/DocumentParseError)。
    """
    content = await file.read()
    result = await asyncio.to_thread(
        DocumentService.upload,
        file_content=content,
        original_name=file.filename or "unknown",
        content_type=file.content_type or "",
        size=len(content),
    )
    return DocumentUploadResponse(**result)


@router.get("/", response_model=list[DocumentOut])
async def list_documents() -> list[DocumentOut]:
    """获取文档列表(按 created_at 倒序)。"""
    docs = await asyncio.to_thread(DocumentService.list_all)
    return [DocumentOut(**d) for d in docs]


@router.get("/{doc_id}/chunks", response_model=list[ChunkOut])
async def list_chunks(doc_id: str) -> list[ChunkOut]:
    """获取文档的全部切块(按 chunk_index 升序),供前端查看文档内容。

    题库场景下每块对应一道题,返回 question/answer 结构化字段,
    前端据此渲染题目卡片。文档不存在时由 Service 抛 NotFoundException 返回 404。
    """
    chunks = await asyncio.to_thread(DocumentService.get_chunks, doc_id)
    return [ChunkOut(**c) for c in chunks]


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(doc_id: str) -> Response:
    """删除文档:删向量 → 删 BM25 → 删文件 → 删数据库记录。

    各删除步骤容错处理,避免因部分索引缺失导致整体失败。
    文档不存在时由 Service 抛 NotFoundException 返回 404。
    """
    await asyncio.to_thread(DocumentService.delete, doc_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{doc_id}/reindex", response_model=DocumentReindexResponse)
async def reindex_document(doc_id: str) -> DocumentReindexResponse:
    """重新索引文档:删旧索引 → 重新执行完整 RAG 管线。

    通过 ``asyncio.to_thread`` 调度到线程池,避免解析/向量化阻塞事件循环。
    文档不存在时由 Service 抛 NotFoundException 返回 404。
    """
    result = await asyncio.to_thread(DocumentService.reindex, doc_id)
    return DocumentReindexResponse(**result)
