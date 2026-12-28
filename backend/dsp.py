from __future__ import annotations

import asyncio
import logging
import platform
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .db import Database

log = logging.getLogger("purestream.dsp")

DSP_PRESETS: dict[str, dict[str, Any]] = {
    "pure_direct": {
        "name": "Pure Direct (Flat)",
        "enabled": False,
        "preamp_db": 0.0,
        "balance": 0.0,
        "bands": [
            {"id": 1, "type": "LSC", "freq": 80, "gain_db": 0.0, "q": 0.71, "enabled": True},
            {"id": 2, "type": "PK", "freq": 250, "gain_db": 0.0, "q": 1.2, "enabled": True},
            {"id": 3, "type": "PK", "freq": 1000, "gain_db": 0.0, "q": 1.0, "enabled": True},
            {"id": 4, "type": "PK", "freq": 3500, "gain_db": 0.0, "q": 1.2, "enabled": True},
            {"id": 5, "type": "HSC", "freq": 10000, "gain_db": 0.0, "q": 0.71, "enabled": True},
        ],
    },
    "warm_tube": {
        "name": "Warm Tube",
        "enabled": True,
        "preamp_db": -2.0,
        "balance": 0.0,
        "bands": [
            {"id": 1, "type": "LSC", "freq": 90, "gain_db": 1.8, "q": 0.71, "enabled": True},
            {"id": 2, "type": "PK", "freq": 280, "gain_db": 0.8, "q": 1.1, "enabled": True},
            {"id": 3, "type": "PK", "freq": 1000, "gain_db": 0.0, "q": 1.0, "enabled": True},
            {"id": 4, "type": "PK", "freq": 3200, "gain_db": -0.3, "q": 1.2, "enabled": True},
            {"id": 5, "type": "HSC", "freq": 8000, "gain_db": -0.8, "q": 0.71, "enabled": True},
        ],
    },
    "room_55hz": {
        "name": "Room Correction (55 Hz Mode)",
        "enabled": True,
        "preamp_db": -1.0,
        "balance": 0.0,
        "bands": [
            {"id": 1, "type": "PK", "freq": 55, "gain_db": -5.0, "q": 4.5, "enabled": True},
            {"id": 2, "type": "PK", "freq": 112, "gain_db": -2.5, "q": 3.5, "enabled": True},
            {"id": 3, "type": "PK", "freq": 400, "gain_db": 0.0, "q": 1.0, "enabled": True},
            {"id": 4, "type": "PK", "freq": 2500, "gain_db": 0.5, "q": 1.4, "enabled": True},
            {"id": 5, "type": "HSC", "freq": 10000, "gain_db": 0.0, "q": 0.71, "enabled": True},
        ],
    },
    "night_loudness": {
        "name": "Night Loudness",
        "enabled": True,
        "preamp_db": -3.5,
        "balance": 0.0,
        "bands": [
            {"id": 1, "type": "LSC", "freq": 65, "gain_db": 3.5, "q": 0.71, "enabled": True},
            {"id": 2, "type": "PK", "freq": 250, "gain_db": 0.5, "q": 1.0, "enabled": True},
            {"id": 3, "type": "PK", "freq": 1200, "gain_db": -0.5, "q": 1.0, "enabled": True},
            {"id": 4, "type": "PK", "freq": 3500, "gain_db": 0.8, "q": 1.2, "enabled": True},
            {"id": 5, "type": "HSC", "freq": 10000, "gain_db": 2.0, "q": 0.71, "enabled": True},
        ],
    },
    "harman_hp": {
        "name": "Harman Headphone",
        "enabled": True,
        "preamp_db": -3.5,
        "balance": 0.0,
        "bands": [
            {"id": 1, "type": "LSC", "freq": 80, "gain_db": 3.0, "q": 0.71, "enabled": True},
            {"id": 2, "type": "PK", "freq": 250, "gain_db": -1.5, "q": 1.4, "enabled": True},
            {"id": 3, "type": "PK", "freq": 1000, "gain_db": 0.0, "q": 1.0, "enabled": True},
            {"id": 4, "type": "PK", "freq": 3200, "gain_db": 2.0, "q": 1.5, "enabled": True},
            {"id": 5, "type": "HSC", "freq": 10000, "gain_db": 0.5, "q": 0.71, "enabled": True},
        ],
    },
}

_PREAMP_RE = re.compile(r"Preamp:\s*([+-]?\d+(?:\.\d+)?)\s*dB", re.IGNORECASE)
_FILTER_RE = re.compile(
    r"Filter\s+\d+:\s*(ON|OFF)\s+(PK|LSC|HSC|LS|HS)\s+Fc\s+(\d+(?:\.\d+)?)\s*Hz\s+Gain\s*([+-]?\d+(?:\.\d+)?)\s*dB\s+Q\s*(\d+(?:\.\d+)?)",
    re.IGNORECASE,
)


def default_dsp_config() -> dict[str, Any]:
    base = DSP_PRESETS["pure_direct"]
    return {
        "enabled": False,
        "preset": "pure_direct",
        "preamp_db": base["preamp_db"],
        "balance": base["balance"],
        "bands": [dict(b) for b in base["bands"]],
    }


def parse_rew_filters(text: str) -> dict[str, Any]:
    """Parse standard Room EQ Wizard (REW) / AutoEQ filter export text."""
    preamp = 0.0
    mp = _PREAMP_RE.search(text or "")
    if mp:
        preamp = max(-18.0, min(6.0, float(mp.group(1))))

    bands: list[dict[str, Any]] = []
    for idx, m in enumerate(_FILTER_RE.finditer(text or ""), start=1):
        enabled = m.group(1).upper() == "ON"
        raw_type = m.group(2).upper()
        ftype = "LSC" if raw_type in ("LSC", "LS") else ("HSC" if raw_type in ("HSC", "HS") else "PK")
        freq = max(20, min(20000, int(round(float(m.group(3))))))
        gain = max(-12.0, min(12.0, round(float(m.group(4)), 1)))
        q = max(0.3, min(12.0, round(float(m.group(5)), 2)))
        bands.append(
            {
                "id": idx,
                "type": ftype,
                "freq": freq,
                "gain_db": gain,
                "q": q,
                "enabled": enabled,
            }
        )
        if len(bands) >= 10:
            break

    if not bands:
        raise ValueError("Nem található érvényes REW / AutoEQ szűrősor a szövegben.")

    return {
        "enabled": True,
        "preset": "custom",
        "preamp_db": round(preamp, 1),
        "balance": 0.0,
        "bands": bands,
    }


def _camilla_filter_type(ftype: str) -> str:
    if ftype == "LSC":
        return "Lowshelf"
    if ftype == "HSC":
        return "Highshelf"
    return "Peaking"


def build_camilladsp_yaml(cfg: dict[str, Any]) -> str:
    lines = [
        "# Generated by PureStream DSP Service",
        "devices:",
        "  samplerate: 96000",
        "  chunksize: 1024",
        "  capture:",
        "    type: Alsa",
        "    channels: 2",
        "    device: \"hw:Loopback,1,0\"",
        "    format: S32LE",
        "  playback:",
        "    type: Alsa",
        "    channels: 2",
        "    device: \"hw:0,0\"",
        "    format: S24LE",
        "filters:",
        "  preamp:",
        "    type: Gain",
        "    parameters:",
        f"      gain: {float(cfg.get('preamp_db') or 0.0):.2f}",
    ]
    filter_names = ["preamp"]
    for b in cfg.get("bands") or []:
        if not b.get("enabled", True):
            continue
        name = f"band_{b.get('id', len(filter_names))}"
        filter_names.append(name)
        lines.extend(
            [
                f"  {name}:",
                "    type: Biquad",
                "    parameters:",
                f"      type: {_camilla_filter_type(str(b.get('type') or 'PK'))}",
                f"      freq: {int(b.get('freq') or 1000)}",
                f"      gain: {float(b.get('gain_db') or 0.0):.2f}",
                f"      q: {float(b.get('q') or 1.0):.2f}",
            ]
        )
    lines.extend(["pipeline:"])
    if cfg.get("enabled"):
        lines.extend(
            [
                "  - type: Filter",
                "    channel: 0",
                f"    names: [{', '.join(filter_names)}]",
                "  - type: Filter",
                "    channel: 1",
                f"    names: [{', '.join(filter_names)}]",
            ]
        )
    return "\n".join(lines) + "\n"


class DSPService:
    """Manages Pure Direct / CamillaDSP parametric EQ state & REW filter imports."""

    def __init__(self, db: Database, data_dir: Path, demo_mode: bool = False) -> None:
        self.db = db
        self.data_dir = data_dir
        self.demo_mode = demo_mode
        self.yaml_path = data_dir / "camilladsp.yml"
        self._cache: dict[str, Any] = default_dsp_config()

    async def get_config(self) -> dict[str, Any]:
        stored = await self.db.get_setting("dsp_config", None)
        if isinstance(stored, dict) and isinstance(stored.get("bands"), list):
            self._cache = stored
        return self._cache

    def get_cached_summary(self) -> dict[str, Any]:
        cfg = self._cache
        enabled = bool(cfg.get("enabled") and cfg.get("preset") != "pure_direct")
        active_bands = len([b for b in (cfg.get("bands") or []) if b.get("enabled", True)])
        return {
            "enabled": enabled,
            "preset": str(cfg.get("preset") or "pure_direct"),
            "preamp_db": float(cfg.get("preamp_db") or 0.0),
            "balance": float(cfg.get("balance") or 0.0),
            "band_count": active_bands,
        }

    async def save_config(self, incoming: dict[str, Any]) -> dict[str, Any]:
        preset = str(incoming.get("preset") or "custom")
        if preset in DSP_PRESETS and incoming.get("apply_preset"):
            p = DSP_PRESETS[preset]
            cfg = {
                "enabled": bool(p["enabled"]),
                "preset": preset,
                "preamp_db": float(p["preamp_db"]),
                "balance": float(p["balance"]),
                "bands": [dict(b) for b in p["bands"]],
            }
        else:
            raw_bands = incoming.get("bands") if isinstance(incoming.get("bands"), list) else self._cache["bands"]
            bands: list[dict[str, Any]] = []
            for idx, b in enumerate(raw_bands[:10], start=1):
                if not isinstance(b, dict):
                    continue
                ft = str(b.get("type") or "PK").upper()
                if ft not in ("PK", "LSC", "HSC"):
                    ft = "PK"
                bands.append(
                    {
                        "id": int(b.get("id") or idx),
                        "type": ft,
                        "freq": max(20, min(20000, int(round(float(b.get("freq") or 1000))))),
                        "gain_db": max(-12.0, min(12.0, round(float(b.get("gain_db") or 0.0), 1))),
                        "q": max(0.3, min(12.0, round(float(b.get("q") or 1.0), 2))),
                        "enabled": bool(b.get("enabled", True)),
                    }
                )
            enabled = bool(incoming.get("enabled", False))
            if not enabled:
                preset = "pure_direct"
            elif preset == "pure_direct":
                preset = "custom"
            cfg = {
                "enabled": enabled,
                "preset": preset,
                "preamp_db": max(-18.0, min(6.0, round(float(incoming.get("preamp_db") or 0.0), 1))),
                "balance": max(-1.0, min(1.0, round(float(incoming.get("balance") or 0.0), 2))),
                "bands": bands,
            }

        self._cache = cfg
        await self.db.set_setting("dsp_config", cfg)
        await self._write_and_apply(cfg)
        return cfg

    async def _write_and_apply(self, cfg: dict[str, Any]) -> None:
        try:
            self.yaml_path.parent.mkdir(parents=True, exist_ok=True)
            self.yaml_path.write_text(build_camilladsp_yaml(cfg), encoding="utf-8")
        except Exception as exc:
            log.debug("Could not write CamillaDSP YAML: %s", exc)

        if not self.demo_mode and platform.system() == "Linux" and shutil.which("camilladsp"):
            try:
                await asyncio.to_thread(
                    subprocess.run,
                    ["sudo", "systemctl", "restart", "camilladsp"],
                    capture_output=True,
                    timeout=5,
                )
            except Exception as exc:
                log.debug("CamillaDSP reload skipped: %s", exc)

    def get_presets_info(self) -> list[dict[str, Any]]:
        return [{"id": k, "name": v["name"], "enabled": v["enabled"]} for k, v in DSP_PRESETS.items()]
