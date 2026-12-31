# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
"""`skydive-agent serve`: Ariel's brain, as the app starts it."""
from __future__ import annotations

import argparse
import os
import sys

from . import logs
from .config import LOG, load_config


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="skydive-agent")
    serve = parser.add_subparsers(dest="cmd", required=True).add_parser("serve", help="Start the brain")
    serve.add_argument("--config", default="config.toml")
    serve.add_argument("--host")
    serve.add_argument("--port", type=int)
    serve.add_argument("--dry-run", action="store_true", help="Do nothing on the Mac")
    args = parser.parse_args(argv)

    print(f"[Ariel] starting (pid={os.getpid()}, python={sys.version.split()[0]})", flush=True)
    import uvicorn

    from .api.security import is_this_mac
    from .api.server import create_app
    cfg = load_config(args.config)
    logs.keep(LOG, cfg.context.keep_text_days)
    cfg.server.host, cfg.server.port = args.host or cfg.server.host, args.port or cfg.server.port
    cfg.agent.dry_run = cfg.agent.dry_run or args.dry_run
    if not is_this_mac(cfg.server.host):
        sys.exit(f"[Ariel] {cfg.server.host} is not this Mac. The API has no login: whoever reaches it can control this computer. Use 127.0.0.1.")
    uvicorn.run(create_app(cfg), host=cfg.server.host, port=cfg.server.port, ws_per_message_deflate=False)  # screenshots are JPEGs already


if __name__ == "__main__":
    main()
