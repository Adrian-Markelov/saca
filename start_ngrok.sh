#!/bin/bash
# Optional: This script helps expose any local web servers via ngrok if you add features like a dashboard.
# Since SACA uses Telegram Long Polling, you do NOT strictly need this for the bot itself.
# But if you want to expose a local web UI or SSH, use this.

echo "Starting ngrok..."
echo "Use 'ngrok http 5000' if you add a Flask web UI back later."
echo "Running 'ngrok http 8080' as an example (if you have something there)."

ngrok http 8080
