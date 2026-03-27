#!/bin/bash
# BUG-1 fix: PostToolUse hook that checks for unresponded Telegram messages.
# Writes pending messages to ~/AI/state/telegram_pending.json so Genesis Chat
# can scan them after every tool call.
# Called by Claude Code's PostToolUse hook after Write/Edit/Bash operations.

PENDING_FILE="$HOME/AI/state/telegram_pending.json"

# Quick check — if Genesis OS is running, query it
response=$(curl -s --max-time 2 "http://localhost:8200/api/telegram/unresponded" 2>/dev/null)
if [ $? -eq 0 ] && [ -n "$response" ]; then
    count=$(echo "$response" | python3 -c "import sys,json; print(json.load(sys.stdin).get('count',0))" 2>/dev/null)
    if [ "$count" != "0" ] && [ -n "$count" ]; then
        echo "$response" | python3 -c "
import sys, json
data = json.load(sys.stdin)
pending = data.get('pending', [])
with open('$PENDING_FILE', 'w') as f:
    json.dump(pending, f, indent=2)
" 2>/dev/null
    fi
fi
