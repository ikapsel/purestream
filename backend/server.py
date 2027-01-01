from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import shutil
import subprocess
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from .analysis import DynamicRangeService, build_signal_path
from .booklet import BookletService
from .config import PROJECT_ROOT, AppConfig, default_theme_settings
from .cue_splitter import CueSplitterService
from .db import Database
from .demo_mpd import DemoMPDClient
from .dsp import DSPService, is_dsp_active, parse_rew_filters
from .health import LibraryHealthService
from .history import HistoryService
from .loudness import LoudnessService
from .metadata import (
    MetadataService,
    artist_pair_key,
    build_artist_alias_map,
    find_similar_artist_pairs,
)
from .mpd_client import MPDClient, build_format_info
from .radio import RadioService
from .scheduler import SchedulerService
from .shairport import ShairportMonitor
from .system import (
    AUDIO_OUTPUT_PROFILES,
    apply_audio_output,
    detect_active_boot_overlay,
    detect_alsa_info,
    detect_alsa_playback_cards,
    get_audio_profile,
    get_system_info,
    is_mounted,
    mount_nas_share,
    resolve_audio_output_device,
    safe_power_action,
    unmount_nas_share,
)
from .vu_tap import VUMeterTap

log = logging.getLogger("purestream.server")


class _RevalidatingStaticFiles(StaticFiles):
    """Ensure browsers always revalidate frontend assets (.js/.css/.html/sw.js)."""

    async def get_response(self, path: str, scope: Any) -> Response:
        resp = await super().get_response(path, scope)
        if path.endswith((".js", ".css", ".html", ".json")) or path == "":
            resp.headers["Cache-Control"] = "no-cache"
        return resp


class PureStreamHub:
    """Coordinates MPD / DemoMPD, Shairport-Sync, Metadata, DB, and WebSocket clients."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.data_dir = config.resolved_data_dir()
        self.backgrounds_dir = self.data_dir / "backgrounds"
        self.backgrounds_dir.mkdir(parents=True, exist_ok=True)
        self.db = Database(self.data_dir / "purestream.db")
        self.metadata = MetadataService(self.db, self.data_dir)
        self.cue_splitter = CueSplitterService(Path(config.music_dir))
        self.loudness = LoudnessService(
            self.db, Path(config.music_dir), demo_mode=config.demo_mode
        )
        self.analysis = DynamicRangeService(
            self.db, Path(config.music_dir), demo_mode=config.demo_mode
        )
        self.booklets = BookletService(
            Path(config.music_dir), demo_mode=config.demo_mode
        )
        self.history = HistoryService(self.db, self.config)
        self.dsp = DSPService(
            self.db,
            self.data_dir,
            demo_mode=config.demo_mode,
            on_route_change=self._apply_dsp_audio_route,
        )
        self.health = LibraryHealthService(
            Path(config.music_dir), demo_mode=config.demo_mode
        )
        self.radio = RadioService()
        self.scheduler = SchedulerService(
            self.db,
            on_alarm_trigger=self._on_alarm_trigger,
            on_sleep_expire=self._on_sleep_expire,
            on_change=self._on_scheduler_change,
            get_nightly_rescan_config=lambda: (
                bool(self.config.auto_rescan_enabled),
                str(self.config.auto_rescan_time or "03:00"),
            ),
            on_nightly_rescan=self._on_nightly_rescan,
        )
        self._last_logged_play_key = ""
        self._last_played_track: dict[str, Any] | None = None
        self._last_played_format: dict[str, Any] | None = None
        self._last_played_loaded: bool = False
        self.playback_context: str = "album"
        self.active_playlist_id: str = ""
        self.active_playlist_name: str = ""
        self.active_radio: dict[str, Any] | None = None
        self.replay_gain_mode: str = "off"
        self.ws_clients: set[WebSocket] = set()
        self._sync_task: asyncio.Task[None] | None = None
        self._boot_mount_task: asyncio.Task[None] | None = None
        self._artist_dedup_task: asyncio.Task[None] | None = None
        self._artist_dedup_lock = asyncio.Lock()
        self._booklet_cache: dict[tuple[str, str, str], tuple[float, dict[str, Any]]] = {}
        self._stopping = False

        if config.demo_mode:
            self.player: MPDClient | DemoMPDClient = DemoMPDClient(
                music_dir=config.music_dir if config.music_dir != "/mnt/nas" else None,
                on_event=self._on_mpd_event,
            )
        else:
            self.player = MPDClient(
                host=config.mpd_host,
                port=config.mpd_port,
                on_event=self._on_mpd_event,
            )

        self.shairport = ShairportMonitor(
            pipe_path=config.shairport_metadata_pipe,
            on_change=self._on_shairport_change,
        )
        self.vu_tap = VUMeterTap(
            fifo_path=config.mpd_fifo_path,
            has_clients=lambda: bool(self.ws_clients),
            on_levels=self._on_vu_levels,
        )
        self._last_state: dict[str, Any] = {}

    async def start(self) -> None:
        self._stopping = False
        await self.dsp.get_config()
        resolved_dev, prof, _ = resolve_audio_output_device(
            self.config.audio_output_profile,
            self.config.audio_alsa_device,
            demo_mode=self.config.demo_mode,
        )
        self.dsp.set_audio_output(resolved_dev, prof.get("camilla_format"))
        try:
            cached_merges = await self.db.get_all_artist_merges()
            alias_map = build_artist_alias_map(cached_merges)
            if hasattr(self.player, "set_artist_aliases"):
                self.player.set_artist_aliases(alias_map)
        except Exception as exc:
            log.debug("Failed to load cached artist merges on boot: %s", exc)
        await self.player.start()
        if self.config.pure_mode:
            self.vu_tap.set_muted(True)
            await self.player.set_output_enabled("PureStream VU Meter FIFO", False)
        if self.config.demo_mode:
            await self._seed_demo_playlists()
        if not self.config.demo_mode:
            await self.shairport.start()
            await self.vu_tap.start()
            self._boot_mount_task = asyncio.create_task(
                self._auto_mount_nas_on_boot(), name="nas-boot-mount"
            )
        await self.scheduler.start()
        self._sync_task = asyncio.create_task(self._periodic_sync(), name="ws-sync")
        self._schedule_artist_dedup(delay=4.0)

    def _schedule_artist_dedup(self, delay: float = 3.0) -> None:
        if self._stopping:
            return
        if self._artist_dedup_task and not self._artist_dedup_task.done():
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return

        async def _runner() -> None:
            try:
                if delay > 0:
                    await asyncio.sleep(delay)
                if not self._stopping:
                    await self.reconcile_similar_artists(force=False)
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                log.debug("Background artist reconciliation failed: %s", exc)

        self._artist_dedup_task = loop.create_task(_runner(), name="artist-dedup")

    async def reconcile_similar_artists(self, force: bool = False) -> dict[str, Any]:
        async with self._artist_dedup_lock:
            if not hasattr(self.player, "get_raw_artist_albums_map"):
                return {"candidates": 0, "checked": 0, "merged_aliases": 0, "aliases": {}}
            try:
                raw_albums, raw_tracks = await self.player.get_raw_artist_albums_map()
            except Exception as exc:
                log.debug("Failed to load raw artist map for dedup: %s", exc)
                return {"candidates": 0, "checked": 0, "merged_aliases": 0, "aliases": {}}

            pairs = find_similar_artist_pairs(list(raw_albums.keys()))
            existing_rows = await self.db.get_all_artist_merges()
            by_key = {r["pair_key"]: r for r in existing_rows}
            now_ts = int(time.time())
            newly_checked = 0

            for a, b in pairs:
                if self._stopping:
                    break
                pk = artist_pair_key(a, b)
                cached = by_key.get(pk)
                if cached and not force:
                    conf = cached.get("confidence", "")
                    ttl = 60 * 60 * 24 * 30 if conf in ("album_id_match", "distinct_artist_ids") else 60 * 60 * 24
                    if (now_ts - int(cached.get("checked_at") or 0)) < ttl:
                        continue
                res = await self.metadata.verify_same_artist_online(
                    a,
                    raw_albums.get(a, []),
                    b,
                    raw_albums.get(b, []),
                    track_count_a=raw_tracks.get(a, 0),
                    track_count_b=raw_tracks.get(b, 0),
                )
                await self.db.save_artist_merge(
                    pk,
                    a,
                    b,
                    bool(res["same_artist"]),
                    str(res.get("canonical_name") or ""),
                    str(res.get("source") or ""),
                    str(res.get("confidence") or ""),
                )
                newly_checked += 1

            all_merges = await self.db.get_all_artist_merges()
            alias_map = build_artist_alias_map(all_merges, track_counts=raw_tracks)
            changed = False
            if hasattr(self.player, "set_artist_aliases"):
                changed = bool(self.player.set_artist_aliases(alias_map))
            if changed:
                try:
                    await self.player.list_artists()
                except Exception as exc:
                    log.debug("Failed to refresh artists cache after alias update: %s", exc)
                await self.broadcast({"type": "library_updated", "reason": "artist_merges"})

            if newly_checked or changed:
                log.info(
                    "Artist dedup done: %d candidates, %d checked, %d aliases (changed=%s)",
                    len(pairs),
                    newly_checked,
                    len(alias_map),
                    changed,
                )
            return {
                "candidates": len(pairs),
                "checked": newly_checked,
                "merged_aliases": len(alias_map),
                "aliases": alias_map,
            }

    async def _auto_mount_nas_on_boot(self) -> None:
        """Automatically mount enabled NAS shares after Raspberry Pi boot with retries."""
        try:
            mounts = await self.db.list_nas_mounts()
        except Exception as exc:
            log.debug("Failed to list NAS mounts on boot: %s", exc)
            return
        enabled = [m for m in mounts if m.get("enabled", True)]
        if not enabled:
            return
        mounted_any = False
        for m in enabled:
            if self._stopping:
                return
            mp = str(m.get("mount_point") or "")
            if mp and is_mounted(mp):
                continue
            for attempt in range(1, 4):
                if self._stopping:
                    return
                res = await mount_nas_share(m, demo_mode=False)
                if res.get("ok"):
                    log.info("Auto-mounted NAS '%s' on attempt %d: %s", m.get("name"), attempt, mp)
                    mounted_any = True
                    break
                log.warning(
                    "Auto-mount NAS '%s' attempt %d/3 failed: %s",
                    m.get("name"),
                    attempt,
                    res.get("message"),
                )
                if attempt < 3:
                    await asyncio.sleep(5.0)
        if mounted_any and not self._stopping:
            if hasattr(self.player, "invalidate_library_cache"):
                self.player.invalidate_library_cache()
            try:
                await self.player.update_db()
            except Exception as exc:
                log.debug("Post-automount MPD update failed: %s", exc)

    async def _seed_demo_playlists(self) -> None:
        existing = await self.db.list_playlists()
        if existing:
            return
        wanted = [
            ("Pink Floyd", "Time"),
            ("Miles Davis", "So What"),
            ("Dire Straits", "Brothers in Arms"),
            ("Daft Punk", "Get Lucky"),
        ]
        tracks: list[dict[str, Any]] = []
        for artist, title in wanted:
            res = await self.player.search(title)
            match = next(
                (t for t in res.get("tracks", []) if t.get("artist") == artist and t.get("title") == title),
                None,
            )
            if match:
                tracks.append(match)
        if tracks:
            await self.db.create_playlist(
                name="Esti Audiofil",
                description="Vegyes korszakú referencia dalok (automatikus hangerő-illesztéssel)",
                auto_volume=True,
                tracks=tracks,
            )

    async def apply_playback_context(
        self,
        context: str,
        playlist: dict[str, Any] | None = None,
        radio_station: dict[str, Any] | None = None,
    ) -> None:
        if context == "playlist" and playlist is not None:
            self.playback_context = "playlist"
            self.active_playlist_id = str(playlist.get("id", ""))
            self.active_playlist_name = str(playlist.get("name", ""))
            self.active_radio = None
            want_rg = bool(self.config.playlist_auto_volume and playlist.get("auto_volume", True))
            mode = "track" if want_rg else "off"
        elif context == "radio" and radio_station is not None:
            self.playback_context = "radio"
            self.active_playlist_id = ""
            self.active_playlist_name = ""
            self.active_radio = dict(radio_station)
            mode = "off"
        else:
            self.playback_context = "album"
            self.active_playlist_id = ""
            self.active_playlist_name = ""
            self.active_radio = None
            mode = "off"
        try:
            await self.player.set_replay_gain_mode(mode)
        except Exception as exc:
            log.debug("Failed to set replay_gain_mode=%s: %s", mode, exc)
        self.replay_gain_mode = mode

    async def trigger_alarm_playback(self, alarm: dict[str, Any]) -> None:
        stype = str(alarm.get("source_type") or "")
        if stype == "album":
            await self.apply_playback_context("album")
            await self.player.play_album(
                str(alarm.get("source_artist") or ""),
                str(alarm.get("source_album") or ""),
                0,
            )
        elif stype == "playlist":
            pid = str(alarm.get("source_playlist_id") or "")
            pl = await self.db.get_playlist(pid)
            if pl and pl.get("tracks"):
                await self.apply_playback_context("playlist", pl)
                await self.player.play_uris([t["file"] for t in pl["tracks"]], 0)
        elif stype == "radio":
            url = str(alarm.get("source_radio_url") or "")
            if url:
                fav = await self.db.get_favorite_radio_by_url(url)
                station = fav or {
                    "name": str(alarm.get("source_label") or url),
                    "url": url,
                    "country": "Webrádió",
                }
                await self.apply_playback_context("radio", radio_station=station)
                await self.player.play_radio(url, station=station)

    async def _on_alarm_trigger(self, alarm: dict[str, Any]) -> None:
        await self.trigger_alarm_playback(alarm)
        st = await self.get_full_state()
        await self.broadcast({"type": "state", "data": st, "subsystems": ["player", "playlist"]})
        await self.broadcast({"type": "queue", "data": await self.player.get_queue()})
        label = alarm.get("source_label") or alarm.get("time_hhmm") or "Ébresztés"
        await self.broadcast(
            {
                "type": "timer_event",
                "data": {"kind": "alarm_triggered", "message": f"Ébresztés elindult: {label}"},
            }
        )

    async def _on_sleep_expire(self) -> None:
        await self.player.stop_playback()
        st = await self.get_full_state()
        await self.broadcast({"type": "state", "data": st, "subsystems": ["player"]})
        await self.broadcast(
            {
                "type": "timer_event",
                "data": {"kind": "sleep_expired", "message": "Elalvásidőzítő lejárt — a lejátszás leállt."},
            }
        )

    async def _on_scheduler_change(self) -> None:
        await self.broadcast({"type": "state", "data": await self.get_full_state()})

    async def _on_nightly_rescan(self) -> None:
        log.info("Running scheduled nightly library rescan...")
        if self.config.auto_split_cue:
            scan = await self.cue_splitter.scan()
            if scan["count"] > 0 and scan["ffmpeg_available"]:
                await self.cue_splitter.start_job(delete_original=self.config.cue_delete_original)
        await self.player.update_db()
        await self.broadcast(
            {
                "type": "timer_event",
                "data": {"kind": "nightly_rescan", "message": "Éjszakai könyvtár-frissítés lefutott."},
            }
        )

    async def _maybe_record_play(self, st: dict[str, Any]) -> None:
        if st.get("state") != "play":
            return
        if st.get("playback_context") == "radio" and st.get("source") != "airplay":
            return
        track = st.get("track") or {}
        uri = str(track.get("file") or "")
        if not uri:
            return
        elapsed = float(st.get("elapsed") or 0.0)
        duration = float(st.get("duration") or track.get("duration") or 0.0)
        threshold = 20.0 if duration <= 0 else min(20.0, duration * 0.4)
        key = f"{uri}::{track.get('title', '')}"
        if elapsed >= threshold and key != self._last_logged_play_key:
            self._last_logged_play_key = key
            await self.history.record_play(track, source=str(st.get("source") or "mpd"))

    async def stop(self) -> None:
        self._stopping = True
        if self._boot_mount_task:
            self._boot_mount_task.cancel()
            try:
                await self._boot_mount_task
            except asyncio.CancelledError:
                pass
        if self._artist_dedup_task:
            self._artist_dedup_task.cancel()
            try:
                await self._artist_dedup_task
            except asyncio.CancelledError:
                pass
        if self._sync_task:
            self._sync_task.cancel()
            try:
                await self._sync_task
            except asyncio.CancelledError:
                pass
        await self.scheduler.stop()
        await self.vu_tap.stop()
        await self.shairport.stop()
        await self.player.stop()
        await self.cue_splitter.close()
        await self.health.close()
        await self.history.close()
        await self.radio.close()
        await self.metadata.close()
        self.db.close()

    async def _apply_dsp_audio_route(self, dsp_active: bool) -> None:
        if self.config.demo_mode or not shutil.which("camilladsp"):
            return
        try:
            outputs = await self.player.list_outputs()
        except Exception:
            return
        has_camilla = any("camilladsp" in str(o.get("name") or "").lower() for o in outputs)
        if not has_camilla:
            return
        direct_out = next(
            (
                o
                for o in outputs
                if str(o.get("plugin") or "").lower() == "alsa"
                and "camilladsp" not in str(o.get("name") or "").lower()
            ),
            None,
        )
        direct_name = str(direct_out["name"]) if direct_out else "TransportPi Digi"
        if dsp_active:
            await self.player.set_output_enabled(direct_name, False)
            res = await asyncio.to_thread(
                subprocess.run,
                ["sudo", "systemctl", "restart", "camilladsp"],
                capture_output=True,
                timeout=8,
            )
            alive = False
            if res.returncode == 0:
                await asyncio.sleep(0.4)
                chk = await asyncio.to_thread(
                    subprocess.run,
                    ["systemctl", "is-active", "--quiet", "camilladsp"],
                    capture_output=True,
                    timeout=3,
                )
                alive = chk.returncode == 0
            if alive:
                await self.player.set_output_enabled("CamillaDSP", True)
            else:
                log.warning("CamillaDSP failed to stay active; rolling back to direct ALSA.")
                await self.player.set_output_enabled("CamillaDSP", False)
                await self.player.set_output_enabled(direct_name, True)
        else:
            await self.player.set_output_enabled("CamillaDSP", False)
            await asyncio.to_thread(
                subprocess.run,
                ["sudo", "systemctl", "stop", "camilladsp"],
                capture_output=True,
                timeout=8,
            )
            await self.player.set_output_enabled(direct_name, True)

    async def apply_pure_mode(self, enabled: bool) -> dict[str, Any]:
        flag = bool(enabled)
        self.config.pure_mode = flag
        if not self.config.demo_mode:
            try:
                self.config.save()
            except Exception as exc:
                log.debug("Failed to persist pure_mode: %s", exc)
        if flag:
            await self.dsp.disable_all_for_pure()
            self.vu_tap.set_muted(True)
            await self.player.set_output_enabled("PureStream VU Meter FIFO", False)
        else:
            self.vu_tap.set_muted(False)
            await self.player.set_output_enabled("PureStream VU Meter FIFO", True)
        st = await self.get_full_state()
        await self.broadcast({"type": "state", "data": st})
        return st

    async def get_full_state(self) -> dict[str, Any]:
        if self.shairport.is_active():
            st = self.shairport.get_state()
        else:
            st = await self.player.get_player_state()
        track = st.get("track")
        fav = False
        track_ended = False
        is_radio_ctx = self.playback_context == "radio" and self.active_radio is not None
        if st.get("source") == "mpd" and not is_radio_ctx:
            if track and track.get("file"):
                self._last_played_track = dict(track)
                self._last_played_format = dict(st.get("format") or track.get("format") or {})
            elif not track and st.get("state") == "stop":
                if self._last_played_track is None and not self._last_played_loaded:
                    self._last_played_loaded = True
                    if st.get("playlist_length", 0) > 0:
                        try:
                            q_items = await self.player.get_queue()
                            local_q = [
                                q for q in q_items
                                if q.get("file") and not str(q.get("file")).startswith(("http://", "https://"))
                            ]
                            if local_q:
                                last_q = local_q[-1]
                                self._last_played_track = dict(last_q)
                                self._last_played_format = dict(
                                    last_q.get("format") or build_format_info(str(last_q["file"]), "", "")
                                )
                        except Exception:
                            pass
                    if self._last_played_track is None:
                        try:
                            hist = await self.db.list_play_history(limit=5)
                            for row in hist:
                                uri = str(row.get("file_uri") or "")
                                if uri and not uri.startswith(("http://", "https://")) and row.get("source") != "airplay":
                                    fmt_fallback = build_format_info(uri, "", "")
                                    self._last_played_track = {
                                        "file": uri,
                                        "title": row.get("title") or "",
                                        "artist": row.get("artist") or "",
                                        "album_artist": row.get("artist") or "",
                                        "album": row.get("album") or "",
                                        "date": "",
                                        "genre": "",
                                        "track": "",
                                        "disc": "",
                                        "duration": float(row.get("duration") or 0.0),
                                        "id": None,
                                        "pos": None,
                                        "format": fmt_fallback,
                                    }
                                    self._last_played_format = fmt_fallback
                                    break
                        except Exception:
                            pass
                if self._last_played_track is not None:
                    track = dict(self._last_played_track)
                    st["track"] = track
                    st["format"] = dict(self._last_played_format or track.get("format") or st.get("format") or {})
                    st["duration"] = float(track.get("duration") or 0.0)
                    track_ended = True
        if is_radio_ctx and st.get("source") == "mpd":
            assert self.active_radio is not None
            fav_row = await self.db.get_favorite_radio_by_url(str(self.active_radio.get("url", "")))
            fav = fav_row is not None
            if track and str(track.get("file", "")).startswith(("http://", "https://")):
                r_name = str(self.active_radio.get("name") or "")
                r_country = str(self.active_radio.get("country") or "Webrádió")
                r_tags = str(self.active_radio.get("tags") or "Élő webrádió")
                cur_title = str(track.get("title") or "")
                if not cur_title or cur_title.startswith(("http://", "https://")):
                    track["title"] = r_name or cur_title
                cur_artist = str(track.get("artist") or "")
                if not cur_artist or cur_artist in ("Ismeretlen előadó", "Webrádió") or cur_artist.startswith(("http://", "https://")):
                    track["artist"] = r_country or "Webrádió"
                if not track.get("album") or track.get("album") == "Ismeretlen album":
                    track["album"] = r_tags
                fmt = dict(st.get("format") or {})
                cur_codec = str(fmt.get("codec") or "").upper()
                known_codecs = {"FLAC", "MP3", "AAC", "OGG", "OPUS", "WAV", "AIFF", "ALAC", "DSD", "WMA"}
                r_codec = str(self.active_radio.get("codec") or "").upper()
                try:
                    r_br = int(self.active_radio.get("bitrate") or 0)
                except Exception:
                    r_br = 0
                if cur_codec not in known_codecs and r_codec:
                    fmt["codec"] = r_codec
                    if not fmt.get("bitrate") and r_br > 0:
                        fmt["bitrate"] = r_br
                    fmt["is_hires"] = r_codec == "FLAC"
                    if fmt.get("bitrate"):
                        fmt["badge"] = f"{r_codec} • {fmt['bitrate']} kbps"
                    elif r_codec == "FLAC":
                        fmt["badge"] = "FLAC • Lossless"
                    else:
                        fmt["badge"] = r_codec
                    st["format"] = fmt
                    track["format"] = fmt
        elif track and track.get("file") and st.get("source") == "mpd":
            fav = await self.db.is_favorite(track["file"])
        st["track_ended"] = track_ended
        st["last_track"] = dict(self._last_played_track) if self._last_played_track else None
        st["is_favorite"] = fav
        st["bit_perfect_fixed_volume"] = self.config.bit_perfect_fixed_volume
        st["airplay_name"] = self.config.airplay_name
        st["airplay_mode"] = self.config.airplay_mode
        st["playback_context"] = self.playback_context
        st["active_playlist_id"] = self.active_playlist_id
        st["active_playlist_name"] = self.active_playlist_name
        st["radio_station"] = self.active_radio if is_radio_ctx else None
        st["replay_gain_mode"] = self.replay_gain_mode
        st["volume_leveling_active"] = self.replay_gain_mode != "off"
        st["playlist_auto_volume"] = self.config.playlist_auto_volume
        st["playlist_target_lufs"] = self.config.playlist_target_lufs
        if track and self.replay_gain_mode != "off" and st.get("source") == "mpd":
            st["track_loudness"] = await self.loudness.get_or_estimate_track_loudness(
                track, self.config.playlist_target_lufs
            )
        else:
            st["track_loudness"] = None
        alarms_state = await self.scheduler.get_alarms_state()
        st["sleep_timer"] = self.scheduler.get_sleep_state()
        st["alarms"] = alarms_state["alarms"]
        st["next_alarm"] = alarms_state["next_alarm"]
        st["active_alarms_count"] = alarms_state["active_count"]
        st["pure_mode"] = bool(self.config.pure_mode)
        active_prof = get_audio_profile(self.config.audio_output_profile)
        st["audio_output_profile"] = str(active_prof["id"])
        st["audio_output_name"] = str(active_prof.get("short_name") or active_prof["name"])
        st["audio_alsa_device"] = str(self.config.audio_alsa_device or active_prof.get("default_alsa") or "")
        dsp_summary = self.dsp.get_cached_summary()
        st["dsp"] = dsp_summary
        dr_info = await self.analysis.get_track_dr(track) if (track and not is_radio_ctx) else None
        st["dr"] = dr_info
        alsa_info = detect_alsa_info(demo_mode=self.config.demo_mode)
        st["signal_path"] = build_signal_path(st, self.dsp._cache, alsa_info, dr_info)
        self._last_state = st
        return st

    async def broadcast(self, message: dict[str, Any]) -> None:
        if not self.ws_clients:
            return
        payload = json.dumps(message, ensure_ascii=False)
        dead: list[WebSocket] = []
        for ws in list(self.ws_clients):
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.ws_clients.discard(ws)

    async def _on_mpd_event(self, subsystems: list[str]) -> None:
        if self.shairport.is_active() and "player" in subsystems:
            return
        state = await self.get_full_state()
        await self.broadcast({"type": "state", "data": state, "subsystems": subsystems})
        if "playlist" in subsystems:
            queue = await self.player.get_queue()
            await self.broadcast({"type": "queue", "data": queue})
        if "database" in subsystems:
            self._schedule_artist_dedup(delay=6.0)

    async def _on_shairport_change(self) -> None:
        state = await self.get_full_state()
        await self.broadcast({"type": "state", "data": state, "subsystems": ["airplay"]})

    async def _on_vu_levels(self, l: float, r: float, pl: float, pr: float) -> None:
        await self.broadcast({"type": "vu", "l": l, "r": r, "pl": pl, "pr": pr})

    async def _periodic_sync(self) -> None:
        while not self._stopping:
            await asyncio.sleep(5.0)
            if not self.ws_clients:
                continue
            try:
                if self.shairport.is_active():
                    st = self.shairport.get_state()
                else:
                    st = await self.player.get_player_state()
                st["playback_context"] = self.playback_context
                if st.get("state") == "play":
                    await self._maybe_record_play(st)
                    await self.broadcast(
                        {
                            "type": "sync",
                            "data": {
                                "source": st.get("source"),
                                "state": st.get("state"),
                                "elapsed": st.get("elapsed", 0.0),
                                "duration": st.get("duration", 0.0),
                                "sync_at_ms": st.get("sync_at_ms", int(time.time() * 1000)),
                                "song_id": st.get("song_id"),
                            },
                        }
                    )
            except Exception as exc:
                log.debug("Periodic sync error: %s", exc)


def create_app(config: AppConfig) -> Starlette:
    hub = PureStreamHub(config)
    frontend_dir = PROJECT_ROOT / "frontend"

    @asynccontextmanager
    async def lifespan(_app: Starlette):
        await hub.start()
        try:
            yield
        finally:
            await hub.stop()

    async def _json_body(request: Request) -> dict[str, Any]:
        try:
            body = await request.json()
            return body if isinstance(body, dict) else {}
        except Exception:
            return {}

    # --- WebSocket ---
    async def ws_endpoint(ws: WebSocket) -> None:
        await ws.accept()
        hub.ws_clients.add(ws)
        try:
            st = await hub.get_full_state()
            await ws.send_text(json.dumps({"type": "state", "data": st}, ensure_ascii=False))
            while True:
                msg = await ws.receive_text()
                if msg == "ping":
                    await ws.send_text(json.dumps({"type": "pong", "ts": int(time.time() * 1000)}))
                elif msg == "sync":
                    st = await hub.get_full_state()
                    await ws.send_text(json.dumps({"type": "state", "data": st}, ensure_ascii=False))
        except WebSocketDisconnect:
            pass
        except Exception:
            pass
        finally:
            hub.ws_clients.discard(ws)

    # --- Player ---
    async def api_state(_req: Request) -> JSONResponse:
        return JSONResponse(await hub.get_full_state())

    async def api_player_action(req: Request) -> JSONResponse:
        action = req.path_params["action"]
        body = await _json_body(req)
        try:
            if action == "play":
                pos = body.get("pos")
                if pos is None:
                    cur_st = await hub.player.get_player_state()
                    if (
                        cur_st.get("state") == "stop"
                        and cur_st.get("playlist_length", 0) == 0
                        and hub._last_played_track
                        and hub._last_played_track.get("file")
                    ):
                        await hub.player.play_track_now(str(hub._last_played_track["file"]))
                    else:
                        await hub.player.play(None)
                else:
                    await hub.player.play(int(pos))
            elif action == "pause":
                paused = body.get("paused")
                await hub.player.pause(None if paused is None else bool(paused))
            elif action == "toggle":
                cur_st = await hub.player.get_player_state()
                if (
                    cur_st.get("state") == "stop"
                    and cur_st.get("playlist_length", 0) == 0
                    and hub._last_played_track
                    and hub._last_played_track.get("file")
                ):
                    await hub.player.play_track_now(str(hub._last_played_track["file"]))
                else:
                    await hub.player.toggle()
            elif action == "stop":
                await hub.player.stop_playback()
            elif action == "next":
                await hub.player.next_track()
            elif action == "previous":
                await hub.player.previous_track()
            elif action == "seek":
                pos = float(body.get("position", body.get("elapsed", 0.0)))
                await hub.player.seek(pos)
            elif action == "volume":
                vol = int(body.get("volume", 100))
                await hub.player.set_volume(vol)
            elif action in ("repeat", "random", "single", "consume"):
                st = await hub.player.get_player_state()
                val = body.get("value")
                new_val = (not st.get(action, False)) if val is None else bool(val)
                await hub.player.set_option(action, new_val)
            else:
                return JSONResponse({"error": f"Ismeretlen művelet: {action}"}, status_code=400)
        except Exception as exc:
            return JSONResponse({"error": str(exc)}, status_code=500)

        st = await hub.get_full_state()
        return JSONResponse(st)

    # --- Queue ---
    async def api_queue_get(_req: Request) -> JSONResponse:
        return JSONResponse({"items": await hub.player.get_queue()})

    async def api_queue_add(req: Request) -> JSONResponse:
        body = await _json_body(req)
        uri = str(body.get("uri") or body.get("file") or "")
        if not uri:
            return JSONResponse({"error": "Hiányzó fájl elérési út"}, status_code=400)
        await hub.player.add_to_queue(uri)
        return JSONResponse({"ok": True, "items": await hub.player.get_queue()})

    async def api_queue_play_album(req: Request) -> JSONResponse:
        body = await _json_body(req)
        artist = str(body.get("artist", ""))
        album = str(body.get("album", ""))
        start_index = int(body.get("start_index", 0) or 0)
        if not album:
            return JSONResponse({"error": "Hiányzó album név"}, status_code=400)
        await hub.apply_playback_context("album")
        await hub.player.play_album(artist, album, start_index)
        return JSONResponse(await hub.get_full_state())

    async def api_queue_play_track(req: Request) -> JSONResponse:
        body = await _json_body(req)
        uri = str(body.get("uri") or body.get("file") or "")
        if not uri:
            return JSONResponse({"error": "Hiányzó fájl elérési út"}, status_code=400)
        await hub.apply_playback_context("album")
        await hub.player.play_track_now(uri)
        return JSONResponse(await hub.get_full_state())

    async def api_queue_play_index(req: Request) -> JSONResponse:
        body = await _json_body(req)
        if "song_id" in body and body["song_id"] is not None:
            await hub.player.play_id(int(body["song_id"]))
        elif "pos" in body and body["pos"] is not None:
            await hub.player.play(int(body["pos"]))
        else:
            return JSONResponse({"error": "song_id vagy pos szükséges"}, status_code=400)
        if hub.playback_context == "radio":
            pst = await hub.player.get_player_state()
            cur_file = str((pst.get("track") or {}).get("file") or "")
            if not cur_file.startswith(("http://", "https://")):
                await hub.apply_playback_context("album")
        return JSONResponse(await hub.get_full_state())

    async def api_queue_move(req: Request) -> JSONResponse:
        body = await _json_body(req)
        song_id = int(body["song_id"])
        to_pos = int(body["to_pos"])
        await hub.player.move_queue_item(song_id, to_pos)
        return JSONResponse({"ok": True, "items": await hub.player.get_queue()})

    async def api_queue_delete(req: Request) -> JSONResponse:
        song_id = int(req.path_params["song_id"])
        await hub.player.delete_queue_item(song_id)
        return JSONResponse({"ok": True, "items": await hub.player.get_queue()})

    async def api_queue_clear(_req: Request) -> JSONResponse:
        await hub.player.clear_queue()
        return JSONResponse({"ok": True, "items": []})

    # --- Library ---
    async def api_library_albums(req: Request) -> JSONResponse:
        q = req.query_params.get("q", "")
        hires = req.query_params.get("hires", "").lower() in ("1", "true", "yes")
        genre = req.query_params.get("genre", "")
        year = req.query_params.get("year", "")
        decade = req.query_params.get("decade", "").strip()
        unplayed = req.query_params.get("unplayed", "").lower() in ("1", "true", "yes")
        favorites_only = req.query_params.get("favorites_only", "").lower() in ("1", "true", "yes")
        try:
            dr_min = int(req.query_params.get("dr_min", 0) or 0)
        except Exception:
            dr_min = 0
        sort = req.query_params.get("sort", "album")

        all_albums_raw = await hub.player.list_albums(q=q, hires=hires, genre=genre, year=year, sort=sort)
        dr_by_uri = await hub.db.list_all_track_dr()
        stats = await hub.db.get_listening_stats() if unplayed else {}
        played_set = set((stats.get("played_albums") or {}).keys()) if unplayed else set()

        fav_album_keys: set[str] = set()
        if favorites_only:
            fav_uris = set(await hub.db.list_favorites())
            for alb in all_albums_raw:
                trs = await hub.player.get_album_tracks(alb.get("artist", ""), alb.get("album", ""))
                if any(t.get("file") in fav_uris for t in trs):
                    fav_album_keys.add(f"{alb.get('artist', '').lower()}::{alb.get('album', '').lower()}")

        decades_set: set[str] = set()
        albums: list[dict[str, Any]] = []
        for alb in all_albums_raw:
            yr_str = str(alb.get("year") or "")[:4]
            if yr_str.isdigit() and len(yr_str) == 4:
                dec_str = f"{yr_str[:3]}0"
                decades_set.add(dec_str)
            else:
                dec_str = ""
            if decade and dec_str != decade:
                continue
            key = f"{str(alb.get('artist') or '').lower()}::{str(alb.get('album') or '').lower()}"
            if unplayed and key in played_set:
                continue
            if favorites_only and key not in fav_album_keys:
                continue
            dr_val = hub.analysis.get_album_dr_estimate(
                str(alb.get("album") or ""),
                dr_by_uri,
                sample_file=str(alb.get("cover_file") or ""),
            )
            if dr_min > 0 and (dr_val is None or dr_val < dr_min):
                continue
            alb_copy = dict(alb)
            alb_copy["dr_score"] = dr_val
            albums.append(alb_copy)

        return JSONResponse(
            {
                "albums": albums,
                "total": len(albums),
                "available_decades": sorted(decades_set, reverse=True),
            }
        )

    async def api_library_album(req: Request) -> JSONResponse:
        artist = req.query_params.get("artist", "")
        album = req.query_params.get("album", "")
        tracks = await hub.player.get_album_tracks(artist, album)
        favs = set(await hub.db.list_favorites())
        dr_by_uri = await hub.db.list_all_track_dr()
        for t in tracks:
            t["is_favorite"] = t["file"] in favs
        sample_file = tracks[0]["file"] if tracks else ""
        dr_score = hub.analysis.get_album_dr_estimate(album, dr_by_uri, sample_file=sample_file)
        bk_key = (artist, album, sample_file)
        now = time.monotonic()
        bk_cached = hub._booklet_cache.get(bk_key)
        if bk_cached and (now - bk_cached[0]) < 60.0:
            extras = bk_cached[1]
        else:
            extras = await asyncio.to_thread(
                hub.booklets.get_album_extras, artist, album, sample_file
            )
            hub._booklet_cache[bk_key] = (now, extras)
            if len(hub._booklet_cache) > 500:
                oldest = next(iter(hub._booklet_cache))
                del hub._booklet_cache[oldest]
        return JSONResponse(
            {
                "artist": artist,
                "album": album,
                "dr_score": dr_score,
                "has_extras": extras["has_extras"],
                "tracks": tracks,
            }
        )

    async def api_library_artists(_req: Request) -> JSONResponse:
        return JSONResponse({"artists": await hub.player.list_artists()})

    async def api_library_artist(req: Request) -> JSONResponse:
        name = req.query_params.get("name", "")
        albums = await hub.player.get_artist_albums(name)
        return JSONResponse({"name": name, "albums": albums})

    async def api_library_artist_merges(_req: Request) -> JSONResponse:
        return JSONResponse(
            {
                "merges": await hub.db.get_all_artist_merges(),
                "aliases": dict(getattr(hub.player, "_artist_aliases", {})),
            }
        )

    async def api_library_artist_merges_reconcile(req: Request) -> JSONResponse:
        force = False
        try:
            body = await _json_body(req)
            force = bool(body.get("force", False))
        except Exception:
            force = False
        summary = await hub.reconcile_similar_artists(force=force)
        return JSONResponse(summary)

    async def api_library_genres(_req: Request) -> JSONResponse:
        return JSONResponse({"genres": await hub.player.list_genres()})

    async def api_library_folders(req: Request) -> JSONResponse:
        path = req.query_params.get("path", "")
        return JSONResponse(await hub.player.list_folders(path))

    async def api_library_search(req: Request) -> JSONResponse:
        q = req.query_params.get("q", "")
        return JSONResponse(await hub.player.search(q))

    async def api_library_favorites(_req: Request) -> JSONResponse:
        uris = await hub.db.list_favorites()
        return JSONResponse({"favorites": uris})

    async def api_library_favorites_toggle(req: Request) -> JSONResponse:
        body = await _json_body(req)
        uri = str(body.get("file") or body.get("uri") or "")
        if not uri:
            return JSONResponse({"error": "Hiányzó fájl"}, status_code=400)
        is_fav = await hub.db.toggle_favorite(uri)
        st = await hub.get_full_state()
        await hub.broadcast({"type": "state", "data": st})
        return JSONResponse({"file": uri, "is_favorite": is_fav})

    async def api_library_playlists(_req: Request) -> JSONResponse:
        return JSONResponse({"playlists": await hub.db.list_playlists()})

    async def api_library_playlist_save(req: Request) -> JSONResponse:
        body = await _json_body(req)
        name = str(body.get("name", "")).strip()
        if not name:
            return JSONResponse({"error": "Hiányzó lista név"}, status_code=400)
        queue = await hub.player.get_queue()
        await hub.db.create_playlist(name=name, auto_volume=True, tracks=queue)
        return JSONResponse({"ok": True, "playlists": await hub.db.list_playlists()})

    async def api_library_playlist_load(req: Request) -> JSONResponse:
        body = await _json_body(req)
        name = str(body.get("name", "")).strip()
        if not name:
            return JSONResponse({"error": "Hiányzó lista név"}, status_code=400)
        all_pl = await hub.db.list_playlists()
        target = next((p for p in all_pl if p["name"] == name or p["id"] == name), None)
        if not target:
            return JSONResponse({"error": "A playlist nem található"}, status_code=404)
        full = await hub.db.get_playlist(target["id"])
        assert full is not None
        await hub.apply_playback_context("playlist", full)
        uris = [t["file"] for t in full["tracks"]]
        if uris:
            await hub.player.play_uris(uris, 0)
        return JSONResponse(await hub.get_full_state())

    # --- Full Playlist CRUD & EBU R128 Auto-Volume ---
    async def api_playlists_list(_req: Request) -> JSONResponse:
        return JSONResponse({"playlists": await hub.db.list_playlists()})

    async def api_playlists_create(req: Request) -> JSONResponse:
        body = await _json_body(req)
        name = str(body.get("name", "")).strip()
        if not name:
            return JSONResponse({"error": "A playlist neve kötelező"}, status_code=400)
        description = str(body.get("description", ""))
        auto_volume = bool(body.get("auto_volume", True))
        tracks: list[dict[str, Any]] = []
        if body.get("from_queue"):
            tracks = await hub.player.get_queue()
        elif isinstance(body.get("track"), dict):
            tracks = [body["track"]]
        elif body.get("from_current"):
            st = await hub.get_full_state()
            if st.get("track") and st.get("source") == "mpd":
                tracks = [st["track"]]
        created = await hub.db.create_playlist(
            name=name, description=description, auto_volume=auto_volume, tracks=tracks
        )
        return JSONResponse({"ok": True, "playlist": created}, status_code=201)

    async def api_playlists_get(req: Request) -> JSONResponse:
        pid = req.path_params["playlist_id"]
        pl = await hub.db.get_playlist(pid)
        if not pl:
            return JSONResponse({"error": "Playlist nem található"}, status_code=404)
        return JSONResponse(pl)

    async def api_playlists_update(req: Request) -> JSONResponse:
        pid = req.path_params["playlist_id"]
        body = await _json_body(req)
        updated = await hub.db.update_playlist(
            pid,
            name=body.get("name"),
            description=body.get("description"),
            auto_volume=body.get("auto_volume") if "auto_volume" in body else None,
        )
        if not updated:
            return JSONResponse({"error": "Playlist nem található"}, status_code=404)
        if hub.playback_context == "playlist" and hub.active_playlist_id == pid:
            await hub.apply_playback_context("playlist", updated)
            await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return JSONResponse({"ok": True, "playlist": updated})

    async def api_playlists_delete(req: Request) -> JSONResponse:
        pid = req.path_params["playlist_id"]
        await hub.db.delete_playlist(pid)
        if hub.active_playlist_id == pid:
            await hub.apply_playback_context("album")
            await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return JSONResponse({"ok": True})

    async def api_playlists_add_track(req: Request) -> JSONResponse:
        pid = req.path_params["playlist_id"]
        body = await _json_body(req)
        track = body.get("track") if isinstance(body.get("track"), dict) else None
        if not track and body.get("from_current"):
            st = await hub.get_full_state()
            if st.get("track") and st.get("source") == "mpd":
                track = st["track"]
        if not track:
            uri = str(body.get("file") or body.get("uri") or "")
            if uri:
                track = {
                    "file": uri,
                    "title": str(body.get("title") or uri.rsplit("/", 1)[-1]),
                    "artist": str(body.get("artist") or ""),
                    "album": str(body.get("album") or ""),
                    "duration": float(body.get("duration") or 0),
                }
        if not track:
            return JSONResponse({"error": "Nincs hozzáadható dal"}, status_code=400)
        updated = await hub.db.add_track_to_playlist(pid, track)
        if not updated:
            return JSONResponse({"error": "Playlist nem található"}, status_code=404)
        return JSONResponse({"ok": True, "playlist": updated})

    async def api_playlists_remove_track(req: Request) -> JSONResponse:
        pid = req.path_params["playlist_id"]
        item_id = int(req.path_params["item_id"])
        updated = await hub.db.remove_track_from_playlist(pid, item_id)
        if not updated:
            return JSONResponse({"error": "Playlist nem található"}, status_code=404)
        return JSONResponse({"ok": True, "playlist": updated})

    async def api_playlists_move_track(req: Request) -> JSONResponse:
        pid = req.path_params["playlist_id"]
        body = await _json_body(req)
        item_id = int(body["item_id"])
        to_pos = int(body["to_pos"])
        updated = await hub.db.move_playlist_track(pid, item_id, to_pos)
        if not updated:
            return JSONResponse({"error": "Playlist nem található"}, status_code=404)
        return JSONResponse({"ok": True, "playlist": updated})

    async def api_playlists_play(req: Request) -> JSONResponse:
        pid = req.path_params["playlist_id"]
        body = await _json_body(req)
        start_index = int(body.get("start_index", 0) or 0)
        pl = await hub.db.get_playlist(pid)
        if not pl:
            return JSONResponse({"error": "Playlist nem található"}, status_code=404)
        tracks = pl.get("tracks", [])
        if not tracks:
            return JSONResponse({"error": "A playlist üres"}, status_code=400)

        await hub.apply_playback_context("playlist", pl)
        uris = [t["file"] for t in tracks]
        await hub.player.play_uris(uris, start_index)

        # Analyze any unmeasured tracks in background for auto-volume
        if hub.replay_gain_mode != "off":
            missing = [t for t in tracks if not t.get("loudness")]
            if missing:
                async def _bg_analyze() -> None:
                    await hub.loudness.analyze_tracks(missing, hub.config.playlist_target_lufs)
                    await hub.broadcast({"type": "state", "data": await hub.get_full_state()})

                asyncio.create_task(_bg_analyze())

        st = await hub.get_full_state()
        await hub.broadcast({"type": "state", "data": st})
        return JSONResponse(st)

    async def api_playlists_analyze_loudness(req: Request) -> JSONResponse:
        pid = req.path_params["playlist_id"]
        pl = await hub.db.get_playlist(pid)
        if not pl:
            return JSONResponse({"error": "Playlist nem található"}, status_code=404)
        report = await hub.loudness.analyze_tracks(
            pl.get("tracks", []), hub.config.playlist_target_lufs
        )
        updated = await hub.db.get_playlist(pid)
        if hub.playback_context == "playlist" and hub.active_playlist_id == pid:
            await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return JSONResponse({"ok": True, "report": report, "playlist": updated})

    async def _maybe_auto_split_cue() -> None:
        if not hub.config.auto_split_cue:
            return
        scan = await hub.cue_splitter.scan()
        if scan["count"] > 0 and scan["ffmpeg_available"]:
            async def _on_cue_progress(job_status: dict[str, Any]) -> None:
                await hub.broadcast({"type": "cue_job", "data": job_status})

            async def _on_cue_done(_job_status: dict[str, Any]) -> None:
                await hub.player.update_db()

            await hub.cue_splitter.start_job(
                delete_original=hub.config.cue_delete_original,
                on_progress=_on_cue_progress,
                on_done=_on_cue_done,
            )

    async def api_library_rescan(_req: Request) -> JSONResponse:
        await _maybe_auto_split_cue()
        res = await hub.player.update_db()
        return JSONResponse({"ok": True, "status": res})

    # --- Metadata & Covers ---
    async def api_meta_album(req: Request) -> JSONResponse:
        artist = req.query_params.get("artist", "")
        album = req.query_params.get("album", "")
        refresh = req.query_params.get("refresh", "").lower() in ("1", "true")
        data = await hub.metadata.get_album_metadata(artist, album, force_refresh=refresh)
        return JSONResponse(data)

    async def api_meta_artist(req: Request) -> JSONResponse:
        artist = req.query_params.get("artist", "") or req.query_params.get("name", "")
        refresh = req.query_params.get("refresh", "").lower() in ("1", "true")
        data = await hub.metadata.get_artist_metadata(artist, force_refresh=refresh)
        return JSONResponse(data)

    async def api_meta_search(req: Request) -> JSONResponse:
        kind = req.query_params.get("type", "artist").strip().lower()
        if kind not in ("artist", "album"):
            kind = "artist"
        q = req.query_params.get("q", "").strip()
        if not q:
            return JSONResponse({"query": "", "type": kind, "results": []})
        results = await hub.metadata.search_metadata_candidates(kind, q)
        return JSONResponse({"query": q, "type": kind, "results": results})

    async def api_meta_resolve(req: Request) -> JSONResponse:
        body = await _json_body(req)
        kind = str(body.get("type", "artist")).strip().lower()
        if kind not in ("artist", "album"):
            kind = "artist"
        data = await hub.metadata.resolve_metadata_candidate(kind, body)
        return JSONResponse(data)

    async def api_meta_artist_put(req: Request) -> JSONResponse:
        body = await _json_body(req)
        artist = str(body.get("artist", "")).strip()
        if not artist:
            return JSONResponse({"error": "Előadó szükséges"}, status_code=400)
        if body.get("reset"):
            data = await hub.metadata.reset_artist_metadata(artist)
            return JSONResponse({"ok": True, "metadata": data})
        data = await hub.metadata.save_manual_artist_metadata(
            artist=artist,
            country=str(body.get("country", "")),
            active_years=str(body.get("active_years", "")),
            bio=str(body.get("bio", "")),
            bio_source=str(body.get("bio_source", "")),
            mbid=str(body.get("mbid", "")),
        )
        return JSONResponse({"ok": True, "metadata": data})

    async def api_meta_album_put(req: Request) -> JSONResponse:
        body = await _json_body(req)
        artist = str(body.get("artist", "")).strip()
        album = str(body.get("album", "")).strip()
        if not artist or not album:
            return JSONResponse({"error": "Előadó és album szükséges"}, status_code=400)
        if body.get("reset"):
            data = await hub.metadata.reset_album_metadata(artist, album)
            return JSONResponse({"ok": True, "metadata": data})
        raw_genres = body.get("genres")
        if isinstance(raw_genres, str):
            genres = [g.strip() for g in raw_genres.split(",") if g.strip()]
        elif isinstance(raw_genres, list):
            genres = [str(g).strip() for g in raw_genres if str(g).strip()]
        else:
            genres = []
        data = await hub.metadata.save_manual_album_metadata(
            artist=artist,
            album=album,
            year=str(body.get("year", "")),
            label=str(body.get("label", "")),
            genres=genres,
            bio=str(body.get("bio", "")),
            bio_source=str(body.get("bio_source", "")),
            mbid=str(body.get("mbid", "")),
        )
        return JSONResponse({"ok": True, "metadata": data})

    async def api_artist_image_from_url(req: Request) -> JSONResponse:
        body = await _json_body(req)
        artist = str(body.get("artist", "")).strip()
        url = str(body.get("url", "")).strip()
        if not artist or not url:
            return JSONResponse({"error": "Előadó és kép URL szükséges"}, status_code=400)
        try:
            saved_name = await hub.metadata.set_artist_image_from_url(artist, url)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return JSONResponse({"ok": True, "filename": saved_name})

    async def api_artist_image_upload(req: Request) -> JSONResponse:
        artist = req.query_params.get("artist", "").strip()
        if not artist:
            return JSONResponse({"error": "Előadó szükséges"}, status_code=400)
        raw = await req.body()
        if not raw or len(raw) > 10 * 1024 * 1024:
            return JSONResponse({"error": "Érvénytelen fájlméret (max. 10 MB)"}, status_code=400)
        is_valid = (
            len(raw) > 500
            and (
                raw.startswith(b"\xff\xd8\xff")
                or raw.startswith(b"\x89PNG\r\n\x1a\n")
                or raw.startswith(b"\x89PNG")
                or (len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")
            )
        )
        if not is_valid:
            return JSONResponse(
                {"error": "Csak JPEG, PNG vagy WebP kép tölthető fel"}, status_code=400
            )
        saved_name = await hub.metadata.set_custom_artist_image(artist, raw)
        return JSONResponse({"ok": True, "filename": saved_name})

    async def api_artist_image_delete(req: Request) -> JSONResponse:
        artist = req.query_params.get("artist", "").strip()
        if not artist:
            return JSONResponse({"error": "Előadó szükséges"}, status_code=400)
        await hub.metadata.clear_artist_image(artist)
        return JSONResponse({"ok": True})

    async def api_meta_track(req: Request) -> JSONResponse:
        artist = req.query_params.get("artist", "")
        title = req.query_params.get("title", "")
        album = req.query_params.get("album", "")
        lang = req.query_params.get("lang", "") or hub.config.language or "hu"
        refresh = req.query_params.get("refresh", "").lower() in ("1", "true")
        data = await hub.metadata.get_track_metadata(
            artist, title, album=album, lang=lang, force_refresh=refresh
        )
        return JSONResponse(data)

    async def api_meta_lyrics(req: Request) -> JSONResponse:
        artist = req.query_params.get("artist", "")
        title = req.query_params.get("title", "")
        album = req.query_params.get("album", "")
        try:
            duration = float(req.query_params.get("duration", 0) or 0)
        except Exception:
            duration = 0.0
        data = await hub.metadata.get_lyrics(artist, title, album=album, duration=duration)
        return JSONResponse(data)

    async def api_meta_lyrics_translate(req: Request) -> JSONResponse:
        artist = req.query_params.get("artist", "")
        title = req.query_params.get("title", "")
        album = req.query_params.get("album", "")
        target = req.query_params.get("target", "hu") or "hu"
        try:
            duration = float(req.query_params.get("duration", 0) or 0)
        except Exception:
            duration = 0.0
        data = await hub.metadata.translate_lyrics(
            artist, title, album=album, duration=duration, target_lang=target
        )
        return JSONResponse(data)

    async def api_cover(req: Request) -> Response:
        source = req.query_params.get("source", "")
        if source == "airplay" or hub.shairport.is_active() and req.query_params.get("current") == "1":
            air_cov = hub.shairport.get_cover()
            if air_cov:
                return Response(
                    content=air_cov[0],
                    media_type=air_cov[1],
                    headers={"Cache-Control": "no-cache"},
                )
        artist = req.query_params.get("artist", "")
        album = req.query_params.get("album", "")
        file_uri = req.query_params.get("file", "")
        allow_remote = req.query_params.get("remote", "") in ("1", "true")
        data, mime = await hub.metadata.get_cover_bytes(
            artist,
            album,
            file_uri=file_uri,
            player_cover_fn=hub.player.get_cover_art,
            allow_remote=allow_remote,
        )
        if mime == "image/svg+xml":
            return Response(
                content=data,
                media_type=mime,
                headers={"Cache-Control": "no-store"},
            )
        etag = f'"{len(data)}-{hashlib.md5(data[:2048]).hexdigest()[:12]}"'
        if req.headers.get("if-none-match") == etag:
            return Response(
                status_code=304,
                headers={"ETag": etag, "Cache-Control": "public, max-age=86400"},
            )
        return Response(
            content=data,
            media_type=mime,
            headers={"Cache-Control": "public, max-age=86400", "ETag": etag},
        )

    async def api_artist_image(req: Request) -> Response:
        artist = req.query_params.get("artist") or req.query_params.get("name") or ""
        allow_remote = req.query_params.get("remote", "") in ("1", "true")
        data, mime = await hub.metadata.get_artist_image_bytes(
            artist, allow_remote=allow_remote
        )
        if mime == "image/svg+xml":
            return Response(
                content=data,
                media_type=mime,
                headers={"Cache-Control": "no-store"},
            )
        etag = f'"{len(data)}-{hashlib.md5(data[:2048]).hexdigest()[:12]}"'
        if req.headers.get("if-none-match") == etag:
            return Response(
                status_code=304,
                headers={"ETag": etag, "Cache-Control": "public, max-age=86400"},
            )
        return Response(
            content=data,
            media_type=mime,
            headers={"Cache-Control": "public, max-age=86400", "ETag": etag},
        )

    async def api_covers_missing(_req: Request) -> JSONResponse:
        albums = await hub.player.list_albums()
        return JSONResponse(await hub.metadata.scan_missing_covers(albums))

    async def api_covers_fetch_missing(_req: Request) -> JSONResponse:
        albums = await hub.player.list_albums()

        async def _on_progress(job_status: dict[str, Any]) -> None:
            await hub.broadcast({"type": "cover_job", "data": job_status})

        status = await hub.metadata.start_missing_covers_job(
            albums, player_cover_fn=hub.player.get_cover_art, on_progress=_on_progress
        )
        return JSONResponse(status)

    async def api_covers_fetch_missing_cancel(_req: Request) -> JSONResponse:
        status = hub.metadata.cancel_missing_covers_job()
        await hub.broadcast({"type": "cover_job", "data": status})
        return JSONResponse(status)

    async def api_covers_fetch_missing_status(_req: Request) -> JSONResponse:
        return JSONResponse(hub.metadata.get_cover_job_status())

    async def api_covers_refresh(req: Request) -> JSONResponse:
        body = await _json_body(req)
        artist = str(body.get("artist", "")).strip()
        album = str(body.get("album", "")).strip()
        file_uri = str(body.get("file", "")).strip()
        if not artist or not album:
            return JSONResponse({"error": "Előadó és album szükséges"}, status_code=400)
        status, source = await hub.metadata.refresh_album_cover(
            artist, album, file_uri=file_uri, player_cover_fn=hub.player.get_cover_art
        )
        return JSONResponse(
            {"ok": status in ("downloaded", "local"), "status": status, "source": source}
        )

    async def api_covers_from_extra(req: Request) -> JSONResponse:
        body = await _json_body(req)
        artist = str(body.get("artist", "")).strip()
        album = str(body.get("album", "")).strip()
        token = str(body.get("token", "")).strip()
        if not artist or not album or not token:
            return JSONResponse({"error": "Előadó, album és token szükséges"}, status_code=400)
        found = await asyncio.to_thread(hub.booklets.get_extra_bytes, token)
        if not found:
            return JSONResponse({"error": "A kiválasztott fájl nem található"}, status_code=404)
        data, mime, _fname = found
        if not mime.startswith("image/") or len(data) < 100:
            return JSONResponse({"error": "Csak érvényes kép állítható be borítóként"}, status_code=400)
        saved_name = await hub.metadata.set_custom_album_cover(artist, album, data)
        return JSONResponse({"ok": True, "filename": saved_name})

    async def api_covers_search(req: Request) -> JSONResponse:
        q = req.query_params.get("q", "").strip()
        artist = req.query_params.get("artist", "").strip()
        album = req.query_params.get("album", "").strip()
        if not q:
            q = f"{artist} {album}".strip()
        if not q:
            return JSONResponse({"query": "", "results": []})
        results = await hub.metadata.search_cover_candidates(q, artist=artist, album=album)
        return JSONResponse({"query": q, "results": results})

    async def api_covers_from_url(req: Request) -> JSONResponse:
        body = await _json_body(req)
        artist = str(body.get("artist", "")).strip()
        album = str(body.get("album", "")).strip()
        url = str(body.get("url", "")).strip()
        if not artist or not album or not url:
            return JSONResponse({"error": "Előadó, album és kép URL szükséges"}, status_code=400)
        try:
            saved_name = await hub.metadata.set_cover_from_url(artist, album, url)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return JSONResponse({"ok": True, "filename": saved_name})

    async def api_covers_upload(req: Request) -> JSONResponse:
        artist = req.query_params.get("artist", "").strip()
        album = req.query_params.get("album", "").strip()
        if not artist or not album:
            return JSONResponse({"error": "Előadó és album szükséges"}, status_code=400)
        raw = await req.body()
        if not raw or len(raw) > 10 * 1024 * 1024:
            return JSONResponse({"error": "Érvénytelen fájlméret (max. 10 MB)"}, status_code=400)
        is_valid = (
            len(raw) > 500
            and (
                raw.startswith(b"\xff\xd8\xff")
                or raw.startswith(b"\x89PNG\r\n\x1a\n")
                or raw.startswith(b"\x89PNG")
                or (len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")
            )
        )
        if not is_valid:
            return JSONResponse(
                {"error": "Csak JPEG, PNG vagy WebP kép tölthető fel"}, status_code=400
            )
        saved_name = await hub.metadata.set_custom_album_cover(artist, album, raw)
        return JSONResponse({"ok": True, "filename": saved_name})

    # --- Theme Backgrounds ---
    _BG_MIME_MAP = {
        ".jpg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }

    def _detect_image_ext(raw: bytes) -> str | None:
        if raw.startswith(b"\xff\xd8\xff"):
            return ".jpg"
        if raw.startswith(b"\x89PNG\r\n\x1a\n"):
            return ".png"
        if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
            return ".webp"
        if raw.startswith((b"GIF87a", b"GIF89a")):
            return ".gif"
        return None

    async def api_bg_upload(req: Request) -> JSONResponse:
        raw_id = req.path_params["theme_id"]
        safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", raw_id)[:40]
        if not safe_id:
            return JSONResponse({"error": "Érvénytelen téma azonosító"}, status_code=400)
        data = await req.body()
        if not data:
            return JSONResponse({"error": "Üres fájl"}, status_code=400)
        if len(data) > 15 * 1024 * 1024:
            return JSONResponse({"error": "A háttérkép legfeljebb 15 MB lehet"}, status_code=413)
        ext = _detect_image_ext(data)
        if not ext:
            return JSONResponse(
                {"error": "Nem támogatott képformátum (JPEG, PNG, WebP vagy GIF kell)."},
                status_code=400,
            )
        for old in hub.backgrounds_dir.glob(f"{safe_id}.*"):
            try:
                old.unlink(missing_ok=True)
            except Exception:
                pass
        target = hub.backgrounds_dir / f"{safe_id}{ext}"
        target.write_bytes(data)
        url = f"/api/backgrounds/{safe_id}{ext}?t={int(time.time())}"

        current = await hub.db.get_setting("theme_settings", hub.config.theme_defaults)
        merged = default_theme_settings()
        if isinstance(current, dict):
            merged.update(current)
        bgs = dict(merged.get("backgrounds") or {})
        bgs[safe_id] = url
        merged["backgrounds"] = bgs
        await hub.db.set_setting("theme_settings", merged)
        hub.config.theme_defaults = merged
        return JSONResponse({"ok": True, "theme_id": safe_id, "url": url, "backgrounds": bgs})

    async def api_bg_delete(req: Request) -> JSONResponse:
        raw_id = req.path_params["theme_id"]
        safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", raw_id)[:40]
        if not safe_id:
            return JSONResponse({"error": "Érvénytelen téma azonosító"}, status_code=400)
        for old in hub.backgrounds_dir.glob(f"{safe_id}.*"):
            try:
                old.unlink(missing_ok=True)
            except Exception:
                pass
        current = await hub.db.get_setting("theme_settings", hub.config.theme_defaults)
        merged = default_theme_settings()
        if isinstance(current, dict):
            merged.update(current)
        bgs = dict(merged.get("backgrounds") or {})
        bgs.pop(safe_id, None)
        merged["backgrounds"] = bgs
        await hub.db.set_setting("theme_settings", merged)
        hub.config.theme_defaults = merged
        return JSONResponse({"ok": True, "theme_id": safe_id, "backgrounds": bgs})

    async def api_bg_get(req: Request) -> Response:
        safe_name = Path(req.path_params["filename"]).name
        target = hub.backgrounds_dir / safe_name
        if not target.exists() or not target.is_file():
            return JSONResponse({"error": "Nem található"}, status_code=404)
        mime = _BG_MIME_MAP.get(target.suffix.lower(), "application/octet-stream")
        return Response(
            content=target.read_bytes(),
            media_type=mime,
            headers={"Cache-Control": "public, max-age=86400"},
        )

    # --- FLAC + CUE Splitter ---
    async def api_cue_scan(req: Request) -> JSONResponse:
        subpath = req.query_params.get("subpath", "").strip()
        force = req.query_params.get("force", "") in ("1", "true")

        async def _on_scan_progress(scan_status: dict[str, Any]) -> None:
            await hub.broadcast({"type": "cue_scan", "data": scan_status})

        try:
            status = await hub.cue_splitter.start_scan(
                subpath=subpath,
                force=force,
                wait_seconds=1.8,
                on_progress=_on_scan_progress,
            )
            return JSONResponse(status)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    async def api_cue_scan_cancel(_req: Request) -> JSONResponse:
        status = hub.cue_splitter.cancel_scan()
        await hub.broadcast({"type": "cue_scan", "data": status})
        return JSONResponse(status)

    async def api_cue_scan_status(_req: Request) -> JSONResponse:
        return JSONResponse(hub.cue_splitter.get_scan_status())

    async def api_cue_split(req: Request) -> JSONResponse:
        body = await _json_body(req)
        folders = body.get("folders") if isinstance(body.get("folders"), list) else None
        delete_original = bool(body.get("delete_original", hub.config.cue_delete_original))

        async def _on_progress(job_status: dict[str, Any]) -> None:
            await hub.broadcast({"type": "cue_job", "data": job_status})

        async def _on_done(_job_status: dict[str, Any]) -> None:
            await hub.player.update_db()

        status = await hub.cue_splitter.start_job(
            folders=folders,
            delete_original=delete_original,
            on_progress=_on_progress,
            on_done=_on_done,
        )
        return JSONResponse(status)

    async def api_cue_cancel(_req: Request) -> JSONResponse:
        status = hub.cue_splitter.cancel_job()
        await hub.broadcast({"type": "cue_job", "data": status})
        return JSONResponse(status)

    async def api_cue_status(_req: Request) -> JSONResponse:
        return JSONResponse(hub.cue_splitter.get_job_status())

    # --- Web Radio ---
    async def api_radio_search(req: Request) -> JSONResponse:
        q = req.query_params.get("q", "")
        country = req.query_params.get("country", "")
        tag = req.query_params.get("tag", "")
        codec = req.query_params.get("codec", "")
        preset = req.query_params.get("preset", "")
        try:
            min_bitrate = int(req.query_params.get("min_bitrate", 0) or 0)
        except Exception:
            min_bitrate = 0
        try:
            limit = int(req.query_params.get("limit", 30) or 30)
        except Exception:
            limit = 30

        res = await hub.radio.search_stations(
            q=q,
            country=country,
            tag=tag,
            codec=codec,
            min_bitrate=min_bitrate,
            preset=preset,
            limit=limit,
        )
        favs = await hub.db.list_favorite_radios()
        by_url = {str(f["url"]).lower(): str(f["id"]) for f in favs if f.get("url")}
        by_uuid = {str(f["stationuuid"]): str(f["id"]) for f in favs if f.get("stationuuid")}
        for s in res.get("stations", []):
            fid = by_url.get(str(s.get("url", "")).lower()) or by_uuid.get(
                str(s.get("stationuuid", ""))
            )
            s["is_favorite"] = bool(fid)
            s["favorite_id"] = fid or ""
        return JSONResponse(res)

    async def api_radio_favorites_list(_req: Request) -> JSONResponse:
        return JSONResponse({"favorites": await hub.db.list_favorite_radios()})

    async def api_radio_favorites_save(req: Request) -> JSONResponse:
        body = await _json_body(req)
        try:
            saved = await hub.db.save_favorite_radio(body)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        if hub.playback_context == "radio" and hub.active_radio:
            if str(hub.active_radio.get("url", "")).lower() == str(saved.get("url", "")).lower():
                await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return JSONResponse(
            {"ok": True, "station": saved, "favorites": await hub.db.list_favorite_radios()},
            status_code=201,
        )

    async def api_radio_favorites_delete(req: Request) -> JSONResponse:
        radio_id = req.path_params["radio_id"]
        await hub.db.delete_favorite_radio(radio_id)
        if hub.playback_context == "radio":
            await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return JSONResponse({"ok": True, "favorites": await hub.db.list_favorite_radios()})

    async def api_radio_play(req: Request) -> JSONResponse:
        body = await _json_body(req)
        url = str(body.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            return JSONResponse({"error": "Érvényes HTTP/HTTPS stream URL szükséges"}, status_code=400)
        station = {
            "id": str(body.get("id") or ""),
            "stationuuid": str(body.get("stationuuid") or ""),
            "name": str(body.get("name") or url).strip(),
            "url": url,
            "favicon": str(body.get("favicon") or "").strip(),
            "country": str(body.get("country") or "").strip(),
            "countrycode": str(body.get("countrycode") or "").strip().upper(),
            "tags": str(body.get("tags") or "").strip(),
            "codec": str(body.get("codec") or "").strip().upper(),
            "bitrate": int(body.get("bitrate") or 0) if str(body.get("bitrate") or "").isdigit() else 0,
            "homepage": str(body.get("homepage") or "").strip(),
        }
        await hub.apply_playback_context("radio", radio_station=station)
        try:
            await hub.player.play_radio(url, station=station)
        except Exception as exc:
            return JSONResponse({"error": f"Nem sikerült elindítani a streamet: {exc}"}, status_code=500)
        st = await hub.get_full_state()
        await hub.broadcast({"type": "state", "data": st, "subsystems": ["player", "playlist"]})
        await hub.broadcast({"type": "queue", "data": await hub.player.get_queue()})
        return JSONResponse(st)

    # --- Alarms & Sleep Timer ---
    async def api_alarms_list(_req: Request) -> JSONResponse:
        return JSONResponse(await hub.scheduler.get_alarms_state())

    async def api_alarms_create(req: Request) -> JSONResponse:
        body = await _json_body(req)
        payload = dict(body)
        if not payload.get("allow_current_minute"):
            now = datetime.now()
            if str(payload.get("time_hhmm") or "").strip() == now.strftime("%H:%M"):
                payload["last_triggered_date"] = now.strftime("%Y-%m-%d")
        try:
            created = await hub.db.create_alarm(payload)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        alarms_state = await hub.scheduler.get_alarms_state()
        await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return JSONResponse({"ok": True, "alarm": created, **alarms_state}, status_code=201)

    async def api_alarms_update(req: Request) -> JSONResponse:
        alarm_id = req.path_params["alarm_id"]
        body = await _json_body(req)
        patch = dict(body)
        existing = await hub.db.get_alarm(alarm_id)
        if not existing:
            return JSONResponse({"error": "Ébresztés nem található"}, status_code=404)
        now = datetime.now()
        target_time = str(patch.get("time_hhmm", existing["time_hhmm"])).strip()
        enabling = patch.get("enabled") is True and not existing["enabled"]
        if (enabling or "time_hhmm" in patch) and target_time == now.strftime("%H:%M"):
            if not patch.get("allow_current_minute"):
                patch["last_triggered_date"] = now.strftime("%Y-%m-%d")
        elif "time_hhmm" in patch and target_time != existing["time_hhmm"]:
            patch.setdefault("last_triggered_date", "")
        try:
            updated = await hub.db.update_alarm(alarm_id, patch)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        alarms_state = await hub.scheduler.get_alarms_state()
        await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return JSONResponse({"ok": True, "alarm": updated, **alarms_state})

    async def api_alarms_delete(req: Request) -> JSONResponse:
        alarm_id = req.path_params["alarm_id"]
        deleted = await hub.db.delete_alarm(alarm_id)
        if not deleted:
            return JSONResponse({"error": "Ébresztés nem található"}, status_code=404)
        alarms_state = await hub.scheduler.get_alarms_state()
        await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return JSONResponse({"ok": True, **alarms_state})

    async def api_alarms_test(req: Request) -> JSONResponse:
        alarm_id = req.path_params["alarm_id"]
        alarm = await hub.db.get_alarm(alarm_id)
        if not alarm:
            return JSONResponse({"error": "Ébresztés nem található"}, status_code=404)
        await hub.trigger_alarm_playback(alarm)
        st = await hub.get_full_state()
        await hub.broadcast({"type": "state", "data": st, "subsystems": ["player", "playlist"]})
        await hub.broadcast({"type": "queue", "data": await hub.player.get_queue()})
        return JSONResponse(st)

    async def api_sleep_get(_req: Request) -> JSONResponse:
        return JSONResponse(hub.scheduler.get_sleep_state())

    async def api_sleep_set(req: Request) -> JSONResponse:
        body = await _json_body(req)
        try:
            if "extend_minutes" in body:
                sleep_st = hub.scheduler.extend_sleep(int(body["extend_minutes"] or 15))
            else:
                minutes = float(body.get("minutes", 0) or 0)
                seconds = int(body.get("seconds", 0) or 0)
                sleep_st = hub.scheduler.set_sleep(minutes=minutes, seconds=seconds)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return JSONResponse({"ok": True, "sleep_timer": sleep_st})

    async def api_sleep_delete(_req: Request) -> JSONResponse:
        sleep_st = hub.scheduler.cancel_sleep()
        await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return JSONResponse({"ok": True, "sleep_timer": sleep_st})

    # --- Settings & Themes ---
    supported_languages = ("hu", "en", "de", "es", "ru", "pl")

    async def api_settings_get(_req: Request) -> JSONResponse:
        theme = await hub.db.get_setting("theme_settings", hub.config.theme_defaults)
        merged = default_theme_settings()
        if isinstance(theme, dict):
            merged.update(theme)
        lang = await hub.db.get_setting("language", hub.config.language)
        if lang not in supported_languages:
            lang = "hu"
        return JSONResponse(
            {
                "theme_settings": merged,
                "language": lang,
                "bit_perfect_fixed_volume": hub.config.bit_perfect_fixed_volume,
                "audio_output_profile": hub.config.audio_output_profile,
                "audio_alsa_device": hub.config.audio_alsa_device,
                "airplay_mode": hub.config.airplay_mode,
                "airplay_name": hub.config.airplay_name,
                "auto_split_cue": hub.config.auto_split_cue,
                "cue_delete_original": hub.config.cue_delete_original,
                "playlist_auto_volume": hub.config.playlist_auto_volume,
                "playlist_target_lufs": hub.config.playlist_target_lufs,
                "auto_rescan_enabled": hub.config.auto_rescan_enabled,
                "auto_rescan_time": hub.config.auto_rescan_time,
                "scrobble_listenbrainz_token": hub.config.scrobble_listenbrainz_token,
                "scrobble_lastfm_api_key": hub.config.scrobble_lastfm_api_key,
                "scrobble_lastfm_api_secret": hub.config.scrobble_lastfm_api_secret,
                "scrobble_lastfm_session_key": hub.config.scrobble_lastfm_session_key,
                "demo_mode": hub.config.demo_mode,
            }
        )

    async def api_settings_put(req: Request) -> JSONResponse:
        body = await _json_body(req)
        if isinstance(body.get("theme_settings"), dict):
            current = await hub.db.get_setting("theme_settings", hub.config.theme_defaults)
            merged = default_theme_settings()
            if isinstance(current, dict):
                merged.update(current)
            incoming = dict(body["theme_settings"])
            # Preserve server-managed backgrounds unless explicitly passed
            if "backgrounds" not in incoming and isinstance(merged.get("backgrounds"), dict):
                incoming["backgrounds"] = merged["backgrounds"]
            merged.update(incoming)
            await hub.db.set_setting("theme_settings", merged)
            hub.config.theme_defaults = merged
        if "language" in body and body["language"] in supported_languages:
            hub.config.language = str(body["language"])
            await hub.db.set_setting("language", hub.config.language)
        if "bit_perfect_fixed_volume" in body:
            hub.config.bit_perfect_fixed_volume = bool(body["bit_perfect_fixed_volume"])
        if "airplay_mode" in body and body["airplay_mode"] in ("airplay1", "airplay2"):
            hub.config.airplay_mode = body["airplay_mode"]
        if "auto_split_cue" in body:
            hub.config.auto_split_cue = bool(body["auto_split_cue"])
        if "cue_delete_original" in body:
            hub.config.cue_delete_original = bool(body["cue_delete_original"])
        if "playlist_auto_volume" in body:
            hub.config.playlist_auto_volume = bool(body["playlist_auto_volume"])
            if hub.playback_context == "playlist" and hub.active_playlist_id:
                pl = await hub.db.get_playlist(hub.active_playlist_id)
                if pl:
                    await hub.apply_playback_context("playlist", pl)
        if "playlist_target_lufs" in body:
            try:
                lufs = float(body["playlist_target_lufs"])
                hub.config.playlist_target_lufs = max(-23.0, min(-12.0, lufs))
            except Exception:
                pass
        if "auto_rescan_enabled" in body:
            hub.config.auto_rescan_enabled = bool(body["auto_rescan_enabled"])
        if "auto_rescan_time" in body:
            rt = str(body["auto_rescan_time"] or "").strip()
            if re.match(r"^\d{2}:\d{2}$", rt):
                hub.config.auto_rescan_time = rt
        for sk in (
            "scrobble_listenbrainz_token",
            "scrobble_lastfm_api_key",
            "scrobble_lastfm_api_secret",
            "scrobble_lastfm_session_key",
        ):
            if sk in body:
                setattr(hub.config, sk, str(body[sk] or "").strip())
        if not hub.config.demo_mode:
            try:
                hub.config.save()
            except Exception:
                pass
        await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return await api_settings_get(req)

    async def api_themes_list(_req: Request) -> JSONResponse:
        return JSONResponse({"themes": await hub.db.list_custom_themes()})

    async def api_themes_save(req: Request) -> JSONResponse:
        body = await _json_body(req)
        name = str(body.get("name", "")).strip()
        settings = body.get("settings", {})
        if not name or not isinstance(settings, dict):
            return JSONResponse({"error": "Név és beállítások szükségesek"}, status_code=400)
        theme_id = str(body.get("id") or uuid.uuid4().hex[:10])
        saved = await hub.db.save_custom_theme(theme_id, name, settings)
        return JSONResponse({"ok": True, "theme": saved})

    async def api_themes_delete(req: Request) -> JSONResponse:
        theme_id = req.path_params["theme_id"]
        await hub.db.delete_custom_theme(theme_id)
        return JSONResponse({"ok": True})

    # --- NAS & System ---
    async def api_nas_list(_req: Request) -> JSONResponse:
        mounts = await hub.db.list_nas_mounts()
        for m in mounts:
            m["mounted"] = is_mounted(m["mount_point"])
        return JSONResponse({"mounts": mounts})

    async def api_nas_save(req: Request) -> JSONResponse:
        body = await _json_body(req)
        name = str(body.get("name", "")).strip()
        host = str(body.get("host", "")).strip()
        share_path = str(body.get("share_path", "")).strip()
        protocol = str(body.get("protocol", "smb")).lower()
        if not name or not host or not share_path:
            return JSONResponse({"error": "Név, hoszt és megosztási útvonal kötelező"}, status_code=400)
        if protocol not in ("smb", "cifs", "nfs"):
            return JSONResponse({"error": "Csak SMB/CIFS vagy NFS támogatott"}, status_code=400)
        mount_id = str(body.get("id") or uuid.uuid4().hex[:8])
        existing = await hub.db.get_nas_mount(mount_id) if body.get("id") else None
        safe_slug = "".join(c if c.isalnum() else "_" for c in name.lower()).strip("_") or mount_id
        mount_point = str(
            body.get("mount_point")
            or (existing["mount_point"] if existing else f"/mnt/nas/{safe_slug}")
        )
        incoming_pass = str(body.get("password", ""))
        if existing and body.get("keep_password") and incoming_pass == "":
            password = existing.get("password", "")
        else:
            password = incoming_pass
        item = {
            "id": mount_id,
            "name": name,
            "protocol": "smb" if protocol == "cifs" else protocol,
            "host": host,
            "share_path": share_path,
            "mount_point": mount_point,
            "username": str(body.get("username", "")),
            "password": password,
            "options": str(body.get("options", "")).strip(),
            "enabled": bool(body.get("enabled", True)),
            "writable": bool(body.get("writable", True)),
        }
        await hub.db.save_nas_mount(item)
        item["mounted"] = is_mounted(mount_point)
        return JSONResponse({"ok": True, "mount": item})

    async def api_nas_delete(req: Request) -> JSONResponse:
        mount_id = req.path_params["mount_id"]
        existing = await hub.db.get_nas_mount(mount_id)
        if existing:
            await unmount_nas_share(
                existing, demo_mode=hub.config.demo_mode, remove_dir=True
            )
        await hub.db.delete_nas_mount(mount_id)
        inv = getattr(hub.player, "invalidate_library_cache", None)
        if callable(inv):
            inv(hard=True)
        try:
            await hub.player.update_db()
        except Exception as exc:
            log.debug("MPD update_db after NAS delete failed: %s", exc)
        return JSONResponse({"ok": True, "unmounted": bool(existing)})

    async def api_nas_mount(req: Request) -> JSONResponse:
        mount_id = req.path_params["mount_id"]
        item = await hub.db.get_nas_mount(mount_id)
        if not item:
            return JSONResponse({"error": "Megosztás nem található"}, status_code=404)
        res = await mount_nas_share(item, demo_mode=hub.config.demo_mode)
        if res.get("ok"):
            await _maybe_auto_split_cue()
            await hub.player.update_db()
        else:
            res["error"] = res.get("message", "Csatolási hiba")
        return JSONResponse(res, status_code=200 if res.get("ok") else 500)

    async def api_nas_unmount(req: Request) -> JSONResponse:
        mount_id = req.path_params["mount_id"]
        item = await hub.db.get_nas_mount(mount_id)
        if not item:
            return JSONResponse({"error": "Megosztás nem található"}, status_code=404)
        res = await unmount_nas_share(item, demo_mode=hub.config.demo_mode)
        if res.get("ok"):
            inv = getattr(hub.player, "invalidate_library_cache", None)
            if callable(inv):
                inv(hard=True)
            try:
                await hub.player.update_db()
            except Exception as exc:
                log.debug("MPD update_db after NAS unmount failed: %s", exc)
        else:
            res["error"] = res.get("message", "Leválasztási hiba")
        return JSONResponse(res, status_code=200 if res.get("ok") else 500)

    async def api_system_info(_req: Request) -> JSONResponse:
        return JSONResponse(
            get_system_info(demo_mode=hub.config.demo_mode, airplay_mode=hub.config.airplay_mode)
        )

    async def api_system_audio_outputs(_req: Request) -> JSONResponse:
        return JSONResponse(
            {
                "profile": hub.config.audio_output_profile,
                "alsa_device": hub.config.audio_alsa_device,
                "active_overlay": detect_active_boot_overlay(),
                "profiles": AUDIO_OUTPUT_PROFILES,
                "cards": detect_alsa_playback_cards(demo_mode=hub.config.demo_mode),
            }
        )

    async def api_system_audio_output_apply(req: Request) -> JSONResponse:
        body = await _json_body(req)
        profile_id = str(body.get("profile") or "").strip()
        alsa_device = str(body.get("alsa_device") or "").strip()
        res = await apply_audio_output(
            profile_id, custom_alsa_device=alsa_device, demo_mode=hub.config.demo_mode
        )
        if not res.get("ok"):
            return JSONResponse(res, status_code=400)
        hub.config.audio_output_profile = profile_id
        hub.config.audio_alsa_device = alsa_device
        if not hub.config.demo_mode:
            try:
                hub.config.save()
            except Exception:
                pass
        prof = res.get("profile") or get_audio_profile(profile_id)
        hub.dsp.set_audio_output(str(res.get("alsa_device") or ""), prof.get("camilla_format"))
        await hub.dsp.save_config(hub.dsp._cache)
        await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return JSONResponse(res)

    async def api_system_shutdown(_req: Request) -> JSONResponse:
        return JSONResponse(await safe_power_action("shutdown", demo_mode=hub.config.demo_mode))

    async def api_system_reboot(_req: Request) -> JSONResponse:
        return JSONResponse(await safe_power_action("reboot", demo_mode=hub.config.demo_mode))

    # --- Signal Path, Booklets, History, Stats, Roulette, DSP, Backup, Health ---
    async def api_signal_path(_req: Request) -> JSONResponse:
        st = await hub.get_full_state()
        return JSONResponse(st.get("signal_path") or {})

    async def api_album_extras(req: Request) -> JSONResponse:
        artist = req.query_params.get("artist", "")
        album = req.query_params.get("album", "")
        sample_file = req.query_params.get("file", "")
        if not sample_file and artist and album:
            trs = await hub.player.get_album_tracks(artist, album)
            if trs:
                sample_file = str(trs[0].get("file") or "")
        return JSONResponse(hub.booklets.get_album_extras(artist, album, sample_file=sample_file))

    async def api_album_extras_file(req: Request) -> Response:
        token = req.query_params.get("token", "")
        found = hub.booklets.get_extra_bytes(token)
        if not found:
            return JSONResponse({"error": "Fájl nem található"}, status_code=404)
        data, mime, fname = found
        safe_name = re.sub(r'[^A-Za-z0-9._\- ]+', '_', fname)
        return Response(
            content=data,
            media_type=mime,
            headers={
                "Content-Disposition": f'inline; filename="{safe_name}"',
                "Cache-Control": "private, max-age=300",
            },
        )

    async def api_history(req: Request) -> JSONResponse:
        try:
            limit = int(req.query_params.get("limit", 40) or 40)
        except Exception:
            limit = 40
        items = await hub.history.get_history(limit=limit)
        return JSONResponse({"items": items})

    async def api_stats(_req: Request) -> JSONResponse:
        return JSONResponse(await hub.history.get_stats())

    async def api_discover_roulette(req: Request) -> JSONResponse:
        try:
            count = max(1, min(6, int(req.query_params.get("count", 3) or 3)))
        except Exception:
            count = 3
        all_albums = await hub.player.list_albums()
        picks = await hub.history.get_roulette(all_albums, count=count)
        return JSONResponse({"albums": picks})

    def _dsp_response(cfg: dict[str, Any]) -> JSONResponse:
        return JSONResponse(
            {
                **cfg,
                "presets": hub.dsp.get_presets_info(),
                "engine": hub.dsp.get_engine_status(),
                "pure_mode": bool(hub.config.pure_mode),
            }
        )

    async def _exit_pure_if_needed() -> None:
        if hub.config.pure_mode:
            hub.config.pure_mode = False
            if not hub.config.demo_mode:
                try:
                    hub.config.save()
                except Exception:
                    pass
            hub.vu_tap.set_muted(False)
            await hub.player.set_output_enabled("PureStream VU Meter FIFO", True)

    async def api_dsp_get(_req: Request) -> JSONResponse:
        cfg = await hub.dsp.get_config()
        return _dsp_response(cfg)

    async def api_dsp_put(req: Request) -> JSONResponse:
        body = await _json_body(req)
        cfg = await hub.dsp.save_config(body)
        if is_dsp_active(cfg):
            await _exit_pure_if_needed()
        await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return _dsp_response(cfg)

    async def api_dsp_import_rew(req: Request) -> JSONResponse:
        body = await _json_body(req)
        raw_text = str(body.get("text") or "")
        try:
            parsed = parse_rew_filters(raw_text)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        cfg = await hub.dsp.save_config(parsed)
        await _exit_pure_if_needed()
        await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return _dsp_response(cfg)

    async def api_dsp_night_loudness(req: Request) -> JSONResponse:
        body = await _json_body(req)
        enabled = bool(body.get("enabled", False))
        if enabled:
            await _exit_pure_if_needed()
        cfg = await hub.dsp.set_night_loudness(enabled)
        await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return _dsp_response(cfg)

    async def api_dsp_fir_upload(req: Request) -> JSONResponse:
        ct = (req.headers.get("content-type") or "").lower()
        filename = req.query_params.get("filename") or "room-fir.wav"
        data = b""
        if "multipart/form-data" in ct:
            form = await req.form()
            up = form.get("file")
            if up is not None and hasattr(up, "read"):
                filename = str(getattr(up, "filename", None) or filename)
                data = await up.read()
        else:
            data = await req.body()
        try:
            entry, cfg = await hub.dsp.upload_fir_wav(filename, data)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        await _exit_pure_if_needed()
        await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return JSONResponse(
            {
                **cfg,
                "uploaded": entry,
                "presets": hub.dsp.get_presets_info(),
                "engine": hub.dsp.get_engine_status(),
                "pure_mode": bool(hub.config.pure_mode),
            }
        )

    async def api_dsp_fir_delete(req: Request) -> JSONResponse:
        fir_id = str(req.path_params.get("fir_id") or "")
        cfg = await hub.dsp.delete_fir_wav(fir_id)
        await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return _dsp_response(cfg)

    async def api_pure_mode(req: Request) -> JSONResponse:
        body = await _json_body(req)
        enabled = bool(body.get("enabled", False))
        st = await hub.apply_pure_mode(enabled)
        return JSONResponse(st)

    async def api_backup_export(_req: Request) -> Response:
        backup = await hub.db.export_backup(hub.config.to_dict())
        body = json.dumps(backup, indent=2, ensure_ascii=False).encode("utf-8")
        stamp = datetime.now().strftime("%Y%m%d-%H%M")
        return Response(
            content=body,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="purestream-backup-{stamp}.json"'},
        )

    async def api_backup_import(req: Request) -> JSONResponse:
        body = await _json_body(req)
        try:
            counts = await hub.db.import_backup(body)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        # Re-apply config flags if present
        if isinstance(body.get("config"), dict):
            cfg_in = body["config"]
            for k in (
                "bit_perfect_fixed_volume",
                "language",
                "airplay_mode",
                "auto_split_cue",
                "cue_delete_original",
                "playlist_auto_volume",
                "playlist_target_lufs",
                "auto_rescan_enabled",
                "auto_rescan_time",
                "scrobble_listenbrainz_token",
                "scrobble_lastfm_api_key",
                "scrobble_lastfm_api_secret",
                "scrobble_lastfm_session_key",
            ):
                if k in cfg_in:
                    setattr(hub.config, k, cfg_in[k])
            if not hub.config.demo_mode:
                try:
                    hub.config.save()
                except Exception:
                    pass
        await hub.dsp.get_config()
        await hub.broadcast({"type": "state", "data": await hub.get_full_state()})
        return JSONResponse({"ok": True, "restored": counts})

    async def api_health_status(_req: Request) -> JSONResponse:
        return JSONResponse(hub.health.get_status())

    async def api_health_scan(_req: Request) -> JSONResponse:
        albums = await hub.player.list_albums()
        all_tracks: list[dict[str, Any]] = []
        for a in albums:
            trs = await hub.player.get_album_tracks(str(a.get("artist") or ""), str(a.get("album") or ""))
            all_tracks.extend(trs)

        async def _on_health_progress(status: dict[str, Any]) -> None:
            await hub.broadcast({"type": "health_job", "data": status})

        st = await hub.health.start_scan(all_tracks, on_progress=_on_health_progress)
        return JSONResponse(st)

    async def api_health_cancel(_req: Request) -> JSONResponse:
        return JSONResponse(hub.health.cancel_scan())

    # --- Static SPA fallback ---
    async def spa_index(_req: Request) -> FileResponse:
        return FileResponse(frontend_dir / "index.html", headers={"Cache-Control": "no-cache"})

    routes: list[Any] = [
        WebSocketRoute("/ws", ws_endpoint),
        Route("/api/state", api_state),
        Route("/api/player/{action}", api_player_action, methods=["POST"]),
        Route("/api/queue", api_queue_get, methods=["GET"]),
        Route("/api/queue/add", api_queue_add, methods=["POST"]),
        Route("/api/queue/play-album", api_queue_play_album, methods=["POST"]),
        Route("/api/queue/play-track", api_queue_play_track, methods=["POST"]),
        Route("/api/queue/play-index", api_queue_play_index, methods=["POST"]),
        Route("/api/queue/move", api_queue_move, methods=["POST"]),
        Route("/api/queue/clear", api_queue_clear, methods=["POST"]),
        Route("/api/queue/{song_id:int}", api_queue_delete, methods=["DELETE"]),
        Route("/api/library/albums", api_library_albums),
        Route("/api/library/album", api_library_album),
        Route("/api/library/artists", api_library_artists),
        Route("/api/library/artist", api_library_artist),
        Route("/api/library/artist-merges", api_library_artist_merges, methods=["GET"]),
        Route("/api/library/artist-merges/reconcile", api_library_artist_merges_reconcile, methods=["POST"]),
        Route("/api/library/genres", api_library_genres),
        Route("/api/library/folders", api_library_folders),
        Route("/api/library/search", api_library_search),
        Route("/api/library/favorites", api_library_favorites),
        Route("/api/library/favorites/toggle", api_library_favorites_toggle, methods=["POST"]),
        Route("/api/library/playlists", api_library_playlists),
        Route("/api/library/playlists/save", api_library_playlist_save, methods=["POST"]),
        Route("/api/library/playlists/load", api_library_playlist_load, methods=["POST"]),
        Route("/api/playlists", api_playlists_list, methods=["GET"]),
        Route("/api/playlists", api_playlists_create, methods=["POST"]),
        Route("/api/playlists/{playlist_id}", api_playlists_get, methods=["GET"]),
        Route("/api/playlists/{playlist_id}", api_playlists_update, methods=["PUT"]),
        Route("/api/playlists/{playlist_id}", api_playlists_delete, methods=["DELETE"]),
        Route("/api/playlists/{playlist_id}/tracks", api_playlists_add_track, methods=["POST"]),
        Route("/api/playlists/{playlist_id}/tracks/move", api_playlists_move_track, methods=["POST"]),
        Route("/api/playlists/{playlist_id}/tracks/{item_id:int}", api_playlists_remove_track, methods=["DELETE"]),
        Route("/api/playlists/{playlist_id}/play", api_playlists_play, methods=["POST"]),
        Route("/api/playlists/{playlist_id}/analyze-loudness", api_playlists_analyze_loudness, methods=["POST"]),
        Route("/api/radio/search", api_radio_search, methods=["GET"]),
        Route("/api/radio/favorites", api_radio_favorites_list, methods=["GET"]),
        Route("/api/radio/favorites", api_radio_favorites_save, methods=["POST"]),
        Route("/api/radio/favorites/{radio_id}", api_radio_favorites_delete, methods=["DELETE"]),
        Route("/api/radio/play", api_radio_play, methods=["POST"]),
        Route("/api/alarms", api_alarms_list, methods=["GET"]),
        Route("/api/alarms", api_alarms_create, methods=["POST"]),
        Route("/api/alarms/{alarm_id}", api_alarms_update, methods=["PUT"]),
        Route("/api/alarms/{alarm_id}", api_alarms_delete, methods=["DELETE"]),
        Route("/api/alarms/{alarm_id}/test", api_alarms_test, methods=["POST"]),
        Route("/api/sleep", api_sleep_get, methods=["GET"]),
        Route("/api/sleep", api_sleep_set, methods=["POST"]),
        Route("/api/sleep", api_sleep_delete, methods=["DELETE"]),
        Route("/api/library/rescan", api_library_rescan, methods=["POST"]),
        Route("/api/metadata/album", api_meta_album, methods=["GET"]),
        Route("/api/metadata/album", api_meta_album_put, methods=["PUT"]),
        Route("/api/metadata/artist", api_meta_artist, methods=["GET"]),
        Route("/api/metadata/artist", api_meta_artist_put, methods=["PUT"]),
        Route("/api/metadata/search", api_meta_search, methods=["GET"]),
        Route("/api/metadata/resolve", api_meta_resolve, methods=["POST"]),
        Route("/api/metadata/track", api_meta_track),
        Route("/api/metadata/lyrics", api_meta_lyrics),
        Route("/api/metadata/lyrics/translate", api_meta_lyrics_translate),
        Route("/api/cover", api_cover),
        Route("/api/artist-image", api_artist_image, methods=["GET"]),
        Route("/api/artist-image", api_artist_image_delete, methods=["DELETE"]),
        Route("/api/artist-image/from-url", api_artist_image_from_url, methods=["POST"]),
        Route("/api/artist-image/upload", api_artist_image_upload, methods=["POST"]),
        Route("/api/covers/missing", api_covers_missing, methods=["GET"]),
        Route("/api/covers/fetch-missing", api_covers_fetch_missing, methods=["POST"]),
        Route("/api/covers/fetch-missing/cancel", api_covers_fetch_missing_cancel, methods=["POST"]),
        Route("/api/covers/fetch-missing/status", api_covers_fetch_missing_status, methods=["GET"]),
        Route("/api/covers/refresh", api_covers_refresh, methods=["POST"]),
        Route("/api/covers/from-extra", api_covers_from_extra, methods=["POST"]),
        Route("/api/covers/search", api_covers_search, methods=["GET"]),
        Route("/api/covers/from-url", api_covers_from_url, methods=["POST"]),
        Route("/api/covers/upload", api_covers_upload, methods=["POST"]),
        Route("/api/backgrounds/{theme_id}", api_bg_upload, methods=["POST"]),
        Route("/api/backgrounds/{theme_id}", api_bg_delete, methods=["DELETE"]),
        Route("/api/backgrounds/{filename}", api_bg_get, methods=["GET"]),
        Route("/api/cue/scan", api_cue_scan, methods=["GET"]),
        Route("/api/cue/scan/cancel", api_cue_scan_cancel, methods=["POST"]),
        Route("/api/cue/scan/status", api_cue_scan_status, methods=["GET"]),
        Route("/api/cue/split", api_cue_split, methods=["POST"]),
        Route("/api/cue/split/cancel", api_cue_cancel, methods=["POST"]),
        Route("/api/cue/status", api_cue_status, methods=["GET"]),
        Route("/api/settings", api_settings_get, methods=["GET"]),
        Route("/api/settings", api_settings_put, methods=["PUT"]),
        Route("/api/themes", api_themes_list, methods=["GET"]),
        Route("/api/themes", api_themes_save, methods=["POST"]),
        Route("/api/themes/{theme_id}", api_themes_delete, methods=["DELETE"]),
        Route("/api/nas", api_nas_list, methods=["GET"]),
        Route("/api/nas", api_nas_save, methods=["POST"]),
        Route("/api/nas/{mount_id}", api_nas_delete, methods=["DELETE"]),
        Route("/api/nas/{mount_id}/mount", api_nas_mount, methods=["POST"]),
        Route("/api/nas/{mount_id}/unmount", api_nas_unmount, methods=["POST"]),
        Route("/api/system/info", api_system_info),
        Route("/api/system/audio-outputs", api_system_audio_outputs, methods=["GET"]),
        Route("/api/system/audio-output", api_system_audio_output_apply, methods=["POST"]),
        Route("/api/system/shutdown", api_system_shutdown, methods=["POST"]),
        Route("/api/system/reboot", api_system_reboot, methods=["POST"]),
        Route("/api/signal-path", api_signal_path, methods=["GET"]),
        Route("/api/album/extras", api_album_extras, methods=["GET"]),
        Route("/api/album/extras/file", api_album_extras_file, methods=["GET"]),
        Route("/api/history", api_history, methods=["GET"]),
        Route("/api/stats", api_stats, methods=["GET"]),
        Route("/api/discover/roulette", api_discover_roulette, methods=["GET"]),
        Route("/api/dsp", api_dsp_get, methods=["GET"]),
        Route("/api/dsp", api_dsp_put, methods=["PUT"]),
        Route("/api/dsp/import-rew", api_dsp_import_rew, methods=["POST"]),
        Route("/api/dsp/night-loudness", api_dsp_night_loudness, methods=["POST"]),
        Route("/api/dsp/fir/upload", api_dsp_fir_upload, methods=["POST"]),
        Route("/api/dsp/fir/{fir_id}", api_dsp_fir_delete, methods=["DELETE"]),
        Route("/api/pure-mode", api_pure_mode, methods=["POST"]),
        Route("/api/backup/export", api_backup_export, methods=["GET"]),
        Route("/api/backup/import", api_backup_import, methods=["POST"]),
        Route("/api/health/status", api_health_status, methods=["GET"]),
        Route("/api/health/scan", api_health_scan, methods=["POST"]),
        Route("/api/health/cancel", api_health_cancel, methods=["POST"]),
        Route("/", spa_index),
        Mount("/", _RevalidatingStaticFiles(directory=str(frontend_dir), html=True), name="static"),
    ]

    return Starlette(
        debug=False,
        routes=routes,
        middleware=[Middleware(GZipMiddleware, minimum_size=500)],
        lifespan=lifespan,
    )
