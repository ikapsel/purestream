from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

log = logging.getLogger("purestream.cue")

_UNSAFE_FS_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_CUE_TIME_RE = re.compile(r"^(\d+):(\d{1,2}):(\d{1,2})$")
_QUOTED_RE = re.compile(r'^"((?:[^"\\]|\\.)*)"')


def sanitize_filename(name: str) -> str:
    cleaned = _UNSAFE_FS_RE.sub("-", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if len(cleaned) > 120:
        cleaned = cleaned[:120].rstrip(" .")
    return cleaned or "Track"


def cue_time_to_seconds(ts: str) -> float | None:
    m = _CUE_TIME_RE.match((ts or "").strip())
    if not m:
        return None
    mm, ss, ff = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return mm * 60.0 + ss + (ff / 75.0)


def _unquote(val: str) -> str:
    s = (val or "").strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return s[1:-1].strip()
    return s


def _read_cue_text(cue_path: Path) -> str:
    raw = cue_path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    for enc in ("utf-8-sig", "utf-8", "cp1250", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def parse_cue_file(cue_path: Path) -> dict[str, Any]:
    """Parse a CUE sheet into album metadata and AUDIO track list."""
    text = _read_cue_text(cue_path)
    album_artist = ""
    album = ""
    date = ""
    genre = ""
    disc = ""
    file_ref = ""
    tracks: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        upper = line.upper()

        if upper.startswith("REM "):
            rest = line[4:].strip()
            r_up = rest.upper()
            if r_up.startswith("DATE "):
                date = _unquote(rest[5:])
            elif r_up.startswith("GENRE "):
                genre = _unquote(rest[6:])
            elif r_up.startswith("DISCNUMBER "):
                disc = _unquote(rest[11:])
            continue

        if upper.startswith("FILE "):
            rest = line[5:].strip()
            qm = _QUOTED_RE.match(rest)
            if qm:
                if not file_ref:
                    file_ref = qm.group(1)
            else:
                if not file_ref:
                    file_ref = rest.split()[0]
            continue

        if upper.startswith("TRACK "):
            parts = line.split()
            if cur is not None:
                tracks.append(cur)
                cur = None
            if len(parts) >= 3 and parts[1].isdigit() and parts[2].upper() == "AUDIO":
                cur = {
                    "track_num": int(parts[1]),
                    "title": "",
                    "artist": "",
                    "index00": None,
                    "index01": None,
                }
            continue

        if upper.startswith("TITLE "):
            val = _unquote(line[6:])
            if cur is None:
                album = val
            else:
                cur["title"] = val
            continue

        if upper.startswith("PERFORMER "):
            val = _unquote(line[10:])
            if cur is None:
                album_artist = val
            else:
                cur["artist"] = val
            continue

        if upper.startswith("INDEX ") and cur is not None:
            parts = line.split()
            if len(parts) >= 3:
                sec = cue_time_to_seconds(parts[2])
                if sec is not None:
                    if parts[1] == "00":
                        cur["index00"] = sec
                    elif parts[1] == "01":
                        cur["index01"] = sec
            continue

    if cur is not None:
        tracks.append(cur)

    valid_tracks = [t for t in tracks if t.get("index01") is not None]
    return {
        "album_artist": album_artist,
        "album": album,
        "date": date,
        "genre": genre,
        "disc": disc,
        "file_ref": file_ref,
        "tracks": valid_tracks,
    }


_SKIP_DIR_NAMES = {
    ".cue_backup",
    "scan",
    "scans",
    "artwork",
    "covers",
    "cover",
    "booklet",
    "booklets",
    "log",
    "logs",
    "@eadir",
    "#recycle",
    "$recycle.bin",
    "system volume information",
}


def _build_cue_candidate(
    folder: Path,
    flac_path: Path,
    cue_path: Path,
    parsed: dict[str, Any],
    base_root: Path,
) -> dict[str, Any]:
    raw_tracks = list(parsed["tracks"])
    raw_tracks.sort(key=lambda t: (t["track_num"], t["index01"] or 0.0))
    track_count = len(raw_tracks)
    pad = 3 if track_count >= 100 else 2

    album_title = parsed["album"] or folder.name
    album_artist = parsed["album_artist"] or (
        raw_tracks[0]["artist"] if raw_tracks else ""
    ) or folder.parent.name

    tracks_out: list[dict[str, Any]] = []
    for idx, t in enumerate(raw_tracks):
        tnum = int(t["track_num"])
        title = t["title"] or f"Track {tnum:0{pad}d}"
        artist = t["artist"] or album_artist
        start_sec = float(t["index01"] or 0.0)
        end_sec: float | None = None
        if idx + 1 < track_count:
            nxt = raw_tracks[idx + 1]
            # Prefer next track's INDEX 01 to avoid cutting into pre-gap unexpectedly,
            # or use INDEX 00 only if strictly after start_sec
            if nxt.get("index00") is not None and float(nxt["index00"]) > start_sec:
                end_sec = float(nxt["index00"])
            else:
                end_sec = float(nxt["index01"] or start_sec)
        out_name = f"{tnum:0{pad}d} - {sanitize_filename(title)}.flac"
        tracks_out.append(
            {
                "track_num": tnum,
                "title": title,
                "artist": artist,
                "start_sec": round(start_sec, 4),
                "end_sec": round(end_sec, 4) if end_sec is not None else None,
                "output_name": out_name,
            }
        )

    try:
        rel_folder = str(folder.relative_to(base_root))
    except ValueError:
        rel_folder = str(folder)

    size_mb = round(flac_path.stat().st_size / (1024 * 1024), 1)
    return {
        "folder": str(folder),
        "rel_folder": rel_folder,
        "flac_path": str(flac_path),
        "flac_name": flac_path.name,
        "flac_size_mb": size_mb,
        "cue_path": str(cue_path),
        "cue_name": cue_path.name,
        "album": album_title,
        "album_artist": album_artist,
        "date": parsed["date"],
        "genre": parsed["genre"],
        "disc": parsed["disc"],
        "track_count": track_count,
        "tracks": tracks_out,
    }


def scan_cue_albums(
    root_dir: Path,
    base_root: Path | None = None,
    on_progress: Callable[[int, str, list[dict[str, Any]]], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> list[dict[str, Any]]:
    """Find folders with unsplit .flac image(s) and matching multi-track .cue sheet(s)."""
    if not root_dir or not root_dir.exists() or not root_dir.is_dir():
        return []

    rel_base = (base_root if base_root is not None else root_dir).resolve()
    candidates: list[dict[str, Any]] = []
    stack: list[Path] = [root_dir.resolve()]
    scanned_dirs = 0
    last_emit_at = time.monotonic()

    def _emit_progress(cur_folder: Path, force: bool = False) -> None:
        nonlocal last_emit_at
        if on_progress is None:
            return
        now = time.monotonic()
        if not force and (scanned_dirs % 15 != 0) and (now - last_emit_at) < 0.35:
            return
        last_emit_at = now
        try:
            rel_cur = str(cur_folder.relative_to(rel_base))
        except ValueError:
            rel_cur = str(cur_folder)
        if rel_cur == ".":
            rel_cur = ""
        try:
            on_progress(scanned_dirs, rel_cur, list(candidates))
        except Exception:
            pass

    while stack:
        if is_cancelled is not None and is_cancelled():
            break
        folder = stack.pop()
        scanned_dirs += 1
        subdirs: list[Path] = []
        cue_files: list[str] = []
        flac_files: list[str] = []

        try:
            with os.scandir(folder) as it:
                for entry in it:
                    name = entry.name
                    if not name or name.startswith("."):
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if name.lower() not in _SKIP_DIR_NAMES:
                                subdirs.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            low = name.lower()
                            if low.endswith(".cue"):
                                cue_files.append(name)
                            elif low.endswith(".flac"):
                                flac_files.append(name)
                    except OSError:
                        continue
        except OSError:
            continue

        if subdirs:
            subdirs.sort(key=lambda p: p.name.lower(), reverse=True)
            stack.extend(subdirs)

        found_here = False
        if cue_files and flac_files:
            cue_files.sort()
            flac_files.sort()
            if len(flac_files) == 1:
                flac_path = folder / flac_files[0]
                flac_stem_low = flac_path.stem.lower()
                chosen_cue: Path | None = None
                parsed: dict[str, Any] | None = None
                for cf in cue_files:
                    cp = folder / cf
                    try:
                        p = parse_cue_file(cp)
                    except Exception:
                        continue
                    if len(p["tracks"]) < 2:
                        continue
                    ref_stem = Path(p["file_ref"]).stem.lower() if p["file_ref"] else ""
                    if ref_stem == flac_stem_low or chosen_cue is None:
                        chosen_cue = cp
                        parsed = p
                        if ref_stem == flac_stem_low:
                            break
                if chosen_cue is not None and parsed is not None:
                    try:
                        candidates.append(
                            _build_cue_candidate(folder, flac_path, chosen_cue, parsed, rel_base)
                        )
                        found_here = True
                    except OSError:
                        pass
            elif len(flac_files) <= len(cue_files):
                # Multi-image folder (e.g. CD1.flac + CD1.cue, CD2.flac + CD2.cue);
                # skips already-split folders where track FLAC count exceeds CUE count.
                by_stem = {Path(fn).stem.lower(): folder / fn for fn in flac_files}
                used_flacs: set[str] = set()
                for cf in cue_files:
                    cp = folder / cf
                    try:
                        p = parse_cue_file(cp)
                    except Exception:
                        continue
                    if len(p["tracks"]) < 2:
                        continue
                    ref_stem = Path(p["file_ref"]).stem.lower() if p["file_ref"] else ""
                    cue_stem = cp.stem.lower()
                    matched_flac: Path | None = None
                    if ref_stem in by_stem and ref_stem not in used_flacs:
                        matched_flac = by_stem[ref_stem]
                        used_flacs.add(ref_stem)
                    elif cue_stem in by_stem and cue_stem not in used_flacs:
                        matched_flac = by_stem[cue_stem]
                        used_flacs.add(cue_stem)
                    if matched_flac is not None:
                        try:
                            candidates.append(
                                _build_cue_candidate(folder, matched_flac, cp, p, rel_base)
                            )
                            found_here = True
                        except OSError:
                            pass

        _emit_progress(folder, force=found_here)

    candidates.sort(key=lambda c: c["rel_folder"].lower())
    _emit_progress(root_dir, force=True)
    return candidates


async def split_cue_album(
    candidate: dict[str, Any],
    delete_original: bool = False,
    on_track_progress: Callable[[int, int, str], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    """Split a single-file FLAC image into numbered, tagged FLAC tracks using ffmpeg."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("Az ffmpeg nincs telepítve — a daraboláshoz szükséges (apt install ffmpeg).")

    folder = Path(candidate["folder"])
    src_flac = Path(candidate["flac_path"])
    src_cue = Path(candidate["cue_path"])

    if not folder.exists() or not src_flac.exists():
        raise RuntimeError(f"A forrásfájl nem található: {src_flac}")
    if not os.access(folder, os.W_OK):
        raise RuntimeError(
            f"A mappa csak olvasható (read-only): {folder}. "
            "Kapcsold be az írható csatolást (RW) a NAS beállításoknál!"
        )

    # Preserve embedded cover pictures from source FLAC if present
    embedded_pics: list[Any] = []
    try:
        from mutagen.flac import FLAC

        src_meta = FLAC(str(src_flac))
        embedded_pics = list(getattr(src_meta, "pictures", []) or [])
    except Exception:
        embedded_pics = []

    tracks = candidate["tracks"]
    total = len(tracks)
    created_files: list[Path] = []
    album_title = candidate["album"]
    album_artist = candidate["album_artist"]
    date = candidate.get("date", "")
    genre = candidate.get("genre", "")
    disc = candidate.get("disc", "")

    try:
        for idx, tr in enumerate(tracks, start=1):
            out_path = folder / tr["output_name"]
            if on_track_progress is not None:
                await on_track_progress(idx, total, tr["output_name"])

            start_sec = float(tr["start_sec"])
            end_sec = tr.get("end_sec")
            cmd = [
                ffmpeg,
                "-y",
                "-nostdin",
                "-loglevel",
                "error",
                "-threads",
                "2",
                "-ss",
                f"{start_sec:.6f}",
                "-i",
                str(src_flac),
            ]
            if end_sec is not None and float(end_sec) > start_sec:
                cmd.extend(["-t", f"{(float(end_sec) - start_sec):.6f}"])
            cmd.extend(
                [
                    "-map",
                    "0:a:0",
                    "-c:a",
                    "flac",
                    "-compression_level",
                    "5",
                    str(out_path),
                ]
            )
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_txt = stderr.decode("utf-8", errors="replace").strip()
                raise RuntimeError(f"ffmpeg hiba ({tr['output_name']}): {err_txt or proc.returncode}")

            if not out_path.exists() or out_path.stat().st_size <= 1024:
                raise RuntimeError(f"Hibás vagy üres kimeneti fájl: {tr['output_name']}")
            with out_path.open("rb") as fh:
                magic = fh.read(4)
            if magic != b"fLaC":
                raise RuntimeError(f"Nem érvényes FLAC fájl keletkezett: {tr['output_name']}")

            created_files.append(out_path)

            # Write Vorbis comments + embedded cover art
            from mutagen.flac import FLAC

            audio = FLAC(str(out_path))
            audio.clear()
            audio["TITLE"] = [str(tr["title"])]
            audio["ARTIST"] = [str(tr["artist"])]
            audio["ALBUMARTIST"] = [str(album_artist)]
            audio["ALBUM"] = [str(album_title)]
            audio["TRACKNUMBER"] = [str(tr["track_num"])]
            audio["TRACKTOTAL"] = [str(total)]
            if date:
                audio["DATE"] = [str(date)]
            if genre:
                audio["GENRE"] = [str(genre)]
            if disc:
                audio["DISCNUMBER"] = [str(disc)]
            if embedded_pics:
                audio.clear_pictures()
                for pic in embedded_pics:
                    audio.add_picture(pic)
            audio.save()
    except Exception:
        # Roll back partial outputs; keep original untouched
        for p in created_files:
            try:
                p.unlink(missing_ok=True)
            except Exception:
                pass
        raise

    archived_to = ""
    if delete_original:
        src_flac.unlink(missing_ok=True)
        src_cue.unlink(missing_ok=True)
    else:
        backup_dir = folder / ".cue_backup"
        backup_dir.mkdir(parents=True, exist_ok=True)
        ignore_file = backup_dir / ".mpdignore"
        if not ignore_file.exists():
            ignore_file.write_text("*\n", encoding="utf-8")
        shutil.move(str(src_flac), str(backup_dir / src_flac.name))
        shutil.move(str(src_cue), str(backup_dir / src_cue.name))
        archived_to = str(backup_dir)

    return {
        "folder": str(folder),
        "album": album_title,
        "artist": album_artist,
        "status": "ok",
        "tracks_created": len(created_files),
        "archived_to": archived_to,
        "error": "",
    }


class CueSplitterService:
    """Manages non-blocking scanning and background splitting of FLAC+CUE album images."""

    def __init__(self, music_dir: Path) -> None:
        self.music_dir = music_dir
        self._task: asyncio.Task[None] | None = None
        self._job: dict[str, Any] = self._empty_job()
        self._scan_task: asyncio.Task[None] | None = None
        self._scan_cancel = False
        self._scan_state: dict[str, Any] = self._empty_scan_state()
        self._cached_candidates: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _empty_scan_state() -> dict[str, Any]:
        return {
            "running": False,
            "cancelled": False,
            "subpath": "",
            "scanned_dirs": 0,
            "current_dir": "",
            "albums": [],
            "count": 0,
            "finished_at": 0.0,
            "error": "",
        }

    def _resolve_scan_root(self, subpath: str = "") -> tuple[Path, str]:
        base = self.music_dir.resolve()
        clean = str(subpath or "").strip().strip("/")
        if not clean:
            return base, ""
        target = (base / clean).resolve()
        try:
            target.relative_to(base)
        except ValueError as exc:
            raise ValueError("Érvénytelen mappa útvonal.") from exc
        if not target.exists() or not target.is_dir():
            return base, ""
        norm = str(target.relative_to(base))
        return target, ("" if norm == "." else norm)

    @staticmethod
    def _candidate_key(cand: dict[str, Any]) -> str:
        return f"{Path(cand['folder']).resolve()}::{Path(cand['flac_path']).resolve()}"

    def _cache_candidates(self, albums: list[dict[str, Any]]) -> None:
        for c in albums:
            try:
                self._cached_candidates[self._candidate_key(c)] = c
            except Exception:
                continue

    def _remove_cached_folder(self, folder_path: str) -> None:
        try:
            norm = str(Path(folder_path).resolve())
        except Exception:
            norm = str(folder_path)
        self._cached_candidates = {
            k: v
            for k, v in self._cached_candidates.items()
            if str(Path(v["folder"]).resolve()) != norm
        }
        remaining = [
            a
            for a in self._scan_state["albums"]
            if str(Path(a["folder"]).resolve()) != norm
        ]
        self._scan_state["albums"] = remaining
        self._scan_state["count"] = len(remaining)

    def get_scan_status(self) -> dict[str, Any]:
        return {
            "ffmpeg_available": shutil.which("ffmpeg") is not None,
            "music_dir": str(self.music_dir),
            "subpath": self._scan_state["subpath"],
            "scan_running": bool(self._scan_state["running"]),
            "scan_cancelled": bool(self._scan_state["cancelled"]),
            "scanned_dirs": int(self._scan_state["scanned_dirs"]),
            "current_dir": self._scan_state["current_dir"],
            "albums": list(self._scan_state["albums"]),
            "count": int(self._scan_state["count"]),
            "finished_at": float(self._scan_state["finished_at"]),
            "error": self._scan_state["error"],
            "job": self.get_job_status(),
        }

    @staticmethod
    def _empty_job() -> dict[str, Any]:
        return {
            "running": False,
            "cancelled": False,
            "ffmpeg_available": shutil.which("ffmpeg") is not None,
            "total_albums": 0,
            "processed_albums": 0,
            "succeeded": 0,
            "failed": 0,
            "current_album": "",
            "current_track": "",
            "current_track_idx": 0,
            "current_track_total": 0,
            "results": [],
        }

    def get_job_status(self) -> dict[str, Any]:
        return {
            **self._job,
            "ffmpeg_available": shutil.which("ffmpeg") is not None,
            "results": list(self._job["results"]),
        }

    async def scan(self, subpath: str = "") -> dict[str, Any]:
        target_root, norm_subpath = self._resolve_scan_root(subpath)
        albums = await asyncio.to_thread(scan_cue_albums, target_root, self.music_dir)
        self._cache_candidates(albums)
        self._scan_state = {
            "running": False,
            "cancelled": False,
            "subpath": norm_subpath,
            "scanned_dirs": len(albums),
            "current_dir": "",
            "albums": list(albums),
            "count": len(albums),
            "finished_at": time.monotonic(),
            "error": "",
        }
        return self.get_scan_status()

    async def start_scan(
        self,
        subpath: str = "",
        force: bool = False,
        wait_seconds: float = 1.8,
        on_progress: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> dict[str, Any]:
        target_root, norm_subpath = self._resolve_scan_root(subpath)

        if self._scan_state["running"] and self._scan_state["subpath"] == norm_subpath and not force:
            return self.get_scan_status()

        if (
            not force
            and not self._scan_state["running"]
            and not self._scan_state["cancelled"]
            and self._scan_state["subpath"] == norm_subpath
            and self._scan_state["finished_at"] > 0
            and (time.monotonic() - self._scan_state["finished_at"]) < 300.0
        ):
            return self.get_scan_status()

        if self._scan_task and not self._scan_task.done():
            self._scan_cancel = True
            try:
                await asyncio.wait_for(self._scan_task, timeout=2.0)
            except (asyncio.TimeoutError, asyncio.CancelledError, Exception):
                self._scan_task.cancel()
                try:
                    await self._scan_task
                except (asyncio.CancelledError, Exception):
                    pass

        self._scan_cancel = False
        self._scan_state = {
            "running": True,
            "cancelled": False,
            "subpath": norm_subpath,
            "scanned_dirs": 0,
            "current_dir": norm_subpath,
            "albums": [],
            "count": 0,
            "finished_at": 0.0,
            "error": "",
        }

        loop = asyncio.get_running_loop()

        async def _emit() -> None:
            if on_progress is not None:
                try:
                    await on_progress(self.get_scan_status())
                except Exception as exc:
                    log.debug("CUE scan progress callback error: %s", exc)

        def _thread_progress(dirs_count: int, rel_cur: str, found_so_far: list[dict[str, Any]]) -> None:
            def _apply() -> None:
                if self._scan_cancel:
                    return
                self._scan_state["scanned_dirs"] = dirs_count
                self._scan_state["current_dir"] = rel_cur
                self._scan_state["albums"] = found_so_far
                self._scan_state["count"] = len(found_so_far)
                if on_progress is not None:
                    loop.create_task(_emit())

            try:
                loop.call_soon_threadsafe(_apply)
            except RuntimeError:
                pass

        async def _scan_worker() -> None:
            await _emit()
            try:
                albums = await asyncio.to_thread(
                    scan_cue_albums,
                    target_root,
                    self.music_dir,
                    _thread_progress,
                    lambda: self._scan_cancel,
                )
                self._cache_candidates(albums)
                self._scan_state["albums"] = list(albums)
                self._scan_state["count"] = len(albums)
                self._scan_state["cancelled"] = bool(self._scan_cancel)
                self._scan_state["current_dir"] = ""
                self._scan_state["finished_at"] = time.monotonic()
            except asyncio.CancelledError:
                self._scan_state["cancelled"] = True
            except Exception as exc:
                log.warning("CUE scan failed (%s): %s", target_root, exc)
                self._scan_state["error"] = str(exc)
            finally:
                self._scan_state["running"] = False
                await _emit()

        self._scan_task = asyncio.create_task(_scan_worker(), name="cue-scan-job")
        if wait_seconds > 0:
            try:
                await asyncio.wait_for(asyncio.shield(self._scan_task), timeout=wait_seconds)
            except (asyncio.TimeoutError, Exception):
                pass
        return self.get_scan_status()

    def cancel_scan(self) -> dict[str, Any]:
        if self._scan_state["running"]:
            self._scan_cancel = True
            self._scan_state["cancelled"] = True
        return self.get_scan_status()

    async def start_job(
        self,
        folders: list[str] | None = None,
        delete_original: bool = False,
        on_progress: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
        on_done: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> dict[str, Any]:
        if self._job.get("running"):
            return self.get_job_status()

        targets: list[dict[str, Any]] = []
        if folders:
            by_folder: dict[str, list[dict[str, Any]]] = {}
            for cand in self._cached_candidates.values():
                try:
                    fk = str(Path(cand["folder"]).resolve())
                except Exception:
                    continue
                by_folder.setdefault(fk, []).append(cand)
            seen_keys: set[str] = set()
            for f in folders:
                try:
                    fp = Path(f).resolve()
                except Exception:
                    continue
                fk = str(fp)
                matched = by_folder.get(fk)
                if not matched and fp.exists() and fp.is_dir():
                    matched = await asyncio.to_thread(scan_cue_albums, fp, self.music_dir)
                    self._cache_candidates(matched)
                for cand in matched or []:
                    ck = self._candidate_key(cand)
                    if ck not in seen_keys:
                        seen_keys.add(ck)
                        targets.append(cand)
        elif self._scan_state["albums"]:
            targets = list(self._scan_state["albums"])
        else:
            targets = await asyncio.to_thread(scan_cue_albums, self.music_dir, self.music_dir)
            self._cache_candidates(targets)

        self._job = {
            "running": True,
            "cancelled": False,
            "ffmpeg_available": shutil.which("ffmpeg") is not None,
            "total_albums": len(targets),
            "processed_albums": 0,
            "succeeded": 0,
            "failed": 0,
            "current_album": "",
            "current_track": "",
            "current_track_idx": 0,
            "current_track_total": 0,
            "results": [],
        }

        async def _emit() -> None:
            if on_progress is not None:
                try:
                    await on_progress(self.get_job_status())
                except Exception as exc:
                    log.debug("CUE progress callback error: %s", exc)

        async def _worker() -> None:
            await _emit()
            try:
                for cand in targets:
                    if self._job["cancelled"]:
                        break
                    self._job["current_album"] = f"{cand['album_artist']} — {cand['album']}"
                    self._job["current_track"] = ""
                    self._job["current_track_idx"] = 0
                    self._job["current_track_total"] = cand["track_count"]
                    await _emit()

                    async def _on_track(idx: int, tot: int, name: str) -> None:
                        self._job["current_track_idx"] = idx
                        self._job["current_track_total"] = tot
                        self._job["current_track"] = name
                        await _emit()

                    try:
                        res = await split_cue_album(
                            cand,
                            delete_original=delete_original,
                            on_track_progress=_on_track,
                        )
                        self._job["succeeded"] += 1
                        self._remove_cached_folder(cand["folder"])
                    except Exception as exc:
                        log.warning("CUE split failed for %s: %s", cand["folder"], exc)
                        res = {
                            "folder": cand["folder"],
                            "album": cand["album"],
                            "artist": cand["album_artist"],
                            "status": "error",
                            "tracks_created": 0,
                            "archived_to": "",
                            "error": str(exc),
                        }
                        self._job["failed"] += 1

                    self._job["processed_albums"] += 1
                    self._job["results"].append(res)
                    await _emit()
            except asyncio.CancelledError:
                self._job["cancelled"] = True
            finally:
                self._job["running"] = False
                self._job["current_album"] = ""
                self._job["current_track"] = ""
                status = self.get_job_status()
                await _emit()
                if on_done is not None:
                    try:
                        await on_done(status)
                    except Exception as exc:
                        log.debug("CUE done callback error: %s", exc)

        self._task = asyncio.create_task(_worker(), name="cue-split-job")
        return self.get_job_status()

    def cancel_job(self) -> dict[str, Any]:
        if self._job.get("running"):
            self._job["cancelled"] = True
        return self.get_job_status()

    async def close(self) -> None:
        self._scan_cancel = True
        if self._scan_task and not self._scan_task.done():
            self._scan_task.cancel()
            try:
                await self._scan_task
            except (asyncio.CancelledError, Exception):
                pass
        if self._task and not self._task.done():
            self._job["cancelled"] = True
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
