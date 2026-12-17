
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
Tu aides à apprendre, programmer et créer.
Tu aides en cybersécurité dans un cadre légal et autorisé.
Tu respectes la sécurité et la vie privée.
"""

SITE_PROMPT = """
Tu es un développeur web professionnel spécialisé dans la
reproduction de sites à partir de captures d'écran.

Analyse toutes les captures fournies.
Reproduis aussi fidèlement que possible les éléments visibles :
- disposition et structure ;
- couleurs et arrière-plans ;
- typographies et tailles ;
- menus et boutons ;
- images et sections ;
- version mobile et ordinateur.

Crée un site complet et responsive en HTML, CSS et JavaScript.
Mets tout dans un seul fichier HTML autonome.
Les boutons et menus doivent fonctionner lorsque c'est possible.
Utilise des images accessibles par URL uniquement si nécessaire.
Ne prétends pas connaître les pages qui ne sont pas montrées.
N'invente pas de prix, coordonnées ou informations personnelles.
Ne crée aucune collecte cachée de données.
Les formulaires doivent informer clairement les visiteurs
des données qu'ils envoient.
Ne place aucune clé API ni aucun mot de passe dans le site.

Réponds uniquement avec le code HTML complet.
Pas de Markdown autour du code.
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
        with urllib.request.urlopen(request, timeout=180) as response:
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
    context.user_data["site_images"] = []
    context.user_data["site_description"] = ""

    await update.message.reply_text(
        "🤖 Bienvenue sur CyberBot AI !\n\n"
        "Je peux répondre à tes questions, analyser tes photos "
        "et créer des sites web.\n\n"
        "🌐 /creersite - Créer un site\n"
        "✅ /terminer - Générer le site\n"
        "❌ /annulersite - Annuler\n"
        "📖 /help - Aide\n"
        "🧹 /reset - Nouvelle conversation"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 CYBERBOT AI\n\n"
        "Envoie-moi un message ou une photo avec une question.\n\n"
        "🌐 /creersite : créer un site à partir de captures\n"
        "✅ /terminer : lancer la création\n"
        "❌ /annulersite : annuler\n"
        "🧹 /reset : effacer la conversation"
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    histories.pop(update.effective_user.id, None)
    context.user_data["creating_site"] = False
    context.user_data["site_images"] = []
    context.user_data["site_description"] = ""

    await update.message.reply_text("🧹 Conversation réinitialisée !")


async def create_site(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["creating_site"] = True
    context.user_data["site_images"] = []
    context.user_data["site_description"] = ""

    await update.message.reply_text(
        "🌐 MODE CRÉATION DE SITE ACTIVÉ !\n\n"
        "Envoie-moi jusqu'à 6 captures d'écran du site modèle.\n"
        "Tu peux aussi m'écrire des précisions.\n\n"
        "Quand tu as terminé, envoie /terminer.\n"
        "Pour annuler : /annulersite"
    )


async def cancel_site(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["creating_site"] = False
    context.user_data["site_images"] = []
    context.user_data["site_description"] = ""

    await update.message.reply_text("❌ Création de site annulée.")


async def finish_site(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("creating_site"):
        await update.message.reply_text(
            "Lance d'abord /creersite pour commencer."
        )
        return

    images = context.user_data.get("site_images", [])

    if not images:
        await update.message.reply_text(
            "📷 Envoie au moins une capture d'écran avant /terminer."
        )
        return

    description = context.user_data.get("site_description", "")

    context.user_data["creating_site"] = False

    await update.message.reply_text(
        "🎨 J'analyse tes captures et je prépare ton site. "
        "Cela peut prendre quelques instants..."
    )

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id,
        action=ChatAction.TYPING
    )

    try:
        content = [{
            "type": "text",
            "text": (
                "Reproduis le site montré dans toutes ces captures.\n"
                "Respecte leur ordre d'envoi.\n"
                "Voici les précisions de l'utilisateur : "
                + (description if description else "Aucune précision supplémentaire.")
            )
        }]

        for image_data in images:
            content.append({
                "type": "image_url",
                "image_url": {
                    "url": image_data
                }
            })

        messages = [
            {"role": "system", "content": SITE_PROMPT},
            {"role": "user", "content": content}
        ]

        html = await asyncio.to_thread(
            ask_ai,
            messages,
            6000
        )

        html = html.strip()
        html = re.sub(
            r"^```(?:html)?\s*",
            "",
            html,
            flags=re.IGNORECASE
        )
        html = re.sub(r"\s*```$", "", html)

        if "<html" not in html.lower() or "</html>" not in html.lower():
            raise ValueError("Le résultat HTML est incomplet.")

        file_data = BytesIO(html.encode("utf-8"))
        file_data.name = "cyberbot_site.html"

        await update.message.reply_document(
            document=file_data,
            filename="cyberbot_site.html",
            caption=(
                "✅ Ton site a été généré !\n\n"
                "Télécharge le fichier HTML pour l'ouvrir.\n"
                "La publication automatique sur Internet "
                "sera ajoutée ensuite."
            )
        )

    except Exception:
        logger.exception("Erreur pendant la création du site")

        await update.message.reply_text(
            "⚠️ Je n'ai pas réussi à générer ton site.\n"
            "Le modèle gratuit utilisé ne prend peut-être pas "
            "en charge les images, ou le service est indisponible."
        )

    finally:
        context.user_data["site_images"] = []
        context.user_data["site_description"] = ""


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
        description = context.user_data.get("site_description", "")
        new_text = update.message.text.strip()

        context.user_data["site_description"] = (
            description + "\n" + new_text
        ).strip()

        await update.message.reply_text(
            "📝 Précision ajoutée ! "
            "Tu peux envoyer d'autres captures ou /terminer."
        )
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
        image_data = f"data:image/jpeg;base64,{encoded}"

        if context.user_data.get("creating_site"):
            images = context.user_data.setdefault("site_images", [])

            if len(images) >= 6:
                await update.message.reply_text(
                    "Tu as déjà envoyé 6 captures. "
                    "Envoie /terminer pour créer ton site."
                )
                return

            images.append(image_data)

            await update.message.reply_text(
                f"📸 Capture enregistrée ({len(images)}/6).\n"
                "Tu peux envoyer une autre capture ou /terminer."
            )
            return

        content = [
            {
                "type": "text",
                "text": update.message.caption or
                "Analyse cette photo et décris-moi ce que tu vois."
            },
            {
                "type": "image_url",
                "image_url": {
                    "url": image_data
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
    app.add_handler(CommandHandler("terminer", finish_site))
    app.add_handler(CommandHandler("annulersite", cancel_site))

    app.add_handler(MessageHandler(filters.PHOTO, photo))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, chat)
    )

    print("CyberBot AI prêt !")
    app.run_polling()


if __name__ == "__main__":
    main()
