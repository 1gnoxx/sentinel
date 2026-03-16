import os
import logging
import asyncio
import json
import re
from typing import Any
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, ContextTypes, MessageHandler, CallbackQueryHandler, filters
from groq import AsyncGroq
from memory import DatabaseManager
from skills.system_ops import TOOL_SCHEMAS
from executor import execute_tool, DANGEROUS_TOOLS

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

logger = logging.getLogger(__name__)

# Initialize memory database
db = DatabaseManager()

# Load SOUL.md system prompt
def load_system_prompt():
    prompt_path = os.path.join(os.path.dirname(__file__), "SOUL.md")
    try:
        with open(prompt_path, "r", encoding="utf-8") as file:
            return file.read().strip()
    except FileNotFoundError:
        logger.error(f"Could not find SOUL.md at {prompt_path}")
        return "You are a helpful assistant."

system_prompt_text = load_system_prompt()

# Initialize Groq client
groq_api_key = os.getenv("GROQ_API_KEY")
if not groq_api_key:
    logger.error("GROQ_API_KEY is not set in the .env file.")

client = AsyncGroq(api_key=groq_api_key)

telegram_user_id = os.getenv("TELEGRAM_USER_ID")

# Store pending dangerous tool calls awaiting user approval
# Key: user_id, Value: dict with tool call state
pending_approvals: dict[str, Any] = {}

async def send_reminder_job(context: ContextTypes.DEFAULT_TYPE):
    """Async callback for the PTB JobQueue to send a delayed reminder."""
    job = context.job
    await context.bot.send_message(chat_id=job.chat_id, text=job.data)

async def proactive_routine(context: ContextTypes.DEFAULT_TYPE):
    if not telegram_user_id:
        logger.error("TELEGRAM_USER_ID is not set in the .env file. Skipping proactive routine.")
        return

    logger.info("Running proactive routine heartbeat...")

    try:
        chat_history = db.get_chat_history(telegram_user_id, limit=10)

        proactive_addendum = (
            "\n\nYou are waking up proactively. Review our recent chat history. "
            "Generate a short, unprompted message to the user. You could offer a quick morning summary, "
            "a reminder based on past chats, or an interesting thought. Keep it brief. "
            "Do not act like I just asked you a question. "
            "Just type your response as normal text."
        )
        messages_payload = [
            {"role": "system", "content": system_prompt_text + proactive_addendum}
        ]
        messages_payload.extend(chat_history)

        max_tool_loops = 5
        for _ in range(max_tool_loops):
            chat_completion = await client.chat.completions.create(
                messages=messages_payload,
                model="llama-3.1-8b-instant",
                tools=TOOL_SCHEMAS,
                tool_choice="auto"
            )

            response_message = chat_completion.choices[0].message

            if response_message.tool_calls:
                # The LLM used a tool natively — execute it and loop
                messages_payload.append(response_message)
                for tool_call in response_message.tool_calls:
                    tool_name = tool_call.function.name
                    try:
                        tool_args = json.loads(tool_call.function.arguments)
                    except json.JSONDecodeError:
                        tool_args = {}
                        logger.error(f"Failed to parse arguments for tool {tool_name}: {tool_call.function.arguments}")

                    logger.info(f"Proactive LLM called tool: {tool_name} with args: {tool_args}")

                    if tool_name == "schedule_reminder":
                        try:
                            seconds = int(tool_args.get("seconds", 0))
                            reminder_text = tool_args.get("reminder_text", "")
                            if seconds > 0 and reminder_text and context.job_queue:
                                context.job_queue.run_once(
                                    send_reminder_job,
                                    when=seconds,
                                    chat_id=telegram_user_id,
                                    data=f"⏰ Reminder: {reminder_text}"
                                )
                                tool_result_string = f"Successfully scheduled reminder for {seconds} seconds from now."
                            else:
                                tool_result_string = "Error: Invalid arguments or job queue not available."
                        except Exception as e:
                            tool_result_string = f"Error scheduling reminder: {e}"
                    else:
                        tool_result_string = await execute_tool(tool_name, tool_args)

                    logger.info(f"Proactive Tool {tool_name} returned: {tool_result_string}")

                    messages_payload.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "name": tool_name,
                        "content": tool_result_string,
                    })
                continue  # Loop to let the LLM read the tool result

            else:
                # No tools called — the LLM is just talking
                bot_response = response_message.content
                if bot_response:
                    db.save_message(telegram_user_id, "assistant", bot_response)
                    await context.bot.send_message(chat_id=telegram_user_id, text=bot_response)
                    logger.info(f"Proactive message sent to user {telegram_user_id}.")
                break  # Exit the loop

        else:
            logger.warning(f"Hit maximum tool iterations ({max_tool_loops}) during proactive routine.")

    except Exception as e:
        logger.error(f"Error communicating with Groq API during proactive routine: {e}")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text
    user_id = str(update.message.from_user.id)
    
    logger.info(f"Received message: {user_text} from user {user_id}")

    # Save user message to database
    db.save_message(user_id, "user", user_text)

    # Trigger memory compaction asynchronously in the background
    asyncio.create_task(db.compact_history(user_id, client))

    try:
        # Retrieve last 10 messages from history
        chat_history = db.get_chat_history(user_id, limit=10)

        # Construct the initial payload
        messages_payload = [
            {"role": "system", "content": system_prompt_text}
        ]
        messages_payload.extend(chat_history)
        
        # Tool execution loop
        max_tool_loops = 5
        for _ in range(max_tool_loops):
            chat_completion = await client.chat.completions.create(
                messages=messages_payload,
                model="llama-3.1-8b-instant",
                tools=TOOL_SCHEMAS,
                tool_choice="auto"
            )
            
            response_message = chat_completion.choices[0].message
            
            if response_message.tool_calls:
                # The LLM used a tool natively — execute it and loop
                messages_payload.append(response_message)
                for tool_call in response_message.tool_calls:
                    tool_name = tool_call.function.name
                    try:
                        tool_args = json.loads(tool_call.function.arguments)
                    except json.JSONDecodeError:
                        tool_args = {}
                        logger.error(f"Failed to parse arguments for tool {tool_name}: {tool_call.function.arguments}")

                    logger.info(f"LLM called tool: {tool_name} with args: {tool_args}")
                    
                    # --- HITL CHECK: Pause for dangerous tools ---
                    if tool_name in DANGEROUS_TOOLS:
                        logger.info(f"HITL: Tool '{tool_name}' requires user approval. Pausing.")
                        pending_approvals[user_id] = {
                            "tool_name": tool_name,
                            "tool_args": tool_args,
                            "tool_call_id": tool_call.id,
                            "messages_payload": messages_payload,
                        }
                        keyboard = [
                            [
                                InlineKeyboardButton("✅ Approve", callback_data="approve"),
                                InlineKeyboardButton("❌ Deny", callback_data="deny"),
                            ]
                        ]
                        reply_markup = InlineKeyboardMarkup(keyboard)

                        # Custom message for send_email
                        if tool_name == "send_email":
                            approval_text = (
                                f"🚨 **I want to SEND an email!**\n\n"
                                f"**To:** {tool_args.get('to_email')}\n"
                                f"**Subject:** {tool_args.get('subject')}\n\n"
                                f"**Body:**\n{tool_args.get('body')}\n\n"
                                f"Do you approve?"
                            )
                        else:
                            approval_text = (
                                f"🚨 I want to execute the tool **{tool_name}** with arguments:\n"
                                f"`{json.dumps(tool_args, indent=2)}`\n\n"
                                f"Do you approve?"
                            )

                        await update.message.reply_text(
                            approval_text,
                            reply_markup=reply_markup,
                            parse_mode="Markdown",
                        )
                        return  # Stop processing; wait for callback

                    if tool_name == "schedule_reminder":
                        try:
                            seconds = int(tool_args.get("seconds", 0))
                            reminder_text = tool_args.get("reminder_text", "")
                            if seconds > 0 and reminder_text and context.job_queue:
                                context.job_queue.run_once(
                                    send_reminder_job,
                                    when=seconds,
                                    chat_id=user_id,
                                    data=f"⏰ Reminder: {reminder_text}"
                                )
                                tool_result_string = f"Successfully scheduled reminder for {seconds} seconds from now."
                            else:
                                tool_result_string = "Error: Invalid arguments or job queue not available."
                        except Exception as e:
                            tool_result_string = f"Error scheduling reminder: {e}"
                    else:
                        tool_result_string = await execute_tool(tool_name, tool_args)
                    
                    logger.info(f"Tool {tool_name} returned: {tool_result_string}")
                    
                    messages_payload.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "name": tool_name,
                        "content": tool_result_string,
                    })
                continue  # Loop to let the LLM read the tool result

            else:
                # No tools called — the LLM is just talking to the user
                bot_response = response_message.content
                if bot_response:
                    db.save_message(user_id, "assistant", bot_response)
                    await update.message.reply_text(bot_response)
                break  # Exit the loop

        else:
            # If we exit the loop, we hit the max iterations — failsafe break
            logger.warning(f"Hit maximum tool iterations ({max_tool_loops}) for user {user_id}.")
            await update.message.reply_text("I am struggling to process this request right now. Please try again in a moment.")

    except Exception as e:
        logger.error(f"Error communicating with Groq API: {e}")
        await update.message.reply_text("Sorry, I encountered an error while processing your request.")

async def handle_approval_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles Approve/Deny button presses for dangerous tool calls."""
    query = update.callback_query
    await query.answer()  # Acknowledge the button press
    
    user_id = str(query.from_user.id)
    decision = query.data  # "approve" or "deny"
    
    pending = pending_approvals.pop(user_id, None)
    if not pending:
        await query.edit_message_text("⚠️ No pending action found. It may have expired.")
        return
    
    tool_name = pending["tool_name"]
    tool_args = pending["tool_args"]
    tool_call_id = pending["tool_call_id"]
    messages_payload = pending["messages_payload"]
    
    if decision == "approve":
        logger.info(f"HITL: User {user_id} APPROVED tool '{tool_name}'.")
        await query.edit_message_text(f"✅ Approved! Executing {tool_name}...")
        tool_result_string = await execute_tool(tool_name, tool_args)
    else:
        logger.info(f"HITL: User {user_id} DENIED tool '{tool_name}'.")
        # If denied send_email, fallback to saving as draft
        if tool_name == "send_email":
            from skills.mail_ops import draft_email
            draft_result = draft_email(
                tool_args.get('to_email', ''),
                tool_args.get('subject', ''),
                tool_args.get('body', '')
            )
            logger.info(f"HITL: Denied send_email, saved as draft: {draft_result}")
            await query.edit_message_text(f"❌ Email NOT sent. Saved to Drafts instead! ✉️")
            tool_result_string = "User denied permission to send the email. It has been saved to the Drafts folder instead."
        else:
            await query.edit_message_text(f"❌ Denied. {tool_name} will not be executed.")
            tool_result_string = "User denied permission to run this tool."
    
    logger.info(f"HITL Tool {tool_name} result: {tool_result_string}")
    
    # Append the tool result and make the follow-up LLM call
    messages_payload.append({
        "role": "tool",
        "tool_call_id": tool_call_id,
        "name": tool_name,
        "content": tool_result_string,
    })
    
    try:
        chat_completion = await client.chat.completions.create(
            messages=messages_payload,
            model="llama-3.3-70b-versatile",
            tools=TOOL_SCHEMAS,
            tool_choice="auto"
        )
        
        final_response = chat_completion.choices[0].message.content
        
        if final_response:
            db.save_message(user_id, "assistant", final_response)
            await context.bot.send_message(chat_id=user_id, text=final_response)
        else:
            await context.bot.send_message(chat_id=user_id, text="Done!")
    except Exception as e:
        logger.error(f"Error during HITL follow-up LLM call: {e}")
        await context.bot.send_message(chat_id=user_id, text="Sorry, I encountered an error after processing the tool.")

def main():
    # Load token from .env
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        logger.error("TELEGRAM_BOT_TOKEN is not set in the .env file.")
        return

    # Initialize the application with longer timeouts
    application = (
        ApplicationBuilder()
        .token(token)
        .read_timeout(30)
        .write_timeout(30)
        .connect_timeout(30)
        .pool_timeout(30)
        .build()
    )
    
    # Add message handler
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Add HITL callback handler for approve/deny buttons
    application.add_handler(CallbackQueryHandler(handle_approval_callback))
    
    # Add proactive job routine
    if application.job_queue:
        application.job_queue.run_repeating(proactive_routine, interval=1800, first=10)
    else:
        logger.warning("Job queue is not initialized. Proactive routing will not run.")

    logger.info("Bot started")
    
    # Run the bot until you press Ctrl-C
    application.run_polling()

if __name__ == '__main__':
    main()
