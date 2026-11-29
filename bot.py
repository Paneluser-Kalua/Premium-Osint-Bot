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
    MASKED_TERMS,
    PLANS,
    REQUEST_TIMEOUT,
    SEARCH_COST,
    UPI_HOLDER,
    UPI_ID,
)
from db import (
    consume_credit,
    fetch_order,
    get_system_metrics,
    get_user_record,
    grant_credits,
    register_or_update_user,
    restore_credit,
    save_payment_order,
    set_order_status,
)
from emoji import LIVE_FRAMES, tag

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

SERVICES = [
    ("num_normal", f"{tag('search')} Num Info Normal", "Enter mobile number:"),
    ("num_advance", f"{tag('spark')} Num Info Advance", "Enter mobile number:"),
    ("num_deep", f"{tag('search')} Num Info Deep", "Enter mobile number:"),
    ("aadhar_advance", f"{tag('shield')} ID Info Advance", "Enter target ID number:"),
    ("num_to_aadhar", f"{tag('shield')} Num To ID Normal", "Enter mobile number:"),
    ("num_to_aadhar_v2", f"{tag('shield')} Num To ID V2", "Enter mobile number:"),
    ("tg_scan", f"{tag('search')} TG ID Scan", "Enter Telegram ID (e.g. 7530266953):"),
    ("tg_user", f"{tag('search')} TG User Lookup", "Enter Telegram username:"),
    ("vehicle_advance", f"{tag('vehicle')} Vehicle Advance", "Enter vehicle no (e.g. MH46BV8300):"),
    ("vehicle_advance_v2", f"{tag('vehicle')} Vehicle Advance V2", "Enter vehicle no (e.g. MH46BV8300):"),
    ("vehicle_owner_v2", f"{tag('vehicle')} Vehicle Owner V2", "Enter vehicle no (e.g. MH46BV8300):"),
    ("challan", f"{tag('challan')} Vehicle Challan", "Enter vehicle no (e.g. WB06F2181):"),
    ("pan_to_gst", f"{tag('tax')} PAN To GST", "Enter PAN no (e.g. ANXPV7978A):"),
    ("gst_to_pan", f"{tag('tax')} GST To PAN", "Enter GST no (e.g. 24ANXPV7978A1Z5):"),
    ("pan_advance", f"{tag('shield')} PAN Advance", "Enter PAN no (e.g. BNZPM2501F):"),
    ("pak_num", f"{tag('shield')} Pak Num Lookup", "Enter number (e.g. 3840393463961):"),
    ("insta", f"{tag('brand')} Insta Profile", "Enter Instagram username:"),
    ("id_lookup", f"{tag('shield')} ID Lookup", "Enter ID value to lookup:"),
    ("ifsc", f"{tag('bank')} IFSC Info", "Enter IFSC (e.g. SBIN0000001):"),
    ("pincode", f"{tag('post')} Pincode Info", "Enter pincode (e.g. 110001):"),
    ("ip", f"{tag('net')} IP To Info", "Enter IP (e.g. 8.8.8.8):"),
    ("github", f"{tag('code')} GitHub Info", "Enter GitHub user (e.g. octocat):"),
    ("ai_image", f"{tag('art')} AI Image Gen", "Enter image prompt:"),
    ("scraper", f"{tag('scrape')} Web Scraper", "Enter URL (https://...):"),
]

SERVICE_MAP = {key: (label, prompt) for key, label, prompt in SERVICES}
PENDING_STATE = {}


def sanitize_output(text_val: str) -> str:
    cleaned = str(text_val or "")
    for term in MASKED_TERMS:
        cleaned = cleaned.replace(term, "private-node")
    return html.escape(cleaned)


def build_upi_link(amount: int, note: str = "Credit Pack") -> str:
    return (
        f"upi://pay?pa={urllib.parse.quote(UPI_ID)}"
        f"&pn={urllib.parse.quote(UPI_HOLDER)}"
        f"&am={int(amount)}&cu=INR"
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
    kb.add(types.InlineKeyboardButton(f"{tag('key')} Join {FORCE_CHANNEL}", url=FORCE_CHANNEL_URL))
    kb.add(types.InlineKeyboardButton(f"{tag('ok')} Verify Membership", callback_data="verify_join"))
    return kb


def build_main_keyboard() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    svc_buttons = [
        types.InlineKeyboardButton(label, callback_data=f"svc:{key}")
        for key, label, _ in SERVICES
    ]
    kb.add(*svc_buttons)
    kb.add(
        types.InlineKeyboardButton(f"{tag('credit')} Buy Credits", callback_data="shop_menu"),
        types.InlineKeyboardButton(f"{tag('key')} My Wallet", callback_data="wallet_view"),
    )
    return kb


def build_shop_keyboard() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    for key, plan in PLANS.items():
        kb.add(
            types.InlineKeyboardButton(
                f"{tag('credit')} {plan['label']} (+{plan['credits']} cr)",
                callback_data=f"plan:{key}",
            )
        )
    kb.add(types.InlineKeyboardButton("⬅️ Back to Menu", callback_data="home_menu"))
    return kb


def render_home_card(user_id: int, first_name: str, is_new_user: bool = False) -> str:
    rec = get_user_record(user_id)
    safe_name = html.escape(first_name or "Member")
    bonus_line = (
        f"{tag('ok')} <b>Welcome Bonus:</b> +{FREE_CREDITS} Free Credits Added\n"
        if is_new_user
        else ""
    )
    return (
        f"┏━━━━━━━━━━━━━━━━━━━━━━┓\n"
        f"┃  {tag('brand')} <b>KALUA LOOKUP HUB</b>   ┃\n"
        f"┗━━━━━━━━━━━━━━━━━━━━━━┛\n"
        f"{bonus_line}"
        f"{tag('key')} <b>User:</b> {safe_name}\n"
        f"{tag('credit')} <b>Credits:</b> <code>{rec.get('credits', 0)}</code>  |  "
        f"{tag('spark')} <b>Cost:</b> <code>{SEARCH_COST}</code> cr/search\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"Select a lookup module below:"
    )


def format_payload(service_key: str, query: str, payload) -> str:
    label, _ = SERVICE_MAP[service_key]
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
        f"┏━━━━━━━━━━━━━━━━━━━━━━┓\n"
        f"┃  {label}  ┃\n"
        f"┗━━━━━━━━━━━━━━━━━━━━━━┛\n"
        f"{tag('search')} <b>Query:</b> <code>{safe_q}</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{body}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{tag('key')} Support: {html.escape(ADMIN_HANDLE)}"
    )


def run_lookup_job(chat_id: int, user_id: int, service_key: str, query: str) -> None:
    rec = get_user_record(user_id)
    if int(rec.get("credits", 0)) < SEARCH_COST:
        bot.send_message(
            chat_id,
            f"{tag('lock')} <b>Insufficient Credits!</b>\n"
            f"1 search costs <b>{SEARCH_COST} credit</b>.\n"
            f"Select a pack below to recharge via UPI:",
            reply_markup=build_shop_keyboard(),
        )
        return

    if not consume_credit(user_id, SEARCH_COST):
        bot.send_message(
            chat_id,
            f"{tag('warn')} Credit deduction failed. Please try again.",
            reply_markup=build_main_keyboard(),
        )
        return

    status_msg = bot.send_message(
        chat_id,
        f"{LIVE_FRAMES[0]}\n<code>{html.escape(query)}</code>",
    )

    try:
        bot.edit_message_text(
            f"{LIVE_FRAMES[1]}\n<code>{html.escape(query)}</code>",
            chat_id,
            status_msg.message_id,
        )
    except Exception:
        pass

    endpoint_tpl = ENDPOINTS.get(service_key)
    encoded_q = urllib.parse.quote(query.strip(), safe="")
    target_url = endpoint_tpl.format(q=encoded_q)

    try:
        resp = requests.get(
            target_url,
            timeout=REQUEST_TIMEOUT,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        try:
            bot.edit_message_text(
                f"{LIVE_FRAMES[2]}\n<code>{html.escape(query)}</code>",
                chat_id,
                status_msg.message_id,
            )
        except Exception:
            pass

        content_type = resp.headers.get("Content-Type", "").lower()

        if service_key == "ai_image" and "image" in content_type and resp.status_code == 200:
            bot.delete_message(chat_id, status_msg.message_id)
            img_buf = io.BytesIO(resp.content)
            img_buf.name = "render_output.png"
            rem = get_user_record(user_id).get("credits", 0)
            bot.send_photo(
                chat_id,
                img_buf,
                caption=(
                    f"{tag('art')} <b>AI Render Ready</b>\n"
                    f"{tag('credit')} <b>Remaining Credits:</b> <code>{rem}</code>"
                ),
                reply_markup=build_main_keyboard(),
            )
            return

        if resp.status_code >= 400:
            restore_credit(user_id, SEARCH_COST)
            bot.edit_message_text(
                f"{tag('warn')} <b>Service Unavailable</b>\n"
                f"Your <b>{SEARCH_COST} credit</b> has been refunded.",
                chat_id,
                status_msg.message_id,
                reply_markup=build_main_keyboard(),
            )
            return

        try:
            parsed_data = resp.json()
        except ValueError:
            parsed_data = resp.text

        bot.delete_message(chat_id, status_msg.message_id)
        rem = get_user_record(user_id).get("credits", 0)
        final_msg = (
            format_payload(service_key, query, parsed_data)
            + f"\n{tag('credit')} <b>Remaining Credits:</b> <code>{rem}</code>"
        )
        bot.send_message(chat_id, final_msg[:4000], reply_markup=build_main_keyboard())

    except Exception:
        restore_credit(user_id, SEARCH_COST)
        bot.edit_message_text(
            f"{tag('warn')} <b>Request Timeout</b>\n"
            f"Your <b>{SEARCH_COST} credit</b> has been refunded.",
            chat_id,
            status_msg.message_id,
            reply_markup=build_main_keyboard(),
        )


@bot.message_handler(commands=["start"])
def handle_start(message):
    user = message.from_user
    _, is_new = register_or_update_user(user.id, user.username or "", user.first_name or "")
    if not is_channel_member(user.id):
        bot.send_message(
            message.chat.id,
            f"{tag('lock')} <b>Channel Join Required</b>\n"
            f"Join <b>{html.escape(FORCE_CHANNEL)}</b> first to unlock lookups.",
            reply_markup=build_force_join_keyboard(),
        )
        return

    bot.send_message(
        message.chat.id,
        render_home_card(user.id, user.first_name or "", is_new_user=is_new),
        reply_markup=build_main_keyboard(),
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
        new_bal = grant_credits(target_id, amount)
        bot.reply_to(
            message,
            f"{tag('ok')} Added <b>+{amount}</b> to <code>{target_id}</code>. Balance: <b>{new_bal}</b>.",
        )
        bot.send_message(
            target_id,
            f"{tag('ok')} <b>Credits Added!</b>\n"
            f"• Added: <b>+{amount} credits</b>\n"
            f"• Balance: <code>{new_bal}</code> credits",
            reply_markup=build_main_keyboard(),
        )
    except Exception as exc:
        bot.reply_to(message, f"{tag('warn')} Error: <code>{html.escape(str(exc))}</code>")


@bot.message_handler(commands=["stats"])
def handle_stats(message):
    if message.from_user.id != ADMIN_ID:
        return
    total_users, total_credits, total_searches, pending_orders, approved_orders = get_system_metrics()
    bot.reply_to(
        message,
        f"┏━━━━━━━━━━━━━━━━━━━━━━┓\n"
        f"┃  {tag('brand')} <b>ADMIN STATS</b>          ┃\n"
        f"┗━━━━━━━━━━━━━━━━━━━━━━┛\n"
        f"• Users: <code>{total_users}</code>\n"
        f"• Active Credits: <code>{total_credits}</code>\n"
        f"• Total Searches: <code>{total_searches}</code>\n"
        f"• Pending Orders: <code>{pending_orders}</code>\n"
        f"• Approved Orders: <code>{approved_orders}</code>",
    )


@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    uid = call.from_user.id
    data = call.data or ""
    register_or_update_user(uid, call.from_user.username or "", call.from_user.first_name or "")

    if data == "verify_join":
        if is_channel_member(uid):
            bot.answer_callback_query(call.id, "Verified!")
            bot.edit_message_text(
                render_home_card(uid, call.from_user.first_name or "", is_new_user=False),
                call.message.chat.id,
                call.message.message_id,
                reply_markup=build_main_keyboard(),
            )
        else:
            bot.answer_callback_query(call.id, f"Join {FORCE_CHANNEL} first!", show_alert=True)
        return

    if not is_channel_member(uid):
        bot.answer_callback_query(call.id, f"Join {FORCE_CHANNEL} first!", show_alert=True)
        return

    if data == "home_menu":
        PENDING_STATE.pop(uid, None)
        bot.edit_message_text(
            render_home_card(uid, call.from_user.first_name or "", is_new_user=False),
            call.message.chat.id,
            call.message.message_id,
            reply_markup=build_main_keyboard(),
        )
        return

    if data == "wallet_view":
        rec = get_user_record(uid)
        bot.answer_callback_query(call.id)
        bot.send_message(
            call.message.chat.id,
            f"┏━━━━━━━━━━━━━━━━━━━━━━┓\n"
            f"┃  {tag('key')} <b>YOUR WALLET</b>          ┃\n"
            f"┗━━━━━━━━━━━━━━━━━━━━━━┛\n"
            f"• User ID: <code>{uid}</code>\n"
            f"• Credits: <code>{rec.get('credits', 0)}</code>\n"
            f"• Searches: <code>{rec.get('total_searches', 0)}</code>\n"
            f"• Rate: <code>{SEARCH_COST}</code> credit / search",
            reply_markup=build_shop_keyboard(),
        )
        return

    if data == "shop_menu":
        bot.answer_callback_query(call.id)
        bot.edit_message_text(
            f"┏━━━━━━━━━━━━━━━━━━━━━━┓\n"
            f"┃  {tag('credit')} <b>BUY CREDITS</b>          ┃\n"
            f"┗━━━━━━━━━━━━━━━━━━━━━━┛\n"
            f"Choose a pack to generate UPI QR:",
            call.message.chat.id,
            call.message.message_id,
            reply_markup=build_shop_keyboard(),
        )
        return

    if data.startswith("plan:"):
        plan_key = data.split(":", 1)[1]
        plan = PLANS.get(plan_key)
        if not plan:
            return
        PENDING_STATE[uid] = {"mode": "utr", "plan": plan_key}
        bot.answer_callback_query(call.id, "Generating QR...")

        upi_link = build_upi_link(int(plan["price"]), note=f"{plan['credits']} Credits")
        qr_buf = generate_upi_qr(upi_link)

        caption_text = (
            f"┏━━━━━━━━━━━━━━━━━━━━━━┓\n"
            f"┃  {tag('credit')} <b>UPI PAYMENT</b>          ┃\n"
            f"┗━━━━━━━━━━━━━━━━━━━━━━┛\n"
            f"• Pack: <b>{html.escape(plan['label'])}</b>\n"
            f"• UPI ID: <code>{html.escape(UPI_ID)}</code>\n"
            f"• Name: <b>{html.escape(UPI_HOLDER)}</b>\n"
            f"• Amount: <b>₹{plan['price']}</b>\n"
            f"• UPI URI: <code>{html.escape(upi_link)}</code>\n\n"
            f"Pay via QR/UPI and send your <b>12-digit UTR</b>:"
        )

        if qr_buf is not None:
            bot.send_photo(call.message.chat.id, qr_buf, caption=caption_text)
        else:
            bot.send_message(call.message.chat.id, caption_text)
        return

    if data.startswith("svc:"):
        svc_key = data.split(":", 1)[1]
        if svc_key not in SERVICE_MAP:
            return
        label, prompt = SERVICE_MAP[svc_key]
        PENDING_STATE[uid] = {"mode": "lookup", "service": svc_key}
        bot.answer_callback_query(call.id)
        bot.send_message(
            call.message.chat.id,
            f"{label}\n{tag('search')} {html.escape(prompt)}",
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
            bot.edit_message_text(
                f"{call.message.html_text}\n\n{tag('ok')} <b>APPROVED</b>",
                call.message.chat.id,
                call.message.message_id,
            )
            bot.send_message(
                target_uid,
                f"{tag('ok')} <b>Payment Verified!</b>\n"
                f"• Order: <code>{html.escape(order_id)}</code>\n"
                f"• Added: <b>+{order['credits']} Credits</b>\n"
                f"• Balance: <code>{new_bal}</code> credits",
                reply_markup=build_main_keyboard(),
            )
        else:
            set_order_status(order_id, "rejected")
            bot.answer_callback_query(call.id, "Rejected!")
            bot.edit_message_text(
                f"{call.message.html_text}\n\n{tag('warn')} <b>REJECTED</b>",
                call.message.chat.id,
                call.message.message_id,
            )
            bot.send_message(
                target_uid,
                f"{tag('warn')} <b>Payment Rejected</b>\n"
                f"Order <code>{html.escape(order_id)}</code> not verified. Contact {html.escape(ADMIN_HANDLE)}.",
                reply_markup=build_shop_keyboard(),
            )


@bot.message_handler(func=lambda msg: bool(msg.text))
def handle_text_input(message):
    uid = message.from_user.id
    text_in = message.text.strip()
    register_or_update_user(uid, message.from_user.username or "", message.from_user.first_name or "")

    if not is_channel_member(uid):
        bot.send_message(
            message.chat.id,
            f"{tag('lock')} Join <b>{html.escape(FORCE_CHANNEL)}</b> first.",
            reply_markup=build_force_join_keyboard(),
        )
        return

    pending = PENDING_STATE.get(uid)
    if not pending:
        bot.send_message(
            message.chat.id,
            f"{tag('brand')} Select a lookup option below or send <code>/start</code>:",
            reply_markup=build_main_keyboard(),
        )
        return

    if pending["mode"] == "utr":
        plan = PLANS.get(pending["plan"])
        PENDING_STATE.pop(uid, None)
        if not plan:
            return
        order_id = f"ORD{int(time.time())}{str(uid)[-3:]}"
        save_payment_order(
            order_id=order_id,
            user_id=uid,
            username=message.from_user.username or "",
            plan_key=pending["plan"],
            credits=int(plan["credits"]),
            amount=int(plan["price"]),
            utr=text_in,
        )
        bot.send_message(
            message.chat.id,
            f"{tag('ok')} <b>UTR Submitted!</b>\n"
            f"• Order ID: <code>{order_id}</code>\n"
            f"• UTR: <code>{html.escape(text_in)}</code>\n"
            f"• Status: <b>Pending Admin Approval</b>",
            reply_markup=build_main_keyboard(),
        )

        admin_markup = types.InlineKeyboardMarkup()
        admin_markup.add(
            types.InlineKeyboardButton("✅ Approve", callback_data=f"approve:{order_id}"),
            types.InlineKeyboardButton("❌ Reject", callback_data=f"reject:{order_id}"),
        )
        uname_str = f"@{html.escape(message.from_user.username)}" if message.from_user.username else "none"
        bot.send_message(
            ADMIN_ID,
            f"┏━━━━━━━━━━━━━━━━━━━━━━┓\n"
            f"┃  {tag('credit')} <b>NEW UPI ORDER</b>        ┃\n"
            f"┗━━━━━━━━━━━━━━━━━━━━━━┛\n"
            f"• Order: <code>{order_id}</code>\n"
            f"• User: <code>{uid}</code> ({uname_str})\n"
            f"• Pack: <b>{html.escape(plan['label'])}</b>\n"
            f"• UTR: <code>{html.escape(text_in)}</code>",
            reply_markup=admin_markup,
        )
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
