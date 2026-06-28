"""Map event thô của GitHub -> message Telegram (HTML), hoặc None nếu bỏ qua.

Mọi truy cập payload đều dùng .get() + mặc định để chịu được payload thiếu
field (shadow path "nil/thiếu field" trong PLAN.md §6).
"""
from __future__ import annotations

from .formatter import GITHUB, esc, link, repo_link, truncate

# Loại event được hỗ trợ. Loại khác -> None (bỏ qua êm).
SUPPORTED = {
    "PushEvent",
    "CreateEvent",
    "DeleteEvent",
    "PullRequestEvent",
    "IssuesEvent",
    "ReleaseEvent",
    "WatchEvent",
    "ForkEvent",
}

# "kind" ngắn gọn dùng cho lệnh /mute_type. Map: event GitHub -> kind.
KIND_LABELS = {
    "push": "commit (push)",
    "branch": "branch mới",
    "tag": "tag mới",
    "repo": "repo mới",
    "delete": "xóa branch/tag",
    "pr": "pull request",
    "issue": "issue",
    "release": "release",
    "star": "star",
    "fork": "fork",
}
ALL_KINDS = set(KIND_LABELS)


def event_kind(ev: dict) -> str | None:
    """Trả về 'kind' (push/branch/star...) cho lọc theo loại, hoặc None."""
    t = ev.get("type")
    simple = {
        "PushEvent": "push",
        "DeleteEvent": "delete",
        "PullRequestEvent": "pr",
        "IssuesEvent": "issue",
        "ReleaseEvent": "release",
        "WatchEvent": "star",
        "ForkEvent": "fork",
    }
    if t in simple:
        return simple[t]
    if t == "CreateEvent":
        rt = (ev.get("payload") or {}).get("ref_type")
        return {"branch": "branch", "tag": "tag", "repository": "repo"}.get(rt)
    return None


def _repo_name(ev: dict) -> str:
    return (ev.get("repo") or {}).get("name", "?/?")


def _actor(ev: dict) -> str:
    return (ev.get("actor") or {}).get("login", "ai đó")


def map_event(ev: dict) -> str | None:
    """Trả về message HTML hoặc None nếu loại event không hỗ trợ."""
    etype = ev.get("type")
    if etype not in SUPPORTED:
        return None

    repo = _repo_name(ev)
    actor = _actor(ev)
    payload = ev.get("payload") or {}
    handler = _HANDLERS.get(etype)
    return handler(repo, actor, payload) if handler else None


# ----------------------------------------------------------------------- #
def _push(repo: str, actor: str, p: dict) -> str:
    ref = (p.get("ref") or "refs/heads/?").split("/", 2)[-1]
    commits = p.get("commits") or []
    n = p.get("size", len(commits))
    head = "🔨 <b>{n} commit</b> mới trong {repo} ({branch}) bởi {actor}".format(
        n=n, repo=repo_link(repo), branch=esc(ref), actor=esc(actor)
    )
    lines = [head]
    for c in commits[:5]:
        sha = (c.get("sha") or "")[:7]
        msg = truncate(c.get("message", ""), 80)
        if sha:
            url = f"{GITHUB}/{repo}/commit/{c.get('sha')}"
            lines.append(f"• {link(sha, url)} {esc(msg)}")
        else:
            lines.append(f"• {esc(msg)}")
    if len(commits) > 5:
        lines.append(f"… và {len(commits) - 5} commit nữa")
    return "\n".join(lines)


def _create(repo: str, actor: str, p: dict) -> str:
    ref_type = p.get("ref_type")
    ref = p.get("ref")
    if ref_type == "repository":
        return f"📦 Repo mới {repo_link(repo)} được tạo bởi {esc(actor)}"
    if ref_type == "branch":
        url = f"{GITHUB}/{repo}/tree/{ref}"
        return f"🌿 Branch mới {link(ref, url)} trong {repo_link(repo)} bởi {esc(actor)}"
    if ref_type == "tag":
        return f"🏷️ Tag mới <code>{esc(ref)}</code> trong {repo_link(repo)} bởi {esc(actor)}"
    return f"➕ Tạo {esc(ref_type)} trong {repo_link(repo)}"


def _delete(repo: str, actor: str, p: dict) -> str:
    ref_type = p.get("ref_type", "?")
    ref = p.get("ref", "?")
    return f"🗑️ Xóa {esc(ref_type)} <code>{esc(ref)}</code> trong {repo_link(repo)} bởi {esc(actor)}"


def _pull_request(repo: str, actor: str, p: dict) -> str:
    action = p.get("action", "?")
    pr = p.get("pull_request") or {}
    num = p.get("number", pr.get("number", "?"))
    title = truncate(pr.get("title", ""), 80)
    url = pr.get("html_url", f"{GITHUB}/{repo}/pull/{num}")
    if action == "closed" and pr.get("merged"):
        action = "merged ✅"
    return f"🔀 PR #{esc(num)} {esc(action)} trong {repo_link(repo)}: {link(title, url)}"


def _issues(repo: str, actor: str, p: dict) -> str:
    action = p.get("action", "?")
    issue = p.get("issue") or {}
    num = issue.get("number", "?")
    title = truncate(issue.get("title", ""), 80)
    url = issue.get("html_url", f"{GITHUB}/{repo}/issues/{num}")
    return f"🐛 Issue #{esc(num)} {esc(action)} trong {repo_link(repo)}: {link(title, url)}"


def _release(repo: str, actor: str, p: dict) -> str:
    rel = p.get("release") or {}
    tag = rel.get("tag_name", "?")
    name = rel.get("name") or tag
    url = rel.get("html_url", f"{GITHUB}/{repo}/releases")
    return f"🚀 Release {link(name, url)} (<code>{esc(tag)}</code>) trong {repo_link(repo)}"


def _watch(repo: str, actor: str, p: dict) -> str:
    return f"⭐ {esc(actor)} đã star {repo_link(repo)}"


def _fork(repo: str, actor: str, p: dict) -> str:
    return f"🍴 {esc(actor)} đã fork {repo_link(repo)}"


_HANDLERS = {
    "PushEvent": _push,
    "CreateEvent": _create,
    "DeleteEvent": _delete,
    "PullRequestEvent": _pull_request,
    "IssuesEvent": _issues,
    "ReleaseEvent": _release,
    "WatchEvent": _watch,
    "ForkEvent": _fork,
}
