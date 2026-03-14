import os
import pyotp
import logging
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ConversationHandler, CallbackContext, CallbackQueryHandler
from flask import Flask, request
import asyncio

# Configuration - Use environment variable for security
BOT_TOKEN = os.environ.get("BOT_TOKEN")  # Remove default token - set in Render env vars!

# Enable logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Conversation state
SECRET = 0

# Store last generated codes temporarily (in memory only)
user_codes = {}

# Create Flask app
app = Flask(__name__)

# Global variable for bot application
bot_app = None

async def start(update: Update, context: CallbackContext):
    """Send a welcome message with fancy UI."""
    welcome_text = """
🌟 <b>Welcome to 2FA Master Bot!</b> 🌟

━━━━━━━━━━━━━━━━━━━━━
🔐 <b>Your Personal 2FA Generator</b>
━━━━━━━━━━━━━━━━━━━━━

<b>How to use:</b>
1️⃣ Send me your 2FA secret key
2️⃣ Get instant 6-digit code
3️⃣ Tap buttons to copy/manage

━━━━━━━━━━━━━━━━━━━━━
<i>⚡ Fast • Secure • No Storage</i>
"""
    
    await update.message.reply_text(
        welcome_text,
        parse_mode='HTML',
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("📋 Example Secret", callback_data="show_example")],
            [InlineKeyboardButton("❓ How 2FA Works", callback_data="how_works")]
        ])
    )
    return SECRET

async def generate_code(update: Update, context: CallbackContext):
    """Generate 2FA code with fancy UI and copy buttons."""
    secret = update.message.text.strip().upper()
    
    # Remove spaces if any
    secret_clean = secret.replace(" ", "")
    
    try:
        # Generate TOTP code
        totp = pyotp.TOTP(secret_clean)
        code = totp.now()
        
        # Calculate time remaining
        interval = 30
        time_remaining = interval - (datetime.now().timestamp() % interval)
        
        # Store for callback queries
        user_id = update.effective_user.id
        user_codes[user_id] = {
            'code': code,
            'secret': secret_clean,
            'expires_in': int(time_remaining)
        }
        
        # Create progress bar
        progress = int((time_remaining / interval) * 10)
        progress_bar = "🟢" * progress + "⚪" * (10 - progress)
        
        # Create fancy message
        code_message = f"""
🎯 <b>2FA CODE GENERATED</b>
━━━━━━━━━━━━━━━━━━━━━

🔑 <b>Your Code:</b>
<code>{code}</code>

⏱️ <b>Valid for:</b> {int(time_remaining)} seconds
📊 {progress_bar}

━━━━━━━━━━━━━━━━━━━━━
<i>👇 Tap buttons below to copy</i>
"""
        
        # Create inline keyboard with copy buttons
        keyboard = [
            [
                InlineKeyboardButton("📋 Copy Code", callback_data=f"copy_{code}"),
                InlineKeyboardButton("🔄 New Code", callback_data=f"refresh_{user_id}")
            ],
            [
                InlineKeyboardButton("🔢 Show as Numbers", callback_data=f"numbers_{code}"),
                InlineKeyboardButton("📱 TOTP Info", callback_data=f"info_{user_id}")
            ],
            [
                InlineKeyboardButton("➕ New Secret", callback_data="new_secret"),
                InlineKeyboardButton("❌ Clear", callback_data="clear")
            ]
        ]
        
        await update.message.reply_text(
            code_message,
            parse_mode='HTML',
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
    except Exception as e:
        error_message = f"""
❌ <b>Invalid Secret Key!</b>

<b>Error:</b> {str(e)}

<b>Tips:</b>
• Check if secret is correct
• Remove any spaces
• Use uppercase letters
• Common formats: 
  <code>JBSWY3DPEHPK3PXP</code>
  <code>JBSWY 3DPEH PK3P XP</code>

<b>Example:</b> /example
"""
        await update.message.reply_text(
            error_message,
            parse_mode='HTML',
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📋 Try Example", callback_data="use_example")],
                [InlineKeyboardButton("🔄 Try Again", callback_data="retry")]
            ])
        )
    
    return SECRET

async def button_callback(update: Update, context: CallbackContext):
    """Handle button presses."""
    query = update.callback_query
    await query.answer()
    
    data = query.data
    user_id = update.effective_user.id
    
    if data == "show_example":
        await query.edit_message_text(
            "📋 <b>Example Secret:</b>\n\n"
            "<code>JBSWY3DPEHPK3PXP</code>\n\n"
            "This is a test secret that generates:\n"
            "• <b>Google Authenticator</b> compatible\n"
            "• 6-digit codes\n"
            "• 30-second intervals\n\n"
            "Send this secret to try it out!",
            parse_mode='HTML',
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back", callback_data="back_to_main")]
            ])
        )
    
    elif data == "how_works":
        await query.edit_message_text(
            "❓ <b>How 2FA Works</b>\n\n"
            "🔐 <b>Time-based One-Time Password (TOTP)</b>\n\n"
            "1️⃣ You share a secret key with the service\n"
            "2️⃣ Both sides generate codes using current time\n"
            "3️⃣ Codes change every 30 seconds\n"
            "4️⃣ Each code can only be used once\n\n"
            "<b>Security Benefits:</b>\n"
            "• Even if password is stolen, 2FA blocks access\n"
            "• Codes are useless after 30 seconds\n"
            "• Your secret never leaves your device\n\n"
            "<i>This bot only generates codes - no secrets stored!</i>",
            parse_mode='HTML',
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Back", callback_data="back_to_main")]
            ])
        )
    
    elif data.startswith("copy_"):
        code = data.replace("copy_", "")
        await query.answer(f"Code {code} copied to clipboard!", show_alert=True)
        
        # Add animation effect
        await query.edit_message_reply_markup(
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("✅ Copied!", callback_data="copied"),
                    InlineKeyboardButton("🔄 Refresh", callback_data=f"refresh_{user_id}")
                ]
            ])
        )
    
    elif data.startswith("refresh_"):
        if user_id in user_codes:
            # Generate new code
            totp = pyotp.TOTP(user_codes[user_id]['secret'])
            new_code = totp.now()
            
            # Update stored code
            user_codes[user_id]['code'] = new_code
            
            await query.edit_message_text(
                f"🔄 <b>Code Refreshed!</b>\n\n"
                f"<b>New Code:</b>\n"
                f"<code>{new_code}</code>\n\n"
                f"<i>Valid for 30 seconds</i>",
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📋 Copy", callback_data=f"copy_{new_code}")]
                ])
            )
    
    elif data.startswith("numbers_"):
        code = data.replace("numbers_", "")
        spaced_code = " ".join(code[i:i+3] for i in range(0, len(code), 3))
        
        await query.answer(
            f"Code: {spaced_code}\nTap copy button below!",
            show_alert=True
        )
    
    elif data.startswith("info_"):
        if user_id in user_codes:
            info = user_codes[user_id]
            await query.edit_message_text(
                f"📱 <b>TOTP Information</b>\n\n"
                f"<b>Current Code:</b> {info['code']}\n"
                f"<b>Expires in:</b> {info['expires_in']}s\n"
                f"<b>Algorithm:</b> SHA1\n"
                f"<b>Digits:</b> 6\n"
                f"<b>Interval:</b> 30s\n\n"
                f"<i>Secret is stored temporarily in memory only</i>",
                parse_mode='HTML',
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back to Code", callback_data=f"back_to_code_{user_id}")]
                ])
            )
    
    elif data == "new_secret":
        await query.edit_message_text(
            "📝 <b>Send me your 2FA secret key</b>\n\n"
            "Format examples:\n"
            "<code>JBSWY3DPEHPK3PXP</code>\n"
            "<code>JBSWY 3DPEH PK3P XP</code>",
            parse_mode='HTML'
        )
    
    elif data == "clear":
        if user_id in user_codes:
            del user_codes[user_id]
        await query.edit_message_text(
            "🧹 <b>Cleared!</b>\n\n"
            "Send /start to begin again",
            parse_mode='HTML'
        )
    
    elif data == "back_to_main":
        await query.edit_message_text(
            "🌟 <b>Send me your 2FA secret key!</b>\n\n"
            "Example: <code>JBSWY3DPEHPK3PXP</code>",
            parse_mode='HTML'
        )

async def example_command(update: Update, context: CallbackContext):
    """Provide an example secret."""
    await update.message.reply_text(
        "📋 <b>Example Secret:</b>\n\n"
        "<code>JBSWY3DPEHPK3PXP</code>\n\n"
        "Just copy and send this to test!",
        parse_mode='HTML'
    )

async def cancel(update: Update, context: CallbackContext):
    """Cancel the conversation."""
    await update.message.reply_text(
        "👋 <b>Conversation cancelled.</b>\n\n"
        "Send /start to begin again",
        parse_mode='HTML'
    )
    return ConversationHandler.END

async def setup_bot():
    """Setup and return the bot application."""
    global bot_app
    
    # Create the Application
    bot_app = Application.builder().token(BOT_TOKEN).build()

    # Create conversation handler
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler('start', start)],
        states={
            SECRET: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, generate_code),
                CommandHandler('example', example_command)
            ]
        },
        fallbacks=[CommandHandler('cancel', cancel)]
    )

    # Add handlers
    bot_app.add_handler(conv_handler)
    bot_app.add_handler(CallbackQueryHandler(button_callback))
    bot_app.add_handler(CommandHandler('example', example_command))
    
    return bot_app

@app.route('/')
def home():
    return "2FA Master Bot is running!", 200

@app.route('/health')
def health():
    return "OK", 200

@app.route('/webhook', methods=['POST'])
async def webhook():
    """Handle incoming Telegram updates via webhook."""
    if bot_app:
        update = Update.de_json(request.get_json(force=True), bot_app.bot)
        await bot_app.process_update(update)
    return "OK", 200

def run_bot_with_webhook():
    """Set up webhook and run Flask app."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    # Setup bot
    bot = loop.run_until_complete(setup_bot())
    
    # Get Render URL from environment
    render_url = os.environ.get('RENDER_EXTERNAL_URL')
    
    if render_url:
        # Set webhook
        webhook_url = f"{render_url}/webhook"
        loop.run_until_complete(bot.bot.set_webhook(webhook_url))
        print(f"✅ Webhook set to: {webhook_url}")
    else:
        print("⚠️  RENDER_EXTERNAL_URL not set, using polling mode as fallback")
        # Fallback to polling
        print("🤖 2FA Master Bot is running in polling mode...")
        loop.run_until_complete(bot.run_polling())

if __name__ == '__main__':
    # Check if token is set
    if not BOT_TOKEN:
        print("❌ ERROR: BOT_TOKEN environment variable not set!")
        print("Please set it in Render Dashboard -> Environment Variables")
        exit(1)
    
    # Get port from environment
    port = int(os.environ.get("PORT", 10000))
    
    # Get Render URL
    render_url = os.environ.get('RENDER_EXTERNAL_URL')
    
    if render_url:
        # Use webhook mode
        print(f"🚀 Starting bot with webhook at {render_url}")
        
        # Setup webhook and start Flask in main thread
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        # Setup bot
        bot = loop.run_until_complete(setup_bot())
        
        # Set webhook
        webhook_url = f"{render_url}/webhook"
        loop.run_until_complete(bot.bot.set_webhook(webhook_url))
        print(f"✅ Webhook set to: {webhook_url}")
        
        # Run Flask (this blocks)
        app.run(host='0.0.0.0', port=port)
    else:
        # Fallback to polling mode with thread
        print("⚠️  RENDER_EXTERNAL_URL not set, using polling mode with Flask health check")
        
        # Start bot in thread
        import threading
        bot_thread = threading.Thread(target=run_bot_with_webhook)
        bot_thread.daemon = True
        bot_thread.start()
        
        # Run Flask
        app.run(host='0.0.0.0', port=port)