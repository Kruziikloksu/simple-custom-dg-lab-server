from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from config import Settings
from presets import preset_wave_data_dict
from pulse import frames, preset_frames
from server import create_app
from wave_library import WaveStore, wave_file

INFO = "/dungeon_lab_temp_client_info"
LEVEL = "/dungeon_lab_temp_strength_info"
OP = "/dungeon_lab_strength_message"
CLEAR = "/dungeon_lab_clear_message"
PULSE = "/dungeon_lab_pulse_message"
FRAME = "0A0A0A0A00000000"
DEVICE = {
    "slotId": "slot-a",
    "type": "COYOTE_030",
    "props": {"intensityA": 2, "intensityB": 0},
    "slotState": {"hasDevice": True, "channelA": {"intensityMax": 20}},
}


def client(**options):
    settings = Settings(SHOW_QR=False, PUBLIC_WS_URL="ws://lan:4503/v4", **options)
    return TestClient(create_app(settings), base_url="http://127.0.0.1", client=("127.0.0.1", 40000))


@pytest.fixture
def http(monkeypatch, tmp_path):
    monkeypatch.delenv("DGLAB_WAVE_PROJECTS", raising=False)
    monkeypatch.setenv("DGLAB_WAVE_FILE", str(tmp_path / "waves.json"))
    monkeypatch.delenv("DGLAB_HTTP_TOKEN", raising=False)
    with client(RPC_TIMEOUT=0.3) as c:
        yield c


def event(ws, name, **kwargs):
    ws.send_json({"type": "message", "data": {"t": "ev", "ev": name, **kwargs}})
    ws.send_json({"type": "ping"})
    assert ws.receive_json()["type"] == "pong"


def pair(ws, cid, devices=None):
    hello = ws.receive_json()
    assert hello["type"] == "hello"
    assert ws.receive_json() == {"type": "controller_attached", "clientId": cid}
    event(ws, "devices.snapshot", devices=devices or [DEVICE])
    return hello["clientId"]


def test_urls_access(http):
    a = http.get(INFO).json()
    b = http.get(INFO + "?protocol=v3").json()
    assert a["clientId"] != b["clientId"]
    assert parse_qs(urlsplit(a["qrCode"]).query)["url"] == ["ws://lan:4503/v4?tid=" + a["clientId"]]
    assert unquote(b["qrCode"]).endswith("#DGLAB-SOCKET#ws://lan:4503/v3/" + b["clientId"])
    assert http.get("/dungeon_lab_temp_client_qr.png").content.startswith(b"\x89PNG")
    assert http.get(INFO, headers={"origin": "https://example.com"}).status_code == 403
    assert http.get(INFO, headers={"host": "example.com"}).status_code == 403
    assert http.post(CLEAR, json={}).status_code == 409


def test_v4_routing(http):
    with http.websocket_connect("/v4") as c, http.websocket_connect("/v4") as other:
        cid = c.receive_json()["clientId"]
        other.receive_json()
        with http.websocket_connect("/v4?tid=" + cid) as a:
            aid = a.receive_json()["clientId"]
            assert a.receive_json()["type"] == "controller_attached"
            assert c.receive_json() == {"type": "client_attached", "clientId": aid}
            other.send_json({"type": "message", "clientId": aid, "data": {}})
            assert other.receive_json()["code"] == "client_not_found"
            c.send_json({"type": "message", "clientId": aid, "data": [1]})
            assert a.receive_json() == {"type": "message", "data": [1]}
            a.send_json({"type": "message", "clientId": "spoof", "data": {}})
            assert c.receive_json() == {"type": "message", "clientId": aid, "data": {}}
            c.send_text("{")
            assert c.receive_json()["code"] == "bad_request"
            c.close()
            assert a.receive_json()["type"] == "controller_disconnected"
            with pytest.raises(WebSocketDisconnect) as err:
                a.receive_json()
            assert err.value.code == 4000


def test_invalid_target(http):
    with http.websocket_connect("/v4?tid=invalid") as ws:
        ws.receive_json()
        assert ws.receive_json()["code"] == "controller_not_found"
        with pytest.raises(WebSocketDisconnect) as err:
            ws.receive_json()
        assert err.value.code == 4001


@pytest.mark.parametrize("muted", [1, 2])
def test_muted_channel_is_independent(http, muted):
    cid = http.get(INFO).json()["clientId"]
    with http.websocket_connect("/v4?tid=" + cid) as ws:
        pair(ws, cid)
        key = "channel" + "AB"[muted - 1]
        event(ws, "slots.patch", slots=[{"slotId": "slot-a", "slotState": {key: {"isMuted": True}}}])
        info = http.get(INFO).json()
        assert info["channelMask"] == 3 and info["mutedMask"] == muted
        for path, body in [(OP, {"mode": 1, "value": 1}), (PULSE, {"pulse": [FRAME]})]:
            rejected = http.post(path, json={**body, "channel": muted})
            assert rejected.status_code == 409 and rejected.headers["X-DGLAB-Error"] == "channel_muted"
        assert http.post(PULSE, json={"pulse": [FRAME], "channel": 3 - muted}).is_success
        assert ws.receive_json()["data"]["data"]["c"] == 2 - muted
        assert http.post(OP, json={"mode": 2, "value": 0, "channel": muted}).is_success
        assert ws.receive_json()["data"]["data"]["v"] == 0
        event(ws, "slots.patch", slots=[{"slotId": "slot-a", "slotState": {key: {"isMuted": False}}}])
        assert http.get(INFO).json()["mutedMask"] == 0


def test_v4_state_and_commands(http):
    cid = http.get(INFO).json()["clientId"]
    with http.websocket_connect("/v4?tid=" + cid) as ws:
        pair(ws, cid)
        event(
            ws,
            "slots.patch",
            slots=[
                {
                    "slotId": "slot-a",
                    "props": {"intensityB": 3},
                    "slotState": {"channelA": {"isMuted": False}},
                }
            ],
        )
        assert http.get(LEVEL).json() == {
            "strengthA": 2,
            "strengthB": 3,
            "strengthLimitA": 20,
            "strengthLimitB": None,
        }
        assert http.post(OP, json={"value": 2}).status_code == 422
        assert http.post(OP, json={"mode": 1, "value": 19}).status_code == 409
        for mode, value, t, v in [(0, 1, 3, -1), (1, 2, 3, 2), (2, 0, 7, 0)]:
            assert http.post(OP, json={"mode": mode, "value": value}).is_success
            assert ws.receive_json()["data"]["data"] == {"s": "slot-a", "c": 0, "t": t, "v": v}
        assert http.post(PULSE, json={"pulse": [FRAME], "channel": 2}).is_success
        assert ws.receive_json()["data"]["data"] == {
            "s": "slot-a",
            "c": 1,
            "t": 0,
            "d": 100,
            "im": False,
            "v": [FRAME],
        }
        assert http.post(PULSE, json={"pulse": ["FF" * 8]}).status_code == 422
        assert http.post("/dungeon_lab_preset_pulse_message", json={"preset": "bad"}).status_code == 422
        event(ws, "custom.action", action=7)
        assert http.get("/dungeon_lab_devices").json()[0]["lastAction"] == 7
        event(ws, "devices.patch", added=[dict(DEVICE, slotId="slot-b")])
        assert http.post(CLEAR, json={}).status_code == 409
        assert http.post(CLEAR + "?slotId=slot-b", json={}).is_success
        assert ws.receive_json()["data"]["data"]["s"] == "slot-b"
        event(ws, "devices.patch", removed=["slot-b"])
        key = http.get(INFO).json()["bindingId"]
        assert http.post("/dungeon_lab_stop?bindingId=" + key).is_success
        assert [ws.receive_json()["data"]["m"] for _ in range(4)] == ["device.op.clear"] * 2 + [
            "device.op"
        ] * 2
        assert http.post(CLEAR + "?bindingId=" + key, json={}).status_code == 409
    assert http.get(LEVEL).status_code == 409


def test_v4_response_and_timeout(http):
    cid = http.get(INFO).json()["clientId"]
    with http.websocket_connect("/v4?tid=" + cid) as ws, ThreadPoolExecutor(1) as pool:
        pair(ws, cid)
        for response, code in [({"result": {}}, 200), ({"error": "invalid_params"}, 502), ({}, 504)]:
            future = pool.submit(http.post, CLEAR + "?wait=true", json={})
            req = ws.receive_json()["data"]
            if response:
                ws.send_json(
                    {"type": "message", "data": {"t": "resp", "reqId": req["reqId"], **response}}
                )
            assert future.result(timeout=2).status_code == code


def test_v4_pulse_queue_deadlines():
    import time

    with client(PULSE_ACK_TIMEOUT=0.25) as http:
        cid = http.get(INFO).json()["clientId"]
        with http.websocket_connect("/v4?tid=" + cid) as ws:
            pair(ws, cid)

            def submit(count, channel=1, immediate=False):
                assert http.post(
                    PULSE, json={"pulse": [FRAME] * count, "channel": channel, "immediate": immediate}
                ).is_success
                return ws.receive_json()["data"]["reqId"]

            def complete(rid):
                ws.send_json(
                    {
                        "type": "message",
                        "data": {"t": "resp", "reqId": rid, "result": {"reason": "completed"}},
                    }
                )

            submit(1)
            first = submit(10, immediate=True)
            second = submit(1)
            time.sleep(0.6)
            assert http.get(INFO).json()["errorSeq"] == 0
            complete(first)
            complete(second)
            submit(10)
            submit(1, channel=2)
            time.sleep(0.6)
            state = http.get(INFO).json()
            assert state["errorSeq"] == 1 and "B pulse" in state["lastError"]
            assert http.post(CLEAR, json={}).is_success
            complete(ws.receive_json()["data"]["reqId"])
            submit(1)
            time.sleep(0.9)
            state = http.get(INFO).json()
            assert state["errorSeq"] == 2 and "A pulse" in state["lastError"]


def test_dual_http(http):
    c3 = http.get(INFO + "?protocol=v3").json()["clientId"]
    c4 = http.get(INFO).json()["clientId"]
    with http.websocket_connect("/v3/" + c3) as a, http.websocket_connect("/v4?tid=" + c4) as b:
        aid = a.receive_json()["clientId"]
        bind = a.receive_json()
        assert bind["message"] == "200"
        pair(b, c4)
        a.send_json(dict(bind, type="msg", message="strength-0+1+10+10"))
        a.send_json(dict(bind, message="DGLAB"))
        assert a.receive_json()["message"] == "200"
        assert http.get(LEVEL + "?protocol=v3").json()["strengthB"] == 1
        assert http.post(CLEAR, json={}).status_code == 409
        assert http.post(OP + "?targetId=" + aid, json={"value": 1}).is_success
        assert a.receive_json()["message"] == "strength-1+2+1"
        assert http.post(CLEAR + "?protocol=v4", json={}).is_success
        assert b.receive_json()["data"]["m"] == "device.op.clear"


def test_v3_pair_and_sdk(http):
    with http.websocket_connect("/") as c, http.websocket_connect("/v3") as a:
        cid = c.receive_json()["clientId"]
        aid = a.receive_json()["clientId"]
        bind = {"type": "bind", "clientId": cid, "targetId": aid, "message": "targetId"}
        c.send_json(bind)
        assert c.receive_json() == a.receive_json() == dict(bind, message="200")
        c.send_json(dict(bind, type=2, channel="B"))
        assert a.receive_json()["message"] == "strength-2+1+1"
        c.send_json(dict(bind, type="clientMsg", channel=1, time=1, message='A:["' + FRAME + '"]'))
        assert a.receive_json()["message"].count(FRAME) == 10
        c.send_json(dict(bind, type=4, channel="A", message="clear"))
        assert a.receive_json()["message"] == "clear-1"
        c.receive_json()
        a.close()
        assert c.receive_json()["type"] == "break"


def test_disabled_and_idle():
    with (
        client(RUN_TEMP_CLIENT=False, IDLE_TIMEOUT=0.1, HEARTBEAT_INTERVAL=0.06) as c,
        c.websocket_connect("/v4") as ws,
    ):
        ws.receive_json()
        assert c.get(INFO).json()["clientId"] == ""
        assert ws.receive_json()["type"] == "heartbeat"
        assert ws.receive_json()["type"] == "idle_timeout"


@pytest.mark.parametrize("preset", preset_wave_data_dict.values())
def test_presets(preset):
    assert frames(list(preset_frames(preset)))


def test_refresh_ping_and_disconnect(http):
    cid = http.get(INFO).json()["clientId"]
    with http.websocket_connect("/v4?tid=" + cid) as ws, ThreadPoolExecutor(1) as pool:
        aid = pair(ws, cid)
        old = http.get(INFO).json()["bindingId"]
        for path, method, result in [
            ("devices/refresh", "devices.get", {"devices": [DEVICE]}),
            ("ping", "ping", 123),
        ]:
            future = pool.submit(http.post, "/dungeon_lab_" + path + "?targetId=" + aid)
            req = ws.receive_json()["data"]
            assert req["m"] == method
            ws.send_json(
                {"type": "message", "data": {"t": "resp", "reqId": req["reqId"], "result": result}}
            )
            assert future.result(2).status_code == 200
        assert http.post(CLEAR + "?bindingId=" + old, json={}).status_code == 409
        future = pool.submit(http.post, CLEAR + "?wait=true", json={})
        ws.receive_json()
        ws.close()
        assert future.result(2).status_code == 502


def test_auth(monkeypatch):
    monkeypatch.setenv("DGLAB_HTTP_TOKEN", "secret")
    with client() as c:
        assert c.get(INFO).status_code == 403
        assert c.get(INFO, headers={"Authorization": "Bearer secret"}).status_code == 200


def test_v3_legacy_url():
    with client(V3_LEGACY_QR=True) as c:
        info = c.get(INFO + "?protocol=v3").json()
        assert info["qrCode"].endswith("#ws://lan:4503/" + info["clientId"])


WAVES = "/api/waves"
EDIT = {"X-Wave-Edit": "1"}


def test_wave_editor_access(monkeypatch, tmp_path):
    monkeypatch.delenv("DGLAB_WAVE_PROJECTS", raising=False)
    monkeypatch.setenv("DGLAB_WAVE_FILE", str(tmp_path / "waves.json"))
    monkeypatch.setenv("DGLAB_HTTP_TOKEN", "test")
    with client() as c:
        assert "波形工作台" in c.get("/waves").text
        assert c.get(WAVES).status_code == 403
        assert c.get(WAVES, headers={"Authorization": "Bearer test"}).is_success


def test_wave_build():
    from pulse import compile_sections, encode_frequency

    assert [encode_frequency(i) for i in (10, 100, 105, 600, 610, 1000)] == [10, 100, 101, 200, 201, 240]
    s = {"start": 10, "end": 1000, "step": 100, "mode": 4, "duration": 1600, "points": [0, None, 99]}
    raw = compile_sections([s], 125)
    assert len(raw) == 20
    assert raw[1] == "0A0A0A0A31313131"
    assert raw[17] == "F0F0F0F063636363"
    assert raw[18:] == (FRAME, FRAME)
    s.update(step=25, mode=0, duration=25, points=[10, 20, 30, 40], frequencies=[10, 100, 105, 1000])
    assert compile_sections([s], 0) == ("0A6465F00A141E28",)


def test_wave_defaults(http):
    import json

    from export_waves import generate
    from wave_library import EDITOR

    assert json.loads((EDITOR / "defaults.json").read_text(encoding="utf8")) == json.loads(
        json.dumps(generate())
    )
    page = http.get(WAVES).json()
    lib = page["library"]
    assert len(page["base"]) == 64 and page["projects"] == []
    assert http.put(WAVES, json=lib).status_code == 403
    lib["items"] = page["base"]
    lib["sources"] = page["sources"]
    lib["bindings"] = {"Unknown": "preset-0"}
    assert http.put(WAVES, json=lib, headers=EDIT).status_code == 422
    lib["bindings"].clear()
    assert http.put(WAVES, json=lib, headers=EDIT).is_success
    assert http.put(WAVES, json=lib, headers=EDIT).status_code == 409
    lib = http.get(WAVES).json()["library"]
    lib["bindings"]["Unknown"] = "user-123"
    assert http.put(WAVES, json=lib, headers=EDIT).status_code == 422
    lib["bindings"].clear()
    lib["items"]["preset-0"]["raw"][1] = FRAME
    assert http.put(WAVES, json=lib, headers=EDIT).status_code == 422


def test_saved_wave_live(http, tmp_path):
    cid = http.get(INFO).json()["clientId"]
    with http.websocket_connect("/v4?tid=" + cid) as ws:
        pair(ws, cid)
        page = http.get(WAVES).json()
        lib = page["library"]
        send = "/dungeon_lab_saved_pulse_message"
        cmd = {"id": "user-ab", "scale": 50}
        lib["items"]["user-ab"] = {"label": {"cn": "样例", "en": "Sample"}, "raw": ["0F0F0F0F64646464"]}
        assert http.put(WAVES, json=lib, headers=EDIT).is_success
        lib = http.get(WAVES).json()["library"]
        assert http.post(send, json=cmd).is_success
        assert ws.receive_json()["data"]["data"]["v"] == ["0F0F0F0F32323232"]
        lib["items"]["user-ab"]["raw"] = ["0C0C0C0C525C6458"]
        assert http.put(WAVES, json=lib, headers=EDIT).is_success
        assert http.post(send, json=cmd).is_success
        assert ws.receive_json()["data"]["data"]["v"] == ["0C0C0C0C292E322C"]
        (tmp_path / "waves.json").write_text("{")
        assert http.post(send, json=cmd).status_code == 409


def test_sdk_reference_frames():
    # Digest of the 16 named SDK 1.0.8 sequences, in preset-ID order.
    # tests/pulse_sdk.mjs reports individual differences against the live npm dependency.
    from hashlib import sha256

    joined = "\n".join(",".join(preset_frames(s)) for s in preset_wave_data_dict.values())
    assert (
        sha256(joined.encode()).hexdigest()
        == "f381b53c5cf6f6a81d5616370a39b4b419f740fca1855f6af54e4c9db6d97468"
    )


def test_legacy_points_and_inactive_tail():
    text = "Dungeonlab+pulse:10,2,8=0,20,0,1,1/66.65-0,1.9-0+section+0,0,0,1,0/"
    assert preset_frames(text) == ("0A0A0A0A42420101", FRAME)
    with pytest.raises(ValueError):
        preset_frames("Dungeonlab+pulse:0,1,8=0,0,0,1,1/nan-1")


def test_gradient_per_editor_point():
    # Three 100 ms points per unit, two units. Adjacent boundaries share their period.
    text = "Dungeonlab+pulse:0,1,8=0,20,5,2,1/0-1,50-0,100-1"
    assert [f[:8] for f in preset_frames(text)] == [f"{n:02X}" * 4 for n in (10, 15, 20, 20, 25, 30)]


def test_sdk_pulse_without_editor_metadata(http):
    cid = http.get(INFO).json()["clientId"]
    wave = {"label": {"cn": "例子", "en": "Example"}, "raw": [FRAME]}
    lib = http.get(WAVES).json()["library"]
    lib["items"]["user-a1"] = wave
    assert http.put(WAVES, json=lib, headers=EDIT).is_success
    assert http.get(WAVES + "/user-a1").json() == wave
    with http.websocket_connect("/v4?tid=" + cid) as ws:
        pair(ws, cid)
        assert http.post(PULSE + "?channel=2", json=wave).is_success
        op = ws.receive_json()["data"]["data"]
        assert op["v"] == wave["raw"] and op["c"] == 1
        wave["raw"] = ["FF" * 8]
        assert http.post(PULSE, json=wave).status_code == 422


def test_other_v4_devices(http):
    cid = http.get(INFO).json()["clientId"]
    with http.websocket_connect("/v4?tid=" + cid) as ws:
        sensor = {"type": "BMTR_1", "slotId": "p", "props": {"pressure": 17}}
        ovc = {"type": "OVC_1", "slotId": "v", "props": {"intensityA": 8, "channelBStatus": False}}
        panther = {"type": "PANTHER_1", "slotId": "s", "props": {"intensity": 20}}
        pair(ws, cid, [sensor, ovc, panther])
        state = http.get(INFO).json()
        assert state["deviceCount"] == 2 and state["sensorPressure"] == 17
        assert state["deviceType"] == "OVC_1" and state["channelMask"] == 1
        assert http.post(PULSE + "?slotId=p", json={"pulse": [FRAME]}).status_code == 409
        assert http.post(PULSE + "?slotId=v", json={"channel": 2, "pulse": [FRAME]}).status_code == 409
        assert http.post("/dungeon_lab_saved_pulse_message?slotId=v", json={"id": "ovc-0"}).is_success
        assert ws.receive_json()["data"]["data"]["s"] == "v"
        assert http.get(INFO + "?index=1").json()["strengthA"] == 20
        assert http.post(PULSE + "?slotId=s", json={"channel": 2, "pulse": [FRAME]}).status_code == 422
        assert http.post(OP + "?slotId=s", json={"mode": 0, "value": 1}).status_code == 422
        assert http.post(OP + "?slotId=s", json={"mode": 0, "value": 10}).is_success
        assert ws.receive_json()["data"]["data"]["v"] == -10
        assert http.post("/dungeon_lab_stop?slotId=s").is_success
        for _ in range(2):
            assert ws.receive_json()["data"]["data"]["c"] == 0


def test_channel_bindings(tmp_path, monkeypatch):
    monkeypatch.setenv("DGLAB_WAVE_FILE", str(tmp_path / "waves.json"))
    monkeypatch.setenv(
        "DGLAB_WAVE_PROJECTS", str(Path(__file__).parents[1] / "example/wave-projects.json")
    )
    monkeypatch.delenv("DGLAB_HTTP_TOKEN", raising=False)
    with client() as http:
        page = http.get(WAVES).json()
        assert [p["id"] for p in page["projects"]] == ["studio", "timer"]
        assert len(page["base"]) == 65 and page["base"]["studio-quiet"]["raw"] == [FRAME]
        lib = page["library"]
        lib["bindings"] = {"Intro.A": "preset-23", "Intro.B": "ovc-19", "TimerTick": "studio-quiet"}
        assert http.put(WAVES, json=lib, headers=EDIT).is_success
        lib["bindings"]["Intro.C"] = "preset-0"
        assert http.put(WAVES, json=lib, headers=EDIT).status_code == 422


@pytest.mark.parametrize(
    "second",
    [
        {"id": "user"},
        {"id": "preset"},
        {"id": "studio"},
        {"id": "timer", "events": {"Intro": "duplicate"}},
        {
            "id": "timer",
            "items": {"other-test": {"label": {"cn": "样例", "en": "Sample"}, "raw": [FRAME]}},
        },
    ],
)
def test_invalid_projects(second):
    from wave_library import ProjectConfig

    with pytest.raises(ValueError):
        ProjectConfig.model_validate(
            {
                "version": 1,
                "projects": [
                    {"id": "studio", "name": "Studio", "events": {"Intro": "Start"}},
                    {"name": "Timer", **second},
                ],
            }
        )


def test_pairing_lan_address(monkeypatch):
    import config

    monkeypatch.delenv("DGLAB_PAIR_HOST", raising=False)
    ips = ["198.18.0.1", "26.64.1.2", "172.24.16.1", "192.168.12.34", "127.0.0.1"]
    monkeypatch.setattr(config.socket, "getaddrinfo", lambda *_: [(0, 0, 0, "", (ip, 0)) for ip in ips])
    assert Settings().ws_url() == "ws://192.168.12.34:24800/v4"
    monkeypatch.setenv("DGLAB_PAIR_HOST", "10.0.0.3")
    assert Settings(PORT=4503).ws_url() == "ws://10.0.0.3:4503/v4"
    assert Settings(PUBLIC_WS_URL="wss://example.org/v4").ws_url() == "wss://example.org/v4"
    assert Settings(HOST="127.0.0.1").ws_url() == "ws://127.0.0.1:24800/v4"


def test_standalone_library_location(tmp_path, monkeypatch):
    monkeypatch.delenv("DGLAB_WAVE_FILE", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert wave_file() == tmp_path / "simple-custom-dg-lab-server/waves.json"
    assert not wave_file().parent.exists()
    custom = tmp_path / "custom.json"
    monkeypatch.setenv("DGLAB_WAVE_FILE", str(custom))
    assert WaveStore().path == custom


def test_wave_import(tmp_path, monkeypatch):
    from fastapi import HTTPException

    dest = tmp_path / "new/waves.json"
    monkeypatch.setenv("DGLAB_WAVE_FILE", str(dest))
    store = WaveStore()
    original = tmp_path / "old.json"
    original.write_text("{", encoding="utf-8")
    with pytest.raises(HTTPException):
        store.import_file(original)
    assert not dest.exists()
    data = '{"items":{"user-aaa":{"label":{"cn":"静默","en":"Quiet"},"raw":["0A0A0A0A00000000"]}},"revision":"old"}'
    original.write_text(data, encoding="utf-8")
    store.import_file(original)
    assert store.read().items["user-aaa"].raw == [FRAME]
    assert store.read().revision != "old"
    snapshot = dest.read_bytes()
    with pytest.raises(HTTPException):
        store.import_file(original)
    assert dest.read_bytes() == snapshot and original.read_text(encoding="utf-8") == data
