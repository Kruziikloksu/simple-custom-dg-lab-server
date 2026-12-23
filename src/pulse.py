"""Convert exported .pulse sections to 100 ms Coyote frames."""

import itertools
import json
import re
from functools import lru_cache
from math import ceil, floor

MAX_FRAMES = 3000


def frames(value: str | list) -> list[str]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except RecursionError as exc:
            raise ValueError("Invalid pulse array") from exc
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_FRAMES:
        raise ValueError("Expected 1–3000 frames")
    for frame in value:
        if not isinstance(frame, str) or not re.fullmatch("[0-9A-Fa-f]{16}", frame):
            raise ValueError("Expected 16 hex characters per frame")
        data = bytes.fromhex(frame)
        if min(data[:4]) < 10 or max(data[:4]) > 240 or max(data[4:]) > 100:
            raise ValueError("Invalid Coyote frequency or amplitude")
    return value


def slider(step, segments):
    for start, base, slope in reversed(segments):
        if step >= start:
            return floor(base + (step - start) * slope)
    raise ValueError("Negative slider")


def frequency(step):
    if step > 83:
        raise ValueError("Invalid frequency")
    return slider(
        step,
        [
            (0, 10, 1),
            (40, 50, 2),
            (55, 80, 5),
            (59, 100, 10),
            (69, 200, 100 / 3),
            (75, 400, 50),
            (79, 600, 100),
        ],
    )


def duration_ticks(step):
    if step > 99:
        raise ValueError("Invalid duration")
    return slider(
        step,
        [
            (0, 1, 1),
            (49, 50, 2),
            (64, 80, 5),
            (68, 100, 10),
            (78, 200, 100 / 3),
            (84, 400, 50),
            (88, 600, 100),
            (92, 1000, 200),
            (97, 2000, 500),
        ],
    )


def encode_frequency(value):
    if value <= 100:
        return value
    if value <= 600:
        return 100 + (value - 100) // 5
    return 200 + (value - 600) // 10


def interpolate(points):
    """None is an unlocked point. Keep the nearest anchor outside the anchor range."""
    fixed = [i for i, x in enumerate(points) if x is not None]
    if not fixed:
        return [0] * len(points)
    first, last = fixed[0], fixed[-1]
    filled = list(points)
    filled[:first] = [points[first]] * first
    filled[last:] = [points[last]] * (len(points) - last)
    for left, right in itertools.pairwise(fixed):
        for i in range(left + 1, right):
            filled[i] = points[left] + (points[right] - points[left]) * (i - left) / (right - left)
    return [floor(value) for value in filled]


def compile_sections(sections, rest):
    samples = []
    for section in sections:
        wave = interpolate(section["points"])
        span = section["step"] // 25
        cycle = len(wave) * span
        repeat = ceil(section["duration"] / (cycle * 25))
        count = repeat * cycle
        if len(samples) + count > MAX_FRAMES * 4:
            raise ValueError("Waveform exceeds 300 seconds")
        low, high, mode = section["start"], section["end"], section["mode"]
        for i in range(count):
            point = (i // span) % len(wave)
            if mode == 0:
                freq = section["frequencies"][point]
            else:
                # SDK 1.0.8 reference frames hold the period for an entire editor point.
                # A section ramp shares its boundary period across adjacent pulse units.
                turn, edge = i // cycle, len(wave) - 1
                if mode == 2 and edge:
                    index, intervals = turn * edge + point, repeat * edge
                elif mode == 3:
                    index, intervals = point, edge
                elif mode in (2, 4):
                    index, intervals = turn, repeat - 1
                else:
                    index, intervals = 0, 1
                freq = low + (high - low) * index // max(intervals, 1)
            samples.append((encode_frequency(freq), wave[point]))
    if not samples or len(samples) + rest // 25 > MAX_FRAMES * 4:
        raise ValueError("Empty or oversized waveform")
    samples.extend([(10, 0)] * (rest // 25))
    samples.extend([(10, 0)] * (-len(samples) % 4))
    result = []
    for i in range(0, len(samples), 4):
        freq, amplitude = zip(*samples[i : i + 4])
        result.append(bytes(freq + amplitude).hex().upper())
    return tuple(result)


def parse_preset(preset: str):
    if not preset.startswith("Dungeonlab+pulse:") or len(preset) > 32768:
        raise ValueError("Invalid pulse header")
    header, body = preset.strip().removeprefix("Dungeonlab+pulse:").split("=")
    if not re.fullmatch(r"[0-9]+,[0-9]+,[0-9]+", header):
        raise ValueError("Invalid header fields")
    # The third value is undocumented. Do not infer or send device settings from it.
    rest, speed, _ = map(int, header.split(","))
    if not 0 <= rest <= 1000 or speed not in (1, 2, 4):
        raise ValueError("Invalid speed or rest")
    sections = []
    for part in body.split("+section+"):
        config, text = part.split("/")
        if not re.fullmatch(r"[0-9]+(?:,[0-9]+){4}", config):
            raise ValueError("Invalid section fields")
        start, end, time_step, gradient, active = map(int, config.split(","))
        if active == 0:
            continue
        if active != 1 or gradient not in (1, 2, 3, 4) or len(sections) >= 3:
            raise ValueError("Invalid section")
        points, stored = [], []
        for item in text.split(","):
            if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?-[01]", item):
                raise ValueError("Invalid point format")
            height, anchor = item.split("-")
            level = float(height)
            if not 0 <= level <= 100 or anchor not in ("0", "1"):
                raise ValueError("Invalid point")
            stored.append(level)
            points.append(level if anchor == "1" else None)
        # Some exports have materialized levels inconsistent with their anchors.
        # In that case pin the imported levels instead of silently changing the waveform.
        if interpolate(points) != [floor(v) for v in stored]:
            points = stored
        sections.append(
            {
                "points": points,
                "step": 100 // speed,
                "start": frequency(start),
                "end": frequency(end),
                "duration": 100 * duration_ticks(time_step),
                "mode": gradient,
            }
        )
    if not sections:
        raise ValueError("Empty preset")
    return {"sections": sections, "rest": rest * 10}


@lru_cache(maxsize=32)
def preset_frames(preset: str) -> tuple[str, ...]:
    return compile_sections(**parse_preset(preset))
