#!/usr/bin/env python3
"""
Genesis Surfaces Bridge — Real-time Surface Hub
Port 8201 | WebSocket + HTTP | FastAPI

Routes messages between all Genesis surfaces (Telegram, CLI, Web, etc.)
and the Genesis Intelligence layer (port 8200).

Architecture:
  Surface A ──┐
  Surface B ──┤── SurfaceBridge (8201) ──── Genesis OS (8200)
  Surface C ──┘        │
                   Registry + Router

Usage:
    # Standalone
    python3 -m core.surfaces_bridge

    # As module
    from core.surfaces_bridge import bridge, registry

    # Register a surface
    bridge.register("telegram", capabilities=["text", "markdown"])

    # Route a message
    await bridge.route(SurfaceMessage(
        surface="telegram",
        role="founder",
        content="리서치해",
        session_id="tg-123"
    ))
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# ── Paths ──
ROOT = Path.home() / "AI"
STATE = ROOT / "state"
LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

# ── Logging ──
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s — %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "surfaces_bridge.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("genesis.surfaces.bridge")

# ── Module imports (graceful fallback) ──
import sys
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "core"))

try:
    from core.conversation_store import convo as conversation_store
except ImportError:
    conversation_store = None
    logger.warning("conversation_store unavailable")

try:
    from core.genesis_events import events as event_store
except ImportError:
    event_store = None
    logger.warning("genesis_events unavailable")

try:
    from core.genesis_stream import stream as unified_stream
except ImportError:
    unified_stream = None
    logger.warning("genesis_stream unavailable")


# ─────────────────────────────────────────────
# Data Models
# ─────────────────────────────────────────────

class SurfaceInfo(BaseModel):
    """Metadata about a registered surface."""
    surface_id: str
    name: str
    capabilities: list[str] = Field(default_factory=list)
    status: str = "online"           # online | offline | degraded
    session_id: Optional[str] = None
    registered_at: str = Field(default_factory=lambda: _now())
    last_seen: str = Field(default_factory=lambda: _now())
    metadata: dict = Field(default_factory=dict)


class SurfaceMessage(BaseModel):
    """A message originating from or destined for a surface."""
    message_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    surface: str                     # source surface name
    role: str                        # founder | genesis | system
    content: str
    session_id: str = ""
    target: Optional[str] = None     # None = route to Intelligence; surface name = route to surface
    meta: dict = Field(default_factory=dict)
    timestamp: str = Field(default_factory=lambda: _now())


class RouteResult(BaseModel):
    """Result of routing a message."""
    message_id: str
    routed_to: str
    status: str                      # delivered | queued | failed
    response: Optional[str] = None
    timestamp: str = Field(default_factory=lambda: _now())


class RegisterRequest(BaseModel):
    name: str
    capabilities: list[str] = Field(default_factory=list)
    session_id: Optional[str] = None
    metadata: dict = Field(default_factory=dict)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ─────────────────────────────────────────────
# Surface Registry
# ─────────────────────────────────────────────

class SurfaceRegistry:
    """
    Tracks all known surfaces: their capabilities, status, and WebSocket connections.

    Surfaces:
        telegram   — Telegram bot (text, markdown, stickers)
        cli        — Claude Code / terminal (full markdown, code)
        web        — Browser web app (HTML, full UI)
        dashboard  — Internal ops dashboard
        api        — Programmatic API consumers
    """

    def __init__(self):
        self._surfaces: dict[str, SurfaceInfo] = {}
        self._ws_connections: dict[str, list[WebSocket]] = {}  # surface_name → sockets
        self._lock = asyncio.Lock()

        # Seed known surfaces with their default capabilities
        self._known_caps: dict[str, list[str]] = {
            "telegram": ["text", "markdown", "emoji", "inline_keyboard"],
            "cli": ["text", "markdown", "code", "ansi"],
            "web": ["text", "html", "markdown", "code", "rich"],
            "dashboard": ["text", "html", "json", "charts"],
            "api": ["json"],
        }

    async def register(
        self,
        name: str,
        capabilities: list[str] | None = None,
        session_id: str | None = None,
        metadata: dict | None = None,
    ) -> SurfaceInfo:
        async with self._lock:
            caps = capabilities or self._known_caps.get(name, ["text"])
            info = SurfaceInfo(
                surface_id=str(uuid.uuid4())[:12],
                name=name,
                capabilities=caps,
                status="online",
                session_id=session_id,
                metadata=metadata or {},
            )
            self._surfaces[name] = info
            if name not in self._ws_connections:
                self._ws_connections[name] = []
            logger.info(f"Surface registered: {name} (caps={caps})")
            return info

    async def unregister(self, name: str) -> bool:
        async with self._lock:
            if name in self._surfaces:
                self._surfaces[name].status = "offline"
                logger.info(f"Surface unregistered: {name}")
                return True
            return False

    async def heartbeat(self, name: str) -> bool:
        async with self._lock:
            if name in self._surfaces:
                self._surfaces[name].last_seen = _now()
                self._surfaces[name].status = "online"
                return True
            return False

    def get(self, name: str) -> Optional[SurfaceInfo]:
        return self._surfaces.get(name)

    def list_all(self) -> list[SurfaceInfo]:
        return list(self._surfaces.values())

    def online_surfaces(self) -> list[str]:
        return [k for k, v in self._surfaces.items() if v.status == "online"]

    async def add_ws(self, surface_name: str, ws: WebSocket):
        async with self._lock:
            if surface_name not in self._ws_connections:
                self._ws_connections[surface_name] = []
            self._ws_connections[surface_name].append(ws)
            # Auto-register if not known
            if surface_name not in self._surfaces:
                await self.register(surface_name)
            else:
                self._surfaces[surface_name].status = "online"
                self._surfaces[surface_name].last_seen = _now()

    async def remove_ws(self, surface_name: str, ws: WebSocket):
        async with self._lock:
            if surface_name in self._ws_connections:
                try:
                    self._ws_connections[surface_name].remove(ws)
                except ValueError:
                    pass
                if not self._ws_connections[surface_name]:
                    if surface_name in self._surfaces:
                        self._surfaces[surface_name].status = "offline"

    async def broadcast_to(self, surface_name: str, payload: dict) -> int:
        """Send payload to all WebSocket connections for a surface. Returns delivery count."""
        connections = self._ws_connections.get(surface_name, [])
        delivered = 0
        dead = []
        for ws in connections:
            try:
                await ws.send_json(payload)
                delivered += 1
            except Exception:
                dead.append(ws)
        # Clean up dead sockets
        for ws in dead:
            await self.remove_ws(surface_name, ws)
        return delivered

    async def broadcast_all(self, payload: dict) -> dict[str, int]:
        """Broadcast to every online surface. Returns {surface: delivery_count}."""
        results = {}
        for name in list(self._ws_connections.keys()):
            results[name] = await self.broadcast_to(name, payload)
        return results


# ─────────────────────────────────────────────
# Message Router
# ─────────────────────────────────────────────

class MessageRouter:
    """
    Routes messages between surfaces and Genesis Intelligence (port 8200).

    Routing rules:
        message.target == None      → forward to Genesis Intelligence (/api/conversation)
        message.target == surface   → deliver to that surface via WebSocket
        message.target == "all"     → broadcast to all online surfaces
        message.role == "system"    → log only, no forwarding
    """

    GENESIS_BASE = "http://127.0.0.1:8200"

    def __init__(self, registry: SurfaceRegistry):
        self.registry = registry
        self._pending: asyncio.Queue = asyncio.Queue(maxsize=500)

    async def route(self, msg: SurfaceMessage) -> RouteResult:
        """Route a message. Returns immediately with RouteResult."""

        # System messages: log only
        if msg.role == "system":
            self._log_event(msg)
            return RouteResult(
                message_id=msg.message_id,
                routed_to="log",
                status="delivered",
            )

        # Update heartbeat for source surface
        await self.registry.heartbeat(msg.surface)

        # Determine destination
        if msg.target is None:
            # Route to Genesis Intelligence
            return await self._to_intelligence(msg)
        elif msg.target == "all":
            # Broadcast to every online surface
            counts = await self.registry.broadcast_all({
                "type": "message",
                "from": msg.surface,
                "role": msg.role,
                "content": msg.content,
                "session_id": msg.session_id,
                "timestamp": msg.timestamp,
            })
            total = sum(counts.values())
            return RouteResult(
                message_id=msg.message_id,
                routed_to="all",
                status="delivered" if total > 0 else "queued",
                response=f"Delivered to {total} connections across {len(counts)} surfaces",
            )
        else:
            # Route to specific surface
            return await self._to_surface(msg, msg.target)

    async def _to_intelligence(self, msg: SurfaceMessage) -> RouteResult:
        """Forward message to Genesis OS intelligence layer via HTTP."""
        import urllib.request

        payload = json.dumps({
            "surface": msg.surface,
            "session_id": msg.session_id or f"{msg.surface}-{msg.message_id}",
            "role": msg.role,
            "content": msg.content,
        }).encode()

        try:
            req = urllib.request.Request(
                f"{self.GENESIS_BASE}/api/conversation",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                body = json.loads(resp.read().decode())
                response_text = body.get("response") or body.get("message", "")
                self._log_event(msg, routed_to="intelligence")
                return RouteResult(
                    message_id=msg.message_id,
                    routed_to="intelligence",
                    status="delivered",
                    response=response_text,
                )
        except Exception as exc:
            logger.warning(f"Intelligence routing failed for {msg.message_id}: {exc}")
            # Store in pending queue for retry
            await self._pending.put(msg)
            self._log_event(msg, routed_to="pending", status="queued")
            return RouteResult(
                message_id=msg.message_id,
                routed_to="intelligence",
                status="queued",
                response=str(exc),
            )

    async def _to_surface(self, msg: SurfaceMessage, target: str) -> RouteResult:
        """Deliver message to a specific surface via WebSocket."""
        delivered = await self.registry.broadcast_to(target, {
            "type": "message",
            "from": msg.surface,
            "role": msg.role,
            "content": msg.content,
            "session_id": msg.session_id,
            "timestamp": msg.timestamp,
        })
        status = "delivered" if delivered > 0 else "queued"
        self._log_event(msg, routed_to=target, status=status)
        return RouteResult(
            message_id=msg.message_id,
            routed_to=target,
            status=status,
            response=f"Delivered to {delivered} connection(s)" if delivered else "No active connections — queued",
        )

    def _log_event(self, msg: SurfaceMessage, routed_to: str = "log", status: str = "delivered"):
        """Write to event store and stream."""
        if event_store:
            try:
                event_store.emit(
                    "conversation.message",
                    source=msg.surface,
                    actor=msg.role,
                    payload={
                        "message_id": msg.message_id,
                        "content_preview": msg.content[:100],
                        "routed_to": routed_to,
                        "status": status,
                    },
                )
            except Exception as e:
                logger.debug(f"Event emit failed: {e}")

        if unified_stream:
            try:
                unified_stream.write(
                    source=msg.surface,
                    action="message",
                    summary=f"{msg.role}: {msg.content[:80]}",
                    meta={"routed_to": routed_to, "status": status},
                )
            except Exception as e:
                logger.debug(f"Stream write failed: {e}")

        if conversation_store:
            try:
                conversation_store.append(
                    surface=msg.surface,
                    session_id=msg.session_id or f"{msg.surface}-{msg.message_id}",
                    role=msg.role,
                    content=msg.content,
                    meta={"routed_to": routed_to},
                )
            except Exception as e:
                logger.debug(f"Conversation store write failed: {e}")


# ─────────────────────────────────────────────
# Bridge (top-level facade)
# ─────────────────────────────────────────────

class SurfacesBridge:
    """
    Top-level facade that composes registry + router.
    Import this from other modules.
    """

    def __init__(self):
        self.registry = SurfaceRegistry()
        self.router = MessageRouter(self.registry)

    async def register(
        self,
        name: str,
        capabilities: list[str] | None = None,
        session_id: str | None = None,
        metadata: dict | None = None,
    ) -> SurfaceInfo:
        return await self.registry.register(name, capabilities, session_id, metadata)

    async def route(self, msg: SurfaceMessage) -> RouteResult:
        return await self.router.route(msg)

    def surfaces(self) -> list[SurfaceInfo]:
        return self.registry.list_all()


# Module-level singletons
bridge = SurfacesBridge()
registry = bridge.registry
router = bridge.router


# ─────────────────────────────────────────────
# FastAPI Application
# ─────────────────────────────────────────────

app = FastAPI(
    title="Genesis Surfaces Bridge",
    description="WebSocket hub and message router for all Genesis surfaces",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── REST: Health ──────────────────────────────

@app.get("/health")
async def health():
    online = registry.online_surfaces()
    return {
        "status": "alive",
        "port": 8201,
        "surfaces_online": len(online),
        "surfaces": online,
        "timestamp": _now(),
    }


# ── REST: Surface Registry ────────────────────

@app.get("/surfaces")
async def list_surfaces():
    """List all registered surfaces."""
    return {"surfaces": [s.model_dump() for s in registry.list_all()]}


@app.post("/surfaces/register")
async def register_surface(req: RegisterRequest):
    """Register a surface (HTTP fallback when WebSocket is unavailable)."""
    info = await registry.register(
        name=req.name,
        capabilities=req.capabilities,
        session_id=req.session_id,
        metadata=req.metadata,
    )
    return {"status": "registered", "surface": info.model_dump()}


@app.delete("/surfaces/{name}")
async def unregister_surface(name: str):
    """Mark a surface as offline."""
    ok = await registry.unregister(name)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Surface '{name}' not found")
    return {"status": "unregistered", "surface": name}


@app.post("/surfaces/{name}/heartbeat")
async def surface_heartbeat(name: str):
    """Update last-seen timestamp for a surface."""
    ok = await registry.heartbeat(name)
    return {"status": "ok" if ok else "not_found", "surface": name, "timestamp": _now()}


# ── REST: Message Routing ─────────────────────

@app.post("/route")
async def route_message(msg: SurfaceMessage):
    """Route a message through the bridge."""
    result = await bridge.route(msg)
    return result.model_dump()


@app.post("/broadcast")
async def broadcast_message(content: str = Query(..., description="Message content"),
                             role: str = Query("system", description="Message role")):
    """Broadcast a message to all online surfaces."""
    msg = SurfaceMessage(
        surface="bridge",
        role=role,
        content=content,
        target="all",
    )
    result = await bridge.route(msg)
    return result.model_dump()


# ── WebSocket: Real-time Surface Connection ───

@app.websocket("/ws/{surface_name}")
async def websocket_surface(websocket: WebSocket, surface_name: str):
    """
    WebSocket endpoint for surface connections.

    Protocol (JSON frames):
        Connect:    { "type": "register", "capabilities": [...], "session_id": "..." }
        Message:    { "type": "message", "role": "founder|genesis", "content": "...", "target": null|"surface" }
        Heartbeat:  { "type": "ping" }
        Server→:    { "type": "message"|"ack"|"pong"|"error", ... }
    """
    await websocket.accept()
    await registry.add_ws(surface_name, websocket)
    logger.info(f"WebSocket connected: {surface_name}")

    # Send welcome
    await websocket.send_json({
        "type": "connected",
        "surface": surface_name,
        "bridge_version": "1.0.0",
        "timestamp": _now(),
    })

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                frame = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "detail": "Invalid JSON"})
                continue

            frame_type = frame.get("type", "message")

            if frame_type == "ping":
                await registry.heartbeat(surface_name)
                await websocket.send_json({"type": "pong", "timestamp": _now()})

            elif frame_type == "register":
                info = await registry.register(
                    name=surface_name,
                    capabilities=frame.get("capabilities"),
                    session_id=frame.get("session_id"),
                    metadata=frame.get("metadata", {}),
                )
                await websocket.send_json({
                    "type": "ack",
                    "action": "registered",
                    "surface_id": info.surface_id,
                    "timestamp": _now(),
                })

            elif frame_type == "message":
                msg = SurfaceMessage(
                    surface=surface_name,
                    role=frame.get("role", "founder"),
                    content=frame.get("content", ""),
                    session_id=frame.get("session_id", ""),
                    target=frame.get("target"),
                    meta=frame.get("meta", {}),
                )
                result = await bridge.route(msg)
                await websocket.send_json({
                    "type": "ack",
                    "message_id": result.message_id,
                    "status": result.status,
                    "routed_to": result.routed_to,
                    "response": result.response,
                    "timestamp": result.timestamp,
                })

            else:
                await websocket.send_json({
                    "type": "error",
                    "detail": f"Unknown frame type: {frame_type}",
                })

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: {surface_name}")
    except Exception as exc:
        logger.warning(f"WebSocket error ({surface_name}): {exc}")
    finally:
        await registry.remove_ws(surface_name, websocket)


# ─────────────────────────────────────────────
# Standalone entry point
# ─────────────────────────────────────────────

if __name__ == "__main__":
    import sys

    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8201
    logger.info(f"Starting Genesis Surfaces Bridge on port {port}")

    # Seed known surfaces as offline placeholders
    import asyncio as _asyncio

    async def _seed():
        for name in ("telegram", "cli", "web", "dashboard"):
            await registry.register(name)
            await registry.unregister(name)  # offline until they connect

    _asyncio.run(_seed())

    uvicorn.run(
        "core.surfaces_bridge:app",
        host="127.0.0.1",
        port=port,
        log_level="info",
        reload=False,
    )
