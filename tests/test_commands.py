from bot.commands import handle_command, process_updates

OWNER = "100"
ALLOWED = "200"
STRANGER = "300"


def test_owner_mute_unmute(cfg, state):
    r = handle_command("/mute alice/proj", state, cfg, OWNER)
    assert "alice/proj" in r
    assert state.users[OWNER].is_muted("alice/proj")
    # không nhân đôi
    handle_command("/mute alice/proj", state, cfg, OWNER)
    assert state.users[OWNER].muted_repos.count("alice/proj") == 1
    handle_command("/unmute Alice/Proj", state, cfg, OWNER)
    assert not state.users[OWNER].is_muted("alice/proj")


def test_mute_type_validation(cfg, state):
    assert "không hợp lệ" in handle_command("/mute_type xyz", state, cfg, OWNER).lower()
    r = handle_command("/mute_type star", state, cfg, OWNER)
    assert "star" in r
    assert "star" in state.users[OWNER].muted_types
    handle_command("/unmute_type star", state, cfg, OWNER)
    assert "star" not in state.users[OWNER].muted_types


def test_watch_and_watchonly(cfg, state):
    handle_command("/watch a/b", state, cfg, OWNER)
    assert state.users[OWNER].is_watched("a/b")
    r = handle_command("/watchonly on", state, cfg, OWNER)
    assert state.users[OWNER].watch_only is True
    handle_command("/watchonly off", state, cfg, OWNER)
    assert state.users[OWNER].watch_only is False
    handle_command("/unwatch a/b", state, cfg, OWNER)
    assert not state.users[OWNER].is_watched("a/b")


def test_quiet_hours(cfg, state):
    r = handle_command("/quiet 22 7", state, cfg, OWNER)
    assert state.users[OWNER].quiet_start == 22
    assert state.users[OWNER].quiet_end == 7
    assert "Cú pháp" in handle_command("/quiet 22", state, cfg, OWNER)
    assert "0-23" in handle_command("/quiet 99 7", state, cfg, OWNER)
    handle_command("/quiet off", state, cfg, OWNER)
    assert state.users[OWNER].quiet_start is None


def test_test_and_settings(cfg, state):
    assert "tin mẫu" in handle_command("/test", state, cfg, OWNER)
    assert "Cấu hình" in handle_command("/settings", state, cfg, OWNER)
    assert "FollowGitHub" in handle_command("/help", state, cfg, OWNER)


def test_setup_allowed_creates_user(cfg, state):
    r = handle_command("/setup ghp_abcdef123", state, cfg, ALLOWED)
    assert "Đã lưu PAT" in r
    assert state.users[ALLOWED].github_pat == "ghp_abcdef123"


def test_setup_rejected_for_stranger(cfg, state):
    r = handle_command("/setup ghp_abcdef123", state, cfg, STRANGER)
    assert "không được phép" in r
    assert STRANGER not in state.users


def test_setup_owner_is_auto(cfg, state):
    r = handle_command("/setup ghp_x", state, cfg, OWNER)
    assert "owner" in r.lower()


def test_setup_bad_pat_format(cfg, state):
    r = handle_command("/setup notapat", state, cfg, ALLOWED)
    assert "Cú pháp" in r
    assert ALLOWED not in state.users  # không tạo user khi PAT sai định dạng


def test_unregistered_stranger_blocked(cfg, state):
    r = handle_command("/status", state, cfg, STRANGER)
    assert "chưa đăng ký" in r


def test_unregister_non_owner(cfg, state):
    handle_command("/setup ghp_abc123", state, cfg, ALLOWED)
    r = handle_command("/unregister", state, cfg, ALLOWED)
    assert "hủy đăng ký" in r
    assert ALLOWED not in state.users


def test_owner_cannot_unregister(cfg, state):
    r = handle_command("/unregister", state, cfg, OWNER)
    assert "không thể" in r.lower()
    assert OWNER in state.users


def test_process_updates_routing(cfg, state):
    updates = [
        {"update_id": 10, "message": {"chat": {"id": 100}, "text": "/mute a/b"}},
        {"update_id": 11, "message": {"chat": {"id": 300}, "text": "/status"}},
    ]
    out = process_updates(updates, state, cfg)
    chats = {c for c, _ in out}
    assert "100" in chats and "300" in chats  # cả 2 đều có reply
    assert state.tg_offset == 12
    assert state.users["100"].is_muted("a/b")
