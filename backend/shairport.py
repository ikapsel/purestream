from __future__ import annotations

import asyncio
import base64
import logging
import os
import re
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

log = logging.getLogger("purestream.shairport")

_ITEM_RE = re.compile(
    r"<item><type>([0-9a-fA-F]{8})</type><code>([0-9a-fA-F]{8})</code><length>(\d+)</length>"
    r"(?:<data encoding=\"base64\">(.*?)</data>)?</item>",
    re.DOTALL,
)


def _hex_to_ascii(h: str) -> str:
    try:
        return bytes.fromhex(h).decode("ascii", errors="ignore")
    except Exception:
        return ""


class ShairportMonitor:
    """Reads Shairport-Sync metadata FIFO pipe for Apple Music / AirPlay state."""

    def __init__(
        self,
        pipe_path: str = "/tmp/shairport-sync-metadata",
        on_change: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.pipe_path = pipe_path
        self._on_change = on_change
        self._task: asyncio.Task[None] | None = None
        self._stopping = False

        self.active = False
        self.state = "stop"
        self.title = ""
        self.artist = ""
        self.album = ""
        self.cover_bytes: bytes | None = None
        self.cover_mime = "image/jpeg"
        self.elapsed = 0.0
        self.duration = 0.0
        self._anchor_mono = time.monotonic()
        self.last_update_ms = 0

    def is_active(self) -> bool:
        return self.active

    def get_state(self) -> dict[str, Any]:
        elapsed = self.elapsed
        if self.state == "play":
            elapsed = self.elapsed + (time.monotonic() - self._anchor_mono)
            if self.duration > 0:
                elapsed = min(elapsed, self.duration)
        return {
            "source": "airplay",
            "connected": True,
            "state": self.state,
            "elapsed": round(max(0.0, elapsed), 3),
            "duration": round(max(0.0, self.duration), 3),
            "sync_at_ms": int(time.time() * 1000),
            "volume": 100,
            "volume_available": False,
            "repeat": False,
            "random": False,
            "single": False,
            "consume": False,
            "song_id": None,
            "song_pos": None,
            "playlist_length": 0,
            "updating_db": False,
            "track": {
                "file": "airplay://apple-music",
                "title": self.title or "Apple Music (AirPlay)",
                "artist": self.artist or "AirPlay",
                "album_artist": self.artist or "AirPlay",
                "album": self.album or "AirPlay Stream",
                "date": "",
                "genre": "AirPlay",
                "track": "",
                "disc": "",
                "duration": round(self.duration, 3),
                "format": {
                    "codec": "ALAC",
                    "sample_rate": 44100,
                    "bits": 16,
                    "channels": 2,
                    "bitrate": 0,
                    "is_hires": False,
                    "is_dsd": False,
                    "badge": "AirPlay • 16-bit / 44.1 kHz ALAC",
                },
            },
            "format": {
                "codec": "ALAC",
                "sample_rate": 44100,
                "bits": 16,
                "channels": 2,
                "bitrate": 0,
                "is_hires": False,
                "is_dsd": False,
                "badge": "AirPlay • 16-bit / 44.1 kHz ALAC",
            },
            "has_cover": self.cover_bytes is not None,
            "demo_mode": False,
        }

    def get_cover(self) -> tuple[bytes, str] | None:
        if self.cover_bytes:
            return self.cover_bytes, self.cover_mime
        return None

    async def start(self) -> None:
        self._stopping = False
        self._task = asyncio.create_task(self._watch_loop(), name="shairport-monitor")

    async def stop(self) -> None:
        self._stopping = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _watch_loop(self) -> None:
        while not self._stopping:
            if not Path(self.pipe_path).exists():
                await asyncio.sleep(5.0)
                continue
            try:
                await self._read_pipe_blocking()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                log.debug("Shairport pipe read retry: %s", exc)
                await asyncio.sleep(3.0)

    async def _read_pipe_blocking(self) -> None:
        loop = asyncio.get_running_loop()

        def _reader() -> None:
            buf = ""
            # Open non-blocking so shutdown never hangs
            fd = os.open(self.pipe_path, os.O_RDONLY | os.O_NONBLOCK)
            try:
                with os.fdopen(fd, "r", encoding="utf-8", errors="ignore") as f:
                    while not self._stopping:
                        try:
                            chunk = f.read(8192)
                        except BlockingIOError:
                            time.sleep(0.15)
                            continue
                        if not chunk:
                            time.sleep(0.15)
                            continue
                        buf += chunk
                        while True:
                            m = _ITEM_RE.search(buf)
                            if not m:
                                if len(buf) > 512_000:
                                    buf = buf[-4096:]
                                break
                            item_type = _hex_to_ascii(m.group(1))
                            code = _hex_to_ascii(m.group(2))
                            b64 = m.group(4) or ""
                            buf = buf[m.end() :]
                            changed = self._handle_item(item_type, code, b64)
                            if changed and self._on_change:
                                asyncio.run_coroutine_threadsafe(self._on_change(), loop)
            finally:
                pass

        await asyncio.to_thread(_reader)

    def _handle_item(self, item_type: str, code: str, b64: str) -> bool:
        raw = b""
        if b64:
            try:
                raw = base64.b64decode(b64.strip())
            except Exception:
                raw = b""

        changed = False
        if item_type == "core":
            text = raw.decode("utf-8", errors="replace").strip()
            if code == "minm" and text != self.title:
                self.title = text
                changed = True
            elif code == "asar" and text != self.artist:
                self.artist = text
                changed = True
            elif code == "asal" and text != self.album:
                self.album = text
                changed = True
        elif item_type == "ssnc":
            if code == "PICT" and raw:
                self.cover_bytes = raw
                self.cover_mime = "image/png" if raw.startswith(b"\x89PNG") else "image/jpeg"
                changed = True
            elif code == "prgr" and raw:
                # format: start/current/end RTP frame timestamps (44100 Hz)
                parts = raw.decode("ascii", errors="ignore").strip().split("/")
                if len(parts) == 3:
                    try:
                        start_ts, cur_ts, end_ts = (int(p) for p in parts)
                        if end_ts > start_ts:
                            self.duration = (end_ts - start_ts) / 44100.0
                            self.elapsed = max(0.0, (cur_ts - start_ts) / 44100.0)
                            self._anchor_mono = time.monotonic()
                            changed = True
                    except Exception:
                        pass
            elif code in ("pbeg", "prsm"):
                self.active = True
                self.state = "play"
                self._anchor_mono = time.monotonic()
                changed = True
            elif code == "pfls":
                self.state = "pause"
                changed = True
            elif code in ("pend", "aend"):
                self.active = False
                self.state = "stop"
                self.elapsed = 0.0
                changed = True
            elif code == "mdst":
                pass
        if changed:
            self.last_update_ms = int(time.time() * 1000)
        return changed
