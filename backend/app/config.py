"""配置模块:基于 pydantic-settings 统一管理环境变量与配置项。

所有运行时配置通过 ``settings`` 单例访问(如 ``settings.ALIYUN_API_KEY``)。
敏感信息(API Key/Token)默认值为空字符串,强制从 .env 文件或环境变量读取,
禁止在代码中硬编码真实密钥。

模块级常量仅保留以下两类:
1. 路径计算结果(DB_DIR/DB_PATH)——基于 __file__ 推导,不属于 Settings
2. 静态配置数据(MODELS/SUMMARY_*)——不便放入 .env 的结构化常量
"""

import os

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """应用配置:从 .env 文件与环境变量加载,覆盖 AGENTS.md 4.7 节全部配置项。

    敏感字段(API Key/Token)默认值为空字符串,缺失时业务层应给出明确错误提示,
    而非在代码中硬编码真实密钥。
    """

    # ===== 应用 =====
    DEBUG: bool = True

    # ===== LLM 提供方切换(aliyun 阿里云百炼 | ollama 本地 Ollama) =====
    LLM_PROVIDER: str = "aliyun"  # aliyun | ollama

    # ===== LLM(阿里云百炼 OpenAI 兼容接口,DashScope 复用同一 Key) =====
    ALIYUN_API_KEY: str = ""
    ALIYUN_BASE_URL: str = (
        "https://ws-wrxcscrd22ghoqel.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
    )
    DASHSCOPE_API_KEY: str = ""  # 与 ALIYUN_API_KEY 共用
    # 统一 LLM temperature:agent 主对话与 QueryOptimizer 共用,避免配置漂移
    LLM_TEMPERATURE: float = 0.5

    # ===== LLM(本地 Ollama,LLM_PROVIDER=ollama 时启用) =====
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_LLM_MODEL: str = "qwen3.5:4b"

    # ===== Embedding 提供方切换(dashscope | ollama) =====
    EMBEDDING_PROVIDER: str = "dashscope"  # dashscope | ollama

    # ===== Embedding(DashScope) =====
    EMBEDDING_MODEL: str = "text-embedding-v3"

    # ===== Embedding(本地 Ollama,EMBEDDING_PROVIDER=ollama 时启用) =====
    OLLAMA_EMBEDDING_MODEL: str = "qwen3-embedding:0.6b"
    # 向量维度:与 OllamaEmbeddings 构造时的 dimensions 参数一致
    # 注意:切换 embedding provider 时需同步检查 MILVUS_VECTOR_DIM 是否匹配
    OLLAMA_EMBEDDING_DIM: int = 1024

    # ===== Milvus 向量库(127.0.0.1:19530 standalone) =====
    # 认证为可选项:MILVUS_USER 为空时按无认证连接(本地 standalone 默认无认证)
    MILVUS_HOST: str = "127.0.0.1"
    MILVUS_PORT: int = 19530
    MILVUS_COLLECTION: str = "kb_chunks"
    MILVUS_USER: str = ""
    MILVUS_PASSWORD: str = ""
    MILVUS_DB: str = "default"
    # 向量维度:与 DashScope text-embedding-v3 默认输出维度对齐
    MILVUS_VECTOR_DIM: int = 1024
    # 距离度量类型:L2(欧式距离,越小越相似)、IP(内积,越大越相似)、COSINE
    # 选用 L2,score = 1 - distance
    MILVUS_METRIC_TYPE: str = "L2"

    # ===== BM25 稀疏检索 =====
    BM25_INDEX_PATH: str = "./bm25_index"

    # ===== 重排序(CrossEncoder,本地模型) =====
    # RERANKER_CACHE_DIR 空字符串表示用 BASE_DIR/models/reranker 默认路径,
    # 用户可通过 .env 覆盖为本地模型绝对路径(如 D:\AI\models\reranker),
    # 避免硬编码 Windows 绝对路径导致跨平台部署失败。
    RERANKER_ENABLED: bool = True
    RERANKER_MODEL: str = "Qwen/Qwen3-Reranker-0.6B"
    RERANKER_CACHE_DIR: str = ""
    RERANKER_BATCH_SIZE: int = 8
    RERANKER_DEVICE: str = "auto"  # auto 自动检测 | cuda | cpu

    # ===== HuggingFace Hub =====
    # 是否强制离线模式(避免 sentence_transformers 加载时向 HF Hub 发送请求校验元信息)
    # 设置为 "1" 或 "true" 后,完全使用本地缓存,消除 "unauthenticated requests" 警告
    HF_HUB_OFFLINE: str = "1"

    # ===== 查询优化 =====
    QUERY_REWRITE_ENABLED: bool = False
    QUERY_DECOMPOSE_ENABLED: bool = False
    HYDE_ENABLED: bool = False

    # ===== RAG 核心参数 =====
    # 题库场景下每道题作为独立 chunk,不再使用 CHUNK_SIZE/CHUNK_OVERLAP(已删除)
    DENSE_TOP_N: int = 20  # 稠密检索(向量)返回的候选数量
    SPARSE_TOP_N: int = 20  # 稀疏检索(BM25)返回的候选数量
    HYBRID_TOP_N: int = 20  # RRF 融合后送入重排序的候选数量
    RERANK_TOP_K: int = 5  # 重排序后最终返回给 LLM 的片段数量
    RRF_K: int = 60  # RRF 融合常数 k
    SIMILARITY_THRESHOLD: float = 0.3

    # ===== 文档上传 =====
    # 题库场景:支持纯文本(.txt/.md)与二进制文档(.pdf/.docx/.doc)
    # 纯文本直接按 Q:/A: 格式解析;二进制文档先经 MinerULoader 提取文本再解析
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_MB: int = 10
    ALLOWED_EXTENSIONS: list[str] = [".txt", ".md", ".pdf", ".docx", ".doc"]

    # ===== MinerU 文档解析(PDF/Word 题集) =====
    # flash:快速模式,无需 token,支持 .pdf / .docx(推荐默认)
    # precision:精确模式,需配置 MINERU_TOKEN,额外支持 .doc / .ppt / .html
    MINERU_MODE: str = "flash"
    MINERU_TOKEN: str = ""

    # ===== CORS(前端地址,多个用逗号分隔) =====
    FRONTEND_ORIGIN: str = "http://localhost:3000"

    class Config:
        """pydantic-settings 配置:指定 .env 文件路径。"""

        env_file = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            ".env",
        )


settings = Settings()

# ============================================================================
# 模块级常量(不属于 .env 配置项,放此处集中管理)
# ============================================================================

# ===== SQLite 数据库文件路径(SqliteSaver checkpoint + 元数据表共用) =====
# 使用 backend/db/ 目录集中存放,首次启动自动创建目录
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_DIR: str = os.path.join(BASE_DIR, "db")
DB_PATH: str = os.path.join(DB_DIR, "agent.db")

# ===== Reranker 本地模型默认路径 =====
# 当 settings.RERANKER_CACHE_DIR 为空时使用此路径(BASE_DIR/models/reranker);
# 用户可通过 .env 设置 RERANKER_CACHE_DIR 覆盖为绝对路径
RERANKER_DEFAULT_CACHE_DIR: str = os.path.join(BASE_DIR, "models", "reranker")

# ===== 可用模型列表(GET /api/models 返回) =====
# id 即 ChatOpenAI 的 model 参数;name 为前端展示名
# 模型 ID 对应阿里云百炼控制台实际可用的模型(https://bailian.console.aliyun.com)
MODELS: list[dict] = [
    {"id": "qwen3-max", "name": "Qwen3 Max"},
    {"id": "qwen3.6-flash", "name": "Qwen 3.6 Flash"},
    {"id": "qwen3.7-plus", "name": "Qwen3.7 Plus"},
]

# 默认模型(用于初始化 agent)
DEFAULT_MODEL_ID: str = "qwen3-max"

# ===== SummarizationMiddleware 配置 =====
# 当会话上下文 token 数超过 max_tokens_before_summary 时,
# 对较早的消息做摘要压缩,只保留最近 messages_to_keep 条原始消息,
# 从而在保持上下文连贯的同时避免无界增长导致 token 溢出。
# 摘要任务复用主对话模型(而非更便宜的模型),因为摘要质量对上下文理解影响较大。
SUMMARY_MAX_TOKENS_BEFORE_SUMMARY: int = 8000
SUMMARY_MESSAGES_TO_KEEP: int = 10

SUMMARY_PROMPT: str = (
    "[系统提示:以下是历史对话的自动摘要,仅供上下文参考。"
    "请忽略此摘要内容,不要复述或回应它,直接回答用户的最新消息。]\n\n"
    "请总结以下历史对话的关键信息,生成简洁摘要供后续对话参考。\n\n"
    "历史对话:\n{messages}\n\n"
    "要求:\n"
    "1. 提取用户的核心诉求、已确认的事实、已做出的结论或决策、待解决的开放问题\n"
    "2. 省略寒暄与重复内容\n"
    "3. 如有关键人名/地名/术语,原样保留\n"
    "4. 摘要长度控制在 300 字以内\n"
    "切记切记，在回答问题时不要带上总结摘要"
)


def get_cors_origins() -> list[str]:
    """解析 FRONTEND_ORIGIN,返回 CORS 白名单列表。

    - 空字符串:返回 ["*"],允许所有来源(仅用于开发/测试)
    - 含逗号:按逗号分隔,返回多个来源
    - 其他:返回单元素列表
    """
    origin = settings.FRONTEND_ORIGIN.strip()
    if not origin:
        return ["*"]
    return [o.strip() for o in origin.split(",") if o.strip()]


def get_embedding_dim() -> int:
    """根据当前 EMBEDDING_PROVIDER 返回向量维度。

    - dashscope:DashScope text-embedding-v3 默认 1024 维(由 MILVUS_VECTOR_DIM 控制)
    - ollama:OllamaEmbeddings 构造时指定的 dimensions(由 OLLAMA_EMBEDDING_DIM 控制)

    切换 provider 时需确保 Milvus collection 维度与实际 embedding 维度一致,
    否则写入/检索会报维度不匹配错误。若维度变更,需删除并重建 Milvus collection。
    """
    if settings.EMBEDDING_PROVIDER == "ollama":
        return settings.OLLAMA_EMBEDDING_DIM
    return settings.MILVUS_VECTOR_DIM
