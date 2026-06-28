"""Gọi GitHub Events API có xác thực.

Vì sao polling chứ không webhook: ta cần bắt hoạt động trên CẢ repo bạn cộng
tác nhưng không sở hữu (không có quyền gắn webhook). Endpoint
/users/{user}/received_events trả về feed hoạt động xuyên repo.

Lưu ý GitHub: received_events chỉ chứa event PUBLIC của người khác; event của
chính bạn (kể cả private) xuất hiện trong /users/{user}/events.
"""
from __future__ import annotations

import time
from typing import Any

import requests

from .errors import (
    GitHubAPIError,
    GitHubAuthError,
    GitHubRateLimitError,
)

API_ROOT = "https://api.github.com"
_TIMEOUT = 15
_RETRIES = 3


class GitHubClient:
    def __init__(self, pat: str, username: str = ""):
        self._pat = pat
        self._username = username
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {pat}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "followgithub-bot",
            }
        )

    # ------------------------------------------------------------------ #
    def _get(self, path: str, params: dict | None = None) -> Any:
        url = f"{API_ROOT}{path}"
        last_exc: Exception | None = None
        for attempt in range(_RETRIES):
            try:
                resp = self._session.get(url, params=params, timeout=_TIMEOUT)
            except requests.RequestException as exc:  # network/timeout
                last_exc = exc
                time.sleep(2 ** attempt)
                continue

            if resp.status_code == 401:
                raise GitHubAuthError("PAT GitHub không hợp lệ hoặc hết hạn (401)")

            if resp.status_code in (403, 429):
                remaining = resp.headers.get("X-RateLimit-Remaining")
                if remaining == "0" or resp.status_code == 429:
                    reset = resp.headers.get("X-RateLimit-Reset")
                    raise GitHubRateLimitError(
                        "Hết quota GitHub",
                        reset_epoch=int(reset) if reset and reset.isdigit() else None,
                    )
                raise GitHubAPIError(f"GitHub 403: {resp.text[:200]}")

            if resp.status_code >= 500:
                last_exc = GitHubAPIError(f"GitHub {resp.status_code}")
                time.sleep(2 ** attempt)
                continue

            if resp.status_code != 200:
                raise GitHubAPIError(
                    f"GitHub {resp.status_code}: {resp.text[:200]}"
                )

            return resp.json()

        raise GitHubAPIError(f"GitHub không phản hồi sau {_RETRIES} lần: {last_exc}")

    # ------------------------------------------------------------------ #
    def whoami(self) -> str:
        """Trả về login của chủ PAT (cache vào self._username)."""
        if self._username:
            return self._username
        data = self._get("/user")
        login = data.get("login")
        if not login:
            raise GitHubAPIError("Không lấy được login từ /user")
        self._username = login
        return login

    def fetch_events(self, per_page: int = 100) -> list[dict]:
        """Gộp received_events + events của user, khử trùng theo id.

        Trả về danh sách event (dict thô của GitHub), CHƯA lọc theo last_seen.
        """
        user = self.whoami()
        merged: dict[str, dict] = {}
        for path in (
            f"/users/{user}/received_events",
            f"/users/{user}/events",
        ):
            data = self._get(path, params={"per_page": per_page})
            if not isinstance(data, list):
                raise GitHubAPIError(f"{path} không trả về list")
            for ev in data:
                ev_id = ev.get("id")
                if ev_id:
                    merged[ev_id] = ev
        return list(merged.values())
