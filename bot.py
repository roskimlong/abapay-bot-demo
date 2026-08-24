"""Entry point for the ABA Pay wallet bot.

    python bot.py           # run the bot
    python login_telethon.py   # one-time: generate the Telethon session

Runs the Telegram bot and the ABA payment listener in ONE process, so it fits a
single Python host (VPS or a Pterodactyl "Python" plan). No Node, no external
service, no geo-restricted API.
"""
from __future__ import annotations

import logging

from telegram.constants import ParseMode
from telegram.ext import Application, ApplicationBuilder, Defaults

import config
from src import database, handlers, listener

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("aba.bot")


async def _post_init(app: Application) -> None:
    await database.init()
    live = await listener.start(handlers.make_on_settled(app))
    log.info("ABA auto-credit: %s", "LIVE ✅" if live else "OFF ⚠️  (QR works, but payments won't auto-credit)")


async def _post_shutdown(app: Application) -> None:
    await listener.stop()


def main() -> None:
    problems = config.missing()
    if problems:
        raise SystemExit(
            "Missing configuration in config.py (or env): "
            + ", ".join(problems)
            + "\nSee the README (section 'Configuration')."
        )
    app = (
        ApplicationBuilder()
        .token(config.BOT_TOKEN)
        .defaults(Defaults(parse_mode=ParseMode.HTML))
        .post_init(_post_init)
        .post_shutdown(_post_shutdown)
        .build()
    )
    handlers.register(app)
    log.info("Starting ABA Pay wallet bot…")
    app.run_polling()


if __name__ == "__main__":
    main()
