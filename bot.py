
import os
import json
import logging
import asyncio
import urllib.request
import urllib.error
import base64
import re
from io import BytesIO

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

SITE_PROMPT = """
Tu es un développeur web professionnel.
Tu dois créer un site web complet et soigné à partir de la demande.
Utilise HTML, CSS et JavaScript dans un seul fichier HTML autonome.
Le site doit être responsive et fonctionner sur téléphone.
Soigne le design, les couleurs, les animations et les boutons.
Les boutons doivent avoir une fonction cohérente.
Si un formulaire est demandé, affiche clairement les informations
demandées et indique à l'utilisateur ce qui sera envoyé.
Ne crée aucune collecte cachée de données.
Ne prétends pas qu'un formulaire enregistre des données sur un serveur
s'il n'existe pas de connexion réelle.
Ne mets aucune clé API ou aucun mot de passe dans le code.
Réponds uniquement avec le code HTML complet.
N'utilise pas de balises Markdown autour du code.
"""

def ask_ai(messages, max_tokens=1200):
    data = json.dumps({
        "model": MODEL,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": max_tokens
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
        with urllib.request.urlopen(request, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))

        content = result["choices"][0]["message"]["content"]

        if isinstance(content, list):
            content = "\n".join(
                item.get("text", "")
                for item in content
                if isinstance(item, dict)
            )

        return content

    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        logger.error("OpenRouter HTTP %s: %s", error.code, details)
        raise RuntimeError(f"Erreur API {error.code}") from error


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    histories.pop(update.effective_user.id, None)
    context.user_data["creating_site"] = False

    await update.message.reply_text(
        "🤖 Bienvenue sur CyberBot AI !\n\n"
        "Je peux répondre à tes questions, analyser tes photos "
        "et créer des sites web.\n\n"
        "🌐 /creersite - Créer un site web\n"
        "❌ /annulersite - Annuler une création\n"
        "📖 /help - Aide\n"
        "🧹 /reset - Nouvelle conversation"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 CYBERBOT AI\n\n"
        "Envoie-moi un message ou une photo avec une question.\n\n"
        "🌐 /creersite : créer un site web\n"
        "❌ /annulersite : annuler une création\n"
        "🧹 /reset : effacer la conversation\n\n"
        "Pour créer un site, lance /creersite puis décris "
        "le site que tu souhaites."
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    histories.pop(update.effective_user.id, None)
    context.user_data["creating_site"] = False
    await update.message.reply_text("🧹 Conversation réinitialisée !")


async def create_site(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["creating_site"] = True

    await update.message.reply_text(
        "🌐 Création de site activée !\n\n"
        "Décris-moi le site que tu veux :\n"
        "son nom, ses couleurs, ses pages, ses boutons "
        "et ses fonctionnalités.\n\n"
        "Je vais préparer ton fichier HTML.\n"
        "Pour annuler : /annulersite"
    )


async def cancel_site(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["creating_site"] = False
    await update.message.reply_text("❌ Création de site annulée.")


async def generate_site(update: Update, context: ContextTypes.DEFAULT_TYPE):
    request_text = update.message.text.strip()

    if not request_text:
        await update.message.reply_text("Décris le site que tu souhaites créer.")
        return

    if len(request_text) > 5000:
        await update.message.reply_text(
            "Ta description est trop longue. Résume-la en moins de 5 000 caractères."
        )
        return

    context.user_data["creating_site"] = False

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id,
        action=ChatAction.TYPING
    )

    await update.message.reply_text(
        "🎨 Je prépare ton site web. Cela peut prendre un petit moment..."
    )

    try:
        messages = [
            {"role": "system", "content": SITE_PROMPT},
            {"role": "user", "content": request_text}
        ]

        html = await asyncio.to_thread(
            ask_ai,
            messages,
            6000
        )

        html = html.strip()

        html = re.sub(r"^```(?:html)?\s*", "", html, flags=re.IGNORECASE)
        html = re.sub(r"\s*```$", "", html)

        if "<html" not in html.lower() or "</html>" not in html.lower():
            raise ValueError("Le résultat HTML est incomplet.")

        file_data = BytesIO(html.encode("utf-8"))
        file_data.name = "cyberbot_site.html"

        await update.message.reply_document(
            document=file_data,
            filename="cyberbot_site.html",
            caption=(
                "✅ Ton site a été créé !\n\n"
                "Télécharge le fichier HTML pour l'ouvrir.\n"
                "La publication sur Internet sera ajoutée dans une prochaine étape."
            )
        )

    except Exception:
        logger.exception("Erreur pendant la création du site")
        await update.message.reply_text(
            "⚠️ Je n'ai pas réussi à créer le site. "
            "Réessaie avec une description plus simple."
        )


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
            "⚠️ Je n'arrive pas à contacter mon IA. "
            "Réessaie dans quelques instants."
        )


async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("creating_site"):
        await generate_site(update, context)
        return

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
    app.add_handler(CommandHandler("creersite", create_site))
    app.add_handler(CommandHandler("annulersite", cancel_site))

    app.add_handler(MessageHandler(filters.PHOTO, photo))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, chat)
    )

    print("CyberBot AI prêt !")
    app.run_polling()


if __name__ == "__main__":
    main()
