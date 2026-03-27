#!/bin/bash
# Genesis Council Launcher
# Starts 4 tmux sessions: chat, analyst, pm, build
# Each session runs: cd ~/AI/roles/{role} && claude
# Claude auto-loads ~/AI/roles/{role}/CLAUDE.md + ~/AI/CLAUDE.md (parent)
# Skips any session that already exists

ROLES=("chat" "analyst" "pm" "build")

for role in "${ROLES[@]}"; do
  if tmux has-session -t "${role}" 2>/dev/null; then
    echo "Session ${role} already exists — skipping"
  else
    tmux new-session -d -s "${role}" -c "$HOME/AI/roles/${role}"
    tmux send-keys -t "${role}" "cd ~/AI/roles/${role} && claude" Enter
    echo "Started ${role}"
  fi
done

echo ""
echo "Council sessions ready."
echo "Attach: tmux attach -t chat | analyst | pm | build"
