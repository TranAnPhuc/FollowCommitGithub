from bot.poll import select_new_events
from bot.digest import build_digest
from bot.state import UserPrefs


def _ev(eid):
    return {"id": str(eid), "type": "PushEvent"}


def test_select_orders_oldest_first():
    new, max_id = select_new_events([_ev(30), _ev(10), _ev(20)], last_seen_id=10)
    assert [e["id"] for e in new] == ["20", "30"]
    assert max_id == 30


def test_select_none_when_caught_up():
    new, max_id = select_new_events([_ev(5), _ev(6)], last_seen_id=6)
    assert new == []
    assert max_id == 6


def test_select_ignores_bad_ids():
    new, max_id = select_new_events(
        [_ev(5), {"id": None, "type": "X"}, {"type": "Y"}], last_seen_id=0
    )
    assert max_id == 5
    assert len(new) == 1


def test_select_empty():
    new, max_id = select_new_events([], last_seen_id=99)
    assert new == []
    assert max_id == 99


def test_build_digest_empty_returns_none():
    assert build_digest(UserPrefs(chat_id="1")) is None


def test_build_digest_summarizes():
    p = UserPrefs(chat_id="1", digest_buffer=[
        {"ts": "t", "text": "🔨 line one\nline two"},
        {"ts": "t", "text": "📦 repo mới"},
    ])
    msg = build_digest(p)
    assert "2 hoạt động" in msg
    assert "line one" in msg
    assert "line two" not in msg  # chỉ lấy dòng đầu mỗi item
