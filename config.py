"""
╔══════════════════════════════════════════════════════════════════╗
║  CONFIGURATION — fill in the values marked  <ENTER ...>           ║
╠══════════════════════════════════════════════════════════════════╣
║  Every setting can also be provided as an environment variable     ║
║  (same name). Environment variables win over the values here, so   ║
║  you can keep this file clean and pass secrets via the host panel. ║
╚══════════════════════════════════════════════════════════════════╝

WHERE TO GET EACH VALUE — see the README (section "Configuration").
Quick guide:
  • BOT_TOKEN          -> @BotFather  (create a bot, copy its token)
  • ADMIN_IDS          -> your numeric Telegram id (ask @userinfobot)
  • TELEGRAM_API_ID    -> https://my.telegram.org  -> API development tools
  • TELEGRAM_API_HASH  -> https://my.telegram.org  (same page)
  • TELETHON_SESSION   -> run `python login_telethon.py` once (see README)
  • ABA_ALERT_GROUP_ID -> the Telegram group/channel that receives ABA alerts
  • ABA_STATIC_QR      -> your own ABA static KHQR payload (see README)
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


# ───────────────────────── Telegram BOT (front-end) ─────────────────────────
# Create a NEW bot with @BotFather and paste its token here.
BOT_TOKEN: str = _env("BOT_TOKEN", "<ENTER_YOUR_BOT_TOKEN>")

# Telegram numeric user id(s) that receive admin alerts. Comma-separated.
# Find yours by messaging @userinfobot.
ADMIN_IDS: set[int] = {
    int(x) for x in _env("ADMIN_IDS", "<ENTER_YOUR_TELEGRAM_ID>").replace("<ENTER_YOUR_TELEGRAM_ID>", "0").split(",") if x.strip()
}

# ───────────────────── Telegram USER account (listener) ─────────────────────
# The ABA payment listener logs in as a Telegram USER (not a bot) to read the
# alert group. Get api_id / api_hash from https://my.telegram.org.
TELEGRAM_API_ID: int = int(_env("TELEGRAM_API_ID", "0"))            # <ENTER (a number)>
TELEGRAM_API_HASH: str = _env("TELEGRAM_API_HASH", "<ENTER_YOUR_API_HASH>")

# Produced by `python login_telethon.py` (one-time). Leave blank until then —
# the bot still starts and shows QR codes, but WON'T auto-credit without it.
TELETHON_SESSION: str = _env("TELETHON_SESSION", "")

# The chat where ABA payment alerts arrive (e.g. -1001234567890 for a supergroup).
# The listener only reacts to messages from this chat.
ABA_ALERT_GROUP_ID: int = int(_env("ABA_ALERT_GROUP_ID", "0"))       # <ENTER (a number)>

# ─────────────────────────── ABA merchant QR ────────────────────────────────
# YOUR ABA static KHQR string (the merchant QR from your ABA/Bakong account).
# The bot stamps each payment's amount onto this to make a dynamic QR.
# REQUIRED — get it from your ABA app / KHQR (see README "Getting your ABA QR").
ABA_STATIC_QR: str = _env("ABA_STATIC_QR", "<ENTER_YOUR_ABA_STATIC_KHQR>")

# ──────────────────────────── Behaviour knobs ───────────────────────────────
TOPUP_MIN: float = float(_env("TOPUP_MIN", "0.01"))       # smallest allowed top-up (USD)
TOPUP_MAX: float = float(_env("TOPUP_MAX", "1000"))       # largest allowed top-up (USD)
INVOICE_TTL_MIN: int = int(_env("INVOICE_TTL_MIN", "3"))  # QR lifetime = matching window (minutes)
MAX_PENDING: int = int(_env("MAX_PENDING", "3"))          # max simultaneous unpaid top-ups
POLL_TIMEOUT_MIN: int = int(_env("POLL_TIMEOUT_MIN", "15"))
CURRENCY_LABEL: str = _env("CURRENCY_LABEL", "USD")

# SQLite wallet file (created automatically on first run).
DB_PATH: str = _env("DB_PATH", str(ROOT_DIR / "data" / "wallet.db"))


# ─────────────────────────── validation helper ──────────────────────────────
def missing() -> list[str]:
    """Return a list of settings still left as placeholders / unset."""
    problems: list[str] = []
    if BOT_TOKEN.startswith("<ENTER") or not BOT_TOKEN:
        problems.append("BOT_TOKEN")
    if not ADMIN_IDS or ADMIN_IDS == {0}:
        problems.append("ADMIN_IDS")
    if not TELEGRAM_API_ID:
        problems.append("TELEGRAM_API_ID")
    if TELEGRAM_API_HASH.startswith("<ENTER") or not TELEGRAM_API_HASH:
        problems.append("TELEGRAM_API_HASH")
    if not ABA_ALERT_GROUP_ID:
        problems.append("ABA_ALERT_GROUP_ID")
    if ABA_STATIC_QR.startswith("<ENTER") or not ABA_STATIC_QR:
        problems.append("ABA_STATIC_QR")
    # TELETHON_SESSION is optional to START, but required for AUTO-CREDIT.
    return problems
