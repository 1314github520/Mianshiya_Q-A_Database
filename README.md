# 面试鸭问答库项目开发规则

> 本文档约束 AI Agent 在整个项目开发过程中的行为,确保架构一致、代码风格统一、质量可控。
> AI 在每次开始任务前**必须先阅读本文档**,并严格遵守其中的约定。

---

## 一、项目定位

### 1.1 项目目标

构建一个基于 RAG(检索增强生成)的「面试鸭问答库」Agent 问答系统,核心场景是**私有题库**:
- 用户上传文档(PDF/Word/TXT/Markdown)→ 自动解析为题库(每题一个 chunk)
- 用户提问时,基于向量 + 关键词混合检索相关题目,LLM 生成带引用来源的回答
- 用户可基于题库进行"练习评估":随机抽题 → 答题 → 单题纯算法评分 → 整体 LLM 评语

### 1.2 三大业务模块

| 模块 | 路径 | 核心能力 |
|------|------|---------|
| 智能对话 | `/` + `/chat` | RAG 流式对话、重新生成、题目推荐、多轮记忆 |
| 文档管理 | `/documents` | 多格式上传、Mineru 解析、题库切块、增删/重索引 |
| 练习评估 | `/practice` | 随机抽题、单题纯算法评分、整体 LLM 评语、历史管理 |

### 1.3 核心能力

- 文档上传与多格式解析(Mineru flash/precision 两种模式)
- 题库切块:Q:/A: 格式解析,每题一个 chunk
- 混合检索:Milvus 稠密 + BM25 稀疏 + RRF 融合 + CrossEncoder 重排序
- RAG 工具化:检索封装为 LangChain `@tool`,LLM 自主决定是否调用
- 多轮对话与短期记忆(SqliteSaver checkpoint)
- 流式响应(SSE)+ 引用来源可视化
- 练习评估:单题纯算法(embedding + jieba 关键词)+ 整体 LLM 评语

---

## 二、技术栈(实际已采用)

### 2.1 后端

| 组件 | 技术 | 备注 |
|------|------|------|
| Web 框架 | FastAPI ≥ 0.110 | 端口 8080 |
| ASGI 服务器 | Uvicorn ≥ 0.27 | |
| AI 框架 | LangChain + LangGraph | ReAct agent + 工具调用 |
| LangGraph Checkpointer | langgraph-checkpoint-sqlite | SqliteSaver |
| LLM 提供方 | 阿里云百炼(OpenAI 兼容)/ 本地 Ollama | `.env` 切换 `LLM_PROVIDER` |
| Embedding | DashScope `text-embedding-v3` / Ollama | `EMBEDDING_PROVIDER` 切换 |
| 向量库 | Milvus(standalone) | `127.0.0.1:19530` |
| 稀疏检索 | BM25(`bm25s` + `jieba`) | 索引持久化到 `bm25_index/` |
| 重排序 | CrossEncoder `Qwen3-Reranker-0.6B` | 本地推理,自动检测 CUDA/CPU |
| 文档解析 | Mineru | flash(免 token)/ precision(需 token) |
| 关系库 | SQLite | 单一 db 文件存元数据 + checkpoint |
| 数据校验 | Pydantic v2 | |
| 配置管理 | pydantic-settings + .env | `Settings` 类显式声明所有变量 |
| 中文分词 | jieba | 用于 BM25 与练习评估关键词抽取 |

### 2.2 前端

| 组件 | 技术 |
|------|------|
| 框架 | Vue 3(`<script setup>` SFC) |
| 构建工具 | Vite ≥ 5.0 |
| 语言 | TypeScript ≥ 5.3 |
| 状态管理 | Pinia ≥ 2.1(按业务域拆 3 个 store) |
| 路由 | Vue Router ≥ 4.2 |
| HTTP 请求 | axios ≥ 1.6 + fetch(用于 SSE) |
| 图标 | lucide-vue-next |
| Markdown | 自研轻量渲染器(`utils/markdown.ts`) |
| 工具 | Element Plus 图标、按需引入 |

---

## 三、目录结构(已对齐实际)

### 3.1 项目根

```
agents/
├── backend/                   # 后端(FastAPI)
├── frontend/                  # 前端(Vue 3)
├── docs/                      # 项目文档(可选)
├── AGENTS.md                  # 本文件:开发规则
└── .gitignore
```

### 3.2 后端

```
backend/
├── app/
│   ├── main.py                # FastAPI 入口(lifespan + CORS + 路由 + 异常处理)
│   ├── config.py              # Settings + 模块级常量(MODELS/SUMMARY_*)
│   ├── database.py            # sqlite + 元数据表 CRUD + 迁移
│   ├── schemas/               # Pydantic(按业务域拆分)
│   ├── routers/               # 路由层(只做参数校验 + 调 service)
│   ├── services/              # 业务层(同步实现)
│   ├── rag/                   # RAG 组件(检索流水线各环节)
│   ├── core/                  # 核心组件(单例与工厂)
│   └── utils/                 # 工具函数
├── bm25_index/                # BM25 索引持久化
├── db/                        # SQLite db 文件
├── uploads/                   # 上传文件
├── models/                    # 默认 Reranker 缓存目录
├── .env
├── requirements.txt
└── README.md
```

### 3.3 前端

```
frontend/
├── src/
│   ├── assets/                # 静态资源
│   ├── components/            # 组件(按业务域拆子目录)
│   │   ├── chat/              #   - RecommendList / SourceItem / SourceList
│   │   ├── common/            #   - ConfirmDialog / GlobalToast
│   │   ├── document/          #   - DocumentDetail/Item/List/Uploader
│   │   └── practice/          #   - DocumentSelector / QuestionCard / SessionSummary
│   │   + AppLayout / ChatHeader / ChatInput / ConversationSidebar / MessageItem / MessageList
│   ├── router/index.ts        # 路由(/, /documents, /practice)
│   ├── services/              # 接口层
│   │   ├── http.ts            # axios 实例 + 拦截器
│   │   ├── api.ts             # 会话 / 对话接口
│   │   ├── document.ts        # 文档接口
│   │   ├── practice.ts        # 练习接口
│   │   ├── sse.ts             # SSE 流式请求
│   │   └── index.ts           # 聚合导出
│   ├── stores/                # Pinia
│   │   ├── chat.ts
│   │   ├── document.ts
│   │   └── practice.ts        # 5 段状态机:idle/starting/answering/submitting/done
│   ├── types/index.ts         # 全局类型(与后端响应保持一致)
│   ├── utils/                 # 工具函数(markdown/format/id/clipboard)
│   ├── views/                 # 页面
│   │   ├── ChatView.vue
│   │   ├── DocumentsView.vue
│   │   └── PracticeView.vue
│   ├── App.vue
│   ├── main.ts
│   ├── config.ts              # 全局配置常量
│   └── style.css
├── public/
├── .env.development
└── package.json
```

---

## 四、后端开发规范

### 4.1 分层架构(严格遵守)

```
Router (路由层)  →  Service (业务层)  →  RAG 组件 / ORM (数据层)
     ↓                  ↓
  Schema 校验        核心组件 / Utils
```

- **Router 层**:只做参数校验、调用 Service、返回响应;**不写业务逻辑**;**不捕获异常**(全局处理器接管)
- **Service 层**:业务逻辑核心;同步实现;阻塞操作由路由层 `asyncio.to_thread` 调度
- **RAG 组件 / ORM**:无状态或单例;通过 `container.py` 注入

### 4.2 路由规范

```python
# routers/practice.py
from fastapi import APIRouter, Body
from ..schemas import practice as schema
from ..services import practice_service

router = APIRouter(prefix="/api/practice", tags=["practice"])

@router.post("/start", response_model=schema.PracticeStartOut)
async def start_practice(payload: schema.PracticeStartIn = Body(...)):
    return practice_service.start_practice(
        document_id=payload.document_id,
        question_count=payload.question_count,
    )
```

**规则**:
- 所有路由统一 `/api` 前缀
- RESTful 风格:GET 查询、POST 创建、PUT 更新、DELETE 删除
- 路由函数 `async def`(阻塞操作内部 `asyncio.to_thread` 调度)
- 每个路由必须有 docstring
- `response_model` 必须显式声明
- SSE 路由返回 `StreamingResponse`,不声明 `response_model`
- 路径参数 vs 字面量冲突:更具体的路径(如 `/sessions`)必须注册在 `/{id}` 之前

### 4.3 Service 层规范

```python
# services/document_service.py
class DocumentService:
    """文档管理服务:上传、解析、切块、向量化、检索。"""

    @staticmethod
    def upload(file_content: bytes, original_name: str, ...) -> dict:
        """上传文档:解析 → 切块 → 向量化 → 存储。"""
        ...
```

**规则**:
- Service 类用 `@staticmethod`(无状态)
- 同步实现;异步化由路由层负责
- 抛出业务异常(`NotFoundException` / `ValidationError` / `RAGError` 等)
- 复杂逻辑分步骤并加中文注释
- 数据库写入要先持久化用户输入,再处理后续业务(避免失败时数据丢失)

### 4.4 RAG 组件规范

#### 文档解析(`mineru_loader.py`)
- 解析器:Mineru,支持 `flash`(免 token,默认)/ `precision`(需 token)
- 支持格式:`.txt` / `.md` 直接读取;.pdf` / `.docx` / `.doc` 经 Mineru
- 输出:Markdown 文本

#### 题库切块(`question_parser.py`)
- 策略:正则解析 `Q: ...\nA: ...` 格式,每道题一个 chunk
- chunk 结构:`{chunk_id, text("Q:..\nA:.."), question, answer, chunk_index}`
- 切块失败/无 Q: 标记 → 跳过,不进入向量库

#### 向量存储(`vectorstore.py`)
- Milvus standalone,`127.0.0.1:19530`
- 认证可选:本地默认无认证
- Schema:显式定义所有字段,关闭 `dynamic_field`
- 距离度量 `L2`,`score = 1 - distance`,clamp `[0, 1]`
- 向量维度按 `EMBEDDING_PROVIDER` 动态选择

#### 稀疏检索(`sparse_retriever.py`)
- `bm25s` + `jieba` 分词
- 索引持久化到 `bm25_index/`
- 增删文档时**增量更新**索引(避免全量重建)

#### 混合检索(`hybrid_retriever.py`)
- 多路召回:稠密 + 稀疏
- 融合算法:RRF(`score = Σ 1/(k + rank)`,k=60)
- 融合后 Top-N 送入重排序

#### 重排序(`reranker.py`)
- 模型:`Qwen/Qwen3-Reranker-0.6B`
- 框架:sentence-transformers `CrossEncoder`
- 设备:`auto` 自动检测 CUDA → CPU
- 批量推理 `batch_size=8`
- 模型缓存目录:`.env` 中 `RERANKER_CACHE_DIR`,空时默认 `backend/models/reranker`
- 首次启动自动从 HF 下载;离线环境需预下载

#### 查询优化(`query_optimizer.py`)
- 查询重写 / 问题拆分 / HyDE,**默认全关**
- 通过 `.env` 中 `QUERY_*_ENABLED` 控制

#### 检索流水线

```
用户查询
   → ① 查询优化(可选)
   → ② 混合检索(稠密 + 稀疏 + RRF)
   → ③ CrossEncoder 重排序
   → ④ 相似度过滤(SIMILARITY_THRESHOLD)
   → 返回 JSON: {context, sources, retrieved}
```

### 4.5 数据库规范

- **开发**:SQLite,文件存于 `backend/db/`
- 表名复数(`documents` / `conversations` / `chunks` / `practice_sessions` / `practice_questions`)
- 字段名 `snake_case`
- 所有表必须有 `id`(UUID 字符串)、`created_at`、`updated_at`
- 字段增改用 `ALTER TABLE ADD COLUMN` **幂等迁移**(捕获 "duplicate column" 异常忽略)

#### 4.5.1 LangGraph Checkpoint 表清理(重要)

LangGraph `SqliteSaver.setup()` 创建两张表:

| 表名 | 作用 |
|------|------|
| `checkpoints` | 主表,存每次 checkpoint 快照 |
| `writes` | 增量写入记录 |

**注意**:实际表名就是 `checkpoints` / `writes`(不带 `checkpoint_` 前缀)。

**关键约束**:
- `thread_id = conversation_id`
- 两张表**无外键约束**,不会随 `conversations` 删除而级联清理
- **删除会话时必须显式清理**,否则会残留短期记忆

```python
# database.py: delete_conversation() 中已实现
for table in ("checkpoints", "writes"):
    try:
        conn.execute(f"DELETE FROM {table} WHERE thread_id = ?", (conv_id,))
    except sqlite3.OperationalError:
        pass
```

- `messages` 表通过 `ON DELETE CASCADE` 自动级联
- 删除顺序:先清 checkpoint → 再删 conversations

### 4.6 错误处理规范

```python
# core/exceptions.py
class AppException(Exception):
    def __init__(self, message: str, code: str = "INTERNAL_ERROR", status: int = 500):
        self.message = message
        self.code = code
        self.status = status

class NotFoundException(AppException):
    def __init__(self, resource: str, id: str):
        super().__init__(f"{resource}不存在: {id}", code="NOT_FOUND", status=404)
```

**规则**:
- 业务异常继承 `AppException`,定义明确的 `code` 和 `status`
- 全局异常处理器统一返回:`{code, message, detail}`
- **禁止**在 Router 层用 try/except 吞掉异常

### 4.7 配置管理规范

- 所有配置通过 `pydantic-settings` 管理,`Settings` 类**显式声明所有 .env 变量**(避免 `extra_forbidden`)
- **禁止**在代码中硬编码配置值(URL/端口/密钥)
- `.env` 不提交到 git
- 配置分类:LLM / Embedding / Milvus / BM25 / Reranker / 检索参数 / 文档 / CORS

### 4.8 SSE 流式响应规范

```python
# utils/sse.py
def sse_delta(content: str) -> str:
    return f"event: delta\ndata: {json.dumps({'content': content}, ensure_ascii=False)}\n\n"
```

| 事件 | data 结构 | 说明 |
|------|-----------|------|
| `delta` | `{"content": "string"}` | 增量文本片段 |
| `source` | `{"sources": [...]}` | 引用来源(仅检索时下发) |
| `done` | `{"conversation_id": "string", "message_id": "string"}` | 流式结束 |
| `error` | `{"message": "string"}` | 错误 |

**SSE 响应头**(必加):
```
Cache-Control: no-cache
X-Accel-Buffering: no
Connection: keep-alive
```

### 4.9 日志规范

- Python 标准 `logging`
- 关键操作必须记录:文档上传/切块/检索/LLM 调用/embedding 调用
- **禁止**记录 API Key 等敏感信息

---

## 五、前端开发规范

### 5.1 组件规范

- `<script setup lang="ts">` 语法
- 组件名 PascalCase
- Props 必须声明类型 + withDefaults
- Emits 必须声明类型

### 5.2 状态管理规范

- Pinia 的 `defineStore` + Composition API 风格
- Store 按业务域拆分(chat / document / **practice 含 5 段状态机**)
- State 用 `ref`,Getters 用 `computed`,Actions 用函数
- 异步操作必须处理 `loading` 和 `error` 状态

**练习状态机**(`stores/practice.ts`):

```
idle → starting → answering → submitting → done
                                              ↓ (用户重置)
                                             idle
                     ↓ (用户主动退出,未完成)
                    discard
```

- `starting` → `answering`:抽题成功
- `answering` → `submitting`:提交单题
- `submitting` → `answering`:本题评分完成
- `answering` → `done`:最后一题答完
- `discard`:未完成时主动退出,删除会话记录

### 5.3 API 调用规范

- 接口集中在 `src/services/`,按业务域拆文件
- 使用 axios 实例与拦截器,统一解包 `response.data`
- 路径定义为常量对象 `ENDPOINTS`
- TypeScript 类型与后端响应保持一致

**特别注意**:
- `ENDPOINTS` 路径**不要**带 `/api` 前缀(axios `baseURL` 已包含),否则会出现 `/api/api/...` 404
- SSE 流式接口不走 axios,用 `fetch` + `ReadableStream`,封装在 `sse.ts`

### 5.4 流式响应处理

- `fetch` + `ReadableStream` 解析 SSE
- 支持 `AbortSignal` 中断
- `delta` 可多次;`done` 结束;`error` 出错

### 5.5 UI 设计规范

- 整体风格:简洁现代,参考 DeepSeek / ChatGPT
- 配色:主色调用品牌色,背景中性色
- 字体:系统字体栈,正文 14px,标题 16-20px
- 间距:8px 网格(8 / 16 / 24 / 32)
- 圆角:卡片 8px,按钮 6px
- 滚动条:4px 细半透明圆角,hover 加深
- 响应式:桌面端为主,移动端可用
- **UI 文案与错误消息全部走常量**,禁止硬编码

### 5.6 全局常量

集中在 `src/config.ts`:
- 品牌名 / 版本号 / 头像文字
- 欢迎语 / 错误消息 / 时间分组标签
- HTTP / SSE 错误模板

接口路径集中在各 `services/*.ts` 的 `ENDPOINTS` 常量对象。

---

## 六、业务模块规范

### 6.1 文档管理(已实现)

- 上传:`POST /api/documents/upload`(multipart)
- 列表:`GET /api/documents`(按 created_at DESC)
- 切块:`GET /api/documents/{id}/chunks`(题库结构化)
- 删除:`DELETE /api/documents/{id}`(级联清理向量 + BM25 + 文件)
- 重索引:`POST /api/documents/{id}/reindex`

### 6.2 智能对话(已实现)

- 流式:`POST /api/chat/stream`(SSE)
- 重新生成:`POST /api/chat/regenerate`(SSE)
- 推荐:`POST /api/chat/recommend`

**RAG 工具化**:检索封装为 LangChain `@tool`,LLM 自主决定是否调用,通用问题零检索延迟。

### 6.3 练习评估(已实现,核心特性)

#### 6.3.1 双层评分

**单题评分(纯算法,不调 LLM)**:
- 公式:`score = 0.7 × embedding 余弦相似度 + 0.3 × jieba 关键词覆盖率`
- 评语:模板按分数档位 + 命中/未命中关键词动态生成
- 延迟:**200-700ms**
- `model_id` / `thinking` 参数保留但实际忽略(签名兼容)

**整体评语(LLM)**:
- 触发:最后一题答完
- 输出:Markdown 三段(整体表现 / 主要优势 / 待改进方向)
- 缓存:服务端 `summary` 字段持久化,重复请求直接返回 `cached=true`

#### 6.3.2 接口

| 接口 | 说明 |
|------|------|
| `POST /api/practice/start` | 开始练习(随机抽题) |
| `GET /api/practice/sessions?document_id=` | 历史列表 |
| `POST /api/practice/{id}/submit` | 提交单题答案(纯算法评分) |
| `GET /api/practice/{id}` | 会话详情(恢复用) |
| `GET /api/practice/{id}/result` | 最终结果(含平均分) |
| `POST /api/practice/{id}/summary` | 整体评语(LLM,带缓存) |
| `DELETE /api/practice/{id}` | 作废(用户主动退出) |

---

## 七、接口设计规范

### 7.1 统一响应格式

**成功响应**(直接返回业务数据,不包裹):
```json
{"id": "string", "title": "string"}
```

**错误响应**:
```json
{"code": "NOT_FOUND", "message": "文档不存在", "detail": null}
```

### 7.2 路径与前缀

- 所有接口挂载 `/api` 前缀
- 前端 axios `baseURL = import.meta.env.VITE_API_BASE`(默认 `/api`)

### 7.3 前端 `ENDPOINTS` 规范

```typescript
// ❌ 错误:路径中带 /api 前缀会导致 /api/api/... 404
export const ENDPOINTS = {
  start: '/api/practice/start',  // 错!
}

// ✅ 正确:只写相对路径,axios baseURL 已含 /api
export const ENDPOINTS = {
  start: '/practice/start',
}
```

### 7.4 核心接口清单

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/conversations` | 会话列表 |
| POST | `/api/conversations` | 新建会话 |
| GET | `/api/conversations/{id}` | 会话详情 |
| PUT | `/api/conversations/{id}` | 更新(重命名/置顶) |
| DELETE | `/api/conversations/{id}` | 删除 |
| GET | `/api/models` | 模型列表 |
| POST | `/api/chat/stream` | 流式对话(SSE) |
| POST | `/api/chat/regenerate` | 重新生成(SSE) |
| POST | `/api/chat/recommend` | 题目推荐 |
| POST | `/api/documents/upload` | 上传文档 |
| GET | `/api/documents` | 文档列表 |
| GET | `/api/documents/{id}/chunks` | 文档切块(题目列表) |
| DELETE | `/api/documents/{id}` | 删除文档 |
| POST | `/api/documents/{id}/reindex` | 重新索引 |
| POST | `/api/practice/start` | 开始练习 |
| GET | `/api/practice/sessions` | 历史列表 |
| POST | `/api/practice/{id}/submit` | 提交单题 |
| GET | `/api/practice/{id}` | 会话详情 |
| GET | `/api/practice/{id}/result` | 最终结果 |
| POST | `/api/practice/{id}/summary` | 整体评语 |
| DELETE | `/api/practice/{id}` | 作废 |

---

## 八、编码风格

### 8.1 Python

- 遵循 PEP 8
- 行宽上限:100 字符
- 类型注解:所有函数参数和返回值必须标注
- 字符串:双引号 `"`
- 文档字符串:三双引号 `"""`
- **注释全部用中文**(模块/类/方法/复杂逻辑)

### 8.2 TypeScript / Vue

- 2 空格缩进,单引号 `'`,省略分号
- 组件名 PascalCase,变量名 camelCase,常量名 UPPER_SNAKE_CASE
- 类型名 PascalCase
- **禁止使用 `any`**

### 8.3 注释规范

所有注释用中文,包括:
- 模块级说明
- 类说明
- 方法 docstring(Args / Returns / Raises)
- 复杂逻辑行内注释
- TODO / FIXME 标记

---

## 九、安全规范

### 9.1 敏感信息

- API Key / Token / 密码**禁止硬编码**
- 全部通过环境变量读取
- `.env` **禁止**对外分发
- 日志中**禁止**打印 API Key

### 9.2 文件上传

- 限制类型:`.txt` / `.md` / `.pdf` / `.docx` / `.doc`
- 限制大小:`MAX_UPLOAD_SIZE_MB = 10`
- 文件重命名(UUID)防止路径遍历
- 解析前校验文件头(magic number)

### 9.3 接口安全

- 生产环境关闭 `/docs`
- CORS 白名单(`.env` 中 `FRONTEND_ORIGIN`)
- 用户输入做长度限制与转义

---

## 十、AI Agent 行为约束

### 10.1 开发流程

1. **接到任务**:先阅读本文档,理解架构与规范
2. **修改代码前**:阅读相关现有代码,理解上下文
3. **新增功能**:严格遵循目录结构约定,不随意创建文件
4. **修改现有代码**:保持原有风格一致
5. **完成后**:自我检查(类型检查 / lint / 语法)

### 10.2 禁止事项

- ❌ 禁止跨层调用(Router 直接操作 ORM)
- ❌ 禁止在代码中硬编码配置值(URL/端口/密钥/魔法数字)
- ❌ 禁止使用 `any` 类型(TypeScript)
- ❌ 禁止使用 `eval()` / `exec()`
- ❌ 禁止在前端存储敏感信息
- ❌ 禁止创建未在本文档约定的新目录
- ❌ 禁止引入未在技术栈列表中的依赖(除非讨论后确认)
- ❌ 禁止前端 `ENDPOINTS` 路径带 `/api` 前缀(会 404)
- ❌ 禁止删除 LangGraph checkpoint 表时跳过(会记忆残留)
- ❌ 禁止题库评分再调 LLM(已迁移为纯算法)

### 10.3 必须事项

- ✅ 所有函数必须有类型注解(Python)/ 类型声明(TypeScript)
- ✅ 所有公共函数必须有 docstring(中文)
- ✅ 新增接口必须更新 API 文档
- ✅ 新增依赖必须更新 `requirements.txt` / `package.json`
- ✅ 修改配置项必须同步 `Settings` 类
- ✅ 数据库结构变更必须用 `ALTER TABLE` 幂等迁移
- ✅ 前后端类型定义必须保持一致
- ✅ 删除会话时必须同步清理 `checkpoints` / `writes` 表

### 10.4 决策原则

当遇到本文档未约定的情况时,按以下优先级决策:
1. 参考官方文档与最佳实践
2. 保持与项目现有代码风格一致
3. 选择最简单、最可维护的方案
4. 不确定时询问用户,不要擅自决策

---

## 十一、核心配置项(.env)

```env
# ===== 应用 =====
DEBUG=True

# ===== LLM(aliyun 或 ollama) =====
LLM_PROVIDER=aliyun
ALIYUN_API_KEY=
ALIYUN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
DASHSCOPE_API_KEY=
LLM_TEMPERATURE=0.5

# Ollama(LLM_PROVIDER=ollama 时启用)
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_LLM_MODEL=qwen3.5:4b

# ===== Embedding(dashscope 或 ollama) =====
EMBEDDING_PROVIDER=dashscope
EMBEDDING_MODEL=text-embedding-v3
OLLAMA_EMBEDDING_MODEL=qwen3-embedding:0.6b
OLLAMA_EMBEDDING_DIM=1024

# ===== Milvus =====
MILVUS_HOST=127.0.0.1
MILVUS_PORT=19530
MILVUS_COLLECTION=kb_chunks
MILVUS_USER=
MILVUS_PASSWORD=
MILVUS_DB=default
MILVUS_VECTOR_DIM=1024
MILVUS_METRIC_TYPE=L2

# ===== BM25 =====
BM25_INDEX_PATH=./bm25_index

# ===== Reranker =====
RERANKER_ENABLED=true
RERANKER_MODEL=Qwen/Qwen3-Reranker-0.6B
RERANKER_CACHE_DIR=
RERANKER_BATCH_SIZE=8
RERANKER_DEVICE=auto
HF_HUB_OFFLINE=1

# ===== 查询优化(默认全关) =====
QUERY_REWRITE_ENABLED=false
QUERY_DECOMPOSE_ENABLED=false
HYDE_ENABLED=false

# ===== RAG 核心参数 =====
DENSE_TOP_N=20
SPARSE_TOP_N=20
HYBRID_TOP_N=20
RERANK_TOP_K=5
RRF_K=60
SIMILARITY_THRESHOLD=0.3

# ===== 文档 =====
UPLOAD_DIR=./uploads
MAX_UPLOAD_SIZE_MB=10
ALLOWED_EXTENSIONS=[".txt", ".md", ".pdf", ".docx", ".doc"]
MINERU_MODE=flash
MINERU_TOKEN=

# ===== CORS =====
FRONTEND_ORIGIN=http://localhost:3000
```

**安全提示**:正式环境请通过密钥管理服务注入 Key,切勿将含真实 Key 的 `.env` 上传至公开仓库。

### 11.2 前端 `.env.development`

```env
VITE_API_BASE=/api
VITE_BACKEND_URL=http://127.0.0.1:8080
```

---

## 附:开发命令速查

```bash
# ===== 后端(端口 8080) =====
cd backend
.venv\Scripts\activate
uvicorn app.main:app --port 8080
# Swagger: http://127.0.0.1:8080/docs

# ===== 前端(端口 3000) =====
cd frontend
npm install
npm run dev -- --host  # --host 允许所有网络接口访问
# 前端访问:http://localhost:3000
```
