"""ABA KHQR generation + ABA alert parsing (pure Python, offline).

No network, no geo-restricted API — the QR is built by local string math, so it
runs anywhere. The merchant QR is supplied by you via config.ABA_STATIC_QR.
"""
from __future__ import annotations

import re
import time


def crc16(value: str) -> str:
    """CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF), 4-hex uppercase — KHQR spec."""
    crc = 0xFFFF
    for ch in value:
        crc ^= (ord(ch) << 8) & 0xFFFF
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return format(crc, "04X")


def _tag(tag_id: str, value: str) -> str:
    if len(value) > 99:
        raise ValueError(f"KHQR tag {tag_id} too long")
    return f"{tag_id}{len(value):02d}{value}"


def generate_aba_qr(amount: float, static_qr: str, ttl_minutes: float = 3,
                    now_ms: int | None = None) -> str:
    """Return a dynamic ABA KHQR for `amount` USD, valid for `ttl_minutes`.

    `static_qr` is YOUR merchant KHQR payload (config.ABA_STATIC_QR).
    """
    static = (static_qr or "").strip()
    if not static or static.startswith("<ENTER"):
        raise ValueError("ABA_STATIC_QR is not set — paste your merchant KHQR in config.py")
    if not re.match(r"^000201", static) or not re.search(r"6304[0-9A-Fa-f]{4}$", static):
        raise ValueError("ABA_STATIC_QR is not a valid EMV/KHQR payload")
    value = float(amount)
    if not (value > 0) or value >= 1_000_000:
        raise ValueError("amount out of range")
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)

    qr = static[:-8]  # strip trailing "6304" + 4-char CRC
    if "010211" in qr:
        qr = qr.replace("010211", "010212")   # static -> dynamic point-of-initiation
    elif "010212" not in qr:
        raise ValueError("KHQR point-of-initiation tag 01 is missing")
    if re.search(r"540[1-9]", qr):
        raise ValueError("static QR already contains an amount tag")
    if "5303840" not in qr:
        raise ValueError("static QR must use USD currency tag 5303840")

    qr = qr.replace("5303840", f"5303840{_tag('54', f'{value:.2f}')}")
    ts = _tag("00", str(now_ms)) + _tag("01", str(now_ms + int(ttl_minutes * 60_000)))
    qr += _tag("99", ts)
    prefix = f"{qr}6304"
    return prefix + crc16(prefix)


_NOTIF_RE = re.compile(
    r"^\$?([\d,]+(?:\.\d{1,2})?)\s+paid by[\s\S]+?\(\*(\d{3})\)[\s\S]+?Trx\.\s*ID:\s*(\d+)",
    re.IGNORECASE,
)


def parse_aba_notification(text: str) -> dict | None:
    """Parse an ABA alert like:
       '$5.00 paid by NAME (*476) via ABA PAY. Trx. ID: 178220228091798'
    Returns {'amount': float, 'trx_id': str} or None if it doesn't match.

    NOTE: ABA's alert wording can vary by account/region. If your alerts look
    different, adjust this regex — see README "Adapting to your ABA alert format".
    """
    if not isinstance(text, str):
        return None
    m = _NOTIF_RE.match(text.strip())
    if not m:
        return None
    amount = float(m.group(1).replace(",", ""))
    return {"amount": amount, "trx_id": m.group(3)} if amount > 0 else None
