"""Lưu/đọc state giữa các lần chạy (multi-user).

GitHub Actions không có ổ đĩa bền, nên dùng actions/cache (backend "local",
file state.local.json được cache) hoặc Gist (backend "gist").

State v2 (multi-user):
{
  "version": 2,
  "tg_offset": 0,               # offset getUpdates (toàn cục)
  "users": {
    "<chat_id>": {
      "github_pat": "",         # "" => owner dùng GH_PAT từ secret
      "github_username": "...",
      "last_seen_id": 123,      # mốc event đã xử lý (riêng mỗi user)
      "muted_repos": ["owner/repo"],
      "muted_types": ["star","fork"],   # loại event tắt
      "watch_only": false,
      "watched_repos": ["owner/repo"],
      "quiet_start": null,      # giờ VN 0-23, hoặc null
      "quiet_end": null,
      "digest_buffer": [{"ts": "...", "text": "..."}],
      "is_owner": false
    }
  }
}

State v1 cũ (single-user) được tự động migrate sang v2 khi load.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import requests

from .config import Config
from .errors import StateError

_GIST_FILENAME = "followgithub_state.json"
_LOCAL_PATH = Path("state.local.json")
_TIMEOUT = 15


@dataclass
class UserPrefs:
    chat_id: str
    github_pat: str = ""
    github_username: str = ""
    last_seen_id: int = 0
    muted_repos: list[str] = field(default_factory=list)
    muted_types: list[str] = field(default_factory=list)
    watch_only: bool = False
    watched_repos: list[str] = field(default_factory=list)
    quiet_start: int | None = None
    quiet_end: int | None = None
    digest_buffer: list[dict] = field(default_factory=list)
    is_owner: bool = False

    @classmethod
    def from_dict(cls, chat_id: str, d: dict) -> "UserPrefs":
        return cls(
            chat_id=str(chat_id),
            github_pat=str(d.get("github_pat", "") or ""),
            github_username=str(d.get("github_username", "") or ""),
            last_seen_id=int(d.get("last_seen_id", 0) or 0),
            muted_repos=list(d.get("muted_repos", []) or []),
            muted_types=list(d.get("muted_types", []) or []),
            watch_only=bool(d.get("watch_only", False)),
            watched_repos=list(d.get("watched_repos", []) or []),
            quiet_start=_opt_int(d.get("quiet_start")),
            quiet_end=_opt_int(d.get("quiet_end")),
            digest_buffer=list(d.get("digest_buffer", []) or []),
            is_owner=bool(d.get("is_owner", False)),
        )

    def is_muted(self, repo_full_name: str) -> bool:
        return repo_full_name.lower() in {r.lower() for r in self.muted_repos}

    def is_watched(self, repo_full_name: str) -> bool:
        return repo_full_name.lower() in {r.lower() for r in self.watched_repos}


def _opt_int(v) -> int | None:
    if v is None or v == "":
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


@dataclass
class State:
    users: dict[str, UserPrefs] = field(default_factory=dict)
    tg_offset: int = 0

    def get_or_create(self, chat_id: str, *, is_owner: bool = False,
                      github_username: str = "") -> UserPrefs:
        cid = str(chat_id)
        if cid not in self.users:
            self.users[cid] = UserPrefs(
                chat_id=cid, is_owner=is_owner, github_username=github_username
            )
        return self.users[cid]

    def to_dict(self) -> dict:
        return {
            "version": 2,
            "tg_offset": self.tg_offset,
            "users": {cid: asdict(p) for cid, p in self.users.items()},
        }


def state_from_raw(raw: dict, config: Config) -> State:
    """Dựng State từ dict thô, tự migrate v1 -> v2."""
    if raw.get("version") == 2 or "users" in raw:
        users = {
            cid: UserPrefs.from_dict(cid, ud)
            for cid, ud in (raw.get("users") or {}).items()
        }
        return State(users=users, tg_offset=int(raw.get("tg_offset", 0) or 0))

    # ----- migrate v1 (single-user) -> v2 -----
    owner_id = str(config.tg_chat_id)
    owner = UserPrefs(
        chat_id=owner_id,
        github_pat="",  # owner dùng GH_PAT từ secret
        github_username=config.gh_username,
        last_seen_id=int(raw.get("last_seen_id", 0) or 0),
        muted_repos=list(raw.get("muted_repos", []) or []),
        digest_buffer=list(raw.get("digest_buffer", []) or []),
        is_owner=True,
    )
    return State(users={owner_id: owner}, tg_offset=int(raw.get("tg_offset", 0) or 0))


# ---------------------------------------------------------------------- #
class StateStore:
    """Lớp truy cập state, chọn backend theo config."""

    def __init__(self, config: Config):
        self._config = config

    def load(self) -> State:
        raw = self._read_raw()
        state = state_from_raw(raw, self._config)
        # Đảm bảo owner luôn tồn tại (lần đầu hoàn toàn rỗng).
        owner = state.get_or_create(
            self._config.tg_chat_id, is_owner=True,
            github_username=self._config.gh_username,
        )
        owner.is_owner = True
        return state

    def save(self, state: State) -> None:
        payload = json.dumps(state.to_dict(), ensure_ascii=False, indent=2)
        if self._config.state_backend == "gist":
            self._save_gist(payload)
        else:
            _LOCAL_PATH.write_text(payload, "utf-8")

    # ----- đọc thô theo backend ------------------------------------- #
    def _read_raw(self) -> dict:
        if self._config.state_backend == "gist":
            return self._load_gist_raw()
        if not _LOCAL_PATH.exists():
            return {}
        try:
            return json.loads(_LOCAL_PATH.read_text("utf-8"))
        except (json.JSONDecodeError, ValueError) as exc:
            raise StateError(f"state.local.json hỏng: {exc}") from exc

    # ----- gist ----------------------------------------------------- #
    def _gist_headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._config.gist_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "followgithub-bot",
        }

    def _load_gist_raw(self) -> dict:
        url = f"https://api.github.com/gists/{self._config.gist_id}"
        try:
            resp = requests.get(url, headers=self._gist_headers(), timeout=_TIMEOUT)
        except requests.RequestException as exc:
            raise StateError(f"Không đọc được Gist: {exc}") from exc
        if resp.status_code != 200:
            raise StateError(f"Gist GET {resp.status_code}: {resp.text[:200]}")
        node = (resp.json().get("files") or {}).get(_GIST_FILENAME)
        if not node:
            return {}
        try:
            return json.loads(node["content"])
        except (json.JSONDecodeError, ValueError, KeyError) as exc:
            raise StateError(f"Nội dung Gist hỏng: {exc}") from exc

    def _save_gist(self, payload: str) -> None:
        url = f"https://api.github.com/gists/{self._config.gist_id}"
        body = {"files": {_GIST_FILENAME: {"content": payload}}}
        try:
            resp = requests.patch(
                url, headers=self._gist_headers(), json=body, timeout=_TIMEOUT
            )
        except requests.RequestException as exc:
            raise StateError(f"Không ghi được Gist: {exc}") from exc
        if resp.status_code != 200:
            raise StateError(f"Gist PATCH {resp.status_code}: {resp.text[:200]}")
