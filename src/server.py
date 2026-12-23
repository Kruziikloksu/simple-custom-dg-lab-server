import io
import logging
import os
import secrets
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Literal
from urllib.parse import quote
from uuid import uuid4

import qrcode
from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket
from fastapi.responses import JSONResponse

import v3
import wave_library
from config import Settings, pairing_url
from devices import OUTPUT_TYPES, channel_mask, muted_mask, online, strength
from models import Command, Message, Preset, Pulse, Strength
from relay import Hub

Version = Literal["v3", "v4"]


@lru_cache(maxsize=8)
def qr_png(url):
    output = io.BytesIO()
    qrcode.make(url).save(output, format="PNG")
    return output.getvalue()


def targets(hub, protocol=None, targetId=None, slotId=None, bindingId=None):
    for version, control in hub.builtin.items():
        if protocol and protocol != version:
            continue
        for peer in control.clients.values():
            if peer.closed or (targetId is not None and peer.id != targetId):
                continue
            for slot, device in peer.state.devices.items():
                if (
                    slotId is not None
                    and slot != slotId
                    or bindingId is not None
                    and bindingId != device["bindingId"]
                ):
                    continue
                if device["type"] in OUTPUT_TYPES and online(device):
                    yield peer.state, device


def create_app(settings: Settings):
    url = settings.ws_url()
    token = os.environ.get("DGLAB_HTTP_TOKEN", "")
    legacy_url = url.rstrip("/").removesuffix("/v4") + "/v3"
    hub = Hub(settings)

    def qr(version):
        control = hub.builtin.get(version)
        if not control:
            return ""
        if version == "v4":
            return pairing_url(url, control.id)
        if settings.V3_LEGACY_QR:
            return (
                "https://www.dungeon-lab.com/app-download.php#DGLAB-SOCKET#"
                + legacy_url.removesuffix("/v3")
                + "/"
                + control.id
            )
        return "https://www.dungeon-lab.com/app-download.php#DGLAB-SOCKET#" + quote(
            legacy_url + "/" + control.id, safe=""
        )

    @asynccontextmanager
    async def lifespan(app):
        logging.getLogger(__name__).info("DG-LAB relay listening on port %s", settings.PORT)
        print(f"DG-LAB V3 + V4 | {url} | HTTP http://127.0.0.1:{settings.PORT}/docs", flush=True)
        print(f"Wave editor: http://127.0.0.1:{settings.PORT}/waves", flush=True)
        if settings.SHOW_QR and hub.builtin:
            print("V4 pairing / V3 PNG: /dungeon_lab_temp_client_qr.png?protocol=v3")
            code = qrcode.QRCode(border=3)
            code.add_data(qr("v4"))
            try:
                code.print_ascii(invert=True)
            except UnicodeError:
                print("Open /dungeon_lab_temp_client_qr.png")
        yield

    app = FastAPI(title="DG-LAB relay", version="2.0", lifespan=lifespan)
    app.state.hub = hub

    @app.middleware("http")
    async def protect(request: Request, call_next):
        host = request.client.host if request.client else ""
        local = host in ("127.0.0.1", "::1") and request.url.hostname in (
            "localhost",
            "127.0.0.1",
            "::1",
        )
        origin = request.headers.get("origin")
        if token:
            authorized = secrets.compare_digest(
                request.headers.get("Authorization", "").encode(), ("Bearer " + token).encode()
            )
        else:
            authorized = local and (not origin or origin == str(request.base_url).rstrip("/"))
        if not authorized and not (local and request.url.path == "/waves"):
            return JSONResponse({"detail": "Use loopback or configure DGLAB_HTTP_TOKEN"}, 403)
        if request.method == "PUT" and request.url.path == "/api/waves":
            length = request.headers.get("content-length", "")
            if not length.isdigit() or len(length) > 8 or int(length) > wave_library.MAX_FILE:
                return JSONResponse({"detail": "Wave library too large or missing length"}, 413)
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.websocket("/v4")
    @app.websocket("/v4/")
    async def v4_socket(ws: WebSocket):
        await hub.serve(ws, "v4", ws.query_params.get("tid", ws.query_params.get("targetId")))

    @app.websocket("/{uid}")
    @app.websocket("/")
    @app.websocket("/v3")
    @app.websocket("/v3/")
    @app.websocket("/v3/{uid}")
    async def legacy_socket(ws: WebSocket, uid: str | None = None):
        target = uid or ws.query_params.get("tid", ws.query_params.get("targetId"))
        # Keep / as the original V3 controller endpoint. Accept a V4 QR with a root URL too.
        version = (
            "v4"
            if ws.url.path == "/"
            and target in hub.controllers
            and hub.controllers[target].version == "v4"
            else "v3"
        )
        await hub.serve(ws, version, target)

    async def select(
        protocol: Version | None = None,
        targetId: str | None = None,
        slotId: str | None = None,
        bindingId: str | None = None,
    ):
        matches = list(targets(hub, protocol, targetId, slotId, bindingId))
        if len(matches) != 1:
            raise HTTPException(
                409,
                "Select exactly one online output device by protocol, targetId and slotId or bindingId",
            )
        return matches[0]

    selected = Depends(select)

    @app.get("/dungeon_lab_temp_client_info")
    async def info(protocol: Version = "v4", index: int = 0):
        control = hub.builtin.get(protocol)
        choices = list(targets(hub, protocol))
        peer_id = binding = slot = name = ""
        values = {}
        if 0 <= index < len(choices):
            state, device = choices[index]
            peer_id = state.peer.id
            binding, slot, name = device["bindingId"], device["slotId"], device["name"]
            values = strength(device)
            values.update(
                deviceType=device["type"], channelMask=channel_mask(device), mutedMask=muted_mask(device)
            )
            values.update(
                lastAction=state.last_action, lastError=state.last_error, errorSeq=state.error_seq
            )
        elif control and len(control.clients) == 1 and not choices:
            peer_id = next(iter(control.clients))
        if control and peer_id in control.clients:
            sensors = control.clients[peer_id].state.devices.values()
            for sensor in sensors:
                if sensor["type"] == "BMTR_1" and online(sensor):
                    pressure = sensor["props"].get("pressure")
                    if type(pressure) in (int, float):
                        values["sensorPressure"] = pressure
                        break
        return {
            "protocol": protocol,
            "clientId": control.id if control else "",
            "targetId": peer_id,
            "bound": bool(control and control.clients),
            "qrCode": qr(protocol),
            "bindingId": binding,
            "deviceCount": len(choices),
            "slotId": slot,
            "deviceName": name,
            **values,
        }

    @app.get("/dungeon_lab_temp_client_qr.png")
    async def qr_image(protocol: Version = "v4"):
        if not hub.builtin:
            raise HTTPException(404, "Built-in controllers disabled")
        return Response(qr_png(qr(protocol)), media_type="image/png")

    @app.get("/dungeon_lab_devices")
    async def devices():
        return [
            {
                "protocol": version,
                "targetId": peer.id,
                "devices": list(peer.state.devices.values()),
                "lastAction": peer.state.last_action,
                "lastError": peer.state.last_error,
            }
            for version, control in hub.builtin.items()
            for peer in control.clients.values()
        ]

    def v4_peer(targetId: str):
        control = hub.builtin.get("v4")
        peer = control.clients.get(targetId) if control else None
        if not peer:
            raise HTTPException(409, "Unknown V4 App")
        return peer

    @app.post("/dungeon_lab_ping")
    async def ping(targetId: str):
        return await v4_peer(targetId).state.rpc("ping", None, settings.RPC_TIMEOUT)

    @app.post("/dungeon_lab_devices/refresh")
    async def refresh(targetId: str):
        peer = v4_peer(targetId)
        reply = await peer.state.rpc("devices.get", None, settings.RPC_TIMEOUT)
        result = reply["result"]
        if not isinstance(result, dict) or not isinstance(result.get("devices"), list):
            raise HTTPException(502, "Invalid devices.get response")
        return result

    @app.get("/dungeon_lab_temp_strength_info")
    async def levels(target=selected):
        return strength(target[1])

    async def execute(target, cmd, wait):
        state, device = target
        if state.version == "v4":
            return await dispatch(target, cmd, wait)
        binding = device["bindingId"]
        async with state.v3_lock:
            if binding != device["bindingId"]:
                raise HTTPException(409, "Expired binding")
            return await dispatch(target, cmd, wait)

    async def dispatch(target, cmd, wait):
        state, device = target
        try:
            if isinstance(cmd, Message):
                cmd = cmd.parse()
            if isinstance(cmd, Preset):
                cmd = cmd.expand()
            if state.version == "v4":
                timeout = settings.PULSE_ACK_TIMEOUT if isinstance(cmd, Pulse) else settings.RPC_TIMEOUT
                return await state.operate(device, cmd, timeout, wait)
            if isinstance(cmd, Strength):
                key = "AB"[cmd.channel - 1]
                values = strength(device)
                current, limit = values["strength" + key], values["strengthLimit" + key]
                requested = cmd.value + (current or 0) if cmd.mode == 1 else cmd.value
                if cmd.mode != 0 and limit is not None and requested > limit:
                    raise HTTPException(409, "App intensity limit exceeded")
            await v3.command(state.peer, cmd)
            return {"sent": True}
        except ValueError:
            raise HTTPException(422, "Invalid command, preset or waveform") from None

    @app.post("/dungeon_lab_strength_message")
    async def adjust(cmd: Strength, target=selected, wait: bool = False):
        return await execute(target, cmd, wait)

    @app.post("/dungeon_lab_clear_message")
    async def clear(cmd: Command, target=selected, wait: bool = False):
        return await execute(target, cmd, wait)

    @app.post("/dungeon_lab_pulse_message")
    async def pulse(
        cmd: Pulse | wave_library.Wave,
        target=selected,
        wait: bool = False,
        channel: Literal["1", "2"] = "1",
    ):
        if isinstance(cmd, wave_library.Wave):
            cmd = Pulse(channel=int(channel), pulse=cmd.raw)
        return await execute(target, cmd, wait)

    @app.post("/dungeon_lab_preset_pulse_message")
    async def preset(cmd: Preset, target=selected, wait: bool = False):
        return await execute(target, cmd, wait)

    @app.post("/dungeon_lab_message")
    async def message(cmd: Message, target=selected, wait: bool = False):
        return await execute(target, cmd, wait)

    @app.post("/dungeon_lab_stop")
    async def stop(target=selected):
        # Revoke previously issued Mod bindings before taking any I/O awaits.
        async with target[0].v3_lock:
            return await stop_locked(target)

    async def stop_locked(target):
        target[1]["bindingId"] = uuid4().hex
        for cmd in (
            Command(channel=1),
            Command(channel=2),
            Strength(channel=1, value=0),
            Strength(channel=2, value=0),
        ):
            if target[1]["type"] != "PANTHER_1" or cmd.channel == 1:
                await dispatch(target, cmd, False)
        return {"sent": True}

    wave_library.install(app, selected, execute, select)
    return app
