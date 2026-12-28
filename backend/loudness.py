from __future__ import annotations

import asyncio
import logging
import math
import os
import re
import shutil
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from .db import Database

log = logging.getLogger("purestream.loudness")

# Realistic era-specific loudness estimates for built-in demo tracks (LUFS)
DEMO_LUFS_BY_ARTIST: dict[str, tuple[float, float]] = {
    "miles davis": (-21.2, -1.8),
    "nils frahm": (-19.5, -1.4),
    "pink floyd": (-18.4, -1.2),
    "dire straits": (-16.8, -0.9),
    "norah jones": (-15.4, -0.6),
    "daft punk": (-11.8, -0.2),
}

_RG_GAIN_RE = re.compile(r"([+-]?\d+(?:\.\d+)?)")
_SUMMARY_I_RE = re.compile(r"Summary:.*?I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", re.DOTALL)
_SUMMARY_PEAK_RE = re.compile(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS")


def compute_gain_db(
    integrated_lufs: float,
    true_peak_db: float = -1.0,
    target_lufs: float = -18.0,
) -> float:
    """Calculate safe ReplayGain adjustment in dB with -1.0 dBFS anti-clipping limit."""
    raw_gain = float(target_lufs) - float(integrated_lufs)
    max_safe_gain = -1.0 - float(true_peak_db)
    safe_gain = min(raw_gain, max_safe_gain)
    return round(max(-18.0, min(12.0, safe_gain)), 2)


def read_replaygain_tags(path: Path) -> tuple[float, float] | None:
    """Read existing REPLAYGAIN_TRACK_GAIN / PEAK Vorbis tags if present."""
    if not path.exists():
        return None
    try:
        from mutagen import File as MutagenFile

        mf = MutagenFile(str(path))
        if mf is None or not getattr(mf, "tags", None):
            return None
        tags = {k.upper(): v for k, v in dict(mf.tags).items()}
        gain_raw = tags.get("REPLAYGAIN_TRACK_GAIN")
        if not gain_raw:
            return None
        val = str(gain_raw[0] if isinstance(gain_raw, list) else gain_raw)
        gm = _RG_GAIN_RE.search(val)
        if not gm:
            return None
        gain_db = float(gm.group(1))
        # ReplayGain 2.0 reference is -18.0 LUFS
        integrated_lufs = -18.0 - gain_db
        peak_db = -1.0
        peak_raw = tags.get("REPLAYGAIN_TRACK_PEAK")
        if peak_raw:
            pv = str(peak_raw[0] if isinstance(peak_raw, list) else peak_raw)
            pm = _RG_GAIN_RE.search(pv)
            if pm:
                lin = float(pm.group(1))
                if lin > 0:
                    peak_db = round(20.0 * math.log10(lin), 2)
        return round(integrated_lufs, 2), round(peak_db, 2)
    except Exception:
        return None


def write_replaygain_tags(path: Path, gain_db: float, true_peak_db: float) -> bool:
    """Non-destructively write REPLAYGAIN_TRACK_GAIN / PEAK tags into writable FLAC files."""
    if path.suffix.lower() != ".flac" or not path.exists():
        return False
    if not os.access(path, os.W_OK):
        return False
    try:
        from mutagen.flac import FLAC

        audio = FLAC(str(path))
        audio["REPLAYGAIN_TRACK_GAIN"] = [f"{gain_db:+.2f} dB"]
        lin_peak = min(1.0, max(0.0001, 10.0 ** (true_peak_db / 20.0)))
        audio["REPLAYGAIN_TRACK_PEAK"] = [f"{lin_peak:.6f}"]
        audio.save()
        return True
    except Exception as exc:
        log.debug("Could not write ReplayGain tag to %s: %s", path, exc)
        return False


async def measure_file_ebur128(path: Path) -> tuple[float, float] | None:
    """Measure integrated loudness (LUFS) and true peak (dBFS) via ffmpeg ebur128."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not path.exists():
        return None
    cmd = [
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-i",
        str(path),
        "-af",
        "ebur128=peak=true",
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
        mi = _SUMMARY_I_RE.search(txt)
        if not mi:
            return None
        integrated = float(mi.group(1))
        if integrated < -70.0:
            return None
        mp = _SUMMARY_PEAK_RE.search(txt[mi.start() :])
        if not mp:
            mp = _SUMMARY_PEAK_RE.search(txt)
        peak = float(mp.group(1)) if mp else -1.0
        return round(integrated, 2), round(peak, 2)
    except Exception as exc:
        log.debug("ffmpeg ebur128 error for %s: %s", path, exc)
        return None


class LoudnessService:
    """Manages EBU R128 / ReplayGain loudness measurements for playlist auto-volume."""

    def __init__(self, db: Database, music_dir: Path, demo_mode: bool = False) -> None:
        self.db = db
        self.music_dir = music_dir
        self.demo_mode = demo_mode

    def _resolve_path(self, file_uri: str) -> Path | None:
        if not file_uri or file_uri.startswith("airplay://"):
            return None
        p = Path(file_uri)
        if p.is_absolute() and p.exists():
            return p
        if self.music_dir and self.music_dir.exists():
            cand = self.music_dir / file_uri
            if cand.exists():
                return cand
        return None

    def _estimate_demo_lufs(self, artist: str) -> tuple[float, float] | None:
        low = (artist or "").strip().lower()
        for key, vals in DEMO_LUFS_BY_ARTIST.items():
            if key in low:
                return vals
        return (-16.5, -0.8) if self.demo_mode else None

    async def get_or_estimate_track_loudness(
        self, track: dict[str, Any], target_lufs: float = -18.0
    ) -> dict[str, Any] | None:
        uri = str(track.get("file") or "")
        if not uri:
            return None
        cached = await self.db.get_track_loudness(uri)
        if cached:
            lufs = float(cached["integrated_lufs"])
            peak = float(cached.get("true_peak_db") or -1.0)
            gain = compute_gain_db(lufs, peak, target_lufs)
            return {
                "file_uri": uri,
                "integrated_lufs": round(lufs, 2),
                "true_peak_db": round(peak, 2),
                "target_lufs": round(target_lufs, 2),
                "gain_db": gain,
                "source": "cache",
            }
        demo_vals = self._estimate_demo_lufs(str(track.get("artist") or ""))
        if demo_vals and self.demo_mode:
            lufs, peak = demo_vals
            return {
                "file_uri": uri,
                "integrated_lufs": round(lufs, 2),
                "true_peak_db": round(peak, 2),
                "target_lufs": round(target_lufs, 2),
                "gain_db": compute_gain_db(lufs, peak, target_lufs),
                "source": "demo",
            }
        return None

    async def analyze_tracks(
        self,
        tracks: list[dict[str, Any]],
        target_lufs: float = -18.0,
        on_progress: Callable[[int, int, str], Awaitable[None]] | None = None,
    ) -> dict[str, Any]:
        analyzed = 0
        tagged = 0
        skipped = 0
        results: list[dict[str, Any]] = []
        total = len(tracks)

        for idx, tr in enumerate(tracks, start=1):
            uri = str(tr.get("file") or tr.get("uri") or "")
            title = str(tr.get("title") or uri.rsplit("/", 1)[-1])
            if on_progress is not None:
                await on_progress(idx, total, title)

            if not uri:
                skipped += 1
                continue

            local_path = self._resolve_path(uri)
            lufs_peak: tuple[float, float] | None = None
            source = ""
            did_tag = False

            if local_path is not None:
                # 1. Reuse existing ReplayGain tag if present
                lufs_peak = await asyncio.to_thread(read_replaygain_tags, local_path)
                if lufs_peak is not None:
                    source = "replaygain-tag"
                else:
                    # 2. Measure true EBU R128 loudness via ffmpeg
                    lufs_peak = await measure_file_ebur128(local_path)
                    if lufs_peak is not None:
                        source = "ffmpeg-ebur128"
                        gain_rg2 = compute_gain_db(lufs_peak[0], lufs_peak[1], -18.0)
                        did_tag = await asyncio.to_thread(
                            write_replaygain_tags, local_path, gain_rg2, lufs_peak[1]
                        )
                        if did_tag:
                            tagged += 1
            elif self.demo_mode:
                lufs_peak = self._estimate_demo_lufs(str(tr.get("artist") or ""))
                source = "demo-estimate"

            if lufs_peak is None:
                skipped += 1
                results.append({"file": uri, "title": title, "status": "skipped"})
                continue

            integrated, peak = lufs_peak
            gain_db = compute_gain_db(integrated, peak, target_lufs)
            saved = await self.db.save_track_loudness(uri, integrated, peak, target_lufs, gain_db)
            analyzed += 1
            results.append(
                {
                    "file": uri,
                    "title": title,
                    "status": "ok",
                    "source": source,
                    "tagged": did_tag,
                    **saved,
                }
            )

        return {
            "total": total,
            "analyzed": analyzed,
            "tagged": tagged,
            "skipped": skipped,
            "target_lufs": target_lufs,
            "results": results,
        }
