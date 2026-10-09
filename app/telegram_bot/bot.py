from __future__ import annotations

import asyncio
import html
from datetime import datetime, timezone

from loguru import logger
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from app.config import settings
from app.db.base import SessionLocal
from app.db.models import Decision, DecisionAction, Job, JobStatus

TELEGRAM_MESSAGE_CHAR_LIMIT = 4000

# Single-user personal bot: maps chat_id -> decision_id awaiting a text
# reply for the Edit flow. In-memory only, lost on restart -- acceptable
# for v1 since a lost in-progress edit just means re-tapping Edit; the
# decision stays 'pending' either way.
_pending_edits: dict[int, int] = {}

_application: Application | None = None
_loop: asyncio.AbstractEventLoop | None = None


def _is_authorized(update: Update) -> bool:
    chat_id = update.effective_chat.id if update.effective_chat else None
    return chat_id is not None and str(chat_id) == str(settings.telegram_chat_id)


def _decision_message_text(job: Job, decision: Decision) -> str:
    flag_line = "⚠️ RED FLAG" if decision.scam_risk_flag else "No red flags"
    title = html.escape(job.title)
    company = html.escape(job.company)
    location = html.escape(job.location or "location not specified")
    draft = html.escape(decision.draft_text or "")
    link = f'<a href="{html.escape(job.apply_url, quote=True)}">View posting</a>\n' if job.apply_url else ""

    header = f"<b>{title}</b>\n{company} — {location}\nScore: {decision.score:.0f}/100 | {flag_line}\n{link}\n"
    room_for_draft = TELEGRAM_MESSAGE_CHAR_LIMIT - len(header)
    if len(draft) > room_for_draft:
        draft = draft[: max(room_for_draft - 20, 0)] + "... (truncated)"
    return f"{header}{draft}"


def _decision_keyboard(decision_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Approve", callback_data=f"approve:{decision_id}"),
                InlineKeyboardButton("❌ Reject", callback_data=f"reject:{decision_id}"),
                InlineKeyboardButton("✏️ Edit", callback_data=f"edit:{decision_id}"),
            ]
        ]
    )


async def send_for_approval(decision_id: int) -> None:
    application = _require_application()
    db = SessionLocal()
    try:
        decision = db.get(Decision, decision_id)
        if decision is None:
            return
        await application.bot.send_message(
            chat_id=settings.telegram_chat_id,
            text=_decision_message_text(decision.job, decision),
            parse_mode="HTML",
            reply_markup=_decision_keyboard(decision.id),
            disable_web_page_preview=True,
        )
    finally:
        db.close()


def send_for_approval_sync(decision_id: int, timeout: float = 30.0) -> None:
    if _application is None or _loop is None:
        logger.warning("Telegram bot not running; cannot dispatch approval message")
        return
    future = asyncio.run_coroutine_threadsafe(send_for_approval(decision_id), _loop)
    future.result(timeout=timeout)


async def _start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_authorized(update):
        return
    await update.message.reply_text(
        "Job Application Agent is running. New drafts will show up here for Approve / Reject / Edit."
    )


async def _handle_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    if not _is_authorized(update):
        logger.warning(f"Ignored callback from unauthorized chat {update.effective_chat.id}")
        return

    action, _, decision_id_str = query.data.partition(":")
    decision_id = int(decision_id_str)

    db = SessionLocal()
    try:
        decision = db.get(Decision, decision_id)
        if decision is None:
            await query.edit_message_text("This job no longer exists.")
            return

        base_text = _decision_message_text(decision.job, decision)

        if decision.action != DecisionAction.pending:
            await query.edit_message_text(
                f"{base_text}\n\n<i>(already {decision.action.value})</i>", parse_mode="HTML"
            )
            return

        job = decision.job
        if action == "approve":
            decision.action = DecisionAction.approved
            decision.decided_at = datetime.now(timezone.utc)
            job.status = JobStatus.approved
            db.commit()
            await query.edit_message_text(f"{base_text}\n\n✅ <b>Approved</b>", parse_mode="HTML")
        elif action == "reject":
            decision.action = DecisionAction.rejected
            decision.decided_at = datetime.now(timezone.utc)
            job.status = JobStatus.rejected
            db.commit()
            await query.edit_message_text(f"{base_text}\n\n❌ <b>Rejected</b>", parse_mode="HTML")
        elif action == "edit":
            _pending_edits[update.effective_chat.id] = decision_id
            await query.edit_message_text(f"{base_text}\n\n✏️ <i>Editing...</i>", parse_mode="HTML")
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text="Send the replacement cover letter text as your next message.",
            )
    finally:
        db.close()


async def _handle_text_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_authorized(update):
        return

    chat_id = update.effective_chat.id
    decision_id = _pending_edits.pop(chat_id, None)
    if decision_id is None:
        return

    db = SessionLocal()
    try:
        decision = db.get(Decision, decision_id)
        if decision is None or decision.action != DecisionAction.pending:
            await update.message.reply_text("That job is no longer pending -- nothing to edit.")
            return

        decision.draft_text = update.message.text
        decision.action = DecisionAction.edited
        decision.decided_at = datetime.now(timezone.utc)
        decision.job.status = JobStatus.approved
        db.commit()
        await update.message.reply_text("Got it -- draft updated and marked ready to send.")
    finally:
        db.close()


def _require_application() -> Application:
    if _application is None:
        raise RuntimeError("Telegram bot application has not been started yet")
    return _application


def build_application() -> Application:
    global _application
    application = Application.builder().token(settings.telegram_bot_token).build()
    application.add_handler(CommandHandler("start", _start_command))
    application.add_handler(CallbackQueryHandler(_handle_button))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, _handle_text_reply))
    _application = application
    return application


async def start_bot() -> None:
    global _loop
    if not settings.telegram_bot_token:
        logger.warning("TELEGRAM_BOT_TOKEN not set; approval bot disabled")
        return
    _loop = asyncio.get_running_loop()
    application = build_application()
    await application.initialize()
    await application.start()
    await application.updater.start_polling()
    logger.info("Telegram approval bot started")


async def stop_bot() -> None:
    global _application, _loop
    if _application is None:
        return
    await _application.updater.stop()
    await _application.stop()
    await _application.shutdown()
    _application = None
    _loop = None
