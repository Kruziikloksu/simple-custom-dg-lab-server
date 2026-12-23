const { chromium } = require("playwright-core"),
  cp = require("child_process"),
  fs = require("fs"),
  assert = require("assert");
async function run(extended) {
  const dir = fs.mkdtempSync(require("os").tmpdir() + "/dglab-editor");
  fs.writeFileSync(dir + "/config.toml", '[Misc]\nHOST="127.0.0.1"\nPORT=35483\nSHOW_QR=false\n');
  const child = cp.spawn("dist/simple-custom-dg-lab-server.exe", ["--managed"], {
    windowsHide: true,
    env: {
      ...process.env,
      DGLAB_CONFIG: dir + "/config.toml",
      DGLAB_WAVE_FILE: dir + "/waves.json",
      DGLAB_WAVE_PROJECTS: extended ? require("path").resolve("example/wave-projects.json") : "",
      DGLAB_HTTP_TOKEN: "testing",
    },
    stdio: ["pipe", "inherit", "inherit"],
  });
  let b;
  try {
    b = await chromium.launch({ channel: "msedge", headless: true });
    const p = await b.newPage({ viewport: { width: 1320, height: 900 } });
    p.setDefaultTimeout(3000);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("console", (m) => console.log(m.text()));
    for (let i = 0; i < 20; i++) {
      try {
        await p.goto("http://127.0.0.1:35483/waves#testing");
        break;
      } catch {
        await p.waitForTimeout(300);
      }
    }
    await p.waitForSelector("#library button");
    assert.equal(await p.locator("#library button").count(),extended ? 65 : 64);
    assert.equal(await p.isVisible("#projectPanel"),extended);
    if (extended) {
      await p.selectOption("#project","timer");
      assert.equal(await p.locator("#routes button").textContent(),"计时提示");
      await p.selectOption("#project","studio");
    }
    for (const [label, count] of [
      ["郊狼 · Coyote", 24],
      ["负鼠 · Opossum", 20],
      ["豹走棒 · Leoprage Wand", 20],
    ]) {
      await p.fill("#search", label.split(" · ")[1]);
      assert.equal(await p.locator("#library button").count(), count);
      assert.equal(await p.locator("#library h4").textContent(), label + "  " + count);
    }
    await p.fill("#search", "");
    assert(
      await p.evaluate(() =>
        Object.values(base).every((w) => JSON.stringify(compile(w).frames) === JSON.stringify(w.frames)),
      ),
    );
    const presets = JSON.parse(
      cp.execFileSync(
        ".venv/Scripts/python.exe",
        [
          "-c",
          "import json,sys;sys.path.insert(0,'src');from presets import preset_wave_data_dict as presets;print(json.dumps(list(presets.values())))",
        ],
        { encoding: "utf8" },
      ),
    );
    assert(
      await p.evaluate(
        (rows) =>
          rows.every(
            (line, i) =>
              JSON.stringify(compile(parse(line)).frames) === JSON.stringify(base["preset-" + i].frames),
          ),
        presets,
      ),
    );
    await p.click("#add");
    await p.fill("#name", "海风");
    await p.selectOption("#mode", "3");
    await p.fill("#end", "200");
    await p.press("#end", "Tab");
    assert.equal(await p.locator("#library button").count(), extended ? 66 : 65);
    if (extended) {
      await p.selectOption("#routeChannel", "B");
      await p.click("#routes button");
    }
    const q = await p.locator("#plot").boundingBox();
    await p.mouse.move(q.x + q.width / 2, q.y + 90);
    await p.mouse.down();
    await p.mouse.move(q.x + q.width / 2, q.y + 60);
    await p.mouse.up();
    await p.click("#save");
    await p.waitForFunction(() => !saving && !dirty);
    assert(fs.existsSync(dir + "/waves.json"));
    const bindings = JSON.parse(fs.readFileSync(dir + "/waves.json", "utf8")).bindings;
    if (extended) assert(bindings["Intro.B"] && !bindings["Intro.A"]);
    else assert.deepStrictEqual(bindings, {});
    await p.reload();
    await p.waitForSelector("#library button");
    assert.equal(await p.inputValue("#name"), "海风");
    await p.evaluate(() => window.scrollTo(0, 0));
    await p.waitForTimeout(250);
    if (process.env.EDITOR_SCREENSHOT) await p.screenshot({ path: process.env.EDITOR_SCREENSHOT });
    await p.click("#import");
    await p.fill("#text", '["0A0F106401020304"]');
    await p.click("#confirm");
    await p.click("#save");
    await p.waitForFunction(() => !saving && !dirty);
    assert.equal(await p.evaluate(() => preview.frames[0]), "0A0F106401020304");
    await p.click("#import");
    await p.fill("#text", "Dungeonlab+pulse:0,1,8=0,20,0,1,1/0.00-1,100.00-1");
    await p.click("#confirm");
    assert.deepStrictEqual(await p.evaluate(() => preview.frames), ["0A0A0A0A00000000", "0A0A0A0A64646464"]);
    await p.click("#export");
    const sdk = JSON.parse(await p.inputValue("#text"));
    assert.deepEqual(Object.keys(sdk), ["label", "raw"]);
    assert.equal(sdk.raw.length, 2);
    await p.click("#format");
    const project = JSON.parse(await p.inputValue("#text"));
    assert.equal(project.editor.sections[0].step, 100);
    await p.click("#cancel");
    assert(
      await p.evaluate(
        (obj) => JSON.stringify(compile(parse(JSON.stringify(obj))).frames) === JSON.stringify(obj.raw),
        sdk,
      ),
    );
    await p.click("#appendSection");
    await p.click("#save");
    await p.waitForFunction(() => !saving && !dirty);
    await p.click('#library button[title="呼吸"]');
    await p.click("#ramp");
    await p.click("#save");
    await p.waitForFunction(() => !saving && !dirty);
    p.on("dialog", (d) => d.accept());
    await p.click("#restore");
    await p.waitForFunction(() => !saving && !lib.items["preset-0"]);
    assert.deepEqual(errors, []);
    console.log(extended ? "project roundtrip OK" : "standalone roundtrip OK");
  } finally {
    child.stdin.end();
    if (b) await b.close();
    if (child.exitCode === null) await require("node:events").once(child, "exit");
    for (const file of ["waves.json", "config.toml"])
      if (fs.existsSync(dir + "/" + file)) fs.unlinkSync(dir + "/" + file);
    fs.rmdirSync(dir);
  }
}
run(false).then(() => run(true)).catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
