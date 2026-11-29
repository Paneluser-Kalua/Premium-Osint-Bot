import html
import io
import json
import os
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
import requests
import telebot
from telebot import types

try:
    import qrcode
except Exception:
    qrcode = None

from config import (
    ADMIN_HANDLE,
    ADMIN_ID,
    BOT_TOKEN,
    ENDPOINTS,
    FORCE_CHANNEL,
    FORCE_CHANNEL_URL,
    FREE_CREDITS,
    INR_PER_CREDIT,
    MASKED_TERMS,
    MIN_CUSTOM_INR,
    PLANS,
    REQUEST_TIMEOUT,
    SEARCH_COST,
    UPI_HOLDER,
    UPI_ID,
)
from db import (
    consume_credit,
    deduct_credits,
    fetch_order,
    format_date,
    get_all_user_ids,
    get_pending_orders,
    get_system_metrics,
    get_user_orders,
    get_user_record,
    grant_credits,
    register_or_update_user,
    restore_credit,
    save_payment_order,
    set_exact_credits,
    set_order_status,
)
from emoji import LIVE_FRAMES, field, plain, strip_tags, tag, title

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# (key, plain_btn_label, html_header_label, prompt)
SERVICES = [
    ("num_normal", f"{plain('search')} Num Info Normal", title("search", "Num Info Normal"), "Enter mobile number:"),
    ("num_advance", f"{plain('fire')} Num Info Advance", title("fire", "Num Info Advance"), "Enter mobile number:"),
    ("num_deep", f"{plain('search')} Num Info Deep", title("search", "Num Info Deep"), "Enter mobile number:"),
    ("aadhar_advance", f"{plain('shield')} ID Info Advance", title("shield", "ID Info Advance"), "Enter target ID number:"),
    ("num_to_aadhar", f"{plain('shield')} Num To ID Normal", title("shield", "Num To ID Normal"), "Enter mobile number:"),
    ("num_to_aadhar_v2", f"{plain('shield')} Num To ID V2", title("shield", "Num To ID V2"), "Enter mobile number:"),
    ("tg_scan", f"{plain('search')} TG ID Scan", title("search", "TG ID Scan"), "Enter Telegram ID (e.g. 7530266953):"),
    ("tg_user", f"{plain('search')} TG User Lookup", title("search", "TG User Lookup"), "Enter Telegram username:"),
    ("vehicle_advance", f"{plain('vehicle')} Vehicle Advance", title("vehicle", "Vehicle Advance"), "Enter vehicle no (e.g. MH46BV8300):"),
    ("vehicle_advance_v2", f"{plain('vehicle')} Vehicle Advance V2", title("vehicle", "Vehicle Advance V2"), "Enter vehicle no (e.g. MH46BV8300):"),
    ("vehicle_owner_v2", f"{plain('vehicle')} Vehicle Owner V2", title("vehicle", "Vehicle Owner V2"), "Enter vehicle no (e.g. MH46BV8300):"),
    ("challan", f"{plain('challan')} Vehicle Challan", title("challan", "Vehicle Challan"), "Enter vehicle no (e.g. WB06F2181):"),
    ("pan_to_gst", f"{plain('tax')} PAN To GST", title("tax", "PAN To GST"), "Enter PAN no (e.g. ANXPV7978A):"),
    ("gst_to_pan", f"{plain('tax')} GST To PAN", title("tax", "GST To PAN"), "Enter GST no (e.g. 24ANXPV7978A1Z5):"),
    ("pan_advance", f"{plain('shield')} PAN Advance", title("shield", "PAN Advance"), "Enter PAN no (e.g. BNZPM2501F):"),
    ("pak_num", f"{plain('shield')} Pak Num Lookup", title("shield", "Pak Num Lookup"), "Enter number (e.g. 3840393463961):"),
    ("insta", f"{plain('user')} Insta Profile", title("user", "Insta Profile"), "Enter Instagram username:"),
    ("id_lookup", f"{plain('shield')} ID Lookup", title("shield", "ID Lookup"), "Enter ID value to lookup:"),
    ("ifsc", f"{plain('bank')} IFSC Info", title("bank", "IFSC Info"), "Enter IFSC (e.g. SBIN0000001):"),
    ("pincode", f"{plain('post')} Pincode Info", title("post", "Pincode Info"), "Enter pincode (e.g. 110001):"),
    ("ip", f"{plain('net')} IP To Info", title("net", "IP To Info"), "Enter IP (e.g. 8.8.8.8):"),
    ("github", f"{plain('code')} GitHub Info", title("code", "GitHub Info"), "Enter GitHub user (e.g. octocat):"),
    ("ai_image", f"{plain('art')} AI Image Gen", title("art", "AI Image Gen"), "Enter image prompt:"),
    ("scraper", f"{plain('scrape')} Web Scraper", title("scrape", "Web Scraper"), "Enter URL (https://...):"),
]

SERVICE_MAP = {key: (btn_lbl, hdr_lbl, prompt) for key, btn_lbl, hdr_lbl, prompt in SERVICES}
PENDING_STATE = {}


def safe_send(chat_id: int, text: str, **kwargs):
    try:
        return bot.send_message(chat_id, text, **kwargs)
    except Exception:
        return bot.send_message(chat_id, strip_tags(text), **kwargs)


def safe_edit(text: str, chat_id: int, message_id: int, **kwargs):
    try:
        return bot.edit_message_text(text, chat_id, message_id, **kwargs)
    except Exception:
        try:
            return bot.edit_message_text(strip_tags(text), chat_id, message_id, **kwargs)
        except Exception:
            return None


def safe_photo(chat_id: int, photo, caption: str = "", **kwargs):
    try:
        return bot.send_photo(chat_id, photo, caption=caption, **kwargs)
    except Exception:
        if hasattr(photo, "seek"):
            photo.seek(0)
        return bot.send_photo(chat_id, photo, caption=strip_tags(caption), **kwargs)


def sanitize_output(text_val: str) -> str:
    cleaned = str(text_val or "")
    for term in MASKED_TERMS:
        cleaned = cleaned.replace(term, "private-node")
    return html.escape(cleaned)


def build_upi_link(amount: float, note: str = "Credit Pack") -> str:
    amt_str = f"{amount:.2f}" if isinstance(amount, float) and not amount.is_integer() else f"{int(amount)}"
    return (
        f"upi://pay?pa={urllib.parse.quote(UPI_ID)}"
        f"&pn={urllib.parse.quote(UPI_HOLDER)}"
        f"&am={amt_str}&cu=INR"
        f"&tn={urllib.parse.quote(note)}"
    )


def generate_upi_qr(upi_uri: str) -> io.BytesIO | None:
    if qrcode is None:
        return None
    try:
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=4,
        )
        qr.add_data(upi_uri)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        buf.name = "upi_qr.png"
        return buf
    except Exception:
        return None


def is_channel_member(user_id: int) -> bool:
    if user_id == ADMIN_ID:
        return True
    try:
        member = bot.get_chat_member(FORCE_CHANNEL, user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception:
        return False


def build_force_join_keyboard() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(types.InlineKeyboardButton(f"{plain('user')} Join {FORCE_CHANNEL}", url=FORCE_CHANNEL_URL))
    kb.add(types.InlineKeyboardButton(f"{plain('ok')} Verify Membership", callback_data="verify_join"))
    return kb


def build_bottom_reply_keyboard() -> types.ReplyKeyboardMarkup:
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(
        types.KeyboardButton(f"{plain('search')} Search"),
        types.KeyboardButton(f"{plain('wallet')} Wallet"),
        types.KeyboardButton(f"{plain('credit')} Add Balance"),
        types.KeyboardButton(f"{plain('order')} My Orders"),
        types.KeyboardButton(f"{plain('user')} Profile"),
        types.KeyboardButton("💬 Support"),
    )
    return kb


def build_services_inline_keyboard() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    buttons = [
        types.InlineKeyboardButton(btn_lbl, callback_data=f"svc:{key}")
        for key, btn_lbl, _, _ in SERVICES
    ]
    kb.add(*buttons)
    kb.add(types.InlineKeyboardButton(f"{plain('wallet')} Wallet", callback_data="wallet_view"))
    return kb


def build_shop_inline_keyboard() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    for key, plan in PLANS.items():
        kb.add(
            types.InlineKeyboardButton(
                f"{plain('credit')} {plan['label']} (+{plan['credits']} cr)",
                callback_data=f"plan:{key}",
            )
        )
    kb.add(
        types.InlineKeyboardButton(f"{plain('brand')} Custom Amount (INR)", callback_data="custom_amt")
    )
    return kb


def build_wallet_inline_keyboard() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f"{plain('credit')} Add Balance", callback_data="custom_amt"),
        types.InlineKeyboardButton(f"{plain('order')} My Orders", callback_data="orders_view"),
    )
    return kb


def build_profile_inline_keyboard() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(f"{plain('wallet')} Wallet", callback_data="wallet_view"),
        types.InlineKeyboardButton(f"{plain('order')} Orders", callback_data="orders_view"),
    )
    kb.add(types.InlineKeyboardButton(f"{plain('brand')} Main Menu", callback_data="home_menu"))
    return kb


def build_checkout_inline_keyboard(order_token: str) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton(
            f"{plain('credit')} Submit Payment Screenshot",
            callback_data=f"enter_utr:{order_token}",
        )
    )
    kb.add(types.InlineKeyboardButton("❌ Cancel", callback_data="cancel_checkout"))
    return kb


def render_welcome_card(user_id: int, first_name: str, is_new_user: bool = False) -> str:
    rec = get_user_record(user_id)
    safe_name = html.escape(first_name or "Member")
    bonus_line = (
        f"{tag('party')} <b>Welcome Bonus:</b> <code>+{FREE_CREDITS} Free Credits</code>\n"
        if is_new_user
        else ""
    )
    return (
        f"{tag('brand')} <b>Welcome to Kalua Hub</b> {tag('brand')}\n\n"
        f"{bonus_line}"
        f"{tag('user')} <b>Name:</b> {safe_name}\n"
        f"{field('id', 'User ID', str(user_id))}\n"
        f"{tag('wallet')} <b>Balance:</b> <code>{rec.get('credits', 0)}</code> credits\n"
        f"{field('search', 'Total Searches', str(rec.get('total_searches', 0)))}\n"
        f"{field('order', 'Total Orders', str(rec.get('total_orders', 0)))}\n"
        f"{field('clock', 'Active Orders', str(rec.get('active_orders', 0)))}\n\n"
        f"{tag('star')} Instant Lookup • {tag('fire')} Fast • {tag('lock')} Private\n"
        f"{tag('search')} Use the menu below to get started:"
    )


def render_wallet_card(user_id: int, first_name: str) -> str:
    rec = get_user_record(user_id)
    joined_str = format_date(rec.get("joined_at", int(time.time())))
    return (
        f"{title('wallet', 'My Wallet')}\n\n"
        f"{tag('user')} <b>User:</b> {html.escape(first_name or 'Member')}\n"
        f"{field('id', 'User ID', str(user_id))}\n"
        f"{tag('wallet')} <b>Balance:</b> <code>{rec.get('credits', 0)}</code> credits\n"
        f"{field('search', 'Total Searches', str(rec.get('total_searches', 0)))}\n"
        f"{field('order', 'Total Orders', str(rec.get('total_orders', 0)))}\n"
        f"{field('cal', 'Joined', joined_str)}"
    )


def render_profile_card(user_id: int, first_name: str, username: str) -> str:
    rec = get_user_record(user_id)
    safe_name = html.escape(first_name or rec.get("first_name") or "Member")
    uname = username or rec.get("username") or ""
    uname_display = f"@{html.escape(uname)}" if uname else "Not set"
    joined_str = format_date(rec.get("joined_at", int(time.time())))
    return (
        f"{title('user', 'My Profile')}\n\n"
        f"{tag('user')} <b>Name:</b> {safe_name}\n"
        f"{tag('brand')} <b>Username:</b> {uname_display}\n"
        f"{field('id', 'User ID', str(user_id))}\n"
        f"{tag('wallet')} <b>Balance:</b> <code>{rec.get('credits', 0)}</code> credits\n"
        f"{field('order', 'Total Orders', str(rec.get('total_orders', 0)))}\n"
        f"{field('clock', 'Active Orders', str(rec.get('active_orders', 0)))}\n"
        f"{field('cal', 'Joined', joined_str)}"
    )


def render_orders_text(uid: int) -> str:
    orders = get_user_orders(uid, limit=6)
    if not orders:
        return f"{title('order', 'My Orders')}\n\nNo orders found yet."
    lines = [f"{title('order', 'Recent Orders')}\n━━━━━━━━━━━━━━━━━━━━━━"]
    for o in orders:
        st = str(o.get("status", "pending")).upper()
        icon = tag("ok") if st == "APPROVED" else (tag("warn") if st == "REJECTED" else tag("clock"))
        lines.append(
            f"{icon} <code>{html.escape(str(o.get('order_id')))}</code> | "
            f"<b>+{o.get('credits')} cr</b> | <b>{html.escape(st)}</b>"
        )
    return "\n".join(lines)


def send_checkout_qr(chat_id: int, uid: int, label: str, credits: int, amount: float) -> None:
    token = f"CHK{int(time.time())}{str(uid)[-3:]}"
    PENDING_STATE[uid] = {
        "mode": "await_utr_or_btn",
        "token": token,
        "label": label,
        "credits": int(credits),
        "amount": float(amount),
    }
    upi_link = build_upi_link(amount, note=f"{credits} Credits")
    qr_buf = generate_upi_qr(upi_link)
    amt_display = f"₹{amount:.2f}" if isinstance(amount, float) and not amount.is_integer() else f"₹{int(amount)}"

    caption = (
        f"{title('credit', f'Deposit {amt_display}')}\n\n"
        f"{field('wallet', 'UPI ID', UPI_ID)}\n"
        f"{tag('user')} <b>Holder:</b> <b>{html.escape(UPI_HOLDER)}</b>\n"
        f"{tag('credit')} <b>Amount:</b> <b>{amt_display}</b> (<code>+{int(credits)} cr</code>)\n\n"
        f"1. Scan QR or pay to UPI ID\n"
        f"2. Tap button below and send screenshot\n"
        f"3. Or enter 12-digit UTR directly"
    )

    if qr_buf is not None:
        safe_photo(chat_id, qr_buf, caption=caption, reply_markup=build_checkout_inline_keyboard(token))
    else:
        safe_send(chat_id, caption, reply_markup=build_checkout_inline_keyboard(token))


def format_payload(service_key: str, query: str, payload) -> str:
    _, hdr_lbl, _ = SERVICE_MAP[service_key]
    safe_q = html.escape(query)

    if isinstance(payload, dict):
        rows = []
        for k, v in list(payload.items())[:35]:
            raw_v = json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
            rows.append(
                f"• <b>{sanitize_output(str(k))}:</b> <code>{sanitize_output(raw_v[:240])}</code>"
            )
        body = "\n".join(rows) if rows else "No records found."
    elif isinstance(payload, list):
        dumped = json.dumps(payload[:20], indent=2, ensure_ascii=False)[:2000]
        body = f"<code>{sanitize_output(dumped)}</code>"
    else:
        body = f"<code>{sanitize_output(str(payload)[:2000])}</code>"

    return (
        f"{hdr_lbl}\n"
        f"{field('search', 'Query', safe_q)}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{body}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{tag('star')} Support: {html.escape(ADMIN_HANDLE)}"
    )


def run_lookup_job(chat_id: int, user_id: int, service_key: str, query: str) -> None:
    rec = get_user_record(user_id)
    if int(rec.get("credits", 0)) < SEARCH_COST:
        safe_send(
            chat_id,
            f"{tag('lock')} <b>Insufficient Credits!</b>\n"
            f"1 search costs <b>{SEARCH_COST} credit</b>.\n"
            f"Select a pack below to recharge:",
            reply_markup=build_shop_inline_keyboard(),
        )
        return

    if not consume_credit(user_id, SEARCH_COST):
        safe_send(
            chat_id,
            f"{tag('warn')} Credit deduction failed. Please try again.",
            reply_markup=build_bottom_reply_keyboard(),
        )
        return

    status_msg = safe_send(
        chat_id,
        f"{LIVE_FRAMES[0]}\n<code>{html.escape(query)}</code>",
    )

    safe_edit(
        f"{LIVE_FRAMES[1]}\n<code>{html.escape(query)}</code>",
        chat_id,
        status_msg.message_id,
    )

    endpoint_tpl = ENDPOINTS.get(service_key)
    encoded_q = urllib.parse.quote(query.strip(), safe="")
    target_url = endpoint_tpl.format(q=encoded_q)

    try:
        resp = requests.get(
            target_url,
            timeout=REQUEST_TIMEOUT,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        safe_edit(
            f"{LIVE_FRAMES[2]}\n<code>{html.escape(query)}</code>",
            chat_id,
            status_msg.message_id,
        )

        content_type = resp.headers.get("Content-Type", "").lower()

        if service_key == "ai_image" and "image" in content_type and resp.status_code == 200:
            try:
                bot.delete_message(chat_id, status_msg.message_id)
            except Exception:
                pass
            rem = get_user_record(user_id).get("credits", 0)
            safe_photo(
                chat_id,
                io.BytesIO(resp.content),
                caption=f"{tag('art')} <b>AI Image Ready</b> • {tag('wallet')} Left: <code>{rem}</code> cr",
                reply_markup=build_bottom_reply_keyboard(),
            )
            return

        if resp.status_code >= 400:
            restore_credit(user_id, SEARCH_COST)
            safe_edit(
                f"{tag('warn')} <b>Service Unavailable</b>\n"
                f"Your <b>{SEARCH_COST} credit</b> has been refunded.",
                chat_id,
                status_msg.message_id,
            )
            return

        try:
            parsed_data = resp.json()
        except ValueError:
            parsed_data = resp.text

        try:
            bot.delete_message(chat_id, status_msg.message_id)
        except Exception:
            pass
        rem = get_user_record(user_id).get("credits", 0)
        final_msg = (
            format_payload(service_key, query, parsed_data)
            + f"\n{tag('wallet')} <b>Remaining Credits:</b> <code>{rem}</code>"
        )
        safe_send(chat_id, final_msg[:4000], reply_markup=build_bottom_reply_keyboard())

    except Exception:
        restore_credit(user_id, SEARCH_COST)
        safe_edit(
            f"{tag('warn')} <b>Request Timeout</b>\n"
            f"Your <b>{SEARCH_COST} credit</b> has been refunded.",
            chat_id,
            status_msg.message_id,
        )


def submit_order_for_user(message, uid: int, pending: dict, utr_text: str) -> None:
    order_id = f"ORD{int(time.time())}{str(uid)[-3:]}"
    save_payment_order(
        order_id=order_id,
        user_id=uid,
        username=message.from_user.username or "",
        plan_label=pending["label"],
        credits=int(pending["credits"]),
        amount=float(pending["amount"]),
        utr=utr_text,
    )
    safe_send(
        message.chat.id,
        f"{tag('ok')} <b>Payment Proof Submitted!</b>\n\n"
        f"{field('order', 'Order ID', order_id)}\n"
        f"{field('credit', 'UTR / Ref', utr_text)}\n"
        f"{tag('clock')} <b>Status:</b> <b>Pending Admin Approval</b>",
        reply_markup=build_bottom_reply_keyboard(),
    )

    admin_kb = types.InlineKeyboardMarkup()
    admin_kb.add(
        types.InlineKeyboardButton(f"{plain('ok')} Approve", callback_data=f"approve:{order_id}"),
        types.InlineKeyboardButton("❌ Reject", callback_data=f"reject:{order_id}"),
    )
    uname_str = f"@{html.escape(message.from_user.username)}" if message.from_user.username else "none"
    amt = pending["amount"]
    amt_fmt = f"₹{amt:.2f}" if isinstance(amt, float) and not amt.is_integer() else f"₹{int(amt)}"
    safe_send(
        ADMIN_ID,
        f"{title('credit', 'NEW PAYMENT ORDER')}\n\n"
        f"{field('order', 'Order', order_id)}\n"
        f"{tag('user')} <b>User:</b> <code>{uid}</code> ({uname_str})\n"
        f"{tag('wallet')} <b>Pack:</b> <b>{html.escape(pending['label'])} (+{pending['credits']} cr)</b>\n"
        f"{tag('credit')} <b>Amount:</b> <b>{amt_fmt}</b>\n"
        f"{field('id', 'UTR / Proof', utr_text)}",
        reply_markup=admin_kb,
    )


@bot.message_handler(commands=["start"])
def handle_start(message):
    user = message.from_user
    _, is_new = register_or_update_user(user.id, user.username or "", user.first_name or "")
    if not is_channel_member(user.id):
        safe_send(
            message.chat.id,
            f"{tag('lock')} <b>Channel Join Required</b>\n"
            f"Join <b>{html.escape(FORCE_CHANNEL)}</b> first to unlock lookups.",
            reply_markup=build_force_join_keyboard(),
        )
        return

    safe_send(
        message.chat.id,
        render_welcome_card(user.id, user.first_name or "", is_new_user=is_new),
        reply_markup=build_bottom_reply_keyboard(),
    )


@bot.message_handler(commands=["addcredit"])
def handle_addcredit(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.strip().split()
    if len(parts) != 3:
        bot.reply_to(message, "Usage: <code>/addcredit &lt;user_id&gt; &lt;credits&gt;</code>")
        return
    try:
        target_id = int(parts[1])
        amount = int(parts[2])
        if amount <= 0:
            bot.reply_to(message, f"{plain('warn')} Credits must be greater than 0.")
            return
        new_bal = grant_credits(target_id, amount)
        bot.reply_to(
            message,
            f"{plain('ok')} Added <b>+{amount}</b> to <code>{target_id}</code>. Balance: <b>{new_bal}</b>.",
        )
        safe_send(
            target_id,
            f"{tag('ok')} <b>Credits Added!</b>\n"
            f"• Added: <b>+{amount} credits</b>\n"
            f"• Balance: <code>{new_bal}</code> credits",
            reply_markup=build_bottom_reply_keyboard(),
        )
    except Exception as exc:
        bot.reply_to(message, f"{plain('warn')} Error: <code>{html.escape(str(exc))}</code>")


@bot.message_handler(commands=["removecredit"])
def handle_removecredit(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.strip().split()
    if len(parts) != 3:
        bot.reply_to(message, "Usage: <code>/removecredit &lt;user_id&gt; &lt;credits&gt;</code>")
        return
    try:
        target_id = int(parts[1])
        amount = int(parts[2])
        if amount <= 0:
            bot.reply_to(message, f"{plain('warn')} Credits must be greater than 0.")
            return
        new_bal = deduct_credits(target_id, amount)
        bot.reply_to(
            message,
            f"{plain('ok')} Removed <b>-{amount}</b> from <code>{target_id}</code>. Balance: <b>{new_bal}</b>.",
        )
        safe_send(
            target_id,
            f"{tag('warn')} <b>Credits Deducted</b>\n"
            f"• Removed: <b>-{amount} credits</b>\n"
            f"• Current Balance: <code>{new_bal}</code> credits",
            reply_markup=build_bottom_reply_keyboard(),
        )
    except Exception as exc:
        bot.reply_to(message, f"{plain('warn')} Error: <code>{html.escape(str(exc))}</code>")


@bot.message_handler(commands=["setcredit"])
def handle_setcredit(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.strip().split()
    if len(parts) != 3:
        bot.reply_to(message, "Usage: <code>/setcredit &lt;user_id&gt; &lt;credits&gt;</code>")
        return
    try:
        target_id = int(parts[1])
        amount = int(parts[2])
        if amount < 0:
            bot.reply_to(message, f"{plain('warn')} Credits cannot be negative.")
            return
        new_bal = set_exact_credits(target_id, amount)
        bot.reply_to(
            message,
            f"{plain('ok')} Set balance of <code>{target_id}</code> to <b>{new_bal}</b> credits.",
        )
        safe_send(
            target_id,
            f"{tag('wallet')} <b>Balance Updated</b>\n"
            f"• Current Balance: <code>{new_bal}</code> credits",
            reply_markup=build_bottom_reply_keyboard(),
        )
    except Exception as exc:
        bot.reply_to(message, f"{plain('warn')} Error: <code>{html.escape(str(exc))}</code>")


@bot.message_handler(commands=["userinfo"])
def handle_userinfo(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.strip().split()
    if len(parts) != 2:
        bot.reply_to(message, "Usage: <code>/userinfo &lt;user_id&gt;</code>")
        return
    try:
        target_id = int(parts[1])
        rec = get_user_record(target_id)
        uname = f"@{html.escape(rec.get('username'))}" if rec.get("username") else "none"
        safe_send(
            message.chat.id,
            f"{title('user', 'USER PROFILE')}\n\n"
            f"{field('id', 'User ID', str(target_id))}\n"
            f"{tag('brand')} <b>Username:</b> {uname}\n"
            f"{tag('user')} <b>Name:</b> <b>{html.escape(rec.get('first_name') or 'N/A')}</b>\n"
            f"{tag('wallet')} <b>Credits:</b> <code>{rec.get('credits', 0)}</code>\n"
            f"{field('search', 'Total Searches', str(rec.get('total_searches', 0)))}\n"
            f"{field('order', 'Total Orders', str(rec.get('total_orders', 0)))}",
        )
    except Exception as exc:
        bot.reply_to(message, f"{plain('warn')} Error: <code>{html.escape(str(exc))}</code>")


@bot.message_handler(commands=["orders"])
def handle_admin_orders(message):
    if message.from_user.id != ADMIN_ID:
        return
    pending_list = get_pending_orders(limit=10)
    if not pending_list:
        bot.reply_to(message, f"{plain('ok')} No pending orders.")
        return
    lines = [f"{title('order', 'PENDING ORDERS')}\n━━━━━━━━━━━━━━━━━━━━━━"]
    for o in pending_list:
        lines.append(
            f"• <code>{html.escape(str(o.get('order_id')))}</code> | "
            f"User: <code>{o.get('user_id')}</code> | "
            f"<b>+{o.get('credits')} cr</b> | UTR: <code>{html.escape(str(o.get('utr')))}</code>"
        )
    safe_send(message.chat.id, "\n".join(lines))


@bot.message_handler(commands=["broadcast"])
def handle_broadcast(message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        bot.reply_to(message, "Usage: <code>/broadcast &lt;your message&gt;</code>")
        return
    payload_text = parts[1].strip()
    sent_ok = 0
    sent_fail = 0
    for uid in get_all_user_ids():
        try:
            safe_send(
                uid,
                f"{title('brand', 'ANNOUNCEMENT')}\n━━━━━━━━━━━━━━━━━━━━━━\n{html.escape(payload_text)}",
            )
            sent_ok += 1
            time.sleep(0.05)
        except Exception:
            sent_fail += 1
    bot.reply_to(
        message,
        f"{plain('ok')} Broadcast complete: <b>{sent_ok}</b> delivered, <b>{sent_fail}</b> failed.",
    )


@bot.message_handler(commands=["stats"])
def handle_stats(message):
    if message.from_user.id != ADMIN_ID:
        return
    total_users, total_credits, total_searches, pending_orders, approved_orders = get_system_metrics()
    safe_send(
        message.chat.id,
        f"{title('brand', 'ADMIN STATS')}\n\n"
        f"{field('user', 'Users', str(total_users))}\n"
        f"{field('wallet', 'Active Credits', str(total_credits))}\n"
        f"{field('search', 'Total Searches', str(total_searches))}\n"
        f"{field('clock', 'Pending Orders', str(pending_orders))}\n"
        f"{field('ok', 'Approved Orders', str(approved_orders))}",
    )


@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    uid = call.from_user.id
    data = call.data or ""
    register_or_update_user(uid, call.from_user.username or "", call.from_user.first_name or "")

    if data == "verify_join":
        if is_channel_member(uid):
            bot.answer_callback_query(call.id, "Verified!")
            safe_send(
                call.message.chat.id,
                render_welcome_card(uid, call.from_user.first_name or "", is_new_user=False),
                reply_markup=build_bottom_reply_keyboard(),
            )
        else:
            bot.answer_callback_query(call.id, f"Join {FORCE_CHANNEL} first!", show_alert=True)
        return

    if not is_channel_member(uid):
        bot.answer_callback_query(call.id, f"Join {FORCE_CHANNEL} first!", show_alert=True)
        return

    if data == "home_menu":
        PENDING_STATE.pop(uid, None)
        bot.answer_callback_query(call.id)
        safe_send(
            call.message.chat.id,
            render_welcome_card(uid, call.from_user.first_name or "", is_new_user=False),
            reply_markup=build_bottom_reply_keyboard(),
        )
        return

    if data == "orders_view":
        PENDING_STATE.pop(uid, None)
        bot.answer_callback_query(call.id)
        safe_send(
            call.message.chat.id,
            render_orders_text(uid),
            reply_markup=build_bottom_reply_keyboard(),
        )
        return

    if data == "cancel_checkout":
        PENDING_STATE.pop(uid, None)
        bot.answer_callback_query(call.id, "Cancelled")
        safe_send(
            call.message.chat.id,
            f"{tag('warn')} Checkout cancelled.",
            reply_markup=build_bottom_reply_keyboard(),
        )
        return

    if data.startswith("enter_utr:"):
        pending = PENDING_STATE.get(uid)
        if not pending:
            bot.answer_callback_query(call.id, "Select a pack first.", show_alert=True)
            return
        pending["mode"] = "utr"
        bot.answer_callback_query(call.id)
        safe_send(
            call.message.chat.id,
            f"{tag('credit')} Send payment screenshot or enter your <b>12-digit UTR</b>:",
        )
        return

    if data == "custom_amt":
        PENDING_STATE[uid] = {"mode": "custom_inr"}
        bot.answer_callback_query(call.id)
        safe_send(
            call.message.chat.id,
            f"{title('credit', 'Add Balance')}\n"
            f"Enter amount in INR (e.g. <code>100</code>, min <code>₹{MIN_CUSTOM_INR}</code>):",
        )
        return

    if data == "wallet_view":
        bot.answer_callback_query(call.id)
        safe_send(
            call.message.chat.id,
            render_wallet_card(uid, call.from_user.first_name or ""),
            reply_markup=build_wallet_inline_keyboard(),
        )
        return

    if data.startswith("plan:"):
        plan_key = data.split(":", 1)[1]
        plan = PLANS.get(plan_key)
        if not plan:
            return
        bot.answer_callback_query(call.id, "Generating QR...")
        send_checkout_qr(
            chat_id=call.message.chat.id,
            uid=uid,
            label=plan["label"],
            credits=int(plan["credits"]),
            amount=float(plan["price"]),
        )
        return

    if data.startswith("svc:"):
        svc_key = data.split(":", 1)[1]
        if svc_key not in SERVICE_MAP:
            return
        _, hdr_lbl, prompt = SERVICE_MAP[svc_key]
        PENDING_STATE[uid] = {"mode": "lookup", "service": svc_key}
        bot.answer_callback_query(call.id)
        safe_send(
            call.message.chat.id,
            f"{hdr_lbl}\n{tag('search')} {html.escape(prompt)}",
        )
        return

    if data.startswith("approve:") or data.startswith("reject:"):
        if uid != ADMIN_ID:
            bot.answer_callback_query(call.id, "Admin only.", show_alert=True)
            return
        action, order_id = data.split(":", 1)
        order = fetch_order(order_id)
        if not order or order.get("status") != "pending":
            bot.answer_callback_query(call.id, "Already processed.", show_alert=True)
            return

        target_uid = int(order["user_id"])
        if action == "approve":
            set_order_status(order_id, "approved")
            new_bal = grant_credits(target_uid, int(order["credits"]))
            bot.answer_callback_query(call.id, "Approved!")
            if call.message.content_type == "photo":
                try:
                    bot.edit_message_caption(
                        f"{call.message.caption or ''}\n\n{plain('ok')} APPROVED",
                        call.message.chat.id,
                        call.message.message_id,
                    )
                except Exception:
                    pass
            else:
                safe_edit(
                    f"{call.message.html_text}\n\n{tag('ok')} <b>APPROVED</b>",
                    call.message.chat.id,
                    call.message.message_id,
                )
            safe_send(
                target_uid,
                f"{tag('ok')} <b>Payment Verified!</b>\n"
                f"• Order: <code>{html.escape(order_id)}</code>\n"
                f"• Added: <b>+{order['credits']} Credits</b>\n"
                f"• Balance: <code>{new_bal}</code> credits",
                reply_markup=build_bottom_reply_keyboard(),
            )
        else:
            set_order_status(order_id, "rejected")
            bot.answer_callback_query(call.id, "Rejected!")
            if call.message.content_type == "photo":
                try:
                    bot.edit_message_caption(
                        f"{call.message.caption or ''}\n\n{plain('warn')} REJECTED",
                        call.message.chat.id,
                        call.message.message_id,
                    )
                except Exception:
                    pass
            else:
                safe_edit(
                    f"{call.message.html_text}\n\n{tag('warn')} <b>REJECTED</b>",
                    call.message.chat.id,
                    call.message.message_id,
                )
            safe_send(
                target_uid,
                f"{tag('warn')} <b>Payment Rejected</b>\n"
                f"Order <code>{html.escape(order_id)}</code> not verified. Contact {html.escape(ADMIN_HANDLE)}.",
                reply_markup=build_bottom_reply_keyboard(),
            )


@bot.message_handler(content_types=["photo"])
def handle_photo_proof(message):
    uid = message.from_user.id
    register_or_update_user(uid, message.from_user.username or "", message.from_user.first_name or "")
    pending = PENDING_STATE.get(uid)
    if not pending or pending.get("mode") not in ("utr", "await_utr_or_btn"):
        return
    PENDING_STATE.pop(uid, None)
    order_id = f"ORD{int(time.time())}{str(uid)[-3:]}"
    caption_utr = (message.caption or "Screenshot Proof").strip()
    save_payment_order(
        order_id=order_id,
        user_id=uid,
        username=message.from_user.username or "",
        plan_label=pending["label"],
        credits=int(pending["credits"]),
        amount=float(pending["amount"]),
        utr=caption_utr,
    )
    safe_send(
        message.chat.id,
        f"{tag('ok')} <b>Screenshot Submitted!</b>\n\n"
        f"{field('order', 'Order ID', order_id)}\n"
        f"{tag('clock')} <b>Status:</b> <b>Pending Admin Approval</b>",
        reply_markup=build_bottom_reply_keyboard(),
    )
    admin_kb = types.InlineKeyboardMarkup()
    admin_kb.add(
        types.InlineKeyboardButton(f"{plain('ok')} Approve", callback_data=f"approve:{order_id}"),
        types.InlineKeyboardButton("❌ Reject", callback_data=f"reject:{order_id}"),
    )
    file_id = message.photo[-1].file_id
    safe_photo(
        ADMIN_ID,
        file_id,
        caption=(
            f"{title('credit', 'NEW SCREENSHOT ORDER')}\n"
            f"• Order: <code>{order_id}</code>\n"
            f"• User: <code>{uid}</code>\n"
            f"• Pack: <b>{html.escape(pending['label'])} (+{pending['credits']} cr)</b>\n"
            f"• Note: <code>{html.escape(caption_utr)}</code>"
        ),
        reply_markup=admin_kb,
    )


@bot.message_handler(func=lambda msg: bool(msg.text))
def handle_text_input(message):
    uid = message.from_user.id
    text_in = message.text.strip()
    register_or_update_user(uid, message.from_user.username or "", message.from_user.first_name or "")

    if not is_channel_member(uid):
        safe_send(
            message.chat.id,
            f"{tag('lock')} Join <b>{html.escape(FORCE_CHANNEL)}</b> first.",
            reply_markup=build_force_join_keyboard(),
        )
        return

    if text_in.endswith("Search"):
        PENDING_STATE.pop(uid, None)
        safe_send(
            message.chat.id,
            f"{title('search', 'Select Lookup Engine')}",
            reply_markup=build_services_inline_keyboard(),
        )
        return

    if text_in.endswith("Wallet"):
        PENDING_STATE.pop(uid, None)
        safe_send(
            message.chat.id,
            render_wallet_card(uid, message.from_user.first_name or ""),
            reply_markup=build_wallet_inline_keyboard(),
        )
        return

    if text_in.endswith("Add Balance"):
        PENDING_STATE[uid] = {"mode": "custom_inr"}
        safe_send(
            message.chat.id,
            f"{title('credit', 'Add Balance')}\n"
            f"Select a pack below or enter custom INR amount (min <code>₹{MIN_CUSTOM_INR}</code>):",
            reply_markup=build_shop_inline_keyboard(),
        )
        return

    if text_in.endswith("My Orders"):
        PENDING_STATE.pop(uid, None)
        safe_send(
            message.chat.id,
            render_orders_text(uid),
            reply_markup=build_bottom_reply_keyboard(),
        )
        return

    if text_in.endswith("Profile"):
        PENDING_STATE.pop(uid, None)
        safe_send(
            message.chat.id,
            render_profile_card(uid, message.from_user.first_name or "", message.from_user.username or ""),
            reply_markup=build_profile_inline_keyboard(),
        )
        return

    if text_in.endswith("Support"):
        PENDING_STATE.pop(uid, None)
        safe_send(
            message.chat.id,
            f"{title('star', 'Support & Channel')}\n"
            f"• Admin: {html.escape(ADMIN_HANDLE)}\n"
            f"• Channel: {html.escape(FORCE_CHANNEL)}",
            reply_markup=build_bottom_reply_keyboard(),
        )
        return

    pending = PENDING_STATE.get(uid)
    if not pending:
        safe_send(
            message.chat.id,
            render_welcome_card(uid, message.from_user.first_name or "", is_new_user=False),
            reply_markup=build_bottom_reply_keyboard(),
        )
        return

    if pending["mode"] == "custom_inr":
        try:
            amt_val = float(text_in.replace("₹", "").strip())
            if amt_val < MIN_CUSTOM_INR:
                safe_send(
                    message.chat.id,
                    f"{tag('warn')} Minimum deposit is <code>₹{MIN_CUSTOM_INR}</code>. Enter a valid amount:",
                )
                return
            credits_val = max(1, int(round(amt_val / INR_PER_CREDIT)))
            amt_lbl = f"₹{amt_val:.2f}" if not amt_val.is_integer() else f"₹{int(amt_val)}"
            send_checkout_qr(
                chat_id=message.chat.id,
                uid=uid,
                label=f"Custom Deposit ({amt_lbl})",
                credits=credits_val,
                amount=amt_val,
            )
        except ValueError:
            safe_send(
                message.chat.id,
                f"{tag('warn')} Please enter a valid number in INR (e.g. <code>100</code>):",
            )
        return

    if pending["mode"] in ("utr", "await_utr_or_btn"):
        PENDING_STATE.pop(uid, None)
        submit_order_for_user(message, uid, pending, text_in)
        return

    if pending["mode"] == "lookup":
        svc_key = pending["service"]
        PENDING_STATE.pop(uid, None)
        run_lookup_job(message.chat.id, uid, svc_key, text_in)


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"OK")

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, format, *args):
        return


def _start_web_port():
    port = int(os.getenv("PORT", "10000"))
    HTTPServer(("0.0.0.0", port), _HealthHandler).serve_forever()


if __name__ == "__main__":
    threading.Thread(target=_start_web_port, daemon=True).start()
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=25)
        except Exception:
            time.sleep(3)
