
import os
import json
import logging
import asyncio
import urllib.request
import urllib.error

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

# Historique temporaire des conversations
histories = {}

SYSTEM_PROMPT = """
Tu es CyberBot AI, un assistant intelligent polyvalent.
Tu réponds principalement en français.
Tu es accueillant, précis, pédagogique et détaillé.
Tu aides à apprendre, programmer, réfléchir et créer.
Tu peux aider en cybersécurité dans un cadre légal et autorisé.
Tu expliques clairement lorsque tu ne connais pas une réponse.
Tu respectes les règles de sécurité et la vie privée.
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
    user_id = update.effective_user.id
    histories.pop(user_id, None)

    await update.message.reply_text(
        "🤖 Bienvenue sur CyberBot AI !\n\n"
        "Je suis maintenant connecté à une intelligence artificielle.\n"
        "Tu peux me poser tes questions et discuter avec moi.\n\n"
        "Commandes :\n"
        "/start - Recommencer\n"
        "/help - Aide\n"
        "/reset - Nouvelle conversation"
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 CyberBot AI\n\n"
        "Pose-moi tes questions en français !\n"
        "Je peux t'aider à apprendre, programmer, "
        "écrire et réfléchir.\n\n"
        "/reset - Effacer le contexte de la conversation."
    )

async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    histories.pop(update.effective_user.id, None)
    await update.message.reply_text(
        "🧹 Conversation réinitialisée !"
    )

async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    message = update.message.text

    if not OPENROUTER_API_KEY:
        await update.message.reply_text(
            "La clé OpenRouter est manquante."
        )
        return

    history = histories.setdefault(user_id, [])
    history.append({"role": "user", "content": message})

    # Garder les 12 derniers messages
    history[:] = history[-12:]

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ] + history

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id,
        action=ChatAction.TYPING
    )

    try:
        answer = await asyncio.to_thread(ask_ai, messages)

        history.append({
            "role": "assistant",
            "content": answer
        })
        history[:] = history[-12:]

        # Telegram limite les messages à 4096 caractères
        for i in range(0, len(answer), 4000):
            await update.message.reply_text(answer[i:i + 4000])

    except Exception:
        logger.exception("Erreur pendant la réponse IA")
        history.pop()

        await update.message.reply_text(
            "⚠️ Je rencontre un problème pour contacter "
            "mon intelligence artificielle. "
            "Réessaie dans quelques instants."
        )

def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN manquant")

    if not OPENROUTER_API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY manquante")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, chat)
    )

    print("CyberBot AI connecté à OpenRouter !")
    app.run_polling()

if __name__ == "__main__":
    main()
    
