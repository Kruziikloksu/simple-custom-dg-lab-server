"""Generate defaults for both hosts. Event rows preserve the Mod's 25 ms samples at full scale."""

import json
from pathlib import Path

from presets import preset_wave_data_dict
from pulse import compile_sections, parse_preset


def game(name, values):
    frequencies = []
    levels = []
    for code, amp in values:
        frequencies.extend([code if code <= 100 else 100 + (code - 100) * 5] * 4)
        levels.extend(amp if isinstance(amp, list) else [amp] * 4)
    return {
        "name": name,
        "rest": 0,
        "sections": [
            {
                "mode": 0,
                "step": 25,
                "duration": len(levels) * 25,
                "start": frequencies[0],
                "end": frequencies[-1],
                "points": levels,
                "frequencies": frequencies,
            }
        ],
    }


def generate():
    defaults = {
        f"preset-{i}": {"name": name, **parse_preset(text)}
        for i, (name, text) in enumerate(preset_wave_data_dict.items())
    }
    events = {
        "Damage": game("轻伤", [(68, 100)]),
        "Damage20": game("受伤 · 20 HP", [(92, 100), (96, 97)]),
        "Damage45": game("重伤 · 45 HP", [(112, 100), (116, 97)]),
        "Death": game("死亡", [(10 + 5 * (i % 3), 100 - 2 * i) for i in range(30)]),
        "Melee": game("近战", [(18, [90, 100, 100, 94])]),
        "Shoot": game("射击", [(15, 100)]),
        "Jump": game("跳跃", [(12, [82, 92, 100, 88])]),
        "Blocked": game("攻击被挡", [(12, [100, 92, 88, 84])]),
        "Parried": game("拳击被挡", [(10 + 5 * (i % 2), 100 - 4 * i) for i in range(10)]),
        "Throw": game("投掷", [(15, [78, 92, 100, 86])]),
        "Pickup": game("拾取", [(10, 100)]),
        "Kill": game("击杀", [(20, [80, 100, 92, 86])]),
    }
    defaults.update({"game-" + k: v for k, v in events.items()})
    # SDK entries are authoritative. Extra editor metadata is optional.
    items = json.loads((Path(__file__).parent / "editor/sdk-waves.json").read_text(encoding="utf8"))
    for key, source in defaults.items():
        cn = source.pop("name")
        raw = list(compile_sections(**source))
        if key in items:
            if items[key]["raw"] != raw or items[key]["label"]["cn"] != cn:
                raise ValueError(f"Editor source differs from SDK entry {key}")
        else:
            items[key] = {"label": {"cn": cn, "en": key[5:]}, "raw": raw}
    return {"items": items, "sources": defaults}


if __name__ == "__main__":
    path = Path(__file__).parent / "editor/defaults.json"
    path.write_text(
        json.dumps(generate(), ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
        newline="\n",
    )
