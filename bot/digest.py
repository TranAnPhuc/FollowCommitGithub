"""Entrypoint job `digest`: mỗi user nhận 1 bản tóm tắt event trong ngày.

Chạy bởi .github/workflows/digest.yml mỗi ngày 1 lần. Cũng là nơi event "giờ
yên lặng" cuối cùng được surface.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone

from .config import load_config
from .errors import BotError, TelegramError
from .state import State, StateStore, UserPrefs
from .telegram import TelegramClient


def build_digest(prefs: UserPrefs, *, max_items: int = 30) -> str | None:
    """Tạo message tóm tắt từ digest_buffer của user. None nếu rỗng."""
    items = prefs.digest_buffer
    if not items:
        return None
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [f"📊 <b>Tóm tắt {today}</b> — {len(items)} hoạt động"]
    for it in items[:max_items]:
        first = (it.get("text", "") or "").split("\n", 1)[0]
        lines.append(f"• {first}")
    if len(items) > max_items:
        lines.append(f"… và {len(items) - max_items} hoạt động nữa")
    return "\n".join(lines)


def run() -> int:
    config = load_config()
    store = StateStore(config)
    state: State = store.load()
    tg = TelegramClient(config.tg_token, config.tg_chat_id)

    sent = 0
    for chat_id, prefs in state.users.items():
        msg = build_digest(prefs)
        if msg is None:
            continue
        try:
            tg.send_message(msg, to=chat_id)
            sent += 1
        except TelegramError as exc:
            print(f"[warn] digest tới {chat_id} lỗi: {exc}")
            continue
        prefs.digest_buffer = []  # xóa sau khi gửi

    store.save(state)
    print(f"[ok] Đã gửi digest cho {sent} user.")
    return 0


def main() -> int:
    try:
        return run()
    except BotError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
