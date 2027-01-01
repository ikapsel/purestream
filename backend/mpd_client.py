from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any

log = logging.getLogger("purestream.mpd")

COMPILATIONS_ARTIST_KEY = "__compilations__"

_WORD_DISC_MAP = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}
_ROMAN_DISC_MAP = {
    "i": 1,
    "ii": 2,
    "iii": 3,
    "iv": 4,
    "v": 5,
    "vi": 6,
    "vii": 7,
    "viii": 8,
    "ix": 9,
    "x": 10,
}
_DISC_TOKEN_PATTERN = r"(?:0*\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|viii|vii|iii|ix|iv|vi|ii|i|v|x)"
_DISC_SUBDIR_RE = re.compile(
    rf"^(?:(cd|disc|disk|vol\.?|side|part|act)[\s\-_]*({_DISC_TOKEN_PATTERN})(?:\s*[-–:_~,]\s*(.+)|\s+(.+))?|0*(\d{{1,2}}))$",
    re.IGNORECASE,
)
_LEAF_DISC_SUFFIX_RE = re.compile(
    r"(?:^|[\s\-_\(\[])(?:cd|disc|disk)[\s\-_]*0*(\d{1,2})[\)\]]?\s*$",
    re.IGNORECASE,
)
_TITLE_DISC_PAREN_RE = re.compile(
    r"\s*[\(\[]\s*(?:cd|disc|disk)\s*0*(\d{1,2})\s*[\)\]]\s*$",
    re.IGNORECASE,
)
_TITLE_DISC_IN_BRACKET_RE = re.compile(
    r"(\s*[\(\[][^\)\]]*?)\s*[,\-–]\s*(?:cd|disc|disk)\s*0*(\d{1,2})\s*([\)\]])\s*$",
    re.IGNORECASE,
)
_TITLE_DISC_SUFFIX_RE = re.compile(
    r"(?:\s*[-–:,]\s*|\s+)(?<![A-Za-z])(?:cd|disc|disk)\s*0*(\d{1,2})\s*$",
    re.IGNORECASE,
)
_TITLE_ACT_SUFFIX_RE = re.compile(
    r"(?:\s*[-–:,]\s*|\s+)act\s+([1-9]|viii|vii|iii|iv|vi|ii|i|v)\s*$",
    re.IGNORECASE,
)
_BONUS_DISC_TITLE_RE = re.compile(
    r"^(.+?)\s*(?:[\(\[\-–:,]\s*|\s+)((?:(?:uk|us|jp|japan|eu|deluxe|special|limited|extra|2nd|second)\s+)?bonus\s+(?:disc|cd|disk)\b.*)$",
    re.IGNORECASE,
)
_COLON_SERIES_RE = re.compile(
    r"^(.+?)\s*:\s*(.+?)\s+(viii|vii|iii|ix|iv|vi|ii|i|v|x|[1-9])\s*$",
    re.IGNORECASE,
)
_CAT_SUFFIX_RE = re.compile(r"^(.*?)\s*[\(\[]([A-Za-z]{2,8}[\s\-_]?)(\d{2,6})[\)\]]\s*$")


def _parse_disc_token(token: str, allow_roman: bool = False) -> int | None:
    s = (token or "").strip().lower()
    if not s:
        return None
    if s.isdigit():
        n = int(s)
        return n if 1 <= n <= 30 else None
    if s in _WORD_DISC_MAP:
        return _WORD_DISC_MAP[s]
    if allow_roman and s in _ROMAN_DISC_MAP:
        return _ROMAN_DISC_MAP[s]
    return None


def _first_tag(val: Any, default: str = "") -> str:
    if isinstance(val, list):
        for x in val:
            s = str(x or "").strip()
            if s:
                return s
        return default
    s = str(val or "").strip()
    return s or default


def _dedup_join_tag(val: Any) -> str:
    if isinstance(val, list):
        seen: set[str] = set()
        out: list[str] = []
        for x in val:
            s = str(x or "").strip()
            if s and s.lower() not in seen:
                seen.add(s.lower())
                out.append(s)
        return ", ".join(out)
    return str(val or "").strip()


def _parse_disc_num(disc_val: Any) -> int | None:
    s = str(disc_val or "").strip().split("/")[0].strip()
    if s.isdigit():
        n = int(s)
        if 1 <= n <= 50:
            return n
    return None


def _cue_physical_dir(file_uri: str) -> tuple[bool, str]:
    low = (file_uri or "").lower()
    idx = low.find(".cue/")
    if idx != -1:
        cue_path = file_uri[: idx + 4]
        phys_dir = cue_path.rsplit("/", 1)[0] if "/" in cue_path else ""
        return True, phys_dir
    return False, file_uri.rsplit("/", 1)[0] if "/" in file_uri else ""


def _extract_folder_disc(file_uri: str) -> tuple[str, int | None, str]:
    _is_cue, folder_dir = _cue_physical_dir(file_uri)
    if "/" not in folder_dir:
        return folder_dir, None, ""
    parent_dir, leaf = folder_dir.rsplit("/", 1)
    leaf_clean = leaf.strip()
    m = _DISC_SUBDIR_RE.match(leaf_clean)
    if m:
        prefix_word = (m.group(1) or "").strip().lower()
        raw_tok = m.group(2) or m.group(5) or ""
        allow_roman = prefix_word in ("act", "part", "vol", "vol.", "disc", "disk", "cd")
        num = _parse_disc_token(raw_tok, allow_roman=allow_roman)
        if num is not None and 1 <= num <= 30:
            sub = (m.group(3) or m.group(4) or "").strip(" -–:_~,")
            if not sub and prefix_word == "act":
                sub = f"Act {m.group(2).upper()}"
            return parent_dir, num, sub
    m2 = _LEAF_DISC_SUFFIX_RE.search(leaf_clean)
    if m2:
        num = int(m2.group(1))
        if 1 <= num <= 30:
            return parent_dir, num, ""
    return folder_dir, None, ""


def _strip_title_disc(album: str) -> tuple[str, int | None]:
    raw = (album or "").strip()
    m = _TITLE_DISC_PAREN_RE.search(raw)
    if m:
        cleaned = raw[: m.start()].strip(" -–:,")
        if cleaned:
            return cleaned, int(m.group(1))
    m = _TITLE_DISC_IN_BRACKET_RE.search(raw)
    if m:
        cleaned = (raw[: m.start()] + m.group(1).rstrip(" ,-–") + m.group(3)).strip()
        if cleaned:
            return cleaned, int(m.group(2))
    m = _TITLE_DISC_SUFFIX_RE.search(raw)
    if m:
        cleaned = raw[: m.start()].strip(" -–:,")
        if cleaned:
            return cleaned, int(m.group(1))
    m = _TITLE_ACT_SUFFIX_RE.search(raw)
    if m:
        num = _parse_disc_token(m.group(1), allow_roman=True)
        cleaned = raw[: m.start()].strip(" -–:,")
        if cleaned and num is not None:
            return cleaned, num
    return raw, None


def _split_catalog_suffix(album: str) -> tuple[str, str, int, str] | None:
    raw = (album or "").strip()
    m = _CAT_SUFFIX_RE.match(raw)
    if not m:
        return None
    base = m.group(1).strip()
    prefix = m.group(2)
    num_str = m.group(3)
    if not base or prefix.strip().lower() in ("cd", "disc", "disk"):
        return None
    return base, prefix, int(num_str), num_str


def _album_title_prefix(album: str) -> str:
    raw = (album or "").strip()
    return re.split(r"[:\(\[]|\s+[-–]\s+", raw, maxsplit=1)[0].strip(" .:-–")


def _album_title_skeleton(album: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (album or "").lower())


def _shared_merged_title(titles: list[str], fallback_prefix: str) -> str:
    cleaned = [str(t or "").strip() for t in titles if str(t or "").strip()]
    if not cleaned:
        return fallback_prefix
    first = cleaned[0]
    first_low = first.lower()
    common_len = len(first)
    for t in cleaned[1:]:
        tl = t.lower()
        limit = min(common_len, len(tl))
        i = 0
        while i < limit and first_low[i] == tl[i]:
            i += 1
        common_len = i
    cand = first[:common_len]
    # Drop any unclosed trailing (...) or [...] group
    while cand.count("(") > cand.count(")"):
        idx = cand.rfind("(")
        if idx == -1:
            break
        cand = cand[:idx]
    while cand.count("[") > cand.count("]"):
        idx = cand.rfind("[")
        if idx == -1:
            break
        cand = cand[:idx]
    cand = cand.rstrip(" :–-.,")
    if len(cand) < len(fallback_prefix):
        return fallback_prefix
    return cand


def is_compilation_artist(name: str) -> bool:
    return "various" in (name or "").strip().lower()


def mpd_escape(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def parse_audio_spec(spec: str) -> dict[str, Any]:
    """Parse MPD `audio` string like '96000:24:2' or 'dsd64:2'."""
    if not spec:
        return {"sample_rate": 0, "bits": 0, "channels": 0, "is_dsd": False}
    parts = spec.split(":")
    if parts[0].lower().startswith("dsd"):
        return {
            "sample_rate": parts[0].upper(),
            "bits": 1,
            "channels": int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 2,
            "is_dsd": True,
        }
    sr = int(parts[0]) if len(parts) > 0 and parts[0].isdigit() else 0
    bits = 0
    if len(parts) > 1:
        if parts[1].isdigit():
            bits = int(parts[1])
        elif parts[1] == "f":
            bits = 32
    ch = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 2
    return {"sample_rate": sr, "bits": bits, "channels": ch, "is_dsd": False}


def build_format_info(
    file_uri: str, audio_spec: str, bitrate: int | str | None
) -> dict[str, Any]:
    low_uri = (file_uri or "").lower()
    if ".cue/" in low_uri:
        if ".flac.cue/" in low_uri:
            codec = "FLAC"
        elif ".ape.cue/" in low_uri:
            codec = "APE"
        elif ".wv.cue/" in low_uri:
            codec = "WV"
        else:
            codec = "CUE"
    else:
        ext = file_uri.rsplit(".", 1)[-1].upper() if "." in file_uri else "AUDIO"
        codec_map = {
            "FLAC": "FLAC",
            "WAV": "WAV",
            "AIFF": "AIFF",
            "AIF": "AIFF",
            "ALAC": "ALAC",
            "M4A": "ALAC/AAC",
            "DSF": "DSD",
            "DFF": "DSD",
            "MP3": "MP3",
            "OGG": "OGG",
            "OPUS": "OPUS",
        }
        codec = codec_map.get(ext, ext)
    parsed = parse_audio_spec(audio_spec)
    sr = parsed["sample_rate"]
    bits = parsed["bits"]
    ch = parsed["channels"]
    br = int(bitrate) if str(bitrate or "").isdigit() else 0
    is_hires = bool(
        parsed["is_dsd"]
        or (isinstance(sr, int) and sr > 48000)
        or (isinstance(bits, int) and bits > 16)
    )
    if parsed["is_dsd"]:
        badge = f"{sr} • 1-bit"
    elif sr and bits:
        khz = f"{sr / 1000:g}"
        badge = f"{codec} • {bits}-bit / {khz} kHz"
    elif sr:
        khz = f"{sr / 1000:g}"
        badge = f"{codec} • {khz} kHz"
    else:
        badge = codec
    return {
        "codec": codec,
        "sample_rate": sr,
        "bits": bits,
        "channels": ch,
        "bitrate": br,
        "is_hires": is_hires,
        "is_dsd": parsed["is_dsd"],
        "badge": badge,
    }


def _parse_kv_list(lines: list[str], split_keys: tuple[str, ...]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for line in lines:
        if ": " not in line:
            continue
        k, v = line.split(": ", 1)
        kl = k.lower()
        if kl in split_keys:
            if cur is not None:
                items.append(cur)
            cur = {kl: v}
        elif cur is not None:
            if kl in cur:
                if isinstance(cur[kl], list):
                    cur[kl].append(v)
                else:
                    cur[kl] = [cur[kl], v]
            else:
                cur[kl] = v
    if cur is not None:
        items.append(cur)
    return items


def _parse_kv_dict(lines: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in lines:
        if ": " in line:
            k, v = line.split(": ", 1)
            out[k.lower()] = v
    return out


class MPDConnectionError(RuntimeError):
    pass


class MPDClient:
    """Async MPD client with persistent command + idle connections."""

    is_demo = False

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 6600,
        on_event: Callable[[list[str]], Awaitable[None]] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self._on_event = on_event
        self._cmd_lock = asyncio.Lock()
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._art_lock = asyncio.Lock()
        self._art_reader: asyncio.StreamReader | None = None
        self._art_writer: asyncio.StreamWriter | None = None
        self._idle_task: asyncio.Task[None] | None = None
        self._stopping = False
        self._connected = False
        self.version = ""
        self._lib_cache: dict[str, Any] | None = None
        self._lib_cache_at: float = 0.0
        self._lib_cache_lock = asyncio.Lock()
        self._lib_dirty: bool = False
        self._lib_refresh_task: asyncio.Task[None] | None = None
        self._db_updating: bool = False
        self._artist_aliases: dict[str, str] = {}

    def set_artist_aliases(self, aliases: dict[str, str]) -> bool:
        normalized = {
            str(k).strip().lower(): str(v).strip()
            for k, v in (aliases or {}).items()
            if str(k).strip() and str(v).strip()
        }
        if normalized != self._artist_aliases:
            self._artist_aliases = normalized
            self.invalidate_library_cache(hard=True)
            return True
        return False

    async def get_raw_artist_albums_map(self) -> tuple[dict[str, list[str]], dict[str, int]]:
        cache = await self._load_library_cache()
        return (
            {k: list(v) for k, v in (cache.get("raw_artist_albums") or {}).items()},
            dict(cache.get("raw_artist_tracks") or {}),
        )

    def invalidate_library_cache(self, hard: bool = False) -> None:
        if hard:
            self._lib_cache = None
            self._lib_cache_at = 0.0
            self._lib_dirty = False
            return
        self._lib_dirty = True
        if self._lib_cache is not None:
            self._schedule_lib_refresh()

    def _schedule_lib_refresh(self) -> None:
        if self._stopping:
            return
        if self._lib_refresh_task and not self._lib_refresh_task.done():
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return

        async def _bg() -> None:
            try:
                await self._rebuild_library_cache()
            except Exception as exc:
                log.debug("Background library cache refresh failed: %s", exc)

        self._lib_refresh_task = loop.create_task(_bg(), name="mpd-lib-refresh")

    @property
    def connected(self) -> bool:
        return self._connected

    async def start(self) -> None:
        self._stopping = False
        try:
            await self._ensure_cmd_conn()
        except Exception as exc:
            log.warning("MPD initial connect failed (%s:%s): %s", self.host, self.port, exc)
        self._idle_task = asyncio.create_task(self._idle_loop(), name="mpd-idle")

    async def stop(self) -> None:
        self._stopping = True
        if self._lib_refresh_task:
            self._lib_refresh_task.cancel()
            try:
                await self._lib_refresh_task
            except asyncio.CancelledError:
                pass
            self._lib_refresh_task = None
        if self._idle_task:
            self._idle_task.cancel()
            try:
                await self._idle_task
            except asyncio.CancelledError:
                pass
            self._idle_task = None
        await self._close_cmd_conn()
        await self._close_art_conn()

    async def _close_art_conn(self) -> None:
        if self._art_writer:
            try:
                self._art_writer.close()
                await self._art_writer.wait_closed()
            except Exception:
                pass
        self._art_reader = None
        self._art_writer = None

    async def _ensure_art_conn(self) -> None:
        if self._art_reader and self._art_writer and not self._art_writer.is_closing():
            return
        await self._close_art_conn()
        reader, writer, _ver = await self._open_conn()
        self._art_reader = reader
        self._art_writer = writer

    async def _close_cmd_conn(self) -> None:
        self._connected = False
        if self._writer:
            try:
                self._writer.close()
                await self._writer.wait_closed()
            except Exception:
                pass
        self._reader = None
        self._writer = None

    async def _open_conn(self) -> tuple[asyncio.StreamReader, asyncio.StreamWriter, str]:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(self.host, self.port), timeout=4.0
        )
        greeting = (await asyncio.wait_for(reader.readline(), timeout=4.0)).decode(
            "utf-8", errors="replace"
        ).strip()
        if not greeting.startswith("OK MPD"):
            writer.close()
            raise MPDConnectionError(f"Unexpected MPD greeting: {greeting}")
        return reader, writer, greeting.replace("OK MPD ", "", 1).strip()

    async def _ensure_cmd_conn(self) -> None:
        if self._reader and self._writer and not self._writer.is_closing():
            return
        await self._close_cmd_conn()
        reader, writer, ver = await self._open_conn()
        self._reader = reader
        self._writer = writer
        self.version = ver
        self._connected = True
        log.info("Connected to MPD %s at %s:%s", ver, self.host, self.port)

    async def _idle_loop(self) -> None:
        backoff = 1.0
        while not self._stopping:
            writer: asyncio.StreamWriter | None = None
            try:
                reader, writer, ver = await self._open_conn()
                self.version = ver
                self._connected = True
                backoff = 1.0
                while not self._stopping:
                    writer.write(
                        b"idle player mixer playlist stored_playlist database options\n"
                    )
                    await writer.drain()
                    changed: list[str] = []
                    while True:
                        raw = await reader.readline()
                        if not raw:
                            raise MPDConnectionError("MPD idle connection closed")
                        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                        if line == "OK":
                            break
                        if line.startswith("ACK "):
                            raise MPDConnectionError(line)
                        if line.startswith("changed: "):
                            changed.append(line.split(": ", 1)[1].strip())
                    if changed and self._on_event:
                        if "database" in changed:
                            self.invalidate_library_cache()
                        try:
                            await self._on_event(changed)
                        except Exception as exc:
                            log.exception("MPD event callback error: %s", exc)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self._connected = False
                log.debug("MPD idle reconnect in %.1fs: %s", backoff, exc)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 1.5, 10.0)
            finally:
                if writer:
                    try:
                        writer.close()
                        await writer.wait_closed()
                    except Exception:
                        pass

    async def _cmd(self, command: str) -> list[str]:
        async with self._cmd_lock:
            for attempt in range(2):
                try:
                    await self._ensure_cmd_conn()
                    assert self._writer and self._reader
                    self._writer.write((command + "\n").encode("utf-8"))
                    await self._writer.drain()
                    lines: list[str] = []
                    while True:
                        raw = await asyncio.wait_for(self._reader.readline(), timeout=8.0)
                        if not raw:
                            raise MPDConnectionError("EOF from MPD")
                        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                        if line == "OK":
                            return lines
                        if line.startswith("ACK "):
                            # Do not reconnect on logical MPD errors
                            raise RuntimeError(line)
                        lines.append(line)
                except (ConnectionError, OSError, asyncio.TimeoutError, MPDConnectionError):
                    await self._close_cmd_conn()
                    if attempt == 1:
                        raise
            return []

    async def _cmd_list(self, commands: list[str]) -> list[str]:
        """Execute multiple MPD commands in a single round-trip via command_list."""
        if not commands:
            return []
        payload = "command_list_begin\n" + "\n".join(commands) + "\ncommand_list_end\n"
        async with self._cmd_lock:
            for attempt in range(2):
                try:
                    await self._ensure_cmd_conn()
                    assert self._writer and self._reader
                    self._writer.write(payload.encode("utf-8"))
                    await self._writer.drain()
                    lines: list[str] = []
                    while True:
                        raw = await asyncio.wait_for(self._reader.readline(), timeout=12.0)
                        if not raw:
                            raise MPDConnectionError("EOF from MPD")
                        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                        if line == "OK":
                            return lines
                        if line.startswith("ACK "):
                            raise RuntimeError(line)
                        lines.append(line)
                except (ConnectionError, OSError, asyncio.TimeoutError, MPDConnectionError):
                    await self._close_cmd_conn()
                    if attempt == 1:
                        raise
            return []

    async def _cmd_list_ok(self, commands: list[str]) -> list[list[str]]:
        """Execute multiple MPD commands in one round-trip, splitting outputs on list_OK."""
        if not commands:
            return []
        payload = "command_list_ok_begin\n" + "\n".join(commands) + "\ncommand_list_end\n"
        async with self._cmd_lock:
            for attempt in range(2):
                try:
                    await self._ensure_cmd_conn()
                    assert self._writer and self._reader
                    self._writer.write(payload.encode("utf-8"))
                    await self._writer.drain()
                    groups: list[list[str]] = []
                    cur: list[str] = []
                    while True:
                        raw = await asyncio.wait_for(self._reader.readline(), timeout=8.0)
                        if not raw:
                            raise MPDConnectionError("EOF from MPD")
                        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                        if line == "list_OK":
                            groups.append(cur)
                            cur = []
                        elif line == "OK":
                            return groups
                        elif line.startswith("ACK "):
                            raise RuntimeError(line)
                        else:
                            cur.append(line)
                except (ConnectionError, OSError, asyncio.TimeoutError, MPDConnectionError):
                    await self._close_cmd_conn()
                    if attempt == 1:
                        raise
            return []

    async def _load_library_cache(self) -> dict[str, Any]:
        """Stale-while-revalidate MPD library cache backed by streaming listallinfo."""
        if self._lib_cache is not None:
            now = time.monotonic()
            if self._lib_dirty or (self._db_updating and (now - self._lib_cache_at) >= 30.0):
                self._schedule_lib_refresh()
            return self._lib_cache
        return await self._rebuild_library_cache()

    async def _rebuild_library_cache(self) -> dict[str, Any]:
        """Stream MPD listallinfo once over a dedicated connection so _cmd_lock stays free."""
        async with self._lib_cache_lock:
            now = time.monotonic()
            if self._lib_cache is not None and not self._lib_dirty and (
                not self._db_updating or (now - self._lib_cache_at) < 30.0
            ):
                return self._lib_cache
            self._lib_dirty = False

            reader: asyncio.StreamReader | None = None
            writer: asyncio.StreamWriter | None = None
            raw_tracks: list[dict[str, Any]] = []
            real_files_per_dir: dict[str, int] = {}
            grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
            display_names: dict[tuple[str, str], tuple[str, str]] = {}
            explicit_aa_flags: dict[tuple[str, str], bool] = {}
            explicit_disc_flags: dict[tuple[str, str], bool] = {}
            group_root_dirs: dict[tuple[str, str], str] = {}
            genres_set: set[str] = set()

            def _flush_track(cur: dict[str, Any] | None) -> None:
                if not cur or not cur.get("file"):
                    return
                raw_aa = _dedup_join_tag(cur.get("albumartist"))
                has_explicit_aa = bool(raw_aa)

                tr = self._normalize_track(cur)
                root_dir, folder_disc, folder_disc_sub = _extract_folder_disc(tr["file"])
                clean_alb, title_disc = _strip_title_disc(tr["album"] or "Ismeretlen album")
                tag_disc = _parse_disc_num(tr.get("disc"))

                has_explicit_disc = False
                if title_disc is not None and (tag_disc is None or tag_disc == 1):
                    eff_disc = title_disc
                    has_explicit_disc = True
                elif folder_disc is not None and (tag_disc is None or tag_disc == 1):
                    eff_disc = folder_disc
                    has_explicit_disc = True
                else:
                    eff_disc = tag_disc or 1
                    raw_disc_str = str(tr.get("disc") or "")
                    if (tag_disc is not None and tag_disc > 1) or "/" in raw_disc_str:
                        has_explicit_disc = True

                tr["disc"] = str(eff_disc)
                if folder_disc_sub:
                    tr["disc_subtitle"] = folder_disc_sub
                tr["_root_dir"] = root_dir

                if has_explicit_aa:
                    aa = raw_aa
                    key = (aa.lower(), clean_alb.lower())
                else:
                    # Keep albums without AlbumArtist intact while merging CD1/CD2 subfolders
                    aa = tr["artist"] or "Ismeretlen előadó"
                    key = (f"__no_aa__:{root_dir.lower()}", clean_alb.lower())

                if key not in display_names:
                    display_names[key] = (aa, clean_alb)
                    group_root_dirs[key] = root_dir
                if has_explicit_aa:
                    explicit_aa_flags[key] = True
                if has_explicit_disc:
                    explicit_disc_flags[key] = True
                grouped.setdefault(key, []).append(tr)
                if tr.get("genre"):
                    genres_set.add(tr["genre"])

            async def _open_lib_conn() -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
                r, w = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port, limit=1024 * 1024),
                    timeout=5.0,
                )
                greeting = (
                    await asyncio.wait_for(r.readline(), timeout=4.0)
                ).decode("utf-8", errors="replace").strip()
                if not greeting.startswith("OK MPD"):
                    w.close()
                    raise MPDConnectionError(f"Unexpected MPD greeting: {greeting}")
                return r, w

            async def _close_lib_conn(w: asyncio.StreamWriter | None) -> None:
                if w:
                    try:
                        w.close()
                        await w.wait_closed()
                    except Exception:
                        pass

            async def _parse_stream(
                r: asyncio.StreamReader,
                w: asyncio.StreamWriter,
                cmd: str,
                collect_dirs: list[str] | None = None,
            ) -> None:
                w.write((cmd + "\n").encode("utf-8"))
                await w.drain()

                buffered_tracks: list[dict[str, Any]] = []
                buffered_dirs: list[str] = []
                cur: dict[str, Any] | None = None
                saw_ok = False
                while True:
                    raw = await asyncio.wait_for(r.readline(), timeout=30.0)
                    if not raw:
                        break
                    line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                    if line == "OK":
                        saw_ok = True
                        break
                    if line.startswith("ACK "):
                        raise RuntimeError(line)
                    if ": " not in line:
                        continue
                    k, v = line.split(": ", 1)
                    kl = k.lower()
                    if kl in ("file", "directory", "playlist"):
                        if cur and cur.get("file"):
                            buffered_tracks.append(cur)
                        cur = {"file": v} if kl == "file" else None
                        if kl == "directory" and collect_dirs is not None:
                            buffered_dirs.append(v)
                    elif cur is not None:
                        if kl in cur:
                            if isinstance(cur[kl], list):
                                cur[kl].append(v)
                            else:
                                cur[kl] = [cur[kl], v]
                        else:
                            cur[kl] = v
                if cur and cur.get("file"):
                    buffered_tracks.append(cur)
                if not saw_ok:
                    raise MPDConnectionError(f"Unexpected EOF from MPD during: {cmd}")
                # Commit only complete responses so partial failures never corrupt or duplicate cache
                for t_raw in buffered_tracks:
                    uri = str(t_raw.get("file") or "")
                    base = uri.rsplit("/", 1)[-1]
                    if base.startswith("._"):
                        continue
                    is_cue, phys_dir = _cue_physical_dir(uri)
                    if not is_cue:
                        dkey = phys_dir.lower()
                        real_files_per_dir[dkey] = real_files_per_dir.get(dkey, 0) + 1
                    raw_tracks.append(t_raw)
                if collect_dirs is not None:
                    collect_dirs.extend(buffered_dirs)

            try:
                reader, writer = await _open_lib_conn()
                top_dirs: list[str] = []
                await _parse_stream(reader, writer, "lsinfo", collect_dirs=top_dirs)

                if top_dirs:
                    second_dirs: list[str] = []
                    for td in top_dirs:
                        await _parse_stream(
                            reader,
                            writer,
                            f"lsinfo {mpd_escape(td)}",
                            collect_dirs=second_dirs,
                        )

                    for sd in second_dirs:
                        try:
                            await _parse_stream(
                                reader, writer, f"listallinfo {mpd_escape(sd)}"
                            )
                        except MPDConnectionError as exc:
                            log.warning(
                                "MPD listallinfo failed for %s (%s); falling back to recursive lsinfo",
                                sd,
                                exc,
                            )
                            await _close_lib_conn(writer)
                            reader, writer = await _open_lib_conn()
                            stack = [sd]
                            while stack:
                                cur_dir = stack.pop()
                                sub_dirs: list[str] = []
                                await _parse_stream(
                                    reader,
                                    writer,
                                    f"lsinfo {mpd_escape(cur_dir)}",
                                    collect_dirs=sub_dirs,
                                )
                                stack.extend(reversed(sub_dirs))
                elif not raw_tracks:
                    # Fallback for flat libraries or simple mock MPD servers
                    await _parse_stream(reader, writer, "listallinfo")
            except Exception as exc:
                log.warning("MPD library cache rebuild failed: %s", exc)
                raise
            finally:
                await _close_lib_conn(writer)

            # Skip redundant virtual .cue/trackXXXX entries when the folder already has split audio files
            for t_raw in raw_tracks:
                uri = str(t_raw.get("file") or "")
                is_cue, phys_dir = _cue_physical_dir(uri)
                if is_cue and real_files_per_dir.get(phys_dir.lower(), 0) >= 2:
                    continue
                _flush_track(t_raw)

            def _track_sort_key(t: dict[str, Any]) -> tuple[int, int, str]:
                d = str(t.get("disc", "1")).split("/")[0]
                tr_no = str(t.get("track", "0")).split("/")[0]
                return (int(d) if d.isdigit() else 1, int(tr_no) if tr_no.isdigit() else 0, t["file"])

            # Pre-resolve album entries so multi-disc box sets & deluxe editions can merge cleanly
            resolved_entries: list[dict[str, Any]] = []
            for key, tr_list in grouped.items():
                aa, alb = display_names[key]
                has_explicit_aa = bool(explicit_aa_flags.get(key))
                artist_bucket = ""

                if has_explicit_aa:
                    artist_bucket = (
                        COMPILATIONS_ARTIST_KEY
                        if is_compilation_artist(aa)
                        else aa.lower()
                    )
                else:
                    # Roon-style fallback when AlbumArtist tag is missing:
                    # - 1 distinct track artist -> credit that artist
                    # - 2+ distinct track artists -> treat as untagged compilation
                    distinct_artists: dict[str, str] = {}
                    for t in tr_list:
                        ta = str(t.get("artist") or "").strip()
                        if ta and ta != "Ismeretlen előadó":
                            distinct_artists.setdefault(ta.lower(), ta)
                    if len(distinct_artists) == 1:
                        sole_artist = next(iter(distinct_artists.values()))
                        aa = sole_artist
                        artist_bucket = (
                            COMPILATIONS_ARTIST_KEY
                            if is_compilation_artist(sole_artist)
                            else sole_artist.lower()
                        )
                    elif len(distinct_artists) >= 2:
                        aa = "Various Artists"
                        artist_bucket = COMPILATIONS_ARTIST_KEY

                disc_nums = {_parse_disc_num(t.get("disc")) or 1 for t in tr_list}
                orig_aa = aa
                if (
                    artist_bucket
                    and artist_bucket != COMPILATIONS_ARTIST_KEY
                    and artist_bucket in self._artist_aliases
                ):
                    canonical = self._artist_aliases[artist_bucket]
                    aa = canonical
                    artist_bucket = canonical.lower()
                resolved_entries.append(
                    {
                        "key": key,
                        "aa": aa,
                        "orig_aa": orig_aa,
                        "alb": alb,
                        "has_explicit_aa": has_explicit_aa,
                        "has_explicit_disc": bool(explicit_disc_flags.get(key)),
                        "artist_bucket": artist_bucket,
                        "root_dir": group_root_dirs.get(key, ""),
                        "disc_nums": disc_nums,
                        "tracks": tr_list,
                    }
                )

            raw_artist_albums: dict[str, list[str]] = {}
            raw_artist_tracks: dict[str, int] = {}
            raw_display_by_low: dict[str, str] = {}
            raw_alb_seen: dict[str, set[str]] = {}
            for ent in resolved_entries:
                orig_name = str(ent.get("orig_aa") or "").strip()
                if (
                    not orig_name
                    or orig_name == "Ismeretlen előadó"
                    or ent["artist_bucket"] == COMPILATIONS_ARTIST_KEY
                    or is_compilation_artist(orig_name)
                ):
                    continue
                olow = orig_name.lower()
                disp = raw_display_by_low.setdefault(olow, orig_name)
                raw_artist_tracks[disp] = raw_artist_tracks.get(disp, 0) + len(ent["tracks"])
                seen_set = raw_alb_seen.setdefault(disp, set())
                alb_title = str(ent["alb"] or "").strip()
                if alb_title and alb_title.lower() not in seen_set:
                    seen_set.add(alb_title.lower())
                    raw_artist_albums.setdefault(disp, []).append(alb_title)

            # Pass 0: merge same-folder entries split only because some tracks lack AlbumArtist
            # e.g. Cassandra Wilson / Presser Gábor / Steven Wilson
            pass0_map: dict[tuple[str, str, str], dict[str, Any]] = {}
            pass0_entries: list[dict[str, Any]] = []
            for ent in resolved_entries:
                if ent["artist_bucket"] and ent["root_dir"]:
                    p0_key = (
                        ent["artist_bucket"],
                        ent["root_dir"].lower(),
                        ent["alb"].lower(),
                    )
                    existing = pass0_map.get(p0_key)
                    if existing is not None:
                        existing["tracks"].extend(ent["tracks"])
                        existing["disc_nums"].update(ent["disc_nums"])
                        existing["has_explicit_disc"] = (
                            existing["has_explicit_disc"] or ent["has_explicit_disc"]
                        )
                        if ent["has_explicit_aa"] and not existing["has_explicit_aa"]:
                            existing["has_explicit_aa"] = True
                            existing["aa"] = ent["aa"]
                            existing["key"] = ent["key"]
                        continue
                    pass0_map[p0_key] = ent
                pass0_entries.append(ent)
            resolved_entries = pass0_entries

            # Pass 0.5: collapse minor punctuation/spacing variants in the exact same folder
            # e.g. Yello 'Time Lab' vs 'Timelab', Gary Moore 'Have Some Moore: ...' vs '. ...'
            p05_map: dict[tuple[str, str, str], dict[str, Any]] = {}
            p05_entries: list[dict[str, Any]] = []
            for ent in resolved_entries:
                skel = _album_title_skeleton(ent["alb"])
                if ent["artist_bucket"] and ent["root_dir"] and len(skel) >= 4:
                    p05_key = (ent["artist_bucket"], ent["root_dir"].lower(), skel)
                    existing = p05_map.get(p05_key)
                    if existing is not None:
                        if len(ent["tracks"]) > len(existing["tracks"]) or (
                            len(ent["tracks"]) == len(existing["tracks"])
                            and len(ent["alb"]) > len(existing["alb"])
                        ):
                            existing["alb"] = ent["alb"]
                            existing["key"] = ent["key"]
                        existing["tracks"].extend(ent["tracks"])
                        existing["disc_nums"].update(ent["disc_nums"])
                        existing["has_explicit_disc"] = (
                            existing["has_explicit_disc"] or ent["has_explicit_disc"]
                        )
                        if ent["has_explicit_aa"] and not existing["has_explicit_aa"]:
                            existing["has_explicit_aa"] = True
                            existing["aa"] = ent["aa"]
                        continue
                    p05_map[p05_key] = ent
                p05_entries.append(ent)
            resolved_entries = p05_entries

            # Pass A: merge sequential catalog-numbered box sets in the same folder
            # e.g. Oasis Morning Glory (SICP 4152), (SICP 4153), (SICP 4154)
            cat_buckets: dict[tuple[str, str, str, str], list[tuple[int, int, str, str, str]]] = {}
            for idx, entry in enumerate(resolved_entries):
                if not entry["root_dir"]:
                    continue
                parsed_cat = _split_catalog_suffix(entry["alb"])
                if not parsed_cat:
                    continue
                base_title, prefix, num, num_str = parsed_cat
                bkey = (
                    entry["artist_bucket"],
                    entry["root_dir"].lower(),
                    base_title.lower(),
                    prefix.lower(),
                )
                cat_buckets.setdefault(bkey, []).append((idx, num, num_str, base_title, prefix))

            merged_indices: set[int] = set()
            final_entries: list[dict[str, Any]] = []
            for items in cat_buckets.values():
                if len(items) < 2:
                    continue
                if len({it[1] for it in items}) < 2:
                    continue
                items.sort(key=lambda x: x[1])
                first_entry = resolved_entries[items[0][0]]
                base_title = items[0][3]
                prefix = items[0][4]
                first_num_str = items[0][2]
                last_num_str = items[-1][2]
                combined_tracks: list[dict[str, Any]] = []
                for disc_idx, (e_idx, _num, num_str, _bt, pref) in enumerate(items, start=1):
                    ent = resolved_entries[e_idx]
                    merged_indices.add(e_idx)
                    cat_label = f"{pref}{num_str}".strip()
                    for t in ent["tracks"]:
                        t["disc"] = str(disc_idx)
                        if not t.get("disc_subtitle"):
                            t["disc_subtitle"] = cat_label
                        combined_tracks.append(t)
                final_entries.append(
                    {
                        "key": first_entry["key"],
                        "aa": first_entry["aa"],
                        "orig_aa": first_entry.get("orig_aa", first_entry["aa"]),
                        "alb": f"{base_title} ({prefix}{first_num_str}–{last_num_str})",
                        "has_explicit_aa": first_entry["has_explicit_aa"],
                        "artist_bucket": first_entry["artist_bucket"],
                        "tracks": combined_tracks,
                    }
                )

            # Pass B: merge same-folder deluxe editions with disjoint disc numbers & shared title prefix
            # e.g. U2 Achtung Baby (30th Anniversary Edition) Disc 1 + Discs 2-4, Paul McCartney Flowers In The Dirt
            deluxe_buckets: dict[tuple[str, str, str], list[tuple[int, str]]] = {}
            for idx, entry in enumerate(resolved_entries):
                if idx in merged_indices:
                    continue
                if not entry["root_dir"] or not entry["artist_bucket"]:
                    continue
                prefix = _album_title_prefix(entry["alb"])
                if len(prefix) < 2:
                    continue
                dkey = (entry["artist_bucket"], entry["root_dir"].lower(), prefix.lower())
                deluxe_buckets.setdefault(dkey, []).append((idx, prefix))

            for items in deluxe_buckets.values():
                if len(items) < 2:
                    continue
                ents = [resolved_entries[e_idx] for e_idx, _pref in items]
                if not any(ent["has_explicit_disc"] for ent in ents):
                    continue
                all_discs: set[int] = set()
                total_disc_count = 0
                for ent in ents:
                    total_disc_count += len(ent["disc_nums"])
                    all_discs.update(ent["disc_nums"])
                if len(all_discs) < 2 or total_disc_count != len(all_discs):
                    continue
                items.sort(key=lambda x: min(resolved_entries[x[0]]["disc_nums"]))
                ents_sorted = [resolved_entries[e_idx] for e_idx, _pref in items]
                first_entry = ents_sorted[0]
                prefix = items[0][1]
                shared_title = _shared_merged_title([e["alb"] for e in ents_sorted], prefix)
                combined_tracks = []
                for e_idx, _pref in items:
                    ent = resolved_entries[e_idx]
                    merged_indices.add(e_idx)
                    remainder = ent["alb"][len(shared_title) :].strip(" :–-()[]")
                    for t in ent["tracks"]:
                        if (
                            not t.get("disc_subtitle")
                            and len(ent["disc_nums"]) == 1
                            and remainder
                        ):
                            t["disc_subtitle"] = remainder
                        combined_tracks.append(t)
                final_entries.append(
                    {
                        "key": first_entry["key"],
                        "aa": first_entry["aa"],
                        "orig_aa": first_entry.get("orig_aa", first_entry["aa"]),
                        "alb": shared_title,
                        "has_explicit_aa": first_entry["has_explicit_aa"],
                        "artist_bucket": first_entry["artist_bucket"],
                        "tracks": combined_tracks,
                    }
                )

            # Pass C1: merge same-folder Bonus Disc entries (e.g. Yes Magnification + Magnification UK Bonus Disc)
            for idx, entry in enumerate(resolved_entries):
                if idx in merged_indices or not entry["root_dir"] or not entry["artist_bucket"]:
                    continue
                mb = _BONUS_DISC_TITLE_RE.match(entry["alb"].strip())
                if not mb:
                    continue
                base_name = mb.group(1).strip(" -–:,([")
                bonus_label = mb.group(2).strip(" ()[]-–:")
                if not base_name or not bonus_label:
                    continue
                base_low = base_name.lower()
                rdir_low = entry["root_dir"].lower()
                target_idx: int | None = None
                for j, cand in enumerate(resolved_entries):
                    if j == idx or j in merged_indices:
                        continue
                    if cand["artist_bucket"] != entry["artist_bucket"]:
                        continue
                    if cand["root_dir"].lower() != rdir_low:
                        continue
                    if (
                        cand["alb"].lower() == base_low
                        or _album_title_prefix(cand["alb"]).lower() == base_low
                    ):
                        target_idx = j
                        break
                if target_idx is None:
                    continue
                base_ent = resolved_entries[target_idx]
                next_disc = max(base_ent["disc_nums"]) + 1 if base_ent["disc_nums"] else 2
                for t in entry["tracks"]:
                    t["disc"] = str(next_disc)
                    if not t.get("disc_subtitle"):
                        t["disc_subtitle"] = bonus_label
                base_ent["tracks"].extend(entry["tracks"])
                base_ent["disc_nums"].add(next_disc)
                base_ent["has_explicit_disc"] = True
                merged_indices.add(idx)

            # Pass C2: merge same-folder colon-prefixed sequential Roman/numbered series
            # e.g. Queen 'The Platinum Collection: Greatest Hits II' & 'III'
            series_buckets: dict[tuple[str, str, str], list[tuple[int, int, str, str]]] = {}
            for idx, entry in enumerate(resolved_entries):
                if idx in merged_indices or not entry["root_dir"] or not entry["artist_bucket"]:
                    continue
                ms = _COLON_SERIES_RE.match(entry["alb"].strip())
                if not ms:
                    continue
                base_before = ms.group(1).strip()
                sub_base = ms.group(2).strip()
                tok = ms.group(3).strip()
                num = _parse_disc_token(tok, allow_roman=True)
                if len(base_before) < 4 or num is None:
                    continue
                sub_label = f"{sub_base} {tok}".strip()
                skey = (entry["artist_bucket"], entry["root_dir"].lower(), base_before.lower())
                series_buckets.setdefault(skey, []).append((idx, num, base_before, sub_label))

            for items in series_buckets.values():
                if len(items) < 2:
                    continue
                if len({it[1] for it in items}) != len(items):
                    continue
                items.sort(key=lambda x: x[1])
                first_entry = resolved_entries[items[0][0]]
                base_title = items[0][2]
                combined_tracks = []
                for disc_idx, (e_idx, _num, _bt, sub_label) in enumerate(items, start=1):
                    ent = resolved_entries[e_idx]
                    merged_indices.add(e_idx)
                    for t in ent["tracks"]:
                        t["disc"] = str(disc_idx)
                        if not t.get("disc_subtitle"):
                            t["disc_subtitle"] = sub_label
                        combined_tracks.append(t)
                final_entries.append(
                    {
                        "key": first_entry["key"],
                        "aa": first_entry["aa"],
                        "orig_aa": first_entry.get("orig_aa", first_entry["aa"]),
                        "alb": base_title,
                        "has_explicit_aa": first_entry["has_explicit_aa"],
                        "artist_bucket": first_entry["artist_bucket"],
                        "tracks": combined_tracks,
                    }
                )

            for idx, entry in enumerate(resolved_entries):
                if idx not in merged_indices:
                    final_entries.append(entry)

            albums: list[dict[str, Any]] = []
            tracks_by_album: dict[tuple[str, str], list[dict[str, Any]]] = {}
            tracks_by_album_only: dict[str, list[dict[str, Any]]] = {}
            artist_track_counts: dict[str, int] = {}
            artist_album_counts: dict[str, int] = {}
            artist_display: dict[str, str] = {}
            comp_album_count = 0
            comp_track_count = 0

            for entry in final_entries:
                tr_list = entry["tracks"]
                tr_list.sort(key=_track_sort_key)
                clean_tracks = [
                    {k: v for k, v in t.items() if not k.startswith("_")}
                    for t in tr_list
                ]
                aa = entry["aa"]
                alb = entry["alb"]
                key = entry["key"]
                has_explicit_aa = entry["has_explicit_aa"]
                artist_bucket = entry["artist_bucket"]
                disc_count = len({_parse_disc_num(t.get("disc")) or 1 for t in clean_tracks}) or 1

                first = clean_tracks[0]
                alb_genre = first.get("genre", "")
                alb_year = first.get("date", "")[:4] if first.get("date") else ""
                is_hires = any(t["format"].get("is_hires") for t in clean_tracks)
                alb_obj = {
                    "artist": aa,
                    "album": alb,
                    "year": alb_year,
                    "genre": alb_genre,
                    "track_count": len(clean_tracks),
                    "disc_count": disc_count,
                    "total_duration": round(sum(t["duration"] for t in clean_tracks), 2),
                    "cover_file": first["file"],
                    "format": first["format"],
                    "is_hires": is_hires,
                    "_has_album_artist": has_explicit_aa,
                    "_artist_bucket": artist_bucket,
                }
                albums.append(alb_obj)
                tracks_by_album[key] = clean_tracks
                if artist_bucket == COMPILATIONS_ARTIST_KEY and aa == "Various Artists":
                    tracks_by_album.setdefault(("various artists", alb.lower()), clean_tracks)
                elif aa:
                    tracks_by_album[(aa.lower(), alb.lower())] = clean_tracks
                orig_aa = str(entry.get("orig_aa") or "").strip()
                if orig_aa and orig_aa.lower() != aa.lower():
                    tracks_by_album.setdefault((orig_aa.lower(), alb.lower()), clean_tracks)
                if alb.lower() not in tracks_by_album_only:
                    tracks_by_album_only[alb.lower()] = clean_tracks

                if not artist_bucket:
                    continue
                if artist_bucket == COMPILATIONS_ARTIST_KEY:
                    comp_album_count += 1
                    comp_track_count += len(clean_tracks)
                else:
                    artist_display.setdefault(artist_bucket, aa)
                    artist_track_counts[artist_bucket] = artist_track_counts.get(artist_bucket, 0) + len(clean_tracks)
                    artist_album_counts[artist_bucket] = artist_album_counts.get(artist_bucket, 0) + 1

            artists: list[dict[str, Any]] = []
            if comp_album_count > 0:
                artists.append(
                    {
                        "name": COMPILATIONS_ARTIST_KEY,
                        "is_compilation": True,
                        "album_count": comp_album_count,
                        "track_count": comp_track_count,
                    }
                )
            for alow in sorted(artist_display.keys(), key=lambda x: artist_display[x].lower()):
                artists.append(
                    {
                        "name": artist_display[alow],
                        "album_count": artist_album_counts[alow],
                        "track_count": artist_track_counts[alow],
                    }
                )

            cache = {
                "albums": albums,
                "tracks_by_album": tracks_by_album,
                "tracks_by_album_only": tracks_by_album_only,
                "artists": artists,
                "genres": sorted(genres_set, key=str.lower),
                "raw_artist_albums": raw_artist_albums,
                "raw_artist_tracks": raw_artist_tracks,
            }
            self._lib_cache = cache
            self._lib_cache_at = time.monotonic()
            log.info(
                "MPD library cache built: %d albums, %d artists",
                len(albums),
                len(artists),
            )
            return cache

    async def _art_cmd_binary(self, command: str, timeout: float = 3.5) -> tuple[dict[str, str], bytes]:
        """Run binary cover-art command over dedicated connection so _cmd_lock stays free."""
        async with self._art_lock:
            for attempt in range(2):
                try:
                    await self._ensure_art_conn()
                    assert self._art_writer and self._art_reader
                    self._art_writer.write((command + "\n").encode("utf-8"))
                    await self._art_writer.drain()
                    headers: dict[str, str] = {}
                    payload = b""
                    while True:
                        raw = await asyncio.wait_for(self._art_reader.readline(), timeout=timeout)
                        if not raw:
                            raise MPDConnectionError("EOF from MPD art connection")
                        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                        if line == "OK":
                            return headers, payload
                        if line.startswith("ACK "):
                            raise RuntimeError(line)
                        if ": " in line:
                            k, v = line.split(": ", 1)
                            kl = k.lower()
                            if kl == "binary":
                                n = int(v)
                                payload = await asyncio.wait_for(
                                    self._art_reader.readexactly(n), timeout=timeout
                                )
                                await asyncio.wait_for(self._art_reader.readline(), timeout=timeout)
                            else:
                                headers[kl] = v
                except (ConnectionError, OSError, asyncio.TimeoutError, MPDConnectionError):
                    await self._close_art_conn()
                    if attempt == 1:
                        raise
            return {}, b""

    async def _cmd_binary(self, command: str) -> tuple[dict[str, str], bytes]:
        async with self._cmd_lock:
            await self._ensure_cmd_conn()
            assert self._writer and self._reader
            self._writer.write((command + "\n").encode("utf-8"))
            await self._writer.drain()
            headers: dict[str, str] = {}
            payload = b""
            while True:
                raw = await asyncio.wait_for(self._reader.readline(), timeout=8.0)
                if not raw:
                    raise MPDConnectionError("EOF from MPD binary")
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if line == "OK":
                    return headers, payload
                if line.startswith("ACK "):
                    raise RuntimeError(line)
                if ": " in line:
                    k, v = line.split(": ", 1)
                    kl = k.lower()
                    if kl == "binary":
                        n = int(v)
                        payload = await asyncio.wait_for(self._reader.readexactly(n), timeout=8.0)
                        # Consume trailing newline after binary chunk
                        await asyncio.wait_for(self._reader.readline(), timeout=4.0)
                    else:
                        headers[kl] = v

    def _normalize_track(self, raw: dict[str, Any]) -> dict[str, Any]:
        file_uri = str(raw.get("file", ""))
        is_stream = file_uri.startswith(("http://", "https://"))
        station_name = _first_tag(raw.get("name")) if is_stream else ""
        artist = (
            _dedup_join_tag(raw.get("artist"))
            or _dedup_join_tag(raw.get("albumartist"))
            or (station_name or "Webrádió" if is_stream else "Ismeretlen előadó")
        )
        album_artist = _dedup_join_tag(raw.get("albumartist")) or artist
        if is_stream:
            title = _first_tag(raw.get("title")) or station_name or file_uri
            album = _first_tag(raw.get("album")) or station_name or "Élő webrádió"
        else:
            title = _first_tag(raw.get("title")) or (file_uri.rsplit("/", 1)[-1].rsplit(".", 1)[0] if file_uri else "")
            album = _first_tag(raw.get("album")) or "Ismeretlen album"
        genre = _dedup_join_tag(raw.get("genre"))
        date_val = _first_tag(raw.get("date"))
        track_val = _first_tag(raw.get("track"))
        disc_val = _first_tag(raw.get("disc"))
        dur = 0.0
        try:
            dur = float(_first_tag(raw.get("duration")) or _first_tag(raw.get("time")) or 0.0)
        except Exception:
            dur = 0.0
        fmt_raw = _first_tag(raw.get("format"))
        fmt_info = build_format_info(file_uri, fmt_raw, None)
        return {
            "file": file_uri,
            "title": str(title),
            "artist": str(artist),
            "album_artist": str(album_artist),
            "album": str(album),
            "date": date_val,
            "genre": str(genre),
            "track": track_val,
            "disc": disc_val,
            "duration": dur,
            "id": int(raw["id"]) if "id" in raw and str(raw["id"]).isdigit() else None,
            "pos": int(raw["pos"]) if "pos" in raw and str(raw["pos"]).isdigit() else None,
            "format": fmt_info,
        }

    async def get_player_state(self) -> dict[str, Any]:
        now_ms = int(time.time() * 1000)
        try:
            try:
                groups = await self._cmd_list_ok(["status", "currentsong"])
                status_lines = groups[0] if len(groups) > 0 else []
                cur_lines = groups[1] if len(groups) > 1 else []
            except Exception:
                status_lines = await self._cmd("status")
                cur_lines = await self._cmd("currentsong")
            status = _parse_kv_dict(status_lines)
            cur_raw = _parse_kv_dict(cur_lines) if cur_lines else {}
        except Exception as exc:
            return {
                "source": "mpd",
                "connected": False,
                "error": str(exc),
                "state": "stop",
                "elapsed": 0.0,
                "duration": 0.0,
                "sync_at_ms": now_ms,
                "volume": 100,
                "repeat": False,
                "random": False,
                "single": False,
                "consume": False,
                "song_id": None,
                "song_pos": None,
                "playlist_length": 0,
                "updating_db": False,
                "track": None,
                "format": build_format_info("", "", None),
                "demo_mode": False,
            }

        state = status.get("state", "stop")
        elapsed = float(status.get("elapsed", 0.0) or 0.0)
        duration = float(status.get("duration", 0.0) or cur_raw.get("duration", 0.0) or 0.0)
        track = self._normalize_track(cur_raw) if cur_raw.get("file") else None
        fmt = build_format_info(
            track["file"] if track else "",
            status.get("audio", ""),
            status.get("bitrate", ""),
        )
        if track:
            track["format"] = fmt
            if not track["duration"] and duration:
                track["duration"] = duration

        vol = int(status.get("volume", 100)) if str(status.get("volume", "")).lstrip("-").isdigit() else 100
        self._db_updating = "updating_db" in status
        return {
            "source": "mpd",
            "connected": True,
            "state": state,
            "elapsed": round(elapsed, 3),
            "duration": round(duration, 3),
            "sync_at_ms": int(time.time() * 1000),
            "volume": max(0, min(100, vol)) if vol >= 0 else 100,
            "volume_available": vol >= 0,
            "repeat": status.get("repeat") == "1",
            "random": status.get("random") == "1",
            "single": status.get("single") == "1",
            "consume": status.get("consume") == "1",
            "song_id": int(status["songid"]) if status.get("songid", "").isdigit() else None,
            "song_pos": int(status["song"]) if status.get("song", "").isdigit() else None,
            "playlist_length": int(status.get("playlistlength", 0) or 0),
            "updating_db": "updating_db" in status,
            "track": track,
            "format": fmt,
            "demo_mode": False,
        }

    # --- Controls ---
    async def play(self, pos: int | None = None) -> None:
        await self._cmd("play" if pos is None else f"play {int(pos)}")

    async def play_id(self, song_id: int) -> None:
        await self._cmd(f"playid {int(song_id)}")

    async def pause(self, paused: bool | None = None) -> None:
        if paused is None:
            await self._cmd("pause")
        else:
            await self._cmd(f"pause {1 if paused else 0}")

    async def toggle(self) -> None:
        st = await self.get_player_state()
        if st["state"] == "play":
            await self.pause(True)
        elif st["state"] == "pause":
            await self.pause(False)
        else:
            await self.play()

    async def stop_playback(self) -> None:
        await self._cmd("stop")

    async def next_track(self) -> None:
        await self._cmd("next")

    async def previous_track(self) -> None:
        await self._cmd("previous")

    async def seek(self, position: float) -> None:
        await self._cmd(f"seekcur {max(0.0, float(position)):.3f}")

    async def set_volume(self, volume: int) -> None:
        await self._cmd(f"setvol {max(0, min(100, int(volume)))}")

    async def set_option(self, name: str, value: bool) -> None:
        if name not in {"repeat", "random", "single", "consume"}:
            raise ValueError(f"Unsupported option: {name}")
        await self._cmd(f"{name} {1 if value else 0}")

    async def update_db(self, path: str = "") -> str:
        cmd = f"update {mpd_escape(path)}" if path else "update"
        lines = await self._cmd(cmd)
        return lines[0] if lines else "updating"

    # --- Queue ---
    async def get_queue(self) -> list[dict[str, Any]]:
        lines = await self._cmd("playlistinfo")
        items = _parse_kv_list(lines, ("file",))
        return [self._normalize_track(item) for item in items]

    async def clear_queue(self) -> None:
        await self._cmd("clear")

    async def add_to_queue(self, uri: str) -> None:
        await self._cmd(f"add {mpd_escape(uri)}")

    async def play_album(self, artist: str, album: str, start_index: int = 0) -> None:
        tracks = await self.get_album_tracks(artist, album)
        if not tracks:
            return
        cmds = ["clear", *[f"add {mpd_escape(t['file'])}" for t in tracks]]
        cmds.append(f"play {max(0, min(start_index, len(tracks) - 1))}")
        await self._cmd_list(cmds)

    async def play_track_now(self, uri: str) -> None:
        lines = await self._cmd(f"addid {mpd_escape(uri)}")
        kv = _parse_kv_dict(lines)
        if kv.get("id", "").isdigit():
            await self._cmd(f"playid {kv['id']}")
        else:
            await self._cmd("play")

    async def move_queue_item(self, song_id: int, to_pos: int) -> None:
        await self._cmd(f"moveid {int(song_id)} {max(0, int(to_pos))}")

    async def delete_queue_item(self, song_id: int) -> None:
        await self._cmd(f"deleteid {int(song_id)}")

    # --- Library ---
    async def list_albums(
        self,
        q: str = "",
        hires: bool = False,
        genre: str = "",
        year: str = "",
        sort: str = "album",
    ) -> list[dict[str, Any]]:
        try:
            cache = await self._load_library_cache()
            source_albums = cache["albums"]
        except Exception as exc:
            log.warning("listallinfo cache failed, falling back: %s", exc)
            if self._lib_cache and self._lib_cache.get("albums"):
                source_albums = self._lib_cache["albums"]
            else:
                source_albums = await self._list_albums_fallback()

        ql = q.strip().lower()
        albums: list[dict[str, Any]] = []
        for a in source_albums:
            if ql and ql not in a["album"].lower() and ql not in a["artist"].lower():
                continue
            if hires and not a.get("is_hires"):
                continue
            if genre and genre.lower() not in str(a.get("genre") or "").lower():
                continue
            if year and year != str(a.get("year") or ""):
                continue
            albums.append({k: v for k, v in a.items() if not k.startswith("_")})

        if sort == "artist":
            albums.sort(key=lambda a: (a["artist"].lower(), a["year"], a["album"].lower()))
        elif sort == "year":
            albums.sort(key=lambda a: (a["year"] or "0000", a["album"].lower()), reverse=True)
        else:
            albums.sort(key=lambda a: (a["album"].lower(), a["artist"].lower()))
        return albums

    async def _list_albums_fallback(self) -> list[dict[str, Any]]:
        lines = await self._cmd("list album group albumartist")
        pairs: list[tuple[str, str]] = []
        cur_artist = ""
        for line in lines:
            if line.startswith("AlbumArtist: "):
                cur_artist = line.split(": ", 1)[1]
            elif line.startswith("Album: "):
                alb = line.split(": ", 1)[1]
                if alb:
                    pairs.append((cur_artist or "Ismeretlen előadó", alb))
        albums: list[dict[str, Any]] = []
        for artist, album in pairs:
            tracks = await self._get_album_tracks_direct(artist, album)
            if not tracks:
                continue
            first = tracks[0]
            albums.append(
                {
                    "artist": artist,
                    "album": album,
                    "year": first.get("date", "")[:4] if first.get("date") else "",
                    "genre": first.get("genre", ""),
                    "track_count": len(tracks),
                    "total_duration": round(sum(t["duration"] for t in tracks), 2),
                    "cover_file": first["file"],
                    "format": first["format"],
                    "is_hires": any(t["format"].get("is_hires") for t in tracks),
                }
            )
        return albums

    async def _get_album_tracks_direct(self, artist: str, album: str) -> list[dict[str, Any]]:
        if artist and artist != "Ismeretlen előadó":
            lines = await self._cmd(
                f"find album {mpd_escape(album)} albumartist {mpd_escape(artist)}"
            )
            if not lines:
                lines = await self._cmd(f"find album {mpd_escape(album)}")
        else:
            lines = await self._cmd(f"find album {mpd_escape(album)}")
        items = _parse_kv_list(lines, ("file",))
        tracks = [self._normalize_track(i) for i in items]

        def _sort_key(t: dict[str, Any]) -> tuple[int, int, str]:
            d = str(t.get("disc", "1")).split("/")[0]
            tr = str(t.get("track", "0")).split("/")[0]
            return (int(d) if d.isdigit() else 1, int(tr) if tr.isdigit() else 0, t["file"])

        tracks.sort(key=_sort_key)
        return tracks

    async def get_album_tracks(self, artist: str, album: str) -> list[dict[str, Any]]:
        try:
            cache = await self._load_library_cache()
            alow = (album or "").lower()
            if artist and artist != "Ismeretlen előadó":
                found = cache["tracks_by_album"].get((artist.lower(), alow))
                if found:
                    return list(found)
                aliased = self._artist_aliases.get(artist.lower())
                if aliased:
                    found = cache["tracks_by_album"].get((aliased.lower(), alow))
                    if found:
                        return list(found)
            found = cache["tracks_by_album_only"].get(alow)
            if found:
                return list(found)
        except Exception:
            pass
        return await self._get_album_tracks_direct(artist, album)

    async def list_artists(self) -> list[dict[str, Any]]:
        try:
            cache = await self._load_library_cache()
            return list(cache["artists"])
        except Exception as exc:
            log.warning("list_artists cache failed: %s", exc)
            if self._lib_cache and self._lib_cache.get("artists"):
                return list(self._lib_cache["artists"])
        lines = await self._cmd("list albumartist")
        all_names = sorted(
            {l.split(": ", 1)[1] for l in lines if l.startswith("AlbumArtist: ") and l.split(": ", 1)[1]},
            key=str.lower,
        )
        regular = [{"name": n} for n in all_names if not is_compilation_artist(n)]
        comp_artists = [n for n in all_names if is_compilation_artist(n)]
        if comp_artists:
            comp_albums: set[tuple[str, str]] = set()
            for ca in comp_artists:
                alb_lines = await self._cmd(f"list album albumartist {mpd_escape(ca)}")
                for al in alb_lines:
                    if al.startswith("Album: "):
                        alb_name = al.split(": ", 1)[1]
                        if alb_name:
                            comp_albums.add((ca.lower(), alb_name.lower()))
            return [
                {
                    "name": COMPILATIONS_ARTIST_KEY,
                    "is_compilation": True,
                    "album_count": len(comp_albums),
                },
                *regular,
            ]
        return regular

    async def get_artist_albums(self, artist: str) -> list[dict[str, Any]]:
        try:
            cache = await self._load_library_cache()
            if artist == COMPILATIONS_ARTIST_KEY or is_compilation_artist(artist):
                out = [
                    {k: v for k, v in a.items() if not k.startswith("_")}
                    for a in cache["albums"]
                    if a.get("_artist_bucket") == COMPILATIONS_ARTIST_KEY
                ]
            else:
                low = (artist or "").lower()
                low = self._artist_aliases.get(low, low).lower()
                out = [
                    {k: v for k, v in a.items() if not k.startswith("_")}
                    for a in cache["albums"]
                    if a.get("_artist_bucket") == low
                ]
            out.sort(key=lambda a: (a["year"] or "0000", a["album"].lower()), reverse=True)
            return out
        except Exception:
            pass
        return []

    async def list_genres(self) -> list[str]:
        try:
            cache = await self._load_library_cache()
            return list(cache["genres"])
        except Exception:
            pass
        lines = await self._cmd("list genre")
        return sorted(
            {l.split(": ", 1)[1] for l in lines if l.startswith("Genre: ") and l.split(": ", 1)[1]},
            key=str.lower,
        )

    async def list_folders(self, path: str = "") -> dict[str, Any]:
        cmd = f"lsinfo {mpd_escape(path)}" if path else "lsinfo"
        lines = await self._cmd(cmd)
        items = _parse_kv_list(lines, ("directory", "file", "playlist"))
        dirs: list[dict[str, str]] = []
        files: list[dict[str, Any]] = []
        playlists: list[str] = []
        for item in items:
            if "directory" in item:
                full = str(item["directory"])
                dirs.append({"path": full, "name": full.rsplit("/", 1)[-1]})
            elif "file" in item:
                files.append(self._normalize_track(item))
            elif "playlist" in item:
                playlists.append(str(item["playlist"]))
        return {"path": path, "directories": dirs, "files": files, "playlists": playlists}

    async def search(self, query: str) -> dict[str, Any]:
        q = query.strip()
        if not q:
            return {"albums": [], "artists": [], "tracks": []}
        lines = await self._cmd(f"search any {mpd_escape(q)}")
        raw_tracks = [self._normalize_track(i) for i in _parse_kv_list(lines, ("file",))]
        album_map: dict[tuple[str, str], dict[str, Any]] = {}
        artist_set: set[str] = set()
        for t in raw_tracks:
            artist_set.add(t["album_artist"])
            key = (t["album_artist"], t["album"])
            if key not in album_map:
                album_map[key] = {
                    "artist": t["album_artist"],
                    "album": t["album"],
                    "year": t["date"][:4] if t["date"] else "",
                    "genre": t["genre"],
                    "cover_file": t["file"],
                    "format": t["format"],
                    "is_hires": t["format"].get("is_hires", False),
                }
        ql = q.lower()
        artists = [{"name": a} for a in sorted(artist_set) if ql in a.lower()]
        return {
            "albums": list(album_map.values())[:30],
            "artists": artists[:20],
            "tracks": raw_tracks[:60],
        }

    async def list_playlists(self) -> list[dict[str, Any]]:
        lines = await self._cmd("listplaylists")
        items = _parse_kv_list(lines, ("playlist",))
        return [
            {"name": i.get("playlist", ""), "last_modified": i.get("last-modified", "")}
            for i in items
            if i.get("playlist")
        ]

    async def save_playlist(self, name: str) -> None:
        clean = name.strip()
        if not clean:
            raise ValueError("Playlist name required")
        try:
            await self._cmd(f"rm {mpd_escape(clean)}")
        except Exception:
            pass
        await self._cmd(f"save {mpd_escape(clean)}")

    async def load_playlist(self, name: str, replace: bool = True) -> None:
        if replace:
            await self._cmd("clear")
        await self._cmd(f"load {mpd_escape(name)}")
        if replace:
            await self._cmd("play 0")

    async def play_uris(self, uris: list[str], start_index: int = 0) -> None:
        valid = [u for u in uris if u]
        if not valid:
            return
        cmds = ["clear", *[f"add {mpd_escape(u)}" for u in valid]]
        cmds.append(f"play {max(0, min(int(start_index), len(valid) - 1))}")
        await self._cmd_list(cmds)

    async def play_radio(self, url: str, station: dict[str, Any] | None = None) -> None:
        clean_url = url.strip()
        if not clean_url:
            raise ValueError("Hiányzó stream URL")
        await self._cmd("clear")
        path_no_query = clean_url.split("?", 1)[0].split("#", 1)[0].lower()
        if path_no_query.endswith((".m3u", ".m3u8", ".pls")):
            try:
                await self._cmd(f"load {mpd_escape(clean_url)}")
            except Exception:
                await self._cmd(f"add {mpd_escape(clean_url)}")
        else:
            await self._cmd(f"add {mpd_escape(clean_url)}")
        await self._cmd("play 0")

    async def set_replay_gain_mode(self, mode: str) -> None:
        if mode not in ("off", "track", "album", "auto"):
            raise ValueError(f"Unsupported replay_gain_mode: {mode}")
        await self._cmd(f"replay_gain_mode {mode}")

    async def get_replay_gain_mode(self) -> str:
        lines = await self._cmd("replay_gain_status")
        kv = _parse_kv_dict(lines)
        return kv.get("replay_gain_mode", "off")

    async def list_outputs(self) -> list[dict[str, Any]]:
        lines = await self._cmd("outputs")
        outputs: list[dict[str, Any]] = []
        cur: dict[str, Any] = {}
        for line in lines:
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            key = k.strip().lower()
            val = v.strip()
            if key == "outputid":
                if cur and "id" in cur:
                    outputs.append(cur)
                cur = {"id": int(val) if val.isdigit() else 0, "name": "", "plugin": "", "enabled": False}
            elif key == "outputname":
                cur["name"] = val
            elif key == "plugin":
                cur["plugin"] = val
            elif key == "outputenabled":
                cur["enabled"] = val == "1"
        if cur and "id" in cur:
            outputs.append(cur)
        return outputs

    async def set_output_enabled(self, name_match: str, enabled: bool) -> bool:
        needle = (name_match or "").strip().lower()
        if not needle:
            return False
        try:
            outputs = await self.list_outputs()
        except Exception as exc:
            log.debug("Failed to list MPD outputs: %s", exc)
            return False
        for out in outputs:
            if needle in str(out.get("name") or "").lower():
                cmd = "enableoutput" if enabled else "disableoutput"
                await self._cmd(f"{cmd} {int(out['id'])}")
                return True
        return False

    async def get_cover_art(self, file_uri: str) -> tuple[bytes, str] | None:
        for cmd_name in ("readpicture", "albumart"):
            try:
                offset = 0
                buf = bytearray()
                mime = "image/jpeg"
                while True:
                    headers, chunk = await self._art_cmd_binary(
                        f"{cmd_name} {mpd_escape(file_uri)} {offset}"
                    )
                    if not chunk and not headers:
                        break
                    if "type" in headers and headers["type"]:
                        mime = headers["type"]
                    buf.extend(chunk)
                    total = int(headers.get("size", 0) or 0)
                    if not chunk or offset + len(chunk) >= total:
                        break
                    offset += len(chunk)
                if buf:
                    return bytes(buf), mime
            except Exception:
                continue
        return None
