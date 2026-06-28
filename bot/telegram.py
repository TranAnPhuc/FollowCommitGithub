"""Gọi Telegram Bot API trực tiếp bằng requests.

Cron-only nên KHÔNG dùng python-telegram-bot (giả định long-running). Mỗi lần
chạy ta tự gọi sendMessage / getUpdates.
"""
from __future__ import annotations

import time
from typing import Any

import requests

from .errors import TelegramError

_TIMEOUT = 15
_MAX_LEN = 4096


class TelegramClient:
    def __init__(self, token: str, chat_id: str):
        self._base = f"https://api.telegram.org/bot{token}"
        self._chat_id = chat_id
        self._session = requests.Session()

    def _call(self, method: str, payload: dict) -> Any:
        url = f"{self._base}/{method}"
        try:
            resp = self._session.post(url, json=payload, timeout=_TIMEOUT)
        except requests.RequestException as exc:
            raise TelegramError(f"Telegram {method} lỗi mạng: {exc}") from exc

        if resp.status_code == 429:
            retry = (resp.json().get("parameters") or {}).get("retry_after", 1)
            raise TelegramError("Telegram flood control", retry_after=float(retry))
        data = resp.json()
        if not data.get("ok"):
            raise TelegramError(
                f"Telegram {method}: {data.get('description', resp.text[:200])}"
            )
        return data.get("result")

    def send_message(self, text: str, *, to: str | None = None) -> None:
        """Gửi 1 message (HTML). Tự cắt nếu vượt 4096 ký tự. Tự retry khi flood."""
        chat = to or self._chat_id
        body = text if len(text) <= _MAX_LEN else text[: _MAX_LEN - 1] + "…"
        for attempt in range(3):
            try:
                self._call(
                    "sendMessage",
                    {
                        "chat_id": chat,
                        "text": body,
                        "parse_mode": "HTML",
                        "disable_web_page_preview": True,
                    },
                )
                return
            except TelegramError as exc:
                if exc.retry_after and attempt < 2:
                    time.sleep(exc.retry_after)
                    continue
                raise

    def get_updates(self, offset: int, *, timeout: int = 0) -> list[dict]:
        """Lấy update đang chờ (commands). offset = update_id cuối + 1."""
        result = self._call(
            "getUpdates",
            {"offset": offset, "timeout": timeout, "allowed_updates": ["message"]},
        )
        return result or []
