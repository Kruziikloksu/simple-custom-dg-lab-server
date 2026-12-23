"""Independent protocol check with the official SDK in a separate Python 3.13+ venv."""

import asyncio
import json
import os
import socket
import tempfile
from pathlib import Path

from dglab_kit_python import DGLAB_SOCKET_VERSION, DglabSocket, V3Channel, V4Channel
from websockets.asyncio.client import connect

ROOT = Path(__file__).resolve().parents[1]


async def check(base, version):
    v4 = version == DGLAB_SOCKET_VERSION.V4
    url = base + ("/v4" if v4 else "/v3")
    sdk = DglabSocket(url=url, version=version)
    attached = asyncio.get_running_loop().create_future()
    sdk.on("client-attached", attached.set_result)
    try:
        controller = (await sdk.connect())["targetId"]
        async with connect(url + ("?tid=" if v4 else "/") + controller, proxy=None) as app:
            aid = await attached
            hello = json.loads(await app.recv())
            bound = json.loads(await app.recv())
            assert hello["clientId"] == aid
            if v4:
                assert bound["type"] == "controller_attached"
                devices = [
                    {"slotId": "x", "name": "Coyote", "type": "COYOTE_030", "props": {"intensityA": 0}}
                ]
                pending = asyncio.create_task(sdk.request_devices(aid))
                request = json.loads(await app.recv())["data"]
                assert request["m"] == "devices.get"
                await app.send(
                    json.dumps(
                        {
                            "type": "message",
                            "data": {
                                "t": "resp",
                                "reqId": request["reqId"],
                                "result": {"devices": devices},
                            },
                        }
                    )
                )
                assert (await pending)["devices"][0]["slotId"] == "x"
                reset = sdk.reset_intensity(aid, "x", V4Channel.B)
                request = json.loads(await app.recv())["data"]
                assert request["data"] == {"s": "x", "c": 1, "v": 0, "t": 7}
                await app.send(
                    json.dumps(
                        {
                            "type": "message",
                            "data": {
                                "t": "resp",
                                "reqId": request["reqId"],
                                "result": {"type": 7, "reason": "completed"},
                            },
                        }
                    )
                )
                assert (await reset)["reason"] == "completed"
            else:
                assert bound["message"] == "200"
                sdk.set_strength(V3Channel.A, 0)
                assert json.loads(await app.recv())["message"] == "strength-1+2+0"
                sdk.send_pulse({"channel": "A", "time": 1, "data": ["0A0A0A0A00000000"]})
                assert json.loads(await app.recv())["message"].count("0A0A0A0A00000000") == 10
            print(version, "OK")
    finally:
        await sdk.disconnect()


async def main():
    with tempfile.TemporaryDirectory() as temp:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        config = Path(temp) / "config.toml"
        config.write_text(f'[Misc]\nHOST="127.0.0.1"\nPORT={port}\nSHOW_QR=false\n', encoding="utf-8")
        proc = await asyncio.create_subprocess_exec(
            ROOT / "dist/simple-custom-dg-lab-server.exe",
            "--managed",
            stdin=asyncio.subprocess.PIPE,
            env={**os.environ, "DGLAB_CONFIG": str(config)},
        )
        try:
            for _ in range(100):
                try:
                    _, writer = await asyncio.open_connection("127.0.0.1", port)
                    writer.close()
                    await writer.wait_closed()
                    break
                except OSError:
                    await asyncio.sleep(0.1)
            for version in (DGLAB_SOCKET_VERSION.V3, DGLAB_SOCKET_VERSION.V4):
                await asyncio.wait_for(check(f"ws://127.0.0.1:{port}", version), 10)
        finally:
            proc.stdin.close()
            await asyncio.wait_for(proc.wait(), 10)


if __name__ == "__main__":
    asyncio.run(main())
