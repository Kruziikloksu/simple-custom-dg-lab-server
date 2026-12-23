import asyncio
import json
from contextlib import suppress
from time import monotonic, time
from uuid import uuid4

from fastapi import WebSocket, WebSocketDisconnect

import v3
from devices import AppState

MAX_BYTES = 256 * 1024


class Peer:
    def __init__(self, version, ws=None):
        self.id = str(uuid4())
        self.version = version
        self.ws = ws
        self.owner = None
        self.clients = {}
        self.state = None
        self.waves = {}
        self.idle_since = monotonic()
        self.lock = asyncio.Lock()
        self.closed = False

    async def send(self, data):
        if self.closed or self.ws is None:
            return False
        try:
            async with asyncio.timeout(3), self.lock:
                if self.closed:
                    return False
                await self.ws.send_json(data)
            return True
        except (WebSocketDisconnect, OSError, RuntimeError, TimeoutError):
            await self.close(1011, "send_failed")
            return False

    async def close(self, code, reason):
        if self.closed:
            return
        self.closed = True
        with suppress(WebSocketDisconnect, OSError, RuntimeError, TimeoutError):
            async with asyncio.timeout(2), self.lock:
                await self.ws.close(code, reason)


class Hub:
    def __init__(self, settings):
        self.settings = settings
        self.controllers = {}
        self.builtin = {}
        if settings.RUN_TEMP_CLIENT:
            for version in ("v3", "v4"):
                controller = Peer(version)
                self.controllers[controller.id] = self.builtin[version] = controller

    async def attach(self, control, app):
        app.owner = control
        control.clients[app.id] = app
        if not control.ws:
            app.state = AppState(app, app.version)
        if app.version == "v3":
            bind = v3.packet("bind", control.id, app.id, "200")
            await app.send(bind)
            await control.send(bind)
        else:
            await app.send({"type": "controller_attached", "clientId": control.id})
            await control.send({"type": "client_attached", "clientId": app.id})

    async def join(self, peer, target):
        if peer.version == "v3":
            hello = v3.packet("bind", peer.id, "", "targetId")
        else:
            hello = {"type": "hello", "clientId": peer.id}
        if target is None:
            self.controllers[peer.id] = peer
            return await peer.send(hello)
        if not await peer.send(hello):
            return False
        control = self.controllers.get(target)
        if (
            not control
            or control.closed
            or control.version != peer.version
            or (peer.version == "v3" and control.clients)
        ):
            if peer.version == "v3":
                await peer.send(v3.packet("error", peer.id, target, "4001"))
                await peer.close(4001, "invalid_target_id")
            else:
                await peer.send({"type": "error", "code": "controller_not_found"})
                await peer.close(4001, "controller_not_found")
            return False
        await self.attach(control, peer)
        return True

    async def leave(self, peer):
        peer.closed = True
        for task in peer.waves.values():
            task.cancel()
        if peer.state:
            peer.state.disconnect()
        owner = peer.owner
        if owner:
            owner.clients.pop(peer.id, None)
            owner.idle_since = monotonic()
            if owner.ws:
                if peer.version == "v3":
                    self.controllers.pop(owner.id, None)
                    await owner.send(v3.packet("break", owner.id, peer.id, "209"))
                    await owner.close(1000, "break")
                else:
                    await owner.send({"type": "client_disconnected", "clientId": peer.id})
            return
        self.controllers.pop(peer.id, None)

        async def drop(app):
            if peer.version == "v3":
                await app.send(v3.packet("break", peer.id, app.id, "209"))
                await app.close(1000, "break")
            else:
                await app.send({"type": "controller_disconnected", "clientId": peer.id})
                await app.close(4000, "controller_disconnected")

        await asyncio.gather(*(drop(app) for app in list(peer.clients.values())))

    async def handle_v4(self, peer, frame):
        if frame.get("type") == "ping":
            return await peer.send({"type": "pong", "ts": int(time() * 1000)})
        if frame.get("type") != "message" or "data" not in frame:
            return await peer.send({"type": "error", "code": "bad_request"})
        data = frame["data"]
        if peer.owner:
            if peer.state:
                peer.state.receive(data)
            else:
                await peer.owner.send({"type": "message", "clientId": peer.id, "data": data})
            return
        target = frame.get("clientId")
        if not isinstance(target, str):
            return await peer.send({"type": "error", "code": "bad_request"})
        app = peer.clients.get(target)
        if not app or not await app.send({"type": "message", "data": data}):
            await peer.send({"type": "error", "code": "client_not_found", "clientId": target})

    async def serve(self, ws: WebSocket, version, target):
        await ws.accept()
        peer = Peer(version, ws)
        heartbeat = monotonic() + self.settings.HEARTBEAT_INTERVAL
        window = monotonic()
        count = size = 0
        try:
            if not await self.join(peer, target):
                return
            while not peer.closed:
                now = monotonic()
                deadline = heartbeat
                if not peer.owner and not peer.clients:
                    deadline = min(deadline, peer.idle_since + self.settings.IDLE_TIMEOUT)
                    if now >= peer.idle_since + self.settings.IDLE_TIMEOUT:
                        self.controllers.pop(peer.id, None)
                        if version == "v4":
                            await peer.send({"type": "idle_timeout"})
                        await peer.close(4002, "idle_timeout")
                        return
                if now >= heartbeat:
                    heartbeat = now + self.settings.HEARTBEAT_INTERVAL
                    if version == "v4":
                        await peer.send({"type": "heartbeat"})
                    else:
                        other = peer.owner.id if peer.owner else next(iter(peer.clients), "")
                        await peer.send(v3.packet("heartbeat", peer.id, other, "200"))
                    continue
                try:
                    async with asyncio.timeout(deadline - now):
                        event = await ws.receive()
                except TimeoutError:
                    continue
                if event["type"] == "websocket.disconnect":
                    return
                raw = event.get("text") or event.get("bytes") or ""
                if monotonic() - window >= 1:
                    count = size = 0
                    window = monotonic()
                count += 1
                size += len(raw)
                if len(raw) > MAX_BYTES or count > 120 or size > MAX_BYTES * 8:
                    await peer.close(1009, "input_limit")
                    return
                try:
                    frame = json.loads(raw)
                    if not isinstance(frame, dict):
                        raise TypeError
                    # Reject non-finite values and unpaired surrogates before forwarding.
                    json.dumps(frame, ensure_ascii=False, allow_nan=False).encode()
                except (ValueError, TypeError, RecursionError):
                    if version == "v3":
                        await peer.send(v3.packet("error", peer.id, "", "403"))
                    else:
                        await peer.send({"type": "error", "code": "bad_request"})
                    continue
                if version == "v3":
                    await v3.handle(self, peer, frame)
                else:
                    await self.handle_v4(peer, frame)
        except (WebSocketDisconnect, OSError):
            pass
        finally:
            await self.leave(peer)
