"""Quyết định một event có nên gửi cho user không, và có đang trong giờ yên lặng.

Tách riêng để test thuần, không I/O.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .events import event_kind
from .state import UserPrefs

VN_TZ = timezone(timedelta(hours=7))  # Việt Nam UTC+7, không DST


def should_notify(prefs: UserPrefs, ev: dict) -> bool:
    """Áp dụng mute theo loại, mute theo repo, và chế độ watch-only."""
    repo = (ev.get("repo") or {}).get("name", "")
    kind = event_kind(ev)

    if kind is not None and kind in prefs.muted_types:
        return False
    if repo and prefs.is_muted(repo):
        return False
    if prefs.watch_only:
        if not repo or not prefs.is_watched(repo):
            return False
    return True


def in_quiet_hours(prefs: UserPrefs, now: datetime | None = None) -> bool:
    """True nếu thời điểm hiện tại (giờ VN) nằm trong khung yên lặng.

    quiet_start/quiet_end là giờ 0-23. Hỗ trợ khung qua nửa đêm (vd 22 -> 7).
    """
    if prefs.quiet_start is None or prefs.quiet_end is None:
        return False
    s, e = prefs.quiet_start, prefs.quiet_end
    if s == e:
        return False
    now = now or datetime.now(VN_TZ)
    h = now.astimezone(VN_TZ).hour if now.tzinfo else now.hour
    if s < e:
        return s <= h < e
    return h >= s or h < e  # khung qua nửa đêm
