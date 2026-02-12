# SACA Setup Guide (Telegram + Mac Local)

This guide covers setting up SACA locally on your MacBook Pro using Telegram.

## Phase 1: Create Your Telegram Bot (Free)
1.  Open Telegram and search for `@BotFather`.
2.  Send `/newbot`.
3.  Give it a name (e.g., `MyCodingAssistant`).
4.  Give it a username (must end in `bot`, e.g., `adrians_saca_bot`).
5.  **Copy the HTTP API Token**.
6.  Paste this token into your `.env` file as `TELEGRAM_BOT_TOKEN`.

## Phase 2: Get Your User ID (Security)
To prevent random people from controlling your computer:
1.  Search for `@userinfobot` on Telegram.
2.  Start it and it will reply with your `Id`.
3.  Copy this ID into your `.env` file as `ALLOWED_USER_ID`.

## Phase 3: Local Environment Setup
1.  **Install Dependencies**:
    Make sure you have a virtual environment active.
    ```bash
    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    ```

2.  **Authenticate Gemini CLI**:
    Since SACA uses the CLI directly, ensure you've run:
    ```bash
    gemini auth
    ```
    This removes the need for any manual API keys!

## Phase 4: Running It
Simply run:
```bash
python server.py
```
You should see: "SACA Bot started. Listening for messages..."

## Phase 5: Hosting & Reliability (MacBook Pro)
Since this runs on your laptop, it will stop if you close the lid or sleep.

### Overnight Performance (Mac Pro Tip)
If you want to run SACA overnight without your Mac sleeping, use the built-in `caffeinate` command. This prevents system sleep as long as SACA is running:

```bash
# Run from within the saca folder
caffeinate -i ./venv/bin/python server.py
```

### Multi-Project Mastery
SACA is now configured to see everything in your `SecondDesk` folder. 
- **Main Session**: Text the bot normally. It will start in the `SecondDesk` root.
- **Specific Project**: Prefix your text with the folder name (e.g., `Soma: fix the bugs`). SACA will jump into that folder and use its local `.venv`.
