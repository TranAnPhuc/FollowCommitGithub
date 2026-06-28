"""Tiện ích format message Telegram (parse_mode=HTML).

Dùng HTML thay vì Markdown để escape an toàn hơn với tên branch/commit lạ.
"""
from __future__ import annotations

import html

GITHUB = "https://github.com"


def esc(text: object) -> str:
    """Escape ký tự đặc biệt HTML của Telegram (&, <, >)."""
    return html.escape(str(text), quote=False)


def link(text: object, url: str) -> str:
    return f'<a href="{esc(url)}">{esc(text)}</a>'


def repo_link(full_name: str) -> str:
    return link(full_name, f"{GITHUB}/{full_name}")


def truncate(text: str, limit: int = 100) -> str:
    text = text.replace("\n", " ").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"
