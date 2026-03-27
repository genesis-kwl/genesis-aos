#!/bin/bash
# Genesis Personal Agent Session Launcher
# Starts a Claude session with a separate Telegram bot for personal assistant.
# Completely separate from Genesis build/chat sessions.

SESSION_NAME="genesis-personal"
WORKING_DIR="/Users/genesis/AI/personal"
LOG_FILE="/Users/genesis/AI/logs/personal.log"

export PATH="/Users/genesis/.local/bin:/Users/genesis/.bun/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
export HOME="/Users/genesis"
# Point telegram plugin to the personal bot channel config
export TELEGRAM_STATE_DIR="/Users/genesis/.claude/channels/telegram-personal"

# If tmux session already exists and is healthy, do nothing
if tmux has-session -t "$SESSION_NAME" 2>/dev/null; then
    echo "[$(date)] Session '$SESSION_NAME' already running, skipping." >> "$LOG_FILE"
    exit 0
fi

mkdir -p "$(dirname "$LOG_FILE")"
echo "[$(date)] Starting Personal Agent session..." >> "$LOG_FILE"

# Start new tmux session and launch Claude with Telegram channel
tmux new-session -d -s "$SESSION_NAME" -c "$WORKING_DIR"
tmux send-keys -t "$SESSION_NAME" "export TELEGRAM_STATE_DIR=/Users/genesis/.claude/channels/telegram-personal" Enter
tmux send-keys -t "$SESSION_NAME" "claude --model opus --dangerously-skip-permissions --channels plugin:telegram@claude-plugins-official --name genesis-personal" Enter

echo "[$(date)] Personal Agent session launched in tmux '$SESSION_NAME'" >> "$LOG_FILE"
