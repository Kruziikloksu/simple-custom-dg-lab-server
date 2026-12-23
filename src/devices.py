"""Per-App state for the two in-process HTTP controllers."""

import asyncio
import re
from uuid import uuid4

from fastapi import HTTPException

from models import Command, Pulse, Strength
from pulse import frames


def merge(old, patch):
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(old.get(key), dict):
            merge(old[key], value)
        else:
            old[key] = value


def online(device):
    return (
        device["slotState"].get("hasDevice", True) is True
        and device["props"].get("connectState", "connected") == "connected"
    )


OUTPUT_TYPES = {"COYOTE_020", "COYOTE_030", "OVC_1", "PANTHER_1"}


def channel_mask(device):
    if device["type"] == "PANTHER_1":
        return 1
    if device["type"] == "OVC_1":
        return sum(
            1 << i
            for i, ch in enumerate("AB")
            if device["props"].get("channel" + ch + "Status") is not False
        )
    return 3 if device["type"] in OUTPUT_TYPES else 0


def muted_mask(device):
    state = device["slotState"]
    mask = 1 if device["type"] == "PANTHER_1" and state.get("isMuted") else 0
    for i, letter in enumerate("AB"):
        channel = state.get("channel" + letter)
        if isinstance(channel, dict) and channel.get("isMuted"):
            mask |= 1 << i
    return mask & channel_mask(device)


def strength(device):
    result = {}
    for letter in "AB":
        channel = device["slotState"].get("channel" + letter)
        limit = channel.get("intensityMax") if isinstance(channel, dict) else None
        current = device["props"].get("intensity" + letter)
        if device["type"] == "PANTHER_1":
            current = device["props"].get("intensity") if letter == "A" else None
            limit = device["slotState"].get("intensityMax", limit) if letter == "A" else None
        for name, value in (("strength", current), ("strengthLimit", limit)):
            result[name + letter] = (
                int(value) if type(value) in (int, float) and 0 <= value <= 200 else None
            )
    return result


class AppState:
    def __init__(self, peer, version):
        self.peer = peer
        self.version = version
        self.devices = {}
        self.pending = {}
        # request ID -> (binding, channel, duration in ms). App replies at task completion.
        self.pulses = {}
        self.background_pulses = set()
        self.v3_lock = asyncio.Lock()
        self.last_action = None
        self.last_error = None
        self.error_seq = 0
        self.refresh_ids = set()
        if version == "v3":
            self.add({"slotId": "v3", "type": "COYOTE_030", "name": "V3"})

    def add(self, raw):
        if not isinstance(raw, dict):
            return
        slot = raw.get("slotId")
        if not isinstance(slot, str) or not slot or len(slot) > 256:
            return
        if len(self.devices) >= 64 and slot not in self.devices:
            return
        if not isinstance(raw.get("type"), str) or not isinstance(raw.get("name", ""), str):
            return
        device = {k: raw.get(k, "") for k in ("slotId", "name", "type")}
        for key in ("props", "slotState"):
            device[key] = raw[key] if isinstance(raw.get(key), dict) else {}
        device["bindingId"] = uuid4().hex
        self.devices[slot] = device

    def report_v3(self, message):
        if match := re.fullmatch(
            r"strength-([0-9]{1,3})\+([0-9]{1,3})\+([0-9]{1,3})\+([0-9]{1,3})", message
        ):
            a, b, la, lb = map(int, match.groups())
            device = self.devices["v3"]
            device["props"] = {"intensityA": a, "intensityB": b}
            device["slotState"] = {"channelA": {"intensityMax": la}, "channelB": {"intensityMax": lb}}
        elif re.fullmatch("feedback-[0-9]", message):
            self.last_action = int(message[-1])

    def snapshot(self, devices):
        if isinstance(devices, list):
            self.devices.clear()
            for raw in devices:
                self.add(raw)

    def receive(self, data):
        if not isinstance(data, dict):
            return
        if data.get("t") == "resp":
            rid = data.get("reqId")
            if isinstance(rid, str) and rid in self.pending:
                future = self.pending[rid]
                if not future.done():
                    result = data.get("result")
                    if rid in self.refresh_ids and isinstance(result, dict) and "error" not in data:
                        self.snapshot(result.get("devices"))
                    future.set_result(data)
            return
        if data.get("t") != "ev":
            return
        event = data.get("ev")
        if event == "devices.snapshot":
            self.snapshot(data.get("devices"))
        elif event == "devices.patch":
            if isinstance(data.get("removed"), list):
                for slot in data["removed"]:
                    if isinstance(slot, str):
                        self.devices.pop(slot, None)
            if isinstance(data.get("added"), list):
                for raw in data["added"]:
                    self.add(raw)
        elif event == "slots.patch" and isinstance(data.get("slots"), list):
            for patch in data["slots"]:
                if not isinstance(patch, dict) or not isinstance(patch.get("slotId"), str):
                    continue
                device = self.devices.get(patch["slotId"])
                if device:
                    was_online = online(device)
                    for key in ("props", "slotState"):
                        if isinstance(patch.get(key), dict):
                            merge(device[key], patch[key])
                    if was_online != online(device):
                        device["bindingId"] = uuid4().hex
        elif event == "custom.action" and type(data.get("action")) is int and 0 <= data["action"] <= 9:
            self.last_action = data["action"]

    def disconnect(self):
        for f in self.pending.values():
            if not f.done():
                f.set_result({"error": "disconnected"})
        self.devices.clear()

    async def rpc(self, method, params, timeout, wait=True):
        if (
            method == "device.op"
            and params["t"] not in (0, 7)
            and len(self.pending) - len(self.pulses) >= 128
        ):
            raise HTTPException(429, "Too many pending requests")
        request_id = uuid4().hex
        payload = {"t": "req", "reqId": request_id, "m": method}
        if params is not None:
            payload["data"] = params
        pulse = method == "device.op" and params["t"] == 0
        label = method
        if pulse or method == "device.op.clear":
            binding = self.devices[params["s"]]["bindingId"]
            channel = params["c"]
            queued = count = 0
            for rid, (owner, ch, duration) in list(self.pulses.items()):
                if owner == binding and ch == channel:
                    if not pulse or params["im"]:
                        del self.pulses[rid]
                        if rid in self.background_pulses:
                            self.pending[rid].cancel()
                    else:
                        queued += duration
                        count += 1
            if pulse:
                if count >= 128:
                    raise HTTPException(429, "Pulse queue full", headers={"X-DGLAB-Error": "queue_full"})
                if not wait:
                    self.background_pulses.add(request_id)
                self.pulses[request_id] = (binding, channel, params["d"])
                timeout += (queued + params["d"]) * 1.1 / 1000
                label = f"{'AB'[channel]} pulse {params['d']}ms + queue {queued}ms"
        future = asyncio.get_running_loop().create_future()
        self.pending[request_id] = future
        if method == "devices.get":
            self.refresh_ids.add(request_id)

        def expire():
            if not future.done():
                future.set_result({"error": "timeout"})

        timer = asyncio.get_running_loop().call_later(timeout, expire)

        def finish(f):
            timer.cancel()
            self.refresh_ids.discard(request_id)
            self.pending.pop(request_id, None)
            self.background_pulses.discard(request_id)
            active = self.pulses.pop(request_id, None)
            if pulse and (not active or self.devices.get(params["s"], {}).get("bindingId") != binding):
                # Keep the individual HTTP waiter's result, without faulting a new task or binding.
                return
            if not f.cancelled() and "error" in f.result():
                self.error_seq += 1
                reason = str(f.result()["error"])[:128]
                self.last_error = (
                    f"{label}: {reason} ({timeout:.1f}s)" if reason == "timeout" else reason
                )

        future.add_done_callback(finish)
        if not await self.peer.send({"type": "message", "data": payload}):
            future.cancel()
            raise HTTPException(409, "App disconnected")
        reply = {"sent": True, "reqId": request_id}
        if wait:
            response = await future
            if "error" in response:
                raise HTTPException(
                    504 if response["error"] == "timeout" else 502, str(response["error"])[:128]
                )
            reply["result"] = response.get("result")
        return reply

    async def operate(self, device, cmd: Command, timeout, wait):
        kind = device["type"]
        if kind not in OUTPUT_TYPES or (kind == "PANTHER_1" and cmd.channel != 1):
            raise HTTPException(422, "Unsupported output channel")
        if kind == "PANTHER_1" and isinstance(cmd, Strength) and cmd.value % 10:
            raise HTTPException(422, "Panther intensity steps are multiples of 10")
        letter = "AB"[cmd.channel - 1]
        state = device["slotState"].get("channel" + letter) or {}
        if kind == "PANTHER_1" and not state:
            state = device["slotState"]
        params = {"s": device["slotId"], "c": cmd.channel - 1}
        if isinstance(cmd, Strength):
            if cmd.mode == 2 and cmd.value:
                raise HTTPException(422, "V4 only supports resetting absolute intensity to 0")
            params.update(t=7 if cmd.mode == 2 else 3, v=-cmd.value if cmd.mode == 0 else cmd.value)
        elif isinstance(cmd, Pulse):
            raw = frames(cmd.pulse)
            params.update(t=0, v=raw, d=len(raw) * 100, im=cmd.immediate)
        else:
            return await self.rpc("device.op.clear", params, timeout, wait)
        if isinstance(cmd, Pulse) or params["v"] > 0:
            if not isinstance(state, dict) or not (channel_mask(device) & cmd.channel):
                raise HTTPException(
                    409, "Channel unavailable", headers={"X-DGLAB-Error": "channel_unavailable"}
                )
            if muted_mask(device) & cmd.channel:
                raise HTTPException(409, "Channel muted", headers={"X-DGLAB-Error": "channel_muted"})
            values = strength(device)
            current, limit = values["strength" + letter], values["strengthLimit" + letter]
            if isinstance(cmd, Strength) and (
                current is None or limit is None or current + cmd.value > limit
            ):
                raise HTTPException(
                    409, "Missing or exceeded App intensity limit", headers={"X-DGLAB-Error": "limit"}
                )
        return await self.rpc("device.op", params, timeout, wait)
