from __future__ import annotations

import asyncio
import hashlib
import logging
import random
import time
from typing import Any

import httpx

from .config import AppConfig
from .db import Database

log = logging.getLogger("purestream.history")


class HistoryService:
    """Tracks play history, listening stats, album roulette, and optional scrobbling."""

    def __init__(self, db: Database, config: AppConfig) -> None:
        self.db = db
        self.config = config
        self._http = httpx.AsyncClient(
            timeout=httpx.Timeout(8.0, connect=4.0),
            headers={"User-Agent": "PureStream/1.0"},
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def record_play(self, track: dict[str, Any], source: str = "mpd") -> bool:
        file_uri = str(track.get("file") or "")
        title = str(track.get("title") or "").strip()
        artist = str(track.get("artist") or "").strip()
        album = str(track.get("album") or "").strip()
        duration = float(track.get("duration") or 0.0)
        if not title or file_uri.startswith(("http://", "https://")):
            return False
        if source == "airplay" and title in ("Apple Music (AirPlay)", "AirPlay Stream"):
            return False

        now_ts = int(time.time())
        recorded = await self.db.add_play_history(
            file_uri=file_uri,
            title=title,
            artist=artist,
            album=album,
            duration=duration,
            source=source,
            played_at=now_ts,
        )
        if recorded:
            if self.config.scrobble_listenbrainz_token:
                asyncio.create_task(self._scrobble_listenbrainz(artist, title, album, now_ts))
            if (
                self.config.scrobble_lastfm_api_key
                and self.config.scrobble_lastfm_api_secret
                and self.config.scrobble_lastfm_session_key
            ):
                asyncio.create_task(self._scrobble_lastfm(artist, title, album, now_ts))
        return recorded

    async def _scrobble_listenbrainz(
        self, artist: str, title: str, album: str, ts: int
    ) -> None:
        try:
            payload = {
                "listen_type": "single",
                "payload": [
                    {
                        "listened_at": ts,
                        "track_metadata": {
                            "artist_name": artist,
                            "track_name": title,
                            "release_name": album,
                            "additional_info": {"media_player": "PureStream"},
                        },
                    }
                ],
            }
            resp = await self._http.post(
                "https://api.listenbrainz.org/1/submit-listens",
                headers={"Authorization": f"Token {self.config.scrobble_listenbrainz_token.strip()}"},
                json=payload,
            )
            log.debug("ListenBrainz scrobble %s - %s -> %d", artist, title, resp.status_code)
        except Exception as exc:
            log.debug("ListenBrainz scrobble failed: %s", exc)

    async def _scrobble_lastfm(
        self, artist: str, title: str, album: str, ts: int
    ) -> None:
        try:
            params = {
                "method": "track.scrobble",
                "api_key": self.config.scrobble_lastfm_api_key.strip(),
                "sk": self.config.scrobble_lastfm_session_key.strip(),
                "artist": artist,
                "track": title,
                "timestamp": str(ts),
            }
            if album:
                params["album"] = album
            sig_src = "".join(f"{k}{params[k]}" for k in sorted(params.keys())) + self.config.scrobble_lastfm_api_secret.strip()
            params["api_sig"] = hashlib.md5(sig_src.encode("utf-8")).hexdigest()
            params["format"] = "json"
            resp = await self._http.post("https://ws.audioscrobbler.com/2.0/", data=params)
            log.debug("Last.fm scrobble %s - %s -> %d", artist, title, resp.status_code)
        except Exception as exc:
            log.debug("Last.fm scrobble failed: %s", exc)

    async def get_history(self, limit: int = 40) -> list[dict[str, Any]]:
        return await self.db.list_play_history(limit=limit)

    async def get_stats(self) -> dict[str, Any]:
        return await self.db.get_listening_stats()

    async def get_roulette(self, all_albums: list[dict[str, Any]], count: int = 3) -> list[dict[str, Any]]:
        if not all_albums:
            return []
        stats = await self.db.get_listening_stats()
        played_map: dict[str, int] = stats.get("played_albums") or {}
        scored: list[tuple[float, dict[str, Any]]] = []
        for alb in all_albums:
            key = f"{str(alb.get('artist') or '').lower()}::{str(alb.get('album') or '').lower()}"
            last_ts = played_map.get(key, 0)
            # Unplayed albums get highest priority with slight randomness for fresh picks
            if last_ts == 0:
                priority = 0.0 + random.random() * 0.4
            else:
                priority = 1.0 + (last_ts / 1e11) + random.random() * 0.35
            scored.append((priority, alb))
        scored.sort(key=lambda x: x[0])
        pool = [alb for _, alb in scored[: max(count * 2, 6)]]
        random.shuffle(pool)
        return pool[:count]
