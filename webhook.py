import json
import os
import re
import secrets
import string
from datetime import datetime
from http.server import BaseHTTPRequestHandler
import requests

BOT_TOKEN = os.environ.get("BOT_TOKEN", "9121842100:AAFqQKtkZkCUSeCkTzS79mLmnSzieL8S3C4")
FIREBASE_URL = os.environ.get(
    "FIREBASE_URL",
    "https://earning-app-76383-default-rtdb.firebaseio.com"
).rstrip("/")
TG_API_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"

MENU_BUTTONS = {
    "Gmail Sell",
    "Old Gmail Sell",
    "Facebook ID Sell",
    "Refer & Earn",
    "Withdraw",
    "Support",
}


# ==========================================
# FIREBASE REST HELPERS
# ==========================================
def fb_get(path: str):
    url = f"{FIREBASE_URL}/{path.lstrip('/')}.json"
    r = requests.get(url, timeout=15)
    return r.json() if r.status_code == 200 else None


def fb_set(path: str, data):
    url = f"{FIREBASE_URL}/{path.lstrip('/')}.json"
    r = requests.put(url, json=data, timeout=15)
    return r.json() if r.ok else None


def fb_patch(path: str, data: dict):
    url = f"{FIREBASE_URL}/{path.lstrip('/')}.json"
    r = requests.patch(url, json=data, timeout=15)
    return r.json() if r.ok else None


def fb_push(path: str, data: dict):
    url = f"{FIREBASE_URL}/{path.lstrip('/')}.json"
    r = requests.post(url, json=data, timeout=15)
    return r.json() if r.ok else None


# ==========================================
# TELEGRAM & UTILITY HELPERS
# ==========================================
def main_keyboard():
    return {
        "keyboard": [
            [{"text": "Gmail Sell"}, {"text": "Old Gmail Sell"}],
            [{"text": "Facebook ID Sell"}, {"text": "Refer & Earn"}],
            [{"text": "Withdraw"}, {"text": "Support"}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def tg_request(method: str, payload: dict):
    try:
        r = requests.post(f"{TG_API_URL}/{method}", json=payload, timeout=15)
        return r.json()
    except Exception:
        return {}


def send_msg(chat_id: str, text: str, reply_markup=None):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "reply_markup": reply_markup if reply_markup is not None else main_keyboard(),
    }
    return tg_request("sendMessage", payload)


def generate_password(length: int = 12) -> str:
    alphabet = string.ascii_letters + string.digits + "@#!"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def get_settings() -> dict:
    s = fb_get("settings")
    defaults = {
        "refer_bonus": 10,
        "gmail_rate": 15,
        "old_gmail_rate": 25,
        "fb_rate": 20,
        "min_withdraw": 50,
        "support_username": "@admin",
    }
    if isinstance(s, dict):
        defaults.update(s)
    return defaults


def format_gmail_presets(presets_data) -> str:
    if not isinstance(presets_data, dict) or not presets_data:
        return ""
    lines = ["\n<b>অ্যাডমিন নির্ধারিত Gmail তথ্য:</b>"]
    idx = 1
    for item in presets_data.values():
        if isinstance(item, dict):
            fn = item.get("first_name", "")
            ln = item.get("last_name", "")
            gm = item.get("gmail_name", "")
            pw = item.get("password", "")
            lines.append(
                f"{idx}. Name: <code>{fn} {ln}</code> | Gmail: <code>{gm}</code> | Pass: <code>{pw}</code>"
            )
            idx += 1
    return "\n".join(lines) + "\n"


def format_fb_presets(presets_data) -> str:
    if not isinstance(presets_data, dict) or not presets_data:
        return ""
    lines = ["\n<b>অ্যাডমিন নির্ধারিত Facebook তথ্য:</b>"]
    idx = 1
    for item in presets_data.values():
        if isinstance(item, dict):
            fn = item.get("first_name", "")
            ln = item.get("last_name", "")
            pw = item.get("password", "")
            lines.append(
                f"{idx}. First: <code>{fn}</code> | Last: <code>{ln}</code> | Pass: <code>{pw}</code>"
            )
            idx += 1
    return "\n".join(lines) + "\n"


def handle_update(update: dict):
    message = update.get("message")
    if not message or "chat" not in message:
        return

    chat_id = str(message["chat"]["id"])
    text = (message.get("text") or "").strip()
    from_user = message.get("from") or {}
    first_name = from_user.get("first_name") or "User"
    username = from_user.get("username") or ""

    settings = get_settings()
    user = fb_get(f"users/{chat_id}")
    is_new_user = False

    if not isinstance(user, dict):
        is_new_user = True
        user = {
            "id": chat_id,
            "name": first_name,
            "username": username,
            "balance": 0,
            "refer_count": 0,
            "referred_by": None,
            "state": None,
            "temp": {},
            "joined_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        fb_set(f"users/{chat_id}", user)
    else:
        fb_patch(f"users/{chat_id}", {"name": first_name, "username": username})

    # /start and automatic referral bonus
    start_match = re.match(r"^/start(?:\s+(.+))?$", text)
    if start_match:
        ref_param = (start_match.group(1) or "").strip()
        if is_new_user and ref_param and ref_param != chat_id:
            referrer = fb_get(f"users/{ref_param}")
            if isinstance(referrer, dict):
                bonus = float(settings.get("refer_bonus", 10))
                new_ref_bal = float(referrer.get("balance", 0)) + bonus
                new_ref_cnt = int(referrer.get("refer_count", 0)) + 1

                fb_patch(f"users/{ref_param}", {
                    "balance": new_ref_bal,
                    "refer_count": new_ref_cnt,
                })
                fb_patch(f"users/{chat_id}", {"referred_by": ref_param})

                send_msg(
                    ref_param,
                    f"নতুন রেফার সফল হয়েছে!\n"
                    f"আপনি রেফার বোনাস পেয়েছেন: <b>{bonus} টাকা</b>\n"
                    f"মোট রেফার: <b>{new_ref_cnt}</b>",
                )

        fb_patch(f"users/{chat_id}", {"state": None, "temp": {}})
        welcome = (
            f"স্বাগতম, <b>{first_name}</b>!\n\n"
            f"নিচের কিবোর্ড বাটন ব্যবহার করে আনলিমিটেড কাজ ও ইনকাম করুন:\n"
            f"• <b>Gmail Sell</b> — রেট: {settings['gmail_rate']} টাকা\n"
            f"• <b>Old Gmail Sell</b> — রেট: {settings['old_gmail_rate']} টাকা\n"
            f"• <b>Facebook ID Sell</b> — রেট: {settings['fb_rate']} টাকা\n"
            f"• <b>Refer & Earn</b> — প্রতি রেফারে {settings['refer_bonus']} টাকা\n"
            f"• ব্যালেন্স: <b>{user.get('balance', 0)} টাকা</b>"
        )
        send_msg(chat_id, welcome, main_keyboard())
        return

    # Reset state if main keyboard button is tapped
    if text in MENU_BUTTONS:
        fb_patch(f"users/{chat_id}", {"state": None, "temp": {}})
        user["state"] = None
        user["temp"] = {}

    # Main keyboard actions
    if text == "Gmail Sell":
        preset_txt = format_gmail_presets(fb_get("gmail_presets"))
        fb_patch(f"users/{chat_id}", {"state": "await_gmail_email", "temp": {}})
        send_msg(
            chat_id,
            f"<b>Gmail Sell</b> (রেট: {settings['gmail_rate']} টাকা — আনলিমিটেড)\n"
            f"{preset_txt}\n"
            f"যে Gmail তৈরি/ব্যবহার করেছেন সেটির অ্যাড্রেস লিখুন:",
        )
        return

    if text == "Old Gmail Sell":
        preset_txt = format_gmail_presets(fb_get("gmail_presets"))
        fb_patch(f"users/{chat_id}", {"state": "await_old_gmail_email", "temp": {}})
        send_msg(
            chat_id,
            f"<b>Old Gmail Sell</b> (রেট: {settings['old_gmail_rate']} টাকা — আনলিমিটেড)\n"
            f"{preset_txt}\n"
            f"আপনার Old Gmail অ্যাড্রেসটি লিখুন:",
        )
        return

    if text == "Facebook ID Sell":
        preset_txt = format_fb_presets(fb_get("fb_presets"))
        fb_patch(f"users/{chat_id}", {"state": "await_fb_link", "temp": {}})
        send_msg(
            chat_id,
            f"<b>Facebook ID Sell</b> (রেট: {settings['fb_rate']} টাকা — আনলিমিটেড)\n"
            f"{preset_txt}\n"
            f"প্রথমে আপনার তৈরি করা <b>Facebook ID Link</b> পাঠান:",
        )
        return

    if text == "Refer & Earn":
        me = tg_request("getMe")
        bot_username = (me.get("result") or {}).get("username") or "YourBotUsername"
        ref_link = f"https://t.me/{bot_username}?start={chat_id}"
        send_msg(
            chat_id,
            f"<b>Refer & Earn</b>\n\n"
            f"• প্রতি সফল রেফারে বোনাস: <b>{settings['refer_bonus']} টাকা</b>\n"
            f"• আপনার মোট রেফার: <b>{user.get('refer_count', 0)}</b>\n"
            f"• আপনার বর্তমান ব্যালেন্স: <b>{user.get('balance', 0)} টাকা</b>\n\n"
            f"আপনার রেফার লিংক:\n<code>{ref_link}</code>",
        )
        return

    if text == "Withdraw":
        min_w = float(settings.get("min_withdraw", 50))
        bal = float(user.get("balance", 0))
        if bal < min_w:
            send_msg(
                chat_id,
                f"উইথড্র করার জন্য সর্বনিম্ন <b>{min_w} টাকা</b> ব্যালেন্স প্রয়োজন।\n"
                f"আপনার বর্তমান ব্যালেন্স: <b>{bal} টাকা</b>",
            )
            return

        fb_patch(f"users/{chat_id}", {"state": "await_withdraw_method", "temp": {}})
        send_msg(
            chat_id,
            f"আপনার বর্তমান ব্যালেন্স: <b>{bal} টাকা</b>\n\n"
            f"পেমেন্ট মেথড লিখুন (যেমন: bKash, Nagad, Rocket বা Binance):",
        )
        return

    if text == "Support":
        sup = settings.get("support_username", "@admin")
        send_msg(chat_id, f"<b>Support</b>\n\nকোনো সমস্যা বা সাহায্যের জন্য যোগাযোগ করুন: <b>{sup}</b>")
        return

    # Multi-step flows (unlimited submissions allowed)
    state = user.get("state")
    temp = user.get("temp") if isinstance(user.get("temp"), dict) else {}

    if state == "await_gmail_email":
        temp["email"] = text
        fb_patch(f"users/{chat_id}", {"state": "await_gmail_pass", "temp": temp})
        send_msg(chat_id, "এখন এই Gmail-এর বর্তমান <b>Password</b> পাঠান:")
        return

    if state == "await_gmail_pass":
        new_pass = generate_password(12)
        rate = float(settings.get("gmail_rate", 15))
        fb_push("submissions", {
            "type": "gmail",
            "user_id": chat_id,
            "user_name": first_name,
            "email": temp.get("email", ""),
            "old_password": text,
            "new_password": new_pass,
            "amount": rate,
            "status": "pending",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        fb_patch(f"users/{chat_id}", {"state": None, "temp": {}})
        send_msg(
            chat_id,
            f"আপনার <b>Gmail</b> সাবমিট হয়েছে!\n\n"
            f"• Email: <code>{temp.get('email', '')}</code>\n"
            f"• নতুন তৈরি পাসওয়ার্ড: <code>{new_pass}</code>\n"
            f"• নির্ধারিত রেট: <b>{rate} টাকা</b>\n"
            f"• স্ট্যাটাস: <b>Pending Approval</b>\n\n"
            f"আরেকটি সাবমিট করতে আবার নিচের <b>Gmail Sell</b> বাটনে চাপুন।",
        )
        return

    if state == "await_old_gmail_email":
        temp["email"] = text
        fb_patch(f"users/{chat_id}", {"state": "await_old_gmail_pass", "temp": temp})
        send_msg(chat_id, "এখন এই Old Gmail-এর বর্তমান <b>Password</b> পাঠান:")
        return

    if state == "await_old_gmail_pass":
        new_pass = generate_password(12)
        rate = float(settings.get("old_gmail_rate", 25))
        fb_push("submissions", {
            "type": "old_gmail",
            "user_id": chat_id,
            "user_name": first_name,
            "email": temp.get("email", ""),
            "old_password": text,
            "new_password": new_pass,
            "amount": rate,
            "status": "pending",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        fb_patch(f"users/{chat_id}", {"state": None, "temp": {}})
        send_msg(
            chat_id,
            f"আপনার <b>Old Gmail</b> সাবমিট হয়েছে!\n\n"
            f"• Email: <code>{temp.get('email', '')}</code>\n"
            f"• নতুন তৈরি পাসওয়ার্ড: <code>{new_pass}</code>\n"
            f"• নির্ধারিত রেট: <b>{rate} টাকা</b>\n"
            f"• স্ট্যাটাস: <b>Pending Approval</b>\n\n"
            f"আরেকটি সাবমিট করতে আবার নিচের <b>Old Gmail Sell</b> বাটনে চাপুন।",
        )
        return

    if state == "await_fb_link":
        temp["fb_link"] = text
        fb_patch(f"users/{chat_id}", {"state": "await_fb_contact", "temp": temp})
        send_msg(chat_id, "এখন Facebook ID-তে ব্যবহৃত <b>Number বা Email</b> পাঠান:")
        return

    if state == "await_fb_contact":
        temp["fb_contact"] = text
        fb_patch(f"users/{chat_id}", {"state": "await_fb_pass", "temp": temp})
        send_msg(chat_id, "এখন Facebook ID-এর <b>Password</b> পাঠান:")
        return

    if state == "await_fb_pass":
        rate = float(settings.get("fb_rate", 20))
        fb_push("submissions", {
            "type": "facebook",
            "user_id": chat_id,
            "user_name": first_name,
            "fb_link": temp.get("fb_link", ""),
            "contact": temp.get("fb_contact", ""),
            "password": text,
            "amount": rate,
            "status": "pending",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        fb_patch(f"users/{chat_id}", {"state": None, "temp": {}})
        send_msg(
            chat_id,
            f"আপনার <b>Facebook ID</b> সাবমিট হয়েছে!\n\n"
            f"• Link: <code>{temp.get('fb_link', '')}</code>\n"
            f"• Number/Email: <code>{temp.get('fb_contact', '')}</code>\n"
            f"• নির্ধারিত রেট: <b>{rate} টাকা</b>\n"
            f"• স্ট্যাটাস: <b>Pending Approval</b>\n\n"
            f"আরেকটি ID সাবমিট করতে আবার নিচের <b>Facebook ID Sell</b> বাটনে চাপুন।",
        )
        return

    if state == "await_withdraw_method":
        temp["method"] = text
        fb_patch(f"users/{chat_id}", {"state": "await_withdraw_account", "temp": temp})
        send_msg(chat_id, "আপনার <b>Account Number / Wallet Address</b> পাঠান:")
        return

    if state == "await_withdraw_account":
        temp["account"] = text
        fb_patch(f"users/{chat_id}", {"state": "await_withdraw_amount", "temp": temp})
        send_msg(
            chat_id,
            f"কত টাকা উইথড্র করতে চান তা লিখুন (সর্বনিম্ন {settings['min_withdraw']} টাকা, সর্বোচ্চ {user.get('balance', 0)} টাকা):",
        )
        return

    if state == "await_withdraw_amount":
        try:
            amount = float(text)
        except ValueError:
            send_msg(chat_id, "অনুগ্রহ করে সংখ্যায় টাকার পরিমাণ লিখুন।")
            return

        min_w = float(settings.get("min_withdraw", 50))
        bal = float(user.get("balance", 0))
        if amount < min_w or amount > bal:
            send_msg(
                chat_id,
                f"সঠিক পরিমাণ লিখুন। সর্বনিম্ন <b>{min_w} টাকা</b> এবং সর্বোচ্চ <b>{bal} টাকা</b> পর্যন্ত দিতে পারবেন।",
            )
            return

        fb_patch(f"users/{chat_id}", {
            "balance": bal - amount,
            "state": None,
            "temp": {},
        })
        fb_push("withdrawals", {
            "user_id": chat_id,
            "user_name": first_name,
            "method": temp.get("method", ""),
            "account": temp.get("account", ""),
            "amount": amount,
            "status": "pending",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
        send_msg(
            chat_id,
            f"আপনার <b>Withdraw Request</b> জমা হয়েছে!\n\n"
            f"• Method: <b>{temp.get('method', '')}</b>\n"
            f"• Account: <code>{temp.get('account', '')}</code>\n"
            f"• Amount: <b>{amount} টাকা</b>\n"
            f"• স্ট্যাটাস: <b>Pending</b>",
        )
        return

    send_msg(chat_id, "অনুগ্রহ করে নিচের কিবোর্ড বাটন থেকে একটি অপশন সিলেক্ট করুন।", main_keyboard())


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps({"ok": True, "bot": "running"}).encode("utf-8"))

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        raw_body = self.rfile.read(content_length)
        try:
            update = json.loads(raw_body.decode("utf-8"))
            handle_update(update)
        except Exception:
            pass

        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(b'{"ok":true}')
