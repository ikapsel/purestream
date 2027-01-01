from __future__ import annotations

import asyncio
import logging
import math
import os
import sys
import time
from array import array
from collections.abc import Awaitable, Callable
from pathlib import Path

log = logging.getLogger("purestream.vu_tap")

# ~46 ms at 44.1 kHz / ~21 ms at 96 kHz / ~11 ms at 192 kHz (16-bit interleaved stereo PCM, 4 bytes/frame)
_CHUNK_BYTES = 8192
_READ_BYTES = 32768
_MAX_BACKLOG_BYTES = 131072
_FULL_SCALE = 32768.0


def _db_to_norm(db: float, min_db: float = -42.0, max_db: float = -3.0) -> float:
    if db <= min_db:
        return 0.0
    if db >= max_db:
        return 1.0
    return (db - min_db) / (max_db - min_db)


def compute_pcm16_stereo_levels(raw_bytes: bytes) -> tuple[float, float, float, float]:
    """Compute true calibrated Left/Right RMS and Peak levels in [0.0, 1.0] from PCM16LE stereo."""
    usable = (len(raw_bytes) // 4) * 4
    if usable < 4:
        return 0.0, 0.0, 0.0, 0.0

    samples = array("h")
    samples.frombytes(raw_bytes[:usable])
    if sys.byteorder != "little":
        samples.byteswap()

    # Fast strided sampling (every 4th stereo frame = ~11 kHz effective meter rate, super light on Pi 3B+)
    left = samples[0::8]
    right = samples[1::8]
    n_l = len(left)
    n_r = len(right)
    if n_l == 0 or n_r == 0:
        return 0.0, 0.0, 0.0, 0.0

    sum_l = 0.0
    pk_l = 0
    for s in left:
        a = -s if s < 0 else s
        if a > pk_l:
            pk_l = a
        sum_l += s * s

    sum_r = 0.0
    pk_r = 0
    for s in right:
        a = -s if s < 0 else s
        if a > pk_r:
            pk_r = a
        sum_r += s * s

    rms_l = math.sqrt(sum_l / n_l) / _FULL_SCALE
    rms_r = math.sqrt(sum_r / n_r) / _FULL_SCALE
    peak_l_lin = pk_l / _FULL_SCALE
    peak_r_lin = pk_r / _FULL_SCALE

    db_rms_l = 20.0 * math.log10(rms_l) if rms_l > 1e-6 else -96.0
    db_rms_r = 20.0 * math.log10(rms_r) if rms_r > 1e-6 else -96.0
    db_pk_l = 20.0 * math.log10(peak_l_lin) if peak_l_lin > 1e-6 else -96.0
    db_pk_r = 20.0 * math.log10(peak_r_lin) if peak_r_lin > 1e-6 else -96.0

    return (
        round(_db_to_norm(db_rms_l, -42.0, -3.0), 4),
        round(_db_to_norm(db_rms_r, -42.0, -3.0), 4),
        round(_db_to_norm(db_pk_l, -42.0, 0.0), 4),
        round(_db_to_norm(db_pk_r, -42.0, 0.0), 4),
    )


class VUMeterTap:
    """Reads MPD's parallel PCM FIFO only when WebSocket clients are connected."""

    def __init__(
        self,
        fifo_path: str,
        has_clients: Callable[[], bool],
        on_levels: Callable[[float, float, float, float], Awaitable[None]],
    ) -> None:
        self.fifo_path = fifo_path
        self._has_clients = has_clients
        self._on_levels = on_levels
        self._task: asyncio.Task[None] | None = None
        self._stopping = False
        self._muted = False

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stopping = False
        self._task = asyncio.create_task(self._watch_loop(), name="purestream-vu-tap")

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
        fd: int | None = None
        buf = bytearray()
        last_audio_at = 0.0
        sent_idle_zero = True
        last_emit_at = 0.0

        def _close_fd() -> None:
            nonlocal fd
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
                fd = None

        try:
            while not self._stopping:
                if self._muted or not self._has_clients() or not Path(self.fifo_path).exists():
                    _close_fd()
                    buf.clear()
                    if self._muted and not sent_idle_zero:
                        sent_idle_zero = True
                        await self._on_levels(0.0, 0.0, 0.0, 0.0)
                    await asyncio.sleep(0.4)
                    continue

                if fd is None:
                    try:
                        fd = os.open(self.fifo_path, os.O_RDONLY | os.O_NONBLOCK)
                    except OSError as exc:
                        log.debug("VU FIFO open deferred (%s): %s", self.fifo_path, exc)
                        await asyncio.sleep(1.0)
                        continue

                # Drain available bytes without blocking (up to 512 KB/tick for native 96/192 kHz PCM)
                got_data = False
                for _ in range(16):
                    try:
                        chunk = os.read(fd, _READ_BYTES)
                    except BlockingIOError:
                        break
                    except OSError:
                        _close_fd()
                        buf.clear()
                        break
                    if not chunk:
                        break
                    buf.extend(chunk)
                    got_data = True
                    if len(buf) > _MAX_BACKLOG_BYTES:
                        # Keep only the most recent frames for <50 ms latency
                        del buf[:-_CHUNK_BYTES]

                now = time.monotonic()
                if len(buf) >= _CHUNK_BYTES:
                    # Keep aligned to 4-byte stereo frame boundary and use latest slice
                    tail = bytes(buf[-_CHUNK_BYTES:])
                    del buf[:]
                    last_audio_at = now
                    sent_idle_zero = False
                    if (now - last_emit_at) >= 0.04:
                        last_emit_at = now
                        l, r, pl, pr = compute_pcm16_stereo_levels(tail)
                        await self._on_levels(l, r, pl, pr)
                    await asyncio.sleep(0.025)
                else:
                    if not sent_idle_zero and last_audio_at > 0 and (now - last_audio_at) > 0.25:
                        sent_idle_zero = True
                        await self._on_levels(0.0, 0.0, 0.0, 0.0)
                    await asyncio.sleep(0.03 if got_data else 0.06)
        except asyncio.CancelledError:
            pass
        finally:
            _close_fd()
