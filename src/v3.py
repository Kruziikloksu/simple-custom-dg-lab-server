"""V3 one-to-one pairing and command translation."""

import asyncio
import json
from itertools import cycle, islice

from fastapi import HTTPException

from models import Command, Message, Preset, Pulse, Strength
from pulse import frames


def packet(kind, cid, aid, message):
    return {"type": kind, "clientId": cid, "targetId": aid, "message": message}


async def command(app, cmd, timed=False):
    if isinstance(cmd, Preset):
        cmd = cmd.expand()
    channel = cmd.channel

    async def send(text):
        if not await app.send(packet("msg", app.owner.id, app.id, text)):
            raise HTTPException(409, "App offline")

    if isinstance(cmd, Strength):
        await send(f"strength-{channel}+{cmd.mode}+{cmd.value}")
        return

    raw = frames(cmd.pulse) if isinstance(cmd, Pulse) else None
    if raw is None or timed or cmd.immediate:
        task = app.waves.pop(channel, None)
        if task:
            task.cancel()
        if task or raw is None or cmd.immediate:
            await send(f"clear-{channel}")
    if raw is None:
        return

    async def chunk(batch):
        await send("pulse-" + "AB"[channel - 1] + ":" + json.dumps(batch, separators=(",", ":")))

    if not timed:
        for i in range(0, len(raw), 100):
            await chunk(raw[i : i + 100])
        return

    async def stream():
        try:
            for i in range(0, len(raw), 10):
                await chunk(raw[i : i + 10])
                await asyncio.sleep(1)
            await app.owner.send(packet("notify", app.owner.id, app.id, "发送完毕"))
        except HTTPException:
            pass
        finally:
            if app.waves.get(channel) is asyncio.current_task():
                app.waves.pop(channel, None)

    app.waves[channel] = asyncio.create_task(stream())


def parse(data):
    kind = data.get("type")
    message = data.get("message", "")
    if kind in ("msg", "custom"):
        return Message(type=kind, message=message).parse()
    key = str(data.get("channel", "")).upper()
    if key not in ("A", "B", "1", "2"):
        raise LookupError
    channel = 1 if key in ("A", "1") else 2
    if kind == "clientMsg":
        seconds = data.get("time", 5)
        if (
            type(seconds) is not int
            or not 1 <= seconds <= 300
            or not message.startswith("AB"[channel - 1] + ":")
        ):
            raise ValueError
        wave = frames(message[2:])
        return Pulse(channel=channel, pulse=list(islice(cycle(wave), seconds * 10)))
    if str(kind) in ("1", "2"):
        return Strength(channel=channel, mode=int(kind) - 1, value=1)
    if str(kind) == "4" and "clear" in message:
        return Command(channel=channel)
    if str(kind) in ("3", "4"):
        return Strength(channel=channel, value=data.get("strength"))
    raise ValueError


async def handle(hub, peer, data):
    kind = data.get("type")
    if kind == "heartbeat":
        return
    cid, aid = data.get("clientId"), data.get("targetId")

    async def error(code):
        await peer.send(packet("error", peer.id, "", code))

    if not isinstance(cid, str) or not isinstance(aid, str) or not isinstance(data.get("message"), str):
        return await error("403")
    if peer.id not in (cid, aid):
        return await error("404")
    if kind == "bind":
        if cid == aid:
            return await error("401")
        if peer.owner and peer.owner.id == cid and peer.id == aid:
            # Older Apps repeat bind after joining via the QR path.
            return await peer.send(packet("bind", cid, aid, "200"))
        control, app = hub.controllers.get(cid), hub.controllers.get(aid)
        if not control or not app or not app.ws or control.version != "v3" or app.version != "v3":
            return await error("401")
        if control.clients or app.clients:
            return await error("400")
        hub.controllers.pop(aid)
        return await hub.attach(control, app)
    control = peer.owner or peer
    app = next(iter(control.clients.values()), None)
    if not app or {cid, aid} != {control.id, app.id}:
        return await error("402")
    if kind == "break":
        return await peer.close(1000, "break")
    if peer is app:
        if kind == "msg" and data["message"].startswith(("strength-", "feedback-")):
            if app.state:
                app.state.report_v3(data["message"])
            else:
                await control.send(packet("msg", control.id, app.id, data["message"]))
        else:
            await error("403")
        return
    try:
        cmd = parse(data)
        await command(app, cmd, kind == "clientMsg")
        if str(kind) == "4" and type(cmd) is Command:
            await control.send(packet("notify", control.id, app.id, "发送完毕"))
    except LookupError:
        await error("406")
    except (ValueError, TypeError):
        await error("403")
    except HTTPException:
        await error("404")
