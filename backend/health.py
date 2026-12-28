from __future__ import annotations

import asyncio
import logging
import shutil
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

log = logging.getLogger("purestream.health")

LOSSY_EXTS = {".mp3", ".aac", ".m4a", ".ogg", ".opus", ".wma"}


class LibraryHealthService:
    """Runs background FLAC integrity, missing-tag, and duplicate scans."""

    def __init__(self, music_dir: Path, demo_mode: bool = False) -> None:
        self.music_dir = music_dir
        self.demo_mode = demo_mode
        self._task: asyncio.Task[None] | None = None
        self._job: dict[str, Any] = self._empty_job()

    @staticmethod
    def _empty_job() -> dict[str, Any]:
        return {
            "running": False,
            "cancelled": False,
            "total": 0,
            "processed": 0,
            "flac_checked": 0,
            "flac_errors": 0,
            "missing_tags": 0,
            "duplicates": 0,
            "lossy_count": 0,
            "current_file": "",
            "started_at": 0,
            "finished_at": 0,
            "flac_cli_available": shutil.which("flac") is not None,
            "issues": [],
        }

    def get_status(self) -> dict[str, Any]:
        return {
            **self._job,
            "issues": list(self._job["issues"]),
        }

    def cancel_scan(self) -> dict[str, Any]:
        if self._job.get("running"):
            self._job["cancelled"] = True
        return self.get_status()

    async def close(self) -> None:
        if self._task and not self._task.done():
            self._job["cancelled"] = True
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass

    async def start_scan(
        self,
        all_tracks: list[dict[str, Any]],
        on_progress: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> dict[str, Any]:
        if self._job.get("running"):
            return self.get_status()

        flac_bin = shutil.which("flac")
        self._job = self._empty_job()
        self._job["running"] = True
        self._job["total"] = len(all_tracks)
        self._job["started_at"] = int(time.time())
        self._job["flac_cli_available"] = flac_bin is not None

        async def _emit() -> None:
            if on_progress:
                await on_progress(self.get_status())

        async def _worker() -> None:
            seen_titles: set[str] = set()
            issues: list[dict[str, str]] = []
            try:
                await _emit()
                for tr in all_tracks:
                    if self._job["cancelled"]:
                        break
                    uri = str(tr.get("file") or "")
                    title = str(tr.get("title") or "")
                    artist = str(tr.get("artist") or "")
                    album = str(tr.get("album") or "")
                    year = str(tr.get("date") or "")
                    genre = str(tr.get("genre") or "")
                    self._job["current_file"] = f"{artist} — {title}" if artist else uri
                    self._job["processed"] += 1

                    # 1. Missing essential tags
                    missing = []
                    if not artist or artist == "Ismeretlen előadó":
                        missing.append("artist")
                    if not album or album == "Ismeretlen album":
                        missing.append("album")
                    if not year:
                        missing.append("year")
                    if not genre:
                        missing.append("genre")
                    if missing:
                        self._job["missing_tags"] += 1
                        issues.append(
                            {
                                "kind": "missing_tag",
                                "severity": "warn",
                                "file": uri,
                                "message": f"Hiányzó metaadat: {', '.join(missing)}",
                            }
                        )

                    # 2. Duplicate detection within album
                    dup_key = f"{artist.lower()}::{album.lower()}::{title.lower()}"
                    if title and dup_key in seen_titles:
                        self._job["duplicates"] += 1
                        issues.append(
                            {
                                "kind": "duplicate",
                                "severity": "warn",
                                "file": uri,
                                "message": f"Duplikált dal az albumon belül: {title}",
                            }
                        )
                    else:
                        seen_titles.add(dup_key)

                    # 3. Lossy notice & real FLAC CRC integrity check
                    ext = Path(uri).suffix.lower()
                    if ext in LOSSY_EXTS:
                        self._job["lossy_count"] += 1
                        issues.append(
                            {
                                "kind": "lossy",
                                "severity": "info",
                                "file": uri,
                                "message": f"Veszteséges formátum ({ext.lstrip('.').upper()})",
                            }
                        )
                    elif ext == ".flac":
                        self._job["flac_checked"] += 1
                        if not self.demo_mode and flac_bin:
                            p = Path(uri)
                            full = p if p.is_absolute() else (self.music_dir / uri)
                            if full.exists():
                                proc = await asyncio.create_subprocess_exec(
                                    flac_bin,
                                    "-t",
                                    "-s",
                                    str(full),
                                    stdout=asyncio.subprocess.DEVNULL,
                                    stderr=asyncio.subprocess.PIPE,
                                )
                                _o, err = await proc.communicate()
                                if proc.returncode != 0:
                                    self._job["flac_errors"] += 1
                                    issues.append(
                                        {
                                            "kind": "corrupt_flac",
                                            "severity": "error",
                                            "file": uri,
                                            "message": f"Sérült FLAC fájl: {err.decode('utf-8', 'replace').strip()[:140]}",
                                        }
                                    )
                        elif self.demo_mode:
                            await asyncio.sleep(0.012)

                    if len(issues) <= 200:
                        self._job["issues"] = list(issues)
                    if self._job["processed"] % 5 == 0 or self._job["processed"] == self._job["total"]:
                        await _emit()
            except asyncio.CancelledError:
                self._job["cancelled"] = True
            finally:
                self._job["running"] = False
                self._job["current_file"] = ""
                self._job["finished_at"] = int(time.time())
                self._job["issues"] = issues[:200]
                await _emit()

        self._task = asyncio.create_task(_worker(), name="library-health-scan")
        return self.get_status()
