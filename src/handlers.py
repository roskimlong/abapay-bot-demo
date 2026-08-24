"""Telegram bot UI: /start, /balance, and the ABA top-up flow."""
from __future__ import annotations

import asyncio
import io
import logging

import segno
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import config
from src import database
from src.aba_qr import generate_aba_qr

log = logging.getLogger("aba.handlers")

STATE_AMOUNT = "await_amount"
_QUICK = [1, 2, 5, 10]


def money(v: float) -> str:
    return f"${float(v):,.2f}"


def menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("🏧 Top Up (ABA Pay)", callback_data="topup")]])


def amount_kb() -> InlineKeyboardMarkup:
    row = [InlineKeyboardButton(f"${a}", callback_data=f"amt:{a}") for a in _QUICK]
    return InlineKeyboardMarkup([row, [InlineKeyboardButton("✏️ Other amount", callback_data="amt:custom")]])


def cancel_kb(pid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("✖ Cancel", callback_data=f"cancel:{pid}")]])


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    u = update.effective_user
    if not u or not update.message:
        return
    await database.ensure_user(u.id, u.username)
    context.user_data.pop("state", None)
    await update.message.reply_text(
        f"🏧 <b>ABA Pay Wallet</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 Balance: <b>{money(await database.get_balance(u.id))}</b>\n\n"
        f"Top up via ABA Pay — your balance updates automatically once paid.",
        reply_markup=menu_kb(),
    )


async def cmd_balance(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    u = update.effective_user
    if not u or not update.message:
        return
    await update.message.reply_text(
        f"💰 Balance: <b>{money(await database.get_balance(u.id))}</b>", reply_markup=menu_kb()
    )


async def cb_topup(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    call = update.callback_query
    if not call or not call.message:
        return
    context.user_data["state"] = STATE_AMOUNT
    await call.message.reply_text(
        f"🏧 <b>Top Up via ABA Pay</b>\n"
        f"Enter an amount ({money(config.TOPUP_MIN)}–{money(config.TOPUP_MAX)}) or tap one:",
        reply_markup=amount_kb(),
    )
    await call.answer()


async def cb_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    call = update.callback_query
    u = update.effective_user
    if not call or not u or not call.data or not call.message:
        return
    choice = call.data.split(":", 1)[1]
    if choice == "custom":
        context.user_data["state"] = STATE_AMOUNT
        await call.answer()
        await call.message.reply_text("Send the amount, e.g. <code>1.00</code>")
        return
    await call.answer()
    await _start_invoice(call.message, context, u, float(choice))


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    u = update.effective_user
    if not u or not update.message or context.user_data.get("state") != STATE_AMOUNT:
        return
    raw = (update.message.text or "").replace(",", ".").replace("$", "").strip()
    try:
        amount = round(float(raw), 2)
    except ValueError:
        await update.message.reply_text("❌ Invalid number, e.g. <code>1.00</code>.")
        return
    if amount < config.TOPUP_MIN or amount > config.TOPUP_MAX:
        await update.message.reply_text(
            f"❌ Must be {money(config.TOPUP_MIN)}–{money(config.TOPUP_MAX)}."
        )
        return
    await _start_invoice(update.message, context, u, amount)


async def _start_invoice(message, context, user, amount: float) -> None:
    await database.ensure_user(user.id, user.username)
    context.user_data.pop("state", None)
    try:
        topup = await database.create_topup(user.id, amount)
    except database.TopUpBusy as e:
        await message.reply_text(f"⏳ {e}")
        return
    try:
        qr_text = generate_aba_qr(topup["payable"], config.ABA_STATIC_QR, config.INVOICE_TTL_MIN)
    except ValueError as e:
        await message.reply_text(f"⚠️ Couldn't build ABA QR: <code>{e}</code>")
        return

    buf = io.BytesIO()
    segno.make(qr_text, error="h").save(buf, kind="png", scale=8, border=4)
    buf.seek(0)

    note = ""
    if abs(topup["payable"] - topup["requested"]) > 0.0001:
        note = (f"\n⚠️ Pay <b>exactly {money(topup['payable'])}</b>; "
                f"wallet credited <b>{money(topup['requested'])}</b>.")
    sent = await message.reply_photo(
        photo=buf,
        caption=(f"🏧 <b>ABA Pay — Scan to Pay</b>\n💵 Pay: <b>{money(topup['payable'])}</b>"
                 f"{note}\n⏳ Valid {config.INVOICE_TTL_MIN} min.\n\n"
                 f"<i>Balance updates automatically once paid.</i>"),
        reply_markup=cancel_kb(topup["id"]),
    )
    await database.set_qr_message(topup["id"], sent.chat_id, sent.message_id)
    context.application.create_task(_expire_watch(context.application, topup["id"], user.id))


async def _expire_watch(app: Application, pid: int, tid: int) -> None:
    await asyncio.sleep(config.INVOICE_TTL_MIN * 60 + 2)
    pay = await database.get_payment(pid)
    if not pay or pay["status"] != "pending":
        return
    await database.cancel_payment(pid)
    if pay.get("qr_chat_id") and pay.get("qr_message_id"):
        try:
            await app.bot.delete_message(pay["qr_chat_id"], pay["qr_message_id"])
        except Exception:
            pass
    try:
        await app.bot.send_message(tid, "⌛ ABA invoice expired. Tap Top Up to retry.", reply_markup=menu_kb())
    except Exception:
        pass


async def cb_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    call = update.callback_query
    if not call or not call.data:
        return
    pid = int(call.data.split(":", 1)[1])
    pay = await database.get_payment(pid)
    if pay and pay["status"] == "paid":
        await call.answer("Already paid.", show_alert=True)
        return
    await database.cancel_payment(pid)
    if call.message:
        try:
            await call.message.delete()
        except Exception:
            pass
    await call.answer("Cancelled.")


def make_on_settled(app: Application):
    """Callback the listener fires when a payment is credited."""
    async def on_settled(s: dict) -> None:
        if s.get("qr_chat_id") and s.get("qr_message_id"):
            try:
                await app.bot.delete_message(s["qr_chat_id"], s["qr_message_id"])
            except Exception:
                pass
        try:
            await app.bot.send_message(
                s["telegram_id"],
                f"✅ <b>Top-up confirmed!</b>\n💵 Credited: <b>{money(s['requested'])}</b>\n"
                f"💰 Balance: <b>{money(s['new_balance'])}</b>",
                reply_markup=menu_kb(),
            )
        except Exception:
            log.exception("notify failed")
        for aid in config.ADMIN_IDS:
            try:
                await app.bot.send_message(
                    aid,
                    f"🏧 ABA top-up: <code>{s['telegram_id']}</code> +{money(s['requested'])} "
                    f"(paid {money(s['payable'])}) trx <code>{s['trx_id']}</code>",
                )
            except Exception:
                pass
    return on_settled


def register(app: Application) -> None:
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("balance", cmd_balance))
    app.add_handler(CallbackQueryHandler(cb_topup, pattern=r"^topup$"))
    app.add_handler(CallbackQueryHandler(cb_amount, pattern=r"^amt:"))
    app.add_handler(CallbackQueryHandler(cb_cancel, pattern=r"^cancel:\d+$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
