"""SQLite 数据访问层。

职责:
1. 维护全局 sqlite3 连接(SqliteSaver checkpoint 与本模块元数据表共用同一连接)。
2. 建表:conversations(会话元数据) + messages(消息列表,用于 GET 会话详情)。
3. 提供会话/消息的 CRUD。

设计说明:
- 会话上下文记忆(对话历史)由 LangGraph 的 SqliteSaver checkpoint 维护,
  本模块的 messages 表主要用于 GET 接口展示(含 id/created_at)。
- 写入流程:发消息时先写 user 消息 → 调 agent 流式(SqliteSaver 自动 checkpoint)
  → 完成后写 assistant 消息 + 更新会话 updated_at。
"""

import os
import sqlite3
import uuid
from datetime import datetime, timezone

from . import config

# 全局连接(check_same_thread=False 允许 FastAPI 线程池中多线程访问)
_conn: sqlite3.Connection | None = None


def get_conn() -> sqlite3.Connection:
    """获取全局 sqlite3 连接(单例)。

    首次调用时建立连接并启用以下 PRAGMA:
    - ``foreign_keys = ON``:开启外键约束(用于级联删除)
    - ``busy_timeout = 5000``:锁等待 5 秒,避免并发写时立即抛 ``database is locked``
    - ``journal_mode = WAL``:WAL 模式允许并发读 + 串行写,显著降低读写互斥

    注意:本连接与 ``rag.chain.SqliteSaver`` 共用,LangGraph 在 ``agent.stream()``
    的同步线程内写 checkpoints/writes 表,FastAPI 异步路由中本模块写
    conversations/messages 表。开启 WAL + busy_timeout 后,锁冲突概率大幅降低。
    """
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
        # 允许 row 以 dict 形式访问
        _conn.row_factory = sqlite3.Row
        # 开启外键约束(用于级联删除)
        _conn.execute("PRAGMA foreign_keys = ON")
        # 锁等待 5 秒:并发写时等待而非立即抛 OperationalError
        _conn.execute("PRAGMA busy_timeout = 5000")
        # WAL 模式:允许并发读 + 串行写,降低读写互斥
        _conn.execute("PRAGMA journal_mode = WAL")
    return _conn


def _now_iso() -> str:
    """当前 UTC 时间 ISO 8601 字符串。"""
    return datetime.now(timezone.utc).isoformat()


def _gen_id() -> str:
    """生成消息/会话的唯一 id。"""
    return uuid.uuid4().hex


def init_db() -> None:
    """建表(幂等)。应用启动时调用。

    首次调用时自动创建 db 目录(config.DB_DIR),保证 sqlite 连接可正常建立。
    """
    os.makedirs(config.DB_DIR, exist_ok=True)
    conn = get_conn()
    cur = conn.cursor()
    # 会话元数据表
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS conversations (
            id          TEXT PRIMARY KEY,
            title       TEXT NOT NULL,
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL,
            pinned      INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    # 兼容旧库:若 conversations 表已有记录但无 pinned 列,则补加
    try:
        cur.execute("SELECT pinned FROM conversations LIMIT 0")
    except sqlite3.OperationalError:
        cur.execute("ALTER TABLE conversations ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0")
    # 消息表(conversation_id 外键级联删除:删会话时自动删消息)
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS messages (
            id              TEXT PRIMARY KEY,
            conversation_id TEXT NOT NULL,
            role            TEXT NOT NULL,
            content         TEXT NOT NULL,
            created_at      TEXT NOT NULL,
            FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
        )
        """
    )
    # 常用查询索引
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, created_at)"
    )
    # 文档元数据表(对齐 ORM Document 模型)
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS documents (
            id            TEXT PRIMARY KEY,
            filename      TEXT NOT NULL,
            original_name TEXT NOT NULL,
            file_path     TEXT NOT NULL,
            file_size     INTEGER NOT NULL,
            file_type     TEXT NOT NULL,
            status        TEXT NOT NULL DEFAULT 'pending',
            chunk_count   INTEGER NOT NULL DEFAULT 0,
            created_at    TEXT NOT NULL,
            updated_at    TEXT NOT NULL
        )
        """
    )
    # 文档切块表(对齐 ORM Chunk 模型,删除文档时级联删除其切块)
    # 题库场景:每条记录为一道题,content 为 chunk 文本,question/answer 为结构化字段
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS chunks (
            id           TEXT PRIMARY KEY,
            document_id  TEXT NOT NULL,
            content      TEXT NOT NULL,
            question     TEXT,
            answer       TEXT,
            page         INTEGER,
            chunk_index  INTEGER NOT NULL,
            created_at   TEXT NOT NULL,
            FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
        )
        """
    )
    # 兼容旧库:若 chunks 表已有记录但无 question/answer 列,则补加
    try:
        cur.execute("SELECT question FROM chunks LIMIT 0")
    except sqlite3.OperationalError:
        cur.execute("ALTER TABLE chunks ADD COLUMN question TEXT")
    try:
        cur.execute("SELECT answer FROM chunks LIMIT 0")
    except sqlite3.OperationalError:
        cur.execute("ALTER TABLE chunks ADD COLUMN answer TEXT")
    # 切块表常用查询索引(按文档 id 检索切块)
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(document_id, chunk_index)"
    )
    # ===== 练习评估相关表 =====
    # 练习会话表:每次练习一条记录,关联用户选定的文档
    # total_questions 记录该次抽取的题目总数,便于前端展示进度
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS practice_sessions (
            id              TEXT PRIMARY KEY,
            document_id     TEXT NOT NULL,
            document_name   TEXT NOT NULL,
            total_questions INTEGER NOT NULL,
            created_at      TEXT NOT NULL,
            completed_at    TEXT,
            FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
        )
        """
    )
    # 练习题目表:每道被抽中的题一条记录,关联会话与原始 chunk
    # chunk_id 关联 chunks.id,删除 chunk 时级联删除(题目随文档走)
    # 评估前 user_answer 为 NULL,score/feedback/completed_at 为评估后写入
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS practice_questions (
            id            TEXT PRIMARY KEY,
            session_id    TEXT NOT NULL,
            chunk_id      TEXT NOT NULL,
            question      TEXT NOT NULL,
            reference_answer TEXT NOT NULL,
            user_answer   TEXT,
            score         INTEGER,
            feedback      TEXT,
            question_index INTEGER NOT NULL,
            created_at    TEXT NOT NULL,
            completed_at  TEXT,
            FOREIGN KEY (session_id) REFERENCES practice_sessions(id) ON DELETE CASCADE,
            FOREIGN KEY (chunk_id) REFERENCES chunks(id) ON DELETE CASCADE
        )
        """
    )
    # 练习会话常用查询索引(按文档 id 列出历史)
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_practice_sessions_doc ON practice_sessions(document_id, created_at DESC)"
    )
    # 练习题目按会话查询索引
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_practice_questions_session ON practice_questions(session_id, question_index)"
    )

    # ===== 轻量迁移 =====
    # SQLite 不支持 CREATE TABLE IF NOT EXISTS 时给老表加新列,这里用 try/except
    # 捕获"duplicate column name"错误实现幂等迁移。新字段:summary(整体评语)。
    for ddl in (
        "ALTER TABLE practice_sessions ADD COLUMN summary TEXT",
    ):
        try:
            cur.execute(ddl)
        except Exception:
            # 列已存在(老库),跳过;任何 DDL 失败都不阻塞启动
            pass

    conn.commit()


# ===== 会话 CRUD =====


def list_conversations() -> list[dict]:
    """获取会话列表(置顶在前,然后按 updated_at 倒序)。"""
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, title, created_at, updated_at, pinned FROM conversations "
        "ORDER BY pinned DESC, updated_at DESC"
    ).fetchall()
    return [dict(r) for r in rows]


def create_conversation(title: str | None = None) -> dict:
    """新建会话。title 缺省时使用"新对话"。"""
    conn = get_conn()
    now = _now_iso()
    conv_id = _gen_id()
    title = title or "新对话"
    conn.execute(
        "INSERT INTO conversations (id, title, created_at, updated_at, pinned) "
        "VALUES (?, ?, ?, ?, 0)",
        (conv_id, title, now, now),
    )
    conn.commit()
    return {"id": conv_id, "title": title, "created_at": now, "updated_at": now, "pinned": 0}


def get_conversation(conv_id: str) -> dict | None:
    """获取单个会话元数据。不存在返回 None。"""
    conn = get_conn()
    row = conn.execute(
        "SELECT id, title, created_at, updated_at, pinned FROM conversations WHERE id = ?",
        (conv_id,),
    ).fetchone()
    return dict(row) if row else None


def get_messages(conv_id: str) -> list[dict]:
    """获取会话的消息列表(按 created_at 升序)。"""
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, role, content, created_at FROM messages "
        "WHERE conversation_id = ? ORDER BY created_at ASC",
        (conv_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def delete_conversation(conv_id: str) -> bool:
    """删除会话(级联删除其消息与 LangGraph checkpoint 短期记忆)。

    删除范围:
    1. LangGraph ``SqliteSaver`` 的 checkpoint 相关表(``thread_id=conv_id`` 的记录):
       - ``checkpoints``(checkpoint 主表,存 checkpoint_id / parent / metadata)
       - ``writes``(增量写入记录表,存每个节点的写入内容)
       这两张表由 ``SqliteSaver.setup()`` 创建,**无外键约束**,不会随会话删除而级联,
       需手动清理,否则会残留短期记忆(数据库膨胀,且复用同 id 会"忆起"旧对话)。
    2. ``conversations`` 表本体:
       ``messages`` 表通过 ``ON DELETE CASCADE`` 外键自动级联删除。

    Args:
        conv_id: 会话唯一标识(即 LangGraph 的 ``thread_id``)。

    Returns:
        是否实际删除了会话记录(未找到返回 False)。
    """
    conn = get_conn()
    # 1. 先清理 LangGraph checkpoint 相关表(无外键约束,不会自动级联)
    #    thread_id 即 conversation_id(chain.py 中 runnable_config 设定)
    #    两张表:checkpoints(checkpoint 主表) + writes(增量写入记录)
    #    用 try-except 兜底:若 checkpoint 表尚未创建(init_agent 未执行),忽略错误
    for table in ("checkpoints", "writes"):
        try:
            conn.execute(f"DELETE FROM {table} WHERE thread_id = ?", (conv_id,))
        except sqlite3.OperationalError:
            # 表不存在,说明从未使用过 checkpoint,无需清理
            pass
    # 2. 删会话本体(messages 表通过外键 ON DELETE CASCADE 自动级联)
    cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
    conn.commit()
    return cur.rowcount > 0


def update_conversation_title(conv_id: str, title: str) -> None:
    """更新会话标题。"""
    conn = get_conn()
    conn.execute(
        "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
        (title, _now_iso(), conv_id),
    )
    conn.commit()


def update_conversation_pinned(conv_id: str, pinned: bool) -> None:
    """更新会话置顶状态。"""
    conn = get_conn()
    conn.execute(
        "UPDATE conversations SET pinned = ?, updated_at = ? WHERE id = ?",
        (1 if pinned else 0, _now_iso(), conv_id),
    )
    conn.commit()


def touch_conversation(conv_id: str) -> None:
    """更新会话 updated_at 为当前时间。"""
    conn = get_conn()
    conn.execute(
        "UPDATE conversations SET updated_at = ? WHERE id = ?", (_now_iso(), conv_id)
    )
    conn.commit()


# ===== 消息 CRUD =====


def add_message(conv_id: str, role: str, content: str) -> dict:
    """追加一条消息并返回。"""
    conn = get_conn()
    now = _now_iso()
    msg_id = _gen_id()
    conn.execute(
        "INSERT INTO messages (id, conversation_id, role, content, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (msg_id, conv_id, role, content, now),
    )
    conn.commit()
    return {"id": msg_id, "role": role, "content": content, "created_at": now}


def count_messages(conv_id: str) -> int:
    """统计会话消息数(用于判断是否首条消息以更新标题)。"""
    conn = get_conn()
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM messages WHERE conversation_id = ?", (conv_id,)
    ).fetchone()
    return int(row["n"])


def delete_last_assistant_message(conv_id: str) -> dict | None:
    """删除会话最后一条 assistant 消息(regenerate 用)。

    返回被删除的消息(便于上层同步 checkpoint),无则返回 None。
    """
    conn = get_conn()
    row = conn.execute(
        "SELECT id, role, content, created_at FROM messages "
        "WHERE conversation_id = ? AND role = 'assistant' "
        "ORDER BY created_at DESC LIMIT 1",
        (conv_id,),
    ).fetchone()
    if row is None:
        return None
    conn.execute("DELETE FROM messages WHERE id = ?", (row["id"],))
    conn.commit()
    return dict(row)


# ===== 文档 CRUD =====


def list_documents() -> list[dict]:
    """获取文档列表(按 created_at 倒序)。

    Returns:
        文档字典列表,每项含 id、filename、original_name、file_path、
        file_size、file_type、status、chunk_count、created_at、updated_at。
    """
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, filename, original_name, file_path, file_size, file_type, "
        "status, chunk_count, created_at, updated_at FROM documents "
        "ORDER BY created_at DESC"
    ).fetchall()
    return [dict(r) for r in rows]


def get_document(doc_id: str) -> dict | None:
    """获取单个文档元数据。不存在返回 None。

    Args:
        doc_id: 文档唯一标识。

    Returns:
        文档字典,或 None。
    """
    conn = get_conn()
    row = conn.execute(
        "SELECT id, filename, original_name, file_path, file_size, file_type, "
        "status, chunk_count, created_at, updated_at FROM documents WHERE id = ?",
        (doc_id,),
    ).fetchone()
    return dict(row) if row else None


def add_document(doc: dict) -> dict:
    """插入文档记录。

    Args:
        doc: 文档字段字典,需含 id、filename、original_name、file_path、
            file_size、file_type、status、chunk_count、created_at、updated_at。

    Returns:
        入库后的文档字典(原样回传 doc)。
    """
    conn = get_conn()
    conn.execute(
        "INSERT INTO documents (id, filename, original_name, file_path, file_size, "
        "file_type, status, chunk_count, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            doc["id"],
            doc["filename"],
            doc["original_name"],
            doc["file_path"],
            doc["file_size"],
            doc["file_type"],
            doc.get("status", "pending"),
            doc.get("chunk_count", 0),
            doc["created_at"],
            doc["updated_at"],
        ),
    )
    conn.commit()
    return doc


def delete_document(doc_id: str) -> bool:
    """删除文档记录(级联删除其切块)。

    Args:
        doc_id: 文档唯一标识。

    Returns:
        是否实际删除了记录(未找到返回 False)。
    """
    conn = get_conn()
    cur = conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    conn.commit()
    return cur.rowcount > 0


def update_document_status(
        doc_id: str, status: str, chunk_count: int | None = None
) -> None:
    """更新文档状态与切块数。

    Args:
        doc_id: 文档唯一标识。
        status: 新状态(pending / processing / ready / failed)。
        chunk_count: 可选,新的切块数;为 None 时仅更新 status。
    """
    conn = get_conn()
    if chunk_count is None:
        conn.execute(
            "UPDATE documents SET status = ?, updated_at = ? WHERE id = ?",
            (status, _now_iso(), doc_id),
        )
    else:
        conn.execute(
            "UPDATE documents SET status = ?, chunk_count = ?, updated_at = ? "
            "WHERE id = ?",
            (status, chunk_count, _now_iso(), doc_id),
        )
    conn.commit()


# ===== 文档切块 CRUD =====


def add_chunks(doc_id: str, chunks: list[dict]) -> None:
    """批量插入文档切块记录(题库场景:每条记录为一道题)。

    每个 chunk 字典需含: text(写入 content)、question(题目)、answer(答案)、
    page(可空)、chunk_index。id 与 created_at 由本函数自动生成。

    Args:
        doc_id: 所属文档唯一标识。
        chunks: 切块字典列表,每项含 text、question、answer、page(可空)、chunk_index。
    """
    conn = get_conn()
    now = _now_iso()
    rows = [
        (
            _gen_id(),
            doc_id,
            c["text"],
            c.get("question", ""),
            c.get("answer", ""),
            c.get("page"),
            c["chunk_index"],
            now,
        )
        for c in chunks
    ]
    conn.executemany(
        "INSERT INTO chunks (id, document_id, content, question, answer, page, "
        "chunk_index, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()


def delete_chunks_by_doc(doc_id: str) -> None:
    """按文档 id 删除其全部切块。

    外键已配置级联删除,本函数供 service 层显式调用。

    Args:
        doc_id: 文档唯一标识。
    """
    conn = get_conn()
    conn.execute("DELETE FROM chunks WHERE document_id = ?", (doc_id,))
    conn.commit()


def list_chunks_by_doc(doc_id: str) -> list[dict]:
    """按文档 id 查询其全部切块(按 chunk_index 升序)。

    供文档详情查看接口使用,返回每块的结构化 question/answer/content 字段。

    Args:
        doc_id: 文档唯一标识。

    Returns:
        切块字典列表,每项含 id、document_id、content、question、answer、page、
        chunk_index、created_at。
    """
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, document_id, content, question, answer, page, chunk_index, "
        "created_at FROM chunks WHERE document_id = ? ORDER BY chunk_index ASC",
        (doc_id,),
    ).fetchall()
    return [dict(r) for r in rows]


# ===== 练习评估 CRUD =====


def create_practice_session(
    document_id: str, document_name: str, total_questions: int
) -> dict:
    """新建练习会话并返回。

    Args:
        document_id: 练习所用文档 id(关联 documents.id)。
        document_name: 文档原始名(冗余存储,文档删除后仍可展示历史记录)。
        total_questions: 抽中的题目总数(冗余存储便于前端进度展示)。

    Returns:
        新建会话字典,含 id、document_id、document_name、total_questions、created_at。
    """
    conn = get_conn()
    now = _now_iso()
    session_id = _gen_id()
    conn.execute(
        "INSERT INTO practice_sessions (id, document_id, document_name, "
        "total_questions, created_at) VALUES (?, ?, ?, ?, ?)",
        (session_id, document_id, document_name, total_questions, now),
    )
    conn.commit()
    return {
        "id": session_id,
        "document_id": document_id,
        "document_name": document_name,
        "total_questions": total_questions,
        "created_at": now,
    }


def add_practice_questions(session_id: str, questions: list[dict]) -> None:
    """批量插入练习题目(从文档 chunk 抽取)。

    每个 question 字典需含 chunk_id、question、reference_answer、question_index。
    id、created_at、user_answer、score、feedback、completed_at 由本函数处理默认值。

    Args:
        session_id: 所属练习会话 id。
        questions: 题目字典列表。
    """
    conn = get_conn()
    now = _now_iso()
    rows = [
        (
            _gen_id(),
            session_id,
            q["chunk_id"],
            q["question"],
            q["reference_answer"],
            q["question_index"],
            now,
        )
        for q in questions
    ]
    conn.executemany(
        "INSERT INTO practice_questions (id, session_id, chunk_id, question, "
        "reference_answer, question_index, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()


def list_practice_questions(session_id: str) -> list[dict]:
    """按会话 id 查询其全部练习题目(按 question_index 升序)。

    供获取会话详情 / 提交答案 / 获取评分结果接口使用。

    Args:
        session_id: 练习会话 id。

    Returns:
        题目字典列表,每项含全部字段(含 user_answer/score/feedback/created_at)。
    """
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, session_id, chunk_id, question, reference_answer, user_answer, "
        "score, feedback, question_index, created_at, completed_at "
        "FROM practice_questions WHERE session_id = ? ORDER BY question_index ASC",
        (session_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_practice_session(session_id: str) -> dict | None:
    """获取单个练习会话元数据。不存在返回 None。"""
    conn = get_conn()
    row = conn.execute(
        "SELECT id, document_id, document_name, total_questions, created_at, "
        "completed_at, summary FROM practice_sessions WHERE id = ?",
        (session_id,),
    ).fetchone()
    return dict(row) if row else None


def get_practice_question(question_id: str) -> dict | None:
    """获取单个练习题目。不存在返回 None。"""
    conn = get_conn()
    row = conn.execute(
        "SELECT id, session_id, chunk_id, question, reference_answer, user_answer, "
        "score, feedback, question_index, created_at, completed_at "
        "FROM practice_questions WHERE id = ?",
        (question_id,),
    ).fetchone()
    return dict(row) if row else None


def update_practice_answer(
    question_id: str, user_answer: str
) -> None:
    """写入用户答案(尚未评估,只填 user_answer,不动 score/feedback)。

    Args:
        question_id: 练习题目 id。
        user_answer: 用户提交的答案原文。
    """
    conn = get_conn()
    conn.execute(
        "UPDATE practice_questions SET user_answer = ? WHERE id = ?",
        (user_answer, question_id),
    )
    conn.commit()


def update_practice_score(
    question_id: str, score: int, feedback: str
) -> None:
    """写入 LLM 评估结果(score 0-100,feedback 评语原文)。

    Args:
        question_id: 练习题目 id。
        score: LLM 给出的 0-100 分。
        feedback: LLM 生成的评语文本(优缺点 + 改进建议)。
    """
    conn = get_conn()
    now = _now_iso()
    conn.execute(
        "UPDATE practice_questions SET score = ?, feedback = ?, completed_at = ? "
        "WHERE id = ?",
        (score, feedback, now, question_id),
    )
    # 同步把会话标记为已完成(若所有题目都已评估完成)
    conn.execute(
        """
        UPDATE practice_sessions SET completed_at = ?
        WHERE id = (SELECT session_id FROM practice_questions WHERE id = ?)
          AND NOT EXISTS (
            SELECT 1 FROM practice_questions
            WHERE session_id = (SELECT session_id FROM practice_questions WHERE id = ?)
              AND completed_at IS NULL
          )
        """,
        (now, question_id, question_id),
    )
    conn.commit()


def update_practice_summary(session_id: str, summary: str) -> bool:
    """写入会话整体评语(由 LLM 在所有题评估完成后生成)。

    字段允许 NULL(尚未生成),此处只覆盖有值场景;空字符串仍写入以便
    前端区分"未生成"与"已生成但为空"。

    Args:
        session_id: 练习会话 id。
        summary: LLM 生成的整体评语文本。

    Returns:
        True 表示有记录被更新,False 表示 session 不存在。
    """
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "UPDATE practice_sessions SET summary = ? WHERE id = ?",
        (summary, session_id),
    )
    conn.commit()
    return cur.rowcount > 0


def delete_practice_session(session_id: str) -> bool:
    """删除练习会话(级联删除其全部题目记录)。

    适用场景:用户主动放弃未完成的练习(作废该次会话)。
    外键 ``FOREIGN KEY (session_id) REFERENCES practice_sessions(id) ON DELETE CASCADE``
    会自动删除关联的 ``practice_questions`` 行,前提是连接开启了
    ``PRAGMA foreign_keys = ON``(见 ``get_conn``)。

    Args:
        session_id: 练习会话 id。

    Returns:
        True 表示有记录被删除,False 表示 session 不存在。
    """
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM practice_sessions WHERE id = ?", (session_id,))
    conn.commit()
    return cur.rowcount > 0


def list_practice_sessions_by_doc(document_id: str) -> list[dict]:
    """按文档 id 列出历史练习会话(按 created_at 倒序,阶段二历史回顾功能用)。

    Args:
        document_id: 文档 id。

    Returns:
        练习会话字典列表。
    """
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, document_id, document_name, total_questions, created_at, "
        "completed_at FROM practice_sessions WHERE document_id = ? "
        "ORDER BY created_at DESC",
        (document_id,),
    ).fetchall()
    return [dict(r) for r in rows]
