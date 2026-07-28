"""会话管理服务。

封装 ``database.py`` 中的会话与消息 CRUD,对上层路由提供业务接口。
本服务层不直接操作 sqlite3,所有数据访问委托给 ``app.database`` 模块。
"""

from .. import database
from ..core.exceptions import NotFoundException


class ConversationService:
    """会话管理服务:会话的增删改查与消息管理。

    所有方法均为静态方法,直接调用 ``database`` 模块对应函数,
    并在资源不存在时抛出 ``NotFoundException`` 业务异常。
    """

    @staticmethod
    def list_conversations() -> list[dict]:
        """获取会话列表(置顶在前,然后按 updated_at 倒序)。

        Returns:
            会话字典列表,每项含 id、title、created_at、updated_at、pinned。
        """
        return database.list_conversations()

    @staticmethod
    def create_conversation(title: str | None = None) -> dict:
        """新建会话。

        Args:
            title: 会话标题,缺省时由 database 层默认为"新对话"。

        Returns:
            新建的会话字典(含 id、title、created_at、updated_at、pinned)。
        """
        return database.create_conversation(title)

    @staticmethod
    def get_conversation(conv_id: str) -> dict:
        """获取单个会话元数据。

        Args:
            conv_id: 会话唯一标识。

        Returns:
            会话字典(含 id、title、created_at、updated_at、pinned)。

        Raises:
            NotFoundException: 会话不存在时抛出。
        """
        conv = database.get_conversation(conv_id)
        if conv is None:
            raise NotFoundException("会话", conv_id)
        return conv

    @staticmethod
    def get_messages(conv_id: str) -> list[dict]:
        """获取会话的消息列表(按 created_at 升序)。

        Args:
            conv_id: 会话唯一标识。

        Returns:
            消息字典列表,每项含 id、role、content、created_at。
        """
        return database.get_messages(conv_id)

    @staticmethod
    def delete_conversation(conv_id: str) -> bool:
        """删除会话(级联删除其消息与 LangGraph checkpoint 短期记忆)。

        删除范围:
        - LangGraph ``SqliteSaver`` 的 checkpoint 相关表(``thread_id=conv_id``):
          ``checkpoints`` / ``writes``(无外键约束,需手动清理,否则短期记忆残留)
        - ``conversations`` 表本体(``messages`` 表通过外键级联自动删除)

        Args:
            conv_id: 会话唯一标识(即 LangGraph 的 ``thread_id``)。

        Returns:
            是否实际删除了记录(未找到返回 False)。
        """
        return database.delete_conversation(conv_id)

    @staticmethod
    def update_title(conv_id: str, title: str) -> None:
        """更新会话标题。

        Args:
            conv_id: 会话唯一标识。
            title: 新标题。
        """
        database.update_conversation_title(conv_id, title)

    @staticmethod
    def update_pinned(conv_id: str, pinned: bool) -> None:
        """更新会话置顶状态。

        Args:
            conv_id: 会话唯一标识。
            pinned: 是否置顶。
        """
        database.update_conversation_pinned(conv_id, pinned)

    @staticmethod
    def add_message(conv_id: str, role: str, content: str) -> dict:
        """向会话追加一条消息。

        Args:
            conv_id: 会话唯一标识。
            role: 消息角色(user / assistant / system)。
            content: 消息文本内容。

        Returns:
            新增的消息字典(含 id、role、content、created_at)。
        """
        return database.add_message(conv_id, role, content)

    @staticmethod
    def count_messages(conv_id: str) -> int:
        """统计会话消息数(用于判断是否首条消息以更新标题)。

        Args:
            conv_id: 会话唯一标识。

        Returns:
            该会话的消息总数。
        """
        return database.count_messages(conv_id)
