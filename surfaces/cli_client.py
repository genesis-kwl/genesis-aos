#!/usr/bin/env python3
"""
cli_client.py — Genesis AOS CLI Surface Client
Desktop CLI that auto-connects to surfaces_bridge.py (WebSocket on 8201).
Falls back to direct HTTP /intelligence/chat if bridge unavailable.

Usage:
    python3 cli_client.py              # interactive mode
    python3 cli_client.py "message"    # one-shot mode
    python3 cli_client.py --status     # show bridge status
"""

import asyncio
import json
import sys
import time
import os
import readline
import http.client
import socket
import signal
from pathlib import Path
from datetime import datetime, timezone

try:
    import websockets
    from websockets.exceptions import (
        ConnectionClosedOK,
        ConnectionClosedError,
        InvalidURI,
        WebSocketException,
    )
    HAS_WEBSOCKETS = True
except ImportError:
    HAS_WEBSOCKETS = False

# ── Config ────────────────────────────────────────────────────────────────────
BRIDGE_HOST = "127.0.0.1"
BRIDGE_PORT = 8201
INTELLIGENCE_HOST = "127.0.0.1"
INTELLIGENCE_PORT = 8200
INTELLIGENCE_PATH = "/intelligence/chat"
HISTORY_FILE = Path("~/.genesis_cli_history").expanduser()
SESSION_ID = f"cli-{int(time.time())}"

# ── ANSI colors ───────────────────────────────────────────────────────────────
RESET   = "\033[0m"
BOLD    = "\033[1m"
DIM     = "\033[2m"
YELLOW  = "\033[33m"
CYAN    = "\033[36m"
GREEN   = "\033[32m"
RED     = "\033[31m"
BLUE    = "\033[34m"
GRAY    = "\033[90m"


def c(color: str, text: str) -> str:
    return f"{color}{text}{RESET}"


# ── Bridge probe ──────────────────────────────────────────────────────────────
def bridge_available() -> bool:
    """Check if bridge WebSocket port is open."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(1.0)
        result = sock.connect_ex((BRIDGE_HOST, BRIDGE_PORT))
        sock.close()
        return result == 0
    except Exception:
        return False


def intelligence_available() -> bool:
    """Check if Genesis Intelligence HTTP API is reachable."""
    try:
        conn = http.client.HTTPConnection(INTELLIGENCE_HOST, INTELLIGENCE_PORT, timeout=2)
        conn.request("GET", "/api/context")
        resp = conn.getresponse()
        conn.close()
        return resp.status == 200
    except Exception:
        return False


# ── HTTP fallback ─────────────────────────────────────────────────────────────
def http_chat(message: str, session_id: str) -> dict:
    """Direct HTTP call to Genesis Intelligence — fallback when bridge unavailable."""
    payload = json.dumps({
        "message": message,
        "chat_id": session_id,
        "user": "founder",
        "message_id": f"cli-{int(time.time() * 1000)}",
    }).encode("utf-8")
    try:
        conn = http.client.HTTPConnection(INTELLIGENCE_HOST, INTELLIGENCE_PORT, timeout=30)
        conn.request(
            "POST",
            INTELLIGENCE_PATH,
            body=payload,
            headers={
                "Content-Type": "application/json",
                "Content-Length": str(len(payload)),
            },
        )
        resp = conn.getresponse()
        body = resp.read().decode("utf-8")
        conn.close()
        if resp.status == 200:
            data = json.loads(body)
            return {"ok": True, "reply": data.get("reply", ""), "model": data.get("model", "?")}
        else:
            return {"ok": False, "error": f"HTTP {resp.status}: {body[:100]}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ── Readline setup ────────────────────────────────────────────────────────────
def setup_readline():
    try:
        if HISTORY_FILE.exists():
            readline.read_history_file(str(HISTORY_FILE))
        readline.set_history_length(500)
        readline.parse_and_bind("tab: complete")
    except Exception:
        pass


def save_readline():
    try:
        readline.write_history_file(str(HISTORY_FILE))
    except Exception:
        pass


# ── Display helpers ───────────────────────────────────────────────────────────
def print_header(mode: str, session_id: str):
    print()
    print(c(BOLD + CYAN, "╔══════════════════════════════════╗"))
    print(c(BOLD + CYAN, "║   Genesis AOS — CLI Surface      ║"))
    print(c(BOLD + CYAN, "╚══════════════════════════════════╝"))
    print(f"  {c(GRAY, 'Mode:')}    {c(GREEN, mode)}")
    print(f"  {c(GRAY, 'Session:')} {c(DIM, session_id)}")
    print(f"  {c(GRAY, 'Time:')}    {c(DIM, datetime.now().strftime('%Y-%m-%d %H:%M'))}")
    print(c(GRAY, "  Type 'q' or 'quit' to exit · 'status' for bridge info"))
    print()


def print_genesis_reply(reply: str, model: str, mode: str):
    print()
    print(c(BOLD + CYAN, "Genesis:"), end=" ")
    print(reply)
    print(c(GRAY, f"  ↳ {model} via {mode}"))
    print()


def print_status(session_id: str, mode: str, bridge_up: bool):
    print()
    print(c(BOLD, "─── Status ───────────────────────────"))
    print(f"  Session:    {session_id}")
    print(f"  Mode:       {c(GREEN if bridge_up else YELLOW, mode)}")
    print(f"  Bridge:     {c(GREEN, 'online') if bridge_up else c(YELLOW, 'offline (HTTP fallback)')}")
    print(f"  Intel:      {c(GRAY, f'{INTELLIGENCE_HOST}:{INTELLIGENCE_PORT}')}")
    print()


# ── WebSocket session ─────────────────────────────────────────────────────────
async def ws_session(messages: list) -> list:
    """
    Connect to bridge, send messages, collect replies.
    Returns list of {message, reply, model} dicts.
    """
    uri = f"ws://{BRIDGE_HOST}:{BRIDGE_PORT}"
    results = []

    async with websockets.connect(uri, open_timeout=5) as ws:
        # Register surface
        await ws.send(json.dumps({
            "type": "register",
            "surface": "cli",
            "session_id": SESSION_ID,
        }))
        reg_raw = await asyncio.wait_for(ws.recv(), timeout=5)
        reg = json.loads(reg_raw)
        if reg.get("type") != "registered":
            raise RuntimeError(f"Bridge registration failed: {reg}")

        for msg in messages:
            await ws.send(json.dumps({
                "type": "chat",
                "surface": "cli",
                "session_id": SESSION_ID,
                "message": msg,
                "user": "founder",
            }))

            # Wait for ACK then reply
            reply_text = ""
            model = "unknown"
            while True:
                raw = await asyncio.wait_for(ws.recv(), timeout=30)
                data = json.loads(raw)
                if data.get("type") == "ack":
                    continue
                elif data.get("type") == "reply":
                    reply_text = data.get("reply", "")
                    model = data.get("model", "unknown")
                    break
                elif data.get("type") == "error":
                    reply_text = f"[error] {data.get('message', 'unknown error')}"
                    break
            results.append({"message": msg, "reply": reply_text, "model": model})

    return results


async def ws_interactive():
    """Interactive WebSocket session — handles input loop."""
    uri = f"ws://{BRIDGE_HOST}:{BRIDGE_PORT}"

    async with websockets.connect(uri, open_timeout=5) as ws:
        # Register
        await ws.send(json.dumps({
            "type": "register",
            "surface": "cli",
            "session_id": SESSION_ID,
        }))
        reg_raw = await asyncio.wait_for(ws.recv(), timeout=5)
        reg = json.loads(reg_raw)
        if reg.get("type") != "registered":
            raise RuntimeError(f"Bridge registration failed: {reg}")

        print_header("WebSocket Bridge", SESSION_ID)

        while True:
            try:
                # Use readline-enabled input
                user_input = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: input(c(BOLD + YELLOW, "You: ")),
                )
            except (EOFError, KeyboardInterrupt):
                print()
                break

            user_input = user_input.strip()
            if not user_input:
                continue
            if user_input.lower() in ("q", "quit", "exit"):
                break
            if user_input.lower() == "status":
                await ws.send(json.dumps({"type": "status"}))
                raw = await asyncio.wait_for(ws.recv(), timeout=5)
                status = json.loads(raw)
                print(json.dumps(status, indent=2))
                continue

            # Send message
            await ws.send(json.dumps({
                "type": "chat",
                "surface": "cli",
                "session_id": SESSION_ID,
                "message": user_input,
                "user": "founder",
            }))

            # Collect reply
            try:
                while True:
                    raw = await asyncio.wait_for(ws.recv(), timeout=30)
                    data = json.loads(raw)
                    if data.get("type") == "ack":
                        print(c(GRAY, "  …thinking"), end="\r", flush=True)
                        continue
                    elif data.get("type") == "reply":
                        print_genesis_reply(
                            data.get("reply", ""),
                            data.get("model", "?"),
                            "bridge",
                        )
                        break
                    elif data.get("type") == "error":
                        print(c(RED, f"[error] {data.get('message', 'unknown')}"))
                        break
            except asyncio.TimeoutError:
                print(c(RED, "\n[timeout] No reply received in 30s"))


# ── HTTP interactive session ──────────────────────────────────────────────────
def http_interactive():
    """Interactive HTTP session — fallback when bridge offline."""
    print_header("HTTP Direct (bridge offline)", SESSION_ID)

    while True:
        try:
            user_input = input(c(BOLD + YELLOW, "You: ")).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not user_input:
            continue
        if user_input.lower() in ("q", "quit", "exit"):
            break
        if user_input.lower() == "status":
            print_status(SESSION_ID, "HTTP Direct", bridge_available())
            continue

        result = http_chat(user_input, SESSION_ID)
        if result["ok"]:
            print_genesis_reply(result["reply"], result.get("model", "?"), "http")
        else:
            print(c(RED, f"\n[error] {result['error']}\n"))


# ── One-shot mode ─────────────────────────────────────────────────────────────
async def one_shot(message: str) -> int:
    """Send a single message and print reply. Returns exit code."""
    # Try bridge first
    if HAS_WEBSOCKETS and bridge_available():
        try:
            results = await asyncio.wait_for(
                ws_session([message]),
                timeout=35,
            )
            if results:
                print(results[0]["reply"])
                return 0
        except Exception:
            pass

    # Fall back to HTTP
    if intelligence_available():
        result = http_chat(message, SESSION_ID)
        if result["ok"]:
            print(result["reply"])
            return 0
        else:
            print(f"[error] {result['error']}", file=sys.stderr)
            return 1

    print("[error] Genesis Intelligence not reachable", file=sys.stderr)
    return 1


# ── Status mode ──────────────────────────────────────────────────────────────
def show_status():
    bridge_up = bridge_available()
    intel_up = intelligence_available()
    print()
    print(c(BOLD, "Genesis AOS — Surface Status"))
    print("─" * 40)
    print(f"  Bridge  (ws://127.0.0.1:8201):  {c(GREEN, 'online') if bridge_up else c(YELLOW, 'offline')}")
    print(f"  Intel   (http://127.0.0.1:8200): {c(GREEN, 'online') if intel_up else c(RED, 'offline')}")
    print(f"  Session: {SESSION_ID}")
    print()
    if not bridge_up:
        print(c(GRAY, "  To start bridge: python3 ~/AI/surfaces/surfaces_bridge.py"))
        print(c(GRAY, "  CLI will use HTTP fallback automatically."))
        print()


# ── Entry point ───────────────────────────────────────────────────────────────
def main():
    setup_readline()

    # Signal handler for clean exit
    def handle_exit(sig, frame):
        save_readline()
        print(c(GRAY, "\n\nGenesis signing off.\n"))
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_exit)
    signal.signal(signal.SIGTERM, handle_exit)

    args = sys.argv[1:]

    # Status mode
    if args and args[0] in ("--status", "-s", "status"):
        show_status()
        return

    # One-shot mode: pass message as argument
    if args:
        message = " ".join(args)
        exit_code = asyncio.run(one_shot(message))
        save_readline()
        sys.exit(exit_code)

    # Interactive mode
    bridge_up = HAS_WEBSOCKETS and bridge_available()

    if bridge_up:
        try:
            asyncio.run(ws_interactive())
        except Exception as e:
            print(c(YELLOW, f"\n[bridge error] {e} — falling back to HTTP"))
            if intelligence_available():
                http_interactive()
            else:
                print(c(RED, "[error] Genesis Intelligence not reachable"))
                sys.exit(1)
    elif intelligence_available():
        http_interactive()
    else:
        print(c(RED, "\n[error] Genesis Intelligence is not running."))
        print(c(GRAY, "  Start it: cd ~/AI && python3 core/genesis_os_v2.py"))
        sys.exit(1)

    save_readline()
    print(c(GRAY, "\nGenesis signing off.\n"))


if __name__ == "__main__":
    main()
