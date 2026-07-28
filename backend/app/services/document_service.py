"""题库文档管理服务(真实 RAG 管线实现)。

本服务负责题库文件的上传、列表、删除、重新索引等业务逻辑。
upload/reindex 会执行完整 RAG 管线:question_parser 解析 Q:/A: 格式 →
 每道题一个 chunk → 向量化(Milvus) → BM25 索引 → 写 chunks 表;
delete 会清理向量、BM25、物理文件与数据库记录。

设计说明:
- ``upload`` 接收 ``bytes`` 而非 ``UploadFile``,避免 Service 层耦合 FastAPI,
  由 Router 层负责从 ``UploadFile`` 读取字节后传入。
- 文件大小校验、扩展名校验遵循 AGENTS.md 9.2 节安全规范。
- RAG 组件(VectorStore / SparseRetriever)通过 ``rag.container`` 全局容器获取,
  由 main.py lifespan 初始化。
- 管线任一步骤失败时更新 documents.status=failed 并抛出业务异常
  (AppException 直接抛出,其他异常包装为 RAGError)。
- 题库场景:一个文件可包含多道题(Q:/A: 格式),每道题作为一个独立 chunk 入库,
  chunk 携带 question/answer 结构化字段,便于检索后直接引用。
"""

import os
import uuid
from datetime import datetime, timezone

from .. import config, database
from ..config import settings
from ..core.exceptions import (
    AppException,
    DocumentParseError,
    FileTooLargeError,
    InvalidFileTypeError,
    NotFoundException,
    RAGError,
)
from ..rag import question_parser
from ..rag.container import get_sparse_retriever, get_vector_store
from ..rag import mineru_loader


def _now_iso() -> str:
    """当前 UTC 时间 ISO 8601 字符串。"""
    return datetime.now(timezone.utc).isoformat()


class DocumentService:
    """文档管理服务:上传、列表、删除、重新索引(接入真实 RAG 管线)。

    所有方法均为静态方法,数据访问委托给 ``database`` 模块,
    文件存储路径基于 ``settings.UPLOAD_DIR`` 解析(相对路径基于 backend 目录)。
    RAG 组件实例从 ``rag.container`` 获取(由 main.py lifespan 初始化)。
    """

    @staticmethod
    def upload(
        file_content: bytes, original_name: str, content_type: str, size: int
    ) -> dict:
        """上传文档:校验 → 保存 → 写元数据(processing) → 解析 → 切块 → 向量化 → BM25 索引 → 写 chunks 表 → 更新(ready)。

        任一步骤失败时更新 status=failed 并抛出对应业务异常。

        Args:
            file_content: 文件二进制内容(由 Router 从 UploadFile 读取后传入)。
            original_name: 原始文件名(用于扩展名校验与展示)。
            content_type: MIME 类型(预留,当前未使用)。
            size: 文件大小(字节)。

        Returns:
            文档字典,字段对齐 ``DocumentOut``:
            id、filename、original_name、size、file_type、status、
            chunk_count、created_at、updated_at。

        Raises:
            InvalidFileTypeError: 扩展名不在白名单时抛出。
            FileTooLargeError: 文件大小超限时抛出。
            DocumentParseError: Mineru 解析失败时抛出。
            RAGError: 管线其他环节失败时抛出。
        """
        # 1. 校验扩展名(含点,小写)
        ext = os.path.splitext(original_name)[1].lower()
        if ext not in settings.ALLOWED_EXTENSIONS:
            raise InvalidFileTypeError(ext)

        # 2. 校验文件大小
        limit = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        if size > limit:
            raise FileTooLargeError(size, limit)

        # 3. 生成 UUID 文件名(避免路径遍历与命名冲突)
        filename = f"{uuid.uuid4().hex}{ext}"

        # 4. 解析上传目录为绝对路径(相对路径基于 backend 目录)
        upload_dir = settings.UPLOAD_DIR
        if not os.path.isabs(upload_dir):
            upload_dir = os.path.join(config.BASE_DIR, upload_dir)
        upload_dir = os.path.abspath(upload_dir)
        os.makedirs(upload_dir, exist_ok=True)

        # 5. 保存文件
        file_path = os.path.join(upload_dir, filename)
        with open(file_path, "wb") as f:
            f.write(file_content)

        # 6. 写入元数据(status="processing", chunk_count=0)
        now = _now_iso()
        doc_id = uuid.uuid4().hex
        doc_record = {
            "id": doc_id,
            "filename": filename,
            "original_name": original_name,
            "file_path": file_path,
            "file_size": size,
            "file_type": ext,
            "status": "processing",
            "chunk_count": 0,
            "created_at": now,
            "updated_at": now,
        }
        database.add_document(doc_record)

        # 7. 执行 RAG 管线(失败时更新 status=failed 并抛出业务异常)
        try:
            DocumentService._process_document(doc_id, file_path, ext)
        except Exception as e:
            # 管线失败:更新 status=failed,抛出业务异常
            # (AppException 直接抛,其他异常包装为 RAGError)
            database.update_document_status(doc_id, "failed")
            if isinstance(e, AppException):
                raise
            raise RAGError(f"文档处理失败: {e}") from e

        # 8. 返回 DocumentOut 结构(注意:ORM 用 file_size,输出用 size)
        doc = database.get_document(doc_id)
        return {
            "id": doc["id"],
            "filename": doc["filename"],
            "original_name": doc["original_name"],
            "size": doc["file_size"],
            "file_type": doc["file_type"],
            "status": doc["status"],
            "chunk_count": doc["chunk_count"],
            "created_at": doc["created_at"],
            "updated_at": doc["updated_at"],
        }

    @staticmethod
    def _process_document(doc_id: str, file_path: str, file_type: str) -> None:
        """执行完整 RAG 处理管线:解析 Q:/A: → 每题一个 chunk → 向量化 → BM25 索引 → 写 chunks 表 → 更新 status=ready。

        题库场景:使用 question_parser 解析 Q:/A: 格式文件,一个文件可含多道题,
        每道题作为一个独立 chunk 入库(不再使用 RecursiveCharacterTextSplitter 切分)。

        文件类型分流:
        - 纯文本(.txt/.md):直接用 question_parser.parse_file 读取并解析
        - 二进制文档(.pdf/.docx/.doc):先用 MinerULoader 提取文本,再用 question_parser.parse 解析

        Args:
            doc_id: 文档唯一标识。
            file_path: 文档绝对路径。
            file_type: 文档扩展名(含点,小写)。

        Raises:
            DocumentParseError: 题库解析失败(文件无法读取或解析出 0 道题)时抛出。
            RAGError: 向量化或索引构建失败时抛出(由调用方捕获并更新状态)。
        """
        # 1. 解析题库文件,提取题目-答案对列表
        #    纯文本直接解析;PDF/Word 先经 MinerULoader 提取文本再解析
        try:
            if mineru_loader.is_mineru_supported(file_type):
                # PDF/Word:MinerULoader 提取文本 → question_parser 解析 Q:/A:
                text = mineru_loader.load_text(file_path)
                questions = question_parser.parse(text)
            else:
                # 纯文本(.txt/.md):直接读取并解析
                questions = question_parser.parse_file(file_path)
        except FileNotFoundError as e:
            raise DocumentParseError(f"题库文件不存在: {e}") from e
        except OSError as e:
            raise DocumentParseError(f"题库文件读取失败: {e}") from e

        # 2. 解析出 0 道题:视为格式错误,抛出异常
        if not questions:
            raise DocumentParseError(
                "题库文件解析失败:未识别到任何 Q:/A: 格式的题目,"
                "请检查文件内容格式(每道题以 'Q: 题目' 开头,'A: 答案' 跟随);"
                "PDF/Word 文件需确保内容包含 Q:/A: 格式文本"
            )

        # 3. 题目列表转 chunk 结构(每道题一个 chunk,含 question/answer 字段)
        chunks = question_parser.questions_to_chunks(questions, doc_id)

        # 4. 为每个 chunk 生成 chunk_id(供 Milvus 与 BM25 使用)
        for i, chunk in enumerate(chunks):
            chunk["chunk_id"] = f"{doc_id}_{i}"

        # 5. 获取文档原始名称(存入 Milvus metadata 作为 doc_name fallback)
        doc = database.get_document(doc_id)
        doc_name = doc["original_name"] if doc else ""

        # 6. 写入 Milvus(稠密索引,携带 question/answer/doc_name)
        vs = get_vector_store()
        vs.add_chunks(doc_id, chunks, doc_name=doc_name)

        # 7. 写入 BM25(稀疏索引,corpus 保留 question/answer)
        sr = get_sparse_retriever()
        sr.add_chunks(doc_id, chunks)
        # sr.save()

        # 8. 写入 chunks 表(关系数据库,含 question/answer 字段,用于展示与 fallback)
        database.add_chunks(doc_id, chunks)

        # 9. 更新 documents 表(status=ready, chunk_count=题目数)
        database.update_document_status(doc_id, "ready", chunk_count=len(chunks))

    @staticmethod
    def list_all() -> list[dict]:
        """获取文档列表(按 created_at 倒序)。

        Returns:
            文档字典列表,每项字段对齐 ``DocumentOut``:
            id、filename、original_name、size、file_type、status、
            chunk_count、created_at、updated_at。
        """
        docs = database.list_documents()
        result: list[dict] = []
        for d in docs:
            result.append(
                {
                    "id": d["id"],
                    "filename": d["filename"],
                    "original_name": d["original_name"],
                    "size": d["file_size"],
                    "file_type": d["file_type"],
                    "status": d["status"],
                    "chunk_count": d["chunk_count"],
                    "created_at": d["created_at"],
                    "updated_at": d["updated_at"],
                }
            )
        return result

    @staticmethod
    def get_chunks(doc_id: str) -> list[dict]:
        """获取文档的全部切块(按 chunk_index 升序),供前端查看文档内容。

        题库场景下每块对应一道题,返回 question/answer 结构化字段。

        Args:
            doc_id: 文档唯一标识。

        Returns:
            切块字典列表。

        Raises:
            NotFoundException: 文档不存在时抛出。
        """
        doc = database.get_document(doc_id)
        if doc is None:
            raise NotFoundException("文档", doc_id)
        return database.list_chunks_by_doc(doc_id)

    @staticmethod
    def delete(doc_id: str) -> None:
        """删除文档:删向量 → 删 BM25 → 删文件 → 删数据库记录。

        各删除步骤均容错处理(向量库/BM25 可能无该文档记录,文件可能已不存在),
        避免因部分索引缺失导致整体删除失败。

        Args:
            doc_id: 文档唯一标识。

        Raises:
            NotFoundException: 文档不存在时抛出。
        """
        doc = database.get_document(doc_id)
        if doc is None:
            raise NotFoundException("文档", doc_id)

        # 1. 删 Milvus 向量(容错:可能无该文档记录)
        try:
            get_vector_store().delete_by_doc(doc_id)
        except Exception:
            pass

        # 2. 删 BM25 token(容错 + 持久化)
        try:
            get_sparse_retriever().delete_by_doc(doc_id)
            # get_sparse_retriever().save()
        except Exception:
            pass

        # 3. 删物理文件(容错:文件可能已不存在)
        file_path = doc.get("file_path")
        if file_path:
            try:
                os.remove(file_path)
            except FileNotFoundError:
                pass

        # 4. 删数据库记录(chunks 表通过外键级联删除)
        database.delete_document(doc_id)

    @staticmethod
    def reindex(doc_id: str) -> dict:
        """重新索引文档:删旧索引 → 重新执行完整管线。

        Args:
            doc_id: 文档唯一标识。

        Returns:
            字典,字段对齐 ``DocumentReindexResponse``:id、status。

        Raises:
            NotFoundException: 文档不存在时抛出。
            RAGError: 重新索引管线失败时抛出。
        """
        doc = database.get_document(doc_id)
        if doc is None:
            raise NotFoundException("文档", doc_id)

        # 1. 删旧索引(向量库/BM25 容错,索引可能不存在)
        try:
            get_vector_store().delete_by_doc(doc_id)
        except Exception:
            pass
        try:
            get_sparse_retriever().delete_by_doc(doc_id)
            get_sparse_retriever().save()
        except Exception:
            pass
        database.delete_chunks_by_doc(doc_id)

        # 2. 更新状态为 processing
        database.update_document_status(doc_id, "processing")

        # 3. 重新执行管线(失败时更新 status=failed 并抛出业务异常)
        try:
            DocumentService._process_document(doc_id, doc["file_path"], doc["file_type"])
        except Exception as e:
            database.update_document_status(doc_id, "failed")
            if isinstance(e, AppException):
                raise
            raise RAGError(f"重新索引失败: {e}") from e

        return {"id": doc_id, "status": "ready"}
