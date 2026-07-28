# Agent Web

## 1. 项目简介

Agent 网页前端,模仿 DeepSeek 网页端,提供 AI 对话界面。基于 Vue 3 + Vite + TypeScript 构建,支持会话管理、流式对话(SSE)、Markdown 渲染与代码高亮。

前端通过 Vite proxy 转发 `/api` 前缀请求到 FastAPI 后端(`VITE_BACKEND_URL`),后端启动后即可联通真实服务。

## 2. 技术栈

- Vue 3(`<script setup>` SFC)
- Vite
- TypeScript
- Pinia(状态管理)
- Vue Router(路由)
- axios(HTTP 请求)
- markdown-it(Markdown 渲染)
- highlight.js(代码高亮)

## 3. 目录结构

```text
src/
├── assets/                     # 静态资源(logo、插画等)
│   ├── hero.png
│   ├── vite.svg
│   └── vue.svg
├── components/                 # 通用组件与布局组件
│   ├── AppLayout.vue           # 应用整体布局(侧边栏 + 主区域)
│   ├── ChatHeader.vue          # 顶部标题栏
│   ├── ChatInput.vue           # 底部输入框(模型选择、思考开关、发送按钮)
│   ├── ConversationSidebar.vue # 左侧会话列表
│   ├── MessageItem.vue         # 单条消息渲染(Markdown / 代码高亮)
│   └── MessageList.vue         # 消息列表容器
├── router/
│   └── index.ts                # 路由配置
├── services/                   # 接口层
│   ├── api.ts                  # 真实接口实现(对接 FastAPI 后端)
│   ├── http.ts                 # axios 实例与拦截器(baseURL、统一解包 data)
│   ├── index.ts                # 对外统一导出 chatApi(= realApi)
│   └── sse.ts                  # SSE 流式请求封装(fetch + ReadableStream)
├── stores/
│   └── chat.ts                 # Pinia 会话状态管理
├── types/
│   └── index.ts                # 全局类型定义
├── utils/
│   └── id.ts                   # 工具函数(id 生成等)
├── views/
│   └── ChatView.vue            # 主对话页
├── App.vue                     # 根组件
├── config.ts                   # 全局配置常量(品牌名、版本号、UI 文案等)
├── main.ts                     # 入口文件
└── style.css                   # 全局样式
```

## 4. 快速开始

**环境要求**

- Node.js 18+

**安装依赖**

```bash
npm install
```

**开发模式**

```bash
npm run dev
```

启动后访问 http://localhost:3000

**构建生产产物**

```bash
npm run build
```

**预览构建产物**

```bash
npm run preview
```

## 5. 环境变量

环境变量配置文件为 `.env.development`:

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `VITE_API_BASE` | `/api` | 接口基础路径 |
| `VITE_BACKEND_URL` | `http://127.0.0.1:8080` | 后端地址(Vite proxy target),迁移后端端口/主机时修改此项 |

`.env.development` 当前内容:

```env
VITE_API_BASE=/api
VITE_BACKEND_URL=http://127.0.0.1:8080
```

开发时 `/api` 前缀通过 Vite proxy 转发到 `VITE_BACKEND_URL`:

```ts
server: {
  port: 3000,
  proxy: {
    '/api': {
      target: env.VITE_BACKEND_URL || 'http://127.0.0.1:8080',
      changeOrigin: true,
    },
  },
}
```

## 6. 全局配置常量

品牌名、版本号、UI 文案、错误消息等常量集中在 [src/config.ts](src/config.ts) 管理,避免硬编码散落各组件:

| 常量 / 函数 | 说明 |
|------|------|
| `APP_NAME` / `APP_SHORT_NAME` | 应用名称与缩写 |
| `APP_VERSION` | 版本号(取自 package.json) |
| `ASSISTANT_AVATAR_TEXT` | assistant 头像文字 |
| `WELCOME_TITLE` / `WELCOME_SUBTITLE` | 空会话欢迎语 |
| `COPY_FEEDBACK_MS` | 复制操作反馈显示时长 |
| `HTTP_TIMEOUT_MS` | HTTP 请求超时时间 |
| `ABORT_REASON` | SSE 中断信号标识 |
| `formatErrorMessage(msg)` | 格式化错误消息为展示文本 |
| `TIME_GROUP_TODAY` / `TIME_GROUP_YESTERDAY` / `TIME_GROUP_RECENT` / `TIME_GROUP_EARLIER` | 会话列表时间分组标签 |
| `TIME_GROUP_ORDER` | 时间分组顺序(用于初始化分组 key) |
| `ONE_DAY_MS` | 一天的毫秒数(用于时间分组计算) |
| `RECENT_DAYS_THRESHOLD` | "最近"分组的阈值天数 |
| `HTTP_ERROR_DEFAULT` / `HTTP_ERROR_TIMEOUT` / `HTTP_ERROR_NO_RESPONSE` | HTTP 拦截器错误消息文案 |
| `AXIOS_ERRCODE_TIMEOUT` | axios 超时错误码 `ECONNABORTED` |
| `httpStatusError(status)` | HTTP 状态码错误消息模板 |
| `SSE_ERROR_NETWORK` / `SSE_ERROR_READ` / `SSE_ERROR_UNKNOWN` | SSE 错误消息文案 |
| `sseRequestError(status)` | SSE 流式请求失败消息模板 |

接口路径集中在 [src/services/api.ts](src/services/api.ts) 的 `ENDPOINTS` 常量对象管理。

## 7. 后端接口契约

> 以下接口供后端(FastAPI + LangChain)实现参考。所有路径前缀为 `/api`(即前端 `baseURL`),后端路由需挂载在 `/api` 下。

**重要:响应格式约定**

- axios 响应拦截器(`src/services/http.ts`)已统一解包 `response.data`,**后端应直接返回业务数据本身**(对象或数组),不要再用 `{ code, data, message }` 之类的外层包裹。
- 错误响应(4xx / 5xx)的 body 应包含 `message` 字段,前端会读取该字段作为错误提示:`{ "message": "错误描述" }`。
- 流式接口(`POST /api/chat/stream`、`POST /api/chat/regenerate`)不走 axios,前端通过 `fetch` + `ReadableStream` 直接解析 SSE,详见下方说明。

### 接口清单

| 方法 | 路径 | 说明 | 前端调用(`chatApi.*`) |
|------|------|------|------|
| GET | `/api/conversations` | 获取会话列表 | `listConversations()` |
| POST | `/api/conversations` | 新建会话 | `createConversation(title?)` |
| GET | `/api/conversations/{id}` | 获取会话详情(含消息) | `getConversation(id)` |
| PUT | `/api/conversations/{id}` | 更新会话(重命名/置顶) | `updateConversation(id, {title?, pinned?})` |
| DELETE | `/api/conversations/{id}` | 删除会话 | `deleteConversation(id)` |
| GET | `/api/models` | 获取可用模型列表 | `listModels()` |
| POST | `/api/chat/stream` | 流式对话(SSE) | `streamChat(req, handlers, signal?)` |
| POST | `/api/chat/regenerate` | 重新生成(SSE) | `regenerate(req, handlers, signal?)` |

### GET /api/conversations

获取会话列表。后端按 `pinned DESC, updated_at DESC` 排序(置顶在前,然后按更新时间倒序)。

**响应** `200 OK`

```json
[
  {
    "id": "string",
    "title": "string",
    "created_at": "ISO8601",
    "updated_at": "ISO8601",
    "pinned": false
  }
]
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | string | 会话唯一标识 |
| `title` | string | 会话标题 |
| `created_at` | string | 创建时间(ISO 8601) |
| `updated_at` | string | 最后更新时间(ISO 8601) |
| `pinned` | boolean | 是否置顶 |

**前端用法**

```ts
// 加载会话列表(应用初始化时调用)
const list = await chatApi.listConversations()
// list 已按 pinned DESC, updated_at DESC 排序,直接赋值即可
```

### POST /api/conversations

新建会话。

**请求体**

```json
{
  "title": "string?"
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `title` | string? | 可选,缺省时后端使用"新对话" |

**响应** `200 OK`

```json
{
  "id": "string",
  "title": "string",
  "created_at": "ISO8601",
  "updated_at": "ISO8601",
  "pinned": false
}
```

**前端用法**

```ts
// 用户点击"新建会话"按钮时调用
// 注意:必须用后端返回的真实 id,不能用前端本地生成的 id
const conv = await chatApi.createConversation()
// 将 conv 插入会话列表头部,并切换为当前会话
```

### GET /api/conversations/{id}

获取会话详情(含消息列表)。

**路径参数**

| 参数 | 类型 | 说明 |
|------|------|------|
| `id` | string | 会话 ID |

**响应** `200 OK`

```json
{
  "id": "string",
  "title": "string",
  "created_at": "ISO8601",
  "updated_at": "ISO8601",
  "pinned": false,
  "messages": [
    {
      "id": "string",
      "role": "user|assistant|system",
      "content": "string",
      "created_at": "ISO8601"
    }
  ]
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `messages[].id` | string | 消息唯一标识 |
| `messages[].role` | string | 消息角色:`user` / `assistant` / `system` |
| `messages[].content` | string | 消息文本内容 |
| `messages[].created_at` | string | 消息创建时间(ISO 8601) |

> 说明:前端 `Message` 类型中还有一个可选的 `streaming` 字段,仅用于前端运行时标记流式生成状态,后端无需返回。

**前端用法**

```ts
// 用户切换会话时调用,加载该会话的历史消息
const detail = await chatApi.getConversation(id)
messages.value = detail.messages
```

### PUT /api/conversations/{id}

更新会话(重命名 / 置顶)。`title` 与 `pinned` 均为可选,只传需要更新的字段。

**路径参数**

| 参数 | 类型 | 说明 |
|------|------|------|
| `id` | string | 会话 ID |

**请求体**

```json
{
  "title": "string?",
  "pinned": true
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `title` | string? | 新标题,传则更新 |
| `pinned` | boolean? | 是否置顶,传则更新 |

**响应** `200 OK`(返回更新后的完整会话对象)

```json
{
  "id": "string",
  "title": "string",
  "created_at": "ISO8601",
  "updated_at": "ISO8601",
  "pinned": true
}
```

**前端用法**

```ts
// 重命名会话
await chatApi.updateConversation(id, { title: '新标题' })

// 置顶/取消置顶会话
await chatApi.updateConversation(id, { pinned: true })
// 置顶后需重新加载会话列表以获取后端排序结果
await chatApi.listConversations()
```

### DELETE /api/conversations/{id}

删除会话(级联删除其所有消息)。

**路径参数**

| 参数 | 类型 | 说明 |
|------|------|------|
| `id` | string | 会话 ID |

**响应** `204 No Content`(无响应体)

**前端用法**

```ts
// 用户确认删除后调用
await chatApi.deleteConversation(id)
// 从本地会话列表移除,若删除的是当前会话则切换到列表第一项
```

### GET /api/models

获取可用模型列表。

**响应** `200 OK`

```json
[
  {
    "id": "string",
    "name": "string"
  }
]
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | string | 模型 ID(作为 `chat/stream` 请求的 `model` 字段) |
| `name` | string | 模型展示名称 |

**前端用法**

```ts
// 应用初始化时加载模型列表,填充顶部模型选择下拉框
const models = await chatApi.listModels()
// 用户选择模型后,store.currentModel 即作为后续 streamChat 请求的 model 字段
```

### POST /api/chat/stream

流式对话(SSE)。前端通过 `fetch` + `ReadableStream` 解析,**不走 axios**。

**请求体**

```json
{
  "conversation_id": "string?",
  "message": "string",
  "model": "string",
  "thinking": true
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `conversation_id` | string? | 会话 ID。为空时后端自动新建会话,并通过 `done` 事件回传新会话 ID |
| `message` | string | 用户输入内容 |
| `model` | string | 模型 ID(取自 `/api/models`) |
| `thinking` | boolean | 是否开启深度思考模式 |

**响应** `Content-Type: text/event-stream`,逐行发送 SSE 事件,事件块之间以空行(`\n\n`)分隔。事件格式:

```
event: delta
data: {"content":"增量文本片段"}

event: done
data: {"conversation_id":"string","message_id":"string"}

event: error
data: {"message":"错误描述"}
```

| 事件 | data 结构 | 说明 |
|------|-----------|------|
| `delta` | `{ "content": "string" }` | 增量文本片段,可多次发送 |
| `done` | `{ "conversation_id"?: "string", "message_id"?: "string" }` | 标记流式结束;两个字段均为可选 |
| `error` | `{ "message": "string" }` | 出错时发送 |

> 前端解析逻辑见 `src/services/sse.ts`:`delta` 可多次发送,每携带一段增量文本;收到 `done` 后结束;收到 `error` 表示出错。`conversation_id` 在首轮对话(未传 ID)时用于回传新建会话的 ID。

**前端用法**

```ts
// 发送消息并流式接收回复
// 注意:实际调用方应使用 chatApi.streamChat,这里仅为说明 handlers 用法
import { ABORT_REASON } from '../config'

await chatApi.streamChat(
  {
    conversation_id: currentConversationId,  // 可选,为空时后端新建会话
    message: '你好',
    model: 'qwen3.7-plus',
    thinking: false,
  },
  {
    onDelta: (content) => {
      // 追加增量文本到 assistant 占位消息
      appendAssistantChunk(placeholderId, content)
    },
    onDone: (data) => {
      // 首轮对话时用 data.conversation_id 更新当前会话
      if (data.conversation_id) currentConversationId = data.conversation_id
      finishAssistant(placeholderId)
    },
    onError: (msg) => {
      // ABORT_REASON 表示用户主动停止;其他为后端错误
      if (msg !== ABORT_REASON) showError(msg)
    },
  },
  abortController.signal,  // 传入 AbortSignal 以支持中途停止
)
```

### POST /api/chat/regenerate

重新生成最后一条助手回复(SSE)。响应格式同 `/api/chat/stream`。

后端流程:删除最后一条 assistant 消息 → 重置该会话 checkpoint → 用完整历史重新驱动 agent 流式生成。

**请求体**

```json
{
  "conversation_id": "string",
  "model": "string",
  "thinking": true
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `conversation_id` | string | 会话 ID,**必填** |
| `model` | string | 模型 ID |
| `thinking` | boolean | 是否开启思考模式 |

**响应** `Content-Type: text/event-stream`,事件格式同 `/api/chat/stream`。

**前端用法**

```ts
// 用户点击"重新生成"按钮
await chatApi.regenerate(
  {
    conversation_id: currentConversationId,  // 必填
    model: currentModel,
    thinking: thinkingEnabled,
  },
  handlers,  // 同 streamChat 的 handlers
  abortController.signal,
)
```

## 8. 后端实现指引

- **推荐技术栈**:Python FastAPI + LangChain。可参考项目根目录 `chef/main.py` 中已有的 LangChain agent 用法。
- **端口**:后端监听 `8080`,与前端 `vite.config.ts` 中的 proxy 目标一致。
- **CORS**:需开启 CORS 允许 `http://localhost:3000`(经 Vite proxy 转发时同源,但直连场景下需要)。
- **路由前缀**:所有接口挂载在 `/api` 前缀下。
- **流式接口**:建议使用 FastAPI 的 `StreamingResponse` 返回 SSE 格式,后端通过 LangChain 的 `agent.stream` / `chain.stream` 逐步产出 token,按 `event: delta\ndata: {...}\n\n` 格式推送。
- **响应格式**:直接返回业务数据,勿外层包裹;错误响应 body 含 `message` 字段。
- **联通方式**:后端实现完成后,确保 `.env.development` 中 `VITE_BACKEND_URL` 指向后端地址(默认 `http://127.0.0.1:8000`),启动 `npm run dev` 即可通过 Vite proxy 转发 `/api` 请求到后端。

## 9. 备注

- 前端已定义全部类型(`src/types/index.ts`),后端响应结构请与之保持一致。
- 日期字段(`created_at` / `updated_at`)统一使用 ISO 8601 字符串。
- 接口契约以上文为准;如后续调整,请同步更新本文档与 `src/services/api.ts`、`src/services/sse.ts`、`src/types/index.ts`。
