from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def default_theme_settings() -> dict[str, Any]:
    return {
        "theme": "retro-tube",
        "color_scheme": "dark",
        "accent": "#d9a441",
        "blur_strength": 48,
        "show_vu": True,
        "show_tech_badges": True,
        "radius": 14,
        "density": "comfortable",
        "bg_opacity": 42,
        "bg_blur": 0,
        "backgrounds": {},
    }


@dataclass
class AppConfig:
    host: str = "0.0.0.0"
    port: int = 8080
    mpd_host: str = "127.0.0.1"
    mpd_port: int = 6600
    music_dir: str = "/mnt/nas"
    data_dir: str = "./data"
    shairport_metadata_pipe: str = "/tmp/shairport-sync-metadata"
    mpd_fifo_path: str = "/tmp/mpd.fifo"
    demo_mode: bool = False
    bit_perfect_fixed_volume: bool = True
    pure_mode: bool = False
    audio_output_profile: str = "allo-digione"
    audio_alsa_device: str = ""
    language: str = "hu"
    airplay_mode: str = "airplay1"
    airplay_name: str = "PureStream"
    auto_split_cue: bool = False
    cue_delete_original: bool = False
    playlist_auto_volume: bool = True
    playlist_target_lufs: float = -18.0
    auto_rescan_enabled: bool = False
    auto_rescan_time: str = "03:00"
    scrobble_listenbrainz_token: str = ""
    scrobble_lastfm_api_key: str = ""
    scrobble_lastfm_api_secret: str = ""
    scrobble_lastfm_session_key: str = ""
    nas_mounts: list[dict[str, Any]] = field(default_factory=list)
    theme_defaults: dict[str, Any] = field(default_factory=default_theme_settings)

    def resolved_data_dir(self) -> Path:
        p = Path(self.data_dir)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        p.mkdir(parents=True, exist_ok=True)
        (p / "covers").mkdir(parents=True, exist_ok=True)
        (p / "artists").mkdir(parents=True, exist_ok=True)
        (p / "backgrounds").mkdir(parents=True, exist_ok=True)
        (p / "fir").mkdir(parents=True, exist_ok=True)
        return p

    def resolved_config_path(self) -> Path:
        return PROJECT_ROOT / "config.json"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def save(self, path: Path | None = None) -> None:
        target = path or self.resolved_config_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )


def load_config(config_path: Path | None = None) -> AppConfig:
    cfg = AppConfig()
    candidates = []
    if config_path is not None:
        candidates.append(config_path)
    else:
        candidates.extend([PROJECT_ROOT / "config.json", PROJECT_ROOT / "config.example.json"])

    raw: dict[str, Any] = {}
    for candidate in candidates:
        if candidate.exists():
            try:
                loaded = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    raw = loaded
                    break
            except Exception:
                continue

    if not raw:
        return cfg

    valid_fields = set(cfg.__dataclass_fields__.keys())
    for key, value in raw.items():
        if key not in valid_fields:
            continue
        if key == "theme_defaults" and isinstance(value, dict):
            merged = default_theme_settings()
            merged.update(value)
            setattr(cfg, key, merged)
        else:
            setattr(cfg, key, value)
    return cfg
