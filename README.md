# 🏧 ABA Pay Wallet Bot

A small, self-contained **Telegram wallet bot** that accepts **ABA Pay (KHQR)**
top-ups and credits the user's balance **automatically** the moment payment
lands — with **zero** dependency on official bank APIs.

> ✅ Pure Python · ✅ One process · ✅ Runs anywhere (incl. **outside Cambodia**)
> ✅ No Node.js · ✅ No paid gateway · ✅ No geo-restricted NBC/Bakong API

> 🇰🇭 កំណែ​ភាសាខ្មែរ (Khmer version): see [README.km.md](README.km.md)

---

## 📖 Table of contents

1. [How it works](#-how-it-works)
2. [Architecture diagram](#-architecture)
3. [Project structure](#-project-structure)
4. [Requirements](#-requirements)
5. [Configuration](#-configuration) ← **what you must fill in**
6. [Getting your ABA static QR](#-getting-your-aba-static-qr)
7. [Generate the Telethon session](#-generate-the-telethon-session)
8. [Run locally](#-run-locally)
9. [Deploy (VPS / anajak Pterodactyl)](#-deploy)
10. [Test it](#-test-it)
11. [Troubleshooting](#-troubleshooting)
12. [Security](#-security)
13. [FAQ](#-faq)

---

## 🧠 How it works

ABA doesn't give small merchants a real-time payment API. This bot uses the
trick that actually works everywhere:

1. 🧾 **Make a QR** — it takes *your* ABA static KHQR and stamps the exact amount
   onto it locally (pure math, no network). The customer scans and pays.
2. 🔔 **Read the alert** — when ABA sends a payment notification into a **Telegram
   group** (e.g. forwarded from your phone), a **Telegram user account** (via
   Telethon) reads that message.
3. 🎯 **Match & credit** — the bot matches the alert to the pending top-up **by
   exact amount** and credits the user's wallet **once**.

Because step 1 is local and steps 2–3 use Telegram's global API, **the server
location doesn't matter** — Singapore, EU, anywhere.

### 🪙 The "unique amount" trick
If two people top up `$5.00` at the same time, ABA alerts are ambiguous. So the
bot gives each concurrent top-up a **unique payable amount** (`$5.00`, `$5.01`,
`$5.02`…) and credits the **requested** amount. The cent offset is only a
matching key. Up to `MAX_PENDING` (default 3) at once.

---

## 🗺 Architecture

```
                    ┌──────────────────────────────────────────────┐
                    │                 YOUR SERVER                   │
                    │            (one Python process)               │
   Customer 📱      │                                              │
      │             │   ┌───────────────┐      ┌───────────────┐   │
      │  /start     │   │  Telegram Bot │      │  ABA QR maker │   │
      │────────────▶│──▶│  (handlers)   │─────▶│  (aba_qr.py)  │   │
      │  Top Up     │   └──────┬────────┘      └───────────────┘   │
      │             │          │                                   │
      │  🏧 QR PNG  │◀─────────┘        ┌───────────────┐          │
      │◀────────────│                   │  SQLite wallet │          │
      │             │                   │ (database.py)  │          │
      │  scans &    │                   └──────▲────────┘          │
      │  pays ABA   │                          │ credit once       │
      │             │   ┌───────────────┐      │                   │
      ▼             │   │   Listener    │──────┘                   │
  ABA app 💳        │   │ (Telethon     │  match by amount         │
      │             │   │  user login)  │                          │
      │  payment    │   └──────▲────────┘                          │
      ▼  alert      │          │ reads new messages                │
 ┌───────────────┐  │          │                                   │
 │ Telegram group│──┼──────────┘                                   │
 │ (ABA alerts)  │  │                                              │
 └───────────────┘  └──────────────────────────────────────────────┘
        ▲
        │ ABA payment notifications arrive here
        │ (e.g. forwarded from the phone running the ABA app)
```

**Key point:** something must deliver ABA payment alerts into the Telegram group
(commonly a phone with the ABA app + a notification-to-Telegram forwarder). That
source is independent of this bot's server.

---

## 📁 Project structure

```
aba_bot_template/
├── 📄 bot.py               ▶ entry point (run this)
├── ⚙️  config.py            ▶ ALL settings — fill in the <ENTER ...> values
├── 🔑 login_telethon.py    ▶ one-time: generate the Telethon session
├── 📦 requirements.txt     ▶ pinned dependencies
├── 🙈 .gitignore
├── 📖 README.md            ▶ this file
├── 📖 README.km.md         ▶ 🇰🇭 Khmer version (កំណែ​ភាសាខ្មែរ)
└── 📂 src/
    ├── aba_qr.py           🏧 ABA KHQR generation + alert parsing
    ├── database.py         🪙 SQLite wallet + payment matching
    ├── listener.py         🔔 Telethon ABA alert listener
    └── handlers.py         💬 Telegram bot UI (/start, top-up flow)
```

---

## 🧩 Requirements

| Thing | Why |
| --- | --- |
| 🐍 Python **3.10+** | runs the bot |
| 🤖 A Telegram **bot** | from [@BotFather](https://t.me/BotFather) |
| 👤 A Telegram **user account** | reads the ABA alert group (via Telethon) |
| 🔑 Telegram **API id + hash** | from [my.telegram.org](https://my.telegram.org) |
| 💬 A Telegram **group** | where ABA payment alerts arrive |
| 🏧 Your **ABA static KHQR** | your merchant QR (see below) |
| 🌐 A host | a VPS, or a Pterodactyl **Python** plan (≥ 512 MB RAM) |

Install deps:
```bash
pip install -r requirements.txt
```

---

## ⚙️ Configuration

Open **`config.py`** and replace every `<ENTER ...>` placeholder. Each value can
also be supplied as an environment variable of the same name (env wins).

| Setting | Required | What it is | Where to get it |
| --- | :---: | --- | --- |
| `BOT_TOKEN` | ✅ | Your bot's token | [@BotFather](https://t.me/BotFather) → `/newbot` |
| `ADMIN_IDS` | ✅ | Your numeric Telegram id(s), comma-separated | [@userinfobot](https://t.me/userinfobot) |
| `TELEGRAM_API_ID` | ✅ | User-account API id (a number) | [my.telegram.org](https://my.telegram.org) → API development tools |
| `TELEGRAM_API_HASH` | ✅ | User-account API hash | same page |
| `TELETHON_SESSION` | ⚠️ | Login session for the listener | `python login_telethon.py` (below) |
| `ABA_ALERT_GROUP_ID` | ✅ | Chat id that receives ABA alerts | see "[find a chat id](#how-do-i-find-a-chat-id)" |
| `ABA_STATIC_QR` | ✅ | Your ABA merchant KHQR string | [below](#-getting-your-aba-static-qr) |
| `TOPUP_MIN` / `TOPUP_MAX` | — | Amount bounds (USD) | default `0.01` / `1000` |
| `INVOICE_TTL_MIN` | — | QR lifetime + match window (min) | default `3` |
| `MAX_PENDING` | — | Max simultaneous unpaid top-ups | default `3` |
| `DB_PATH` | — | Wallet database file | default `data/wallet.db` |

> ⚠️ `TELETHON_SESSION` is optional to **start** the bot (QR codes still work),
> but **required for auto-credit**. Without it you'll see `ABA auto-credit: OFF`.

---

## 🏧 Getting your ABA static QR

`ABA_STATIC_QR` is the raw EMV/KHQR payload of your **merchant** QR — a long
string beginning with `000201...` and ending with `6304XXXX`.

How to get it:
- In the **ABA Mobile** app, open your **KHQR / receive** QR and export/share it,
  then decode the QR image to text (any QR-decoder gives the `000201...` string), **or**
- use your existing merchant KHQR string if you already have one.

Paste that whole string as `ABA_STATIC_QR`. The bot validates it on first use and
will tell you if it's not a proper KHQR payload.

> The bot only *adds an amount + expiry* to your static QR. It never changes the
> destination account — funds always go to your ABA account.

---

## 🔑 Generate the Telethon session

The listener signs in as a **Telegram user** to read the alert group. Do this
**once**:

```bash
python login_telethon.py
```

You'll be asked for:
1. 📞 the **phone number** of the user account (international format, e.g. `+855...`)
2. 🔢 the **login code** Telegram sends to that account
3. 🔒 the **2FA password** (only if that account has one)

It prints a long session string — copy it into `config.py` as
`TELETHON_SESSION` (or set the `TELETHON_SESSION` env var).

> 💡 The user account must be a **member of the ABA alert group**.
> 💡 Don't run the *same* session on two servers at once — Telegram may drop it.

---

## ▶️ Run locally

```bash
pip install -r requirements.txt
python bot.py
```

On start you should see:
```
ABA auto-credit: LIVE ✅
Starting ABA Pay wallet bot…
```

If a required setting is missing, the bot exits and tells you which one.

---

## 🚀 Deploy

### Option A — a VPS (Linux)
```bash
pip install -r requirements.txt
# fill config.py (and run login_telethon.py once), then keep it running:
nohup python bot.py > bot.log 2>&1 &
```
(Or use `systemd` / `pm2` / `screen` to keep it alive.)

### Option B — anajak.cloud / Pterodactyl "Python" plan
1. Pick a **Python** plan with **≥ 512 MB RAM**.
2. Upload the whole `aba_bot_template/` folder (Files tab) or pull from git.
3. Make sure `config.py` is filled in — the panel has **no interactive terminal**,
   so generate `TELETHON_SESSION` on your PC **before** uploading.
4. Startup command:
   ```
   pip install -r requirements.txt && python bot.py
   ```
5. Start it and watch the console for `ABA auto-credit: LIVE ✅`.

> 🧱 Pterodactyl is **pip-only** (no `apt`) and **one runtime per server** — all
> good here, since this project is pure Python and single-process.

---

## ✅ Test it

1. Open your bot → **🏧 Top Up (ABA Pay)** → enter a small amount (e.g. `$0.01`).
2. Scan the QR with any ABA/Bakong app and pay the **exact** amount shown.
3. When the ABA alert reaches the group, the bot **auto-credits** your balance
   and sends a ✅ confirmation.

> QR appearing = the bot works. **Auto-credit** additionally requires the
> listener to be `LIVE` and real alerts to arrive in the configured group.

---

## 🛠 Troubleshooting

| Symptom | Cause / Fix |
| --- | --- |
| `ModuleNotFoundError: aiosqlite` (or telethon/segno) | Deps not installed → `pip install -r requirements.txt` |
| Exits: `Missing configuration ...` | Fill the named `<ENTER ...>` values in `config.py` |
| `ABA auto-credit: OFF` | `TELETHON_SESSION` empty or unauthorised → run `login_telethon.py` |
| QR error: `ABA_STATIC_QR is not a valid EMV/KHQR` | Paste the full `000201...6304XXXX` string |
| Paid but not credited | Alert not in `ABA_ALERT_GROUP_ID`, or wording differs — see below |
| Session keeps logging out | Same session used on 2 machines → use one, or a separate account |
| Out of memory on host | Use a plan with ≥ 512 MB RAM |

### Adapting to your ABA alert format
The parser in `src/aba_qr.py` (`parse_aba_notification`) expects text like:
```
$5.00 paid by NAME (*476) via ABA PAY. Trx. ID: 178220228091798
```
If your ABA alerts are worded differently, edit the `_NOTIF_RE` regex there so it
captures the **amount** and a unique **transaction id**.

### How do I find a chat id?
Add the user account to the group, then in `login_telethon.py`'s session you can
list dialogs, or temporarily log any incoming `event.chat_id` in
`src/listener.py`. Supergroups look like `-100XXXXXXXXXX`.

---

## 🔒 Security

- `config.py` (and `TELETHON_SESSION`) hold **secrets**: the bot token and a
  **full Telegram user session**. Anyone with them controls the bot and that
  account. Keep the server private; **never commit real secrets** to a public repo.
- `.gitignore` already excludes `data/`, `*.db`, `*.session`, and `config.local.py`.
- Prefer passing secrets via **environment variables** on your host panel instead
  of hardcoding them.
- Rotate the bot token (@BotFather) and re-login the session if anything leaks.

---

## ❓ FAQ

**Does this work outside Cambodia?**
Yes. It never calls the NBC/Bakong API. QR is local; confirmation is via Telegram.

**Do I need a paid gateway (khqr.cc etc.)?**
No. This matches ABA alerts directly — zero gateway fees.

**Can it double-credit?**
No. Each ABA transaction id settles at most one payment (`processed_trx` guard),
and amounts are made unique per concurrent top-up.

**Can I run it next to another bot on the same account?**
The **listener** logs in as a user account. If two systems watch the **same
group** with the **same account**, both react to each alert (each crediting its
own DB). For a clean setup, give this bot its own Telegram account, or run one.

**Is it a full shop?**
No — it's a wallet + ABA top-up core. It's structured so you can add products,
admin tools, languages, etc. on top.

---

Made for simple, fee-free ABA Pay automation. 🏧⚡
