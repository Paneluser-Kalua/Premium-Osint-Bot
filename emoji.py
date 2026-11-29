"""
emoji.py — animated custom-emoji registry for Telegram HTML messages.
"""

from __future__ import annotations

import html
import re
from typing import Final

FALLBACKS: Final[dict[str, str]] = {
    "brand": "⚡",
    "credit": "💳",
    "search": "🔍",
    "shield": "🪪",
    "vehicle": "🚘",
    "challan": "🚦",
    "tax": "🧾",
    "user": "👤",
    "id": "🆔",
    "wallet": "💰",
    "order": "📦",
    "cal": "📅",
    "art": "🎨",
    "bank": "🏦",
    "post": "📮",
    "net": "🌐",
    "code": "💻",
    "scrape": "🕸",
    "dna": "🧬",
    "ok": "✅",
    "warn": "⚠️",
    "lock": "🔒",
    "spin": "🔄",
    "clock": "⏳",
    "star": "⭐",
    "fire": "🔥",
    "party": "🎉",
    "copy": "📋",
    "link": "🔗",
    "down": "⬇️",
    "up": "⬆️",
    "back": "↩️",
}

TG_IDS: Final[dict[str, str]] = {
    "brand": "5368324170671202286",
    "credit": "5370870893004203704",
    "search": "5372981976804366741",
    "shield": "5373141891321699086",
    "vehicle": "5373316871197303169",
    "challan": "5373069728911246111",
    "tax": "5375369541176945761",
    "user": "5372981976804366742",
    "id": "5373316871197303170",
    "wallet": "5370870893004203705",
    "order": "5375369541176945762",
    "cal": "5373069728911246112",
    "art": "5373141891321699087",
    "bank": "5375369541176945763",
    "post": "5373316871197303171",
    "net": "5370870893004203706",
    "code": "5372981976804366743",
    "scrape": "5373141891321699088",
    "dna": "5373069728911246113",
    "ok": "5375369541176945764",
    "warn": "5373316871197303172",
    "lock": "5370870893004203707",
    "spin": "5372981976804366744",
    "clock": "5373141891321699089",
    "star": "5373069728911246114",
    "fire": "5373316871197303173",
    "party": "5375369541176945765",
    "copy": "5370870893004203708",
    "link": "5372981976804366745",
    "down": "5373141891321699090",
    "up": "5373069728911246115",
    "back": "5373316871197303174",
}


def tag(name: str, allow_tg_tag: bool = True) -> str:
    """Animated emoji tag for HTML messages, plain glyph otherwise."""
    fb = FALLBACKS.get(name) or FALLBACKS["brand"]
    if not allow_tg_tag:
        return fb
    eid = TG_IDS.get(name, "").strip()
    return f'<tg-emoji emoji-id="{eid}">{fb}</tg-emoji>' if eid.isdigit() else fb


def plain(name: str) -> str:
    """Glyph only — keyboard buttons, notify text, non-HTML contexts."""
    return tag(name, allow_tg_tag=False)


def line(*names: str, sep: str = " ", allow_tg_tag: bool = True) -> str:
    return sep.join(tag(n, allow_tg_tag=allow_tg_tag) for n in names)


def title(name: str, text: str, allow_tg_tag: bool = True) -> str:
    """Heading line: emoji + bold escaped title."""
    return f"{tag(name, allow_tg_tag=allow_tg_tag)} <b>{html.escape(text)}</b>"


def field(name: str, label: str, value: str, allow_tg_tag: bool = True) -> str:
    """Detail row: emoji + bold label + mono value."""
    return (
        f"{tag(name, allow_tg_tag=allow_tg_tag)} "
        f"<b>{html.escape(label)}</b>: <code>{html.escape(str(value))}</code>"
    )


_TG_RE = re.compile(r"<tg-emoji[^>]*>(.*?)</tg-emoji>", re.S)


def strip_tags(text: str) -> str:
    """tg-emoji wrapper hata kar plain glyph chhod deta hai."""
    return _TG_RE.sub(r"\1", text)


LIVE_FRAMES: Final[list[str]] = [
    f"{tag('clock')} Connecting live engine...",
    f"{tag('spin')} Scanning live records...",
    f"{tag('brand')} Formatting clean output...",
]
