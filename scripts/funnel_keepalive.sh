#!/bin/bash
# Genesis Tailscale Funnel keepalive
# Ensures Funnel is always running for Telegram webhook delivery

/opt/homebrew/bin/tailscale funnel --bg 8200 2>/dev/null

# Also verify webhook is registered
sleep 3
curl -s http://localhost:8200/health > /dev/null 2>&1
