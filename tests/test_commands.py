from bot.commands import handle_command, process_updates
from bot.state import State


def test_mute_and_unmute():
    st = State()
    r = handle_command("/mute alice/proj", st)
    assert "alice/proj" in r
    assert st.is_muted("alice/proj")
    # mute lại không nhân đôi
    handle_command("/mute alice/proj", st)
    assert st.muted_repos.count("alice/proj") == 1
    # unmute (không phân biệt hoa thường)
    handle_command("/unmute Alice/Proj", st)
    assert not st.is_muted("alice/proj")


def test_mute_bad_syntax():
    st = State()
    assert "Cú pháp" in handle_command("/mute foo", st)
    assert st.muted_repos == []


def test_status_and_help():
    st = State(last_seen_id=42, muted_repos=["a/b"])
    assert "42" in handle_command("/status", st)
    assert "FollowGitHub" in handle_command("/help", st)


def test_non_command_ignored():
    assert handle_command("hello", State()) is None
    assert handle_command("/unknown", State()) is None


def test_command_with_botname_suffix():
    st = State()
    assert handle_command("/status@MyBot", st) is not None


def test_process_updates_filters_foreign_chat():
    st = State()
    updates = [
        {"update_id": 10, "message": {"chat": {"id": 999}, "text": "/mute a/b"}},
        {"update_id": 11, "message": {"chat": {"id": 123}, "text": "/mute a/b"}},
    ]
    replies = process_updates(updates, st, allowed_chat_id="123")
    assert len(replies) == 1  # chỉ chat 123 được phản hồi
    assert st.is_muted("a/b")
    assert st.tg_offset == 12  # max update_id + 1
