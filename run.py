#!/usr/bin/env python3
from __future__ import annotations

import argparse
import logging
from pathlib import Path

import uvicorn

from backend.config import load_config
from backend.server import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="PureStream — Bit-Perfect Hi-Fi Streamer")
    parser.add_argument("--config", type=Path, default=None, help="Elérési út config.json fájlhoz")
    parser.add_argument("--host", type=str, default=None, help="Hallgatózási cím (pl. 0.0.0.0)")
    parser.add_argument("--port", type=int, default=None, help="Port szám (alapértelmezett: 8080)")
    parser.add_argument("--demo", action="store_true", help="Demo mód (MPD nélkül, beépített hi-res katalógussal)")
    parser.add_argument("--music-dir", type=str, default=None, help="Helyi FLAC/zene mappa (demo módban is beolvassa)")
    parser.add_argument("--mpd-host", type=str, default=None, help="MPD szerver cím")
    parser.add_argument("--mpd-port", type=int, default=None, help="MPD port")
    parser.add_argument("--data-dir", type=str, default=None, help="SQLite és borító cache mappa")
    parser.add_argument("--log-level", type=str, default="info", help="Naplózási szint")
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    cfg = load_config(args.config)
    if args.host is not None:
        cfg.host = args.host
    if args.port is not None:
        cfg.port = args.port
    if args.demo:
        cfg.demo_mode = True
    if args.music_dir is not None:
        cfg.music_dir = args.music_dir
    if args.mpd_host is not None:
        cfg.mpd_host = args.mpd_host
    if args.mpd_port is not None:
        cfg.mpd_port = args.mpd_port
    if args.data_dir is not None:
        cfg.data_dir = args.data_dir

    app = create_app(cfg)
    mode_label = "DEMO MÓD" if cfg.demo_mode else f"MPD {cfg.mpd_host}:{cfg.mpd_port}"
    logging.getLogger("purestream").info(
        "PureStream indul → http://%s:%d (%s)", cfg.host, cfg.port, mode_label
    )
    uvicorn.run(
        app,
        host=cfg.host,
        port=cfg.port,
        log_level=args.log_level.lower(),
        ws_ping_interval=20.0,
        ws_ping_timeout=20.0,
    )


if __name__ == "__main__":
    main()
