from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()


@router.websocket("/ws")
async def dashboard_events(ws: WebSocket) -> None:
    hub = ws.app.state.hub
    await hub.connect(ws)
    try:
        while True:
            await ws.receive_text()  # we only push; reading just detects the disconnect
    except WebSocketDisconnect:
        hub.disconnect(ws)
