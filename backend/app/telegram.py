"""Telegram Bot API (plain HTTPS with httpx, no extra library).

Set TELEGRAM_BOT_TOKEN (from @BotFather). The backend reads the bot's messages by polling
(getUpdates), so it works without a public URL. A chat is connected to a company when
someone opens the "Connect Telegram" link and presses Start (in a private chat or a group).
The token is part of every API URL, so it is never logged and never put in error messages.
"""

from __future__ import annotations

import logging
import time

import httpx

from .config import settings

log = logging.getLogger("fleetshield.telegram")
logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx would log request URLs (with the token)

MAX_MESSAGE = 4096


class TelegramError(Exception):
    """A Telegram API call failed. The message is safe to show (no token in it)."""


class ChatGone(TelegramError):
    """The bot can't write to this chat anymore (blocked, removed from the group, chat deleted)."""


def configured() -> bool:
    return bool(settings.telegram_bot_token)


def call(method: str, http_timeout: float = 20, **params) -> dict | list | bool:
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/{method}"
    for attempt in range(2):
        try:
            r = httpx.post(url, json=params, timeout=http_timeout)
            data = r.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise TelegramError(f"Couldn't reach Telegram ({type(exc).__name__})") from None
        if data.get("ok"):
            return data["result"]
        code, description = data.get("error_code"), data.get("description", "unknown error")
        retry = (data.get("parameters") or {}).get("retry_after")
        if code == 429 and retry and retry <= 10 and attempt == 0:
            time.sleep(retry)
            continue
        if code == 401:
            raise TelegramError("Telegram rejected the bot token. Check TELEGRAM_BOT_TOKEN.")
        if code == 403 or (code == 400 and "chat not found" in description.lower()):
            raise ChatGone(description)
        raise TelegramError(f"Telegram error {code}: {description}")
    raise TelegramError("Telegram is busy, please try again")


_bot_username: str | None = None


def bot_username() -> str | None:
    """The bot's @username (for t.me links). None if Telegram can't be reached."""
    global _bot_username
    if _bot_username is None and configured():
        try:
            _bot_username = call("getMe")["username"]
        except TelegramError as exc:
            log.warning("Telegram bot unavailable: %s", exc)
    return _bot_username


def split_message(text: str, limit: int = MAX_MESSAGE) -> list[str]:
    """Split a long message on line breaks so each part fits Telegram's limit."""
    parts, current = [], ""
    for line in text.split("\n"):
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > limit and current:
            parts.append(current)
            current = line[:limit]
        else:
            current = candidate[:limit]
    if current:
        parts.append(current)
    return parts


def send_message(chat_id: int, html_text: str) -> None:
    for part in split_message(html_text):
        call("sendMessage", chat_id=chat_id, text=part, parse_mode="HTML",
             link_preview_options={"is_disabled": True})
