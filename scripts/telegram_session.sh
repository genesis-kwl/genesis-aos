#!/bin/bash
# Genesis Telegram Session Launcher
# Starts a Claude session with Telegram channel in a tmux session.
# Managed by launchd (com.genesis.telegram).

SESSION_NAME="genesis-chat"
WORKING_DIR="/Users/genesis/AI/chat"
LOG_FILE="/Users/genesis/AI/logs/telegram.log"

export PATH="/Users/genesis/.local/bin:/Users/genesis/.bun/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
export HOME="/Users/genesis"

# If tmux session already exists and is healthy, do nothing
if tmux has-session -t "$SESSION_NAME" 2>/dev/null; then
    echo "[$(date)] Session '$SESSION_NAME' already running, skipping." >> "$LOG_FILE"
    exit 0
fi

echo "[$(date)] Starting Telegram session..." >> "$LOG_FILE"

# Start new tmux session and launch Claude with Telegram channel
# No pipes — Claude needs a clean interactive TTY
tmux new-session -d -s "$SESSION_NAME" -c "$WORKING_DIR"
tmux send-keys -t "$SESSION_NAME" "claude --model opus --dangerously-skip-permissions --channels plugin:telegram@claude-plugins-official --name genesis-chat" Enter

# Auto-set effort level to high (Founder directive 2026-03-26)
sleep 5
tmux send-keys -t "$SESSION_NAME" "/effort high" Enter

echo "[$(date)] Telegram session launched in tmux '$SESSION_NAME'" >> "$LOG_FILE"
