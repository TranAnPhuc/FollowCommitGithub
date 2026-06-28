"""Entrypoint job `poll`: quét event mới + xử lý lệnh, gửi Telegram.

Chạy bởi .github/workflows/poll.yml mỗi ~5 phút (hoặc local: python -m bot.poll).
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone

from .commands import process_updates
from .config import Config, load_config
from .errors import (
    BotError,
    GitHubAuthError,
    GitHubRateLimitError,
    StateError,
    TelegramError,
)
from .events import map_event
from .github_client import GitHubClient
from .state import State, StateStore
from .telegram import TelegramClient

_DIGEST_CAP = 200  # tránh buffer phình vô hạn


def select_new_events(
    events: list[dict], last_seen_id: int
) -> tuple[list[dict], int]:
    """Lọc event có id > last_seen_id, trả (theo thứ tự cũ->mới, last_seen mới).

    GitHub trả id dạng chuỗi số; so sánh theo int. Bỏ qua event id không hợp lệ.
    """
    valid: list[tuple[int, dict]] = []
    for ev in events:
        raw = ev.get("id")
        try:
            valid.append((int(raw), ev))
        except (TypeError, ValueError):
            continue
    valid.sort(key=lambda x: x[0])  # cũ -> mới
    new = [ev for eid, ev in valid if eid > last_seen_id]
    max_id = max((eid for eid, _ in valid), default=last_seen_id)
    return new, max_id


def _handle_commands(tg: TelegramClient, state: State, config: Config) -> None:
    try:
        updates = tg.get_updates(state.tg_offset)
    except TelegramError as exc:
        print(f"[warn] getUpdates lỗi, bỏ qua lệnh lần này: {exc}")
        return
    for reply in process_updates(updates, state, config.tg_chat_id):
        tg.send_message(reply)


def _poll_github(tg: TelegramClient, state: State, config: Config) -> int:
    gh = GitHubClient(config.gh_pat, config.gh_username)
    events = gh.fetch_events()
    new_events, max_id = select_new_events(events, state.last_seen_id)

    # Lần chạy đầu (chưa có state): chỉ ghi mốc, KHÔNG spam lịch sử.
    if state.last_seen_id == 0:
        state.last_seen_id = max_id
        print(f"[init] Lần đầu chạy, đặt last_seen_id={max_id}, không gửi lịch sử.")
        return 0

    sent = 0
    for ev in new_events:
        repo = (ev.get("repo") or {}).get("name", "")
        if repo and state.is_muted(repo):
            continue
        msg = map_event(ev)
        if not msg:
            continue
        tg.send_message(msg)
        state.digest_buffer.append(
            {"ts": datetime.now(timezone.utc).isoformat(), "text": msg}
        )
        sent += 1

    state.last_seen_id = max_id
    state.digest_buffer = state.digest_buffer[-_DIGEST_CAP:]
    return sent


def run() -> int:
    config = load_config()
    store = StateStore(config)
    tg = TelegramClient(config.tg_token, config.tg_chat_id)

    try:
        state = store.load()
    except StateError as exc:
        # State hỏng: cảnh báo, KHÔNG ghi đè (tránh mất mốc).
        tg.send_message(f"⚠️ Lỗi đọc state: {exc}")
        raise

    # 1) Lệnh Telegram (luôn chạy, kể cả khi chưa có GH_PAT)
    _handle_commands(tg, state, config)

    # 2) Poll GitHub (nếu đã cấu hình PAT)
    sent = 0
    if config.has_github:
        try:
            sent = _poll_github(tg, state, config)
        except GitHubAuthError as exc:
            tg.send_message(f"⚠️ {exc}. Hãy cập nhật secret GH_PAT.")
            store.save(state)
            raise
        except GitHubRateLimitError as exc:
            when = (
                datetime.fromtimestamp(exc.reset_epoch, timezone.utc).isoformat()
                if exc.reset_epoch
                else "?"
            )
            print(f"[warn] Hết quota GitHub, reset lúc {when}. Bỏ qua lần này.")
    else:
        print("[info] Chưa có GH_PAT — chỉ xử lý lệnh Telegram.")

    store.save(state)
    print(f"[ok] Gửi {sent} thông báo. last_seen_id={state.last_seen_id}")
    return sent


def main() -> int:
    try:
        run()
        return 0
    except BotError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
