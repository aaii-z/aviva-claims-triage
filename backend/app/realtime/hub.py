import logging

from fastapi import WebSocket

log = logging.getLogger(__name__)


class ConnectionHub:
    """Keeps the open dashboard WebSockets and pushes events to all of them."""

    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._clients.discard(ws)

    async def broadcast(self, event: dict) -> None:
        # Copy first: a failed send removes the client while we loop.
        for ws in list(self._clients):
            try:
                await ws.send_json(event)
            except Exception:  # any broken socket must not stop the others
                log.info("dropping dead websocket client")
                self.disconnect(ws)
