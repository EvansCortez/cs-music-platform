"""Real-time MIDI, DAW sync, plugin voice, and Collaborative Jam Room WebSocket bridge.

Relays low-latency JSON frames between browser Session Studio instances and
native JUCE/VST3 plugins or external DAW bridge clients connected to /v2/bridge.
Supports named Jam Rooms via `?room=<room_id>` so multiple producers can sync
sessions, play notes, and share edits in real time.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Set

from fastapi import WebSocket

VALID_ROLES = {"studio", "plugin", "daw"}
VALID_TYPES = {"hello", "midi", "sync", "voice", "project", "chat", "ping"}


def _clean_room(room: str) -> str:
    cleaned = "".join(c for c in (room or "default").lower() if c.isalnum() or c in "-_")[:32]
    return cleaned or "default"


@dataclass(eq=False)
class BridgePeer:
    websocket: WebSocket
    peer_id: str
    room: str = "default"
    role: str = "studio"
    name: str = "Anonymous Peer"
    capabilities: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.peer_id,
            "room": self.room,
            "role": self.role,
            "name": self.name,
            "capabilities": list(self.capabilities),
        }


class BridgeHub:
    """In-memory room-scoped pub/sub hub for /v2/bridge WebSocket clients."""

    def __init__(self) -> None:
        self._peers: Dict[WebSocket, BridgePeer] = {}
        self._counter = 0

    def _room_peers(self, room: str) -> List[BridgePeer]:
        target = _clean_room(room)
        return [p for p in self._peers.values() if p.room == target]

    def status(self, room: str = "default") -> Dict[str, Any]:
        clean = _clean_room(room)
        peers = self._room_peers(clean)
        return {
            "room": clean,
            "connected": len(peers),
            "studioCount": sum(1 for p in peers if p.role == "studio"),
            "pluginCount": sum(1 for p in peers if p.role in ("plugin", "daw")),
            "peers": [p.to_dict() for p in peers],
        }

    async def connect(self, websocket: WebSocket, room: str = "default") -> BridgePeer:
        await websocket.accept()
        self._counter += 1
        clean = _clean_room(room)
        peer = BridgePeer(websocket=websocket, peer_id=f"peer-{self._counter}", room=clean)
        self._peers[websocket] = peer
        await self.broadcast_peers(clean)
        return peer

    async def disconnect(self, websocket: WebSocket) -> None:
        peer = self._peers.pop(websocket, None)
        if peer is not None:
            await self.broadcast_peers(peer.room)

    async def broadcast_peers(self, room: str = "default") -> None:
        clean = _clean_room(room)
        payload = {"type": "peers", **self.status(clean)}
        targets = [p.websocket for p in self._room_peers(clean)]
        await self._send_to(targets, payload)

    async def handle_message(self, websocket: WebSocket, message: Dict[str, Any]) -> None:
        peer = self._peers.get(websocket)
        if peer is None or not isinstance(message, dict):
            return

        msg_type = message.get("type")
        if msg_type not in VALID_TYPES:
            await self._safe_send(
                websocket,
                {"type": "error", "detail": f"Unsupported bridge message type: {msg_type!r}"},
            )
            return

        if msg_type == "ping":
            await self._safe_send(websocket, {"type": "pong", "ts": message.get("ts")})
            return

        if msg_type == "hello":
            role = message.get("role", "studio")
            if role in VALID_ROLES:
                peer.role = role
            name = message.get("name")
            if isinstance(name, str) and name.strip():
                peer.name = name.strip()[:64]
            caps = message.get("capabilities")
            if isinstance(caps, list):
                peer.capabilities = [str(c)[:32] for c in caps[:16]]
            await self.broadcast_peers(peer.room)
            return

        # Relay midi, sync, voice, project, and chat frames to peers in the same room.
        relayed = {
            **message,
            "room": peer.room,
            "from": peer.peer_id,
            "fromRole": peer.role,
            "fromName": peer.name,
        }
        targets = [
            p.websocket
            for p in self._room_peers(peer.room)
            if p.websocket is not websocket
        ]
        await self._send_to(targets, relayed)

    async def _send_to(self, targets: List[WebSocket], payload: Dict[str, Any]) -> None:
        dead: Set[WebSocket] = set()
        for ws in targets:
            ok = await self._safe_send(ws, payload)
            if not ok:
                dead.add(ws)
        for ws in dead:
            self._peers.pop(ws, None)

    async def _safe_send(self, websocket: WebSocket, payload: Dict[str, Any]) -> bool:
        try:
            await websocket.send_json(payload)
            return True
        except Exception:
            return False


hub = BridgeHub()
