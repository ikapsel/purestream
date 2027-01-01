from __future__ import annotations

import asyncio
import logging
import platform
import re
import secrets
import shutil
import struct
import subprocess
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from .db import Database

log = logging.getLogger("purestream.dsp")

MAX_FIR_BYTES = 16 * 1024 * 1024
ALLOWED_FIR_RATES = {44100, 48000, 88200, 96000, 176400, 192000}
_GUID_PCM = b"\x01\x00\x00\x00\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71"
_GUID_FLOAT = b"\x03\x00\x00\x00\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71"

# ISO 226 equal-loudness low-volume contour (independent 1-click toggle)
NIGHT_LOUDNESS_HEADROOM_DB = -4.5
NIGHT_LOUDNESS_BANDS: list[dict[str, Any]] = [
    {"id": "loudness_sub", "type": "LSC", "freq": 60, "gain_db": 4.0, "q": 0.65, "enabled": True},
    {"id": "loudness_warm", "type": "PK", "freq": 140, "gain_db": 1.5, "q": 0.80, "enabled": True},
    {"id": "loudness_air", "type": "HSC", "freq": 11000, "gain_db": 2.0, "q": 0.71, "enabled": True},
]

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


def default_fir_state() -> dict[str, Any]:
    return {"enabled": False, "active_id": "", "files": []}


def default_dsp_config() -> dict[str, Any]:
    base = DSP_PRESETS["pure_direct"]
    return {
        "enabled": False,
        "preset": "pure_direct",
        "preamp_db": base["preamp_db"],
        "balance": base["balance"],
        "night_loudness": False,
        "fir": default_fir_state(),
        "bands": [dict(b) for b in base["bands"]],
    }


def _normalize_fir_state(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return default_fir_state()
    files: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for item in raw.get("files") or []:
        if not isinstance(item, dict):
            continue
        fid = re.sub(r"[^a-zA-Z0-9_-]", "", str(item.get("id") or ""))
        if not fid or fid in seen_ids:
            continue
        seen_ids.add(fid)
        files.append(
            {
                "id": fid,
                "name": str(item.get("name") or f"{fid}.wav")[:120],
                "sample_rate": int(item.get("sample_rate") or 48000),
                "channels": int(item.get("channels") or 1),
                "bits_per_sample": int(item.get("bits_per_sample") or 32),
                "sample_format": str(item.get("sample_format") or "FLOAT32LE"),
                "taps": int(item.get("taps") or 0),
                "duration_ms": float(item.get("duration_ms") or 0.0),
                "pi3_warning": bool(item.get("pi3_warning", False)),
            }
        )
    active_id = str(raw.get("active_id") or "")
    if active_id not in seen_ids:
        active_id = files[0]["id"] if files else ""
    enabled = bool(raw.get("enabled", False)) and bool(active_id)
    return {"enabled": enabled, "active_id": active_id, "files": files}


def get_active_fir(cfg: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(cfg, dict):
        return None
    fir = cfg.get("fir")
    if not isinstance(fir, dict) or not fir.get("enabled"):
        return None
    active_id = str(fir.get("active_id") or "")
    if not active_id:
        return None
    for item in fir.get("files") or []:
        if isinstance(item, dict) and item.get("id") == active_id:
            return item
    return None


def is_dsp_active(cfg: dict[str, Any] | None) -> bool:
    if not isinstance(cfg, dict):
        return False
    eq_on = bool(cfg.get("enabled") and cfg.get("preset") != "pure_direct")
    loud_on = bool(cfg.get("night_loudness", False))
    fir_on = get_active_fir(cfg) is not None
    return eq_on or loud_on or fir_on


def parse_wav_fir_metadata(data: bytes) -> dict[str, Any]:
    """Validate and extract metadata from a PCM/IEEE-float WAV impulse response."""
    if not data or len(data) < 44:
        raise ValueError("A feltöltött fájl túl kicsi vagy nem érvényes WAV impulzusválasz.")
    if len(data) > MAX_FIR_BYTES:
        raise ValueError("A FIR .wav fájl túl nagy (maximum 16 MB).")
    if data[0:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("Csak szabványos RIFF/WAVE (.wav) FIR fájl tölthető fel.")

    pos = 12
    total_len = len(data)
    audio_format: int | None = None
    channels = 0
    sample_rate = 0
    bits_per_sample = 0
    block_align = 0
    sample_format = ""
    data_size: int | None = None

    while pos + 8 <= total_len:
        chunk_id = data[pos : pos + 4]
        chunk_size = struct.unpack_from("<I", data, pos + 4)[0]
        body_start = pos + 8
        body_end = min(total_len, body_start + chunk_size)

        if chunk_id == b"fmt ":
            if chunk_size < 16 or body_start + 16 > total_len:
                raise ValueError("Érvénytelen WAV fmt blokk.")
            raw_fmt, channels, sample_rate, _byte_rate, block_align, bits_per_sample = struct.unpack_from(
                "<HHIIHH", data, body_start
            )
            audio_format = raw_fmt
            if raw_fmt == 0xFFFE:
                if chunk_size < 40 or body_start + 40 > total_len:
                    raise ValueError("Hiányos WAVE_FORMAT_EXTENSIBLE fejléc.")
                sub_guid = data[body_start + 24 : body_start + 40]
                if sub_guid == _GUID_PCM:
                    audio_format = 1
                elif sub_guid == _GUID_FLOAT:
                    audio_format = 3
                else:
                    raise ValueError("Nem támogatott WAVE_FORMAT_EXTENSIBLE kódolás (csak PCM vagy Float).")
        elif chunk_id == b"data":
            data_size = max(0, body_end - body_start)

        pos = body_start + chunk_size + (chunk_size & 1)

    if audio_format is None or data_size is None:
        raise ValueError("A WAV fájlból hiányzik a fmt vagy data blokk.")

    if audio_format == 1:
        fmt_map = {16: "S16LE", 24: "S24LE", 32: "S32LE"}
        sample_format = fmt_map.get(bits_per_sample, "")
    elif audio_format == 3:
        fmt_map = {32: "FLOAT32LE", 64: "FLOAT64LE"}
        sample_format = fmt_map.get(bits_per_sample, "")
    else:
        raise ValueError(f"Nem támogatott WAV formátumkód: {audio_format} (csak PCM vagy IEEE Float).")

    if not sample_format:
        raise ValueError(f"Nem támogatott bitmélység: {bits_per_sample}-bit.")
    if channels not in (1, 2):
        raise ValueError(f"Csak monó (1) vagy sztereó (2) FIR fájl támogatott (találva: {channels}).")
    if sample_rate not in ALLOWED_FIR_RATES:
        raise ValueError(f"Nem támogatott mintavételi frekvencia: {sample_rate} Hz.")

    bytes_per_frame = block_align if block_align > 0 else channels * (bits_per_sample // 8)
    if bytes_per_frame <= 0:
        raise ValueError("Érvénytelen WAV frame méret.")
    taps = data_size // bytes_per_frame
    if taps < 8 or taps > 524288:
        raise ValueError(f"A FIR tap-szám tartományon kívül van: {taps} (8 – 524 288).")

    return {
        "sample_rate": int(sample_rate),
        "channels": int(channels),
        "bits_per_sample": int(bits_per_sample),
        "sample_format": sample_format,
        "taps": int(taps),
        "duration_ms": round((taps / sample_rate) * 1000.0, 1),
        "pi3_warning": bool(taps > 65536),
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


def detect_playback_alsa_device() -> str:
    """Detect real non-Loopback ALSA playback device from /etc/mpd.conf."""
    mpd_conf = Path("/etc/mpd.conf")
    if mpd_conf.exists():
        try:
            txt = mpd_conf.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r'^\s*device\s+"([^"]+)"', txt, re.MULTILINE):
                dev = m.group(1).strip()
                if dev and "loopback" not in dev.lower():
                    return dev
        except OSError:
            pass
    return "hw:CARD=sndallodigione,DEV=0"


def _camilla_filter_type(ftype: str) -> str:
    if ftype == "LSC":
        return "Lowshelf"
    if ftype == "HSC":
        return "Highshelf"
    return "Peaking"


def build_camilladsp_yaml(
    cfg: dict[str, Any],
    playback_device: str | None = None,
    fir_dir: Path | None = None,
    playback_format: str | None = None,
) -> str:
    dev = playback_device or detect_playback_alsa_device()
    if not playback_format:
        low_dev = dev.lower()
        if any(k in low_dev for k in ("digione", "wm8804", "digi")):
            playback_format = "S24LE"
        elif any(k in low_dev for k in ("headphones", "bcm2835", "hdmi")):
            playback_format = "S16LE"
        else:
            playback_format = "S32LE"
    eq_active = bool(cfg.get("enabled") and cfg.get("preset") != "pure_direct")
    loud_active = bool(cfg.get("night_loudness", False))
    active_fir = get_active_fir(cfg)
    fir_path: Path | None = None
    if active_fir and fir_dir is not None:
        cand = fir_dir / f"{active_fir['id']}.wav"
        if cand.exists() or True:
            fir_path = cand
    fir_active = bool(active_fir and fir_path is not None)

    target_sr = int(active_fir["sample_rate"]) if active_fir else 96000
    base_preamp = float(cfg.get("preamp_db") or 0.0)
    effective_preamp = base_preamp + (NIGHT_LOUDNESS_HEADROOM_DB if loud_active else 0.0)
    balance = max(-1.0, min(1.0, float(cfg.get("balance") or 0.0)))

    lines = [
        "# Generated by PureStream DSP Service",
        "devices:",
        f"  samplerate: {target_sr}",
        "  chunksize: 1024",
        "  enable_rate_adjust: true",
        "  resampler:",
        "    type: AsyncSinc",
        "    profile: Balanced",
        "  capture:",
        "    type: Alsa",
        "    channels: 2",
        '    device: "hw:Loopback,1,0"',
        "    format: S32LE",
        "  playback:",
        "    type: Alsa",
        "    channels: 2",
        f'    device: "{dev}"',
        f"    format: {playback_format}",
        "filters:",
        "  preamp:",
        "    type: Gain",
        "    parameters:",
        f"      gain: {effective_preamp:.2f}",
    ]

    common_filters = ["preamp"]
    filters_l: list[str] = []
    filters_r: list[str] = []

    if abs(balance) >= 0.01:
        gain_l = min(0.0, -balance * 6.0)
        gain_r = min(0.0, balance * 6.0)
        lines.extend(
            [
                "  balance_l:",
                "    type: Gain",
                "    parameters:",
                f"      gain: {gain_l:.2f}",
                "  balance_r:",
                "    type: Gain",
                "    parameters:",
                f"      gain: {gain_r:.2f}",
            ]
        )
        filters_l.append("balance_l")
        filters_r.append("balance_r")

    if eq_active:
        for b in cfg.get("bands") or []:
            if not b.get("enabled", True):
                continue
            name = f"band_{b.get('id', len(common_filters))}"
            common_filters.append(name)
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

    if loud_active:
        for b in NIGHT_LOUDNESS_BANDS:
            name = str(b["id"])
            common_filters.append(name)
            lines.extend(
                [
                    f"  {name}:",
                    "    type: Biquad",
                    "    parameters:",
                    f"      type: {_camilla_filter_type(str(b['type']))}",
                    f"      freq: {int(b['freq'])}",
                    f"      gain: {float(b['gain_db']):.2f}",
                    f"      q: {float(b['q']):.2f}",
                ]
            )

    if fir_active and active_fir and fir_path is not None:
        ch_r = 1 if int(active_fir.get("channels") or 1) >= 2 else 0
        lines.extend(
            [
                "  fir_l:",
                "    type: Conv",
                "    parameters:",
                "      type: Wav",
                f'      filename: "{fir_path}"',
                "      channel: 0",
                "  fir_r:",
                "    type: Conv",
                "    parameters:",
                "      type: Wav",
                f'      filename: "{fir_path}"',
                f"      channel: {ch_r}",
            ]
        )
        filters_l.append("fir_l")
        filters_r.append("fir_r")

    chain_l = [*common_filters, *filters_l]
    chain_r = [*common_filters, *filters_r]

    lines.append("pipeline:")
    if is_dsp_active(cfg):
        lines.extend(
            [
                "  - type: Filter",
                "    channel: 0",
                f"    names: [{', '.join(chain_l)}]",
                "  - type: Filter",
                "    channel: 1",
                f"    names: [{', '.join(chain_r)}]",
            ]
        )
    return "\n".join(lines) + "\n"


class DSPService:
    """Manages Pure Direct / CamillaDSP PEQ, ISO 226 Night Loudness & .wav FIR convolution."""

    def __init__(
        self,
        db: Database,
        data_dir: Path,
        demo_mode: bool = False,
        on_route_change: Callable[[bool], Awaitable[None]] | None = None,
    ) -> None:
        self.db = db
        self.data_dir = data_dir
        self.demo_mode = demo_mode
        self.on_route_change = on_route_change
        self.yaml_path = data_dir / "camilladsp.yml"
        self.fir_dir = data_dir / "fir"
        self.fir_dir.mkdir(parents=True, exist_ok=True)
        self._playback_device: str | None = None
        self._playback_format: str | None = None
        self._cache: dict[str, Any] = default_dsp_config()

    def set_audio_output(self, device: str | None, fmt: str | None = None) -> None:
        self._playback_device = device or None
        self._playback_format = fmt or None

    def _normalize_config(self, raw: dict[str, Any]) -> dict[str, Any]:
        base = default_dsp_config()
        bands = raw.get("bands") if isinstance(raw.get("bands"), list) else base["bands"]
        norm_bands: list[dict[str, Any]] = []
        for idx, b in enumerate(bands[:10], start=1):
            if not isinstance(b, dict):
                continue
            ft = str(b.get("type") or "PK").upper()
            if ft not in ("PK", "LSC", "HSC"):
                ft = "PK"
            norm_bands.append(
                {
                    "id": int(b.get("id") or idx),
                    "type": ft,
                    "freq": max(20, min(20000, int(round(float(b.get("freq") or 1000))))),
                    "gain_db": max(-12.0, min(12.0, round(float(b.get("gain_db") or 0.0), 1))),
                    "q": max(0.3, min(12.0, round(float(b.get("q") or 1.0), 2))),
                    "enabled": bool(b.get("enabled", True)),
                }
            )
        enabled = bool(raw.get("enabled", False))
        preset = str(raw.get("preset") or ("custom" if enabled else "pure_direct"))
        if not enabled:
            preset = "pure_direct"
        elif preset == "pure_direct":
            preset = "custom"
        return {
            "enabled": enabled,
            "preset": preset,
            "preamp_db": max(-18.0, min(6.0, round(float(raw.get("preamp_db") or 0.0), 1))),
            "balance": max(-1.0, min(1.0, round(float(raw.get("balance") or 0.0), 2))),
            "night_loudness": bool(raw.get("night_loudness", False)),
            "fir": _normalize_fir_state(raw.get("fir")),
            "bands": norm_bands or [dict(b) for b in base["bands"]],
        }

    def get_engine_status(self) -> dict[str, Any]:
        installed = bool(shutil.which("camilladsp"))
        loopback = False
        running = False
        if not self.demo_mode and platform.system() == "Linux":
            cards_path = Path("/proc/asound/cards")
            if cards_path.exists():
                try:
                    loopback = "loopback" in cards_path.read_text(encoding="utf-8", errors="ignore").lower()
                except OSError:
                    loopback = False
            if installed:
                try:
                    res = subprocess.run(
                        ["systemctl", "is-active", "--quiet", "camilladsp"],
                        capture_output=True,
                        timeout=2,
                    )
                    running = res.returncode == 0
                except Exception:
                    running = False
        return {
            "camilladsp_installed": installed,
            "camilladsp_running": running,
            "loopback_available": loopback,
            "playback_device": self._playback_device or detect_playback_alsa_device(),
            "yaml_path": str(self.yaml_path),
        }

    async def get_config(self) -> dict[str, Any]:
        stored = await self.db.get_setting("dsp_config", None)
        if isinstance(stored, dict) and isinstance(stored.get("bands"), list):
            self._cache = self._normalize_config(stored)
        return self._cache

    def get_cached_summary(self) -> dict[str, Any]:
        cfg = self._cache
        eq_on = bool(cfg.get("enabled") and cfg.get("preset") != "pure_direct")
        loud_on = bool(cfg.get("night_loudness", False))
        active_fir = get_active_fir(cfg)
        active_bands = len([b for b in (cfg.get("bands") or []) if b.get("enabled", True)])
        return {
            "enabled": is_dsp_active(cfg),
            "eq_enabled": eq_on,
            "night_loudness": loud_on,
            "fir_enabled": active_fir is not None,
            "fir_name": str(active_fir["name"]) if active_fir else "",
            "fir_taps": int(active_fir["taps"]) if active_fir else 0,
            "fir_sample_rate": int(active_fir["sample_rate"]) if active_fir else 0,
            "preset": str(cfg.get("preset") or "pure_direct"),
            "preamp_db": float(cfg.get("preamp_db") or 0.0),
            "balance": float(cfg.get("balance") or 0.0),
            "band_count": active_bands,
        }

    async def save_config(self, incoming: dict[str, Any]) -> dict[str, Any]:
        cur = self._cache
        preset = str(incoming.get("preset") or "custom")
        if preset in DSP_PRESETS and incoming.get("apply_preset"):
            p = DSP_PRESETS[preset]
            if preset == "pure_direct":
                cfg = {
                    "enabled": False,
                    "preset": "pure_direct",
                    "preamp_db": float(p["preamp_db"]),
                    "balance": float(p["balance"]),
                    "night_loudness": False,
                    "fir": {**_normalize_fir_state(cur.get("fir")), "enabled": False},
                    "bands": [dict(b) for b in p["bands"]],
                }
            else:
                cfg = {
                    "enabled": bool(p["enabled"]),
                    "preset": preset,
                    "preamp_db": float(p["preamp_db"]),
                    "balance": float(p["balance"]),
                    "night_loudness": bool(incoming.get("night_loudness", cur.get("night_loudness", False))),
                    "fir": _normalize_fir_state(incoming.get("fir") if "fir" in incoming else cur.get("fir")),
                    "bands": [dict(b) for b in p["bands"]],
                }
        else:
            merged = {
                "enabled": incoming.get("enabled", cur.get("enabled", False)),
                "preset": preset,
                "preamp_db": incoming.get("preamp_db", cur.get("preamp_db", 0.0)),
                "balance": incoming.get("balance", cur.get("balance", 0.0)),
                "night_loudness": incoming.get("night_loudness", cur.get("night_loudness", False)),
                "fir": incoming.get("fir") if "fir" in incoming else cur.get("fir"),
                "bands": incoming.get("bands") if isinstance(incoming.get("bands"), list) else cur.get("bands"),
            }
            cfg = self._normalize_config(merged)

        self._cache = cfg
        await self.db.set_setting("dsp_config", cfg)
        await self._write_and_apply(cfg)
        return cfg

    async def set_night_loudness(self, enabled: bool) -> dict[str, Any]:
        return await self.save_config({**self._cache, "night_loudness": bool(enabled)})

    async def disable_all_for_pure(self) -> dict[str, Any]:
        cur = self._cache
        fir_state = {**_normalize_fir_state(cur.get("fir")), "enabled": False}
        cfg = {
            **cur,
            "enabled": False,
            "preset": "pure_direct",
            "night_loudness": False,
            "fir": fir_state,
        }
        self._cache = cfg
        await self.db.set_setting("dsp_config", cfg)
        await self._write_and_apply(cfg)
        return cfg

    async def upload_fir_wav(self, filename: str, data: bytes) -> tuple[dict[str, Any], dict[str, Any]]:
        meta = parse_wav_fir_metadata(data)
        safe_name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", (filename or "room-fir.wav").strip())
        if not safe_name.lower().endswith(".wav"):
            safe_name += ".wav"
        safe_name = safe_name[:120]

        fir_id = secrets.token_hex(6)
        self.fir_dir.mkdir(parents=True, exist_ok=True)
        target = self.fir_dir / f"{fir_id}.wav"
        target.write_bytes(data)

        entry = {"id": fir_id, "name": safe_name, **meta}
        fir_state = _normalize_fir_state(self._cache.get("fir"))
        fir_state["files"] = [entry, *fir_state["files"]]
        fir_state["active_id"] = fir_id
        fir_state["enabled"] = True

        cfg = await self.save_config({**self._cache, "fir": fir_state})
        return entry, cfg

    async def delete_fir_wav(self, fir_id: str) -> dict[str, Any]:
        clean_id = re.sub(r"[^a-zA-Z0-9_-]", "", str(fir_id or ""))
        if not clean_id:
            return self._cache
        target = self.fir_dir / f"{clean_id}.wav"
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        fir_state = _normalize_fir_state(self._cache.get("fir"))
        remaining = [f for f in fir_state["files"] if f.get("id") != clean_id]
        fir_state["files"] = remaining
        if fir_state["active_id"] == clean_id:
            fir_state["active_id"] = remaining[0]["id"] if remaining else ""
            if not remaining:
                fir_state["enabled"] = False
        return await self.save_config({**self._cache, "fir": fir_state})

    async def _write_and_apply(self, cfg: dict[str, Any]) -> None:
        try:
            self.yaml_path.parent.mkdir(parents=True, exist_ok=True)
            self.yaml_path.write_text(
                build_camilladsp_yaml(
                    cfg,
                    playback_device=self._playback_device,
                    fir_dir=self.fir_dir,
                    playback_format=self._playback_format,
                ),
                encoding="utf-8",
            )
        except Exception as exc:
            log.debug("Could not write CamillaDSP YAML: %s", exc)

        if self.on_route_change is not None:
            try:
                await self.on_route_change(is_dsp_active(cfg))
                return
            except Exception as exc:
                log.warning("DSP route handoff failed: %s", exc)

        if not self.demo_mode and platform.system() == "Linux" and shutil.which("camilladsp"):
            try:
                action = "restart" if is_dsp_active(cfg) else "stop"
                await asyncio.to_thread(
                    subprocess.run,
                    ["sudo", "systemctl", action, "camilladsp"],
                    capture_output=True,
                    timeout=5,
                )
            except Exception as exc:
                log.debug("CamillaDSP reload skipped: %s", exc)

    def get_presets_info(self) -> list[dict[str, Any]]:
        return [{"id": k, "name": v["name"], "enabled": v["enabled"]} for k, v in DSP_PRESETS.items()]
