import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn

from config import BASE, load_settings
from relay import MAX_BYTES
from server import create_app


def main():
    settings = load_settings(Path(os.environ.get("DGLAB_CONFIG", BASE / "config.toml")))
    if "--managed" in sys.argv:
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

    if "--managed" in sys.argv:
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
