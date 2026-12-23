import os
import socket
import sys
import tomllib
from ipaddress import IPv4Address
from pathlib import Path
from urllib.parse import quote, urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

BASE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent


def lan_rank(address: str) -> int:
    # Prefer a home LAN over VPN default routes and virtual bridges.
    a, b, *_ = IPv4Address(address).packed
    if a == 192 and b == 168:
        return 3
    if a == 10:
        return 2
    if a == 172 and 16 <= b <= 31:
        return 1
    return 0


def local_ip() -> str:
    candidates = []
    try:
        for entry in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET, socket.SOCK_STREAM):
            candidates.append(entry[4][0])
    except OSError:
        pass
    # Some systems only resolve the hostname to loopback. A UDP connect queries
    # the local route without sending a packet. Never advertise a tunnel-only address.
    if not any(lan_rank(ip) == 3 for ip in candidates):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect(("192.0.2.1", 80))
                candidates.insert(0, sock.getsockname()[0])
        except OSError:
            pass
    return max((ip for ip in candidates if lan_rank(ip)), key=lan_rank, default="127.0.0.1")


class Settings(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True)
    HOST: str = "0.0.0.0"
    PORT: int = Field(24800, ge=1, le=65535)
    RUN_TEMP_CLIENT: bool = True
    PUBLIC_WS_URL: str = ""
    HEARTBEAT_INTERVAL: float = Field(30, gt=0, le=3600)
    IDLE_TIMEOUT: float = Field(300, gt=0, le=86400)
    RPC_TIMEOUT: float = Field(5, gt=0, le=120)
    PULSE_ACK_TIMEOUT: float = Field(8, gt=0, le=120)
    SHOW_QR: bool = True
    V3_LEGACY_QR: bool = False
    LOG_TO_FILE: bool = False

    @field_validator("PUBLIC_WS_URL")
    @classmethod
    def validate_url(cls, url: str) -> str:
        if url:
            parts = urlsplit(url)
            if (
                parts.scheme not in ("ws", "wss")
                or not parts.hostname
                or parts.username is not None
                or "?" in url
                or "#" in url
                or parts.port == 0
            ):
                raise ValueError(
                    "PUBLIC_WS_URL must be a ws(s) URL without credentials, query or fragment"
                )
        return url

    def ws_url(self) -> str:
        if self.PUBLIC_WS_URL:
            return self.PUBLIC_WS_URL
        host = (os.getenv("DGLAB_PAIR_HOST") or local_ip()) if self.HOST == "0.0.0.0" else self.HOST
        return f"ws://{host}:{self.PORT}/v4"


def pairing_url(base: str, controller_id: str) -> str:
    endpoint = quote(f"{base}?tid={controller_id}", safe="")
    return f"https://dungeon-lab.cn/s/?v=1&action=socket&url={endpoint}"


def load_settings(path: Path = BASE / "config.toml") -> Settings:
    if not path.exists():
        import json

        lines = [f"{k} = {json.dumps(v)}" for k, v in Settings().model_dump().items()]
        path.write_text("[Misc]\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return Settings.model_validate(tomllib.loads(path.read_text(encoding="utf-8-sig")).get("Misc", {}))
