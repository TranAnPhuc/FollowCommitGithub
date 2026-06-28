"""Entrypoint job `digest`: gửi 1 bản tóm tắt các event trong ngày rồi xóa buffer.

Chạy bởi .github/workflows/digest.yml mỗi ngày 1 lần.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone

from .config import load_config
from .errors import BotError
from .state import State
from .state import StateStore
from .telegram import TelegramClient


def build_digest(state: State, *, max_items: int = 30) -> str | None:
    """Tạo message tóm tắt từ digest_buffer. None nếu rỗng."""
    items = state.digest_buffer
    if not items:
        return None
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    head = f"📊 <b>Tóm tắt {today}</b> — {len(items)} hoạt động"
    # Mỗi item.text có thể nhiều dòng; lấy dòng đầu cho gọn.
    lines = [head]
    for it in items[:max_items]:
        first = (it.get("text", "") or "").split("\n", 1)[0]
        lines.append(f"• {first}")
    if len(items) > max_items:
        lines.append(f"… và {len(items) - max_items} hoạt động nữa")
    return "\n".join(lines)


def run() -> int:
    config = load_config()
    store = StateStore(config)
    state = store.load()

    msg = build_digest(state)
    if msg is None:
        print("[ok] Không có hoạt động hôm nay, bỏ qua digest.")
        return 0

    tg = TelegramClient(config.tg_token, config.tg_chat_id)
    tg.send_message(msg)

    state.digest_buffer = []  # xóa sau khi gửi
    store.save(state)
    print("[ok] Đã gửi digest và xóa buffer.")
    return 0


def main() -> int:
    try:
        return run()
    except BotError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
