from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any


class Database:
    """Thread-safe SQLite storage with async wrappers for PureStream."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS album_metadata (
                album_key TEXT PRIMARY KEY,
                artist TEXT NOT NULL,
                album TEXT NOT NULL,
                mbid TEXT,
                year TEXT,
                genres_json TEXT DEFAULT '[]',
                label TEXT,
                bio TEXT,
                bio_source TEXT,
                credits_json TEXT DEFAULT '[]',
                cover_path TEXT,
                manual INTEGER DEFAULT 0,
                fetched_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS artist_metadata (
                artist_key TEXT PRIMARY KEY,
                artist TEXT NOT NULL,
                mbid TEXT,
                country TEXT,
                active_years TEXT,
                bio TEXT,
                bio_source TEXT,
                image_url TEXT,
                manual INTEGER DEFAULT 0,
                fetched_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS track_metadata (
                track_key TEXT PRIMARY KEY,
                artist TEXT NOT NULL,
                title TEXT NOT NULL,
                album TEXT DEFAULT '',
                lang TEXT DEFAULT 'hu',
                mbid TEXT DEFAULT '',
                summary TEXT DEFAULT '',
                summary_source TEXT DEFAULT '',
                recording_date TEXT DEFAULT '',
                studio TEXT DEFAULT '',
                musical_key TEXT DEFAULT '',
                chords TEXT DEFAULT '',
                bpm TEXT DEFAULT '',
                writers_json TEXT DEFAULT '[]',
                musicians_json TEXT DEFAULT '[]',
                genres_json TEXT DEFAULT '[]',
                fetched_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS lyrics_cache (
                track_key TEXT PRIMARY KEY,
                synced_lrc TEXT,
                plain_lyrics TEXT,
                instrumental INTEGER DEFAULT 0,
                fetched_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS favorites (
                file_uri TEXT PRIMARY KEY,
                added_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS custom_themes (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                settings_json TEXT NOT NULL,
                updated_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS nas_mounts (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                protocol TEXT NOT NULL,
                host TEXT NOT NULL,
                share_path TEXT NOT NULL,
                mount_point TEXT NOT NULL,
                username TEXT DEFAULT '',
                password TEXT DEFAULT '',
                options TEXT DEFAULT '',
                enabled INTEGER DEFAULT 1,
                writable INTEGER DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL,
                updated_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS playlists (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                auto_volume INTEGER DEFAULT 1,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS playlist_tracks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                playlist_id TEXT NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
                position INTEGER NOT NULL,
                file_uri TEXT NOT NULL,
                title TEXT DEFAULT '',
                artist TEXT DEFAULT '',
                album TEXT DEFAULT '',
                duration REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS track_loudness (
                file_uri TEXT PRIMARY KEY,
                integrated_lufs REAL NOT NULL,
                true_peak_db REAL DEFAULT -1.0,
                target_lufs REAL DEFAULT -18.0,
                gain_db REAL NOT NULL,
                measured_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS favorite_radios (
                id TEXT PRIMARY KEY,
                stationuuid TEXT DEFAULT '',
                name TEXT NOT NULL,
                url TEXT NOT NULL,
                favicon TEXT DEFAULT '',
                country TEXT DEFAULT '',
                countrycode TEXT DEFAULT '',
                tags TEXT DEFAULT '',
                codec TEXT DEFAULT '',
                bitrate INTEGER DEFAULT 0,
                homepage TEXT DEFAULT '',
                added_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS alarms (
                id TEXT PRIMARY KEY,
                time_hhmm TEXT NOT NULL,
                days_json TEXT DEFAULT '[]',
                source_type TEXT NOT NULL,
                source_artist TEXT DEFAULT '',
                source_album TEXT DEFAULT '',
                source_playlist_id TEXT DEFAULT '',
                source_radio_url TEXT DEFAULT '',
                source_label TEXT DEFAULT '',
                enabled INTEGER DEFAULT 1,
                last_triggered_date TEXT DEFAULT '',
                created_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS track_dr (
                file_uri TEXT PRIMARY KEY,
                dr_score INTEGER NOT NULL,
                rms_db REAL DEFAULT -16.0,
                peak_db REAL DEFAULT -1.0,
                source TEXT DEFAULT '',
                measured_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS play_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_uri TEXT NOT NULL,
                title TEXT DEFAULT '',
                artist TEXT DEFAULT '',
                album TEXT DEFAULT '',
                duration REAL DEFAULT 0,
                source TEXT DEFAULT 'mpd',
                played_at INTEGER NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_play_history_played_at
                ON play_history(played_at DESC);

            CREATE TABLE IF NOT EXISTS artist_merges (
                pair_key TEXT PRIMARY KEY,
                artist_a TEXT NOT NULL,
                artist_b TEXT NOT NULL,
                same_artist INTEGER NOT NULL,
                canonical_name TEXT DEFAULT '',
                source TEXT DEFAULT '',
                confidence TEXT DEFAULT '',
                checked_at INTEGER NOT NULL
            );
            """
        )
        for ddl in (
            "ALTER TABLE nas_mounts ADD COLUMN writable INTEGER DEFAULT 1",
            "ALTER TABLE album_metadata ADD COLUMN manual INTEGER DEFAULT 0",
            "ALTER TABLE artist_metadata ADD COLUMN manual INTEGER DEFAULT 0",
        ):
            try:
                self._conn.execute(ddl)
            except sqlite3.OperationalError:
                pass
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _run(self, fn: Any, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return fn(*args, **kwargs)

    async def run(self, fn: Any, *args: Any, **kwargs: Any) -> Any:
        return await asyncio.to_thread(self._run, fn, *args, **kwargs)

    # --- Album metadata ---
    async def get_album_metadata(self, album_key: str) -> dict[str, Any] | None:
        def _q() -> dict[str, Any] | None:
            row = self._conn.execute(
                "SELECT * FROM album_metadata WHERE album_key = ?", (album_key,)
            ).fetchone()
            if not row:
                return None
            return {
                "album_key": row["album_key"],
                "artist": row["artist"],
                "album": row["album"],
                "mbid": row["mbid"] or "",
                "year": row["year"] or "",
                "genres": json.loads(row["genres_json"] or "[]"),
                "label": row["label"] or "",
                "bio": row["bio"] or "",
                "bio_source": row["bio_source"] or "",
                "credits": json.loads(row["credits_json"] or "[]"),
                "cover_path": row["cover_path"] or "",
                "manual": bool(row["manual"]) if "manual" in row.keys() else False,
                "fetched_at": row["fetched_at"],
            }

        return await self.run(_q)

    async def save_album_metadata(self, data: dict[str, Any]) -> None:
        def _w() -> None:
            self._conn.execute(
                """
                INSERT INTO album_metadata (
                    album_key, artist, album, mbid, year, genres_json, label,
                    bio, bio_source, credits_json, cover_path, manual, fetched_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(album_key) DO UPDATE SET
                    artist=excluded.artist,
                    album=excluded.album,
                    mbid=excluded.mbid,
                    year=excluded.year,
                    genres_json=excluded.genres_json,
                    label=excluded.label,
                    bio=excluded.bio,
                    bio_source=excluded.bio_source,
                    credits_json=excluded.credits_json,
                    cover_path=CASE WHEN excluded.cover_path != '' THEN excluded.cover_path ELSE album_metadata.cover_path END,
                    manual=excluded.manual,
                    fetched_at=excluded.fetched_at
                """,
                (
                    data["album_key"],
                    data["artist"],
                    data["album"],
                    data.get("mbid", ""),
                    data.get("year", ""),
                    json.dumps(data.get("genres", []), ensure_ascii=False),
                    data.get("label", ""),
                    data.get("bio", ""),
                    data.get("bio_source", ""),
                    json.dumps(data.get("credits", []), ensure_ascii=False),
                    data.get("cover_path", ""),
                    1 if data.get("manual") else 0,
                    int(time.time()),
                ),
            )
            self._conn.commit()

        await self.run(_w)

    # --- Artist metadata ---
    async def get_artist_metadata(self, artist_key: str) -> dict[str, Any] | None:
        def _q() -> dict[str, Any] | None:
            row = self._conn.execute(
                "SELECT * FROM artist_metadata WHERE artist_key = ?", (artist_key,)
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["manual"] = bool(d.get("manual"))
            return d

        return await self.run(_q)

    async def save_artist_metadata(self, data: dict[str, Any]) -> None:
        has_img = "image_url" in data and data["image_url"] is not None

        def _w() -> None:
            self._conn.execute(
                """
                INSERT INTO artist_metadata (
                    artist_key, artist, mbid, country, active_years,
                    bio, bio_source, image_url, manual, fetched_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(artist_key) DO UPDATE SET
                    artist=excluded.artist,
                    mbid=excluded.mbid,
                    country=excluded.country,
                    active_years=excluded.active_years,
                    bio=excluded.bio,
                    bio_source=excluded.bio_source,
                    image_url=CASE WHEN ? THEN excluded.image_url ELSE artist_metadata.image_url END,
                    manual=excluded.manual,
                    fetched_at=excluded.fetched_at
                """,
                (
                    data["artist_key"],
                    data["artist"],
                    data.get("mbid", ""),
                    data.get("country", ""),
                    data.get("active_years", ""),
                    data.get("bio", ""),
                    data.get("bio_source", ""),
                    data.get("image_url") if has_img else "",
                    1 if data.get("manual") else 0,
                    int(time.time()),
                    1 if has_img else 0,
                ),
            )
            self._conn.commit()

        await self.run(_w)

    # --- Track metadata ---
    async def get_track_metadata(self, track_key: str) -> dict[str, Any] | None:
        def _q() -> dict[str, Any] | None:
            row = self._conn.execute(
                "SELECT * FROM track_metadata WHERE track_key = ?", (track_key,)
            ).fetchone()
            if not row:
                return None
            return {
                "track_key": row["track_key"],
                "artist": row["artist"],
                "title": row["title"],
                "album": row["album"] or "",
                "lang": row["lang"] or "hu",
                "mbid": row["mbid"] or "",
                "summary": row["summary"] or "",
                "summary_source": row["summary_source"] or "",
                "recording_date": row["recording_date"] or "",
                "studio": row["studio"] or "",
                "musical_key": row["musical_key"] or "",
                "chords": row["chords"] or "",
                "bpm": row["bpm"] or "",
                "writers": json.loads(row["writers_json"] or "[]"),
                "musicians": json.loads(row["musicians_json"] or "[]"),
                "genres": json.loads(row["genres_json"] or "[]"),
                "fetched_at": row["fetched_at"],
            }

        return await self.run(_q)

    async def save_track_metadata(self, data: dict[str, Any]) -> None:
        def _w() -> None:
            self._conn.execute(
                """
                INSERT INTO track_metadata (
                    track_key, artist, title, album, lang, mbid,
                    summary, summary_source, recording_date, studio,
                    musical_key, chords, bpm, writers_json, musicians_json,
                    genres_json, fetched_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(track_key) DO UPDATE SET
                    artist=excluded.artist,
                    title=excluded.title,
                    album=excluded.album,
                    lang=excluded.lang,
                    mbid=excluded.mbid,
                    summary=excluded.summary,
                    summary_source=excluded.summary_source,
                    recording_date=excluded.recording_date,
                    studio=excluded.studio,
                    musical_key=excluded.musical_key,
                    chords=excluded.chords,
                    bpm=excluded.bpm,
                    writers_json=excluded.writers_json,
                    musicians_json=excluded.musicians_json,
                    genres_json=excluded.genres_json,
                    fetched_at=excluded.fetched_at
                """,
                (
                    data["track_key"],
                    data["artist"],
                    data["title"],
                    data.get("album", ""),
                    data.get("lang", "hu"),
                    data.get("mbid", ""),
                    data.get("summary", ""),
                    data.get("summary_source", ""),
                    data.get("recording_date", ""),
                    data.get("studio", ""),
                    data.get("musical_key", ""),
                    data.get("chords", ""),
                    data.get("bpm", ""),
                    json.dumps(data.get("writers", []), ensure_ascii=False),
                    json.dumps(data.get("musicians", []), ensure_ascii=False),
                    json.dumps(data.get("genres", []), ensure_ascii=False),
                    int(time.time()),
                ),
            )
            self._conn.commit()

        await self.run(_w)

    # --- Lyrics ---
    async def get_lyrics(self, track_key: str) -> dict[str, Any] | None:
        def _q() -> dict[str, Any] | None:
            row = self._conn.execute(
                "SELECT * FROM lyrics_cache WHERE track_key = ?", (track_key,)
            ).fetchone()
            if not row:
                return None
            return {
                "track_key": row["track_key"],
                "synced_lrc": row["synced_lrc"] or "",
                "plain_lyrics": row["plain_lyrics"] or "",
                "instrumental": bool(row["instrumental"]),
                "fetched_at": row["fetched_at"],
            }

        return await self.run(_q)

    async def save_lyrics(
        self,
        track_key: str,
        synced_lrc: str,
        plain_lyrics: str,
        instrumental: bool = False,
    ) -> None:
        def _w() -> None:
            self._conn.execute(
                """
                INSERT INTO lyrics_cache (track_key, synced_lrc, plain_lyrics, instrumental, fetched_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(track_key) DO UPDATE SET
                    synced_lrc=excluded.synced_lrc,
                    plain_lyrics=excluded.plain_lyrics,
                    instrumental=excluded.instrumental,
                    fetched_at=excluded.fetched_at
                """,
                (track_key, synced_lrc, plain_lyrics, 1 if instrumental else 0, int(time.time())),
            )
            self._conn.commit()

        await self.run(_w)

    # --- Favorites ---
    async def list_favorites(self) -> list[str]:
        def _q() -> list[str]:
            rows = self._conn.execute(
                "SELECT file_uri FROM favorites ORDER BY added_at DESC"
            ).fetchall()
            return [r["file_uri"] for r in rows]

        return await self.run(_q)

    async def is_favorite(self, file_uri: str) -> bool:
        def _q() -> bool:
            row = self._conn.execute(
                "SELECT 1 FROM favorites WHERE file_uri = ?", (file_uri,)
            ).fetchone()
            return row is not None

        return await self.run(_q)

    async def toggle_favorite(self, file_uri: str) -> bool:
        def _w() -> bool:
            row = self._conn.execute(
                "SELECT 1 FROM favorites WHERE file_uri = ?", (file_uri,)
            ).fetchone()
            if row:
                self._conn.execute("DELETE FROM favorites WHERE file_uri = ?", (file_uri,))
                self._conn.commit()
                return False
            self._conn.execute(
                "INSERT INTO favorites (file_uri, added_at) VALUES (?, ?)",
                (file_uri, int(time.time())),
            )
            self._conn.commit()
            return True

        return await self.run(_w)

    # --- Custom themes ---
    async def list_custom_themes(self) -> list[dict[str, Any]]:
        def _q() -> list[dict[str, Any]]:
            rows = self._conn.execute(
                "SELECT * FROM custom_themes ORDER BY updated_at DESC"
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "settings": json.loads(r["settings_json"] or "{}"),
                    "updated_at": r["updated_at"],
                }
                for r in rows
            ]

        return await self.run(_q)

    async def save_custom_theme(
        self, theme_id: str, name: str, settings: dict[str, Any]
    ) -> dict[str, Any]:
        now = int(time.time())

        def _w() -> None:
            self._conn.execute(
                """
                INSERT INTO custom_themes (id, name, settings_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    settings_json=excluded.settings_json,
                    updated_at=excluded.updated_at
                """,
                (theme_id, name, json.dumps(settings, ensure_ascii=False), now),
            )
            self._conn.commit()

        await self.run(_w)
        return {"id": theme_id, "name": name, "settings": settings, "updated_at": now}

    async def delete_custom_theme(self, theme_id: str) -> None:
        def _w() -> None:
            self._conn.execute("DELETE FROM custom_themes WHERE id = ?", (theme_id,))
            self._conn.commit()

        await self.run(_w)

    # --- NAS Mounts ---
    async def list_nas_mounts(self) -> list[dict[str, Any]]:
        def _q() -> list[dict[str, Any]]:
            rows = self._conn.execute("SELECT * FROM nas_mounts ORDER BY name ASC").fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["enabled"] = bool(d["enabled"])
                d["writable"] = bool(d.get("writable", 1))
                result.append(d)
            return result

        return await self.run(_q)

    async def get_nas_mount(self, mount_id: str) -> dict[str, Any] | None:
        def _q() -> dict[str, Any] | None:
            row = self._conn.execute(
                "SELECT * FROM nas_mounts WHERE id = ?", (mount_id,)
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["enabled"] = bool(d["enabled"])
            d["writable"] = bool(d.get("writable", 1))
            return d

        return await self.run(_q)

    async def save_nas_mount(self, mount: dict[str, Any]) -> dict[str, Any]:
        def _w() -> None:
            self._conn.execute(
                """
                INSERT INTO nas_mounts (
                    id, name, protocol, host, share_path, mount_point,
                    username, password, options, enabled, writable
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name=excluded.name,
                    protocol=excluded.protocol,
                    host=excluded.host,
                    share_path=excluded.share_path,
                    mount_point=excluded.mount_point,
                    username=excluded.username,
                    password=excluded.password,
                    options=excluded.options,
                    enabled=excluded.enabled,
                    writable=excluded.writable
                """,
                (
                    mount["id"],
                    mount["name"],
                    mount["protocol"],
                    mount["host"],
                    mount["share_path"],
                    mount["mount_point"],
                    mount.get("username", ""),
                    mount.get("password", ""),
                    mount.get("options", ""),
                    1 if mount.get("enabled", True) else 0,
                    1 if mount.get("writable", True) else 0,
                ),
            )
            self._conn.commit()

        await self.run(_w)
        return mount

    async def delete_nas_mount(self, mount_id: str) -> None:
        def _w() -> None:
            self._conn.execute("DELETE FROM nas_mounts WHERE id = ?", (mount_id,))
            self._conn.commit()

        await self.run(_w)

    # --- Playlists ---
    async def list_playlists(self) -> list[dict[str, Any]]:
        def _q() -> list[dict[str, Any]]:
            rows = self._conn.execute(
                "SELECT * FROM playlists ORDER BY updated_at DESC, name ASC"
            ).fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                trows = self._conn.execute(
                    "SELECT file_uri, title, artist, album, duration FROM playlist_tracks "
                    "WHERE playlist_id = ? ORDER BY position ASC, id ASC",
                    (r["id"],),
                ).fetchall()
                out.append(
                    {
                        "id": r["id"],
                        "name": r["name"],
                        "description": r["description"] or "",
                        "auto_volume": bool(r["auto_volume"]),
                        "track_count": len(trows),
                        "total_duration": round(sum(float(t["duration"] or 0) for t in trows), 2),
                        "preview_tracks": [
                            {
                                "file": t["file_uri"],
                                "title": t["title"] or "",
                                "artist": t["artist"] or "",
                                "album": t["album"] or "",
                            }
                            for t in trows[:4]
                        ],
                        "created_at": r["created_at"],
                        "updated_at": r["updated_at"],
                    }
                )
            return out

        return await self.run(_q)

    async def get_playlist(self, playlist_id: str) -> dict[str, Any] | None:
        def _q() -> dict[str, Any] | None:
            r = self._conn.execute(
                "SELECT * FROM playlists WHERE id = ?", (playlist_id,)
            ).fetchone()
            if not r:
                return None
            trows = self._conn.execute(
                """
                SELECT pt.id, pt.position, pt.file_uri, pt.title, pt.artist, pt.album, pt.duration,
                       tl.integrated_lufs, tl.true_peak_db, tl.target_lufs, tl.gain_db, tl.measured_at
                FROM playlist_tracks pt
                LEFT JOIN track_loudness tl ON tl.file_uri = pt.file_uri
                WHERE pt.playlist_id = ?
                ORDER BY pt.position ASC, pt.id ASC
                """,
                (playlist_id,),
            ).fetchall()
            tracks: list[dict[str, Any]] = []
            for t in trows:
                loudness = None
                if t["integrated_lufs"] is not None:
                    loudness = {
                        "integrated_lufs": round(float(t["integrated_lufs"]), 2),
                        "true_peak_db": round(float(t["true_peak_db"] or -1.0), 2),
                        "target_lufs": round(float(t["target_lufs"] or -18.0), 2),
                        "gain_db": round(float(t["gain_db"]), 2),
                        "measured_at": t["measured_at"],
                    }
                tracks.append(
                    {
                        "id": t["id"],
                        "position": t["position"],
                        "file": t["file_uri"],
                        "title": t["title"] or "",
                        "artist": t["artist"] or "",
                        "album": t["album"] or "",
                        "duration": float(t["duration"] or 0),
                        "loudness": loudness,
                    }
                )
            return {
                "id": r["id"],
                "name": r["name"],
                "description": r["description"] or "",
                "auto_volume": bool(r["auto_volume"]),
                "track_count": len(tracks),
                "total_duration": round(sum(t["duration"] for t in tracks), 2),
                "tracks": tracks,
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }

        return await self.run(_q)

    async def create_playlist(
        self,
        name: str,
        description: str = "",
        auto_volume: bool = True,
        tracks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        pid = uuid.uuid4().hex[:10]
        now = int(time.time())
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("A playlist neve kötelező")

        def _w() -> None:
            self._conn.execute(
                "INSERT INTO playlists (id, name, description, auto_volume, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (pid, clean_name, description.strip(), 1 if auto_volume else 0, now, now),
            )
            if tracks:
                for idx, tr in enumerate(tracks):
                    uri = str(tr.get("file") or tr.get("uri") or "").strip()
                    if not uri:
                        continue
                    self._conn.execute(
                        "INSERT INTO playlist_tracks (playlist_id, position, file_uri, title, artist, album, duration) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            pid,
                            idx,
                            uri,
                            str(tr.get("title") or uri.rsplit("/", 1)[-1]),
                            str(tr.get("artist") or ""),
                            str(tr.get("album") or ""),
                            float(tr.get("duration") or 0),
                        ),
                    )
            self._conn.commit()

        await self.run(_w)
        created = await self.get_playlist(pid)
        assert created is not None
        return created

    async def update_playlist(
        self,
        playlist_id: str,
        name: str | None = None,
        description: str | None = None,
        auto_volume: bool | None = None,
    ) -> dict[str, Any] | None:
        now = int(time.time())

        def _w() -> bool:
            row = self._conn.execute(
                "SELECT * FROM playlists WHERE id = ?", (playlist_id,)
            ).fetchone()
            if not row:
                return False
            new_name = row["name"] if name is None else (name.strip() or row["name"])
            new_desc = row["description"] if description is None else description.strip()
            new_auto = row["auto_volume"] if auto_volume is None else (1 if auto_volume else 0)
            self._conn.execute(
                "UPDATE playlists SET name=?, description=?, auto_volume=?, updated_at=? WHERE id=?",
                (new_name, new_desc, new_auto, now, playlist_id),
            )
            self._conn.commit()
            return True

        ok = await self.run(_w)
        if not ok:
            return None
        return await self.get_playlist(playlist_id)

    async def delete_playlist(self, playlist_id: str) -> None:
        def _w() -> None:
            self._conn.execute("DELETE FROM playlists WHERE id = ?", (playlist_id,))
            self._conn.commit()

        await self.run(_w)

    async def add_track_to_playlist(
        self, playlist_id: str, track: dict[str, Any]
    ) -> dict[str, Any] | None:
        uri = str(track.get("file") or track.get("uri") or "").strip()
        if not uri:
            raise ValueError("Hiányzó fájl elérési út")
        now = int(time.time())

        def _w() -> bool:
            exists = self._conn.execute(
                "SELECT 1 FROM playlists WHERE id = ?", (playlist_id,)
            ).fetchone()
            if not exists:
                return False
            max_pos = self._conn.execute(
                "SELECT COALESCE(MAX(position), -1) FROM playlist_tracks WHERE playlist_id = ?",
                (playlist_id,),
            ).fetchone()[0]
            self._conn.execute(
                "INSERT INTO playlist_tracks (playlist_id, position, file_uri, title, artist, album, duration) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    playlist_id,
                    int(max_pos) + 1,
                    uri,
                    str(track.get("title") or uri.rsplit("/", 1)[-1]),
                    str(track.get("artist") or ""),
                    str(track.get("album") or ""),
                    float(track.get("duration") or 0),
                ),
            )
            self._conn.execute(
                "UPDATE playlists SET updated_at = ? WHERE id = ?", (now, playlist_id)
            )
            self._conn.commit()
            return True

        ok = await self.run(_w)
        if not ok:
            return None
        return await self.get_playlist(playlist_id)

    async def remove_track_from_playlist(
        self, playlist_id: str, item_id: int
    ) -> dict[str, Any] | None:
        now = int(time.time())

        def _w() -> bool:
            exists = self._conn.execute(
                "SELECT 1 FROM playlists WHERE id = ?", (playlist_id,)
            ).fetchone()
            if not exists:
                return False
            self._conn.execute(
                "DELETE FROM playlist_tracks WHERE playlist_id = ? AND id = ?",
                (playlist_id, int(item_id)),
            )
            rows = self._conn.execute(
                "SELECT id FROM playlist_tracks WHERE playlist_id = ? ORDER BY position ASC, id ASC",
                (playlist_id,),
            ).fetchall()
            for idx, r in enumerate(rows):
                self._conn.execute(
                    "UPDATE playlist_tracks SET position = ? WHERE id = ?", (idx, r["id"])
                )
            self._conn.execute(
                "UPDATE playlists SET updated_at = ? WHERE id = ?", (now, playlist_id)
            )
            self._conn.commit()
            return True

        ok = await self.run(_w)
        if not ok:
            return None
        return await self.get_playlist(playlist_id)

    async def move_playlist_track(
        self, playlist_id: str, item_id: int, to_pos: int
    ) -> dict[str, Any] | None:
        now = int(time.time())

        def _w() -> bool:
            rows = self._conn.execute(
                "SELECT id FROM playlist_tracks WHERE playlist_id = ? ORDER BY position ASC, id ASC",
                (playlist_id,),
            ).fetchall()
            ids = [r["id"] for r in rows]
            if int(item_id) not in ids:
                return False
            ids.remove(int(item_id))
            target = max(0, min(int(to_pos), len(ids)))
            ids.insert(target, int(item_id))
            for idx, tid in enumerate(ids):
                self._conn.execute(
                    "UPDATE playlist_tracks SET position = ? WHERE id = ?", (idx, tid)
                )
            self._conn.execute(
                "UPDATE playlists SET updated_at = ? WHERE id = ?", (now, playlist_id)
            )
            self._conn.commit()
            return True

        ok = await self.run(_w)
        if not ok:
            return None
        return await self.get_playlist(playlist_id)

    # --- Track Loudness (EBU R128 / ReplayGain cache) ---
    async def get_track_loudness(self, file_uri: str) -> dict[str, Any] | None:
        def _q() -> dict[str, Any] | None:
            row = self._conn.execute(
                "SELECT * FROM track_loudness WHERE file_uri = ?", (file_uri,)
            ).fetchone()
            if not row:
                return None
            return dict(row)

        return await self.run(_q)

    async def get_loudness_map(self, file_uris: list[str]) -> dict[str, dict[str, Any]]:
        if not file_uris:
            return {}

        def _q() -> dict[str, dict[str, Any]]:
            placeholders = ",".join("?" for _ in file_uris)
            rows = self._conn.execute(
                f"SELECT * FROM track_loudness WHERE file_uri IN ({placeholders})",
                tuple(file_uris),
            ).fetchall()
            return {r["file_uri"]: dict(r) for r in rows}

        return await self.run(_q)

    async def save_track_loudness(
        self,
        file_uri: str,
        integrated_lufs: float,
        true_peak_db: float,
        target_lufs: float,
        gain_db: float,
    ) -> dict[str, Any]:
        now = int(time.time())

        def _w() -> None:
            self._conn.execute(
                """
                INSERT INTO track_loudness (file_uri, integrated_lufs, true_peak_db, target_lufs, gain_db, measured_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(file_uri) DO UPDATE SET
                    integrated_lufs=excluded.integrated_lufs,
                    true_peak_db=excluded.true_peak_db,
                    target_lufs=excluded.target_lufs,
                    gain_db=excluded.gain_db,
                    measured_at=excluded.measured_at
                """,
                (file_uri, round(integrated_lufs, 2), round(true_peak_db, 2), round(target_lufs, 2), round(gain_db, 2), now),
            )
            self._conn.commit()

        await self.run(_w)
        return {
            "file_uri": file_uri,
            "integrated_lufs": round(integrated_lufs, 2),
            "true_peak_db": round(true_peak_db, 2),
            "target_lufs": round(target_lufs, 2),
            "gain_db": round(gain_db, 2),
            "measured_at": now,
        }

    # --- Favorite Web Radios ---
    async def list_favorite_radios(self) -> list[dict[str, Any]]:
        def _q() -> list[dict[str, Any]]:
            rows = self._conn.execute(
                "SELECT * FROM favorite_radios ORDER BY added_at DESC, name ASC"
            ).fetchall()
            return [dict(r) for r in rows]

        return await self.run(_q)

    async def get_favorite_radio_by_url(self, url: str) -> dict[str, Any] | None:
        clean_url = url.strip()
        if not clean_url:
            return None

        def _q() -> dict[str, Any] | None:
            row = self._conn.execute(
                "SELECT * FROM favorite_radios WHERE LOWER(url) = LOWER(?)",
                (clean_url,),
            ).fetchone()
            return dict(row) if row else None

        return await self.run(_q)

    async def save_favorite_radio(self, station: dict[str, Any]) -> dict[str, Any]:
        name = str(station.get("name") or "").strip()
        url = str(station.get("url") or "").strip()
        if not name:
            raise ValueError("A rádióállomás neve kötelező")
        if not url.startswith(("http://", "https://")):
            raise ValueError("Érvényes HTTP/HTTPS stream URL szükséges")

        stationuuid = str(station.get("stationuuid") or "").strip()
        favicon = str(station.get("favicon") or "").strip()
        country = str(station.get("country") or "").strip()
        countrycode = str(station.get("countrycode") or "").strip().upper()
        tags = str(station.get("tags") or "").strip()
        codec = str(station.get("codec") or "").strip().upper()
        try:
            bitrate = max(0, int(station.get("bitrate") or 0))
        except Exception:
            bitrate = 0
        homepage = str(station.get("homepage") or "").strip()
        now = int(time.time())

        def _w() -> dict[str, Any]:
            existing = self._conn.execute(
                "SELECT * FROM favorite_radios WHERE LOWER(url) = LOWER(?)", (url,)
            ).fetchone()
            if not existing and stationuuid:
                existing = self._conn.execute(
                    "SELECT * FROM favorite_radios WHERE stationuuid = ? AND stationuuid != ''",
                    (stationuuid,),
                ).fetchone()
            if existing:
                radio_id = existing["id"]
                self._conn.execute(
                    """
                    UPDATE favorite_radios
                    SET stationuuid=?, name=?, url=?, favicon=?, country=?, countrycode=?,
                        tags=?, codec=?, bitrate=?, homepage=?
                    WHERE id=?
                    """,
                    (
                        stationuuid or existing["stationuuid"],
                        name,
                        url,
                        favicon or existing["favicon"],
                        country or existing["country"],
                        countrycode or existing["countrycode"],
                        tags or existing["tags"],
                        codec or existing["codec"],
                        bitrate if bitrate > 0 else existing["bitrate"],
                        homepage or existing["homepage"],
                        radio_id,
                    ),
                )
                self._conn.commit()
                row = self._conn.execute(
                    "SELECT * FROM favorite_radios WHERE id = ?", (radio_id,)
                ).fetchone()
                return dict(row)

            radio_id = uuid.uuid4().hex[:10]
            self._conn.execute(
                """
                INSERT INTO favorite_radios (
                    id, stationuuid, name, url, favicon, country, countrycode,
                    tags, codec, bitrate, homepage, added_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    radio_id,
                    stationuuid,
                    name,
                    url,
                    favicon,
                    country,
                    countrycode,
                    tags,
                    codec,
                    bitrate,
                    homepage,
                    now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM favorite_radios WHERE id = ?", (radio_id,)
            ).fetchone()
            return dict(row)

        return await self.run(_w)

    async def delete_favorite_radio(self, radio_id: str) -> bool:
        def _w() -> bool:
            cur = self._conn.execute(
                "DELETE FROM favorite_radios WHERE id = ?", (radio_id,)
            )
            self._conn.commit()
            return cur.rowcount > 0

        return await self.run(_w)

    # --- Alarms ---
    @staticmethod
    def _row_to_alarm(row: sqlite3.Row) -> dict[str, Any]:
        try:
            raw_days = json.loads(row["days_json"] or "[]")
            days = sorted({int(d) for d in raw_days if isinstance(d, (int, str)) and str(d).isdigit() and 0 <= int(d) <= 6})
        except Exception:
            days = []
        return {
            "id": row["id"],
            "time_hhmm": row["time_hhmm"],
            "days": days,
            "source_type": row["source_type"],
            "source_artist": row["source_artist"] or "",
            "source_album": row["source_album"] or "",
            "source_playlist_id": row["source_playlist_id"] or "",
            "source_radio_url": row["source_radio_url"] or "",
            "source_label": row["source_label"] or "",
            "enabled": bool(row["enabled"]),
            "last_triggered_date": row["last_triggered_date"] or "",
            "created_at": row["created_at"],
        }

    @staticmethod
    def _validate_hhmm(value: str) -> str:
        raw = str(value or "").strip()
        parts = raw.split(":")
        if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
            raise ValueError("Érvénytelen időpont formátum (ÓÓ:PP szükséges).")
        h, m = int(parts[0]), int(parts[1])
        if not (0 <= h <= 23 and 0 <= m <= 59):
            raise ValueError("Az időpont 00:00 és 23:59 között lehet.")
        return f"{h:02d}:{m:02d}"

    @staticmethod
    def _sanitize_days(days_in: Any) -> list[int]:
        if not isinstance(days_in, (list, tuple, set)):
            return []
        out: set[int] = set()
        for d in days_in:
            if isinstance(d, bool):
                continue
            try:
                val = int(d)
            except Exception:
                continue
            if 0 <= val <= 6:
                out.add(val)
        return sorted(out)

    async def list_alarms(self) -> list[dict[str, Any]]:
        def _q() -> list[dict[str, Any]]:
            rows = self._conn.execute(
                "SELECT * FROM alarms ORDER BY time_hhmm ASC, created_at ASC"
            ).fetchall()
            return [self._row_to_alarm(r) for r in rows]

        return await self.run(_q)

    async def get_alarm(self, alarm_id: str) -> dict[str, Any] | None:
        def _q() -> dict[str, Any] | None:
            row = self._conn.execute(
                "SELECT * FROM alarms WHERE id = ?", (alarm_id,)
            ).fetchone()
            return self._row_to_alarm(row) if row else None

        return await self.run(_q)

    async def create_alarm(self, data: dict[str, Any]) -> dict[str, Any]:
        time_hhmm = self._validate_hhmm(str(data.get("time_hhmm") or ""))
        source_type = str(data.get("source_type") or "").strip().lower()
        if source_type not in ("album", "playlist", "radio"):
            raise ValueError("Forrástípus csak album, playlist vagy radio lehet.")

        source_artist = str(data.get("source_artist") or "").strip()
        source_album = str(data.get("source_album") or "").strip()
        source_playlist_id = str(data.get("source_playlist_id") or "").strip()
        source_radio_url = str(data.get("source_radio_url") or "").strip()
        source_label = str(data.get("source_label") or "").strip()

        if source_type == "album" and not source_album:
            raise ValueError("Válassz egy albumot az ébresztéshez.")
        if source_type == "playlist" and not source_playlist_id:
            raise ValueError("Válassz egy playlistet az ébresztéshez.")
        if source_type == "radio" and not source_radio_url.startswith(("http://", "https://")):
            raise ValueError("Válassz egy érvényes webrádiót az ébresztéshez.")

        if not source_label:
            if source_type == "album":
                source_label = f"{source_artist} — {source_album}" if source_artist else source_album
            elif source_type == "playlist":
                source_label = "Playlist"
            else:
                source_label = source_radio_url

        days = self._sanitize_days(data.get("days"))
        enabled = 1 if data.get("enabled", True) else 0
        last_triggered_date = str(data.get("last_triggered_date") or "").strip()
        alarm_id = uuid.uuid4().hex[:10]
        now = int(time.time())

        def _w() -> dict[str, Any]:
            self._conn.execute(
                """
                INSERT INTO alarms (
                    id, time_hhmm, days_json, source_type, source_artist, source_album,
                    source_playlist_id, source_radio_url, source_label, enabled,
                    last_triggered_date, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    alarm_id,
                    time_hhmm,
                    json.dumps(days),
                    source_type,
                    source_artist,
                    source_album,
                    source_playlist_id,
                    source_radio_url,
                    source_label,
                    enabled,
                    last_triggered_date,
                    now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM alarms WHERE id = ?", (alarm_id,)).fetchone()
            return self._row_to_alarm(row)

        return await self.run(_w)

    async def update_alarm(
        self, alarm_id: str, patch: dict[str, Any]
    ) -> dict[str, Any] | None:
        def _w() -> dict[str, Any] | None:
            row = self._conn.execute("SELECT * FROM alarms WHERE id = ?", (alarm_id,)).fetchone()
            if not row:
                return None
            cur = self._row_to_alarm(row)
            time_hhmm = (
                self._validate_hhmm(str(patch["time_hhmm"]))
                if "time_hhmm" in patch
                else cur["time_hhmm"]
            )
            days = self._sanitize_days(patch["days"]) if "days" in patch else cur["days"]
            source_type = (
                str(patch["source_type"]).strip().lower()
                if "source_type" in patch
                else cur["source_type"]
            )
            if source_type not in ("album", "playlist", "radio"):
                raise ValueError("Forrástípus csak album, playlist vagy radio lehet.")
            source_artist = str(patch["source_artist"]).strip() if "source_artist" in patch else cur["source_artist"]
            source_album = str(patch["source_album"]).strip() if "source_album" in patch else cur["source_album"]
            source_playlist_id = str(patch["source_playlist_id"]).strip() if "source_playlist_id" in patch else cur["source_playlist_id"]
            source_radio_url = str(patch["source_radio_url"]).strip() if "source_radio_url" in patch else cur["source_radio_url"]
            source_label = str(patch["source_label"]).strip() if "source_label" in patch else cur["source_label"]
            enabled = (1 if bool(patch["enabled"]) else 0) if "enabled" in patch else (1 if cur["enabled"] else 0)
            last_triggered_date = (
                str(patch["last_triggered_date"]).strip()
                if "last_triggered_date" in patch
                else cur["last_triggered_date"]
            )
            self._conn.execute(
                """
                UPDATE alarms SET
                    time_hhmm=?, days_json=?, source_type=?, source_artist=?, source_album=?,
                    source_playlist_id=?, source_radio_url=?, source_label=?, enabled=?,
                    last_triggered_date=?
                WHERE id=?
                """,
                (
                    time_hhmm,
                    json.dumps(days),
                    source_type,
                    source_artist,
                    source_album,
                    source_playlist_id,
                    source_radio_url,
                    source_label,
                    enabled,
                    last_triggered_date,
                    alarm_id,
                ),
            )
            self._conn.commit()
            updated = self._conn.execute("SELECT * FROM alarms WHERE id = ?", (alarm_id,)).fetchone()
            return self._row_to_alarm(updated)

        return await self.run(_w)

    async def delete_alarm(self, alarm_id: str) -> bool:
        def _w() -> bool:
            cur = self._conn.execute("DELETE FROM alarms WHERE id = ?", (alarm_id,))
            self._conn.commit()
            return cur.rowcount > 0

        return await self.run(_w)

    # --- Dynamic Range (DR) ---
    async def get_track_dr(self, file_uri: str) -> dict[str, Any] | None:
        def _q() -> dict[str, Any] | None:
            row = self._conn.execute(
                "SELECT * FROM track_dr WHERE file_uri = ?", (file_uri,)
            ).fetchone()
            return dict(row) if row else None

        return await self.run(_q)

    async def save_track_dr(
        self,
        file_uri: str,
        dr_score: int,
        rms_db: float = -16.0,
        peak_db: float = -1.0,
        source: str = "",
    ) -> dict[str, Any]:
        now_ts = int(time.time())

        def _w() -> dict[str, Any]:
            self._conn.execute(
                """
                INSERT INTO track_dr (file_uri, dr_score, rms_db, peak_db, source, measured_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(file_uri) DO UPDATE SET
                    dr_score=excluded.dr_score,
                    rms_db=excluded.rms_db,
                    peak_db=excluded.peak_db,
                    source=excluded.source,
                    measured_at=excluded.measured_at
                """,
                (file_uri, int(dr_score), float(rms_db), float(peak_db), source, now_ts),
            )
            self._conn.commit()
            return {
                "file_uri": file_uri,
                "dr_score": int(dr_score),
                "rms_db": float(rms_db),
                "peak_db": float(peak_db),
                "source": source,
                "measured_at": now_ts,
            }

        return await self.run(_w)

    async def list_all_track_dr(self) -> dict[str, dict[str, Any]]:
        def _q() -> dict[str, dict[str, Any]]:
            rows = self._conn.execute("SELECT * FROM track_dr").fetchall()
            return {str(r["file_uri"]): dict(r) for r in rows}

        return await self.run(_q)

    # --- Play History & Listening Stats ---
    async def add_play_history(
        self,
        file_uri: str,
        title: str = "",
        artist: str = "",
        album: str = "",
        duration: float = 0.0,
        source: str = "mpd",
        played_at: int | None = None,
    ) -> bool:
        ts = int(played_at if played_at is not None else time.time())

        def _w() -> bool:
            recent = self._conn.execute(
                "SELECT played_at FROM play_history WHERE file_uri = ? ORDER BY played_at DESC LIMIT 1",
                (file_uri,),
            ).fetchone()
            if recent and (ts - int(recent["played_at"])) < 90:
                return False
            self._conn.execute(
                """
                INSERT INTO play_history (file_uri, title, artist, album, duration, source, played_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (file_uri, title, artist, album, float(duration or 0.0), source, ts),
            )
            # Keep DB lean (max 5000 history rows)
            self._conn.execute(
                """
                DELETE FROM play_history
                WHERE id NOT IN (SELECT id FROM play_history ORDER BY played_at DESC LIMIT 5000)
                """
            )
            self._conn.commit()
            return True

        return await self.run(_w)

    async def list_play_history(self, limit: int = 50) -> list[dict[str, Any]]:
        cap = max(1, min(200, int(limit or 50)))

        def _q() -> list[dict[str, Any]]:
            rows = self._conn.execute(
                "SELECT * FROM play_history ORDER BY played_at DESC LIMIT ?", (cap,)
            ).fetchall()
            return [dict(r) for r in rows]

        return await self.run(_q)

    async def get_listening_stats(self) -> dict[str, Any]:
        def _q() -> dict[str, Any]:
            totals = self._conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(duration), 0) AS total_sec FROM play_history"
            ).fetchone()
            top_artists = [
                dict(r)
                for r in self._conn.execute(
                    """
                    SELECT artist, COUNT(*) AS plays, COALESCE(SUM(duration), 0) AS total_sec
                    FROM play_history
                    WHERE artist != ''
                    GROUP BY artist
                    ORDER BY plays DESC, total_sec DESC
                    LIMIT 8
                    """
                ).fetchall()
            ]
            top_albums = [
                dict(r)
                for r in self._conn.execute(
                    """
                    SELECT artist, album, COUNT(*) AS plays, MAX(played_at) AS last_played
                    FROM play_history
                    WHERE album != ''
                    GROUP BY artist, album
                    ORDER BY plays DESC, last_played DESC
                    LIMIT 8
                    """
                ).fetchall()
            ]
            top_tracks = [
                dict(r)
                for r in self._conn.execute(
                    """
                    SELECT file_uri, title, artist, album, COUNT(*) AS plays, MAX(played_at) AS last_played
                    FROM play_history
                    WHERE title != ''
                    GROUP BY file_uri
                    ORDER BY plays DESC, last_played DESC
                    LIMIT 8
                    """
                ).fetchall()
            ]
            album_last_played_rows = self._conn.execute(
                """
                SELECT LOWER(artist) AS a, LOWER(album) AS alb, MAX(played_at) AS last_played
                FROM play_history
                WHERE album != ''
                GROUP BY LOWER(artist), LOWER(album)
                """
            ).fetchall()
            played_albums = {
                f"{r['a']}::{r['alb']}": int(r["last_played"]) for r in album_last_played_rows
            }
            # Plays by day (last 7 days)
            since_ts = int(time.time()) - 6 * 86400
            day_rows = self._conn.execute(
                """
                SELECT strftime('%Y-%m-%d', played_at, 'unixepoch', 'localtime') AS day, COUNT(*) AS plays
                FROM play_history
                WHERE played_at >= ?
                GROUP BY day
                ORDER BY day ASC
                """,
                (since_ts,),
            ).fetchall()
            return {
                "total_plays": int(totals["cnt"] or 0),
                "total_duration_sec": round(float(totals["total_sec"] or 0.0), 1),
                "top_artists": top_artists,
                "top_albums": top_albums,
                "top_tracks": top_tracks,
                "played_albums": played_albums,
                "plays_by_day": [dict(r) for r in day_rows],
            }

        return await self.run(_q)

    # --- Full Backup / Restore ---
    async def export_backup(self, config_dict: dict[str, Any]) -> dict[str, Any]:
        def _q() -> dict[str, Any]:
            app_settings = {}
            for row in self._conn.execute("SELECT key, value_json FROM app_settings").fetchall():
                try:
                    app_settings[row["key"]] = json.loads(row["value_json"])
                except Exception:
                    pass
            favorites = [
                r["file_uri"]
                for r in self._conn.execute("SELECT file_uri FROM favorites ORDER BY added_at ASC").fetchall()
            ]
            custom_themes = []
            for r in self._conn.execute("SELECT id, name, settings_json, updated_at FROM custom_themes").fetchall():
                try:
                    settings = json.loads(r["settings_json"])
                except Exception:
                    settings = {}
                custom_themes.append(
                    {"id": r["id"], "name": r["name"], "settings": settings, "updated_at": r["updated_at"]}
                )
            nas_mounts = [
                dict(r) for r in self._conn.execute("SELECT * FROM nas_mounts").fetchall()
            ]
            playlists = []
            for pl in self._conn.execute("SELECT * FROM playlists ORDER BY created_at ASC").fetchall():
                tracks = [
                    dict(tr)
                    for tr in self._conn.execute(
                        "SELECT position, file_uri, title, artist, album, duration FROM playlist_tracks WHERE playlist_id = ? ORDER BY position ASC",
                        (pl["id"],),
                    ).fetchall()
                ]
                playlists.append({**dict(pl), "tracks": tracks})
            radios = [
                dict(r)
                for r in self._conn.execute("SELECT * FROM favorite_radios ORDER BY added_at ASC").fetchall()
            ]
            alarms = [
                dict(r)
                for r in self._conn.execute("SELECT * FROM alarms ORDER BY created_at ASC").fetchall()
            ]
            return {
                "format": "purestream-backup",
                "version": 1,
                "exported_at": int(time.time()),
                "config": config_dict,
                "app_settings": app_settings,
                "favorites": favorites,
                "custom_themes": custom_themes,
                "nas_mounts": nas_mounts,
                "playlists": playlists,
                "favorite_radios": radios,
                "alarms": alarms,
            }

        return await self.run(_q)

    async def import_backup(self, payload: dict[str, Any]) -> dict[str, int]:
        if not isinstance(payload, dict) or payload.get("format") != "purestream-backup":
            raise ValueError("Érvénytelen PureStream backup fájl.")
        now_ts = int(time.time())

        def _w() -> dict[str, int]:
            counts = {
                "app_settings": 0,
                "favorites": 0,
                "custom_themes": 0,
                "nas_mounts": 0,
                "playlists": 0,
                "favorite_radios": 0,
                "alarms": 0,
            }
            if isinstance(payload.get("app_settings"), dict):
                for k, v in payload["app_settings"].items():
                    self._conn.execute(
                        """
                        INSERT INTO app_settings (key, value_json, updated_at)
                        VALUES (?, ?, ?)
                        ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at
                        """,
                        (str(k), json.dumps(v, ensure_ascii=False), now_ts),
                    )
                    counts["app_settings"] += 1

            if isinstance(payload.get("favorites"), list):
                self._conn.execute("DELETE FROM favorites")
                for uri in payload["favorites"]:
                    if uri:
                        self._conn.execute(
                            "INSERT OR IGNORE INTO favorites (file_uri, added_at) VALUES (?, ?)",
                            (str(uri), now_ts),
                        )
                        counts["favorites"] += 1

            if isinstance(payload.get("custom_themes"), list):
                self._conn.execute("DELETE FROM custom_themes")
                for th in payload["custom_themes"]:
                    if isinstance(th, dict) and th.get("id") and th.get("name"):
                        self._conn.execute(
                            "INSERT OR REPLACE INTO custom_themes (id, name, settings_json, updated_at) VALUES (?, ?, ?, ?)",
                            (
                                str(th["id"]),
                                str(th["name"]),
                                json.dumps(th.get("settings") or {}, ensure_ascii=False),
                                int(th.get("updated_at") or now_ts),
                            ),
                        )
                        counts["custom_themes"] += 1

            if isinstance(payload.get("nas_mounts"), list):
                self._conn.execute("DELETE FROM nas_mounts")
                for m in payload["nas_mounts"]:
                    if isinstance(m, dict) and m.get("id") and m.get("host"):
                        self._conn.execute(
                            """
                            INSERT OR REPLACE INTO nas_mounts (
                                id, name, protocol, host, share_path, mount_point,
                                username, password, options, enabled, writable
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                str(m["id"]),
                                str(m.get("name") or "NAS"),
                                str(m.get("protocol") or "smb"),
                                str(m["host"]),
                                str(m.get("share_path") or ""),
                                str(m.get("mount_point") or f"/mnt/nas/{m['id']}"),
                                str(m.get("username") or ""),
                                str(m.get("password") or ""),
                                str(m.get("options") or ""),
                                1 if m.get("enabled", True) else 0,
                                1 if m.get("writable", True) else 0,
                            ),
                        )
                        counts["nas_mounts"] += 1

            if isinstance(payload.get("playlists"), list):
                self._conn.execute("DELETE FROM playlist_tracks")
                self._conn.execute("DELETE FROM playlists")
                for pl in payload["playlists"]:
                    if isinstance(pl, dict) and pl.get("id") and pl.get("name"):
                        self._conn.execute(
                            """
                            INSERT OR REPLACE INTO playlists (id, name, description, auto_volume, created_at, updated_at)
                            VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                str(pl["id"]),
                                str(pl["name"]),
                                str(pl.get("description") or ""),
                                1 if pl.get("auto_volume", True) else 0,
                                int(pl.get("created_at") or now_ts),
                                int(pl.get("updated_at") or now_ts),
                            ),
                        )
                        for idx, tr in enumerate(pl.get("tracks") or []):
                            if isinstance(tr, dict) and tr.get("file_uri"):
                                self._conn.execute(
                                    """
                                    INSERT INTO playlist_tracks (playlist_id, position, file_uri, title, artist, album, duration)
                                    VALUES (?, ?, ?, ?, ?, ?, ?)
                                    """,
                                    (
                                        str(pl["id"]),
                                        int(tr.get("position", idx)),
                                        str(tr["file_uri"]),
                                        str(tr.get("title") or ""),
                                        str(tr.get("artist") or ""),
                                        str(tr.get("album") or ""),
                                        float(tr.get("duration") or 0.0),
                                    ),
                                )
                        counts["playlists"] += 1

            if isinstance(payload.get("favorite_radios"), list):
                self._conn.execute("DELETE FROM favorite_radios")
                for r in payload["favorite_radios"]:
                    if isinstance(r, dict) and r.get("id") and r.get("url"):
                        self._conn.execute(
                            """
                            INSERT OR REPLACE INTO favorite_radios (
                                id, stationuuid, name, url, favicon, country, countrycode,
                                tags, codec, bitrate, homepage, added_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                str(r["id"]),
                                str(r.get("stationuuid") or ""),
                                str(r.get("name") or r["url"]),
                                str(r["url"]),
                                str(r.get("favicon") or ""),
                                str(r.get("country") or ""),
                                str(r.get("countrycode") or ""),
                                str(r.get("tags") or ""),
                                str(r.get("codec") or ""),
                                int(r.get("bitrate") or 0),
                                str(r.get("homepage") or ""),
                                int(r.get("added_at") or now_ts),
                            ),
                        )
                        counts["favorite_radios"] += 1

            if isinstance(payload.get("alarms"), list):
                self._conn.execute("DELETE FROM alarms")
                for a in payload["alarms"]:
                    if isinstance(a, dict) and a.get("id") and a.get("time_hhmm"):
                        self._conn.execute(
                            """
                            INSERT OR REPLACE INTO alarms (
                                id, time_hhmm, days_json, source_type, source_artist, source_album,
                                source_playlist_id, source_radio_url, source_label, enabled,
                                last_triggered_date, created_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                str(a["id"]),
                                str(a["time_hhmm"]),
                                str(a.get("days_json") or "[]"),
                                str(a.get("source_type") or "album"),
                                str(a.get("source_artist") or ""),
                                str(a.get("source_album") or ""),
                                str(a.get("source_playlist_id") or ""),
                                str(a.get("source_radio_url") or ""),
                                str(a.get("source_label") or ""),
                                1 if a.get("enabled", True) else 0,
                                str(a.get("last_triggered_date") or ""),
                                int(a.get("created_at") or now_ts),
                            ),
                        )
                        counts["alarms"] += 1

            self._conn.commit()
            return counts

        return await self.run(_w)

    # --- Settings KV ---
    async def get_setting(self, key: str, default: Any = None) -> Any:
        def _q() -> Any:
            row = self._conn.execute(
                "SELECT value_json FROM app_settings WHERE key = ?", (key,)
            ).fetchone()
            if not row:
                return default
            try:
                return json.loads(row["value_json"])
            except Exception:
                return default

        return await self.run(_q)

    async def set_setting(self, key: str, value: Any) -> None:
        def _w() -> None:
            self._conn.execute(
                """
                INSERT INTO app_settings (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value_json=excluded.value_json,
                    updated_at=excluded.updated_at
                """,
                (key, json.dumps(value, ensure_ascii=False), int(time.time())),
            )
            self._conn.commit()

        await self.run(_w)

    # --- Artist Merge Cache ---
    async def get_all_artist_merges(self) -> list[dict[str, Any]]:
        def _q() -> list[dict[str, Any]]:
            rows = self._conn.execute(
                "SELECT pair_key, artist_a, artist_b, same_artist, canonical_name, source, confidence, checked_at "
                "FROM artist_merges ORDER BY artist_a COLLATE NOCASE, artist_b COLLATE NOCASE"
            ).fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                out.append(
                    {
                        "pair_key": r["pair_key"],
                        "artist_a": r["artist_a"],
                        "artist_b": r["artist_b"],
                        "same_artist": bool(r["same_artist"]),
                        "canonical_name": r["canonical_name"] or "",
                        "source": r["source"] or "",
                        "confidence": r["confidence"] or "",
                        "checked_at": int(r["checked_at"] or 0),
                    }
                )
            return out

        return await self.run(_q)

    async def save_artist_merge(
        self,
        pair_key: str,
        artist_a: str,
        artist_b: str,
        same_artist: bool,
        canonical_name: str = "",
        source: str = "",
        confidence: str = "",
    ) -> None:
        def _w() -> None:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO artist_merges (
                    pair_key, artist_a, artist_b, same_artist,
                    canonical_name, source, confidence, checked_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pair_key,
                    artist_a,
                    artist_b,
                    1 if same_artist else 0,
                    canonical_name,
                    source,
                    confidence,
                    int(time.time()),
                ),
            )
            self._conn.commit()

        await self.run(_w)

    async def clear_artist_merges(self) -> None:
        def _w() -> None:
            self._conn.execute("DELETE FROM artist_merges")
            self._conn.commit()

        await self.run(_w)
