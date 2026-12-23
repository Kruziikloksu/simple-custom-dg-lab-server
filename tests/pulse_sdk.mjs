// Copy into a folder with dglab-kit@1.0.8 installed and run from the repository root.
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { COYOTE_WAVEFORMS, OVC_WAVEFORMS, PANTHER_WAVEFORMS } from "dglab-kit";

// Preserve 0..15 for users who have already assigned or edited these presets.
const first = [
  "BREATHING",
  "TIDE",
  "PULSATING",
  "QUICK_RUB",
  "GRADUALRUB",
  "HEARTBEAT",
  "COMPRESS",
  "RHYTHMIC",
  "GRAINY",
  "BOUNCY",
  "RIPPLE",
  "RAINFALL",
  "TEMPO_TAP",
  "SIGNAL",
  "TEASE_1",
  "TEASE_2",
];
const groups = {
  preset: [
    COYOTE_WAVEFORMS,
    [...first, "EXTRUSTION", "BUBBLE", "RHYTHM", "AIR_WAVES", "DANCE", "CLIMB", "SHADE", "PULSE"],
  ],
  ovc: [OVC_WAVEFORMS, Object.keys(OVC_WAVEFORMS)],
  panther: [PANTHER_WAVEFORMS, Object.keys(PANTHER_WAVEFORMS)],
};
const reference = {};
for (const [prefix, [group, keys]] of Object.entries(groups)) {
  assert.deepEqual(new Set(keys), new Set(Object.keys(group)));
  keys.forEach((name, i) => {
    reference[prefix + "-" + i] = group[name];
  });
}
const path = "src/editor/sdk-waves.json";
if (process.argv.includes("--update")) {
  writeFileSync(path, JSON.stringify(reference, null, 2) + "\n");
  writeFileSync(
    "src/editor/SDK-LICENSE.txt",
    readFileSync(new URL("./node_modules/dglab-kit/LICENSE", import.meta.url)),
  );
} else {
  assert.deepEqual(JSON.parse(readFileSync(path, "utf8")), reference);
  const defaults = JSON.parse(readFileSync("src/editor/defaults.json", "utf8"));
  let count = 0;
  for (const [id, entry] of Object.entries(reference)) {
    assert.deepEqual(defaults.items[id], entry, id);
    count += entry.raw.length;
  }
  console.log("dglab-kit:", Object.keys(reference).length, "presets,", count, "frames matched");
}
