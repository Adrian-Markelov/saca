# SACA - Simple Always On Coding Assistant

SACA is a "Simple Always On Coding Assistant" that runs locally on your machine and lets you command a powerful coding agent via Telegram.

## Features
- **Free Messaging**: Uses Telegram Bot API (totally free).
- **Session Routing**: "Project A: Fix bug" -> Switches context to Project A folder.
- **Smart Directory Switching**: Automatically detects sibling projects in your `SecondDesk` folder.
- **Venv Aware**: Automatically uses local virtual environments for each project.
- **Local Hosting**: Designed to run on your MacBook Pro (uses Long Polling, so no port forwarding needed!).

## Quick Start
1.  **Setup Environment**:
    ```bash
    cp .env.example .env
    # Edit .env with your keys
    ```
2.  **Install dependencies**:
    ```bash
    pip install -r requirements.txt
    ```
3.  **Run**:
    ```bash
    python server.py
    ```
4.  **Chat**: Send a message to your bot on Telegram!

## Detailed Setup
See [docs/SETUP.md](docs/SETUP.md) for full instructions on creating your Telegram Bot and getting your User ID.
