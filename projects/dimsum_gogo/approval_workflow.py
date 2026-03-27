"""
Dimsum GoGo — Approval Workflow (Gap 4)
========================================
AI-generated review response drafts → Telegram → Jackson approves/edits/rejects → auto-post.

Flow:
  1. New review detected (via Google Business Profile polling or webhook)
  2. AI engine generates a draft response using knowledge base + voice matching
  3. Draft sent to Jackson on Telegram (@Dimsum_gogo_bot) with inline buttons
  4. Jackson taps: ✅ Approve | ✏️ Edit | ❌ Reject
  5. Approved → response posted to Google Business Profile
  6. Edited → Jackson sends corrected text → re-presented for final approval
  7. Rejected → logged, optionally regenerated with feedback

Dependencies:
  pip install python-telegram-bot httpx

Environment variables:
  DIMSUM_TELEGRAM_BOT_TOKEN  — Bot token for @Dimsum_gogo_bot
  DIMSUM_JACKSON_CHAT_ID     — Jackson's Telegram chat ID
  GOOGLE_BUSINESS_API_KEY    — Google Business Profile API credentials (future)
"""

import os
import json
import asyncio
import logging
import hashlib
from datetime import datetime, timezone
from enum import Enum
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional, Callable, Awaitable

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

BOT_TOKEN = os.environ.get("DIMSUM_TELEGRAM_BOT_TOKEN", "")
JACKSON_CHAT_ID = int(os.environ.get("DIMSUM_JACKSON_CHAT_ID", "0"))

DATA_DIR = Path(__file__).parent / "data"
DRAFTS_DIR = DATA_DIR / "drafts"
APPROVED_DIR = DATA_DIR / "approved"
REJECTED_DIR = DATA_DIR / "rejected"
LOG_FILE = DATA_DIR / "approval_log.jsonl"

for d in [DATA_DIR, DRAFTS_DIR, APPROVED_DIR, REJECTED_DIR]:
    d.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
log = logging.getLogger("dimsum.approval")


# ---------------------------------------------------------------------------
# Domain models
# ---------------------------------------------------------------------------

class ReviewPlatform(str, Enum):
    GOOGLE = "google"
    YELP = "yelp"


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    EDITED = "edited"          # Jackson edited, then approved
    REJECTED = "rejected"
    AWAITING_EDIT = "awaiting_edit"  # waiting for Jackson's edited text


@dataclass
class Review:
    """Incoming review from a customer."""
    review_id: str
    platform: ReviewPlatform
    author: str
    rating: int               # 1-5
    text: str
    timestamp: str            # ISO 8601
    language: str = "en"


@dataclass
class DraftResponse:
    """AI-generated response draft awaiting Jackson's approval."""
    draft_id: str
    review: Review
    draft_text: str
    status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    approved_at: Optional[str] = None
    final_text: Optional[str] = None  # differs from draft_text if edited
    rejection_reason: Optional[str] = None
    telegram_message_id: Optional[int] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["review"]["platform"] = self.review.platform.value
        d["status"] = self.status.value
        return d


# ---------------------------------------------------------------------------
# Persistence helpers
# ---------------------------------------------------------------------------

def _save_draft(draft: DraftResponse) -> Path:
    path = DRAFTS_DIR / f"{draft.draft_id}.json"
    path.write_text(json.dumps(draft.to_dict(), indent=2, ensure_ascii=False))
    return path


def _load_draft(draft_id: str) -> Optional[DraftResponse]:
    path = DRAFTS_DIR / f"{draft_id}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    review_data = data.pop("review")
    review_data["platform"] = ReviewPlatform(review_data["platform"])
    review = Review(**review_data)
    data["status"] = ApprovalStatus(data["status"])
    return DraftResponse(review=review, **data)


def _move_draft(draft: DraftResponse):
    """Move draft file to approved/ or rejected/ based on final status."""
    src = DRAFTS_DIR / f"{draft.draft_id}.json"
    if draft.status in (ApprovalStatus.APPROVED, ApprovalStatus.EDITED):
        dest = APPROVED_DIR / f"{draft.draft_id}.json"
    elif draft.status == ApprovalStatus.REJECTED:
        dest = REJECTED_DIR / f"{draft.draft_id}.json"
    else:
        return
    dest.write_text(json.dumps(draft.to_dict(), indent=2, ensure_ascii=False))
    if src.exists():
        src.unlink()


def _append_log(event: dict):
    event["logged_at"] = datetime.now(timezone.utc).isoformat()
    with open(LOG_FILE, "a") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# Draft generation (integration point — plug in AI engine here)
# ---------------------------------------------------------------------------

def generate_draft_id(review: Review) -> str:
    """Deterministic draft ID from review to prevent duplicates."""
    h = hashlib.sha256(f"{review.platform.value}:{review.review_id}".encode()).hexdigest()[:12]
    return f"draft_{h}"


async def generate_response_draft(
    review: Review,
    ai_engine: Optional[Callable[[Review], Awaitable[str]]] = None,
) -> DraftResponse:
    """
    Generate an AI draft response for a review.

    If `ai_engine` is provided, it's called with the review and should return
    the draft text. Otherwise, a placeholder template is used.

    In production, `ai_engine` connects to the Jackson AI engine which uses
    the knowledge base (menus, pricing, voice) to produce a response that
    sounds like Jackson.
    """
    draft_id = generate_draft_id(review)

    if ai_engine:
        draft_text = await ai_engine(review)
    else:
        # Placeholder — replaced by real AI engine in production
        draft_text = _placeholder_draft(review)

    draft = DraftResponse(draft_id=draft_id, review=review, draft_text=draft_text)
    _save_draft(draft)
    _append_log({
        "event": "draft_generated",
        "draft_id": draft_id,
        "review_id": review.review_id,
        "platform": review.platform.value,
    })
    log.info("Draft %s generated for %s review %s", draft_id, review.platform.value, review.review_id)
    return draft


def _placeholder_draft(review: Review) -> str:
    """Fallback template when AI engine is not connected."""
    greeting = "Thank you" if review.rating >= 4 else "We appreciate your feedback"
    return (
        f"{greeting}, {review.author}! We're glad you took the time to share your experience "
        f"at Dim Sum Go Go. Your thoughts help us keep improving. "
        f"We hope to welcome you back soon!"
    )


# ---------------------------------------------------------------------------
# Google Business Profile posting (integration point)
# ---------------------------------------------------------------------------

async def post_response_to_google(review: Review, response_text: str) -> bool:
    """
    Post the approved response to Google Business Profile.

    TODO: Implement with Google Business Profile API.
    Requires OAuth 2.0 + Jackson's business verification.
    For now, logs the intent and returns True.
    """
    log.info(
        "POST to Google Business Profile — review %s — response: %s",
        review.review_id,
        response_text[:80],
    )
    _append_log({
        "event": "response_posted",
        "review_id": review.review_id,
        "platform": review.platform.value,
        "response_length": len(response_text),
        "posted": True,
    })
    # In production: call Google Business Profile API here
    return True


# ---------------------------------------------------------------------------
# Telegram approval bot
# ---------------------------------------------------------------------------

def _format_review_message(draft: DraftResponse) -> str:
    """Format the Telegram message showing the review and draft response."""
    r = draft.review
    stars = "⭐" * r.rating + "☆" * (5 - r.rating)
    platform_label = r.platform.value.capitalize()

    return (
        f"📋 <b>New {platform_label} Review</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>{r.author}</b>  {stars}\n"
        f"📅 {r.timestamp[:10]}\n\n"
        f"<i>\"{r.text}\"</i>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"✍️ <b>AI Draft Response:</b>\n\n"
        f"{draft.draft_text}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<code>Draft ID: {draft.draft_id}</code>"
    )


def _approval_keyboard(draft_id: str) -> InlineKeyboardMarkup:
    """Inline keyboard: Approve / Edit / Reject."""
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Approve", callback_data=f"approve:{draft_id}"),
            InlineKeyboardButton("✏️ Edit", callback_data=f"edit:{draft_id}"),
            InlineKeyboardButton("❌ Reject", callback_data=f"reject:{draft_id}"),
        ]
    ])


class ApprovalBot:
    """
    Telegram bot that presents AI-generated review response drafts
    to Jackson for approval, editing, or rejection.
    """

    def __init__(self, token: str = BOT_TOKEN, jackson_chat_id: int = JACKSON_CHAT_ID):
        self.token = token
        self.jackson_chat_id = jackson_chat_id
        self._app: Optional[Application] = None
        # Track which drafts are awaiting edited text from Jackson
        self._awaiting_edit: dict[int, str] = {}  # chat_id -> draft_id

    def build(self) -> Application:
        """Build the Telegram application with handlers."""
        self._app = Application.builder().token(self.token).build()

        # Command handlers
        self._app.add_handler(CommandHandler("start", self._cmd_start))
        self._app.add_handler(CommandHandler("status", self._cmd_status))
        self._app.add_handler(CommandHandler("pending", self._cmd_pending))

        # Callback query handler (inline keyboard buttons)
        self._app.add_handler(CallbackQueryHandler(self._handle_callback))

        # Text message handler (for receiving edited text)
        self._app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._handle_text))

        return self._app

    async def send_draft_for_approval(self, draft: DraftResponse) -> int:
        """
        Send a draft response to Jackson's Telegram for review.
        Returns the Telegram message ID.
        """
        if not self._app:
            self.build()

        bot = self._app.bot
        msg = await bot.send_message(
            chat_id=self.jackson_chat_id,
            text=_format_review_message(draft),
            parse_mode="HTML",
            reply_markup=_approval_keyboard(draft.draft_id),
        )
        draft.telegram_message_id = msg.message_id
        _save_draft(draft)
        log.info("Draft %s sent to Jackson (msg_id=%d)", draft.draft_id, msg.message_id)
        return msg.message_id

    # --- Command handlers ---

    async def _cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        await update.message.reply_text(
            "👋 Dim Sum Go Go AI Assistant\n\n"
            "I'll send you review response drafts for approval.\n\n"
            "Commands:\n"
            "/pending — Show pending drafts\n"
            "/status — System status"
        )

    async def _cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        pending = len(list(DRAFTS_DIR.glob("*.json")))
        approved = len(list(APPROVED_DIR.glob("*.json")))
        rejected = len(list(REJECTED_DIR.glob("*.json")))
        await update.message.reply_text(
            f"📊 <b>Approval Workflow Status</b>\n\n"
            f"⏳ Pending: {pending}\n"
            f"✅ Approved: {approved}\n"
            f"❌ Rejected: {rejected}",
            parse_mode="HTML",
        )

    async def _cmd_pending(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        drafts = list(DRAFTS_DIR.glob("*.json"))
        if not drafts:
            await update.message.reply_text("No pending drafts. 🎉")
            return
        for draft_path in drafts:
            draft = _load_draft(draft_path.stem)
            if draft and draft.status == ApprovalStatus.PENDING:
                await update.message.reply_text(
                    _format_review_message(draft),
                    parse_mode="HTML",
                    reply_markup=_approval_keyboard(draft.draft_id),
                )

    # --- Callback (button press) handler ---

    async def _handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()

        action, draft_id = query.data.split(":", 1)
        draft = _load_draft(draft_id)

        if not draft:
            await query.edit_message_text("⚠️ Draft not found. It may have already been processed.")
            return

        if action == "approve":
            await self._approve_draft(query, draft)
        elif action == "edit":
            await self._request_edit(query, draft)
        elif action == "reject":
            await self._reject_draft(query, draft)

    async def _approve_draft(self, query, draft: DraftResponse):
        """Approve and post the response."""
        draft.status = ApprovalStatus.APPROVED
        draft.approved_at = datetime.now(timezone.utc).isoformat()
        draft.final_text = draft.draft_text

        # Post to platform
        posted = await post_response_to_google(draft.review, draft.final_text)

        _save_draft(draft)
        _move_draft(draft)
        _append_log({
            "event": "approved",
            "draft_id": draft.draft_id,
            "review_id": draft.review.review_id,
            "posted": posted,
        })

        status = "✅ Posted" if posted else "⚠️ Approved but posting failed"
        await query.edit_message_text(
            _format_review_message(draft) + f"\n\n<b>{status}</b>",
            parse_mode="HTML",
        )
        log.info("Draft %s approved and posted=%s", draft.draft_id, posted)

    async def _request_edit(self, query, draft: DraftResponse):
        """Ask Jackson to send the edited text."""
        draft.status = ApprovalStatus.AWAITING_EDIT
        _save_draft(draft)
        self._awaiting_edit[query.message.chat_id] = draft.draft_id

        await query.edit_message_text(
            _format_review_message(draft)
            + "\n\n✏️ <b>Send your edited response as a message.</b>\n"
            "I'll present it for final approval.",
            parse_mode="HTML",
        )
        log.info("Draft %s awaiting edit from Jackson", draft.draft_id)

    async def _reject_draft(self, query, draft: DraftResponse):
        """Reject the draft. Optionally regenerate."""
        draft.status = ApprovalStatus.REJECTED
        draft.rejection_reason = "Rejected by Jackson"
        _save_draft(draft)
        _move_draft(draft)
        _append_log({
            "event": "rejected",
            "draft_id": draft.draft_id,
            "review_id": draft.review.review_id,
        })

        await query.edit_message_text(
            _format_review_message(draft) + "\n\n<b>❌ Rejected</b>",
            parse_mode="HTML",
        )
        log.info("Draft %s rejected", draft.draft_id)

    # --- Text message handler (edited response from Jackson) ---

    async def _handle_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        chat_id = update.effective_chat.id
        draft_id = self._awaiting_edit.pop(chat_id, None)

        if not draft_id:
            # Not expecting edited text — ignore or show help
            return

        draft = _load_draft(draft_id)
        if not draft:
            await update.message.reply_text("⚠️ Draft not found.")
            return

        # Update draft with Jackson's edited text
        draft.draft_text = update.message.text
        draft.status = ApprovalStatus.PENDING
        _save_draft(draft)

        # Re-present for final approval
        await update.message.reply_text(
            f"📝 <b>Updated Draft:</b>\n\n{draft.draft_text}\n\n"
            f"<code>Draft ID: {draft.draft_id}</code>",
            parse_mode="HTML",
            reply_markup=_approval_keyboard(draft.draft_id),
        )
        log.info("Draft %s updated with Jackson's edit, re-presented for approval", draft.draft_id)


# ---------------------------------------------------------------------------
# Public API — used by the review monitor / orchestrator
# ---------------------------------------------------------------------------

_bot_instance: Optional[ApprovalBot] = None


def get_bot() -> ApprovalBot:
    """Get or create the singleton ApprovalBot instance."""
    global _bot_instance
    if _bot_instance is None:
        _bot_instance = ApprovalBot()
        _bot_instance.build()
    return _bot_instance


async def submit_review_for_approval(
    review: Review,
    ai_engine: Optional[Callable[[Review], Awaitable[str]]] = None,
) -> DraftResponse:
    """
    Full pipeline: generate draft → send to Jackson on Telegram.

    This is the main entry point called by the review monitor when
    a new review is detected.

    Args:
        review: The incoming customer review
        ai_engine: Optional AI engine callable for generating the draft.
                   If None, uses placeholder template.

    Returns:
        The DraftResponse with Telegram message ID set.
    """
    # Check for duplicate
    draft_id = generate_draft_id(review)
    existing = _load_draft(draft_id)
    if existing and existing.status != ApprovalStatus.REJECTED:
        log.info("Draft %s already exists (status=%s), skipping", draft_id, existing.status.value)
        return existing

    # Generate draft
    draft = await generate_response_draft(review, ai_engine=ai_engine)

    # Send to Jackson
    bot = get_bot()
    await bot.send_draft_for_approval(draft)

    return draft


# ---------------------------------------------------------------------------
# Standalone runner
# ---------------------------------------------------------------------------

def run_bot():
    """
    Run the approval bot standalone (polling mode).

    Usage:
        DIMSUM_TELEGRAM_BOT_TOKEN=... DIMSUM_JACKSON_CHAT_ID=... python approval_workflow.py
    """
    if not BOT_TOKEN:
        print("ERROR: Set DIMSUM_TELEGRAM_BOT_TOKEN environment variable")
        return
    if not JACKSON_CHAT_ID:
        print("ERROR: Set DIMSUM_JACKSON_CHAT_ID environment variable")
        return

    bot = get_bot()
    log.info("Starting Dimsum GoGo approval bot (@Dimsum_gogo_bot)...")
    bot._app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    run_bot()
