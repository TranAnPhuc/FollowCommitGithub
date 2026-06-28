"""Entrypoint job `poll`: quét event mới cho từng user + xử lý lệnh.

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
from .filtering import in_quiet_hours, should_notify
from .github_client import GitHubClient
from .state import State, StateStore, UserPrefs
from .telegram import TelegramClient

_DIGEST_CAP = 200  # tránh buffer phình vô hạn


def select_new_events(
    events: list[dict], last_seen_id: int
) -> tuple[list[dict], int]:
    """Lọc event có id > last_seen_id, trả (theo thứ tự cũ->mới, last_seen mới)."""
    valid: list[tuple[int, dict]] = []
    for ev in events:
        raw = ev.get("id")
        try:
            valid.append((int(raw), ev))
        except (TypeError, ValueError):
            continue
    valid.sort(key=lambda x: x[0])
    new = [ev for eid, ev in valid if eid > last_seen_id]
    max_id = max((eid for eid, _ in valid), default=last_seen_id)
    return new, max_id


def _handle_commands(tg: TelegramClient, state: State, config: Config) -> None:
    try:
        updates = tg.get_updates(state.tg_offset)
    except TelegramError as exc:
        print(f"[warn] getUpdates lỗi, bỏ qua lệnh lần này: {exc}")
        return
    for chat_id, reply in process_updates(updates, state, config):
        try:
            tg.send_message(reply, to=chat_id)
        except TelegramError as exc:
            print(f"[warn] không gửi được reply tới {chat_id}: {exc}")


def _poll_user(
    tg: TelegramClient, prefs: UserPrefs, pat: str, now: datetime
) -> int:
    """Quét feed của 1 user, gửi/dồn-digest theo prefs. Trả số tin đã gửi."""
    gh = GitHubClient(pat, prefs.github_username)
    events = gh.fetch_events()
    if not prefs.github_username:
        prefs.github_username = gh.whoami()

    new_events, max_id = select_new_events(events, prefs.last_seen_id)

    if prefs.last_seen_id == 0:  # lần đầu: chỉ đặt mốc
        prefs.last_seen_id = max_id
        print(f"[init] user {prefs.chat_id}: last_seen_id={max_id}")
        return 0

    quiet = in_quiet_hours(prefs, now)
    sent = 0
    for ev in new_events:
        if not should_notify(prefs, ev):
            continue
        msg = map_event(ev)
        if not msg:
            continue
        prefs.digest_buffer.append({"ts": now.isoformat(), "text": msg})
        if not quiet:
            tg.send_message(msg, to=prefs.chat_id)
            sent += 1

    prefs.last_seen_id = max_id
    prefs.digest_buffer = prefs.digest_buffer[-_DIGEST_CAP:]
    return sent


def run() -> int:
    config = load_config()
    store = StateStore(config)
    tg = TelegramClient(config.tg_token, config.tg_chat_id)

    try:
        state = store.load()
    except StateError as exc:
        tg.send_message(f"⚠️ Lỗi đọc state: {exc}")
        raise

    # 1) Lệnh Telegram (mọi user)
    _handle_commands(tg, state, config)

    # 2) Poll GitHub cho từng user có PAT khả dụng
    now = datetime.now(timezone.utc)
    total = 0
    for chat_id, prefs in list(state.users.items()):
        pat = prefs.github_pat or (config.gh_pat if prefs.is_owner else "")
        if not pat:
            if prefs.is_owner:
                print("[info] owner chưa có GH_PAT — chỉ xử lý lệnh.")
            continue
        try:
            total += _poll_user(tg, prefs, pat, now)
        except GitHubAuthError as exc:
            try:
                tg.send_message(
                    f"⚠️ {exc}. PAT của bạn không dùng được, hãy /setup lại.",
                    to=chat_id,
                )
            except TelegramError:
                pass
            print(f"[warn] user {chat_id}: auth lỗi — {exc}")
        except GitHubRateLimitError as exc:
            when = (
                datetime.fromtimestamp(exc.reset_epoch, timezone.utc).isoformat()
                if exc.reset_epoch
                else "?"
            )
            print(f"[warn] user {chat_id}: hết quota, reset {when}. Bỏ qua.")

    store.save(state)
    print(f"[ok] Gửi {total} thông báo cho {len(state.users)} user.")
    return total


def main() -> int:
    try:
        run()
        return 0
    except BotError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
