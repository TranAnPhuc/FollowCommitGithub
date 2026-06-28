from bot.events import event_kind, map_event


def test_event_kind_mapping():
    assert event_kind({"type": "PushEvent"}) == "push"
    assert event_kind({"type": "WatchEvent"}) == "star"
    assert event_kind({"type": "ForkEvent"}) == "fork"
    assert event_kind({"type": "PullRequestEvent"}) == "pr"
    assert event_kind({"type": "CreateEvent", "payload": {"ref_type": "branch"}}) == "branch"
    assert event_kind({"type": "CreateEvent", "payload": {"ref_type": "repository"}}) == "repo"
    assert event_kind({"type": "GollumEvent"}) is None


def _ev(etype, payload, repo="alice/proj", actor="alice"):
    return {"type": etype, "repo": {"name": repo}, "actor": {"login": actor}, "payload": payload}


def test_push_lists_commits():
    ev = _ev("PushEvent", {
        "ref": "refs/heads/main", "size": 2,
        "commits": [
            {"sha": "abc1234def", "message": "fix bug"},
            {"sha": "ffff999000", "message": "add test"},
        ],
    })
    msg = map_event(ev)
    assert "2 commit" in msg
    assert "main" in msg
    assert "abc1234" in msg
    assert "fix bug" in msg


def test_create_repo():
    msg = map_event(_ev("CreateEvent", {"ref_type": "repository", "ref": None}))
    assert "Repo mới" in msg


def test_create_branch():
    msg = map_event(_ev("CreateEvent", {"ref_type": "branch", "ref": "feature/x"}))
    assert "Branch mới" in msg
    assert "feature/x" in msg


def test_create_tag():
    msg = map_event(_ev("CreateEvent", {"ref_type": "tag", "ref": "v1.0"}))
    assert "Tag mới" in msg


def test_delete_branch():
    msg = map_event(_ev("DeleteEvent", {"ref_type": "branch", "ref": "old"}))
    assert "Xóa" in msg and "old" in msg


def test_pull_request_merged():
    msg = map_event(_ev("PullRequestEvent", {
        "action": "closed", "number": 7,
        "pull_request": {"title": "Big feature", "merged": True, "html_url": "http://x/7"},
    }))
    assert "merged" in msg
    assert "#7" in msg


def test_issue_opened():
    msg = map_event(_ev("IssuesEvent", {
        "action": "opened",
        "issue": {"number": 3, "title": "broken", "html_url": "http://x/3"},
    }))
    assert "#3" in msg and "opened" in msg


def test_release():
    msg = map_event(_ev("ReleaseEvent", {
        "action": "published",
        "release": {"tag_name": "v2", "name": "Two", "html_url": "http://x"},
    }))
    assert "Release" in msg and "v2" in msg


def test_watch_and_fork():
    assert "star" in map_event(_ev("WatchEvent", {"action": "started"}))
    assert "fork" in map_event(_ev("ForkEvent", {}))


def test_unsupported_returns_none():
    assert map_event(_ev("GollumEvent", {})) is None


def test_missing_fields_no_crash():
    # payload thiếu hết -> không KeyError, vẫn ra message
    msg = map_event({"type": "PushEvent"})
    assert msg is not None


def test_html_escaped():
    msg = map_event(_ev("CreateEvent", {"ref_type": "branch", "ref": "a<b>&c"}))
    assert "<b>" not in msg.replace("</b>", "")  # ký tự thô bị escape
    assert "&lt;b&gt;" in msg
