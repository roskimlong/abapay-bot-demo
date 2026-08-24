"""SQLite wallet + ABA payment store.

Money rules (ported from a battle-tested design):
  • concurrent equal top-ups get UNIQUE payable amounts via +$0.01 cent offsets,
  • the wallet is credited the REQUESTED amount (the offset is only a match key),
  • each ABA transaction id settles at most ONE payment (no double credit).
"""
from __future__ import annotations

import time
from pathlib import Path

import aiosqlite

import config

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    telegram_id INTEGER PRIMARY KEY,
    username    TEXT,
    balance     REAL NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS payments (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id     INTEGER NOT NULL,
    requested_cents INTEGER NOT NULL,
    payable_cents   INTEGER NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending',   -- pending | paid | expired
    trx_id          TEXT,
    qr_chat_id      INTEGER,
    qr_message_id   INTEGER,
    created_at      REAL NOT NULL,
    expires_at      REAL NOT NULL,
    paid_at         REAL
);
CREATE TABLE IF NOT EXISTS processed_trx (
    trx_id     TEXT PRIMARY KEY,
    payment_id INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pay ON payments(payable_cents, status);
"""


def _cents(v: float) -> int:
    return int(round(float(v) * 100))


class TopUpBusy(Exception):
    """Too many pending top-ups, or no free unique amount right now."""


async def _connect() -> aiosqlite.Connection:
    conn = await aiosqlite.connect(config.DB_PATH)
    conn.row_factory = aiosqlite.Row
    return conn


async def init() -> None:
    Path(config.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = await _connect()
    try:
        await conn.executescript(_SCHEMA)
        await conn.commit()
    finally:
        await conn.close()


async def ensure_user(telegram_id: int, username: str | None) -> None:
    conn = await _connect()
    try:
        await conn.execute(
            "INSERT INTO users (telegram_id, username) VALUES (?, ?) "
            "ON CONFLICT(telegram_id) DO UPDATE SET username=excluded.username",
            (telegram_id, username),
        )
        await conn.commit()
    finally:
        await conn.close()


async def get_balance(telegram_id: int) -> float:
    conn = await _connect()
    try:
        cur = await conn.execute("SELECT balance FROM users WHERE telegram_id=?", (telegram_id,))
        row = await cur.fetchone()
        return float(row["balance"]) if row else 0.0
    finally:
        await conn.close()


async def create_topup(telegram_id: int, requested: float) -> dict:
    req = _cents(requested)
    now = time.time()
    ttl = config.INVOICE_TTL_MIN * 60
    conn = await _connect()
    try:
        await conn.execute("BEGIN IMMEDIATE")
        await conn.execute(
            "UPDATE payments SET status='expired' WHERE status='pending' AND expires_at<?", (now,)
        )
        cur = await conn.execute(
            "SELECT payable_cents FROM payments WHERE status='pending' AND expires_at>?", (now,)
        )
        active = [r["payable_cents"] for r in await cur.fetchall()]
        if len(active) >= config.MAX_PENDING:
            await conn.rollback()
            raise TopUpBusy(f"{config.MAX_PENDING} top-ups already pending. Please wait and retry.")
        reserved = set(active)
        payable = next((req + o for o in range(100) if (req + o) not in reserved), None)
        if payable is None:
            await conn.rollback()
            raise TopUpBusy("No unique amount is free right now; try again shortly.")
        cur = await conn.execute(
            "INSERT INTO payments (telegram_id, requested_cents, payable_cents, created_at, expires_at) "
            "VALUES (?,?,?,?,?)",
            (telegram_id, req, payable, now, now + ttl),
        )
        await conn.commit()
        pid = cur.lastrowid
    finally:
        await conn.close()
    return {"id": pid, "requested": req / 100, "payable": payable / 100, "expires_at": now + ttl}


async def set_qr_message(payment_id: int, chat_id: int, message_id: int) -> None:
    conn = await _connect()
    try:
        await conn.execute(
            "UPDATE payments SET qr_chat_id=?, qr_message_id=? WHERE id=?",
            (chat_id, message_id, payment_id),
        )
        await conn.commit()
    finally:
        await conn.close()


async def get_payment(payment_id: int) -> dict | None:
    conn = await _connect()
    try:
        cur = await conn.execute("SELECT * FROM payments WHERE id=?", (payment_id,))
        row = await cur.fetchone()
        return dict(row) if row else None
    finally:
        await conn.close()


async def cancel_payment(payment_id: int) -> bool:
    conn = await _connect()
    try:
        cur = await conn.execute(
            "UPDATE payments SET status='expired' WHERE id=? AND status='pending'", (payment_id,)
        )
        await conn.commit()
        return (cur.rowcount or 0) > 0
    finally:
        await conn.close()


async def settle_by_amount(amount: float, trx_id: str) -> dict | None:
    """Match a paid ABA alert (exact amount) to the newest pending payment and
    credit the user the REQUESTED amount exactly once. Returns a settled dict
    or None (no match / already processed)."""
    cents = _cents(amount)
    now = time.time()
    conn = await _connect()
    try:
        await conn.execute("BEGIN IMMEDIATE")
        cur = await conn.execute("SELECT 1 FROM processed_trx WHERE trx_id=?", (trx_id,))
        if await cur.fetchone():
            await conn.rollback()
            return None
        cur = await conn.execute(
            "SELECT * FROM payments WHERE status='pending' AND payable_cents=? AND expires_at>? "
            "ORDER BY created_at DESC LIMIT 1",
            (cents, now),
        )
        pay = await cur.fetchone()
        if not pay:
            await conn.rollback()
            return None
        pay = dict(pay)
        credit = pay["requested_cents"] / 100
        await conn.execute(
            "UPDATE payments SET status='paid', trx_id=?, paid_at=? WHERE id=?",
            (trx_id, now, pay["id"]),
        )
        await conn.execute(
            "INSERT INTO processed_trx (trx_id, payment_id) VALUES (?,?)", (trx_id, pay["id"])
        )
        await conn.execute(
            "UPDATE users SET balance=balance+? WHERE telegram_id=?", (credit, pay["telegram_id"])
        )
        cur = await conn.execute(
            "SELECT balance FROM users WHERE telegram_id=?", (pay["telegram_id"],)
        )
        new_balance = float((await cur.fetchone())["balance"])
        await conn.commit()
    finally:
        await conn.close()
    return {
        "payment_id": pay["id"],
        "telegram_id": pay["telegram_id"],
        "requested": credit,
        "payable": pay["payable_cents"] / 100,
        "new_balance": new_balance,
        "qr_chat_id": pay["qr_chat_id"],
        "qr_message_id": pay["qr_message_id"],
        "trx_id": trx_id,
    }
