"""业务异常定义。

统一异常基类 ``AppException`` 携带 ``message``、``code``、``status`` 三个字段,
全局异常处理器据此返回统一错误响应:

    {
      "code": "DOCUMENT_PARSE_ERROR",
      "message": "PDF 文件解析失败",
      "detail": null
    }

Service 层抛出业务异常,Router 层不捕获(交给全局处理器)。
"""


class AppException(Exception):
    """业务异常基类。"""

    def __init__(self, message: str, code: str = "INTERNAL_ERROR", status: int = 500) -> None:
        """初始化业务异常。

        Args:
            message: 错误信息(返回给前端)。
            code: 错误码(大写下划线风格,如 ``DOCUMENT_PARSE_ERROR``)。
            status: HTTP 状态码。
        """
        self.message = message
        self.code = code
        self.status = status
        super().__init__(message)


class DocumentParseError(AppException):
    """文档解析异常(Mineru 解析失败时抛出)。"""

    def __init__(self, message: str) -> None:
        """初始化文档解析异常。

        Args:
            message: 解析失败的具体原因。
        """
        super().__init__(message, code="DOCUMENT_PARSE_ERROR", status=400)


class NotFoundException(AppException):
    """资源不存在异常。"""

    def __init__(self, resource: str, id: str) -> None:
        """初始化资源不存在异常。

        Args:
            resource: 资源类型名称(如 ``文档``、``会话``)。
            id: 资源唯一标识。
        """
        super().__init__(f"{resource}不存在: {id}", code="NOT_FOUND", status=404)


class ValidationError(AppException):
    """输入校验异常基类。"""

    def __init__(self, message: str, code: str = "VALIDATION_ERROR", status: int = 400) -> None:
        """初始化校验异常。

        Args:
            message: 校验失败的具体原因。
            code: 错误码,默认 ``VALIDATION_ERROR``。
            status: HTTP 状态码,默认 400。
        """
        super().__init__(message, code=code, status=status)


class InvalidFileTypeError(ValidationError):
    """不支持的文件类型异常。"""

    def __init__(self, ext: str) -> None:
        """初始化文件类型异常。

        Args:
            ext: 实际上传的文件扩展名(如 ``.exe``)。
        """
        super().__init__(f"不支持的文件类型: {ext}", code="INVALID_FILE_TYPE")


class FileTooLargeError(ValidationError):
    """文件大小超限异常。"""

    def __init__(self, size: int, limit: int) -> None:
        """初始化文件大小超限异常。

        Args:
            size: 实际文件大小(字节)。
            limit: 允许的最大大小(字节)。
        """
        super().__init__(
            f"文件大小 {size} 超过限制 {limit}",
            code="FILE_TOO_LARGE",
        )


class RAGError(AppException):
    """RAG 流程异常(检索/生成/向量化等环节失败时抛出)。"""

    def __init__(self, message: str) -> None:
        """初始化 RAG 异常。

        Args:
            message: RAG 流程失败的具体原因。
        """
        super().__init__(message, code="RAG_ERROR", status=500)
