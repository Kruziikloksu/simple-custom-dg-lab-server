"""Generate the device library and check editable sources against the SDK."""

import json
from pathlib import Path

from presets import preset_wave_data_dict
from pulse import compile_sections, parse_preset


def generate():
    defaults = {
        f"preset-{i}": {"name": name, **parse_preset(text)}
        for i, (name, text) in enumerate(preset_wave_data_dict.items())
    }
    # SDK entries are authoritative. Extra editor metadata is optional.
    items = json.loads((Path(__file__).parent / "editor/sdk-waves.json").read_text(encoding="utf8"))
    for key, source in defaults.items():
        cn = source.pop("name")
        raw = list(compile_sections(**source))
        if items[key]["raw"] != raw or items[key]["label"]["cn"] != cn:
            raise ValueError(f"Editor source differs from SDK entry {key}")
    return {"items": items, "sources": defaults}


if __name__ == "__main__":
    path = Path(__file__).parent / "editor/defaults.json"
    path.write_text(
        json.dumps(generate(), ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
        newline="\n",
    )
