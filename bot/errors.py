"""Các lỗi có tên — không dùng `except Exception` trống ở bất kỳ đâu.

Mỗi lỗi mô tả đúng một nguyên nhân, để caller quyết định: cảnh báo Telegram,
backoff, hay thoát êm. Xem bản đồ lỗi trong PLAN.md §5.
"""


class BotError(Exception):
    """Gốc của mọi lỗi do bot tự định nghĩa."""


class ConfigError(BotError):
    """Thiếu hoặc sai biến môi trường bắt buộc."""


class GitHubAuthError(BotError):
    """PAT GitHub hết hạn hoặc sai (HTTP 401). Cần cập nhật secret."""


class GitHubRateLimitError(BotError):
    """Hết quota GitHub (HTTP 403/429). Mang theo thời điểm reset (epoch giây)."""

    def __init__(self, message: str, reset_epoch: int | None = None):
        super().__init__(message)
        self.reset_epoch = reset_epoch


class GitHubAPIError(BotError):
    """Lỗi GitHub API khác (5xx, payload bất thường)."""


class StateError(BotError):
    """Đọc/ghi state (Gist hoặc file local) thất bại. KHÔNG ghi đè state hỏng."""


class TelegramError(BotError):
    """Telegram API trả lỗi. Mang theo retry_after nếu bị flood (429)."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after
