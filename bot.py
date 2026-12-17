
import os
import json
import logging
import asyncio
import urllib.request
import urllib.error
import base64

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

MODEL = "openrouter/free"
API_URL = "https://openrouter.ai/api/v1/chat/completions"

histories = {}

SYSTEM_PROMPT = """
Tu es CyberBot AI, un assistant intelligent polyvalent.
Tu réponds principalement en français.
Tu es accueillant, précis et pédagogique.
Tu peux analyser les images envoyées par les utilisateurs.
Tu décris ce que tu vois sans inventer les détails.
Tu aides à apprendre, programmer et créer.
Tu aides en cybersécurité dans un cadre légal et autorisé.
Tu respectes la sécurité et la vie privée.
"""

def ask_ai(messages):
    data = json.dumps({
        "model": MODEL,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 1200
    }).encode("utf-8")

    request = urllib.request.Request(
        API_URL,
        data=data,
        headers={
            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
            "Content-Type": "application/json",
            "X-Title": "CyberBot AI"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            result = json.loads(response.read().decode("utf-8"))
        return result["choices"][0]["message"]["content"]

    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        logger.error("OpenRouter HTTP %s: %s", error.code, details)
        raise RuntimeError(f"Erreur API {error.code}") from error


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    histories.pop(update.effective_user.id, None)
    await update.message.reply_text(
        "🤖 Bienvenue sur CyberBot AI !\n\n"
        "Tu peux m'envoyer des messages et des photos.\n"
        "Je peux analyser tes images et répondre à tes questions.\n\n"
        "/start - Recommencer\n"
        "/help - Aide\n"
        "/reset - Nouvelle conversation"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 CyberBot AI\n\n"
        "Envoie-moi un message ou une photo avec une question !\n"
        "/reset - Effacer la conversation."
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    histories.pop(update.effective_user.id, None)
    await update.message.reply_text("🧹 Conversation réinitialisée !")


async def process_message(update, context, content):
    user_id = update.effective_user.id
    history = histories.setdefault(user_id, [])
    history.append({"role": "user", "content": content})
    history[:] = history[-12:]

    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id,
        action=ChatAction.TYPING
    )

    try:
        answer = await asyncio.to_thread(ask_ai, messages)

        history.append({"role": "assistant", "content": answer})
        history[:] = history[-12:]

        for i in range(0, len(answer), 4000):
            await update.message.reply_text(answer[i:i + 4000])

    except Exception:
        logger.exception("Erreur pendant la réponse IA")
        if history:
            history.pop()
        await update.message.reply_text(
            "⚠️ Je n'arrive pas à contacter mon IA. Réessaie dans quelques instants."
        )


async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await process_message(
        update, context, update.message.text
    )


async def photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        telegram_photo = update.message.photo[-1]
        telegram_file = await context.bot.get_file(telegram_photo.file_id)

        image_bytes = await telegram_file.download_as_bytearray()
        encoded = base64.b64encode(image_bytes).decode("utf-8")

        content = [
            {
                "type": "text",
                "text": update.message.caption or
                "Analyse cette photo et décris-moi ce que tu vois."
            },
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/jpeg;base64,{encoded}"
                }
            }
        ]

        await process_message(update, context, content)

    except Exception:
        logger.exception("Erreur pendant l'analyse de la photo")
        await update.message.reply_text(
            "⚠️ Je n'ai pas réussi à lire cette photo. Réessaie."
        )


def main():
    if not TOKEN or not OPENROUTER_API_KEY:
        raise RuntimeError("Une variable d'environnement est manquante.")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.PHOTO, photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, chat))

    print("CyberBot AI prêt !")
    app.run_polling()


if __name__ == "__main__":
    main()
    
