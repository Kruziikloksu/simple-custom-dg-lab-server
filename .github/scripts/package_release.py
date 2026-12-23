"""Run from a clean checkout of the release tag, inside a dedicated venv."""

import hashlib
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import sysconfig
import tarfile
import tempfile
import time
from importlib import metadata
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

NAME = "simple-custom-dg-lab-server"


def write_notices(directory):
    license_file = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    if license_file.is_file():
        python_license = license_file.read_text(encoding="utf-8")
    else:
        url = f"https://raw.githubusercontent.com/python/cpython/v{platform.python_version()}/LICENSE"
        with urlopen(url, timeout=30) as response:
            python_license = response.read().decode()
    notices = [f"CPython {platform.python_version()}", python_license]
    for package in sorted(metadata.distributions(), key=lambda item: item.name.lower()):
        notices.append(f"\n{'=' * 64}\n{package.name} {package.version}")
        for entry in package.files or ():
            if entry.name.lower().startswith(("licen", "copying", "notice", "copyright")):
                path = entry.locate()
                if path.is_file() and path.suffix.lower() not in {".py", ".pyc"}:
                    notices.append(path.read_text(encoding="utf-8", errors="replace"))
    (directory / "LICENSES.txt").write_text("\n".join(notices), encoding="utf-8")


def smoke_test(executable, work):
    # Exercise the frozen program outside the source tree and never broadcast a pairing code.
    waves = work / "waves.json"
    config = work / "test.toml"
    config.write_text('[Misc]\nHOST = "127.0.0.1"\nSHOW_QR = false\n', encoding="utf-8")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, DGLAB_WAVE_FILE=str(waves), DGLAB_CONFIG=str(config), DGLAB_PORT=str(port))
    env.pop("DGLAB_HTTP_TOKEN", None)
    output = subprocess.check_output(
        [executable, "--wave-path"], cwd=work, env=env, text=True, timeout=60
    )
    assert output.strip() == str(waves), output

    def get(path):
        with urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as response:
            return response.read()

    with subprocess.Popen(
        [executable, "--managed"],
        cwd=work,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
    ) as process:
        try:
            deadline = time.monotonic() + 60
            while True:
                try:
                    page = get("/waves")
                    break
                except URLError:
                    if process.poll() is not None or time.monotonic() >= deadline:
                        raise
                    time.sleep(0.25)
            assert "波形工作台" in page.decode()
            data = json.loads(get("/api/waves"))
            assert data["service"] and data["base"]
            for version in ("v3", "v4"):
                assert get(f"/dungeon_lab_temp_client_qr.png?protocol={version}").startswith(b"\x89PNG")
        finally:
            try:
                process.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                raise
        assert process.returncode == 0, process.returncode
    print("PASS: extracted CLI, editor, waveform library, V3/V4 QR and graceful shutdown")


def main():
    tag = os.environ["RELEASE_TAG"]
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("Expected a vX.Y.Z release tag")
    system = {"Linux": "linux", "Darwin": "macos", "Windows": "windows"}[platform.system()]
    cpu = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64", "aarch64": "arm64"}[platform.machine().lower()]
    target = f"{system}-{cpu}"
    if target != os.environ["TARGET"]:
        raise RuntimeError(f"Unexpected host architecture: {target}")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    print(f"Building {tag} at {commit} on {target}", flush=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--onefile",
            "--console",
            "--noupx",
            "--log-level",
            "WARN",
            "--add-data",
            "src/editor:editor",
            "--name",
            NAME,
            "--exclude-module",
            "pytest",
            "--exclude-module",
            "httpx2",
            "--exclude-module",
            "httpx",
            "src/main.py",
        ],
        check=True,
    )
    package_binary(tag, target, commit)


def package_binary(tag, target, commit, notices=None):
    base = f"{NAME}-{tag}-{target}"
    package = Path("build") / base
    package.mkdir(parents=True)
    windows = target.startswith("windows-")
    filename = NAME + ".exe" if windows else NAME
    binary = package / filename
    shutil.copy2(Path("dist") / filename, binary)
    if not windows:
        subprocess.run(["file", binary], check=True)
    if target.startswith("macos-"):
        subprocess.run(["codesign", "--verify", "--verbose", binary], check=True)
    for filename in (
        "README.md",
        "LICENSE",
        "LICENSE-MIT-legacy.txt",
        "LICENSING.md",
        "src/editor/SDK-LICENSE.txt",
    ):
        shutil.copy2(filename, package)
    if notices is None:
        write_notices(package)
    else:
        shutil.copy2(notices, package / "LICENSES.txt")
    (package / "BUILD.txt").write_text(
        f"{tag} {target}\nSource: https://github.com/Kruziikloksu/{NAME}/tree/{commit}\n"
        f"Build: https://github.com/Kruziikloksu/{NAME}/tree/{os.environ['GITHUB_SHA']}/.github\n"
        f"Python {platform.python_version()}\n"
        + subprocess.check_output([sys.executable, "-m", "pip", "freeze"], text=True),
        encoding="utf-8",
    )
    launch = f"双击 {binary.name} 或在 PowerShell 运行 .\\{binary.name}" if windows else f"运行 ./{NAME}"
    (package / "START.txt").write_text(
        f"{base}\n\n进入解压后的目录，{launch}。\n"
        "启动后访问 http://127.0.0.1:24800/waves 。按 Ctrl+C 退出。\n"
        "配置文件 config.toml 首次运行时在可执行文件旁创建。请使用可写目录。\n"
        "默认监听 0.0.0.0:24800，请仅在可信网络使用。请先阅读 LICENSING.md。\n",
        encoding="utf-8",
    )
    archive = Path("dist") / f"{base}.tar.gz"
    with tarfile.open(archive, "w:gz", compresslevel=2) as tar:
        tar.add(package, arcname=base)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        with tarfile.open(archive) as tar:
            tar.extractall(work, filter="data")
        smoke_test(work / base / binary.name, work)
    print(hashlib.sha256(archive.read_bytes()).hexdigest(), archive.name)


if __name__ == "__main__":
    main()
