# 面试鸭问答库 — 后端

基于 FastAPI + LangChain + LangGraph 实现的 RAG 面试题库 Agent 服务,对接前端 [frontend/](../frontend) 工程。

**产品定位**:面向求职面试场景的本地私有题库系统,支持自有题库上传(Mineru 解析)→ 自动按 Q/A 切块 → 稠密+稀疏混合检索 → CrossEncoder 重排序 → LLM 流式生成;另提供基于题库的练习评估(单题纯算法 + 整体 LLM 评语)。

## 1. 技术栈

| 层 | 技术 |
|----|------|
| Web 框架 | FastAPI(端口 8080)+ Uvicorn |
| Agent 编排 | LangChain + LangGraph(ReAct agent + SqliteSaver checkpoint) |
| LLM 提供方 | 阿里云百炼(OpenAI 兼容) / 本地 Ollama(`.env` 切换 `LLM_PROVIDER`) |
| Embedding | DashScope `text-embedding-v3` / 本地 Ollama(`EMBEDDING_PROVIDER` 切换) |
| 向量库 | Milvus(standalone, `127.0.0.1:19530`) |
| 稀疏检索 | BM25(`bm25s` + `jieba` 分词) |
| 混合排序 | RRF(Reciprocal Rank Fusion, k=60) |
| 重排序 | CrossEncoder(`Qwen3-Reranker-0.6B`,本地推理,自动检测 CUDA/CPU) |
| 文档解析 | Mineru(`flash` 模式免 token,`precision` 模式需 `MINERU_TOKEN`) |
| 关系库 | SQLite(开发)/ 元数据 + LangGraph checkpoint 共用一个 db |
| 配置管理 | `pydantic-settings` + `.env` |
| 依赖管理 | `requirements.txt` |

## 2. 目录结构

```
backend/
├── app/
│   ├── main.py               # FastAPI 入口(lifespan + CORS + 路由挂载 + 异常处理)
│   ├── config.py             # Settings(所有 .env 变量) + 模块级常量(MODELS/SUMMARY_*)
│   ├── database.py           # sqlite 连接 + 元数据表 CRUD + 练习表 + ALTER TABLE 迁移
│   ├── schemas/              # Pydantic 模型(按业务域拆分:chat/conversation/document/practice)
│   │   ├── chat.py
│   │   ├── conversation.py
│   │   ├── document.py
│   │   └── practice.py
│   ├── routers/              # 路由层(只做参数校验 + 调 service + 异常透传)
│   │   ├── chat.py           # /api/chat/stream, /regenerate, /recommend(SSE)
│   │   ├── conversations.py  # /api/conversations(CRUD)
│   │   ├── documents.py      # /api/documents/upload, list, delete, reindex, chunks
│   │   ├── practice.py       # /api/practice/start, submit, result, summary, sessions
│   │   └── models.py         # /api/models
│   ├── services/             # 业务层(同步实现,路由层用 asyncio.to_thread 调度)
│   │   ├── conversation_service.py
│   │   ├── document_service.py   # 上传/重索引/删除/列出/读 chunks
│   │   ├── practice_service.py   # 单题纯算法评分 + 整体 LLM 评语 + 历史管理
│   │   └── rag_service.py        # 流式对话/重新生成/推荐(SSE 产出)
│   ├── rag/                  # RAG 组件(检索流水线各环节独立模块)
│   │   ├── chain.py          # LangGraph agent 构建 + 检索工具注册 + SSE 产出
│   │   ├── container.py      # 依赖容器(单例管理,避免循环引用)
│   │   ├── vectorstore.py    # Milvus 稠密检索(L2 → 1-distance,score ∈ [0,1])
│   │   ├── sparse_retriever.py  # BM25 检索(增量构建/更新索引)
│   │   ├── hybrid_retriever.py  # RRF 融合(dense + sparse)
│   │   ├── reranker.py       # CrossEncoder 重排序(本地模型,自动检测 GPU)
│   │   ├── query_optimizer.py   # 查询重写/拆分/HyDE(默认全关)
│   │   ├── mineru_loader.py  # 文档解析(flash/precision 两种模式)
│   │   └── question_parser.py   # Q:/A: 格式解析(从结构化文本提取题目-答案对)
│   ├── core/                 # 核心组件(单例与 LLM/Embedding 工厂)
│   │   ├── embedding.py      # Embedding 模型单例(dashscope/ollama 切换)
│   │   ├── prompts.py        # RAG Prompt 模板
│   │   ├── reranker.py       # Reranker 模型单例
│   │   └── exceptions.py     # AppException + 业务异常类
│   └── utils/                # 工具函数
│       ├── sse.py            # SSE 事件格式化(delta/source/done/error)
│       └── logger.py         # 日志配置
├── bm25_index/               # BM25 索引持久化目录(自动生成)
├── db/                       # SQLite 数据库文件目录(自动生成,agent.db)
├── uploads/                  # 用户上传文件临时存储(自动生成)
├── models/                   # 默认 Reranker 模型缓存目录(.env 可改)
├── .env                      # 环境变量(不提交到 git)
├── requirements.txt
└── README.md
```

## 3. 快速开始

### 环境要求

- Python 3.10+
- 已安装并启动 Milvus standalone(`docker run -d -p 19530:19530 milvusdb/milvus`)

### 安装依赖

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux/macOS
pip install -r requirements.txt
```

### 配置环境变量

复制并按需修改 `.env`(敏感字段默认空字符串,必须显式填写):

```env
# ===== LLM(aliyun 或 ollama) =====
LLM_PROVIDER=aliyun
ALIYUN_API_KEY=你的key
ALIYUN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
DASHSCOPE_API_KEY=你的key

# ===== Embedding(dashscope 或 ollama) =====
EMBEDDING_PROVIDER=dashscope
EMBEDDING_MODEL=text-embedding-v3

# ===== Milvus =====
MILVUS_HOST=127.0.0.1
MILVUS_PORT=19530

# ===== Reranker(本地模型路径) =====
RERANKER_ENABLED=true
RERANKER_MODEL=Qwen/Qwen3-Reranker-0.6B
RERANKER_CACHE_DIR=D:\AI\models\reranker
RERANKER_DEVICE=auto

# ===== Mineru 文档解析 =====
MINERU_MODE=flash
# MINERU_TOKEN=仅 precision 模式必填

# ===== CORS =====
FRONTEND_ORIGIN=http://localhost:3000
```

完整配置项见 [config.py](app/config.py),与 `.env` 一一对应。

### 启动服务

```bash
cd backend
.venv\Scripts\activate
uvicorn app.main:app --port 8080
```

启动后:

- API 服务:`http://localhost:8080`
- 接口文档(Swagger):`http://localhost:8080/docs`
- 健康检查:`http://localhost:8080/`

## 4. 核心架构

### 4.1 分层架构

```
Router (路由层)  →  Service (业务层)  →  RAG 组件 / ORM (数据层)
     ↓                  ↓
  Schema 校验        核心组件 / 工具
```

- **Router**:只做参数校验、调用 Service、返回响应;**不写业务逻辑**;**不捕获异常**(全局处理器接管)
- **Service**:业务逻辑核心;同步实现;阻塞操作由路由层用 `asyncio.to_thread` 调度
- **RAG 组件**:检索流水线各环节独立模块,无状态或单例,通过 `container.py` 注入

### 4.2 RAG 工具化(Agent 自主决策)

> 与"每次提问强制走 RAG"不同,本项目将 RAG 检索封装为 LangChain `@tool`,由 LLM 自主决定是否调用。

```
用户提问
   │
   ▼
LangGraph Agent (chain.py)
   ├─ system_prompt: 面试鸭问答库助手人设 + 工具指引
   ├─ tools:
   │  ├─ retrieve_documents (面试鸭题库检索) ← 封装 4 阶段 RAG 流水线
   │  └─ TavilySearch (联网搜索,可选)
   └─ checkpointer: SqliteSaver(多轮记忆)
           │
           │ Agent 自主决策:是否需要检索?
           │
   ┌───────┴────────┐
   │                │
  不需要            需要(调用 retrieve_documents)
   │                │
   │                ▼
   │   ① 查询优化层(默认全关:重写/拆分/HyDE)
   │              ▼
   │   ② 混合检索层: Milvus 稠密 + BM25 稀疏 + RRF 融合
   │              ▼
   │   ③ 重排序层: CrossEncoder(Qwen3-Reranker-0.6B)精排 Top-5
   │              ▼
   │   ④ 相似度过滤(SIMILARITY_THRESHOLD=0.3)
   │              ▼
   │   返回 JSON: {context, sources, retrieved}
   │
   ▼
LLM 流式生成(SSE: delta / source / done / error)
```

**关键点**:
- 通用闲聊/写作/代码 → 零检索延迟,直接对话
- 涉及已上传文档内容 → 自动触发检索,附带来源引用
- `source` SSE 事件仅在工具被调用时下发,前端不会收到空来源

### 4.3 LangGraph 多轮记忆

采用**混合存储**:

- **SqliteSaver(主记忆)**:LangGraph checkpointer,`thread_id = conversation_id`,自动持久化对话上下文,跨请求保持记忆
- **SQLite 元数据表(辅助)**:`conversations` / `messages` / `documents` / `chunks` / `practice_sessions` / `practice_questions`,供 REST 接口展示

**重新生成流程**(`regenerate_response`):

1. 删除 `messages` 表中最后一条 assistant 消息
2. 删除该 thread 的 checkpoint(避免与既有状态叠加)
3. 用完整历史作为输入重新驱动 agent 流式生成

**删除会话时**:同步清理 `checkpoints` / `writes` 表(无外键约束,需手动删),避免记忆残留。

## 5. 业务模块

### 5.1 文档管理(`/api/documents`)

完整流程:`上传 → 校验 → 保存文件 → Mineru 解析 → 题库切块(Q:/A: 解析)→ 向量化(Milvus + embedding)→ BM25 索引构建 → 写元数据表`

- 支持格式:`.txt` / `.md` / `.pdf` / `.docx` / `.doc`
- 大小限制:`MAX_UPLOAD_SIZE_MB = 10`
- 状态机:`processing` → `ready` / `failed`
- 支持操作:上传、列表、删除、重新索引、查看切块(题目列表)
- Mineru `flash` 模式免 token(默认);`precision` 模式需 `MINERU_TOKEN`

### 5.2 练习评估(`/api/practice`)

**双层评分设计**:

1. **单题评分(纯算法,不调 LLM)** —— `evaluate_answer`
   - 公式:`0.7 × embedding 余弦相似度 + 0.3 × jieba 关键词覆盖率`
   - 评语:模板按分数档位(优秀/良好/及格/偏弱/不足)+ 命中/未命中关键词动态生成
   - 延迟:**200-700ms**(对比 LLM 评分 3-10s)
   - `model_id` / `thinking` 参数保留但实际忽略(签名兼容)

2. **整体评语(LLM)** —— `generate_session_summary`
   - 触发:答完最后一题后前端自动调用
   - 输入:每题(question / reference / user_answer / score / feedback)
   - 输出:Markdown 三段式(整体表现 / 主要优势 / 待改进方向)
   - 缓存:服务端 `summary` 字段持久化,重复请求直接返回 `cached=true`

**历史与生命周期**:
- 每次练习 = 1 个 `practice_session` + N 条 `practice_questions`
- 用户中途主动退出 → `POST /{session_id}`(DELETE)作废,删除记录
- 练习全部完成 → 标记 `completed_at`,可恢复查看或手动删除

### 5.3 智能对话(`/api/chat`)

- `POST /api/chat/stream` — 流式对话(SSE)
- `POST /api/chat/regenerate` — 重新生成
- `POST /api/chat/recommend` — 题目推荐(基于 query 检索 Top-5)

### 5.4 会话管理(`/api/conversations`)

CRUD 标准接口,排序:`pinned DESC, updated_at DESC`。

## 6. 接口契约摘要

所有路径前缀 `/api`,响应**直接返回业务数据**(无外层 `{code,data,message}` 包裹),错误响应 body 含 `message` 字段。

| 模块 | 接口 |
|------|------|
| 会话 | `GET/POST /conversations` · `GET/PUT/DELETE /conversations/{id}` |
| 模型 | `GET /models` |
| 对话 | `POST /chat/stream`(SSE)· `POST /chat/regenerate`(SSE)· `POST /chat/recommend` |
| 文档 | `POST /documents/upload` · `GET /documents` · `GET /documents/{id}/chunks` · `DELETE /documents/{id}` · `POST /documents/{id}/reindex` |
| 练习 | `POST /practice/start` · `GET /practice/sessions?document_id=` · `POST /practice/{id}/submit` · `GET /practice/{id}` · `GET /practice/{id}/result` · `POST /practice/{id}/summary` · `DELETE /practice/{id}` |

**SSE 事件格式**:

```
event: delta
data: {"content":"增量文本片段"}

event: source
data: {"sources":[{"doc_id":"...","doc_name":"...","chunk_text":"...","score":0.85}]}

event: done
data: {"conversation_id":"...","message_id":"..."}

event: error
data: {"message":"错误描述"}
```

前端类型定义见 [`frontend/src/types/index.ts`](../frontend/src/types/index.ts),后端响应结构需保持一致。

## 7. 记忆管理(详细)

### 7.1 LangGraph Checkpoint 表

LangGraph `SqliteSaver.setup()` 自动创建两张表,用于多轮对话短期记忆持久化:

| 表名 | 作用 | 关键字段 |
|------|------|---------|
| `checkpoints` | checkpoint 主表,存每次快照与元信息 | `thread_id`、`checkpoint_id`、`parent_checkpoint_id`、`checkpoint`(BLOB)、`metadata`(BLOB) |
| `writes` | 增量写入记录,存每个节点的写入内容 | `thread_id`、`checkpoint_id`、`task_id`、`channel`、`value`(BLOB) |

> **注意**:实际表名就是 `checkpoints` / `writes`(不带 `checkpoint_` 前缀)。

### 7.2 删除会话时的清理

`checkpoints` / `writes` 表**无外键约束**,删除 `conversations` 不会级联清理,必须显式删:

```python
# database.py: delete_conversation() 中已实现
for table in ("checkpoints", "writes"):
    try:
        conn.execute(f"DELETE FROM {table} WHERE thread_id = ?", (conv_id,))
    except sqlite3.OperationalError:
        pass  # 表不存在(未初始化 checkpoint),忽略
```

- `messages` 表通过 `ON DELETE CASCADE` 自动级联,无需手动处理
- 删除顺序:先清 checkpoint → 再删 conversations(避免外键检查冲突)

## 8. 配置项速查

完整列表见 [`app/config.py`](app/config.py),主要项:

| 分类 | 项 | 默认值 | 说明 |
|------|------|--------|------|
| LLM | `LLM_PROVIDER` | `aliyun` | `aliyun` / `ollama` |
| LLM | `LLM_TEMPERATURE` | `0.5` | agent 与 query optimizer 共用 |
| Embedding | `EMBEDDING_PROVIDER` | `dashscope` | `dashscope` / `ollama` |
| Milvus | `MILVUS_HOST/PORT` | `127.0.0.1:19530` | standalone |
| Milvus | `MILVUS_VECTOR_DIM` | `1024` | 与 embedding 维度对齐 |
| Milvus | `MILVUS_METRIC_TYPE` | `L2` | L2 / IP / COSINE |
| BM25 | `BM25_INDEX_PATH` | `./bm25_index` | 索引持久化目录 |
| Reranker | `RERANKER_ENABLED` | `true` | 关闭则跳过精排 |
| Reranker | `RERANKER_DEVICE` | `auto` | `auto` 自动检测 CUDA |
| 检索 | `DENSE_TOP_N` / `SPARSE_TOP_N` | `20` / `20` | 各路召回数 |
| 检索 | `HYBRID_TOP_N` | `20` | RRF 融合后送重排序数 |
| 检索 | `RERANK_TOP_K` | `5` | 重排序后最终返回数 |
| 检索 | `RRF_K` | `60` | RRF 融合常数 |
| 检索 | `SIMILARITY_THRESHOLD` | `0.3` | 相似度过滤阈值 |
| 查询优化 | `QUERY_REWRITE_ENABLED` | `false` | 查询重写 |
| 查询优化 | `QUERY_DECOMPOSE_ENABLED` | `false` | 问题拆分 |
| 查询优化 | `HYDE_ENABLED` | `false` | HyDE 虚构文档嵌入 |
| 文档 | `MAX_UPLOAD_SIZE_MB` | `10` | 单文件大小上限 |
| 文档 | `MINERU_MODE` | `flash` | `flash` / `precision` |
| CORS | `FRONTEND_ORIGIN` | `http://localhost:3000` | 多个用逗号分隔 |

## 9. 验证

### 9.1 验证跨请求记忆

```bash
curl -N -X POST http://localhost:8080/api/chat/stream \
  -H "Content-Type: application/json" \
  -d "{\"message\":\"我叫小明\",\"model\":\"qwen3-max\",\"thinking\":false}"

curl -N -X POST http://localhost:8080/api/chat/stream \
  -H "Content-Type: application/json" \
  -d "{\"conversation_id\":\"<上一步id>\",\"message\":\"我叫什么名字\",\"model\":\"qwen3-max\",\"thinking\":false}"
```

预期:agent 基于上下文回答"小明"。

### 9.2 验证 RAG 检索

上传一份文档后,问"刚才上传的文档讲了什么",agent 应自动调用 `retrieve_documents` 工具,回复附带 `source` 事件(引用来源)。

### 9.3 验证练习评估

上传一份 `Q: / A:` 格式文本 → 进入"练习评估"页 → 选文档 → 开始练习 → 答题 → 查看分数与评语。

## 10. 备注

- 首次启动会在 `db/` 自动创建 `agent.db`(sqlite,含 checkpoint 表 + 元数据表)
- 切换 `EMBEDDING_PROVIDER` 时,需确保 Milvus collection 维度与实际 embedding 维度一致;维度变更需删除重建 collection
- Reranker 模型首次启动会自动从 HF 下载(若 `RERANKER_CACHE_DIR` 目录无缓存);离线环境请提前下载到本地
- 前端类型定义见 `frontend/src/types/index.ts`,后端响应结构需与之保持一致
- 完整开发规范见 [AGENTS.md](../AGENTS.md)
