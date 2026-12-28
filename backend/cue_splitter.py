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


def scan_cue_albums(root_dir: Path) -> list[dict[str, Any]]:
    """Find folders with exactly one .flac image and a multi-track .cue sheet."""
    if not root_dir or not root_dir.exists() or not root_dir.is_dir():
        return []

    candidates: list[dict[str, Any]] = []
    for dirpath, dirnames, filenames in os.walk(root_dir):
        # Skip hidden dirs and .cue_backup
        dirnames[:] = sorted(
            d for d in dirnames if not d.startswith(".") and d != ".cue_backup"
        )
        folder = Path(dirpath)
        cue_files = sorted(
            f for f in filenames if f.lower().endswith(".cue") and not f.startswith(".")
        )
        flac_files = sorted(
            f for f in filenames if f.lower().endswith(".flac") and not f.startswith(".")
        )
        if not cue_files or len(flac_files) != 1:
            continue

        flac_name = flac_files[0]
        flac_path = folder / flac_name

        # Choose best matching CUE file if multiple exist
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
            if ref_stem == flac_path.stem.lower() or chosen_cue is None:
                chosen_cue = cp
                parsed = p
                if ref_stem == flac_path.stem.lower():
                    break

        if chosen_cue is None or parsed is None:
            continue

        raw_tracks = parsed["tracks"]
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
            rel_folder = str(folder.relative_to(root_dir))
        except ValueError:
            rel_folder = str(folder)

        size_mb = round(flac_path.stat().st_size / (1024 * 1024), 1)
        candidates.append(
            {
                "folder": str(folder),
                "rel_folder": rel_folder,
                "flac_path": str(flac_path),
                "flac_name": flac_name,
                "flac_size_mb": size_mb,
                "cue_path": str(chosen_cue),
                "cue_name": chosen_cue.name,
                "album": album_title,
                "album_artist": album_artist,
                "date": parsed["date"],
                "genre": parsed["genre"],
                "disc": parsed["disc"],
                "track_count": track_count,
                "tracks": tracks_out,
            }
        )

    candidates.sort(key=lambda c: c["rel_folder"].lower())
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

            cmd = [
                ffmpeg,
                "-y",
                "-nostdin",
                "-loglevel",
                "error",
                "-i",
                str(src_flac),
                "-ss",
                f"{float(tr['start_sec']):.6f}",
            ]
            if tr.get("end_sec") is not None:
                cmd.extend(["-to", f"{float(tr['end_sec']):.6f}"])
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
    """Manages scanning and background splitting of FLAC+CUE album images."""

    def __init__(self, music_dir: Path) -> None:
        self.music_dir = music_dir
        self._task: asyncio.Task[None] | None = None
        self._job: dict[str, Any] = self._empty_job()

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

    async def scan(self) -> dict[str, Any]:
        albums = await asyncio.to_thread(scan_cue_albums, self.music_dir)
        return {
            "ffmpeg_available": shutil.which("ffmpeg") is not None,
            "music_dir": str(self.music_dir),
            "albums": albums,
            "count": len(albums),
            "job": self.get_job_status(),
        }

    async def start_job(
        self,
        folders: list[str] | None = None,
        delete_original: bool = False,
        on_progress: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
        on_done: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> dict[str, Any]:
        if self._job.get("running"):
            return self.get_job_status()

        all_candidates = await asyncio.to_thread(scan_cue_albums, self.music_dir)
        if folders:
            wanted = {str(Path(f).resolve()) for f in folders}
            targets = [c for c in all_candidates if str(Path(c["folder"]).resolve()) in wanted]
        else:
            targets = all_candidates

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
        if self._task and not self._task.done():
            self._job["cancelled"] = True
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
