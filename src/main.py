import argparse
import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn
from fastapi import HTTPException

from config import BASE, load_settings
from relay import MAX_BYTES
from server import create_app
from wave_library import WaveStore, wave_file


def main():
    parser = argparse.ArgumentParser(description="DG-LAB V3/V4 relay")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--managed", action="store_true", help=argparse.SUPPRESS)
    actions.add_argument(
        "--wave-path", action="store_true", help="Print the active waveform library path"
    )
    actions.add_argument(
        "--import-waves", type=Path, metavar="FILE", help="Import into an empty data directory"
    )
    args = parser.parse_args()
    if args.wave_path:
        print(wave_file())
        return
    if args.import_waves:
        try:
            WaveStore().import_file(args.import_waves)
        except (OSError, HTTPException) as exc:
            parser.error(str(exc))
        print(f"Imported wave library to {wave_file()}")
        return

    settings = load_settings(Path(os.environ.get("DGLAB_CONFIG", BASE / "config.toml")))
    if args.managed:
        settings = type(settings).model_validate(
            {
                **settings.model_dump(),
                "SHOW_QR": False,
                "PORT": int(os.environ.get("DGLAB_PORT", settings.PORT)),
            }
        )
    if settings.LOG_TO_FILE:
        handler = RotatingFileHandler(
            BASE / "server.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        logging.basicConfig(level=logging.INFO, handlers=[logging.StreamHandler(), handler])
    # Uvicorn's access logs include WebSocket pairing IDs.
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(settings),
            host=settings.HOST,
            port=settings.PORT,
            ws="websockets-sansio",
            ws_max_size=MAX_BYTES,
            access_log=False,
            log_level="warning",
            proxy_headers=False,
            timeout_graceful_shutdown=3,
        )
    )

    if args.managed:
        # Only the process that launched this copy owns the write end.
        def watch_parent():
            try:
                sys.stdin.buffer.read(1)
            finally:
                server.should_exit = True

        threading.Thread(target=watch_parent, daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
