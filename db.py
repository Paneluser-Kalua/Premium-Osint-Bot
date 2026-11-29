import json
import os
import threading
import time
from config import DB_PATH, FREE_CREDITS

_LOCK = threading.Lock()


def _default_state() -> dict:
    return {"users": {}, "orders": {}}


def _read_state() -> dict:
    if not os.path.exists(DB_PATH):
        return _default_state()
    try:
        with open(DB_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            if not isinstance(data, dict):
                return _default_state()
            data.setdefault("users", {})
            data.setdefault("orders", {})
            return data
    except Exception:
        return _default_state()


def _write_state(data: dict) -> None:
    parent = os.path.dirname(os.path.abspath(DB_PATH))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_path = f"{DB_PATH}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    os.replace(tmp_path, DB_PATH)


def register_or_update_user(user_id: int, username: str = "", first_name: str = "") -> tuple[dict, bool]:
    uid = str(user_id)
    now = int(time.time())
    with _LOCK:
        state = _read_state()
        is_new = uid not in state["users"]
        if is_new:
            state["users"][uid] = {
                "user_id": user_id,
                "credits": FREE_CREDITS,
                "total_searches": 0,
                "username": username or "",
                "first_name": first_name or "",
                "joined_at": now,
                "last_active": now,
            }
        else:
            rec = state["users"][uid]
            if username:
                rec["username"] = username
            if first_name:
                rec["first_name"] = first_name
            rec["last_active"] = now
        _write_state(state)
        return dict(state["users"][uid]), is_new


def get_user_record(user_id: int) -> dict:
    uid = str(user_id)
    with _LOCK:
        state = _read_state()
        return dict(
            state["users"].get(
                uid,
                {
                    "user_id": user_id,
                    "credits": 0,
                    "total_searches": 0,
                    "username": "",
                    "first_name": "",
                },
            )
        )


def consume_credit(user_id: int, amount: int = 1) -> bool:
    uid = str(user_id)
    with _LOCK:
        state = _read_state()
        rec = state["users"].get(uid)
        if not rec or int(rec.get("credits", 0)) < amount:
            return False
        rec["credits"] = int(rec.get("credits", 0)) - amount
        rec["total_searches"] = int(rec.get("total_searches", 0)) + 1
        rec["last_active"] = int(time.time())
        _write_state(state)
        return True


def restore_credit(user_id: int, amount: int = 1) -> None:
    uid = str(user_id)
    with _LOCK:
        state = _read_state()
        rec = state["users"].get(uid)
        if rec:
            rec["credits"] = int(rec.get("credits", 0)) + amount
            rec["total_searches"] = max(0, int(rec.get("total_searches", 1)) - 1)
            _write_state(state)


def grant_credits(user_id: int, amount: int) -> int:
    uid = str(user_id)
    now = int(time.time())
    with _LOCK:
        state = _read_state()
        if uid not in state["users"]:
            state["users"][uid] = {
                "user_id": user_id,
                "credits": FREE_CREDITS,
                "total_searches": 0,
                "username": "",
                "first_name": "",
                "joined_at": now,
                "last_active": now,
            }
        state["users"][uid]["credits"] = int(state["users"][uid].get("credits", 0)) + int(amount)
        new_bal = state["users"][uid]["credits"]
        _write_state(state)
        return new_bal


def save_payment_order(
    order_id: str,
    user_id: int,
    username: str,
    plan_key: str,
    credits: int,
    amount: int,
    utr: str,
) -> dict:
    order = {
        "order_id": order_id,
        "user_id": user_id,
        "username": username or "",
        "plan_key": plan_key,
        "credits": credits,
        "amount": amount,
        "utr": utr,
        "status": "pending",
        "created_at": int(time.time()),
    }
    with _LOCK:
        state = _read_state()
        state["orders"][order_id] = order
        _write_state(state)
    return order


def fetch_order(order_id: str) -> dict:
    with _LOCK:
        state = _read_state()
        return dict(state["orders"].get(order_id, {}))


def set_order_status(order_id: str, status: str) -> None:
    with _LOCK:
        state = _read_state()
        if order_id in state["orders"]:
            state["orders"][order_id]["status"] = status
            _write_state(state)


def get_system_metrics() -> tuple[int, int, int, int, int]:
    with _LOCK:
        state = _read_state()
        users = state["users"]
        orders = state["orders"]
        total_users = len(users)
        total_credits = sum(int(u.get("credits", 0)) for u in users.values())
        total_searches = sum(int(u.get("total_searches", 0)) for u in users.values())
        pending_orders = sum(1 for o in orders.values() if o.get("status") == "pending")
        approved_orders = sum(1 for o in orders.values() if o.get("status") == "approved")
        return total_users, total_credits, total_searches, pending_orders, approved_orders
