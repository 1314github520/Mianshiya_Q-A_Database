"""向量存储与稠密检索模块:封装 Milvus(MilvusClient 高层 API)。

提供 ``VectorStore`` 类,负责题库切块(每道题一个 chunk)的向量写入、按 doc_id 删除、稠密检索。
- 连接地址从 ``settings.MILVUS_HOST`` / ``MILVUS_PORT`` 读取(默认 127.0.0.1:19530)。
- Embedding 函数复用 ``core.embedding.get_embedding()`` 返回的 DashScopeEmbeddings 单例。
- collection 名由 ``settings.MILVUS_COLLECTION`` 指定(默认 kb_chunks)。
- 距离度量 L2,score = 1 - distance 并 clamp 到 [0, 1],与 Milvus 实现行为对齐,
  保证上层 hybrid_retriever / chain 无需任何改动。

Schema 字段:
- chunk_id (VARCHAR, primary key, max_length=128)
- vector  (FLOAT_VECTOR, dim=MILVUS_VECTOR_DIM, 默认 1024)
- chunk_text / doc_id / page / chunk_index / doc_name / question / answer
"""

import logging
import threading
import time

from pymilvus import DataType, MilvusClient

from .. import config
from ..config import settings
from ..core.embedding import get_embedding

logger = logging.getLogger(__name__)

# Milvus 重启后内部组件(RootCoord/QueryCoord)初始化需 10-30 秒,
# 期间 has_collection / load_collection 会阻塞且不尊重客户端 timeout 参数。
# 用 daemon 线程 + 硬超时 + 重试退避等待服务就绪。
_MAX_RETRIES: int = 6              # 最多重试 6 次
_RETRY_BASE_DELAY: float = 1.0     # 首次重试间隔,逐次递增
_RPC_TIMEOUT_SECONDS: float = 15.0  # 单次 RPC 硬超时(daemon 线程等待上限)


class VectorStore:
    """向量存储与稠密检索:封装 Milvus MilvusClient。

    对外接口与 Milvus 实现完全一致(add_chunks / delete_by_doc / search),
    上层 hybrid_retriever / document_service / chain 无需改动。
    """

    def __init__(self) -> None:
        """初始化 Milvus 客户端与 kb_chunks collection。

        - 连接地址:``http://{MILVUS_HOST}:{MILVUS_PORT}``。
        - 启动前主动 TCP 探测 3 秒超时,避免 Milvus 不可达时 MilvusClient 无限阻塞。
        - 认证:MILVUS_USER 为空时按无认证连接(本地 standalone 默认无认证)。
        - collection 不存在时自动创建(schema + AUTOINDEX);已存在则直接 load。
        """
        host = settings.MILVUS_HOST
        port = settings.MILVUS_PORT
        uri = f"http://{host}:{port}"

        # 启动前 TCP 探测:MilvusClient 默认无超时,服务不可达时会无限阻塞,
        # 此处用 socket 短超时连接,失败时抛明确错误,便于排查
        import socket
        try:
            sock = socket.create_connection((host, port), timeout=3)
            sock.close()
        except (socket.timeout, OSError) as exc:
            raise RuntimeError(
                f"Milvus 不可达:{host}:{port} TCP 连接失败(3 秒超时)。"
                f"请确认 Milvus 服务已启动且端口监听正常。\n"
                f"诊断命令:\n"
                f"  netstat -ano | findstr {port}\n"
                f"  curl http://{host}:{port}/v1/vector/collections/list\n"
                f"  docker logs milvus-standalone --tail 50"
            ) from exc

        logger.info("正在连接 Milvus:%s", uri)
        # 认证可选:本地 standalone 默认无认证,MILVUS_USER 非空时才传 user/password
        # MilvusClient 的 timeout 参数控制 RPC 超时,避免 has_collection/load_collection 无限等待
        if settings.MILVUS_USER:
            self._client = MilvusClient(
                uri=uri,
                user=settings.MILVUS_USER,
                password=settings.MILVUS_PASSWORD,
                db_name=settings.MILVUS_DB,
                timeout=10,
            )
        else:
            self._client = MilvusClient(
                uri=uri,
                db_name=settings.MILVUS_DB,
                timeout=10,
            )
        logger.info("Milvus 连接成功,检查 collection...")

        self._collection_name: str = settings.MILVUS_COLLECTION
        # 向量维度按 EMBEDDING_PROVIDER 动态选择(dashscope→MILVUS_VECTOR_DIM,ollama→OLLAMA_EMBEDDING_DIM)
        self._dim: int = config.get_embedding_dim()
        self._metric_type: str = settings.MILVUS_METRIC_TYPE

        # 确保 collection 存在并加载到内存(首次创建会自动 load)
        self._ensure_collection()

        logger.debug(
            "VectorStore 初始化完成:host=%s:%s, collection=%s, dim=%d, metric=%s",
            host,
            port,
            self._collection_name,
            self._dim,
            self._metric_type,
        )

    def _ensure_collection(self) -> None:
        """确保 collection 存在并已加载到内存。

        - 不存在:按 schema 创建 collection(主键 chunk_id,向量字段 + 6 个标量字段),
          并在 vector 字段上创建 AUTOINDEX(L2 度量)。
        - 已存在:调用 load_collection 加载到内存,供后续 search 使用。

        Milvus 重启后 RootCoord/QueryCoord 初始化需 10-30 秒,期间 has_collection
        会阻塞或超时。本方法用重试 + 退避策略等待服务就绪,避免启动卡死。
        """
        has_collection = self._call_with_retry(
            self._client.has_collection,
            self._collection_name,
            operation_name="has_collection",
        )

        if not has_collection:
            # 1. 定义 schema(显式声明所有字段,关闭 dynamic_field 避免脏数据)
            schema = self._client.create_schema(
                auto_id=False,
                enable_dynamic_field=False,
            )
            # 主键:chunk_id(题库切块唯一标识,格式 {doc_id}_{i})
            schema.add_field(
                field_name="chunk_id",
                datatype=DataType.VARCHAR,
                is_primary=True,
                max_length=128,
            )
            # 向量字段:DashScope text-embedding-v3 默认 1024 维
            schema.add_field(
                field_name="vector",
                datatype=DataType.FLOAT_VECTOR,
                dim=self._dim,
            )
            # 原文文本(格式 Q: {question}\nA: {answer})
            schema.add_field(
                field_name="chunk_text",
                datatype=DataType.VARCHAR,
                max_length=65535,
            )
            # 文档唯一标识(用于按 doc_id 批量删除)
            schema.add_field(
                field_name="doc_id",
                datatype=DataType.VARCHAR,
                max_length=128,
            )
            # 页码(题库场景固定 -1 占位,检索时还原为 None)
            schema.add_field(field_name="page", datatype=DataType.INT64)
            # 题目序号(从 0 开始)
            schema.add_field(field_name="chunk_index", datatype=DataType.INT64)
            # 文档原始名称(检索结果回显来源)
            schema.add_field(
                field_name="doc_name",
                datatype=DataType.VARCHAR,
                max_length=512,
            )
            # 题目原文(结构化字段,供 RAG 上下文格式化使用)
            schema.add_field(
                field_name="question",
                datatype=DataType.VARCHAR,
                max_length=65535,
            )
            # 参考答案(结构化字段)
            schema.add_field(
                field_name="answer",
                datatype=DataType.VARCHAR,
                max_length=65535,
            )

            # 2. 索引参数:AUTOINDEX 自动选择索引类型,metric_type 与配置一致
            index_params = self._client.prepare_index_params()
            index_params.add_index(
                field_name="vector",
                index_type="AUTOINDEX",
                metric_type=self._metric_type,
            )

            # 3. 创建 collection(create_collection 会自动 load)
            self._client.create_collection(
                collection_name=self._collection_name,
                schema=schema,
                index_params=index_params,
            )
            logger.info(
                "Milvus collection 已创建:%s, dim=%d, metric=%s",
                self._collection_name,
                self._dim,
                self._metric_type,
            )
        else:
            # collection 已存在:确保已加载到内存(search 前置条件)
            # Milvus 重启后 collection 需重新加载到 QueryNode 内存,可能耗时
            logger.info("Milvus collection 已存在,开始加载到内存:%s", self._collection_name)
            self._call_with_retry(
                self._client.load_collection,
                self._collection_name,
                operation_name="load_collection",
            )
            logger.info("Milvus collection 已加载:%s", self._collection_name)

    @staticmethod
    def _call_with_retry(func, *args, operation_name: str, **kwargs):
        """带硬超时 + 重试退避的 Milvus RPC 调用封装。

        Milvus 重启后内部组件(RootCoord/QueryCoord)初始化需 10-30 秒,
        期间 RPC 可能:
        1. 抛超时异常 → 捕获后重试
        2. 无限阻塞不抛异常(Milvus gRPC 不尊重客户端 timeout)→ 用 daemon 线程硬超时

        本方法每次尝试都用 daemon 线程执行 RPC,硬超时 _RPC_TIMEOUT_SECONDS 秒,
        超时或异常后按递增间隔重试,最多 _MAX_RETRIES 次。

        Args:
            func: MilvusClient 方法(如 has_collection / load_collection)。
            *args: 位置参数,透传给 func。
            operation_name: 操作名(用于日志标识)。
            **kwargs: 关键字参数,透传给 func。

        Returns:
            func 的返回值。

        Raises:
            最后一次重试仍失败时,抛出 TimeoutError 或原始异常。
        """
        last_exc: Exception | None = None

        for attempt in range(1, _MAX_RETRIES + 1):
            logger.debug(
                "[Milvus %s] 第 %d/%d 次尝试(超时 %.0fs)",
                operation_name, attempt, _MAX_RETRIES, _RPC_TIMEOUT_SECONDS,
            )

            # 用 daemon 线程执行 RPC,实现硬超时
            # daemon=True:超时后放弃等待,线程在后台继续运行,进程退出时自动清理
            # 不阻塞 Ctrl+C(MilvusClient 的 timeout 参数不可靠,gRPC 可能忽略它)
            result_container: dict = {"result": None, "error": None}

            def _run_rpc() -> None:
                """在 daemon 线程中执行 Milvus RPC。"""
                try:
                    result_container["result"] = func(*args, **kwargs)
                except Exception as e:
                    result_container["error"] = e

            thread = threading.Thread(
                target=_run_rpc, daemon=True, name=f"milvus-{operation_name}"
            )
            thread.start()
            thread.join(timeout=_RPC_TIMEOUT_SECONDS)

            if thread.is_alive():
                # 硬超时:RPC 在 _RPC_TIMEOUT_SECONDS 秒内未完成
                last_exc = TimeoutError(
                    f"Milvus {operation_name} 硬超时({_RPC_TIMEOUT_SECONDS}s),"
                    f"可能 Milvus 仍在初始化或负载过高"
                )
                if attempt < _MAX_RETRIES:
                    delay = _RETRY_BASE_DELAY * attempt
                    logger.warning(
                        "[Milvus %s] 第 %d 次硬超时(%.0fs),%d 秒后重试",
                        operation_name, attempt, _RPC_TIMEOUT_SECONDS, int(delay),
                    )
                    time.sleep(delay)
                    continue
                else:
                    logger.error(
                        "[Milvus %s] 第 %d 次硬超时,已达最大重试次数",
                        operation_name, attempt,
                    )
                    break

            # 线程已结束:检查是否有异常
            if result_container["error"] is not None:
                last_exc = result_container["error"]
                if attempt < _MAX_RETRIES:
                    delay = _RETRY_BASE_DELAY * attempt
                    logger.warning(
                        "[Milvus %s] 第 %d 次失败(可能 Milvus 仍在初始化),"
                        "%d 秒后重试:%s",
                        operation_name, attempt, int(delay), last_exc,
                    )
                    time.sleep(delay)
                    continue
                else:
                    logger.error(
                        "[Milvus %s] 第 %d 次失败,已达最大重试次数:%s",
                        operation_name, attempt, last_exc,
                    )
                    break

            # 成功
            logger.debug("[Milvus %s] 第 %d 次成功", operation_name, attempt)
            return result_container["result"]

        # 所有重试都失败:若是 load_collection 超时,允许跳过(search 会自动触发 load)
        if operation_name == "load_collection" and isinstance(last_exc, TimeoutError):
            logger.warning(
                "[Milvus load_collection] 所有重试均超时,跳过显式加载。"
                "后续 search 时 Milvus 会自动加载 collection(首次检索可能稍慢)。"
            )
            return None

        raise last_exc  # type: ignore[misc]

    def add_chunks(self, doc_id: str, chunks: list[dict], doc_name: str = "") -> None:
        """批量写入题库切块的向量(每道题一个 chunk)。

        Args:
            doc_id: 文档唯一标识。
            chunks: 切块列表,每项含:
                - text: 文本内容(必填,格式为 ``Q: {question}\\nA: {answer}``)
                - chunk_id: 切块唯一标识(必填,作为 Milvus 主键)
                - page: 页码(可选,题库场景固定为 None)
                - chunk_index: 题目序号(必填,从 0 开始)
                - question: 题目原文(可选,存入标量字段便于结构化检索)
                - answer: 答案原文(可选,同上)
            doc_name: 文档原始名称(可选,存入标量字段作为 doc_name fallback)。

        向量显式调用 ``get_embedding().embed_documents`` 计算后写入,
        不依赖 Milvus 内部 embedding 路径(与 search 方法保持一致)。
        """
        if not chunks:
            logger.debug("add_chunks 收到空列表,跳过写入:doc_id=%s", doc_id)
            return

        records: list[dict] = []
        for chunk in chunks:
            chunk_id = chunk["chunk_id"]
            text = chunk["text"]
            chunk_index = chunk["chunk_index"]
            # page 可选:未提供时记为 None;Milvus INT64 不允许 None,用 -1 占位
            page = chunk.get("page")
            page_value = page if page is not None else -1
            # question/answer 可选:题库场景下应有值,空字符串占位
            question = chunk.get("question", "")
            answer = chunk.get("answer", "")

            records.append(
                {
                    "chunk_id": chunk_id,
                    "chunk_text": text,
                    "doc_id": doc_id,
                    "page": page_value,
                    "chunk_index": chunk_index,
                    "doc_name": doc_name,
                    "question": question,
                    "answer": answer,
                }
            )

        # 显式计算 embedding,构造纯 Python list[float],避免 numpy 类型导致序列化问题
        raw_vectors = get_embedding().embed_documents([r["chunk_text"] for r in records])
        for record, vec in zip(records, raw_vectors):
            record["vector"] = [float(x) for x in vec]

        # Milvus insert:主键已存在会报错,题库场景下 chunk_id 由 document_service 保证唯一
        self._client.insert(
            collection_name=self._collection_name,
            data=records,
        )

        # 主动调用 flush:强制把 Growing Segment(内存)持久化为 Sealed Segment(磁盘)。
        # 否则 Milvus 异常关闭时,Growing Segment 的 bloom_filter 文件可能未写入存储,
        # 导致下次启动加载失败(key not found)并回滚,数据丢失。
        # flush() 是同步调用,返回时数据已落盘,可安全关闭 Milvus。
        self._client.flush(self._collection_name)

        logger.info(
            "向量写入完成:doc_id=%s, chunk_count=%d", doc_id, len(chunks)
        )

    def delete_by_doc(self, doc_id: str) -> None:
        """按 doc_id 删除该文档的所有向量。

        Args:
            doc_id: 文档唯一标识。
        """
        # Milvus 表达式过滤删除:doc_id == "{doc_id}"
        # doc_id 是字符串,表达式需用双引号包裹
        self._client.delete(
            collection_name=self._collection_name,
            filter=f'doc_id == "{doc_id}"',
        )
        logger.info("向量删除完成:doc_id=%s", doc_id)

    def search(self, query: str, top_n: int | None = None) -> list[dict]:
        """稠密检索:返回 Top-N 候选。

        Args:
            query: 查询文本。
            top_n: 返回数量,缺省读 settings.DENSE_TOP_N。

        Returns:
            候选列表,每项为字典:
            {
                "chunk_text": str,
                "doc_id": str,
                "chunk_id": str,
                "page": int | None,
                "score": float,
                "doc_name": str,
                "question": str,
                "answer": str,
            }
            按 score 降序排列。score = 1 - distance(L2),并 clamp 到 [0, 1]。
        """
        if top_n is None:
            top_n = settings.DENSE_TOP_N

        # 显式计算 query embedding,构造纯 Python list[float]
        query_vector = get_embedding().embed_query(query)
        query_vectors: list[list[float]] = [[float(x) for x in query_vector]]

        # Milvus search:返回结构需手动解析
        # results 是列表(对应每次查询),results[0] 是该查询的命中列表
        # 每个命中项含 id、distance、entity(output_fields 指定的字段)
        results = self._client.search(
            collection_name=self._collection_name,
            data=query_vectors,
            limit=top_n,
            output_fields=[
                "chunk_text",
                "doc_id",
                "chunk_id",
                "page",
                "chunk_index",
                "doc_name",
                "question",
                "answer",
            ],
            search_params={"metric_type": self._metric_type},
        )

        candidates: list[dict] = []
        if not results:
            logger.debug("稠密检索完成:top_n=%d, 返回=0 条", top_n)
            return candidates

        hits = results[0]
        for hit in hits:
            entity = hit.get("entity", {}) or {}
            # distance 转相似度:L2 距离越小越相似,score = 1 - distance,clamp [0, 1]
            distance = float(hit.get("distance", 0.0))
            score = max(0.0, min(1.0, 1.0 - distance))
            # page 占位值 -1 还原为 None
            page = entity.get("page")
            page = page if page is not None and page != -1 else None

            candidates.append(
                {
                    "chunk_text": entity.get("chunk_text", ""),
                    "doc_id": entity.get("doc_id"),
                    "chunk_id": entity.get("chunk_id"),
                    "page": page,
                    "score": score,
                    "doc_name": entity.get("doc_name", ""),
                    "question": entity.get("question", ""),
                    "answer": entity.get("answer", ""),
                }
            )

        # Milvus 已按 distance 升序返回(L2),这里再按 score 降序保险排序一次
        candidates.sort(key=lambda x: x["score"], reverse=True)

        logger.debug(
            "稠密检索完成:top_n=%d, 返回=%d 条", top_n, len(candidates)
        )
        return candidates
