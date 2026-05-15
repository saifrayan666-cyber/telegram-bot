# =========================================================
# FULL TELEGRAM BOT
# TEMP MAIL + AUTO OTP + 2FA + UID
# =========================================================

import telebot
import sqlite3
import requests
import pyotp
import random
import string
import threading
import time
import re
import traceback

from telebot.types import ReplyKeyboardMarkup

# =========================================================
# CONFIG
# =========================================================
BOT_TOKEN = "8910349708:AAEtD8XgPUDUxBQOhTmkAjqPEFQ35pE0gTU"
ADMIN_ID = 1978055060

# =========================================================
# BOT
# =========================================================
bot = telebot.TeleBot(
    BOT_TOKEN,
    parse_mode="HTML"
)

# =========================================================
# DATABASE
# =========================================================
conn = sqlite3.connect(
    "database.db",
    check_same_thread=False
)

cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users(
    user_id INTEGER PRIMARY KEY,
    approved INTEGER DEFAULT 0
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS mails(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    email TEXT,
    password TEXT,
    token TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS secrets(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    secret TEXT
)
""")

conn.commit()

# =========================================================
# MEMORY
# =========================================================
login_state = {}
last_messages = {}

# =========================================================
# USER
# =========================================================
def add_user(user_id):

    cursor.execute(
        "INSERT OR IGNORE INTO users(user_id,approved) VALUES(?,?)",
        (user_id,0)
    )

    conn.commit()

def is_approved(user_id):

    cursor.execute(
        "SELECT approved FROM users WHERE user_id=?",
        (user_id,)
    )

    x = cursor.fetchone()

    if x:
        return x[0] == 1

    return False

def approve_user(user_id):

    cursor.execute(
        "UPDATE users SET approved=1 WHERE user_id=?",
        (user_id,)
    )

    conn.commit()

# =========================================================
# RANDOM PASSWORD
# =========================================================
def random_password(length=12):

    chars = string.ascii_letters + string.digits

    return ''.join(
        random.choice(chars)
        for _ in range(length)
    )

# =========================================================
# GET DOMAIN
# =========================================================
def get_domain():

    r = requests.get(
        "https://api.mail.tm/domains",
        timeout=20
    )

    data = r.json()

    return data["hydra:member"][0]["domain"]

# =========================================================
# CREATE MAIL
# =========================================================
def create_mail():

    domain = get_domain()

    username = "brand" + str(
        random.randint(
            100000000000,
            999999999999999
        )
    )

    email = f"{username}@{domain}"

    password = random_password(12)

    payload = {
        "address": email,
        "password": password
    }

    r = requests.post(
        "https://api.mail.tm/accounts",
        json=payload,
        timeout=20
    )

    if r.status_code not in [200,201]:
        return None

    token_req = requests.post(
        "https://api.mail.tm/token",
        json=payload,
        timeout=20
    )

    token = token_req.json()["token"]

    return {
        "email": email,
        "password": password,
        "token": token
    }

# =========================================================
# SAVE MAIL
# =========================================================
def save_mail(user_id,email,password,token):

    cursor.execute("""
    INSERT INTO mails(
        user_id,
        email,
        password,
        token
    )
    VALUES(?,?,?,?)
    """,(
        user_id,
        email,
        password,
        token
    ))

    conn.commit()

# =========================================================
# GET LAST MAIL
# =========================================================
def get_last_mail(user_id):

    cursor.execute("""
    SELECT email,password,token
    FROM mails
    WHERE user_id=?
    ORDER BY id DESC
    LIMIT 1
    """,(user_id,))

    return cursor.fetchone()

# =========================================================
# LOGIN MAIL
# =========================================================
def login_mail(email,password):

    payload = {
        "address": email,
        "password": password
    }

    r = requests.post(
        "https://api.mail.tm/token",
        json=payload,
        timeout=20
    )

    if r.status_code != 200:
        return None

    return r.json()["token"]

# =========================================================
# GET INBOX
# =========================================================
def get_inbox(token):

    headers = {
        "Authorization": f"Bearer {token}"
    }

    r = requests.get(
        "https://api.mail.tm/messages?page=1",
        headers=headers,
        timeout=20
    )

    if r.status_code != 200:
        return []

    data = r.json()

    return data.get(
        "hydra:member",
        []
    )

# =========================================================
# GET FULL MESSAGE
# =========================================================
def get_message(token,message_id):

    headers = {
        "Authorization": f"Bearer {token}"
    }

    r = requests.get(
        f"https://api.mail.tm/messages/{message_id}",
        headers=headers,
        timeout=20
    )

    if r.status_code != 200:
        return None

    return r.json()

# =========================================================
# SAVE SECRET
# =========================================================
def save_secret(user_id,secret):

    cursor.execute("""
    INSERT INTO secrets(
        user_id,
        secret
    )
    VALUES(?,?)
    """,(
        user_id,
        secret
    ))

    conn.commit()

# =========================================================
# GET SAVED
# =========================================================
def get_saved(user_id):

    cursor.execute("""
    SELECT secret
    FROM secrets
    WHERE user_id=?
    """,(user_id,))

    return cursor.fetchall()

# =========================================================
# FACEBOOK UID
# =========================================================
def extract_uid(url):

    headers = {
        "User-Agent":"Mozilla/5.0"
    }

    try:

        r = requests.get(
            url,
            headers=headers,
            timeout=20
        )

        html = r.text

        uid = None

        patterns = [
            r'"userID":"(\d+)"',
            r'"entity_id":"(\d+)"',
            r'"actorID":"(\d+)"'
        ]

        for p in patterns:

            m = re.search(p,html)

            if m:
                uid = m.group(1)
                break

        title = re.search(
            r'<title>(.*?)</title>',
            html
        )

        name = "Unknown"

        if title:
            name = title.group(1)

        return uid,name

    except:
        return None,None

# =========================================================
# AUTO OTP CHECKER
# =========================================================
def auto_checker():

    while True:

        try:

            cursor.execute("""
            SELECT user_id,email,token
            FROM mails
            """)

            rows = cursor.fetchall()

            for row in rows:

                user_id = row[0]
                email = row[1]
                token = row[2]

                inbox = get_inbox(token)

                if not inbox:
                    continue

                latest = inbox[0]

                message_id = latest["id"]

                if user_id not in last_messages:
                    last_messages[user_id] = []

                if message_id in last_messages[user_id]:
                    continue

                last_messages[user_id].append(message_id)

                full = get_message(
                    token,
                    message_id
                )

                body = ""

                if full:

                    if full.get("text"):
                        body = full["text"]

                    elif full.get("html"):
                        body = str(full["html"])

                otp = "NOT FOUND"

                otp_codes = re.findall(
                    r'\b\d{4,8}\b',
                    body
                )

                if otp_codes:
                    otp = otp_codes[0]

                sender = latest["from"]["address"]
                subject = latest.get(
                    "subject",
                    "No Subject"
                )

                bot.send_message(
                    user_id,
                    f"""
📩 NEW MAIL RECEIVED

📧 EMAIL:
<code>{email}</code>

📨 FROM:
<code>{sender}</code>

📝 SUBJECT:
<code>{subject}</code>

🔑 OTP:
<code>{otp}</code>

📩 MESSAGE:
<code>{body[:3000]}</code>
"""
                )

            time.sleep(10)

        except Exception as e:

            print(e)

            time.sleep(10)

# =========================================================
# START
# =========================================================
@bot.message_handler(commands=['start'])
def start(message):

    user_id = message.from_user.id
    username = message.from_user.username
    first_name = message.from_user.first_name

    add_user(user_id)

    if not is_approved(user_id):

        bot.reply_to(
            message,
            f"""
❌ NOT APPROVED

🆔 YOUR ID:
<code>{user_id}</code>

⏳ WAIT FOR ADMIN APPROVAL
""",
            parse_mode="HTML"
        )

        bot.send_message(
            ADMIN_ID,
            f"""
🚨 NEW APPROVAL REQUEST

👤 NAME:
{first_name}

🔗 USERNAME:
@{username if username else 'NO USERNAME'}

🆔 USER ID:
<code>{user_id}</code>

✅ APPROVE:
<code>/approve {user_id}</code>

❌ REJECT:
<code>/reject {user_id}</code>
""",
            parse_mode="HTML"
        )

        return

    markup = ReplyKeyboardMarkup(
        resize_keyboard=True
    )

    markup.row("CHECK UID")
    markup.row("GENERATE 2FA")
    markup.row("SAVE SECRET")
    markup.row("MY SAVED")
    markup.row("NEW MAIL")
    markup.row("MY MAIL")
    markup.row("CHECK INBOX")
    markup.row("LOGIN MAIL")

    bot.reply_to(
        message,
        "✅ BOT ACTIVE",
        reply_markup=markup
    )

# =========================================================
# APPROVE
# =========================================================
@bot.message_handler(commands=['approve'])
def approve(message):

    if message.from_user.id != ADMIN_ID:
        return

    try:

        uid = int(
            message.text.split()[1]
        )

        approve_user(uid)

        bot.reply_to(
            message,
            "✅ USER APPROVED"
        )

        bot.send_message(
            uid,
            "🎉 APPROVED SUCCESSFULLY After sending /start all buttons will appear"
        )

    except:

        bot.reply_to(
            message,
            "/approve USERID"
        )

# =========================================================
# MAIN
# =========================================================
@bot.message_handler(func=lambda m: True)
def main(message):

    try:

        user_id = message.from_user.id
        text = message.text.strip()

        if not is_approved(user_id):

            bot.reply_to(
                message,
                "❌ NOT APPROVED"
            )

            return

        # =================================================
        # SAVE SECRET
        # =================================================
        if text == "SAVE SECRET":

            login_state[user_id] = {
                "step":"save_secret"
            }

            bot.reply_to(
                message,
                "🔐 SEND SECRET KEY"
            )

            return

        # =================================================
        # MY SAVED
        # =================================================
        if text == "MY SAVED":

            data = get_saved(user_id)

            if not data:

                bot.reply_to(
                    message,
                    "❌ NO SAVED SECRET"
                )

                return

            result = "🔐 SAVED SECRETS\n\n"

            for x in data:

                result += f"<code>{x[0]}</code>\n\n"

            bot.reply_to(
                message,
                result
            )

            return

        # =================================================
        # NEW MAIL
        # =================================================
        if text == "NEW MAIL":

            msg = bot.reply_to(
                message,
                "📧 CREATING MAIL..."
            )

            data = create_mail()

            if not data:

                bot.edit_message_text(
                    "❌ FAILED TO CREATE MAIL",
                    chat_id=msg.chat.id,
                    message_id=msg.message_id
                )

                return

            save_mail(
                user_id,
                data["email"],
                data["password"],
                data["token"]
            )

            bot.edit_message_text(
                f"""
✅ MAIL CREATED

📧 EMAIL:
<code>{data['email']}</code>

🔑 PASSWORD:
<code>{data['password']}</code>

📥 AUTO OTP DETECT ENABLED
""",
                chat_id=msg.chat.id,
                message_id=msg.message_id
            )

            return

        # =================================================
        # MY MAIL
        # =================================================
        if text == "MY MAIL":

            data = get_last_mail(user_id)

            if not data:

                bot.reply_to(
                    message,
                    "❌ NO MAIL FOUND"
                )

                return

            bot.reply_to(
                message,
                f"""
📧 YOUR MAIL

EMAIL:
<code>{data[0]}</code>

PASSWORD:
<code>{data[1]}</code>
"""
            )

            return

        # =================================================
        # CHECK INBOX
        # =================================================
        if text == "CHECK INBOX":

            data = get_last_mail(user_id)

            if not data:

                bot.reply_to(
                    message,
                    "❌ NO MAIL"
                )

                return

            token = data[2]

            inbox = get_inbox(token)

            if not inbox:

                bot.reply_to(
                    message,
                    "📭 EMPTY INBOX"
                )

                return

            for mail in inbox[:10]:

                try:

                    msg_id = mail["id"]

                    full = get_message(
                        token,
                        msg_id
                    )

                    sender = mail["from"]["address"]

                    subject = mail.get(
                        "subject",
                        "No Subject"
                    )

                    body = ""

                    if full:

                        if full.get("text"):
                            body = full["text"]

                        elif full.get("html"):
                            body = str(full["html"])

                    otp = "NOT FOUND"

                    otp_find = re.findall(
                        r'\b\d{4,8}\b',
                        body
                    )

                    if otp_find:
                        otp = otp_find[0]

                    bot.send_message(
                        user_id,
                        f"""
📩 MAIL FOUND

📨 FROM:
<code>{sender}</code>

📝 SUBJECT:
<code>{subject}</code>

🔑 OTP:
<code>{otp}</code>

📩 MESSAGE:
<code>{body[:3000]}</code>
"""
                    )

                    time.sleep(1)

                except Exception as e:

                    print(e)

            return

        # =================================================
        # LOGIN MAIL
        # =================================================
        if text == "LOGIN MAIL":

            login_state[user_id] = {
                "step":"login_email"
            }

            bot.reply_to(
                message,
                "📧 SEND EMAIL"
            )

            return

        # =================================================
        # LOGIN FLOW
        # =================================================
        if user_id in login_state:

            step = login_state[user_id]["step"]

            if step == "save_secret":

                save_secret(
                    user_id,
                    text
                )

                bot.reply_to(
                    message,
                    "✅ SECRET SAVED"
                )

                del login_state[user_id]

                return

            if step == "login_email":

                login_state[user_id]["email"] = text
                login_state[user_id]["step"] = "login_password"

                bot.reply_to(
                    message,
                    "🔑 SEND PASSWORD"
                )

                return

            if step == "login_password":

                email = login_state[user_id]["email"]
                password = text

                token = login_mail(
                    email,
                    password
                )

                if not token:

                    bot.reply_to(
                        message,
                        "❌ LOGIN FAILED"
                    )

                    del login_state[user_id]

                    return

                save_mail(
                    user_id,
                    email,
                    password,
                    token
                )

                bot.reply_to(
                    message,
                    "✅ LOGIN SUCCESS"
                )

                del login_state[user_id]

                return

        # =================================================
        # GENERATE 2FA
        # =================================================
        if text == "GENERATE 2FA":

            bot.reply_to(
                message,
                "🔐 SEND SECRET KEY"
            )

            return

        # =================================================
        # SECRET DETECT
        # =================================================
        if len(text) >= 16:

            try:

                totp = pyotp.TOTP(text)

                code = totp.now()

                remain = (
                    30 -
                    int(time.time()) % 30
                )

                bot.reply_to(
                    message,
                    f"""
✅ 2FA GENERATED

🔑 SECRET:
<code>{text}</code>

🔢 CODE:
<code>{code}</code>

⏳ EXPIRES IN:
{remain} SEC
"""
                )

                return

            except:
                pass

        # =================================================
        # CHECK UID
        # =================================================
        if text == "CHECK UID":

            bot.reply_to(
                message,
                "🔗 SEND FACEBOOK URL"
            )

            return

        # =================================================
        # FACEBOOK URL
        # =================================================
        if "facebook.com" in text:

            msg = bot.reply_to(
                message,
                "🔍 EXTRACTING..."
            )

            uid,name = extract_uid(text)

            if uid:

                bot.edit_message_text(
                    f"""
✅ PROFILE FOUND

👤 NAME:
<code>{name}</code>

🆔 UID:
<code>{uid}</code>

🔗 URL:
{text}
""",
                    chat_id=msg.chat.id,
                    message_id=msg.message_id
                )

            else:

                bot.edit_message_text(
                    "❌ UID NOT FOUND",
                    chat_id=msg.chat.id,
                    message_id=msg.message_id
                )

            return

    except Exception as e:

        traceback.print_exc()

# =========================================================
# AUTO THREAD
# =========================================================
threading.Thread(
    target=auto_checker,
    daemon=True
).start()

# =========================================================
# RUN
# =========================================================
while True:

    try:

        print("BOT RUNNING...")

        bot.infinity_polling(
            timeout=60,
            long_polling_timeout=60,
            skip_pending=True
        )

    except Exception as e:

        print(e)

        time.sleep(5)