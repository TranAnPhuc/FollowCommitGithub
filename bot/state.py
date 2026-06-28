"""Lưu/đọc state giữa các lần chạy.

GitHub Actions không có ổ đĩa bền, nên dùng Gist secret làm store (backend
"gist"). Khi dev ở máy, dùng file local (backend "local").

State JSON:
{
  "last_seen_id": 12345678901,   # id event lớn nhất đã xử lý (int)
  "muted_repos": ["owner/repo"], # repo bị tắt thông báo
  "tg_offset": 0,                # offset cho Telegram getUpdates
  "digest_buffer": [             # gom cho daily digest
     {"ts": "...", "text": "..."}
  ]
}
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import requests

from .config import Config
from .errors import StateError

_GIST_FILENAME = "followgithub_state.json"
_LOCAL_PATH = Path("state.local.json")
_TIMEOUT = 15


@dataclass
class State:
    last_seen_id: int = 0
    muted_repos: list[str] = field(default_factory=list)
    tg_offset: int = 0
    digest_buffer: list[dict] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "State":
        return cls(
            last_seen_id=int(d.get("last_seen_id", 0) or 0),
            muted_repos=list(d.get("muted_repos", []) or []),
            tg_offset=int(d.get("tg_offset", 0) or 0),
            digest_buffer=list(d.get("digest_buffer", []) or []),
        )

    def to_dict(self) -> dict:
        return {
            "last_seen_id": self.last_seen_id,
            "muted_repos": self.muted_repos,
            "tg_offset": self.tg_offset,
            "digest_buffer": self.digest_buffer,
        }

    def is_muted(self, repo_full_name: str) -> bool:
        return repo_full_name.lower() in {r.lower() for r in self.muted_repos}


# ---------------------------------------------------------------------- #
class StateStore:
    """Lớp truy cập state, chọn backend theo config."""

    def __init__(self, config: Config):
        self._config = config

    def load(self) -> State:
        if self._config.state_backend == "gist":
            return self._load_gist()
        return self._load_local()

    def save(self, state: State) -> None:
        if self._config.state_backend == "gist":
            self._save_gist(state)
        else:
            self._save_local(state)

    # ----- local ------------------------------------------------------ #
    def _load_local(self) -> State:
        if not _LOCAL_PATH.exists():
            return State()
        try:
            return State.from_dict(json.loads(_LOCAL_PATH.read_text("utf-8")))
        except (json.JSONDecodeError, ValueError) as exc:
            raise StateError(f"state.local.json hỏng: {exc}") from exc

    def _save_local(self, state: State) -> None:
        _LOCAL_PATH.write_text(
            json.dumps(state.to_dict(), ensure_ascii=False, indent=2), "utf-8"
        )

    # ----- gist ------------------------------------------------------- #
    def _gist_headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._config.gist_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "followgithub-bot",
        }

    def _load_gist(self) -> State:
        url = f"https://api.github.com/gists/{self._config.gist_id}"
        try:
            resp = requests.get(url, headers=self._gist_headers(), timeout=_TIMEOUT)
        except requests.RequestException as exc:
            raise StateError(f"Không đọc được Gist: {exc}") from exc
        if resp.status_code != 200:
            raise StateError(f"Gist GET {resp.status_code}: {resp.text[:200]}")
        files = resp.json().get("files", {})
        node = files.get(_GIST_FILENAME)
        if not node:  # gist mới chưa có file -> state rỗng
            return State()
        try:
            return State.from_dict(json.loads(node["content"]))
        except (json.JSONDecodeError, ValueError, KeyError) as exc:
            raise StateError(f"Nội dung Gist hỏng: {exc}") from exc

    def _save_gist(self, state: State) -> None:
        url = f"https://api.github.com/gists/{self._config.gist_id}"
        payload = {
            "files": {
                _GIST_FILENAME: {
                    "content": json.dumps(
                        state.to_dict(), ensure_ascii=False, indent=2
                    )
                }
            }
        }
        try:
            resp = requests.patch(
                url, headers=self._gist_headers(), json=payload, timeout=_TIMEOUT
            )
        except requests.RequestException as exc:
            raise StateError(f"Không ghi được Gist: {exc}") from exc
        if resp.status_code != 200:
            raise StateError(f"Gist PATCH {resp.status_code}: {resp.text[:200]}")
