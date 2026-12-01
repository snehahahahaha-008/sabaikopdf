import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.main import embed_texts, gemini_client, supabase
from app.rag import AskRequest, answer_question

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# Per-chat preferences (in-memory)
chat_selected_doc: dict[int, str] = {}
chat_language: dict[int, str] = {}


def _fetch_filenames() -> list[str]:
    response = supabase.table("document_chunks").select("filename").execute()
    rows = response.data or []
    return sorted({row["filename"] for row in rows if row.get("filename")})


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome = (
        "नमस्ते! Welcome to सबैकोpdf (SabaikoPDF) Bot.\n\n"
        "Ask any question in Nepali or English about uploaded PDFs.\n\n"
        "Commands:\n"
        "/docs — List uploaded PDFs\n"
        "/doc <filename> — Filter questions to one PDF\n"
        "/all — Search across all PDFs\n"
        "/lang <auto|ne|en> — Set reply language\n"
    )
    await update.message.reply_text(welcome)


async def docs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    filenames = await asyncio.to_thread(_fetch_filenames)
    if not filenames:
        await update.message.reply_text("No PDFs uploaded yet.")
        return

    chat_id = update.effective_chat.id
    active = chat_selected_doc.get(chat_id)
    lines = ["Uploaded PDFs:"]
    for name in filenames:
        marker = " (selected)" if name == active else ""
        lines.append(f"• {name}{marker}")
    lines.append("\nUse /doc <filename> to filter, or /all to search everything.")
    await update.message.reply_text("\n".join(lines))


async def doc_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not context.args:
        current = chat_selected_doc.get(chat_id, "All documents")
        await update.message.reply_text(
            f"Current filter: {current}\nUsage: /doc <filename>\nUse /all to clear filter."
        )
        return

    filename = " ".join(context.args).strip()
    filenames = await asyncio.to_thread(_fetch_filenames)
    if filename not in filenames:
        await update.message.reply_text(
            f"Document '{filename}' not found.\nRun /docs to see exact filenames."
        )
        return

    chat_selected_doc[chat_id] = filename
    await update.message.reply_text(f"Filter set to: {filename}")


async def all_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    chat_selected_doc.pop(chat_id, None)
    await update.message.reply_text("Now searching across all uploaded PDFs.")


async def lang_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not context.args or context.args[0].lower() not in ("auto", "ne", "en"):
        current = chat_language.get(chat_id, "auto")
        await update.message.reply_text(
            f"Current language: {current}\nUsage: /lang auto | /lang ne | /lang en"
        )
        return

    choice = context.args[0].lower()
    chat_language[chat_id] = choice
    await update.message.reply_text(f"Reply language set to: {choice}")


async def handle_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    question = update.message.text.strip()
    chat_id = update.effective_chat.id
    selected_doc = chat_selected_doc.get(chat_id)
    language = chat_language.get(chat_id, "auto")

    await update.effective_chat.send_action(ChatAction.TYPING)

    try:
        resp = await asyncio.to_thread(
            answer_question,
            gemini_client,
            supabase,
            embed_texts,
            AskRequest(
                question=question,
                filename=selected_doc,
                top_k=5,
                language=language,
            ),
        )
    except Exception as e:
        await update.message.reply_text(f"Error answering question: {e}")
        return

    reply_parts = [resp.answer]
    if resp.found and resp.sources:
        seen = set()
        source_lines = []
        for src in resp.sources:
            key = (src.filename, src.page)
            if key not in seen:
                seen.add(key)
                source_lines.append(f"• {src.filename} (Page {src.page})")
        reply_parts.append("\nSources:\n" + "\n".join(source_lines))

    full_reply = "\n".join(reply_parts)

    # Telegram message limit is 4096 chars
    for i in range(0, len(full_reply), 4000):
        await update.message.reply_text(full_reply[i : i + 4000])


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN in backend/.env")

    application = Application.builder().token(token).build()
    application.add_handler(CommandHandler("start", start_cmd))
    application.add_handler(CommandHandler("docs", docs_cmd))
    application.add_handler(CommandHandler("doc", doc_cmd))
    application.add_handler(CommandHandler("all", all_cmd))
    application.add_handler(CommandHandler("lang", lang_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_question))

    print("SabaikoPDF Telegram Bot is running (Ctrl+C to stop)...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()