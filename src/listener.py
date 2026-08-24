"""Telethon userbot listener: watches the ABA alert chat, matches pending
payments by exact amount, credits the wallet exactly once, and calls a callback
so the bot can notify the user. Runs in the same asyncio loop as the bot.
"""
from __future__ import annotations

import logging
from typing import Awaitable, Callable, Optional

from telethon import TelegramClient, events
from telethon.sessions import StringSession

import config
from src import database
from src.aba_qr import parse_aba_notification

log = logging.getLogger("aba.listener")

_client: Optional[TelegramClient] = None


def _norm(value) -> str:
    """Normalise a chat id for comparison (strip -100 supergroup prefix and sign)."""
    s = str(value)
    if s.startswith("-100"):
        s = s[4:]
    return s.lstrip("-")


async def start(on_settled: Callable[[dict], Awaitable[None]]) -> bool:
    """Connect the user session and register the alert handler.
    Returns True if the listener is live, False if it can't authorise."""
    global _client
    if not config.TELETHON_SESSION:
        log.warning("Listener OFF: TELETHON_SESSION is empty. QR works; auto-credit won't.")
        return False

    _client = TelegramClient(
        StringSession(config.TELETHON_SESSION), config.TELEGRAM_API_ID, config.TELEGRAM_API_HASH
    )
    await _client.connect()
    if not await _client.is_user_authorized():
        log.error("Listener OFF: session not authorised. Re-run `python login_telethon.py`.")
        await _client.disconnect()
        _client = None
        return False

    want = _norm(config.ABA_ALERT_GROUP_ID)

    @_client.on(events.NewMessage())
    async def _handler(event):  # noqa: ANN001
        try:
            text = event.message.message if event.message else None
            if not text or (want and _norm(event.chat_id) != want):
                return
            parsed = parse_aba_notification(text)
            if not parsed:
                return
            settled = await database.settle_by_amount(parsed["amount"], parsed["trx_id"])
            if settled:
                log.info("Settled %.2f trx=%s", settled["payable"], parsed["trx_id"])
                await on_settled(settled)
            else:
                log.info("Alert with no matching pending payment (%.2f trx=%s)",
                         parsed["amount"], parsed["trx_id"])
        except Exception:
            log.exception("listener error")

    me = await _client.get_me()
    log.info("Listener LIVE as user id=%s watching chat=%s",
             getattr(me, "id", "?"), config.ABA_ALERT_GROUP_ID)
    return True


async def stop() -> None:
    global _client
    if _client:
        await _client.disconnect()
        _client = None
