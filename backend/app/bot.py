import asyncio
import os
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from telegram import Bot, Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.rag import AskRequest, answer_question

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# Per-chat preferences (in-memory)
chat_selected_doc: dict[int, str] = {}
chat_language: dict[int, str] = {}


def _fetch_filenames(supabase) -> list[str]:
    response = supabase.table("document_chunks").select("filename").execute()
    rows = response.data or []
    return sorted({row["filename"] for row in rows if row.get("filename")})


async def _send_long_message(bot: Bot, chat_id: int, text: str) -> None:
    for i in range(0, len(text), 4000):
        await bot.send_message(chat_id=chat_id, text=text[i : i + 4000])


async def _handle_text_message(
    bot: Bot,
    chat_id: int,
    text: str,
    gemini_client,
    supabase,
    embed_texts: Callable[..., list[list[float]]],
) -> None:
    text = text.strip()
    if not text:
        return

    cmd_word = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""
    args_text = text[len(text.split()[0]) :].strip() if text.startswith("/") else ""

    if cmd_word == "/start":
        welcome = (
            "नमस्ते! Welcome to सबैकोpdf (SabaikoPDF) Bot.\n\n"
            "Ask any question in Nepali or English about uploaded PDFs.\n\n"
            "Commands:\n"
            "/docs — List uploaded PDFs\n"
            "/doc <filename> — Filter questions to one PDF\n"
            "/all — Search across all PDFs\n"
            "/lang <auto|ne|en> — Set reply language\n"
        )
        await bot.send_message(chat_id=chat_id, text=welcome)
        return

    if cmd_word == "/docs":
        filenames = await asyncio.to_thread(_fetch_filenames, supabase)
        if not filenames:
            await bot.send_message(chat_id=chat_id, text="No PDFs uploaded yet.")
            return
        active = chat_selected_doc.get(chat_id)
        lines = ["Uploaded PDFs:"]
        for name in filenames:
            marker = " (selected)" if name == active else ""
            lines.append(f"• {name}{marker}")
        lines.append("\nUse /doc <filename> to filter, or /all to search everything.")
        await _send_long_message(bot, chat_id, "\n".join(lines))
        return

    if cmd_word == "/doc":
        if not args_text:
            current = chat_selected_doc.get(chat_id, "All documents")
            await bot.send_message(
                chat_id=chat_id,
                text=f"Current filter: {current}\nUsage: /doc <filename>\nUse /all to clear filter.",
            )
            return
        filenames = await asyncio.to_thread(_fetch_filenames, supabase)
        if args_text not in filenames:
            await bot.send_message(
                chat_id=chat_id,
                text=f"Document '{args_text}' not found.\nRun /docs to see exact filenames.",
            )
            return
        chat_selected_doc[chat_id] = args_text
        await bot.send_message(chat_id=chat_id, text=f"Filter set to: {args_text}")
        return

    if cmd_word == "/all":
        chat_selected_doc.pop(chat_id, None)
        await bot.send_message(chat_id=chat_id, text="Now searching across all uploaded PDFs.")
        return

    if cmd_word == "/lang":
        choice = args_text.lower()
        if choice not in ("auto", "ne", "en"):
            current = chat_language.get(chat_id, "auto")
            await bot.send_message(
                chat_id=chat_id,
                text=f"Current language: {current}\nUsage: /lang auto | /lang ne | /lang en",
            )
            return
        chat_language[chat_id] = choice
        await bot.send_message(chat_id=chat_id, text=f"Reply language set to: {choice}")
        return

    if text.startswith("/"):
        await bot.send_message(chat_id=chat_id, text="Unknown command. Send /start to see commands.")
        return

    selected_doc = chat_selected_doc.get(chat_id)
    language = chat_language.get(chat_id, "auto")

    await bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)

    try:
        resp = await asyncio.to_thread(
            answer_question,
            gemini_client,
            supabase,
            embed_texts,
            AskRequest(
                question=text,
                filename=selected_doc,
                top_k=5,
                language=language,
            ),
        )
    except Exception as e:
        await bot.send_message(chat_id=chat_id, text=f"Error answering question: {e}")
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

    await _send_long_message(bot, chat_id, "\n".join(reply_parts))


async def _process_webhook_update(
    token: str,
    payload: dict,
    gemini_client,
    supabase,
    embed_texts: Callable[..., list[list[float]]],
) -> None:
    try:
        async with Bot(token=token) as bot:
            update = Update.de_json(payload, bot)
            if not update or not update.message or not update.message.text:
                return
            await _handle_text_message(
                bot=bot,
                chat_id=update.effective_chat.id,
                text=update.message.text,
                gemini_client=gemini_client,
                supabase=supabase,
                embed_texts=embed_texts,
            )
    except Exception as e:
        print(f"Telegram webhook processing error: {e}")


def create_telegram_router(
    gemini_client,
    supabase,
    embed_texts: Callable[..., list[list[float]]],
) -> APIRouter:
    router = APIRouter(tags=["Telegram"])

    @router.get("/telegram/status")
    def telegram_status():
        return {"configured": bool(os.getenv("TELEGRAM_BOT_TOKEN"))}

    @router.post("/telegram/webhook")
    async def telegram_webhook(request: Request, background_tasks: BackgroundTasks):
        token = os.getenv("TELEGRAM_BOT_TOKEN")
        if not token:
            raise HTTPException(status_code=503, detail="TELEGRAM_BOT_TOKEN is not configured.")

        expected_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET")
        if expected_secret:
            got_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
            if got_secret != expected_secret:
                raise HTTPException(status_code=403, detail="Invalid webhook secret.")

        payload = await request.json()
        background_tasks.add_task(
            _process_webhook_update,
            token,
            payload,
            gemini_client,
            supabase,
            embed_texts,
        )
        return {"ok": True}

    return router


def main():
    from app.main import embed_texts, gemini_client, supabase

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN in backend/.env")

    async def on_any_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not update.message or not update.message.text:
            return
        await _handle_text_message(
            bot=context.bot,
            chat_id=update.effective_chat.id,
            text=update.message.text,
            gemini_client=gemini_client,
            supabase=supabase,
            embed_texts=embed_texts,
        )

    application = Application.builder().token(token).build()
    for cmd in ("start", "docs", "doc", "all", "lang"):
        application.add_handler(CommandHandler(cmd, on_any_text))
    application.add_handler(MessageHandler(filters.TEXT, on_any_text))

    print("SabaikoPDF Telegram Bot (polling) is running (Ctrl+C to stop)...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()