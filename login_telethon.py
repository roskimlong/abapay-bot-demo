"""One-time Telethon login → prints a StringSession for config.TELETHON_SESSION.

Run this ONCE on any machine with a terminal:

    python login_telethon.py

Enter the phone number of the USER account that is a member of your ABA alert
chat, the login code Telegram sends, and the 2FA password if the account has one.
Copy the printed string into config.py as TELETHON_SESSION (or set the env var).

This logs in a Telegram USER account (not a bot). Keep the resulting session
secret — it grants access to that account.
"""
from __future__ import annotations

from telethon import TelegramClient
from telethon.sessions import StringSession

import config


def main() -> None:
    if not config.TELEGRAM_API_ID or config.TELEGRAM_API_HASH.startswith("<ENTER"):
        raise SystemExit("Set TELEGRAM_API_ID and TELEGRAM_API_HASH in config.py first.")
    with TelegramClient(StringSession(), config.TELEGRAM_API_ID, config.TELEGRAM_API_HASH) as client:
        print("\n=== Login OK — paste this into config.py as TELETHON_SESSION: ===\n")
        print(client.session.save())
        print()


if __name__ == "__main__":
    main()
