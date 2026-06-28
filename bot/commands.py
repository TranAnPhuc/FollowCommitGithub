"""Xử lý lệnh Telegram. Lưu ý: cron-only nên lệnh phản hồi trễ tới ~5 phút.

Tách logic thuần (handle_command) khỏi I/O để dễ test.
"""
from __future__ import annotations

from .state import State

HELP = (
    "<b>FollowGitHub bot</b>\n"
    "/status — trạng thái hiện tại\n"
    "/repos — danh sách repo đang tắt thông báo\n"
    "/mute &lt;owner/repo&gt; — tắt thông báo 1 repo\n"
    "/unmute &lt;owner/repo&gt; — bật lại\n"
    "/help — trợ giúp\n"
    "<i>Lưu ý: lệnh có thể trễ ~5 phút do chạy theo lịch.</i>"
)


def handle_command(text: str, state: State) -> str | None:
    """Trả về reply (HTML) cho 1 message, mutate state nếu cần. None nếu bỏ qua."""
    text = (text or "").strip()
    if not text.startswith("/"):
        return None

    parts = text.split()
    cmd = parts[0].split("@", 1)[0].lower()  # bỏ @botname nếu có
    arg = parts[1] if len(parts) > 1 else ""

    if cmd in ("/start", "/help"):
        return HELP

    if cmd == "/status":
        return (
            "✅ Đang chạy.\n"
            f"last_seen_id: <code>{state.last_seen_id}</code>\n"
            f"Repo đang mute: {len(state.muted_repos)}\n"
            f"Event chờ digest: {len(state.digest_buffer)}"
        )

    if cmd == "/repos":
        if not state.muted_repos:
            return "Không có repo nào bị tắt thông báo."
        return "🔇 Đang tắt:\n" + "\n".join(f"• {r}" for r in state.muted_repos)

    if cmd == "/mute":
        if "/" not in arg:
            return "Cú pháp: /mute owner/repo"
        if not state.is_muted(arg):
            state.muted_repos.append(arg)
        return f"🔇 Đã tắt thông báo cho <code>{arg}</code>"

    if cmd == "/unmute":
        if "/" not in arg:
            return "Cú pháp: /unmute owner/repo"
        before = len(state.muted_repos)
        state.muted_repos = [
            r for r in state.muted_repos if r.lower() != arg.lower()
        ]
        if len(state.muted_repos) < before:
            return f"🔔 Đã bật lại thông báo cho <code>{arg}</code>"
        return f"<code>{arg}</code> vốn không bị tắt."

    return None  # lệnh lạ -> im lặng


def process_updates(
    updates: list[dict], state: State, allowed_chat_id: str
) -> list[str]:
    """Duyệt updates, cập nhật state.tg_offset, trả list reply gửi về owner.

    Chỉ phản hồi message từ allowed_chat_id (bỏ qua người lạ).
    """
    replies: list[str] = []
    for upd in updates:
        update_id = upd.get("update_id")
        if isinstance(update_id, int):
            state.tg_offset = max(state.tg_offset, update_id + 1)
        msg = upd.get("message") or {}
        chat_id = str((msg.get("chat") or {}).get("id", ""))
        if chat_id != str(allowed_chat_id):
            continue
        reply = handle_command(msg.get("text", ""), state)
        if reply:
            replies.append(reply)
    return replies
