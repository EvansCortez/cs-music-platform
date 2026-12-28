"""Real-time MIDI, DAW sync, and plugin voice WebSocket bridge (Tier 3).

Relays low-latency JSON frames between browser Session Studio instances and
native JUCE/VST3 plugins or external DAW bridge clients connected to /v2/bridge.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Set

from fastapi import WebSocket

VALID_ROLES = {"studio", "plugin", "daw"}
VALID_TYPES = {"hello", "midi", "sync", "voice", "ping"}


@dataclass(eq=False)
class BridgePeer:
    websocket: WebSocket
    peer_id: str
    role: str = "studio"
    name: str = "Anonymous Peer"
    capabilities: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.peer_id,
            "role": self.role,
            "name": self.name,
            "capabilities": list(self.capabilities),
        }


class BridgeHub:
    """In-memory pub/sub hub for /v2/bridge WebSocket clients."""

    def __init__(self) -> None:
        self._peers: Dict[WebSocket, BridgePeer] = {}
        self._counter = 0

    def status(self) -> Dict[str, Any]:
        peers = [p.to_dict() for p in self._peers.values()]
        return {
            "connected": len(peers),
            "studioCount": sum(1 for p in self._peers.values() if p.role == "studio"),
            "pluginCount": sum(1 for p in self._peers.values() if p.role in ("plugin", "daw")),
            "peers": peers,
        }

    async def connect(self, websocket: WebSocket) -> BridgePeer:
        await websocket.accept()
        self._counter += 1
        peer = BridgePeer(websocket=websocket, peer_id=f"peer-{self._counter}")
        self._peers[websocket] = peer
        await self.broadcast_peers()
        return peer

    async def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self._peers:
            del self._peers[websocket]
            await self.broadcast_peers()

    async def broadcast_peers(self) -> None:
        payload = {"type": "peers", **self.status()}
        await self._send_to(list(self._peers.keys()), payload)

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
            await self.broadcast_peers()
            return

        # Relay midi, sync, and voice frames to all other connected peers.
        relayed = {**message, "from": peer.peer_id, "fromRole": peer.role}
        targets = [ws for ws in self._peers if ws is not websocket]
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
