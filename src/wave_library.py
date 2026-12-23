"""Portable waveform library for the standalone service and explicit integrations."""

import asyncio
import os
import tempfile
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from models import Pulse
from pulse import compile_sections, frames

EDITOR = Path(__file__).parent / "editor"
MAX_FILE = 4 * 1024 * 1024
Period = Annotated[int, Field(ge=10, le=1000)]
Key = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,31}-[A-Za-z0-9_-]{1,48}$")]
EventKey = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,47}$")]
Title = Annotated[str, Field(min_length=1, max_length=60)]


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class Section(Strict):
    start: Period
    end: Period
    step: int
    mode: int = Field(ge=0, le=4)
    duration: int = Field(ge=25, le=300000)
    points: list[Annotated[float, Field(ge=0, le=100)] | None] = Field(min_length=1, max_length=12000)
    frequencies: list[Period] | None = None

    @model_validator(mode="after")
    def check(self):
        if self.step not in (25, 50, 100) or (
            self.mode == 0 and len(self.frequencies or []) != len(self.points)
        ):
            raise ValueError("Invalid point data")
        return self


class Label(Strict):
    cn: str = Field(min_length=1, max_length=60)
    en: str = Field(min_length=1, max_length=60)


class Wave(Strict):
    """Public dglab-kit Pulse entry. Keep editor data outside the SDK object."""

    label: Label
    raw: list[str] = Field(min_length=1, max_length=3000)

    @model_validator(mode="after")
    def check(self):
        self.raw = [row.upper() for row in frames(self.raw)]
        return self


class Source(Strict):
    rest: int = Field(ge=0, le=300000)
    sections: list[Section] = Field(min_length=1, max_length=3)


class WaveSet(Strict):
    items: dict[Key, Wave] = Field(default_factory=dict, max_length=128)
    sources: dict[Key, Source] = Field(default_factory=dict, max_length=128)

    @model_validator(mode="after")
    def consistent(self):
        for key, source in self.sources.items():
            actual = compile_sections(**source.model_dump())
            if key not in self.items or list(actual) != self.items[key].raw:
                raise ValueError("Preview and encoded data disagree")
        return self


class Library(WaveSet):
    version: int = Field(1, ge=1, le=1)
    revision: str = Field("", max_length=64)
    bindings: dict[str, Key] = Field(default_factory=dict, max_length=768)


class Project(WaveSet):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")
    name: Title
    events: dict[EventKey, Title] = Field(default_factory=dict, max_length=128)


class ProjectConfig(Strict):
    version: int = Field(ge=1, le=1)
    projects: list[Project] = Field(max_length=32)

    @model_validator(mode="after")
    def unique(self):
        namespaces = {"user", "preset", "ovc", "panther"}
        events = set()
        for project in self.projects:
            if project.id in namespaces or any(
                not k.startswith(project.id + "-") for k in project.items
            ):
                raise ValueError("Duplicate, reserved or inconsistent project ID")
            if events.intersection(project.events) or "constructor" in project.events:
                raise ValueError("Duplicate or reserved event key")
            namespaces.add(project.id)
            events.update(project.events)
        if len(events) > 256:
            raise ValueError("Too many events")
        return self


class SavedWave(Strict):
    id: Key
    channel: int = Field(1, ge=1, le=2)
    scale: int = Field(100, ge=0, le=100)
    immediate: bool = False


def wave_file():
    override = os.getenv("DGLAB_WAVE_FILE")
    if override:
        return Path(override).expanduser().absolute()
    if os.name == "nt":
        root = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData/Local")
    else:
        root = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
        if not root.is_absolute():
            root = Path.home() / ".local/share"
    return root / "simple-custom-dg-lab-server" / "waves.json"


class WaveStore:
    def __init__(self):
        self.path = wave_file()
        builtins = Library.model_validate_json((EDITOR / "defaults.json").read_bytes())
        self.base = builtins.items
        self.sources = builtins.sources
        self.projects = []
        self.events = set()
        config = os.getenv("DGLAB_WAVE_PROJECTS")
        path = Path(config).expanduser() if config else self.path.with_name("wave-projects.json")
        if config or path.is_file():
            if path.stat().st_size > MAX_FILE:
                raise ValueError("Project configuration is too large")
            for project in ProjectConfig.model_validate_json(path.read_bytes()).projects:
                self.base.update(project.items)
                self.sources.update(project.sources)
                self.events.update(project.events)
                self.projects.append(project.model_dump(include={"id", "name", "events"}))

    def validate(self, lib):
        for event, key in lib.bindings.items():
            name, separator, channel = event.partition(".")
            if (
                name not in self.events
                or (separator and channel not in ("A", "B"))
                or (key not in self.base and key not in lib.items)
            ):
                raise HTTPException(422, "Unknown project event, channel or wave")
        if any(not key.startswith("user-") and key not in self.base for key in lib.items):
            raise HTTPException(422, "Unknown built-in ID")

    def read(self):
        return self._load(self.path) if self.path.exists() else Library()

    def import_file(self, source: Path):
        # Explicit, validated import only. An existing destination is never overwritten.
        lib = self._load(source)
        lib.revision = ""
        return self.save(lib, create_only=True)

    def _load(self, path):
        try:
            if path.stat().st_size > MAX_FILE:
                raise ValueError
            lib = Library.model_validate_json(path.read_bytes())
            self.validate(lib)
            return lib
        except (OSError, ValueError, ValidationError) as exc:
            raise HTTPException(409, "Invalid or unavailable waveform file") from exc

    def save(self, lib, *, create_only=False):
        self.validate(lib)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = self.path.with_name(self.path.name + ".lock")
        acquired = False
        try:
            with lock.open("xb"):
                acquired = True
                temp = None
                try:
                    if create_only and self.path.exists():
                        raise HTTPException(409, "Wave library already exists")
                    if lib.revision != self.read().revision:
                        raise HTTPException(409, "Library changed. Reload before saving.")
                    lib.revision = uuid4().hex
                    payload = lib.model_dump_json(exclude_none=True).encode()
                    if len(payload) > MAX_FILE:
                        raise HTTPException(413, "Library too large")
                    with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as f:
                        temp = Path(f.name)
                        f.write(payload)
                    temp.replace(self.path)
                finally:
                    if temp:
                        temp.unlink(missing_ok=True)
        except FileExistsError as exc:
            raise HTTPException(409, "Library busy") from exc
        finally:
            # Only the writer that created the lock may release it.
            if acquired:
                lock.unlink(missing_ok=True)
        return lib

    def resolve(self, cmd):
        lib = self.read()
        wave = lib.items.get(cmd.id) or self.base.get(cmd.id)
        if wave is None:
            raise HTTPException(404, "Wave not found")
        raw = [
            f[:8] + bytes(n * cmd.scale // 100 for n in bytes.fromhex(f[8:])).hex().upper()
            for f in wave.raw
        ]
        return Pulse(channel=cmd.channel, pulse=raw, immediate=cmd.immediate)


def install(app, selected, execute, select):
    store = WaveStore()

    @app.get("/waves", response_class=HTMLResponse, include_in_schema=False)
    async def editor():
        return (EDITOR / "index.html").read_text(encoding="utf-8")

    @app.get("/api/waves")
    def read():
        return {
            "base": store.base,
            "sources": store.sources,
            "library": store.read(),
            "projects": store.projects,
            "service": True,
        }

    @app.get("/api/waves/{wave_id}")
    def export(wave_id: Key) -> Wave:
        wave = store.read().items.get(wave_id) or store.base.get(wave_id)
        if wave is None:
            raise HTTPException(404, "Wave not found")
        return wave

    @app.put("/api/waves")
    def save(lib: Library, request: Request):
        if request.headers.get("X-Wave-Edit") != "1":
            raise HTTPException(403, "Missing editor header")
        return store.save(lib)

    @app.post("/dungeon_lab_saved_pulse_message")
    async def saved(cmd: SavedWave, target=selected, wait: bool = False):
        binding = target[1]["bindingId"]
        pulse = await asyncio.to_thread(store.resolve, cmd)
        # Disk I/O can overlap a stop or rebind. Never carry a stale selection across it.
        return await execute(await select(bindingId=binding), pulse, wait)
