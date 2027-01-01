from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from .mpd_client import COMPILATIONS_ARTIST_KEY, build_format_info, is_compilation_artist

log = logging.getLogger("purestream.demo")


def _seed_catalog() -> list[dict[str, Any]]:
    raw_albums = [
        {
            "artist": "Pink Floyd",
            "album": "The Dark Side of the Moon",
            "year": "1973",
            "genre": "Progressive Rock",
            "audio": "96000:24:2",
            "ext": "flac",
            "tracks": [
                ("Speak to Me", 65),
                ("Breathe (In the Air)", 169),
                ("On the Run", 216),
                ("Time", 413),
                ("The Great Gig in the Sky", 284),
                ("Money", 382),
                ("Us and Them", 469),
                ("Any Colour You Like", 206),
                ("Brain Damage", 226),
                ("Eclipse", 123),
            ],
        },
        {
            "artist": "Miles Davis",
            "album": "Kind of Blue",
            "year": "1959",
            "genre": "Jazz",
            "audio": "192000:24:2",
            "ext": "flac",
            "tracks": [
                ("So What", 562),
                ("Freddie Freeloader", 586),
                ("Blue in Green", 337),
                ("All Blues", 693),
                ("Flamenco Sketches", 566),
            ],
        },
        {
            "artist": "Daft Punk",
            "album": "Random Access Memories",
            "year": "2013",
            "genre": "Electronic",
            "audio": "88200:24:2",
            "ext": "flac",
            "tracks": [
                ("Give Life Back to Music", 274),
                ("The Game of Love", 322),
                ("Giorgio by Moroder", 544),
                ("Within", 228),
                ("Instant Crush", 337),
                ("Lose Yourself to Dance", 353),
                ("Get Lucky", 369),
                ("Contact", 381),
            ],
        },
        {
            "artist": "Dire Straits",
            "album": "Brothers in Arms",
            "year": "1985",
            "genre": "Rock",
            "audio": "96000:24:2",
            "ext": "flac",
            "tracks": [
                ("So Far Away", 312),
                ("Money for Nothing", 506),
                ("Walk of Life", 252),
                ("Your Latest Trick", 393),
                ("Why Worry", 511),
                ("Brothers in Arms", 419),
            ],
        },
        {
            "artist": "Nils Frahm",
            "album": "All Melody",
            "year": "2018",
            "genre": "Ambient / Neoclassical",
            "audio": "96000:24:2",
            "ext": "flac",
            "tracks": [
                ("The Whole Universe Wants to Be Touched", 118),
                ("Sunson", 243),
                ("A Place", 374),
                ("My Friend the Forest", 316),
                ("All Melody", 571),
                ("Fundamental Values", 232),
            ],
        },
        {
            "artist": "Norah Jones",
            "album": "Come Away With Me",
            "year": "2002",
            "genre": "Vocal Jazz",
            "audio": "192000:24:2",
            "ext": "flac",
            "tracks": [
                ("Don't Know Why", 186),
                ("Seven Years", 145),
                ("Cold Cold Heart", 218),
                ("Feelin' the Same Way", 177),
                ("Come Away with Me", 198),
                ("Turn Me On", 154),
                ("The Nearness of You", 189),
            ],
        },
        {
            "artist": "Various Artists",
            "album": "Audiophile Jazz Sampler",
            "year": "2020",
            "genre": "Jazz",
            "audio": "96000:24:2",
            "ext": "flac",
            "track_artists": ["Bill Evans", "Chet Baker", "Nina Simone"],
            "tracks": [
                ("Autumn Leaves", 312),
                ("My Funny Valentine", 278),
                ("Feeling Good", 244),
            ],
        },
        {
            "artist": "various",
            "album": "Midnight Acoustic Collection",
            "year": "2021",
            "genre": "Acoustic",
            "audio": "44100:16:2",
            "ext": "flac",
            "track_artists": ["Nick Drake", "Ólafur Arnalds"],
            "tracks": [
                ("Pink Moon", 125),
                ("Saman", 132),
            ],
        },
    ]

    tracks_out: list[dict[str, Any]] = []
    for alb in raw_albums:
        folder = f"NAS_FLAC/{alb['artist']}/{alb['album']} ({alb['year']})"
        t_artists = alb.get("track_artists") or []
        for idx, (title, dur) in enumerate(alb["tracks"], start=1):
            uri = f"{folder}/{idx:02d} - {title}.{alb['ext']}"
            fmt = build_format_info(uri, alb["audio"], 2400 if "192000" in alb["audio"] else 1600)
            track_artist = t_artists[idx - 1] if idx - 1 < len(t_artists) else alb["artist"]
            tracks_out.append(
                {
                    "file": uri,
                    "title": title,
                    "artist": track_artist,
                    "album_artist": alb["artist"],
                    "album": alb["album"],
                    "date": alb["year"],
                    "genre": alb["genre"],
                    "track": str(idx),
                    "disc": "1",
                    "duration": float(dur),
                    "format": fmt,
                    "_audio": alb["audio"],
                }
            )
    return tracks_out


def _scan_local_audio(music_dir: Path) -> list[dict[str, Any]]:
    if not music_dir.exists() or not music_dir.is_dir():
        return []
    supported = {".flac", ".wav", ".aiff", ".aif", ".m4a", ".mp3", ".ogg", ".opus"}
    found: list[dict[str, Any]] = []
    try:
        from mutagen import File as MutagenFile
    except Exception:
        MutagenFile = None  # type: ignore[assignment]

    for path in sorted(music_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in supported:
            continue
        rel = str(path.relative_to(music_dir))
        title = path.stem
        artist = path.parent.parent.name if path.parent.parent != music_dir else "Helyi előadó"
        album_artist = artist
        album = path.parent.name if path.parent != music_dir else "Helyi album"
        date = ""
        genre = ""
        track_no = "1"
        disc_no = "1"
        duration = 0.0
        audio_spec = "44100:16:2"
        bitrate = 0

        if MutagenFile is not None:
            try:
                mf = MutagenFile(str(path), easy=True)
                if mf is not None:
                    tags = getattr(mf, "tags", None) or {}
                    title = str(tags.get("title", [title])[0])
                    artist = str(tags.get("artist", [artist])[0])
                    album_artist = str(tags.get("albumartist", [artist])[0])
                    album = str(tags.get("album", [album])[0])
                    date = str(tags.get("date", [""])[0])
                    genre = str(tags.get("genre", [""])[0])
                    track_no = str(tags.get("tracknumber", ["1"])[0]).split("/")[0]
                    disc_no = str(tags.get("discnumber", ["1"])[0]).split("/")[0]
                    info = getattr(mf, "info", None)
                    if info is not None:
                        duration = float(getattr(info, "length", 0.0) or 0.0)
                        sr = int(getattr(info, "sample_rate", 44100) or 44100)
                        bits = int(getattr(info, "bits_per_sample", 16) or 16)
                        ch = int(getattr(info, "channels", 2) or 2)
                        br = int(getattr(info, "bitrate", 0) or 0)
                        bitrate = br // 1000 if br > 2000 else br
                        audio_spec = f"{sr}:{bits}:{ch}"
            except Exception:
                pass

        fmt = build_format_info(rel, audio_spec, bitrate)
        found.append(
            {
                "file": rel,
                "title": title,
                "artist": artist,
                "album_artist": album_artist,
                "album": album,
                "date": date,
                "genre": genre,
                "track": track_no,
                "disc": disc_no,
                "duration": round(duration, 2),
                "format": fmt,
                "_audio": audio_spec,
                "_local_path": str(path),
            }
        )
    return found


class DemoMPDClient:
    """In-memory MPD-compatible simulator with real-time monotonic clock."""

    is_demo = True

    def __init__(
        self,
        music_dir: str | None = None,
        on_event: Callable[[list[str]], Awaitable[None]] | None = None,
    ) -> None:
        self._on_event = on_event
        self.version = "0.23.15 (Demo)"
        self.music_dir = music_dir
        self._catalog: list[dict[str, Any]] = _seed_catalog()
        if music_dir:
            local = _scan_local_audio(Path(music_dir))
            if local:
                log.info("Loaded %d local audio files into demo catalog", len(local))
                self._catalog = local + self._catalog

        self._by_uri: dict[str, dict[str, Any]] = {t["file"]: t for t in self._catalog}
        self._queue: list[dict[str, Any]] = []
        self._next_song_id = 1
        self._song_pos: int = 0
        self._state: str = "pause"
        self._base_elapsed: float = 42.0
        self._anchor_mono: float = time.monotonic()
        self._volume: int = 100
        self._repeat: bool = False
        self._random: bool = False
        self._single: bool = False
        self._consume: bool = False
        self._replay_gain_mode: str = "off"
        self._playlists: dict[str, list[str]] = {
            "Esti Audiofil": [],
        }
        self._ticker_task: asyncio.Task[None] | None = None
        self._stopping = False
        self._updating_db = False
        self._artist_aliases: dict[str, str] = {}

    def set_artist_aliases(self, aliases: dict[str, str]) -> bool:
        normalized = {
            str(k).strip().lower(): str(v).strip()
            for k, v in (aliases or {}).items()
            if str(k).strip() and str(v).strip()
        }
        if normalized != self._artist_aliases:
            self._artist_aliases = normalized
            return True
        return False

    def _resolve_artist(self, name: str) -> str:
        s = (name or "").strip()
        if not s:
            return s
        return self._artist_aliases.get(s.lower(), s)

    async def get_raw_artist_albums_map(self) -> tuple[dict[str, list[str]], dict[str, int]]:
        raw_albums: dict[str, list[str]] = {}
        raw_tracks: dict[str, int] = {}
        display_by_low: dict[str, str] = {}
        seen: dict[str, set[str]] = {}
        for t in self._catalog:
            aa = str(t.get("album_artist") or "").strip()
            if not aa or aa == "Ismeretlen előadó" or is_compilation_artist(aa):
                continue
            disp = display_by_low.setdefault(aa.lower(), aa)
            raw_tracks[disp] = raw_tracks.get(disp, 0) + 1
            alb = str(t.get("album") or "").strip()
            ss = seen.setdefault(disp, set())
            if alb and alb.lower() not in ss:
                ss.add(alb.lower())
                raw_albums.setdefault(disp, []).append(alb)
        return raw_albums, raw_tracks

        # Seed initial queue with Pink Floyd album
        pf_tracks = [
            t for t in self._catalog if t["album"] == "The Dark Side of the Moon"
        ]
        if not pf_tracks:
            pf_tracks = self._catalog[:8]
        for t in pf_tracks:
            self._append_queue_item(t)
        self._playlists["Esti Audiofil"] = [t["file"] for t in self._queue[:4]]
        # Start paused on "Time" (track 4) if present
        for idx, item in enumerate(self._queue):
            if item["title"] == "Time":
                self._song_pos = idx
                self._base_elapsed = 38.5
                break

    @property
    def connected(self) -> bool:
        return True

    def _append_queue_item(self, track: dict[str, Any]) -> dict[str, Any]:
        item = {k: v for k, v in track.items() if not k.startswith("_")}
        item["id"] = self._next_song_id
        self._next_song_id += 1
        item["pos"] = len(self._queue)
        self._queue.append(item)
        return item

    def _reindex_queue(self) -> None:
        for i, item in enumerate(self._queue):
            item["pos"] = i

    def _current_elapsed(self) -> float:
        if not self._queue or self._song_pos < 0 or self._song_pos >= len(self._queue):
            return 0.0
        cur = self._queue[self._song_pos]
        if self._state == "play":
            e = self._base_elapsed + (time.monotonic() - self._anchor_mono)
            return max(0.0, min(e, cur["duration"] or e))
        if self._state == "pause":
            return max(0.0, min(self._base_elapsed, cur["duration"] or self._base_elapsed))
        return 0.0

    async def _emit(self, subsystems: list[str]) -> None:
        if self._on_event:
            try:
                await self._on_event(subsystems)
            except Exception as exc:
                log.exception("Demo event callback failed: %s", exc)

    async def start(self) -> None:
        self._stopping = False
        self._ticker_task = asyncio.create_task(self._tick_loop(), name="demo-mpd-tick")

    async def stop(self) -> None:
        self._stopping = True
        if self._ticker_task:
            self._ticker_task.cancel()
            try:
                await self._ticker_task
            except asyncio.CancelledError:
                pass
            self._ticker_task = None

    async def _tick_loop(self) -> None:
        while not self._stopping:
            await asyncio.sleep(0.25)
            if self._state != "play" or not self._queue:
                continue
            cur = self._queue[self._song_pos]
            if cur["duration"] > 0 and self._current_elapsed() >= cur["duration"]:
                await self._advance_on_end()

    async def _advance_on_end(self) -> None:
        if not self._queue:
            self._state = "stop"
            self._base_elapsed = 0.0
            await self._emit(["player"])
            return
        if self._single and self._repeat:
            self._base_elapsed = 0.0
            self._anchor_mono = time.monotonic()
            await self._emit(["player"])
            return
        if self._consume:
            self._queue.pop(self._song_pos)
            self._reindex_queue()
            if not self._queue:
                self._song_pos = 0
                self._state = "stop"
                self._base_elapsed = 0.0
                await self._emit(["player", "playlist"])
                return
            self._song_pos = min(self._song_pos, len(self._queue) - 1)
            self._base_elapsed = 0.0
            self._anchor_mono = time.monotonic()
            await self._emit(["player", "playlist"])
            return
        if self._random and len(self._queue) > 1:
            choices = [i for i in range(len(self._queue)) if i != self._song_pos]
            self._song_pos = random.choice(choices)
            self._base_elapsed = 0.0
            self._anchor_mono = time.monotonic()
            await self._emit(["player"])
            return
        if self._song_pos + 1 < len(self._queue):
            self._song_pos += 1
            self._base_elapsed = 0.0
            self._anchor_mono = time.monotonic()
            await self._emit(["player"])
        elif self._repeat:
            self._song_pos = 0
            self._base_elapsed = 0.0
            self._anchor_mono = time.monotonic()
            await self._emit(["player"])
        else:
            self._state = "stop"
            self._base_elapsed = 0.0
            await self._emit(["player"])

    async def get_player_state(self) -> dict[str, Any]:
        cur = (
            self._queue[self._song_pos]
            if self._queue and 0 <= self._song_pos < len(self._queue)
            else None
        )
        elapsed = self._current_elapsed()
        dur = float(cur["duration"]) if cur else 0.0
        fmt = cur["format"] if cur else build_format_info("", "", None)
        return {
            "source": "mpd",
            "connected": True,
            "state": self._state,
            "elapsed": round(elapsed, 3),
            "duration": round(dur, 3),
            "sync_at_ms": int(time.time() * 1000),
            "volume": self._volume,
            "volume_available": True,
            "repeat": self._repeat,
            "random": self._random,
            "single": self._single,
            "consume": self._consume,
            "song_id": cur["id"] if cur else None,
            "song_pos": self._song_pos if cur else None,
            "playlist_length": len(self._queue),
            "updating_db": self._updating_db,
            "track": cur,
            "format": fmt,
            "demo_mode": True,
        }

    # --- Controls ---
    async def play(self, pos: int | None = None) -> None:
        if not self._queue:
            return
        if pos is not None:
            self._song_pos = max(0, min(int(pos), len(self._queue) - 1))
            self._base_elapsed = 0.0
        elif self._state == "stop":
            self._base_elapsed = 0.0
        self._state = "play"
        self._anchor_mono = time.monotonic()
        await self._emit(["player"])

    async def play_id(self, song_id: int) -> None:
        for i, item in enumerate(self._queue):
            if item["id"] == int(song_id):
                await self.play(i)
                return

    async def pause(self, paused: bool | None = None) -> None:
        if not self._queue:
            return
        target_pause = (self._state == "play") if paused is None else bool(paused)
        if target_pause and self._state == "play":
            self._base_elapsed = self._current_elapsed()
            self._state = "pause"
        elif not target_pause and self._state != "play":
            self._state = "play"
            self._anchor_mono = time.monotonic()
        await self._emit(["player"])

    async def toggle(self) -> None:
        if self._state == "play":
            await self.pause(True)
        elif self._state == "pause":
            await self.pause(False)
        else:
            await self.play()

    async def stop_playback(self) -> None:
        self._state = "stop"
        self._base_elapsed = 0.0
        await self._emit(["player"])

    async def next_track(self) -> None:
        if not self._queue:
            return
        if self._random and len(self._queue) > 1:
            self._song_pos = random.choice(
                [i for i in range(len(self._queue)) if i != self._song_pos]
            )
        else:
            self._song_pos = (self._song_pos + 1) % len(self._queue)
        self._base_elapsed = 0.0
        self._anchor_mono = time.monotonic()
        if self._state == "stop":
            self._state = "play"
        await self._emit(["player"])

    async def previous_track(self) -> None:
        if not self._queue:
            return
        if self._current_elapsed() > 4.0:
            self._base_elapsed = 0.0
            self._anchor_mono = time.monotonic()
        else:
            self._song_pos = (self._song_pos - 1) % len(self._queue)
            self._base_elapsed = 0.0
            self._anchor_mono = time.monotonic()
        await self._emit(["player"])

    async def seek(self, position: float) -> None:
        if not self._queue:
            return
        dur = self._queue[self._song_pos]["duration"]
        if dur <= 0:
            return
        self._base_elapsed = max(0.0, min(float(position), dur or float(position)))
        self._anchor_mono = time.monotonic()
        await self._emit(["player"])

    async def set_volume(self, volume: int) -> None:
        self._volume = max(0, min(100, int(volume)))
        await self._emit(["mixer"])

    async def set_option(self, name: str, value: bool) -> None:
        if name == "repeat":
            self._repeat = bool(value)
        elif name == "random":
            self._random = bool(value)
        elif name == "single":
            self._single = bool(value)
        elif name == "consume":
            self._consume = bool(value)
        else:
            raise ValueError(f"Unsupported option: {name}")
        await self._emit(["options"])

    def invalidate_library_cache(self, hard: bool = False) -> None:
        return None

    async def update_db(self, path: str = "") -> str:
        self._updating_db = True
        await self._emit(["database"])

        async def _finish() -> None:
            await asyncio.sleep(1.5)
            self._updating_db = False
            await self._emit(["database"])

        asyncio.create_task(_finish())
        return "updating_db: 1"

    # --- Queue ---
    async def get_queue(self) -> list[dict[str, Any]]:
        return list(self._queue)

    async def clear_queue(self) -> None:
        self._queue.clear()
        self._song_pos = 0
        self._state = "stop"
        self._base_elapsed = 0.0
        await self._emit(["playlist", "player"])

    async def add_to_queue(self, uri: str) -> None:
        if uri in self._by_uri:
            self._append_queue_item(self._by_uri[uri])
        else:
            # Allow adding folder prefix
            for t in self._catalog:
                if t["file"].startswith(uri):
                    self._append_queue_item(t)
        await self._emit(["playlist"])

    async def play_album(self, artist: str, album: str, start_index: int = 0) -> None:
        tracks = await self.get_album_tracks(artist, album)
        if not tracks:
            return
        self._queue.clear()
        for t in tracks:
            orig = self._by_uri.get(t["file"], t)
            self._append_queue_item(orig)
        self._song_pos = max(0, min(start_index, len(self._queue) - 1))
        self._base_elapsed = 0.0
        self._anchor_mono = time.monotonic()
        self._state = "play"
        await self._emit(["playlist", "player"])

    async def play_track_now(self, uri: str) -> None:
        if uri not in self._by_uri:
            return
        item = self._append_queue_item(self._by_uri[uri])
        self._song_pos = item["pos"]
        self._base_elapsed = 0.0
        self._anchor_mono = time.monotonic()
        self._state = "play"
        await self._emit(["playlist", "player"])

    async def move_queue_item(self, song_id: int, to_pos: int) -> None:
        idx = next((i for i, x in enumerate(self._queue) if x["id"] == int(song_id)), None)
        if idx is None:
            return
        cur_id = self._queue[self._song_pos]["id"] if self._queue else None
        item = self._queue.pop(idx)
        target = max(0, min(int(to_pos), len(self._queue)))
        self._queue.insert(target, item)
        self._reindex_queue()
        if cur_id is not None:
            for i, x in enumerate(self._queue):
                if x["id"] == cur_id:
                    self._song_pos = i
                    break
        await self._emit(["playlist"])

    async def delete_queue_item(self, song_id: int) -> None:
        idx = next((i for i, x in enumerate(self._queue) if x["id"] == int(song_id)), None)
        if idx is None:
            return
        self._queue.pop(idx)
        self._reindex_queue()
        if not self._queue:
            self._song_pos = 0
            self._state = "stop"
            self._base_elapsed = 0.0
        elif idx < self._song_pos:
            self._song_pos -= 1
        elif self._song_pos >= len(self._queue):
            self._song_pos = len(self._queue) - 1
        await self._emit(["playlist", "player"])

    # --- Library ---
    def _clean(self, t: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in t.items() if not k.startswith("_")}

    async def list_albums(
        self,
        q: str = "",
        hires: bool = False,
        genre: str = "",
        year: str = "",
        sort: str = "album",
    ) -> list[dict[str, Any]]:
        grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for t in self._catalog:
            aa = self._resolve_artist(t["album_artist"])
            grouped.setdefault((aa, t["album"]), []).append(t)

        ql = q.strip().lower()
        albums: list[dict[str, Any]] = []
        for (artist, album), tracks in grouped.items():
            if ql and ql not in artist.lower() and ql not in album.lower():
                continue
            first = tracks[0]
            alb_genre = first.get("genre", "")
            alb_year = str(first.get("date", ""))[:4]
            is_hires = any(t["format"].get("is_hires") for t in tracks)
            if hires and not is_hires:
                continue
            if genre and genre.lower() not in alb_genre.lower():
                continue
            if year and year != alb_year:
                continue
            albums.append(
                {
                    "artist": artist,
                    "album": album,
                    "year": alb_year,
                    "genre": alb_genre,
                    "track_count": len(tracks),
                    "total_duration": round(sum(t["duration"] for t in tracks), 2),
                    "cover_file": first["file"],
                    "format": first["format"],
                    "is_hires": is_hires,
                }
            )
        if sort == "artist":
            albums.sort(key=lambda a: (a["artist"].lower(), a["year"], a["album"].lower()))
        elif sort == "year":
            albums.sort(key=lambda a: (a["year"] or "0000", a["album"].lower()), reverse=True)
        else:
            albums.sort(key=lambda a: (a["album"].lower(), a["artist"].lower()))
        return albums

    async def get_album_tracks(self, artist: str, album: str) -> list[dict[str, Any]]:
        target_artist = self._resolve_artist(artist).lower() if artist else ""
        matches = [
            self._clean(t)
            for t in self._catalog
            if t["album"].lower() == album.lower()
            and (
                not artist
                or t["album_artist"].lower() == artist.lower()
                or self._resolve_artist(t["album_artist"]).lower() == target_artist
            )
        ]
        if not matches:
            matches = [self._clean(t) for t in self._catalog if t["album"].lower() == album.lower()]
        matches.sort(
            key=lambda t: (
                int(str(t.get("disc", "1")).split("/")[0] or 1),
                int(str(t.get("track", "0")).split("/")[0] or 0),
            )
        )
        return matches

    async def list_artists(self) -> list[dict[str, Any]]:
        counts: dict[str, int] = {}
        comp_albums: set[tuple[str, str]] = set()
        comp_tracks = 0
        for t in self._catalog:
            aa = str(t.get("album_artist") or "").strip()
            if not aa:
                continue
            if is_compilation_artist(aa):
                comp_albums.add((aa.lower(), t["album"].lower()))
                comp_tracks += 1
            else:
                resolved = self._resolve_artist(aa)
                counts[resolved] = counts.get(resolved, 0) + 1
        result: list[dict[str, Any]] = []
        if comp_albums:
            result.append(
                {
                    "name": COMPILATIONS_ARTIST_KEY,
                    "is_compilation": True,
                    "album_count": len(comp_albums),
                    "track_count": comp_tracks,
                }
            )
        result.extend(
            {"name": name, "track_count": counts[name]}
            for name in sorted(counts.keys(), key=str.lower)
        )
        return result

    async def get_artist_albums(self, artist: str) -> list[dict[str, Any]]:
        albs = await self.list_albums()
        if artist == COMPILATIONS_ARTIST_KEY or is_compilation_artist(artist):
            return [a for a in albs if is_compilation_artist(a["artist"])]
        target = self._resolve_artist(artist).lower()
        return [a for a in albs if a["artist"].lower() == target]

    async def list_genres(self) -> list[str]:
        return sorted({t["genre"] for t in self._catalog if t.get("genre")}, key=str.lower)

    async def list_folders(self, path: str = "") -> dict[str, Any]:
        prefix = path.strip("/")
        dirs_set: set[str] = set()
        files: list[dict[str, Any]] = []
        for t in self._catalog:
            fp = t["file"]
            if prefix:
                if not fp.startswith(prefix + "/"):
                    continue
                rest = fp[len(prefix) + 1 :]
            else:
                rest = fp
            if "/" in rest:
                sub = rest.split("/", 1)[0]
                full = f"{prefix}/{sub}" if prefix else sub
                dirs_set.add(full)
            else:
                files.append(self._clean(t))
        dirs = [{"path": d, "name": d.rsplit("/", 1)[-1]} for d in sorted(dirs_set)]
        return {"path": prefix, "directories": dirs, "files": files, "playlists": list(self._playlists.keys())}

    async def search(self, query: str) -> dict[str, Any]:
        ql = query.strip().lower()
        if not ql:
            return {"albums": [], "artists": [], "tracks": []}
        tracks = [
            self._clean(t)
            for t in self._catalog
            if ql in t["title"].lower()
            or ql in t["artist"].lower()
            or ql in t["album"].lower()
            or ql in t.get("genre", "").lower()
        ]
        albums = await self.list_albums(q=query)
        artists = [
            a
            for a in await self.list_artists()
            if ql in a["name"].lower()
            or (
                a.get("is_compilation")
                and any(kw in ql for kw in ("various", "compilation", "válogat", "valogat", "sampler"))
            )
        ]
        return {"albums": albums[:30], "artists": artists[:20], "tracks": tracks[:60]}

    async def list_playlists(self) -> list[dict[str, Any]]:
        return [{"name": n, "count": len(u)} for n, u in sorted(self._playlists.items())]

    async def save_playlist(self, name: str) -> None:
        clean = name.strip()
        if not clean:
            raise ValueError("Playlist name required")
        self._playlists[clean] = [t["file"] for t in self._queue]
        await self._emit(["stored_playlist"])

    async def load_playlist(self, name: str, replace: bool = True) -> None:
        uris = self._playlists.get(name, [])
        await self.play_uris(uris, start_index=0) if replace else None

    async def play_uris(self, uris: list[str], start_index: int = 0) -> None:
        valid = [u for u in uris if u in self._by_uri]
        if not valid:
            return
        self._queue.clear()
        for u in valid:
            self._append_queue_item(self._by_uri[u])
        self._song_pos = max(0, min(int(start_index), len(self._queue) - 1))
        self._base_elapsed = 0.0
        self._anchor_mono = time.monotonic()
        self._state = "play"
        await self._emit(["playlist", "player"])

    async def play_radio(self, url: str, station: dict[str, Any] | None = None) -> None:
        st = station or {}
        codec = str(st.get("codec") or "STREAM").strip().upper()
        try:
            bitrate = int(st.get("bitrate") or 0)
        except Exception:
            bitrate = 0
        is_hires = codec == "FLAC"
        if bitrate > 0:
            badge = f"{codec} • {bitrate} kbps"
        elif codec == "FLAC":
            badge = "FLAC • Lossless"
        else:
            badge = codec
        fmt = {
            "codec": codec,
            "sample_rate": 0,
            "bits": 0,
            "channels": 2,
            "bitrate": bitrate,
            "is_hires": is_hires,
            "is_dsd": False,
            "badge": badge,
        }
        item = {
            "file": url,
            "title": str(st.get("name") or url),
            "artist": str(st.get("country") or "Webrádió"),
            "album_artist": "Webrádió",
            "album": str(st.get("tags") or "Élő webrádió"),
            "date": "",
            "genre": str(st.get("tags") or "Webrádió"),
            "track": "1",
            "disc": "1",
            "duration": 0.0,
            "format": fmt,
            "is_live": True,
        }
        self._queue.clear()
        self._append_queue_item(item)
        self._song_pos = 0
        self._base_elapsed = 0.0
        self._anchor_mono = time.monotonic()
        self._state = "play"
        await self._emit(["playlist", "player"])

    async def set_replay_gain_mode(self, mode: str) -> None:
        if mode not in ("off", "track", "album", "auto"):
            raise ValueError(f"Unsupported replay_gain_mode: {mode}")
        self._replay_gain_mode = mode
        await self._emit(["options"])

    async def get_replay_gain_mode(self) -> str:
        return self._replay_gain_mode

    def _ensure_outputs(self) -> list[dict[str, Any]]:
        outs = getattr(self, "_outputs", None)
        if outs is None:
            outs = [
                {"id": 0, "name": "Ian Canada TransportPi Digi (Bit-Perfect)", "plugin": "alsa", "enabled": True},
                {"id": 1, "name": "PureStream VU Meter FIFO", "plugin": "fifo", "enabled": True},
            ]
            self._outputs = outs
        return outs

    async def list_outputs(self) -> list[dict[str, Any]]:
        return [dict(o) for o in self._ensure_outputs()]

    async def set_output_enabled(self, name_match: str, enabled: bool) -> bool:
        needle = (name_match or "").strip().lower()
        if not needle:
            return False
        for o in self._ensure_outputs():
            if needle in str(o.get("name") or "").lower():
                o["enabled"] = bool(enabled)
                await self._emit(["output"])
                return True
        return False

    async def get_cover_art(self, file_uri: str) -> tuple[bytes, str] | None:
        t = self._by_uri.get(file_uri)
        if not t or "_local_path" not in t:
            return None
        try:
            from mutagen import File as MutagenFile

            mf = MutagenFile(t["_local_path"])
            if mf is None:
                return None
            # FLAC pictures
            pics = getattr(mf, "pictures", None)
            if pics:
                return bytes(pics[0].data), pics[0].mime or "image/jpeg"
        except Exception:
            pass
        return None
