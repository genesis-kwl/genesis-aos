#!/usr/bin/env python3
"""
surfaces_bridge.py — Genesis AOS Surfaces Bridge
WebSocket server that connects surfaces (CLI, Telegram, etc.) to Genesis Intelligence.

Port: 8201
Protocol: JSON messages over WebSocket

Message format (surface → bridge):
  {"type": "chat", "surface": "cli", "session_id": "...", "message": "...", "user": "founder"}

Message format (bridge → surface):
  {"type": "reply", "surface": "cli", "session_id": "...", "reply": "...", "model": "..."}
  {"type": "ack", "session_id": "..."}
  {"type": "error", "message": "..."}

Surface registration:
  {"type": "register", "surface": "cli", "session_id": "..."}
  → {"type": "registered", "surface": "cli", "session_id": "..."}
"""

import asyncio
import json
import logging
import sys
import time
import http.client
import urllib.parse
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime, timezone

# websockets library
try:
    import websockets
    from websockets.server import WebSocketServerProtocol
    from websockets.exceptions import ConnectionClosedOK, ConnectionClosedError
except ImportError:
    print("Error: websockets library required. Install via: pip install websockets")
    sys.exit(1)

# ── Config ──────────────────────────────────────────────────────────────────
BRIDGE_HOST = "127.0.0.1"
BRIDGE_PORT = 8201
INTELLIGENCE_HOST = "127.0.0.1"
INTELLIGENCE_PORT = 8200
INTELLIGENCE_CHAT_PATH = "/intelligence/chat"
LOG_PATH = Path("~/AI/logs/surfaces_bridge.log").expanduser()

# ── Logging ──────────────────────────────────────────────────────────────────
LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [bridge] %(levelname)s %(message)s",
    handlers=[
        logging.FileHandler(LOG_PATH),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("surfaces_bridge")


# ── Surface Registry ──────────────────────────────────────────────────────────
class SurfaceRegistry:
    """Tracks connected surfaces and their WebSocket connections."""

    def __init__(self):
        self._surfaces: Dict[str, dict] = {}  # session_id → {ws, surface, connected_at}
        self._lock = asyncio.Lock()

    async def register(self, session_id: str, surface: str, ws) -> None:
        async with self._lock:
            self._surfaces[session_id] = {
                "session_id": session_id,
                "surface": surface,
                "ws": ws,
                "connected_at": datetime.now(timezone.utc).isoformat(),
                "messages": 0,
            }
        logger.info(f"[registry] Registered surface={surface} session={session_id}")

    async def unregister(self, session_id: str) -> None:
        async with self._lock:
            entry = self._surfaces.pop(session_id, None)
        if entry:
            logger.info(f"[registry] Unregistered surface={entry['surface']} session={session_id}")

    async def get(self, session_id: str) -> Optional[dict]:
        async with self._lock:
            return self._surfaces.get(session_id)

    async def increment(self, session_id: str) -> None:
        async with self._lock:
            if session_id in self._surfaces:
                self._surfaces[session_id]["messages"] += 1

    async def list_all(self) -> list:
        async with self._lock:
            return [
                {k: v for k, v in s.items() if k != "ws"}
                for s in self._surfaces.values()
            ]


registry = SurfaceRegistry()


# ── Genesis Intelligence Client ───────────────────────────────────────────────
def call_intelligence(message: str, session_id: str, user: str = "founder") -> dict:
    """Synchronous HTTP call to Genesis Intelligence /intelligence/chat."""
    payload = json.dumps({
        "message": message,
        "chat_id": session_id,
        "user": user,
        "message_id": f"bridge-{int(time.time() * 1000)}",
    }).encode("utf-8")

    try:
        conn = http.client.HTTPConnection(INTELLIGENCE_HOST, INTELLIGENCE_PORT, timeout=30)
        conn.request(
            "POST",
            INTELLIGENCE_CHAT_PATH,
            body=payload,
            headers={"Content-Type": "application/json", "Content-Length": str(len(payload))},
        )
        resp = conn.getresponse()
        body = resp.read().decode("utf-8")
        conn.close()

        if resp.status == 200:
            data = json.loads(body)
            return {"ok": True, "reply": data.get("reply", ""), "model": data.get("model", "unknown")}
        else:
            logger.error(f"[intelligence] HTTP {resp.status}: {body[:200]}")
            return {"ok": False, "error": f"HTTP {resp.status}"}
    except Exception as e:
        logger.error(f"[intelligence] Call failed: {e}")
        return {"ok": False, "error": str(e)}


async def call_intelligence_async(message: str, session_id: str, user: str = "founder") -> dict:
    """Async wrapper around the synchronous intelligence call."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, call_intelligence, message, session_id, user)


# ── Message Handlers ──────────────────────────────────────────────────────────
async def handle_register(ws, data: dict) -> None:
    session_id = data.get("session_id", f"bridge-{int(time.time())}")
    surface = data.get("surface", "unknown")
    await registry.register(session_id, surface, ws)
    await ws.send(json.dumps({
        "type": "registered",
        "surface": surface,
        "session_id": session_id,
        "bridge_version": "1.0.0",
    }))


async def handle_chat(ws, data: dict) -> None:
    session_id = data.get("session_id", f"bridge-{int(time.time())}")
    surface = data.get("surface", "cli")
    message = data.get("message", "").strip()
    user = data.get("user", "founder")

    if not message:
        await ws.send(json.dumps({"type": "error", "message": "empty message"}))
        return

    # ACK immediately
    await ws.send(json.dumps({"type": "ack", "session_id": session_id}))

    # Route to Genesis Intelligence
    logger.info(f"[bridge] Routing message from surface={surface} session={session_id}: {message[:80]}")
    result = await call_intelligence_async(message, session_id, user)

    # Track message count
    await registry.increment(session_id)

    if result["ok"]:
        await ws.send(json.dumps({
            "type": "reply",
            "surface": surface,
            "session_id": session_id,
            "reply": result["reply"],
            "model": result.get("model", "unknown"),
        }))
    else:
        await ws.send(json.dumps({
            "type": "error",
            "session_id": session_id,
            "message": f"Intelligence call failed: {result.get('error', 'unknown')}",
        }))


async def handle_status(ws) -> None:
    surfaces = await registry.list_all()
    await ws.send(json.dumps({
        "type": "status",
        "bridge": "online",
        "port": BRIDGE_PORT,
        "surfaces": surfaces,
    }))


# ── WebSocket Handler ─────────────────────────────────────────────────────────
async def ws_handler(ws: "WebSocketServerProtocol") -> None:
    """Handle a single WebSocket connection from any surface."""
    remote = ws.remote_address
    logger.info(f"[bridge] Connected: {remote}")
    session_id = None

    try:
        async for raw_msg in ws:
            try:
                data = json.loads(raw_msg)
            except json.JSONDecodeError:
                await ws.send(json.dumps({"type": "error", "message": "invalid JSON"}))
                continue

            msg_type = data.get("type", "chat")
            session_id = data.get("session_id", session_id)

            if msg_type == "register":
                await handle_register(ws, data)
            elif msg_type == "chat":
                await handle_chat(ws, data)
            elif msg_type == "status":
                await handle_status(ws)
            elif msg_type == "ping":
                await ws.send(json.dumps({"type": "pong"}))
            else:
                await ws.send(json.dumps({"type": "error", "message": f"unknown type: {msg_type}"}))

    except (ConnectionClosedOK, ConnectionClosedError):
        pass
    except Exception as e:
        logger.error(f"[bridge] Handler error for {remote}: {e}")
    finally:
        if session_id:
            await registry.unregister(session_id)
        logger.info(f"[bridge] Disconnected: {remote}")


# ── Health HTTP endpoint (simple TCP check) ───────────────────────────────────
async def health_server():
    """Tiny HTTP health check on port 8202."""
    async def handle(reader, writer):
        await reader.read(1024)
        body = json.dumps({"status": "ok", "port": BRIDGE_PORT}).encode()
        writer.write(
            b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
            + f"Content-Length: {len(body)}\r\n\r\n".encode()
            + body
        )
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, BRIDGE_HOST, 8202)
    logger.info(f"[bridge] Health check on {BRIDGE_HOST}:8202")
    async with server:
        await server.serve_forever()


# ── Main ──────────────────────────────────────────────────────────────────────
async def main():
    logger.info(f"[bridge] Starting Genesis Surfaces Bridge on ws://{BRIDGE_HOST}:{BRIDGE_PORT}")
    logger.info(f"[bridge] Routing to Genesis Intelligence at {INTELLIGENCE_HOST}:{INTELLIGENCE_PORT}")

    async with websockets.serve(ws_handler, BRIDGE_HOST, BRIDGE_PORT):
        asyncio.ensure_future(health_server())
        logger.info(f"[bridge] Bridge ready — ws://{BRIDGE_HOST}:{BRIDGE_PORT}")
        await asyncio.Future()  # run forever


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("[bridge] Shutting down.")
