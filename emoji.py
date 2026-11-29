ICONS = {
    "brand": "🛰",
    "credit": "💳",
    "search": "📡",
    "shield": "🪪",
    "vehicle": "🚘",
    "challan": "🚦",
    "tax": "🧾",
    "key": "🔑",
    "art": "🎨",
    "bank": "🏦",
    "post": "📮",
    "net": "🌐",
    "code": "🧬",
    "scrape": "🕸",
    "ok": "✅",
    "warn": "⚠️",
    "lock": "🔒",
    "spark": "⚡",
    "spin": "🔄",
    "clock": "⏳",
}

LIVE_FRAMES = [
    f"{ICONS['clock']} Connecting live engine...",
    f"{ICONS['spin']} Scanning live records...",
    f"{ICONS['spark']} Compiling response...",
]


def tag(name: str) -> str:
    return ICONS.get(name, "🛰")
