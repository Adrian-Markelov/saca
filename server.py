import os
import subprocess
import logging
import asyncio
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler, MessageHandler, filters
from filelock import FileLock
from dotenv import load_dotenv

# Load environment variables from .env file if present
load_dotenv()

# --- CONFIGURATION ---
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ALLOWED_USER_ID = os.getenv("ALLOWED_USER_ID")  # Find this via @userinfobot

if not TELEGRAM_BOT_TOKEN:
    raise ValueError("TELEGRAM_BOT_TOKEN is not set. Please check your .env file.")

# Working Directories
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECTS_ROOT = os.path.dirname(BASE_DIR)
SESSION_DIR = os.path.join(BASE_DIR, "sessions")
LOCK_DIR = os.path.join(BASE_DIR, "locks")
DEFAULT_VENV = os.path.join(BASE_DIR, "venv")

# Ensure folders exist
os.makedirs(SESSION_DIR, exist_ok=True)
os.makedirs(LOCK_DIR, exist_ok=True)
os.makedirs(os.path.join(BASE_DIR, "output"), exist_ok=True)

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# --- 1. THE BRAIN (Output Processor) ---
def clean_cli_output(text):
    """
    Removes common CLI banners and logs to leave just the response.
    """
    # Remove the "Project hooks disabled..." warning if present
    text = text.replace("Project hooks disabled because the folder is not trusted.", "")
    text = text.replace("Hook registry initialized with 0 hook entries", "")
    # Remove empty lines from start/end
    return text.strip()

def process_output(raw_output, task_description):
    """
    Decides whether to send raw output or summarize based on length.
    Telegram limit is 4096 chars. We aim for ~4000 to be safe.
    """
    clean_text = clean_cli_output(raw_output)
    
    # If it fits in one message, just send it!
    if len(clean_text) < 4000:
        return clean_text

    # If it's too long, use Gemini to summarize/condense it
    # We take a larger chunk now (e.g. 20k chars) to give more context to the summarizer
    # But we still have to be careful not to blow up the summarizer's input limit (though Gemini 1.5 is huge)
    prompt = (
        "You are a system admin assistant. "
        f"USER TASK: \"{task_description}\" "
        f"TERMINAL OUTPUT (Truncated to last 20k chars): {clean_text[-20000:]} "
        "INSTRUCTION: The output is too long for a text message. "
        "Summarize the KEY findings and results. "
        "If there was a code block or specific answer requested, prioritize capturing that. "
        "Keep the summary under 3500 characters."
    )

    try:
        result = subprocess.run(
            ['gemini', '--output-format', 'text', '-p', prompt],
            capture_output=True,
            text=True,
            timeout=60
        )
        if result.returncode == 0:
            return f"⚠️ **Output Too Long (Summarized)**:\n{result.stdout.strip()}"
        else:
            # Fallback: Just send the tail if summarizer fails
            return f"⚠️ **Output Too Long (Summary Failed)**:\n...{clean_text[-3000:]}"
    except Exception as e:
        return f"⚠️ **Output Error**: {str(e)}"

# --- 2. THE HANDS (Gemini CLI Executor) ---
def get_session_uuid(session_id, target_dir):
    """
    Tries to find the UUID for a given session tag in a directory.
    """
    uuid_path = os.path.join(SESSION_DIR, f"{session_id}.uuid")
    if os.path.exists(uuid_path):
        with open(uuid_path, 'r') as f:
            return f.read().strip()
    return None

def save_session_uuid(session_id, uuid):
    """
    Saves the record of which UUID belongs to which session tag.
    """
    uuid_path = os.path.join(SESSION_DIR, f"{session_id}.uuid")
    with open(uuid_path, 'w') as f:
        f.write(uuid)

def get_latest_session_uuid(target_dir):
    """
    Runs gemini --list-sessions and parses the latest UUID.
    """
    try:
        result = subprocess.run(
            ['gemini', '--list-sessions'],
            capture_output=True,
            text=True,
            cwd=target_dir
        )
        if result.returncode == 0:
            # Look for lines like "1. ... [UUID]"
            import re
            matches = re.findall(r'\[([a-f0-9\-]{36})\]', result.stdout)
            if matches:
                # Assuming the first match is the most recent based on gemini output format
                return matches[0]
    except Exception as e:
        logging.error(f"Failed to get latest session: {e}")
    return None

def run_agent_task(session_id, prompt):
    """
    Runs Gemini CLI in headless YOLO mode with session locking.
    Supports sibling projects in the parent directory.
    """
    lock_path = os.path.join(LOCK_DIR, f"{session_id}.lock")
    lock = FileLock(lock_path, timeout=60)

    # 1. Determine the working directory
    potential_project_path = os.path.join(PROJECTS_ROOT, session_id)
    if os.path.isdir(potential_project_path) and session_id != "main":
        target_dir = potential_project_path
    else:
        # For 'main' or unknown sessions, work from the parent directory
        # This gives visibility to all projects (saca, soma, etc.)
        target_dir = PROJECTS_ROOT

    # 2. Find the venv
    venv_path = None
    for venv_name in [".venv", "venv"]:
        p = os.path.join(target_dir, venv_name)
        # If target_dir is PROJECTS_ROOT, look for venv in 'saca' as a fallback default
        if target_dir == PROJECTS_ROOT:
             p = DEFAULT_VENV
        
        if os.path.isdir(p):
            venv_path = p
            break
    
    if not venv_path:
        venv_path = DEFAULT_VENV

    # 3. Handle Session Resuming
    session_uuid = get_session_uuid(session_id, target_dir)
    
    context_instruction = (
        f"You are an autonomous worker. You are working in {target_dir}. "
        f"You have access to all projects in this directory (e.g. saca, soma). "
        f"A virtual environment is available at {venv_path}. "
        "Always use 'python' or 'pip' from this venv. "
        "If asked to summarize projects, look into each subdirectory. "
        "IMPORTANT: To send a file to the user, output: SEND_FILE: ./path/to/file "
        "(do not try to print large file contents)."
    )
    
    full_prompt = f"{context_instruction} TASK: {prompt}"

    # Prepare environment with venv in PATH
    env = os.environ.copy()
    if venv_path:
        venv_bin = os.path.join(venv_path, "bin")
        env["PATH"] = venv_bin + os.pathsep + env.get("PATH", "")

    try:
        with lock:
            cmd = [
                'gemini',
                '--yolo',                  # Auto-approve commands
                '-p', full_prompt,         # Run this specific prompt
                '--output-format', 'text'  # Ensure plain text output
            ]
            
            # If we have a saved UUID, try to resume it
            if session_uuid:
                cmd.extend(['--resume', session_uuid])
            
            # Run without a timeout to allow for long-running/overnight tasks
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd=target_dir,
                env=env
            )
            
            # If resume failed because session not found, try again without resume
            if result.returncode != 0 and "Error resuming session" in result.stderr:
                logging.info(f"Session {session_uuid} not found for tag {session_id}. Starting fresh.")
                cmd = [c for c in cmd if c not in [session_uuid, '--resume']]
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    cwd=target_dir,
                    env=env
                )

            # After a successful run, capture the new/latest session ID if we don't have one
            latest_uuid = get_latest_session_uuid(target_dir)
            if latest_uuid:
                save_session_uuid(session_id, latest_uuid)

            # Combine Standard Output and Error logs
            return result.stdout + "\n" + result.stderr

    except subprocess.TimeoutExpired:
        return "❌ Error: Agent timed out (ran longer than 5 minutes)."
    except Exception as e:
        return f"❌ System Error: {str(e)}"

# --- 3. THE ROUTER (Session Manager) ---
def parse_session(text):
    """
    "Project A: Fix the bug" -> Session: project-a
    "Check the logs"         -> Session: main
    """
    if ":" in text[:15]:
        tag, content = text.split(":", 1)
        # Sanitize tag to be a valid filename
        safe_tag = "".join(c for c in tag if c.isalnum() or c in ('-','_')).lower()
        return safe_tag, content.strip()
    return "main", text

# --- 4. THE SERVER (Telegram Bot) ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if ALLOWED_USER_ID and user_id != str(ALLOWED_USER_ID):
        await context.bot.send_message(chat_id=update.effective_chat.id, text=f"⛔ Unauthorized access. Your ID is {user_id}")
        return
    await context.bot.send_message(chat_id=update.effective_chat.id, text="🚀 SACA is online! Send me a task.")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    
    # Simple Authorization check
    if ALLOWED_USER_ID and user_id != str(ALLOWED_USER_ID):
        logging.warning(f"Unauthorized access attempt from {user_id}")
        return

    incoming_msg = update.message.text
    logging.info(f"Received: {incoming_msg}")

    # 1. Parse Session
    session_id, task_prompt = parse_session(incoming_msg)

    # 2. Indicate 'typing' action so user knows something is happening
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    # 3. Execute Task (Note: subprocess.run is blocking, so we run it in a thread if high load, 
    # but for personal use, direct call is acceptable or use run_in_executor)
    loop = asyncio.get_running_loop()
    raw_logs = await loop.run_in_executor(None, run_agent_task, session_id, task_prompt)

    # 4. Process Output
    clean_msg = process_output(raw_logs, task_prompt)

    # 5. Check for File Upload Requests
    # We look for "SEND_FILE: /path/to/file" in the raw logs
    import re
    file_matches = re.findall(r'SEND_FILE:\s*(.+)', raw_logs)
    
    # 6. Reply
    await context.bot.send_message(
        chat_id=update.effective_chat.id, 
        text=f"[{session_id.upper()}]\n{clean_msg}"
    )

    # 7. Upload Files if requested
    for file_path in file_matches:
        file_path = file_path.strip()
        # Handle relative paths from the target directory
        if not os.path.isabs(file_path):
             # We need to know which dir the agent was working in to resolve relative paths
             # Re-calculating target_dir here (a bit redundant but safe)
             potential_project_path = os.path.join(PROJECTS_ROOT, session_id)
             if os.path.isdir(potential_project_path) and session_id != "main":
                 target_dir = potential_project_path
             else:
                 target_dir = PROJECTS_ROOT
             file_path = os.path.join(target_dir, file_path)
             
        if os.path.exists(file_path):
            await context.bot.send_document(chat_id=update.effective_chat.id, document=open(file_path, 'rb'))
        else:
             await context.bot.send_message(chat_id=update.effective_chat.id, text=f"⚠️ Attempted to send file but not found: {file_path}")

if __name__ == '__main__':
    application = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    
    start_handler = CommandHandler('start', start)
    message_handler = MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message)
    
    application.add_handler(start_handler)
    application.add_handler(message_handler)
    
    logging.info("SACA Bot started. Listening for messages...")
    application.run_polling()
