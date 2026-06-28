"""Đọc cấu hình từ biến môi trường (và .env nếu chạy local).

Không phụ thuộc thư viện ngoài: tự parse .env đơn giản để dev không cần
cài python-dotenv. Trên GitHub Actions các biến đến từ Secrets.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ConfigError


def _load_dotenv(path: Path) -> None:
    """Nạp .env vào os.environ nếu file tồn tại. Không ghi đè biến đã có."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


@dataclass(frozen=True)
class Config:
    tg_token: str
    tg_chat_id: str
    gh_pat: str
    state_backend: str  # "local" | "gist"
    gist_id: str
    gist_token: str
    gh_username: str  # có thể rỗng -> sẽ tự lấy từ /user
    allowed_chat_ids: tuple[str, ...] = ()  # ai được /setup (ngoài owner)
    allow_public_signup: bool = False  # true => ai cũng /setup được (cẩn thận)
    max_users: int = 20

    @property
    def has_github(self) -> bool:
        return bool(self.gh_pat)

    def can_register(self, chat_id: str) -> bool:
        """chat_id có được phép đăng ký multi-user không?"""
        cid = str(chat_id)
        if cid == str(self.tg_chat_id):
            return True
        if self.allow_public_signup:
            return True
        return cid in self.allowed_chat_ids


def load_config(dotenv_path: str | os.PathLike = ".env") -> Config:
    """Đọc config. Bắt buộc có TG_TOKEN + TG_CHAT_ID; GH_PAT cần khi muốn poll."""
    _load_dotenv(Path(dotenv_path))

    tg_token = os.environ.get("TG_TOKEN", "").strip()
    tg_chat_id = os.environ.get("TG_CHAT_ID", "").strip()
    if not tg_token:
        raise ConfigError("Thiếu TG_TOKEN")
    if not tg_chat_id:
        raise ConfigError("Thiếu TG_CHAT_ID")

    state_backend = os.environ.get("STATE_BACKEND", "local").strip().lower()
    if state_backend not in ("local", "gist"):
        raise ConfigError(f"STATE_BACKEND không hợp lệ: {state_backend!r}")

    if state_backend == "gist":
        if not os.environ.get("GIST_ID", "").strip():
            raise ConfigError("STATE_BACKEND=gist nhưng thiếu GIST_ID")
        if not os.environ.get("GIST_TOKEN", "").strip():
            raise ConfigError("STATE_BACKEND=gist nhưng thiếu GIST_TOKEN")

    allowed = tuple(
        c.strip()
        for c in os.environ.get("ALLOWED_CHAT_IDS", "").split(",")
        if c.strip()
    )
    allow_public = os.environ.get("ALLOW_PUBLIC_SIGNUP", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )

    return Config(
        tg_token=tg_token,
        tg_chat_id=tg_chat_id,
        gh_pat=os.environ.get("GH_PAT", "").strip(),
        state_backend=state_backend,
        gist_id=os.environ.get("GIST_ID", "").strip(),
        gist_token=os.environ.get("GIST_TOKEN", "").strip(),
        gh_username=os.environ.get("GH_USERNAME", "").strip(),
        allowed_chat_ids=allowed,
        allow_public_signup=allow_public,
    )
