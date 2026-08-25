---
name: aba-pay-bot-demo
description: Work on this repo — a single-process, pure-Python Telegram wallet bot that auto-credits ABA Pay (KHQR) top-ups with no official bank API. Use when touching bot.py/src/handlers.py flow, config.py settings, ABA QR generation or alert parsing in src/aba_qr.py, the SQLite wallet in src/database.py, or the Telethon listener in src/listener.py.
---

# ABA Pay Wallet Bot (demo)

## What this is

A self-contained Telegram bot (`python-telegram-bot`) that also logs in as a
Telegram *user* (via Telethon) to watch a chat where ABA payment alerts
arrive, and auto-credits a SQLite wallet the moment a matching alert appears.
Everything runs in one process/one host — no Node, no paid gateway, no
NBC/Bakong API, works outside Cambodia because confirmation is via Telegram,
not the bank. See `README.md` for the full narrative and `README.km.md` for
the Khmer version — keep both in sync when user-facing behavior changes.

## Layout

```
bot.py                entry point: builds the PTB Application, post_init
                       starts database + listener, run_polling()
config.py              ALL settings; <ENTER ...> placeholders or env vars
                       (env wins); config.missing() gates startup
login_telethon.py      one-time: generates TELETHON_SESSION
requirements.txt       pinned: python-telegram-bot, telethon, segno, aiosqlite
src/
  aba_qr.py            crc16(), generate_aba_qr() — stamps amount+expiry onto
                        ABA_STATIC_QR (pure string math); parse_aba_notification()
                        via _NOTIF_RE regex
  database.py           aiosqlite wallet: users/payments/processed_trx tables,
                        settle_by_amount(), TopUpBusy, cents-based amounts
  listener.py            Telethon client watching ABA_ALERT_GROUP_ID, normalizes
                        chat id, calls database.settle_by_amount() then on_settled()
  handlers.py            /start + top-up conversation, make_on_settled() callback
```

## Running it

```bash
pip install -r requirements.txt
python login_telethon.py   # one-time, produces TELETHON_SESSION
python bot.py
```

Startup logs `ABA auto-credit: LIVE ✅` when the listener authorized, or
`OFF ⚠️` (QR still works, payments won't auto-credit) if `TELETHON_SESSION`
is empty/invalid. `config.missing()` raises `SystemExit` naming any unset
required value (`BOT_TOKEN`, `ADMIN_IDS`, `TELEGRAM_API_ID`,
`TELEGRAM_API_HASH`, `ABA_ALERT_GROUP_ID`, `ABA_STATIC_QR`) — keep new
required settings wired into that function.

Every setting in `config.py` can be overridden by an identically-named env
var (env wins) — that's the intended path for secrets on a host panel like
Pterodactyl, not editing the file in place.

## Core invariants — do not break these

- **Unique payable amount per pending top-up.** `database.py` reserves
  `payable_cents` distinct from any other active pending payment
  (`+$0.01` steps, capped by `MAX_PENDING`, default 3) so concurrent
  same-amount top-ups don't collide. The wallet is still credited the
  *requested* amount — the offset is only a matching key.
- **One settlement per ABA transaction ID.** `processed_trx` in the schema
  guards against a replayed/duplicate alert crediting twice. Never remove
  that check or settle without recording the trx id.
- **Chat filtering.** `listener.py`'s `_norm()` strips the `-100` supergroup
  prefix before comparing against `ABA_ALERT_GROUP_ID`; messages from any
  other chat are ignored. Don't relax this to "any chat" as a shortcut.
- **QR payload validation.** `generate_aba_qr()` in `src/aba_qr.py` requires
  the static QR to start with `000201`, end with a valid `6304XXXX` CRC,
  use currency tag `5303840` (USD), and carry no pre-existing amount tag
  (`540[1-9]`) — it raises rather than emitting a malformed KHQR. Keep these
  guards when touching QR generation.
- **Notification format is fragile.** `_NOTIF_RE` in `src/aba_qr.py` matches
  ABA's current alert wording (`"$5.00 paid by NAME (*476) via ABA PAY.
  Trx. ID: 178220228091798"`). If a user's ABA alerts are worded
  differently, the fix is adjusting this regex — document it in the README
  troubleshooting section too, don't just patch silently.
- **Never credit from a button press.** Crediting only happens from
  `listener.py` after a real alert settles a payment; the bot UI only
  displays status, it never confirms payment itself.

## Config secrets

`config.py` (or its env-var overrides) holds a live bot token and a full
Telegram *user session* — treat both as passwords. `.gitignore` already
excludes `data/`, `*.db`, `*.session`, and `config.local.py`; don't commit
real values into `config.py` itself, and don't paste a session into an issue
or PR description.

## Testing / verifying a change

There is no automated test suite in this repo (`requirements.txt` has no
test framework) — verify manually:

```bash
python -c "from src.aba_qr import generate_aba_qr, parse_aba_notification; ..."  # exercise QR/parser changes directly
python bot.py   # then run the "Test it" flow from README.md: /start -> Top Up -> pay a small amount -> confirm auto-credit
```

For QR or parser changes, prefer a quick REPL/script check against
`generate_aba_qr` / `parse_aba_notification` before wiring through the bot,
since both are pure functions with no I/O.

## Deployment notes

Two supported targets, both single Python process: a VPS (`nohup`/systemd/pm2)
or a Pterodactyl "Python" plan (pip-only, no `apt`, ≥512MB RAM — generate
`TELETHON_SESSION` locally first since the panel has no interactive
terminal). Keep `bot.py` as the single entry point; don't split the bot and
listener into separate processes without also splitting how they share the
SQLite wallet.
