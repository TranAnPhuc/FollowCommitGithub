"""Xử lý lệnh Telegram (multi-user). Cron-only nên lệnh trễ tới ~5 phút.

Logic thuần, không I/O mạng (trừ việc PAT được kiểm tra ở lần poll kế tiếp).
handle_command nhận state + config + chat_id, tự phân giải user.
"""
from __future__ import annotations

from .config import Config
from .events import ALL_KINDS, KIND_LABELS
from .state import State, UserPrefs

HELP = (
    "<b>FollowGitHub bot</b>\n"
    "Theo dõi commit/branch/repo mới... trên GitHub của bạn.\n\n"
    "<b>Thông báo</b>\n"
    "/status — trạng thái\n"
    "/settings — xem toàn bộ cấu hình\n"
    "/test — gửi 1 tin mẫu\n\n"
    "<b>Lọc theo repo</b>\n"
    "/mute &lt;owner/repo&gt; · /unmute &lt;owner/repo&gt; · /repos\n"
    "/watch &lt;owner/repo&gt; · /unwatch &lt;owner/repo&gt;\n"
    "/watchonly on|off — chỉ báo repo trong watch-list\n\n"
    "<b>Lọc theo loại</b>\n"
    "/mute_type &lt;loại&gt; · /unmute_type &lt;loại&gt; · /types\n\n"
    "<b>Giờ yên lặng</b>\n"
    "/quiet &lt;giờ_bắt_đầu&gt; &lt;giờ_kết_thúc&gt; (giờ VN) · /quiet off\n\n"
    "<b>Tài khoản</b>\n"
    "/setup &lt;github_pat&gt; — đăng ký nhận thông báo của bạn\n"
    "/unregister — hủy đăng ký\n\n"
    "<i>Lệnh có thể trễ ~5 phút do chạy theo lịch.</i>"
)


def _resolve(state: State, config: Config, chat_id: str) -> UserPrefs | None:
    cid = str(chat_id)
    if cid in state.users:
        return state.users[cid]
    if cid == str(config.tg_chat_id):
        return state.get_or_create(
            cid, is_owner=True, github_username=config.gh_username
        )
    return None


def _types_help() -> str:
    lines = [f"• <code>{k}</code> — {v}" for k, v in KIND_LABELS.items()]
    return "Các loại event:\n" + "\n".join(lines)


def _settings_text(p: UserPrefs) -> str:
    quiet = (
        f"{p.quiet_start}h → {p.quiet_end}h (giờ VN)"
        if p.quiet_start is not None and p.quiet_end is not None
        else "tắt"
    )
    return (
        "<b>⚙️ Cấu hình của bạn</b>\n"
        f"GitHub: <code>{p.github_username or '(chưa rõ)'}</code>"
        f"{' — owner' if p.is_owner else ''}\n"
        f"last_seen_id: <code>{p.last_seen_id}</code>\n"
        f"Repo tắt ({len(p.muted_repos)}): {', '.join(p.muted_repos) or '—'}\n"
        f"Loại tắt ({len(p.muted_types)}): {', '.join(p.muted_types) or '—'}\n"
        f"Watch-only: {'BẬT' if p.watch_only else 'tắt'}"
        f" — watch-list ({len(p.watched_repos)}): {', '.join(p.watched_repos) or '—'}\n"
        f"Giờ yên lặng: {quiet}\n"
        f"Event chờ digest: {len(p.digest_buffer)}"
    )


def _sample_message() -> str:
    return (
        "🔨 <b>2 commit</b> mới trong "
        '<a href="https://github.com/octocat/Hello-World">octocat/Hello-World</a>'
        " (main) bởi octocat\n"
        '• <a href="https://github.com/octocat/Hello-World/commit/abc1234">abc1234</a>'
        " fix: sửa lỗi đăng nhập\n"
        '• <a href="https://github.com/octocat/Hello-World/commit/def5678">def5678</a>'
        " test: thêm test\n\n"
        "<i>(đây là tin mẫu từ /test — định dạng thật sẽ giống vậy)</i>"
    )


def handle_command(
    text: str, state: State, config: Config, chat_id: str
) -> str | None:
    """Trả về reply (HTML) cho 1 message gửi tới chat_id. None nếu bỏ qua."""
    text = (text or "").strip()
    if not text.startswith("/"):
        return None

    parts = text.split()
    cmd = parts[0].split("@", 1)[0].lower()
    args = parts[1:]
    arg = args[0] if args else ""

    if cmd in ("/start", "/help"):
        return HELP
    if cmd == "/types":
        return _types_help()
    if cmd == "/setup":
        return _cmd_setup(state, config, chat_id, arg)

    prefs = _resolve(state, config, chat_id)
    if prefs is None:
        return (
            "Bạn chưa đăng ký. Dùng <code>/setup &lt;github_pat&gt;</code> để bắt "
            "đầu (chỉ chat được cho phép mới đăng ký được)."
        )

    if cmd == "/status":
        n_users = len(state.users)
        extra = f"\nTổng user: {n_users}" if prefs.is_owner else ""
        return f"✅ Đang chạy.\n{_settings_text(prefs)}{extra}"

    if cmd == "/settings":
        return _settings_text(prefs)

    if cmd == "/test":
        return _sample_message()

    if cmd == "/repos":
        if not prefs.muted_repos:
            return "Không có repo nào bị tắt thông báo."
        return "🔇 Repo đang tắt:\n" + "\n".join(f"• {r}" for r in prefs.muted_repos)

    if cmd == "/mute":
        if "/" not in arg:
            return "Cú pháp: /mute owner/repo"
        if not prefs.is_muted(arg):
            prefs.muted_repos.append(arg)
        return f"🔇 Đã tắt thông báo repo <code>{arg}</code>"

    if cmd == "/unmute":
        if "/" not in arg:
            return "Cú pháp: /unmute owner/repo"
        before = len(prefs.muted_repos)
        prefs.muted_repos = [r for r in prefs.muted_repos if r.lower() != arg.lower()]
        return (
            f"🔔 Đã bật lại repo <code>{arg}</code>"
            if len(prefs.muted_repos) < before
            else f"<code>{arg}</code> vốn không bị tắt."
        )

    if cmd == "/mute_type":
        k = arg.lower()
        if k not in ALL_KINDS:
            return "Loại không hợp lệ.\n" + _types_help()
        if k not in prefs.muted_types:
            prefs.muted_types.append(k)
        return f"🔇 Đã tắt loại <code>{k}</code> ({KIND_LABELS[k]})"

    if cmd == "/unmute_type":
        k = arg.lower()
        before = len(prefs.muted_types)
        prefs.muted_types = [t for t in prefs.muted_types if t != k]
        return (
            f"🔔 Đã bật lại loại <code>{k}</code>"
            if len(prefs.muted_types) < before
            else f"Loại <code>{k}</code> vốn không bị tắt."
        )

    if cmd == "/watch":
        if "/" not in arg:
            return "Cú pháp: /watch owner/repo"
        if not prefs.is_watched(arg):
            prefs.watched_repos.append(arg)
        return (
            f"👀 Đã thêm <code>{arg}</code> vào watch-list.\n"
            "Bật chế độ chỉ-báo-watch-list bằng /watchonly on"
        )

    if cmd == "/unwatch":
        if "/" not in arg:
            return "Cú pháp: /unwatch owner/repo"
        before = len(prefs.watched_repos)
        prefs.watched_repos = [
            r for r in prefs.watched_repos if r.lower() != arg.lower()
        ]
        return (
            f"Đã bỏ <code>{arg}</code> khỏi watch-list."
            if len(prefs.watched_repos) < before
            else f"<code>{arg}</code> không có trong watch-list."
        )

    if cmd == "/watchonly":
        v = arg.lower()
        if v in ("on", "bat", "bật"):
            prefs.watch_only = True
            return "👀 BẬT watch-only — chỉ báo repo trong watch-list."
        if v in ("off", "tat", "tắt"):
            prefs.watch_only = False
            return "Đã TẮT watch-only — báo tất cả (trừ repo/loại đã mute)."
        return "Cú pháp: /watchonly on|off"

    if cmd == "/quiet":
        return _cmd_quiet(prefs, args)

    if cmd == "/unregister":
        if prefs.is_owner:
            return "Owner không thể tự hủy đăng ký."
        state.users.pop(str(chat_id), None)
        return "Đã hủy đăng ký. Tạm biệt! Dùng /setup để đăng ký lại."

    return None  # lệnh lạ -> im lặng


def _cmd_setup(state: State, config: Config, chat_id: str, pat: str) -> str:
    cid = str(chat_id)
    if not config.can_register(cid):
        return (
            "⛔ Chat này không được phép đăng ký. Liên hệ chủ bot để thêm vào "
            "<code>ALLOWED_CHAT_IDS</code>."
        )
    if cid == str(config.tg_chat_id):
        return "Bạn là owner — đã tự động kích hoạt, không cần /setup."
    if cid not in state.users and len(state.users) >= config.max_users:
        return "⚠️ Đã đạt giới hạn số user. Liên hệ chủ bot."
    if not pat or not (pat.startswith("ghp_") or pat.startswith("github_pat_")):
        return (
            "Cú pháp: <code>/setup &lt;github_pat&gt;</code>\n"
            "PAT cần quyền đọc events (repo + read:user). Nên dùng token "
            "<b>chỉ-đọc</b>. ⚠️ Xóa tin nhắn chứa PAT sau khi gửi."
        )
    p = state.get_or_create(cid)
    p.github_pat = pat
    p.last_seen_id = 0  # reset mốc -> lần poll đầu chỉ init, không spam
    return (
        "✅ Đã lưu PAT. Lần quét tới (≤5 phút) sẽ xác thực và bắt đầu theo dõi.\n"
        "⚠️ Hãy <b>xóa tin nhắn chứa PAT</b> ngay để bảo mật."
    )


def _cmd_quiet(prefs: UserPrefs, args: list[str]) -> str:
    if args and args[0].lower() in ("off", "tat", "tắt"):
        prefs.quiet_start = prefs.quiet_end = None
        return "Đã tắt giờ yên lặng."
    if len(args) != 2:
        return "Cú pháp: /quiet 22 7  (yên lặng 22h→7h giờ VN) · hoặc /quiet off"
    try:
        s, e = int(args[0]), int(args[1])
    except ValueError:
        return "Giờ phải là số 0-23. Ví dụ: /quiet 22 7"
    if not (0 <= s <= 23 and 0 <= e <= 23):
        return "Giờ phải trong khoảng 0-23."
    prefs.quiet_start, prefs.quiet_end = s, e
    return (
        f"🔕 Giờ yên lặng: {s}h → {e}h (giờ VN). "
        "Trong khung này event được dồn vào digest thay vì báo ngay."
    )


def process_updates(
    updates: list[dict], state: State, config: Config
) -> list[tuple[str, str]]:
    """Duyệt updates, cập nhật tg_offset, trả [(chat_id, reply)]."""
    out: list[tuple[str, str]] = []
    for upd in updates:
        uid = upd.get("update_id")
        if isinstance(uid, int):
            state.tg_offset = max(state.tg_offset, uid + 1)
        msg = upd.get("message") or {}
        chat_id = str((msg.get("chat") or {}).get("id", ""))
        if not chat_id:
            continue
        reply = handle_command(msg.get("text", ""), state, config, chat_id)
        if reply:
            out.append((chat_id, reply))
    return out
