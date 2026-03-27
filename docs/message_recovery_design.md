# Message Recovery for tmux Session Restart

**Date:** 2026-03-26
**Task:** t_20260326_019
**Status:** Design only — no build
**Related:** ~/AI/docs/message_queuing_analysis.md (covers tool-call drops, not restart drops)

---

## Problem

When the `genesis-chat` tmux session restarts (crash, timeout, manual restart), the Telegram plugin (`plugin:telegram`) dies with it. Grammy's long-poll stops. Messages sent by the Founder during downtime are received by Telegram servers but never fetched. On restart, Grammy resumes polling with a new offset — **skipping all messages from the gap**.

This is different from the tool-call queuing problem. Tool-call drops have Grammy running but Claude blocked. Restart drops have Grammy itself dead.

---

## How Telegram Bot API Works (Relevant)

- `getUpdates` returns messages since the last confirmed offset
- Grammy auto-confirms offsets after processing each batch
- **Key:** If Grammy crashes mid-batch before confirming, those messages replay on next poll
- **Problem:** If Grammy processed + confirmed an offset, then the session dies before Claude acted on it, that message is gone from the API. Grammy's ack reaction is the only trace.
- Unconfirmed messages persist on Telegram's servers for **24 hours**

---

## Detection: Who Knows Chat Is Down?

The `genesis_agent.py` loop (or a lightweight watchdog) detects downtime:

```
Every 30s:
  1. Check if tmux session "genesis-chat" exists: tmux has-session -t genesis-chat
  2. If missing → chat is down. Record downtime_start timestamp.
  3. When session reappears → record downtime_end timestamp.
  4. Fetch missed messages for the gap window.
```

**Who runs this:** `genesis_agent.py` already polls every 30s. Add a `check_chat_health()` function.

---

## Fetching Missed Messages

Since Grammy is dead during downtime, we need an independent path to Telegram:

**Approach: Direct Bot API call from the agent loop.**

Grammy holds the long-poll connection only while alive. When Grammy is dead, no consumer is polling. The agent can safely call `getUpdates` during the downtime window without 409 conflicts.

```python
# In genesis_agent.py — only called when genesis-chat is DOWN
import requests

def fetch_missed_messages(bot_token, chat_id):
    """Fetch unprocessed updates directly from Telegram Bot API."""
    resp = requests.get(
        f"https://api.telegram.org/bot{bot_token}/getUpdates",
        params={"timeout": 0, "allowed_updates": ["message"]}
    )
    updates = resp.json().get("result", [])
    # Filter to our chat, extract text messages
    messages = []
    for u in updates:
        msg = u.get("message", {})
        if str(msg.get("chat", {}).get("id")) == chat_id:
            messages.append({
                "update_id": u["update_id"],
                "message_id": msg["message_id"],
                "text": msg.get("text", ""),
                "date": msg["date"],  # Unix timestamp
                "from": msg.get("from", {}).get("first_name", "unknown")
            })
    return messages
```

**Important:** Do NOT confirm offsets (no `offset` param with +1). Let Grammy re-fetch and process them normally on restart. We're only peeking.

**Race condition guard:** Only call `getUpdates` when `tmux has-session -t genesis-chat` returns non-zero (session dead). Stop immediately when session comes back.

---

## Who Writes telegram_pending.json

**Writer:** `genesis_agent.py` (the agent loop).

When downtime is detected and messages are fetched:

```python
# ~/AI/state/telegram_pending.json
{
    "source": "restart_recovery",
    "downtime_start": "2026-03-26T04:12:00Z",
    "downtime_end": "2026-03-26T04:13:30Z",
    "messages": [
        {
            "message_id": 1234,
            "text": "Genesis, 내일 미팅 준비해줘",
            "date": 1711425150,
            "from": "Kyuwon"
        }
    ],
    "written_at": "2026-03-26T04:13:32Z",
    "consumed": false
}
```

Also POST each message to `localhost:8200/api/telegram/received` so the existing tracking endpoints stay consistent.

---

## How Chat Reads and Clears Pending on Start

Add to `~/AI/chat/CLAUDE.md` startup sequence (before greeting):

```
ON SESSION START — before anything else:
1. Read ~/AI/state/telegram_pending.json
2. If it exists and consumed == false:
   a. Read the messages array
   b. Respond to each message in order (oldest first)
   c. Set consumed = true, write back
   d. POST to localhost:8200/api/telegram/responded for each message_id
3. Then proceed with normal bootstrap (snapshots, context, etc.)
```

**Clearing:** Chat sets `consumed: true` after processing. Agent loop deletes the file after 1 hour (garbage collection). This two-phase approach prevents re-processing if Chat crashes mid-recovery.

---

## Integration with plugin:telegram

- **No plugin modification required.** The plugin is read-only (managed by Claude's plugin cache).
- Grammy will re-fetch unconfirmed messages on restart automatically. Messages we peeked at via `getUpdates` (without offset confirmation) will still be delivered to Grammy.
- **Dedup:** Chat may see the same message twice — once from `telegram_pending.json`, once from Grammy's normal delivery. Chat should check message_id against recently-processed pending messages and skip duplicates.
- Add to Chat's CLAUDE.md: `If a <channel> message matches a message_id you already responded to from telegram_pending.json, skip it silently.`

---

## Flow Diagram

```
Session crashes
    ↓
agent_loop detects tmux missing (30s poll)
    ↓
agent_loop calls getUpdates (peek only, no offset confirm)
    ↓
Writes telegram_pending.json + POSTs to 8200
    ↓
telegram_session.sh restarts genesis-chat
    ↓
Chat reads telegram_pending.json FIRST
    ↓
Responds to missed messages, marks consumed
    ↓
Grammy re-delivers same messages (normal startup)
    ↓
Chat deduplicates by message_id → skips
    ↓
Normal operation resumes
```

---

## Edge Cases

| Case | Handling |
|------|----------|
| No messages during downtime | telegram_pending.json not created. Normal startup. |
| Downtime > 24 hours | Telegram purges unconfirmed updates. Messages lost. Log warning. |
| Agent loop also down | No recovery possible. Accept the gap. |
| Multiple rapid restarts | Agent overwrites telegram_pending.json each cycle. Only latest state matters. |
| Bot token not available to agent | Read from `~/.claude/channels/telegram/.env`. Fall back to `~/AI/config/telegram_chat_settings.json`. |
