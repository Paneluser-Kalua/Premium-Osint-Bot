import os


def _env(key: str, default: str) -> str:
    val = os.getenv(key, default)
    return val.strip() if val else default


BOT_TOKEN = _env("BOT_TOKEN", "9225285092:AAG9I7FwxhWfOvTsc1lodAfko1B4s_FVS5A")
ADMIN_ID = int(_env("ADMIN_ID", "8921757085"))

FORCE_CHANNEL = _env("FORCE_CHANNEL", "@KaluaApiStore")
FORCE_CHANNEL_URL = _env("FORCE_CHANNEL_URL", "https://t.me/KaluaApiStore")
ADMIN_HANDLE = _env("ADMIN_HANDLE", "@KaluaApiAdmin")

UPI_ID = _env("UPI_ID", "9060793014@ibl")
UPI_HOLDER = _env("UPI_HOLDER", "Satyam Sahni")

FREE_CREDITS = int(_env("FREE_CREDITS", "5"))
SEARCH_COST = int(_env("SEARCH_COST", "1"))
MIN_CUSTOM_INR = int(_env("MIN_CUSTOM_INR", "20"))
INR_PER_CREDIT = float(_env("INR_PER_CREDIT", "1.5"))
DB_PATH = _env("DB_PATH", "bot_data.json")
REQUEST_TIMEOUT = int(_env("REQUEST_TIMEOUT", "25"))

PLANS = {
    "pack_50": {"credits": 50, "price": 79, "label": "50 Credits — ₹79"},
    "pack_120": {"credits": 120, "price": 149, "label": "120 Credits — ₹149"},
    "pack_280": {"credits": 280, "price": 299, "label": "280 Credits — ₹299"},
    "pack_650": {"credits": 650, "price": 599, "label": "650 Credits — ₹599"},
}

ENDPOINTS = {
    "num_normal": "https://bronx-ultra-king.duckdns.org/api/custom/num-444?key=top&num={q}",
    "num_advance": "https://bronx-ultra-king.duckdns.org/api/custom/num-hitek?key=top&num={q}",
    "num_deep": "https://bronx-ultra-king.duckdns.org/api/custom/num-hitek?key=top&num={q}",
    "aadhar_advance": "https://bronx-ultra-king.duckdns.org/api/custom/adhar22?key=top&num={q}",
    "num_to_aadhar": "https://bronx-ultra-king.duckdns.org/api/custom/num-adhar?key=top&num={q}",
    "num_to_aadhar_v2": "https://bronx-ultra-king.duckdns.org/api/custom/num-adharv2?key=top&num={q}",
    "tg_scan": "https://bronx-ultra-king.duckdns.org/api/custom/telegram-scan?key=top&id={q}",
    "tg_user": "https://kaluuaastore.vercel.app/api/lookup?user={q}",
    "vehicle_advance": "https://bronx-ultra-king.duckdns.org/api/custom/ve2?key=top&num={q}",
    "vehicle_advance_v2": "https://bronx-ultra-king.duckdns.org/api/custom/ve1?key=top&num={q}",
    "vehicle_owner_v2": "https://bronx-ultra-king.duckdns.org/api/custom/vh-num4?key=top&num={q}",
    "challan": "https://kaalua-store.vercel.app/challan?v={q}",
    "pan_to_gst": "https://bronx-ultra-king.duckdns.org/api/custom/pan-gst?key=top&num={q}",
    "gst_to_pan": "https://bronx-ultra-king.duckdns.org/api/custom/gst-pan?key=top&num={q}",
    "pan_advance": "https://bronx-ultra-king.duckdns.org/api/custom/panadv?key=top&num={q}",
    "pak_num": "https://kalluua-store.vercel.app/pak?pak_num={q}",
    "insta": "https://kalluua-store.vercel.app/insta?username={q}",
    "id_lookup": "https://kaluaastore.vercel.app/api/id?id={q}",
    "ifsc": "https://kalua-store.vercel.app/api/ifsc?ifsc={q}",
    "pincode": "https://kaluaa-store.vercel.app/api/pincode?pincode={q}",
    "ip": "https://kaluua-store.vercel.app/api/ip?ip={q}",
    "github": "https://kalua-storee.vercel.app/api/github?user={q}",
    "ai_image": "https://kalua-storre.vercel.app/api/image?prompt={q}",
    "scraper": "https://kaluastore.vercel.app/api/scrape?url={q}",
}

MASKED_TERMS = [
    "bronx-ultra-king.duckdns.org",
    "bronx-ultra-king",
    "duckdns.org",
    "/api/custom/",
    "num-444",
    "num-hitek",
    "adhar22",
    "num-adharv2",
    "num-adhar",
    "telegram-scan",
    "vh-num4",
    "pan-gst",
    "gst-pan",
    "panadv",
    "ve2",
    "ve1",
    "key=top",
    "BRONX_ULTRA",
    "kalluua-store",
    "kaluuaastore",
    "kaluuaa-store",
    "kaalua-store",
    "kaluaastore",
    "kalua-sms-edge",
    "kalua-store",
    "kaluaa-store",
    "kalua-storee",
    "kalua-storre",
    "kaluastore",
    "vercel.app",
]
