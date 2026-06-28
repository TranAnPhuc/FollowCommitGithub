from datetime import datetime

from bot.filtering import VN_TZ, in_quiet_hours, should_notify
from bot.state import UserPrefs


def _ev(etype, repo="a/b", payload=None):
    return {"type": etype, "repo": {"name": repo}, "payload": payload or {}}


def test_mute_type_blocks():
    p = UserPrefs(chat_id="1", muted_types=["star"])
    assert should_notify(p, _ev("WatchEvent")) is False
    assert should_notify(p, _ev("PushEvent")) is True


def test_mute_repo_blocks():
    p = UserPrefs(chat_id="1", muted_repos=["a/b"])
    assert should_notify(p, _ev("PushEvent", repo="a/b")) is False
    assert should_notify(p, _ev("PushEvent", repo="c/d")) is True


def test_watch_only():
    p = UserPrefs(chat_id="1", watch_only=True, watched_repos=["a/b"])
    assert should_notify(p, _ev("PushEvent", repo="a/b")) is True
    assert should_notify(p, _ev("PushEvent", repo="x/y")) is False


def test_create_branch_kind_filter():
    p = UserPrefs(chat_id="1", muted_types=["branch"])
    ev = _ev("CreateEvent", payload={"ref_type": "branch", "ref": "feat"})
    assert should_notify(p, ev) is False
    ev2 = _ev("CreateEvent", payload={"ref_type": "repository"})
    assert should_notify(p, ev2) is True  # repo mới không bị tắt


def test_quiet_disabled():
    p = UserPrefs(chat_id="1")
    assert in_quiet_hours(p, datetime(2026, 1, 1, 3, tzinfo=VN_TZ)) is False


def test_quiet_normal_range():
    p = UserPrefs(chat_id="1", quiet_start=1, quiet_end=6)
    assert in_quiet_hours(p, datetime(2026, 1, 1, 3, tzinfo=VN_TZ)) is True
    assert in_quiet_hours(p, datetime(2026, 1, 1, 8, tzinfo=VN_TZ)) is False


def test_quiet_overnight_range():
    p = UserPrefs(chat_id="1", quiet_start=22, quiet_end=7)
    assert in_quiet_hours(p, datetime(2026, 1, 1, 23, tzinfo=VN_TZ)) is True
    assert in_quiet_hours(p, datetime(2026, 1, 1, 5, tzinfo=VN_TZ)) is True
    assert in_quiet_hours(p, datetime(2026, 1, 1, 12, tzinfo=VN_TZ)) is False


def test_quiet_equal_is_off():
    p = UserPrefs(chat_id="1", quiet_start=5, quiet_end=5)
    assert in_quiet_hours(p, datetime(2026, 1, 1, 5, tzinfo=VN_TZ)) is False
