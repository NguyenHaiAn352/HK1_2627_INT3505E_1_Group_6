"""Central catalogue of public API error codes and their HTTP semantics."""

from dataclasses import dataclass
from enum import Enum


class ErrorCode(str, Enum):
    BAD_REQUEST = "BAD_REQUEST"
    UNPROCESSABLE_CONTENT = "UNPROCESSABLE_CONTENT"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNAUTHORIZED = "UNAUTHORIZED"
    INVALID_TOKEN = "INVALID_TOKEN"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    INVALID_ACCESS_TOKEN = "INVALID_ACCESS_TOKEN"
    INVALID_REFRESH_TOKEN = "INVALID_REFRESH_TOKEN"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    EMAIL_ALREADY_REGISTERED = "EMAIL_ALREADY_REGISTERED"
    REFRESH_TOKEN_NOT_FOUND = "REFRESH_TOKEN_NOT_FOUND"
    INVALID_GMAIL = "INVALID_GMAIL"
    INVALID_OAUTH_STATE = "INVALID_OAUTH_STATE"
    INVALID_OAUTH_TOKEN = "INVALID_OAUTH_TOKEN"
    INVALID_OAUTH_CODE = "INVALID_OAUTH_CODE"
    OAUTH_EMAIL_NOT_VERIFIED = "OAUTH_EMAIL_NOT_VERIFIED"
    OAUTH_ACCOUNT_CONFLICT = "OAUTH_ACCOUNT_CONFLICT"
    INVALID_LOGIN_TICKET = "INVALID_LOGIN_TICKET"
    INVALID_PLATFORM_ID = "INVALID_PLATFORM_ID"
    RESOURCE_CONFLICT = "RESOURCE_CONFLICT"
    UNSUPPORTED_MEDIA_TYPE = "UNSUPPORTED_MEDIA_TYPE"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    TOO_MANY_REQUESTS = "TOO_MANY_REQUESTS"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    INTERNAL_SERVER_ERROR = "INTERNAL_SERVER_ERROR"


@dataclass(frozen=True)
class ErrorDefinition:
    status: int
    title: str
    default_detail: str


ERROR_CATALOG = {
    ErrorCode.BAD_REQUEST: ErrorDefinition(400, "Bad Request", "Yêu cầu không hợp lệ."),
    ErrorCode.UNPROCESSABLE_CONTENT: ErrorDefinition(
        422, "Unprocessable Content", "Nội dung request không hợp lệ."
    ),
    ErrorCode.VALIDATION_ERROR: ErrorDefinition(
        422, "Unprocessable Content", "Dữ liệu gửi lên không hợp lệ."
    ),
    ErrorCode.UNAUTHORIZED: ErrorDefinition(401, "Unauthorized", "Cần thông tin xác thực hợp lệ."),
    ErrorCode.INVALID_TOKEN: ErrorDefinition(401, "Unauthorized", "Token không hợp lệ hoặc đã hết hạn."),
    ErrorCode.INVALID_CREDENTIALS: ErrorDefinition(401, "Unauthorized", "Email hoặc mật khẩu không hợp lệ."),
    ErrorCode.INVALID_ACCESS_TOKEN: ErrorDefinition(401, "Unauthorized", "Access token không hợp lệ hoặc đã hết hạn."),
    ErrorCode.INVALID_REFRESH_TOKEN: ErrorDefinition(401, "Unauthorized", "Refresh token không hợp lệ hoặc đã hết hạn."),
    ErrorCode.FORBIDDEN: ErrorDefinition(403, "Forbidden", "Bạn không có quyền thực hiện thao tác này."),
    ErrorCode.NOT_FOUND: ErrorDefinition(404, "Not Found", "Không tìm thấy tài nguyên được yêu cầu."),
    ErrorCode.EMAIL_ALREADY_REGISTERED: ErrorDefinition(409, "Conflict", "Email đã được đăng ký."),
    ErrorCode.REFRESH_TOKEN_NOT_FOUND: ErrorDefinition(404, "Not Found", "Không tìm thấy refresh token còn hiệu lực."),
    ErrorCode.INVALID_GMAIL: ErrorDefinition(422, "Unprocessable Content", "Email không hợp lệ."),
    ErrorCode.INVALID_OAUTH_STATE: ErrorDefinition(400, "Bad Request", "OAuth state không hợp lệ hoặc đã hết hạn."),
    ErrorCode.INVALID_OAUTH_TOKEN: ErrorDefinition(401, "Unauthorized", "Google ID token không hợp lệ."),
    ErrorCode.INVALID_OAUTH_CODE: ErrorDefinition(401, "Unauthorized", "Authorization code không hợp lệ, đã dùng hoặc đã hết hạn."),
    ErrorCode.OAUTH_EMAIL_NOT_VERIFIED: ErrorDefinition(422, "Unprocessable Content", "Email Google chưa được xác minh."),
    ErrorCode.OAUTH_ACCOUNT_CONFLICT: ErrorDefinition(409, "Conflict", "Email đã thuộc tài khoản khác."),
    ErrorCode.INVALID_LOGIN_TICKET: ErrorDefinition(401, "Unauthorized", "Login ticket không hợp lệ, đã dùng hoặc đã hết hạn."),
    ErrorCode.INVALID_PLATFORM_ID: ErrorDefinition(422, "Unprocessable Content", "platform_id phải là UUID hợp lệ."),
    ErrorCode.RESOURCE_CONFLICT: ErrorDefinition(409, "Conflict", "Yêu cầu xung đột với trạng thái hiện tại."),
    ErrorCode.UNSUPPORTED_MEDIA_TYPE: ErrorDefinition(415, "Unsupported Media Type", "Content-Type không được hỗ trợ."),
    ErrorCode.METHOD_NOT_ALLOWED: ErrorDefinition(405, "Method Not Allowed", "Phương thức này không được hỗ trợ."),
    ErrorCode.TOO_MANY_REQUESTS: ErrorDefinition(429, "Too Many Requests", "Bạn gửi quá nhiều yêu cầu. Vui lòng thử lại sau."),
    ErrorCode.QUOTA_EXCEEDED: ErrorDefinition(429, "Quota Exceeded", "Đã vượt quota API theo tháng của gói đăng ký."),
    ErrorCode.SERVICE_UNAVAILABLE: ErrorDefinition(503, "Service Unavailable", "Dịch vụ tạm thời chưa sẵn sàng."),
    ErrorCode.INTERNAL_SERVER_ERROR: ErrorDefinition(500, "Internal Server Error", "Đã xảy ra lỗi nội bộ."),
}


HTTP_STATUS_TO_CODE = {
    400: ErrorCode.BAD_REQUEST,
    401: ErrorCode.UNAUTHORIZED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    409: ErrorCode.RESOURCE_CONFLICT,
    415: ErrorCode.UNSUPPORTED_MEDIA_TYPE,
    422: ErrorCode.UNPROCESSABLE_CONTENT,
    429: ErrorCode.TOO_MANY_REQUESTS,
    500: ErrorCode.INTERNAL_SERVER_ERROR,
    503: ErrorCode.SERVICE_UNAVAILABLE,
}
