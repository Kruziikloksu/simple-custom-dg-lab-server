import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from pulse import frames, preset_frames


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel: int = Field(1, ge=1, le=2, strict=True)


class Strength(Command):
    mode: int = Field(2, ge=0, le=2, strict=True)
    value: int = Field(ge=0, le=200, strict=True)


class Pulse(Command):
    pulse: str | list[str] = Field(max_length=100000)
    immediate: bool = False


class Preset(Command):
    preset: str = Field(max_length=32768)
    scale: int = Field(100, ge=0, le=100, strict=True)
    immediate: bool = False

    def expand(self) -> Pulse:
        raw = preset_frames(self.preset)
        if self.scale != 100:
            raw = [f[:8] + bytes(b * self.scale // 100 for b in bytes.fromhex(f[8:])).hex() for f in raw]
        return Pulse(channel=self.channel, pulse=list(raw), immediate=self.immediate)


class Message(BaseModel):
    type: Literal["msg", "custom"] = "msg"
    message: str = Field(max_length=100000)

    def parse(self) -> Command:
        if self.type == "msg":
            if match := re.fullmatch(r"strength-([12])\+([012])\+([0-9]{1,3})", self.message):
                ch, mode, value = map(int, match.groups())
                return Strength(channel=ch, mode=mode, value=value)
            if match := re.fullmatch(r"clear-([12])", self.message):
                return Command(channel=int(match[1]))
            if match := re.fullmatch(r"pulse-([AB]):(.+)", self.message):
                return Pulse(channel="AB".index(match[1]) + 1, pulse=frames(match[2]))
        elif match := re.fullmatch(r"preset-([AB]):(.+)", self.message):
            return Preset(channel="AB".index(match[1]) + 1, preset=match[2])
        raise ValueError("Unsupported message")
