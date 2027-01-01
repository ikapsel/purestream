from __future__ import annotations

import asyncio
import logging
import re
import shutil
from pathlib import Path
from typing import Any

from .db import Database

log = logging.getLogger("purestream.analysis")

DEMO_DR_BY_ALBUM: dict[str, tuple[int, float, float]] = {
    "kind of blue": (14, -19.8, -1.6),
    "brothers in arms": (15, -18.2, -1.1),
    "all melody": (13, -19.1, -1.5),
    "the dark side of the moon": (12, -17.6, -1.2),
    "come away with me": (11, -15.4, -0.7),
    "random access memories": (8, -11.9, -0.2),
}

_ASTATS_RMS_RE = re.compile(r"RMS level dB:\s*(-?\d+(?:\.\d+)?|inf|-inf)")
_ASTATS_PEAK_RE = re.compile(r"Peak level dB:\s*(-?\d+(?:\.\d+)?|inf|-inf)")


def dr_rating(score: int) -> str:
    if score >= 10:
        return "high"
    if score >= 7:
        return "medium"
    return "low"


def demo_dr_for_album(album: str) -> tuple[int, float, float] | None:
    low = (album or "").strip().lower()
    for key, vals in DEMO_DR_BY_ALBUM.items():
        if key in low or low in key:
            return vals
    return None


class DynamicRangeService:
    """Computes and caches Dynamic Range (DR) ratings using ffmpeg crest factor."""

    def __init__(self, db: Database, music_dir: Path, demo_mode: bool = False) -> None:
        self.db = db
        self.music_dir = music_dir
        self.demo_mode = demo_mode

    def _resolve_path(self, file_uri: str) -> Path | None:
        if not file_uri or file_uri.startswith(("airplay://", "http://", "https://")):
            return None
        p = Path(file_uri)
        if p.is_absolute() and p.exists():
            return p
        if self.music_dir and self.music_dir.exists():
            cand = self.music_dir / file_uri
            if cand.exists():
                return cand
        return None

    async def get_track_dr(self, track: dict[str, Any] | None, measure_if_missing: bool = False) -> dict[str, Any] | None:
        if not track:
            return None
        uri = str(track.get("file") or "")
        album = str(track.get("album") or "")
        if not uri or uri.startswith(("http://", "https://")):
            return None

        cached = await self.db.get_track_dr(uri)
        if cached:
            sc = int(cached["dr_score"])
            return {
                "dr_score": sc,
                "rating": dr_rating(sc),
                "rms_db": round(float(cached.get("rms_db") or -16.0), 1),
                "peak_db": round(float(cached.get("peak_db") or -1.0), 1),
                "source": cached.get("source") or "cache",
            }

        if self.demo_mode:
            vals = demo_dr_for_album(album) or (11, -16.5, -0.8)
            sc, rms, peak = vals
            return {
                "dr_score": sc,
                "rating": dr_rating(sc),
                "rms_db": rms,
                "peak_db": peak,
                "source": "demo",
            }

        if measure_if_missing:
            local = self._resolve_path(uri)
            if local is not None:
                measured = await self._measure_dr_ffmpeg(local)
                if measured:
                    sc, rms, peak = measured
                    await self.db.save_track_dr(uri, sc, rms, peak, "ffmpeg-astats")
                    return {
                        "dr_score": sc,
                        "rating": dr_rating(sc),
                        "rms_db": rms,
                        "peak_db": peak,
                        "source": "ffmpeg-astats",
                    }
        return None

    async def _measure_dr_ffmpeg(self, path: Path) -> tuple[int, float, float] | None:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg or not path.exists():
            return None
        cmd = [
            ffmpeg,
            "-nostdin",
            "-hide_banner",
            "-t",
            "180",
            "-i",
            str(path),
            "-af",
            "astats=measure_perchannel=0:measure_overall=RMS_level+Peak_level",
            "-f",
            "null",
            "-",
        ]
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _out, err = await proc.communicate()
            txt = err.decode("utf-8", errors="replace")
            rms_hits = [m.group(1) for m in _ASTATS_RMS_RE.finditer(txt) if "inf" not in m.group(1)]
            peak_hits = [m.group(1) for m in _ASTATS_PEAK_RE.finditer(txt) if "inf" not in m.group(1)]
            if not rms_hits or not peak_hits:
                return None
            rms = float(rms_hits[-1])
            peak = float(peak_hits[-1])
            # Approximate TT DR score from overall crest factor (peak - RMS) calibrated
            score = max(1, min(20, int(round((peak - rms) - 1.5))))
            return score, round(rms, 1), round(peak, 1)
        except Exception as exc:
            log.debug("DR ffmpeg error for %s: %s", path, exc)
            return None

    def get_album_dr_estimate(
        self, album: str, dr_by_uri: dict[str, dict[str, Any]], sample_file: str = ""
    ) -> int | None:
        if sample_file and sample_file in dr_by_uri:
            return int(dr_by_uri[sample_file]["dr_score"])
        if self.demo_mode:
            vals = demo_dr_for_album(album)
            if vals:
                return int(vals[0])
        return None


def build_signal_path(
    state: dict[str, Any],
    dsp_config: dict[str, Any] | None,
    alsa_info: dict[str, Any] | None,
    dr_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a Roon-style digital signal path descriptor."""
    source = str(state.get("source") or "mpd")
    is_radio = state.get("playback_context") == "radio" and source != "airplay"
    track = state.get("track") or {}
    fmt = state.get("format") or track.get("format") or {}
    codec = str(fmt.get("codec") or "PCM").upper()
    sr = int(fmt.get("sample_rate") or 0)
    bits = int(fmt.get("bits") or 0)
    bitrate = int(fmt.get("bitrate") or 0)
    sr_khz = f"{sr / 1000:g} kHz" if sr else ""
    rate_str = f"{bits}-bit / {sr_khz}" if (bits and sr_khz) else (sr_khz or (f"{bitrate} kbps" if bitrate else ""))

    lossless_codecs = {"FLAC", "WAV", "AIFF", "ALAC", "DSD", "DSF", "DFF", "PCM"}
    is_lossless_src = codec in lossless_codecs and not (source == "airplay" and state.get("airplay_mode") == "airplay2")
    pure_mode = bool(state.get("pure_mode"))
    rg_active = bool(state.get("volume_leveling_active") and source == "mpd" and not is_radio)
    eq_active = bool(dsp_config and dsp_config.get("enabled") and dsp_config.get("preset") != "pure_direct")
    loud_active = bool(dsp_config and dsp_config.get("night_loudness"))
    fir_cfg = (dsp_config or {}).get("fir") if isinstance((dsp_config or {}).get("fir"), dict) else {}
    fir_active = False
    fir_item = None
    if fir_cfg.get("enabled") and fir_cfg.get("active_id"):
        for f in fir_cfg.get("files") or []:
            if isinstance(f, dict) and f.get("id") == fir_cfg.get("active_id"):
                fir_active = True
                fir_item = f
                break
    dsp_active = eq_active or loud_active or fir_active
    fixed_vol = bool(state.get("bit_perfect_fixed_volume", True))
    vol_pct = int(state.get("volume") if state.get("volume") is not None else 100)
    soft_vol_active = (not fixed_vol) and vol_pct < 100 and source == "mpd"

    steps: list[dict[str, str]] = []

    # 1. Source
    if source == "airplay":
        ap_mode = str(state.get("airplay_mode") or "airplay1")
        steps.append(
            {
                "stage": "source",
                "title": "Apple Music (AirPlay)",
                "detail": "AirPlay 1 • ALAC 16-bit / 44.1 kHz" if ap_mode == "airplay1" else "AirPlay 2 • AAC/ALAC Stream",
                "badge": "ALAC" if ap_mode == "airplay1" else "AP2",
                "status": "lossless" if ap_mode == "airplay1" else "lossy",
            }
        )
    elif is_radio:
        rs = state.get("radio_station") or {}
        steps.append(
            {
                "stage": "source",
                "title": str(rs.get("name") or "Webrádió stream"),
                "detail": f"{codec} {f'• {bitrate} kbps' if bitrate else ''}".strip(),
                "badge": codec,
                "status": "lossless" if codec == "FLAC" else "lossy",
            }
        )
    else:
        detail = " • ".join(p for p in [f"NAS / {codec}", rate_str, f"DR{dr_info['dr_score']}" if dr_info else ""] if p)
        steps.append(
            {
                "stage": "source",
                "title": str(track.get("title") or "Zenei könyvtár"),
                "detail": detail or codec,
                "badge": codec,
                "status": "lossless" if is_lossless_src else "lossy",
            }
        )

    # 2. Decoder
    decoder_name = "Shairport-Sync" if source == "airplay" else "MPD Native Decoder"
    steps.append(
        {
            "stage": "decode",
            "title": decoder_name,
            "detail": f"PCM {rate_str}" if rate_str else "Nincs átmintavételezés (No resample)",
            "badge": "PCM",
            "status": "lossless" if is_lossless_src else "lossy",
        }
    )

    # 3. Loudness leveling (EBU R128)
    if rg_active:
        tl = state.get("track_loudness") or {}
        gdb = tl.get("gain_db")
        gain_txt = f"{gdb:+.1f} dB" if isinstance(gdb, (int, float)) else "Aktív"
        steps.append(
            {
                "stage": "loudness",
                "title": "EBU R128 / ReplayGain 2.0",
                "detail": f"Automata hangerő-illesztés ({gain_txt}, cél: {state.get('playlist_target_lufs', -18)} LUFS)",
                "badge": gain_txt,
                "status": "enhanced",
            }
        )

    # 4. DSP / FIR / Night Loudness / Pure Silent Mode
    if dsp_active:
        assert dsp_config is not None
        detail_parts = []
        if fir_active and fir_item is not None:
            sr_val = int(fir_item.get("sample_rate") or 0)
            sr_lbl = f"{sr_val / 1000:g} kHz" if sr_val else ""
            taps_lbl = f"{int(fir_item.get('taps') or 0):,}".replace(",", " ")
            detail_parts.append(f"FIR Szobakorrekció ({sr_lbl} • {taps_lbl} tap)")
        if loud_active:
            detail_parts.append("Esti Loudness (ISO 226)")
        if eq_active:
            band_count = len([b for b in (dsp_config.get("bands") or []) if b.get("enabled", True)])
            detail_parts.append(f"Parametrikus EQ ({band_count} sáv)")
        detail_parts.append(f"Preamp {float(dsp_config.get('preamp_db') or 0.0):+.1f} dB")
        steps.append(
            {
                "stage": "dsp",
                "title": "CamillaDSP 64-bit",
                "detail": " • ".join(detail_parts),
                "badge": "FIR" if fir_active else "DSP",
                "status": "enhanced",
            }
        )
    elif pure_mode:
        steps.append(
            {
                "stage": "dsp",
                "title": "Pure Silent • 100% Bit-Perfect",
                "detail": "DSP/FIR/Loudness ki • VU FIFO & háttérforgalom szüneteltetve",
                "badge": "PURE",
                "status": "lossless",
            }
        )
    else:
        steps.append(
            {
                "stage": "dsp",
                "title": "Pure Direct (DSP kikapcsolva)",
                "detail": "Bit-pontos áteresztés módosítás nélkül",
                "badge": "DIRECT",
                "status": "lossless",
            }
        )

    # 5. Volume
    steps.append(
        {
            "stage": "volume",
            "title": "Fix 100% digitális hangerő" if not soft_vol_active else f"Szoftveres hangerő ({vol_pct}%)",
            "detail": "Bit-perfect (nincs csonkolás)" if not soft_vol_active else "Dig. csillapítás aktív",
            "badge": "100%" if not soft_vol_active else f"{vol_pct}%",
            "status": "lossless" if not soft_vol_active else "enhanced",
        }
    )

    # 6. ALSA / Hardware Output
    driver = str((alsa_info or {}).get("driver") or "ALSA Audio Output")
    audio_name = str(state.get("audio_output_name") or driver)
    hw_rate = str((alsa_info or {}).get("active_rate") or sr_khz or "auto")
    out_title = (
        f"CamillaDSP 64-bit → {audio_name}"
        if dsp_active
        else f"ALSA Bit-Perfect → {audio_name}"
    )
    steps.append(
        {
            "stage": "output",
            "title": out_title,
            "detail": f"{driver} • {hw_rate}",
            "badge": "I2S" if "usb" not in audio_name.lower() and "3.5" not in audio_name.lower() and "hdmi" not in audio_name.lower() else ("USB" if "usb" in audio_name.lower() else "INT"),
            "status": "lossless" if (is_lossless_src and not dsp_active and not rg_active and not soft_vol_active) else "enhanced",
        }
    )

    if not is_lossless_src:
        quality = "lossy"
        summary = "Lossy Stream"
    elif dsp_active or rg_active or soft_vol_active:
        quality = "enhanced"
        tags = []
        if fir_active:
            tags.append("FIR")
        if eq_active:
            tags.append("EQ")
        if loud_active:
            tags.append("Loudness")
        if rg_active:
            tags.append("EBU R128")
        if soft_vol_active:
            tags.append(f"Vol {vol_pct}%")
        summary = f"Enhanced ({' • '.join(tags)})"
    else:
        quality = "lossless"
        if pure_mode and source != "airplay":
            summary = "Pure Bit-Perfect"
        else:
            summary = "Bit-Perfect Lossless" if source != "airplay" else "AirPlay Lossless"

    return {
        "quality": quality,
        "summary": summary,
        "dr": dr_info,
        "steps": steps,
    }
