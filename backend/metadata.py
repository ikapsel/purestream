from __future__ import annotations

import asyncio
from difflib import SequenceMatcher
import hashlib
import ipaddress
import logging
import re
import time
import unicodedata
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

import httpx

from .db import Database

log = logging.getLogger("purestream.metadata")

USER_AGENT = "PureStream/1.0 (https://localhost/purestream)"
CACHE_TTL_SEC = 60 * 60 * 24 * 30  # 30 days
PLAIN_LYRICS_TTL_SEC = 60 * 60 * 24 * 7  # 7 days
LYRICS_SYNC_UPGRADE_TS = 1798641600  # one-time retry for pre-fix plain-only cache rows


def _slug_key(*parts: str) -> str:
    joined = "::".join(re.sub(r"\s+", " ", p.strip().lower()) for p in parts)
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()[:20]


def _detect_cover_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    head = data[:128].lstrip().lower()
    if head.startswith((b"<svg", b"<?xml")):
        return "image/svg+xml"
    return "image/jpeg"


_MAX_COVER_BYTES = 10 * 1024 * 1024
_WIKI_SKIP_FILE_TOKENS = (
    "commons-logo",
    "wiki",
    "ambox",
    "star",
    "flag",
    "icon",
    "logo",
    "sound",
    "audio",
    "symbol",
    "question_book",
    "padlock",
    "disambig",
    "nuvola",
    "increase",
    "decrease",
    "steady",
    "edit-",
    "pencil",
    "crystal_clear",
    "gnome-",
    "mediawiki",
    "red_x",
    "green_check",
)


def _is_valid_raster_image(data: bytes) -> bool:
    if len(data) <= 500:
        return False
    if data.startswith(b"\xff\xd8\xff"):
        return True
    if data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\x89PNG"):
        return True
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False


def _is_safe_public_image_url(url: str) -> bool:
    raw = (url or "").strip()
    if not raw or len(raw) > 2048:
        return False
    try:
        parsed = urlparse(raw)
    except Exception:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        return False
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


_BRACKET_RE = re.compile(r"\s*[\(\[].*?[\)\]]\s*")
_SUFFIX_RE = re.compile(r"\s*-\s*(ep|single|remaster(ed)?|deluxe.*|anniversary.*)\s*$", re.IGNORECASE)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_TRAILING_ARTICLE_RE = re.compile(r"^(.+?)\s*,\s*(The|A|An)\s*$", re.IGNORECASE)
_VARIANT_WORDS = ("live", "tribute", "karaoke", "dub", "remix", "instrumental", "anniversary")


def _lookup_artist_name(artist: str) -> str:
    """Convert sort-style names like 'Cure, The' -> 'The Cure' for external lookups."""
    s = (artist or "").strip()
    m = _TRAILING_ARTICLE_RE.match(s)
    if m:
        return f"{m.group(2).capitalize()} {m.group(1).strip()}"
    return s


_LEADING_ARTICLE_RE = re.compile(r"^(The|A|An)\s+(.+)$", re.IGNORECASE)
_POSSESSIVE_SUFFIX_RE = re.compile(r"['’]s\b")
_GENERIC_ALBUM_TITLES = frozenset(
    {
        "greatest hits",
        "best of",
        "the best of",
        "live",
        "gold",
        "essential",
        "the essential",
        "anthology",
        "collection",
        "the collection",
        "hits",
        "unplugged",
        "ballads",
        "singles",
        "the singles",
        "ultimate",
        "very best",
        "the very best",
    }
)


def artist_pair_key(a: str, b: str) -> str:
    x = (a or "").strip().lower()
    y = (b or "").strip().lower()
    return f"{x}||{y}" if x <= y else f"{y}||{x}"


def _artist_skeleton(name: str) -> str:
    val = _lookup_artist_name(name)
    val = unicodedata.normalize("NFKD", val.strip().lower())
    val = "".join(ch for ch in val if not unicodedata.combining(ch))
    if val.startswith("the ") and len(val) > 4:
        val = val[4:]
    val = val.replace("&", " and ").replace("+", " and ")
    val = _POSSESSIVE_SUFFIX_RE.sub("", val)
    return _NON_ALNUM_RE.sub("", val)


def find_similar_artist_pairs(artist_names: list[str]) -> list[tuple[str, str]]:
    unique_by_low: dict[str, str] = {}
    for raw in artist_names:
        name = (raw or "").strip()
        if not name or name == "Ismeretlen előadó" or name == "__compilations__":
            continue
        unique_by_low.setdefault(name.lower(), name)

    names = sorted(unique_by_low.values(), key=str.lower)
    skels = [_artist_skeleton(n) for n in names]
    pairs: list[tuple[str, str]] = []
    for i in range(len(names)):
        si = skels[i]
        if len(si) < 2:
            continue
        for j in range(i + 1, len(names)):
            sj = skels[j]
            if len(sj) < 2:
                continue
            if si == sj:
                pairs.append((names[i], names[j]))
            elif (
                len(si) >= 5
                and len(sj) >= 5
                and abs(len(si) - len(sj)) <= 4
                and SequenceMatcher(None, si, sj).ratio() >= 0.88
            ):
                pairs.append((names[i], names[j]))
    return pairs


def choose_canonical_artist_name(
    artist_a: str,
    artist_b: str,
    count_a: int = 0,
    count_b: int = 0,
    api_canonical: str = "",
) -> str:
    a = (artist_a or "").strip()
    b = (artist_b or "").strip()
    if not a:
        return b
    if not b or a.lower() == b.lower():
        return a

    # 1. Preserve user's trailing-article sort style ('Claypool Lennon Delirium, The')
    ma_trail = _TRAILING_ARTICLE_RE.match(a)
    mb_trail = _TRAILING_ARTICLE_RE.match(b)
    ma_lead = _LEADING_ARTICLE_RE.match(a)
    mb_lead = _LEADING_ARTICLE_RE.match(b)
    if ma_trail and mb_lead and not mb_trail:
        if _artist_skeleton(a) == _artist_skeleton(b):
            return a
    if mb_trail and ma_lead and not ma_trail:
        if _artist_skeleton(a) == _artist_skeleton(b):
            return b

    # 2. Prefer exact API canonical spelling when it matches one of the variants
    api_low = (api_canonical or "").strip().lower()
    if api_low:
        if a.lower() == api_low and b.lower() != api_low:
            return a
        if b.lower() == api_low and a.lower() != api_low:
            return b

    # 3. Prefer diacritics over stripped ASCII ('Magnus Östrom', 'Béla Fleck...')
    a_has_nonascii = any(ord(c) > 127 for c in a)
    b_has_nonascii = any(ord(c) > 127 for c in b)
    if a_has_nonascii and not b_has_nonascii:
        return a
    if b_has_nonascii and not a_has_nonascii:
        return b

    # 4. Prefer non-possessive form ("Terence Trent D'Arby" over "...D'Arby's")
    a_poss = bool(re.search(r"['’]s$", a))
    b_poss = bool(re.search(r"['’]s$", b))
    if a_poss != b_poss:
        return b if a_poss else a

    # 5. Higher track count, then shorter string, then lexicographical
    if count_a != count_b:
        return a if count_a > count_b else b
    if len(a) != len(b):
        return a if len(a) < len(b) else b
    return a if a.lower() <= b.lower() else b


def build_artist_alias_map(
    merges: list[dict[str, Any]], track_counts: dict[str, int] | None = None
) -> dict[str, str]:
    counts_low: dict[str, int] = {}
    for k, v in (track_counts or {}).items():
        counts_low[k.strip().lower()] = counts_low.get(k.strip().lower(), 0) + int(v or 0)

    parent: dict[str, str] = {}
    display: dict[str, str] = {}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: str, y: str) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx

    pair_canonical: dict[frozenset[str], str] = {}
    for row in merges:
        if not row.get("same_artist"):
            continue
        a = str(row.get("artist_a") or "").strip()
        b = str(row.get("artist_b") or "").strip()
        if not a or not b:
            continue
        al, bl = a.lower(), b.lower()
        if al not in parent:
            parent[al] = al
            display[al] = a
        if bl not in parent:
            parent[bl] = bl
            display[bl] = b
        union(al, bl)
        can = str(row.get("canonical_name") or "").strip()
        if can:
            pair_canonical[frozenset((al, bl))] = can

    components: dict[str, list[str]] = {}
    for node in parent:
        components.setdefault(find(node), []).append(node)

    aliases: dict[str, str] = {}
    for members in components.values():
        if len(members) < 2:
            continue
        members.sort()
        member_displays = [display[m] for m in members]
        chosen = ""
        if len(members) == 2:
            stored = pair_canonical.get(frozenset(members), "")
            if stored and stored.lower() in members:
                chosen = next(d for d in member_displays if d.lower() == stored.lower())
        if not chosen:
            chosen = member_displays[0]
            best_count = counts_low.get(chosen.lower(), 0)
            for cand in member_displays[1:]:
                cand_count = counts_low.get(cand.lower(), 0)
                new_chosen = choose_canonical_artist_name(
                    chosen, cand, best_count, cand_count
                )
                if new_chosen == cand:
                    best_count = cand_count
                chosen = new_chosen
        for m in members:
            aliases[m] = chosen
    return aliases


def _normalize_match_text(s: str) -> str:
    val = _lookup_artist_name(s)
    val = unicodedata.normalize("NFKD", val.strip().lower())
    val = "".join(ch for ch in val if not unicodedata.combining(ch))
    val = _BRACKET_RE.sub(" ", val)
    val = _SUFFIX_RE.sub("", val)
    val = _NON_ALNUM_RE.sub(" ", val).strip()
    if val.startswith("the ") and len(val) > 4:
        val = val[4:]
    return re.sub(r"\s+", " ", val).strip()


def _text_matches(expected: str, actual: str) -> bool:
    exp = _normalize_match_text(expected)
    act = _normalize_match_text(actual)
    if not exp or not act:
        return False
    if exp == act:
        return True
    if len(exp) >= 4 and len(act) >= 4 and (exp in act or act in exp):
        return True
    exp_words = set(exp.split())
    act_words = set(act.split())
    if not exp_words or not act_words:
        return False
    overlap = len(exp_words & act_words)
    return (overlap / len(exp_words)) >= 0.65 and (overlap / len(act_words)) >= 0.5


def _variant_penalty(expected_album: str, candidate_title: str) -> int:
    exp_low = (expected_album or "").lower()
    cand_low = (candidate_title or "").lower()
    for w in _VARIANT_WORDS:
        if w in cand_low and w not in exp_low:
            return -2
    return 0


def _pick_best_rg(rg_list: list[dict[str, Any]], album: str) -> dict[str, Any] | None:
    best = None
    best_score = -10
    exp_norm = _normalize_match_text(album)
    for rg in rg_list:
        title = str(rg.get("title", ""))
        if not _text_matches(album, title):
            continue
        score = 4 if _normalize_match_text(title) == exp_norm else 2
        if str(rg.get("primary-type", "")).lower() == "album":
            score += 2
        score += _variant_penalty(album, title)
        if score > best_score:
            best_score = score
            best = rg
    return best


def _placeholder_svg(artist: str, album: str) -> bytes:
    initials = "".join(w[0] for w in (album or artist or "PS").split()[:2]).upper()[:2] or "PS"
    h = int(hashlib.md5(f"{artist}:{album}".encode("utf-8")).hexdigest()[:6], 16)
    hue1 = h % 360
    hue2 = (hue1 + 42) % 360
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <defs>
    <linearGradient id="g" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="hsl({hue1}, 38%, 22%)"/>
      <stop offset="100%" stop-color="hsl({hue2}, 44%, 12%)"/>
    </linearGradient>
    <radialGradient id="glow" cx="30%" cy="25%" r="70%">
      <stop offset="0%" stop-color="hsl({hue1}, 65%, 58%)" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="hsl({hue2}, 40%, 10%)" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="512" height="512" fill="url(#g)"/>
  <rect width="512" height="512" fill="url(#glow)"/>
  <circle cx="256" cy="256" r="168" fill="none" stroke="rgba(255,255,255,0.12)" stroke-width="2"/>
  <circle cx="256" cy="256" r="56" fill="rgba(255,255,255,0.06)" stroke="rgba(255,255,255,0.18)" stroke-width="2"/>
  <text x="256" y="278" text-anchor="middle" font-family="system-ui,-apple-system,sans-serif" font-size="88" font-weight="600" letter-spacing="4" fill="rgba(255,255,255,0.88)">{initials}</text>
</svg>"""
    return svg.encode("utf-8")


def _artist_placeholder_svg(artist: str) -> bytes:
    parts = (artist or "PS").split()
    initials = (
        "".join(w[0] for w in parts[:2]).upper()[:2]
        if len(parts) > 1
        else (parts[0][:2].upper() if parts else "PS")
    )
    h = int(hashlib.md5(f"artist:{artist}".encode("utf-8")).hexdigest()[:6], 16)
    hue1 = h % 360
    hue2 = (hue1 + 38) % 360
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
  <defs>
    <linearGradient id="ag" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="hsl({hue1}, 36%, 26%)"/>
      <stop offset="100%" stop-color="hsl({hue2}, 42%, 14%)"/>
    </linearGradient>
  </defs>
  <rect width="256" height="256" rx="128" fill="url(#ag)"/>
  <text x="128" y="148" text-anchor="middle" font-family="system-ui,-apple-system,sans-serif" font-size="84" font-weight="650" letter-spacing="2" fill="rgba(255,255,255,0.9)">{initials}</text>
</svg>"""
    return svg.encode("utf-8")


_WIKI_REF_BLOCK_RE = re.compile(r"<ref[^>]*>.*?</ref>", re.IGNORECASE | re.DOTALL)
_WIKI_REF_SELF_RE = re.compile(r"<ref[^/>]*/>", re.IGNORECASE)
_WIKI_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_WIKI_LINK_RE = re.compile(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]")
_WIKI_CITATION_BRACKETS_RE = re.compile(r"\[\d+\]")
_WIKI_START_DATE_RE = re.compile(
    r"\{\{\s*start date\s*\|\s*(\d{4})(?:\s*\|\s*(\d{1,2}))?(?:\s*\|\s*(\d{1,2}))?[^}]*\}\}",
    re.IGNORECASE,
)
_WIKI_DASH_TMPL_RE = re.compile(r"\{\{\s*(?:snd|ndash|spaced ndash|mdash|en dash)\s*\}\}", re.IGNORECASE)
_WIKI_LIST_TMPL_RE = re.compile(
    r"\{\{\s*(?:hlist|flatlist|plainlist|unbulleted list|ubl)\s*\|([^{}]*)\}\}",
    re.IGNORECASE | re.DOTALL,
)
_WIKI_DROP_TMPL_RE = re.compile(r"\{\{\s*(?:efn|sfn|cite|cn|citation needed|note|small|nobold)[^}]*\}\}", re.IGNORECASE | re.DOTALL)
_WIKI_SIMPLE_TMPL_RE = re.compile(r"\{\{([^{}]*)\}\}")


def _clean_wiki_value(raw: str) -> str:
    if not raw:
        return ""
    s = _WIKI_COMMENT_RE.sub("", raw)
    s = _WIKI_REF_BLOCK_RE.sub("", s)
    s = _WIKI_REF_SELF_RE.sub("", s)
    s = _WIKI_START_DATE_RE.sub(
        lambda m: "-".join(
            [m.group(1)] + ([m.group(2).zfill(2)] if m.group(2) else []) + ([m.group(3).zfill(2)] if m.group(3) else [])
        ),
        s,
    )
    s = _WIKI_DASH_TMPL_RE.sub(" – ", s)
    for _ in range(3):
        prev = s
        s = _WIKI_DROP_TMPL_RE.sub("", s)
        s = _WIKI_LIST_TMPL_RE.sub(
            lambda m: ", ".join(p.strip().lstrip("*").strip() for p in m.group(1).split("|") if p.strip() and "=" not in p.split()[0]),
            s,
        )
        if s == prev:
            break
    s = _WIKI_LINK_RE.sub(r"\1", s)
    s = re.sub(r"<br\s*/?>", ", ", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", "", s)
    s = _WIKI_SIMPLE_TMPL_RE.sub("", s)
    s = s.replace("'''", "").replace("''", "")
    s = _WIKI_CITATION_BRACKETS_RE.sub("", s)
    s = re.sub(r"\s*,\s*,+", ", ", s)
    s = re.sub(r"\s+", " ", s).strip(" ,;*")
    return s


def _split_wiki_list(raw: str) -> list[str]:
    if not raw:
        return []
    text = _WIKI_COMMENT_RE.sub("", raw)
    text = _WIKI_REF_BLOCK_RE.sub("", text)
    text = _WIKI_REF_SELF_RE.sub("", text)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    # Resolve [[Target|Label]] BEFORE splitting on '|' so piped links stay intact
    text = _WIKI_LINK_RE.sub(r"\1", text)
    text = re.sub(r"\{\{\s*(?:hlist|flatlist|plainlist|unbulleted list|ubl)\s*\|", "", text, flags=re.IGNORECASE)
    text = text.replace("}}", "")
    parts = re.split(r"[\n|,*]+", text)
    out: list[str] = []
    seen: set[str] = set()
    for p in parts:
        cleaned = _clean_wiki_value(p)
        if not cleaned or len(cleaned) < 2 or cleaned.lower() in ("and", "with", "none", "n/a"):
            continue
        if "=" in cleaned or cleaned.startswith("http"):
            continue
        if cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            out.append(cleaned)
    return out


def _parse_song_infobox(wikitext: str) -> dict[str, Any]:
    out: dict[str, Any] = {
        "recording_date": "",
        "studio": "",
        "writers": [],
        "genres": [],
    }
    if not wikitext:
        return out

    # Collect | field = value blocks (handling multiline bulleted lists)
    fields: dict[str, str] = {}
    current_key = ""
    current_lines: list[str] = []
    in_infobox = False
    for line in wikitext.splitlines():
        stripped = line.strip()
        if not in_infobox:
            if re.match(r"\{\{\s*infobox\b", stripped, re.IGNORECASE):
                in_infobox = True
            continue
        if stripped == "}}" and not current_key.startswith("{"):
            if current_key:
                fields[current_key] = "\n".join(current_lines).strip()
            break
        m = re.match(r"^\|\s*([a-zA-Z0-9_\- ]+?)\s*=\s*(.*)$", line)
        if m:
            if current_key:
                fields[current_key] = "\n".join(current_lines).strip()
            current_key = m.group(1).strip().lower()
            current_lines = [m.group(2)]
        elif current_key:
            current_lines.append(line)
    if current_key and current_key not in fields:
        fields[current_key] = "\n".join(current_lines).strip()

    rec = _clean_wiki_value(fields.get("recorded", ""))
    if rec:
        # Clean stray double spaces around dashes
        rec = re.sub(r"\s*–\s*", " – ", rec)
        out["recording_date"] = rec[:80]

    studio_raw = fields.get("studio") or fields.get("venue") or ""
    studio = _clean_wiki_value(studio_raw)
    if studio:
        out["studio"] = studio[:90]

    writers: list[str] = []
    for key in ("writer", "composer", "lyricist"):
        if fields.get(key):
            writers.extend(_split_wiki_list(fields[key]))
    # Deduplicate writers preserving order
    dedup_w: list[str] = []
    seen_w: set[str] = set()
    for w in writers:
        wl = w.lower()
        if wl not in seen_w:
            seen_w.add(wl)
            dedup_w.append(w)
    out["writers"] = dedup_w[:6]

    genre_raw = fields.get("genre", "")
    if genre_raw:
        out["genres"] = [g.title() if g.islower() else g for g in _split_wiki_list(genre_raw)[:5]]

    return out


def _split_wiki_sections(extract: str) -> tuple[str, list[tuple[str, str]]]:
    parts = re.split(r"\n==+\s*(.+?)\s*==+\n", extract or "")
    lead = parts[0].strip() if parts else ""
    sections: list[tuple[str, str]] = []
    for i in range(1, len(parts), 2):
        heading = parts[i].strip()
        body = parts[i + 1].strip() if i + 1 < len(parts) else ""
        sections.append((heading, body))
    return lead, sections


def _trim_paragraph_at_sentence(text: str, max_chars: int) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= max_chars:
        return clean
    chunk = clean[:max_chars]
    # Cut cleanly at last sentence boundary if sufficiently far in
    m_ends = list(re.finditer(r"[.!?](?:\s|$)", chunk))
    for m in reversed(m_ends):
        if m.start() >= max(120, int(max_chars * 0.45)):
            return chunk[: m.end()].strip()
    last_space = chunk.rfind(" ")
    if last_space > 80:
        return chunk[:last_space].rstrip(" ,;:") + "…"
    return chunk.rstrip() + "…"


_SUMMARY_SECTION_KEYWORDS = (
    "composition",
    "music",
    "musical style",
    "structure",
    "writing",
    "background",
    "lyrics",
    "theme",
    "meaning",
    "recording",
    "production",
    "zenei",
    "felvétel",
    "háttér",
    "keletkezés",
    "komposition",
    "aufnahme",
    "entstehung",
    "composición",
    "grabación",
    "композиция",
    "запись",
    "kompozycja",
    "nagranie",
)


def _clean_paragraphs(block: str) -> list[str]:
    paras: list[str] = []
    for line in block.splitlines():
        p = _WIKI_CITATION_BRACKETS_RE.sub("", line).strip()
        p = re.sub(r"\s+", " ", p)
        if len(p) >= 45 and not p.startswith(("=", "*", "|")):
            paras.append(p)
    return paras


def _build_track_summary(extract: str, max_paragraphs: int = 3, max_chars: int = 1150) -> str:
    lead, sections = _split_wiki_sections(extract)
    lead_paras = _clean_paragraphs(lead)

    selected: list[str] = []
    if lead_paras:
        selected.append(lead_paras[0])

    # Pull up to 2 concise paragraphs from narrative sections about composition/meaning/recording
    used_sections = 0
    for heading, body in sections:
        hl = heading.lower()
        if any(kw in hl for kw in _SUMMARY_SECTION_KEYWORDS):
            sec_paras = _clean_paragraphs(body)
            if sec_paras:
                selected.append(sec_paras[0])
                used_sections += 1
                if len(selected) >= max_paragraphs or used_sections >= 2:
                    break

    # If still only 1 paragraph and lead has a second good paragraph, use it
    if len(selected) < 2 and len(lead_paras) >= 2:
        selected.append(lead_paras[1])
    if len(selected) < 3 and len(lead_paras) >= 3 and used_sections == 0:
        selected.append(lead_paras[2])

    if not selected:
        return ""

    # Trim each paragraph cleanly and enforce total character budget
    out: list[str] = []
    budget = max_chars
    per_para_cap = 440 if len(selected) >= 3 else 520
    for idx, p in enumerate(selected[:max_paragraphs]):
        remaining_slots = max(1, len(selected[:max_paragraphs]) - idx)
        cap = min(per_para_cap, max(180, budget if remaining_slots == 1 else int(budget * 0.58)))
        trimmed = _trim_paragraph_at_sentence(p, cap)
        if trimmed:
            out.append(trimmed)
            budget -= len(trimmed)
        if budget < 140:
            break

    return "\n\n".join(out)


_KEY_EN_RE = re.compile(
    r"\b(?:key of|written in|composed in|set in|recorded in|in the key of)\s+"
    r"([A-G](?:[#♯b♭]|-sharp|-flat)?\s+(?:major|minor|dorian|mixolydian|phrygian|lydian|aeolian|locrian))",
    re.IGNORECASE,
)
_KEY_MODAL_RE = re.compile(
    r"\b(?:bars of|in the)\s+([A-G](?:[#♯b♭])?\s+(?:Dorian|Mixolydian|Phrygian|Lydian|Aeolian|minor|major))\b",
    re.IGNORECASE,
)
_KEY_HU_RE = re.compile(
    r"\b([a-hA-H](?:isz|esz)?-(?:dúr|moll))\b",
)
_CHORD_SEQ_TOKEN = r"[A-G](?:[#♯b♭])?(?:maj|min|m|dim|aug|sus|add)?\d?(?:/[A-G][#♯b♭]?)?"
_CHORD_PROG_RE = re.compile(
    r"(?:chord progression(?:\s+of|\s+is|\s+consists of|\s+follows)?[:\s]+)"
    rf"({_CHORD_SEQ_TOKEN}(?:\s*[–—\-→/,]\s*{_CHORD_SEQ_TOKEN}){{2,7}})",
    re.IGNORECASE,
)
_CHORD_FALLBACK_RE = re.compile(
    rf"\b({_CHORD_SEQ_TOKEN}(?:\s*[–—→]\s*{_CHORD_SEQ_TOKEN}){{2,6}})\b"
)
_BPM_RE = re.compile(r"\b(\d{2,3}(?:\s*[–\-]\s*\d{2,3})?)\s*(?:beats per minute|BPM)\b", re.IGNORECASE)
_STUDIO_PROSE_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9&'.\-]+(?:\s+[A-Z][A-Za-z0-9&'.\-]+){0,3}\s+(?:Studios?|Recording Studios?|Sound Studios?|Abbey Road))\b"
)
_DATE_PROSE_RE = re.compile(
    r"\brecorded\s+(?:on\s+|in\s+|between\s+|during\s+)"
    r"((?:\d{1,2}\s+)?(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}"
    r"(?:\s*[–\-]\s*(?:(?:\d{1,2}\s+)?(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+)?\d{4})?)",
    re.IGNORECASE,
)


def _normalize_musical_key(val: str) -> str:
    s = re.sub(r"\s+", " ", val.strip())
    s = s.replace("-sharp", "♯").replace("-flat", "♭")
    parts = s.split(" ")
    if len(parts) == 2:
        note = parts[0]
        if len(note) >= 1:
            note = note[0].upper() + note[1:]
        mode = parts[1].capitalize() if parts[1].lower() in ("dorian", "mixolydian", "phrygian", "lydian", "aeolian", "locrian") else parts[1].lower()
        return f"{note} {mode}"
    return s


def _extract_musical_facts(extract: str) -> dict[str, str]:
    out = {"musical_key": "", "chords": "", "bpm": "", "recording_date": "", "studio": ""}
    if not extract:
        return out

    lead, sections = _split_wiki_sections(extract)
    priority_chunks: list[str] = [lead]
    for heading, body in sections:
        hl = heading.lower()
        if any(kw in hl for kw in _SUMMARY_SECTION_KEYWORDS):
            priority_chunks.append(body)
    search_text = "\n\n".join(priority_chunks)[:10000]
    if len(search_text) < 500:
        search_text = extract[:10000]

    mk = _KEY_EN_RE.search(search_text) or _KEY_MODAL_RE.search(search_text)
    if mk:
        out["musical_key"] = _normalize_musical_key(mk.group(1))
    else:
        mh = _KEY_HU_RE.search(search_text)
        if mh:
            out["musical_key"] = mh.group(1)

    mc = _CHORD_PROG_RE.search(search_text) or _CHORD_FALLBACK_RE.search(search_text)
    if mc:
        chords = re.sub(r"\s*[–—\-→]\s*", "–", mc.group(1).strip())
        chords = re.sub(r"\s*,\s*", "–", chords)
        if "–" in chords or "/" in chords:
            out["chords"] = chords[:64]

    mb = _BPM_RE.search(search_text)
    if mb:
        bpm_num = re.sub(r"\s+", "", mb.group(1))
        out["bpm"] = f"{bpm_num} BPM"

    ms = _STUDIO_PROSE_RE.search(search_text)
    if ms:
        out["studio"] = ms.group(1).strip()[:80]

    md = _DATE_PROSE_RE.search(search_text)
    if md:
        out["recording_date"] = re.sub(r"\s+", " ", md.group(1).strip())[:60]

    return out


_PERSONNEL_HEADINGS = (
    "personnel",
    "credits and personnel",
    "credits",
    "musicians",
    "közreműködők",
    "zenészek",
    "besetzung",
    "créditos",
    "участники записи",
    "twórcy",
)
_PERSONNEL_SKIP_PREFIXES = (
    "credits adapted",
    "adapted from",
    "personnel adapted",
    "additional personnel",
    "additional musicians",
    "with:",
    "production",
    "musicians:",
    "note:",
)


def _extract_wiki_personnel(extract: str) -> list[dict[str, str]]:
    _lead, sections = _split_wiki_sections(extract)
    target_body = ""
    # CRITICAL: take ONLY the FIRST matching Personnel/Credits section (avoids later Redux/cover sections)
    for heading, body in sections:
        hl = heading.strip().lower()
        if any(hl == kw or hl.startswith(kw + " ") for kw in _PERSONNEL_HEADINGS):
            target_body = body
            break
    if not target_body:
        return []

    musicians: list[dict[str, str]] = []
    seen: set[str] = set()
    for raw_line in target_body.splitlines():
        line = _WIKI_CITATION_BRACKETS_RE.sub("", raw_line).strip()
        line = re.sub(r"^[\*\-•]\s*", "", line).strip()
        if not line or len(line) > 160:
            continue
        low = line.lower()
        if any(low.startswith(pref) for pref in _PERSONNEL_SKIP_PREFIXES):
            continue
        m = re.match(r"^([^–—:\-]{2,70}?)\s+(?:–|—|-)\s+(.+)$", line)
        if not m:
            continue
        name = m.group(1).strip(" ,;*")
        role = m.group(2).strip(" ,;.")
        if not name or not role or len(name.split()) > 8:
            continue
        if role.lower().startswith("http"):
            continue
        key = name.lower()
        if key not in seen:
            seen.add(key)
            clean_role = role
            if len(clean_role) > 96:
                cut = clean_role[:96]
                last_comma = cut.rfind(",")
                last_space = cut.rfind(" ")
                clean_role = (cut[:last_comma] if last_comma > 40 else (cut[:last_space] if last_space > 40 else cut)).rstrip(" ,;(") + "…"
            musicians.append({"name": name, "role": clean_role})
        if len(musicians) >= 12:
            break
    return musicians


class MetadataService:
    """Fetches & caches album info, artist bios, covers, and synced lyrics."""

    def __init__(self, db: Database, data_dir: Path) -> None:
        self.db = db
        self.covers_dir = data_dir / "covers"
        self.covers_dir.mkdir(parents=True, exist_ok=True)
        self.artists_dir = data_dir / "artists"
        self.artists_dir.mkdir(parents=True, exist_ok=True)
        self._mb_lock = asyncio.Lock()
        self._mb_last_call = 0.0
        self._artist_locks: dict[str, asyncio.Lock] = {}
        self._album_locks: dict[str, asyncio.Lock] = {}
        self._track_locks: dict[str, asyncio.Lock] = {}
        self._bg_img_sem = asyncio.Semaphore(2)
        self._bg_cover_inflight: set[str] = set()
        self._bg_artist_inflight: set[str] = set()
        self._cover_miss_at: dict[str, float] = {}
        self._artist_miss_at: dict[str, float] = {}
        self._local_cover_miss_at: dict[str, float] = {}
        self._bg_tasks: set[asyncio.Task[Any]] = set()
        self._http = httpx.AsyncClient(
            timeout=httpx.Timeout(12.0, connect=5.0),
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        )
        self._cover_task: asyncio.Task[None] | None = None
        self._cover_job: dict[str, Any] = self._empty_cover_job()

    @staticmethod
    def _empty_cover_job() -> dict[str, Any]:
        return {
            "running": False,
            "cancelled": False,
            "total": 0,
            "with_cover": 0,
            "missing_total": 0,
            "processed": 0,
            "downloaded": 0,
            "local_found": 0,
            "not_found": 0,
            "current_artist": "",
            "current_album": "",
            "started_at": 0,
            "finished_at": 0,
            "results": [],
        }

    def has_cached_cover(self, artist: str, album: str) -> bool:
        album_key = _slug_key("album", artist, album)
        target = self.covers_dir / f"{album_key}.jpg"
        return target.exists() and target.stat().st_size > 500

    def get_cover_job_status(self) -> dict[str, Any]:
        return {
            **self._cover_job,
            "results": list(self._cover_job["results"]),
        }

    async def close(self) -> None:
        if self._cover_task and not self._cover_task.done():
            self._cover_job["cancelled"] = True
            self._cover_task.cancel()
            try:
                await self._cover_task
            except (asyncio.CancelledError, Exception):
                pass
        for t in list(self._bg_tasks):
            t.cancel()
        if self._bg_tasks:
            await asyncio.gather(*self._bg_tasks, return_exceptions=True)
            self._bg_tasks.clear()
        await self._http.aclose()

    def _track_bg_task(self, coro: Awaitable[Any], name: str) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        task = loop.create_task(coro, name=name)  # type: ignore[arg-type]
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)

    def _schedule_bg_cover_fetch(self, album_key: str, artist: str, album: str) -> None:
        if not artist or not album or artist == "Ismeretlen előadó":
            return
        if album_key in self._bg_cover_inflight:
            return
        last_miss = self._cover_miss_at.get(album_key, 0.0)
        if last_miss and (time.monotonic() - last_miss) < 600.0:
            return
        self._bg_cover_inflight.add(album_key)

        async def _worker() -> None:
            try:
                async with self._bg_img_sem:
                    lock = self._album_locks.setdefault(album_key, asyncio.Lock())
                    async with lock:
                        cached_file = self.covers_dir / f"{album_key}.jpg"
                        if cached_file.exists() and cached_file.stat().st_size > 500:
                            return
                        fname = await self._fetch_deezer_cover(album_key, artist, album)
                        if not fname:
                            fname = await self._fetch_itunes_cover(album_key, artist, album)
                        if fname:
                            await self._update_db_cover_path(artist, album, album_key, fname)
                            self._cover_miss_at.pop(album_key, None)
                        else:
                            self._cover_miss_at[album_key] = time.monotonic()
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                log.debug("Background cover fetch failed (%s - %s): %s", artist, album, exc)
                self._cover_miss_at[album_key] = time.monotonic()
            finally:
                self._bg_cover_inflight.discard(album_key)

        self._track_bg_task(_worker(), f"bg-cover-{album_key[:8]}")

    def _schedule_bg_artist_fetch(self, artist_key: str, artist: str) -> None:
        if not artist or artist == "Ismeretlen előadó":
            return
        if artist_key in self._bg_artist_inflight:
            return
        last_miss = self._artist_miss_at.get(artist_key, 0.0)
        if last_miss and (time.monotonic() - last_miss) < 600.0:
            return
        self._bg_artist_inflight.add(artist_key)

        async def _worker() -> None:
            try:
                async with self._bg_img_sem:
                    lock = self._artist_locks.setdefault(artist_key, asyncio.Lock())
                    async with lock:
                        cached_file = self.artists_dir / f"{artist_key}.jpg"
                        if cached_file.exists() and cached_file.stat().st_size > 500:
                            return
                        fname = await self._fetch_deezer_artist_image(artist_key, artist)
                        if not fname:
                            fname = await self._fetch_wikipedia_artist_image(artist_key, artist)
                        if fname:
                            self._artist_miss_at.pop(artist_key, None)
                        else:
                            self._artist_miss_at[artist_key] = time.monotonic()
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                log.debug("Background artist image fetch failed (%s): %s", artist, exc)
                self._artist_miss_at[artist_key] = time.monotonic()
            finally:
                self._bg_artist_inflight.discard(artist_key)

        self._track_bg_task(_worker(), f"bg-artist-{artist_key[:8]}")

    async def _mb_get(self, url: str, params: dict[str, Any]) -> dict[str, Any] | None:
        """Rate-limited MusicBrainz GET (>=1.05s between requests) with 1 retry."""
        for attempt in range(2):
            async with self._mb_lock:
                wait = 1.05 - (time.monotonic() - self._mb_last_call)
                if wait > 0:
                    await asyncio.sleep(wait)
                self._mb_last_call = time.monotonic()
                try:
                    resp = await self._http.get(url, params=params)
                    if resp.status_code == 200:
                        return resp.json()
                    log.debug("MusicBrainz %s -> %d (attempt %d)", url, resp.status_code, attempt + 1)
                    if resp.status_code not in (429, 503):
                        return None
                except Exception as exc:
                    log.debug("MusicBrainz error (attempt %d): %s", attempt + 1, exc)
            if attempt == 0:
                await asyncio.sleep(1.2)
        return None

    async def _wikipedia_summary(
        self,
        query: str,
        must_match_title: str = "",
        reject_title: str = "",
        prefer_album: bool = False,
    ) -> tuple[str, str]:
        """Try Hungarian Wikipedia first, then English Wikipedia, with strict title matching."""
        if not query.strip():
            return "", ""
        must_norm = _normalize_match_text(must_match_title) if must_match_title else ""
        reject_norm = _normalize_match_text(reject_title) if reject_title else ""
        same_artist_album = bool(must_norm and reject_norm and must_norm == reject_norm)

        for lang in ("hu", "en"):
            try:
                search_resp = await self._http.get(
                    f"https://{lang}.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": query,
                        "srlimit": 6,
                        "format": "json",
                    },
                )
                if search_resp.status_code != 200:
                    continue
                hits = search_resp.json().get("query", {}).get("search", [])
                if not hits:
                    continue

                scored: list[tuple[int, str]] = []
                for h in hits:
                    title = str(h.get("title", "")).strip()
                    if not title:
                        continue
                    t_norm = _normalize_match_text(title)
                    t_low = title.lower()
                    if must_match_title:
                        if prefer_album:
                            if not _text_matches(must_match_title, title):
                                continue
                        else:
                            if t_norm != must_norm:
                                continue
                    # Never accept the artist's own article when looking up a non-self-titled album
                    if reject_norm and not same_artist_album and t_norm == reject_norm:
                        continue

                    score = 5 if (must_norm and t_norm == must_norm) else 2
                    if prefer_album:
                        if "(album)" in t_low or "(nagylemez)" in t_low:
                            score += 4
                        if any(bad in t_low for bad in ("(song)", "(dal)", "discography", "diszkográfia", "tour", "turné")):
                            score -= 5
                    else:
                        if any(good in t_low for good in ("(band)", "(együttes)", "(musician)", "(zenész)", "(singer)", "(énekes)")):
                            score += 2
                        if any(bad in t_low for bad in ("discography", "diszkográfia", "(album)", "(song)")):
                            score -= 4
                    scored.append((score, title))

                scored.sort(key=lambda x: x[0], reverse=True)
                for _score, title in scored[:3]:
                    sum_resp = await self._http.get(
                        f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quote(title.replace(' ', '_'))}"
                    )
                    if sum_resp.status_code != 200:
                        continue
                    data = sum_resp.json()
                    if data.get("type") == "disambiguation":
                        continue
                    extract = (data.get("extract") or "").strip()
                    if extract and len(extract) > 40:
                        return extract, f"Wikipedia ({lang.upper()})"
            except Exception as exc:
                log.debug("Wikipedia (%s) lookup failed for %s: %s", lang, query, exc)
        return "", ""

    async def get_album_metadata(
        self, artist: str, album: str, force_refresh: bool = False
    ) -> dict[str, Any]:
        album_key = _slug_key("album", artist, album)
        if not force_refresh:
            cached = await self.db.get_album_metadata(album_key)
            if cached and cached.get("manual"):
                return cached
            if cached and (time.time() - cached["fetched_at"] < CACHE_TTL_SEC):
                if cached.get("bio") or cached.get("mbid"):
                    return cached

        result: dict[str, Any] = {
            "album_key": album_key,
            "artist": artist,
            "album": album,
            "mbid": "",
            "year": "",
            "genres": [],
            "label": "",
            "bio": "",
            "bio_source": "",
            "credits": [],
            "cover_path": "",
        }

        if not artist or not album or artist == "Ismeretlen előadó":
            return result

        # 1. MusicBrainz release-group search
        lookup_artist = _lookup_artist_name(artist)
        query = f'releasegroup:"{album}" AND artist:"{lookup_artist}"'
        mb_data = await self._mb_get(
            "https://musicbrainz.org/ws/2/release-group/",
            {"query": query, "fmt": "json", "limit": 5},
        )
        rg_list = (mb_data or {}).get("release-groups", [])
        rg = _pick_best_rg(rg_list, album) if rg_list else None
        if rg:
            result["mbid"] = rg.get("id", "")
            first_date = rg.get("first-release-date", "")
            result["year"] = first_date[:4] if first_date else ""
            tags = rg.get("tags", [])
            result["genres"] = [
                t["name"].title()
                for t in sorted(tags, key=lambda x: x.get("count", 0), reverse=True)[:5]
                if t.get("name")
            ]

            # Fetch release details for label & credits
            releases = rg.get("releases", [])
            rel_id = releases[0]["id"] if releases else ""
            if rel_id:
                rel_detail = await self._mb_get(
                    f"https://musicbrainz.org/ws/2/release/{rel_id}",
                    {"inc": "labels+artist-credits+release-groups+recordings+artist-rels", "fmt": "json"},
                )
                if rel_detail:
                    label_info = rel_detail.get("label-info", [])
                    if label_info and label_info[0].get("label"):
                        result["label"] = label_info[0]["label"].get("name", "")
                    credits_seen: set[str] = set()
                    credits: list[dict[str, str]] = []
                    for rel in rel_detail.get("relations", [])[:25]:
                        art = rel.get("artist")
                        if not art:
                            continue
                        role = (rel.get("type") or "Közreműködő").replace("_", " ").title()
                        name = art.get("name", "")
                        k = f"{name}:{role}"
                        if name and k not in credits_seen:
                            credits_seen.add(k)
                            credits.append({"name": name, "role": role})
                    result["credits"] = credits[:16]

        # 2. Cover Art Archive download & cache
        if result["mbid"]:
            releases = rg_list[0].get("releases", []) if rg_list else []
            first_rel_id = releases[0]["id"] if releases else ""
            cover_file = await self._fetch_cover_art_archive(
                album_key, result["mbid"], release_id=first_rel_id
            )
            if cover_file:
                result["cover_path"] = cover_file

        # 3. Wikipedia summary for album (strictly rejects artist page, falls back HU -> EN)
        bio, source = await self._wikipedia_summary(
            f'"{album}" {lookup_artist} album',
            must_match_title=album,
            reject_title=lookup_artist,
            prefer_album=True,
        )
        if not bio:
            bio, source = await self._wikipedia_summary(
                f"{album} {lookup_artist}",
                must_match_title=album,
                reject_title=lookup_artist,
                prefer_album=True,
            )
        if bio:
            result["bio"] = bio
            result["bio_source"] = source

        await self.db.save_album_metadata(result)
        return result

    async def get_artist_metadata(
        self, artist: str, force_refresh: bool = False
    ) -> dict[str, Any]:
        artist_key = _slug_key("artist", artist)
        if not force_refresh:
            cached = await self.db.get_artist_metadata(artist_key)
            if cached and cached.get("manual"):
                return cached
            if cached and (time.time() - cached["fetched_at"] < CACHE_TTL_SEC):
                if cached.get("bio") or cached.get("mbid"):
                    return cached

        result: dict[str, Any] = {
            "artist_key": artist_key,
            "artist": artist,
            "mbid": "",
            "country": "",
            "active_years": "",
            "bio": "",
            "bio_source": "",
            "image_url": "",
        }

        if not artist or artist == "Ismeretlen előadó":
            return result

        lookup_artist = _lookup_artist_name(artist)
        mb_data = await self._mb_get(
            "https://musicbrainz.org/ws/2/artist/",
            {"query": f'artist:"{lookup_artist}"', "fmt": "json", "limit": 1},
        )
        artists = (mb_data or {}).get("artists", [])
        if artists:
            a = artists[0]
            result["mbid"] = a.get("id", "")
            result["country"] = a.get("country", "") or (a.get("area") or {}).get("name", "")
            life = a.get("life-span", {}) or {}
            begin = life.get("begin", "")[:4]
            end = life.get("end", "")[:4]
            if begin:
                result["active_years"] = f"{begin}–{end or 'jelenleg'}"

        bio, source = await self._wikipedia_summary(
            f"{lookup_artist} musician band",
            must_match_title=lookup_artist,
            prefer_album=False,
        )
        if not bio:
            bio, source = await self._wikipedia_summary(
                lookup_artist,
                must_match_title=lookup_artist,
                prefer_album=False,
            )
        if bio:
            result["bio"] = bio
            result["bio_source"] = source

        await self.db.save_artist_metadata(
            {
                **result,
                "image_url": None,
                "manual": False,
            }
        )
        result["manual"] = False
        return result

    async def set_custom_artist_image(self, artist: str, data: bytes) -> str:
        artist_key = _slug_key("artist", artist)
        target = self.artists_dir / f"{artist_key}.jpg"
        target.write_bytes(data)
        self._artist_miss_at.pop(artist_key, None)
        existing = await self.db.get_artist_metadata(artist_key)
        if existing and existing.get("image_url") == "__none__":
            existing["image_url"] = ""
            await self.db.save_artist_metadata(existing)
        return target.name

    async def set_artist_image_from_url(self, artist: str, image_url: str) -> str:
        url = (image_url or "").strip()
        if not _is_safe_public_image_url(url):
            raise ValueError("Érvénytelen vagy nem engedélyezett kép URL")
        buf = bytearray()
        try:
            async with self._http.stream(
                "GET", url, timeout=httpx.Timeout(15.0, connect=5.0)
            ) as resp:
                if not _is_safe_public_image_url(str(resp.url)):
                    raise ValueError("Nem engedélyezett átirányítási cél")
                if resp.status_code != 200:
                    raise ValueError(f"A kép letöltése sikertelen (HTTP {resp.status_code})")
                cl = resp.headers.get("content-length")
                if cl and cl.isdigit() and int(cl) > _MAX_COVER_BYTES:
                    raise ValueError("A kép túl nagy (max. 10 MB)")
                async for chunk in resp.aiter_bytes():
                    buf.extend(chunk)
                    if len(buf) > _MAX_COVER_BYTES:
                        raise ValueError("A kép túl nagy (max. 10 MB)")
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"A kép letöltése sikertelen: {exc}") from exc

        data = bytes(buf)
        if not _is_valid_raster_image(data):
            raise ValueError("A letöltött fájl nem érvényes kép (JPEG, PNG vagy WebP)")
        return await self.set_custom_artist_image(artist, data)

    async def clear_artist_image(self, artist: str) -> None:
        artist_key = _slug_key("artist", artist)
        target = self.artists_dir / f"{artist_key}.jpg"
        try:
            target.unlink(missing_ok=True)
        except Exception:
            pass
        self._artist_miss_at.pop(artist_key, None)
        existing = await self.db.get_artist_metadata(artist_key)
        if existing:
            existing["image_url"] = "__none__"
            await self.db.save_artist_metadata(existing)
        else:
            await self.db.save_artist_metadata(
                {
                    "artist_key": artist_key,
                    "artist": artist,
                    "mbid": "",
                    "country": "",
                    "active_years": "",
                    "bio": "",
                    "bio_source": "",
                    "image_url": "__none__",
                    "manual": False,
                }
            )

    async def search_metadata_candidates(
        self, kind: str, query: str
    ) -> list[dict[str, Any]]:
        clean_q = re.sub(r"\s+", " ", (query or "").strip())
        if not clean_q:
            return []

        # Direct Wikipedia URL support
        wiki_url_m = re.match(
            r"^https?://([a-z]{2,3})\.wikipedia\.org/wiki/([^?#]+)", clean_q, re.IGNORECASE
        )
        if wiki_url_m:
            lang = wiki_url_m.group(1).lower()
            from urllib.parse import unquote

            page_title = unquote(wiki_url_m.group(2)).replace("_", " ").strip()
            try:
                resp = await self._http.get(
                    f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quote(page_title.replace(' ', '_'))}",
                    timeout=httpx.Timeout(8.0, connect=4.0),
                )
                if resp.status_code == 200:
                    data = resp.json()
                    extract = str(data.get("extract") or "").strip()
                    return [
                        {
                            "source": f"Wikipedia ({lang.upper()})",
                            "lang": lang,
                            "title": str(data.get("title") or page_title),
                            "snippet": extract[:220],
                            "url": clean_q,
                            "mbid": "",
                            "country": "",
                            "active_years": "",
                            "year": "",
                        }
                    ]
            except Exception as exc:
                log.debug("Direct Wikipedia URL lookup failed: %s", exc)
            return []

        tag_strip_re = re.compile(r"<[^>]+>")

        async def _wiki_search(lang: str) -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            try:
                resp = await self._http.get(
                    f"https://{lang}.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": clean_q,
                        "srlimit": 6,
                        "format": "json",
                    },
                    timeout=httpx.Timeout(8.0, connect=4.0),
                )
                if resp.status_code != 200:
                    return out
                for h in resp.json().get("query", {}).get("search", []):
                    title = str(h.get("title") or "").strip()
                    if not title:
                        continue
                    snip = tag_strip_re.sub("", str(h.get("snippet") or "")).strip()
                    snip = snip.replace("&quot;", '"').replace("&amp;", "&").replace("&#039;", "'")
                    out.append(
                        {
                            "source": f"Wikipedia ({lang.upper()})",
                            "lang": lang,
                            "title": title,
                            "snippet": snip[:220],
                            "url": f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}",
                            "mbid": "",
                            "country": "",
                            "active_years": "",
                            "year": "",
                        }
                    )
            except Exception as exc:
                log.debug("Metadata Wikipedia search (%s) failed: %s", lang, exc)
            return out

        async def _mb_search() -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            try:
                if kind == "album":
                    data = await self._mb_get(
                        "https://musicbrainz.org/ws/2/release-group/",
                        {"query": clean_q, "fmt": "json", "limit": 6},
                    )
                    for rg in (data or {}).get("release-groups", []):
                        mbid = str(rg.get("id") or "").strip()
                        title = str(rg.get("title") or "").strip()
                        if not mbid or not title:
                            continue
                        ac = rg.get("artist-credit") or []
                        aname = str(ac[0].get("name") or "") if ac and isinstance(ac[0], dict) else ""
                        yr = str(rg.get("first-release-date") or "")[:4]
                        ptype = str(rg.get("primary-type") or "")
                        snip_parts = [p for p in (aname, yr, ptype) if p]
                        out.append(
                            {
                                "source": "MusicBrainz",
                                "lang": "",
                                "title": f"{aname} — {title}" if aname else title,
                                "snippet": " • ".join(snip_parts),
                                "url": f"https://musicbrainz.org/release-group/{mbid}",
                                "mbid": mbid,
                                "country": "",
                                "active_years": "",
                                "year": yr,
                            }
                        )
                else:
                    data = await self._mb_get(
                        "https://musicbrainz.org/ws/2/artist/",
                        {"query": clean_q, "fmt": "json", "limit": 6},
                    )
                    for a in (data or {}).get("artists", []):
                        mbid = str(a.get("id") or "").strip()
                        name = str(a.get("name") or "").strip()
                        if not mbid or not name:
                            continue
                        country = str(a.get("country") or (a.get("area") or {}).get("name") or "")
                        life = a.get("life-span") or {}
                        begin = str(life.get("begin") or "")[:4]
                        end = str(life.get("end") or "")[:4]
                        active = f"{begin}–{end or 'jelenleg'}" if begin else ""
                        disambig = str(a.get("disambiguation") or "")
                        snip_parts = [p for p in (country, active, disambig) if p]
                        out.append(
                            {
                                "source": "MusicBrainz",
                                "lang": "",
                                "title": name,
                                "snippet": " • ".join(snip_parts),
                                "url": f"https://musicbrainz.org/artist/{mbid}",
                                "mbid": mbid,
                                "country": country,
                                "active_years": active,
                                "year": "",
                            }
                        )
            except Exception as exc:
                log.debug("Metadata MusicBrainz search failed: %s", exc)
            return out

        gathered = await asyncio.gather(
            _wiki_search("hu"),
            _wiki_search("en"),
            _mb_search(),
            return_exceptions=True,
        )
        results: list[dict[str, Any]] = []
        for batch in gathered:
            if isinstance(batch, list):
                results.extend(batch)
        return results[:18]

    async def resolve_metadata_candidate(
        self, kind: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        source = str(payload.get("source") or "").strip()
        lang = str(payload.get("lang") or "hu").strip().lower()
        title = str(payload.get("title") or "").strip()
        mbid = str(payload.get("mbid") or "").strip()

        if source.startswith("Wikipedia") and title and lang in ("hu", "en", "de", "es", "ru", "pl"):
            try:
                resp = await self._http.get(
                    f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quote(title.replace(' ', '_'))}",
                    timeout=httpx.Timeout(10.0, connect=4.0),
                )
                if resp.status_code == 200:
                    data = resp.json()
                    extract = str(data.get("extract") or "").strip()
                    thumb = str(
                        (data.get("thumbnail") or {}).get("source")
                        or (data.get("originalimage") or {}).get("source")
                        or ""
                    )
                    return {
                        "bio": extract,
                        "bio_source": f"Wikipedia ({lang.upper()})",
                        "thumbnail": thumb,
                    }
            except Exception as exc:
                log.debug("Wikipedia resolve error (%s/%s): %s", lang, title, exc)
            return {"bio": "", "bio_source": "", "thumbnail": ""}

        if source == "MusicBrainz" and mbid:
            if kind == "album":
                rg = await self._mb_get(
                    f"https://musicbrainz.org/ws/2/release-group/{mbid}",
                    {"inc": "tags+releases", "fmt": "json"},
                )
                if not rg:
                    return {}
                year = str(rg.get("first-release-date") or "")[:4]
                tags = rg.get("tags") or []
                genres = [
                    str(t.get("name") or "").title()
                    for t in sorted(tags, key=lambda x: x.get("count", 0), reverse=True)[:5]
                    if t.get("name")
                ]
                label = ""
                releases = rg.get("releases") or []
                if releases and releases[0].get("id"):
                    rel_detail = await self._mb_get(
                        f"https://musicbrainz.org/ws/2/release/{releases[0]['id']}",
                        {"inc": "labels", "fmt": "json"},
                    )
                    if rel_detail:
                        li = rel_detail.get("label-info") or []
                        if li and li[0].get("label"):
                            label = str(li[0]["label"].get("name") or "")
                return {
                    "mbid": mbid,
                    "year": year,
                    "genres": genres,
                    "label": label,
                }
            a = await self._mb_get(
                f"https://musicbrainz.org/ws/2/artist/{mbid}",
                {"fmt": "json"},
            )
            if not a:
                return {}
            country = str(a.get("country") or (a.get("area") or {}).get("name") or "")
            life = a.get("life-span") or {}
            begin = str(life.get("begin") or "")[:4]
            end = str(life.get("end") or "")[:4]
            active_years = f"{begin}–{end or 'jelenleg'}" if begin else ""
            return {
                "mbid": mbid,
                "country": country,
                "active_years": active_years,
            }

        return {}

    async def save_manual_artist_metadata(
        self,
        artist: str,
        country: str = "",
        active_years: str = "",
        bio: str = "",
        bio_source: str = "",
        mbid: str = "",
    ) -> dict[str, Any]:
        artist_key = _slug_key("artist", artist)
        existing = await self.db.get_artist_metadata(artist_key)
        clean_bio = (bio or "").strip()
        src = (bio_source or "").strip() or ("Kézi" if clean_bio else "")
        data = {
            "artist_key": artist_key,
            "artist": artist,
            "mbid": (mbid or "").strip(),
            "country": (country or "").strip(),
            "active_years": (active_years or "").strip(),
            "bio": clean_bio,
            "bio_source": src,
            "image_url": existing.get("image_url", "") if existing else "",
            "manual": True,
        }
        await self.db.save_artist_metadata(data)
        data["fetched_at"] = int(time.time())
        return data

    async def reset_artist_metadata(self, artist: str) -> dict[str, Any]:
        artist_key = _slug_key("artist", artist)
        existing = await self.db.get_artist_metadata(artist_key)
        if existing:
            existing["manual"] = False
            if existing.get("image_url") == "__none__":
                existing["image_url"] = ""
            await self.db.save_artist_metadata(existing)
        return await self.get_artist_metadata(artist, force_refresh=True)

    async def save_manual_album_metadata(
        self,
        artist: str,
        album: str,
        year: str = "",
        label: str = "",
        genres: list[str] | None = None,
        bio: str = "",
        bio_source: str = "",
        mbid: str = "",
    ) -> dict[str, Any]:
        album_key = _slug_key("album", artist, album)
        existing = await self.db.get_album_metadata(album_key)
        clean_bio = (bio or "").strip()
        src = (bio_source or "").strip() or ("Kézi" if clean_bio else "")
        clean_genres = [str(g).strip() for g in (genres or []) if str(g).strip()][:8]
        data = {
            "album_key": album_key,
            "artist": artist,
            "album": album,
            "mbid": (mbid or "").strip(),
            "year": (year or "").strip(),
            "genres": clean_genres,
            "label": (label or "").strip(),
            "bio": clean_bio,
            "bio_source": src,
            "credits": existing.get("credits", []) if existing else [],
            "cover_path": existing.get("cover_path", "") if existing else "",
            "manual": True,
        }
        await self.db.save_album_metadata(data)
        data["fetched_at"] = int(time.time())
        return data

    async def reset_album_metadata(self, artist: str, album: str) -> dict[str, Any]:
        album_key = _slug_key("album", artist, album)
        existing = await self.db.get_album_metadata(album_key)
        if existing:
            existing["manual"] = False
            await self.db.save_album_metadata(existing)
        return await self.get_album_metadata(artist, album, force_refresh=True)

    async def _download_and_save_image(self, url: str, target: Path) -> bool:
        if not url:
            return False
        try:
            resp = await self._http.get(url)
            if resp.status_code == 200 and resp.content and len(resp.content) > 1000:
                ct = resp.headers.get("content-type", "").lower()
                is_img = (
                    "image" in ct
                    or resp.content[:3] == b"\xff\xd8\xff"
                    or resp.content[:4] == b"\x89PNG"
                )
                if is_img:
                    target.write_bytes(resp.content)
                    return True
        except Exception as exc:
            log.debug("Image download error for %s: %s", url, exc)
        return False

    async def _fetch_cover_art_archive(
        self, album_key: str, mbid: str, release_id: str = ""
    ) -> str:
        target = self.covers_dir / f"{album_key}.jpg"
        if target.exists() and target.stat().st_size > 1000:
            return str(target.name)
        urls = []
        if mbid:
            urls.append(f"https://coverartarchive.org/release-group/{mbid}/front-500")
        if release_id:
            urls.append(f"https://coverartarchive.org/release/{release_id}/front-500")
        for url in urls:
            if await self._download_and_save_image(url, target):
                return str(target.name)
        return ""

    async def _fetch_itunes_cover(self, album_key: str, artist: str, album: str) -> str:
        target = self.covers_dir / f"{album_key}.jpg"
        if target.exists() and target.stat().st_size > 1000:
            return str(target.name)
        if not artist or not album:
            return ""
        lookup_artist = _lookup_artist_name(artist)
        try:
            resp = await self._http.get(
                "https://itunes.apple.com/search",
                params={"term": f"{lookup_artist} {album}".strip(), "entity": "album", "limit": 15},
            )
            if resp.status_code != 200:
                return ""
            results = resp.json().get("results", [])
            if not results:
                return ""
            exp_norm = _normalize_match_text(album)
            best = None
            best_score = -10
            for item in results:
                cname = str(item.get("collectionName", ""))
                aname = str(item.get("artistName", ""))
                # STRICT: BOTH artist AND album title must match!
                if not (_text_matches(lookup_artist, aname) and _text_matches(album, cname)):
                    continue
                score = 4 if _normalize_match_text(cname) == exp_norm else 2
                score += _variant_penalty(album, cname)
                if score > best_score:
                    best_score = score
                    best = item
            if best is None:
                return ""
            art_url = str(best.get("artworkUrl100", ""))
            if not art_url:
                return ""
            hi_url = re.sub(r"\d+x\d+bb\.(jpg|png)$", r"600x600bb.\1", art_url)
            if hi_url == art_url:
                hi_url = art_url.replace("100x100bb", "600x600bb")
            if await self._download_and_save_image(hi_url, target):
                return str(target.name)
            if hi_url != art_url and await self._download_and_save_image(art_url, target):
                return str(target.name)
        except Exception as exc:
            log.debug("iTunes cover search error for %s - %s: %s", artist, album, exc)
        return ""

    async def _fetch_deezer_cover(self, album_key: str, artist: str, album: str) -> str:
        target = self.covers_dir / f"{album_key}.jpg"
        if target.exists() and target.stat().st_size > 1000:
            return str(target.name)
        if not artist or not album:
            return ""
        lookup_artist = _lookup_artist_name(artist)
        exp_norm = _normalize_match_text(album)
        queries = [f'artist:"{lookup_artist}" album:"{album}"', f"{lookup_artist} {album}".strip()]
        for q in queries:
            try:
                resp = await self._http.get(
                    "https://api.deezer.com/search/album",
                    params={"q": q, "limit": 10},
                )
                if resp.status_code != 200:
                    continue
                items = resp.json().get("data", [])
                if not items:
                    continue
                best = None
                best_score = -10
                for item in items:
                    cand_title = str(item.get("title", ""))
                    cand_artist = str((item.get("artist") or {}).get("name", ""))
                    # STRICT: BOTH artist AND album title must match!
                    if not (_text_matches(lookup_artist, cand_artist) and _text_matches(album, cand_title)):
                        continue
                    score = 4 if _normalize_match_text(cand_title) == exp_norm else 2
                    score += _variant_penalty(album, cand_title)
                    if score > best_score:
                        best_score = score
                        best = item
                if best is None:
                    continue
                for key in ("cover_xl", "cover_big", "cover_medium"):
                    url = str(best.get(key) or "")
                    if url and await self._download_and_save_image(url, target):
                        return str(target.name)
            except Exception as exc:
                log.debug("Deezer cover search error for %s: %s", q, exc)
        return ""

    async def _update_db_cover_path(self, artist: str, album: str, album_key: str, filename: str) -> None:
        existing = await self.db.get_album_metadata(album_key)
        if existing:
            existing["cover_path"] = filename
            await self.db.save_album_metadata(existing)
        else:
            await self.db.save_album_metadata(
                {
                    "album_key": album_key,
                    "artist": artist,
                    "album": album,
                    "cover_path": filename,
                }
            )

    async def fetch_cover_for_album(
        self,
        artist: str,
        album: str,
        file_uri: str = "",
        player_cover_fn: Any = None,
    ) -> tuple[str, str]:
        """Fetch cover art using Local/MPD -> Cover Art Archive -> iTunes -> Deezer."""
        album_key = _slug_key("album", artist, album)
        target = self.covers_dir / f"{album_key}.jpg"

        if self.has_cached_cover(artist, album):
            return "exists", "Cache"

        # 1. Local / MPD / embedded FLAC cover
        if file_uri and player_cover_fn is not None:
            try:
                found = await player_cover_fn(file_uri)
                if found:
                    data, _mime = found
                    if len(data) > 500:
                        target.write_bytes(data)
                        await self._update_db_cover_path(artist, album, album_key, target.name)
                        return "local", "Helyi fájl"
            except Exception:
                pass

        if not artist or not album or artist == "Ismeretlen előadó":
            return "not_found", ""

        # 2. MusicBrainz + Cover Art Archive
        lookup_artist = _lookup_artist_name(artist)
        mb_data = await self._mb_get(
            "https://musicbrainz.org/ws/2/release-group/",
            {"query": f'releasegroup:"{album}" AND artist:"{lookup_artist}"', "fmt": "json", "limit": 5},
        )
        rg_list = (mb_data or {}).get("release-groups", [])
        rg = _pick_best_rg(rg_list, album) if rg_list else None
        if rg:
            mbid = rg.get("id", "")
            releases = rg.get("releases", [])
            rel_id = releases[0]["id"] if releases else ""
            if mbid:
                fname = await self._fetch_cover_art_archive(album_key, mbid, release_id=rel_id)
                if fname:
                    await self._update_db_cover_path(artist, album, album_key, fname)
                    return "downloaded", "Cover Art Archive"

        # 3. Deezer structured search (strict artist + album match)
        fname = await self._fetch_deezer_cover(album_key, artist, album)
        if fname:
            await self._update_db_cover_path(artist, album, album_key, fname)
            return "downloaded", "Deezer"

        # 4. iTunes Search API (strict artist + album match)
        fname = await self._fetch_itunes_cover(album_key, artist, album)
        if fname:
            await self._update_db_cover_path(artist, album, album_key, fname)
            return "downloaded", "iTunes"

        return "not_found", ""

    async def set_custom_album_cover(
        self, artist: str, album: str, data: bytes
    ) -> str:
        album_key = _slug_key("album", artist, album)
        target = self.covers_dir / f"{album_key}.jpg"
        target.write_bytes(data)
        self._cover_miss_at.pop(album_key, None)
        self._local_cover_miss_at.pop(album_key, None)
        await self._update_db_cover_path(artist, album, album_key, target.name)
        return target.name

    async def set_cover_from_url(
        self, artist: str, album: str, image_url: str
    ) -> str:
        url = (image_url or "").strip()
        if not _is_safe_public_image_url(url):
            raise ValueError("Érvénytelen vagy nem engedélyezett kép URL")
        buf = bytearray()
        try:
            async with self._http.stream(
                "GET", url, timeout=httpx.Timeout(15.0, connect=5.0)
            ) as resp:
                final_url = str(resp.url)
                if not _is_safe_public_image_url(final_url):
                    raise ValueError("Nem engedélyezett átirányítási cél")
                if resp.status_code != 200:
                    raise ValueError(f"A kép letöltése sikertelen (HTTP {resp.status_code})")
                cl = resp.headers.get("content-length")
                if cl and cl.isdigit() and int(cl) > _MAX_COVER_BYTES:
                    raise ValueError("A kép túl nagy (max. 10 MB)")
                async for chunk in resp.aiter_bytes():
                    buf.extend(chunk)
                    if len(buf) > _MAX_COVER_BYTES:
                        raise ValueError("A kép túl nagy (max. 10 MB)")
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"A kép letöltése sikertelen: {exc}") from exc

        data = bytes(buf)
        if not _is_valid_raster_image(data):
            raise ValueError("A letöltött fájl nem érvényes kép (JPEG, PNG vagy WebP)")
        return await self.set_custom_album_cover(artist, album, data)

    async def search_cover_candidates(
        self, query: str, artist: str = "", album: str = ""
    ) -> list[dict[str, Any]]:
        lookup_artist = _lookup_artist_name(artist)
        clean_q = re.sub(r"\s+", " ", (query or f"{lookup_artist} {album}").strip())
        if not clean_q:
            return []

        norm_target = _normalize_match_text(album or clean_q)
        norm_q = _normalize_match_text(clean_q)
        q_words = set(norm_q.split())

        async def _search_itunes() -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            try:
                resp = await self._http.get(
                    "https://itunes.apple.com/search",
                    params={"term": clean_q, "entity": "album", "limit": 12},
                    timeout=httpx.Timeout(8.0, connect=4.0),
                )
                if resp.status_code != 200:
                    return out
                for item in resp.json().get("results", []):
                    art_url = str(item.get("artworkUrl100") or "")
                    if not art_url:
                        continue
                    hi_url = re.sub(r"\d+x\d+bb\.(jpg|png)$", r"600x600bb.\1", art_url)
                    if hi_url == art_url:
                        hi_url = art_url.replace("100x100bb", "600x600bb")
                    cname = str(item.get("collectionName") or "").strip()
                    aname = str(item.get("artistName") or "").strip()
                    title = f"{aname} — {cname}" if (aname and cname) else (cname or aname)
                    out.append(
                        {
                            "url": hi_url,
                            "thumb_url": hi_url,
                            "title": title,
                            "source": "iTunes",
                            "size": "600×600",
                            "_match_text": cname or title,
                            "_w": 600,
                            "_h": 600,
                        }
                    )
            except Exception as exc:
                log.debug("Cover search iTunes error (%s): %s", clean_q, exc)
            return out

        async def _search_deezer() -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            try:
                resp = await self._http.get(
                    "https://api.deezer.com/search/album",
                    params={"q": clean_q, "limit": 12},
                    timeout=httpx.Timeout(8.0, connect=4.0),
                )
                if resp.status_code != 200:
                    return out
                for item in resp.json().get("data", []):
                    xl = str(item.get("cover_xl") or "")
                    big = str(item.get("cover_big") or "")
                    med = str(item.get("cover_medium") or "")
                    full_url = xl or big
                    thumb_url = big or med or full_url
                    if not full_url:
                        continue
                    cname = str(item.get("title") or "").strip()
                    aname = str((item.get("artist") or {}).get("name") or "").strip()
                    title = f"{aname} — {cname}" if (aname and cname) else (cname or aname)
                    is_xl = bool(xl)
                    out.append(
                        {
                            "url": full_url,
                            "thumb_url": thumb_url,
                            "title": title,
                            "source": "Deezer",
                            "size": "1000×1000" if is_xl else "500×500",
                            "_match_text": cname or title,
                            "_w": 1000 if is_xl else 500,
                            "_h": 1000 if is_xl else 500,
                        }
                    )
            except Exception as exc:
                log.debug("Cover search Deezer error (%s): %s", clean_q, exc)
            return out

        async def _search_wikipedia(lang: str) -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            try:
                sr = await self._http.get(
                    f"https://{lang}.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "generator": "search",
                        "gsrsearch": clean_q,
                        "gsrlimit": 4,
                        "prop": "images",
                        "imlimit": 25,
                        "format": "json",
                    },
                    timeout=httpx.Timeout(8.0, connect=4.0),
                )
                if sr.status_code != 200:
                    return out
                pages = (sr.json().get("query") or {}).get("pages") or {}
                file_titles: list[str] = []
                seen_files: set[str] = set()
                for page in pages.values():
                    for im in page.get("images") or []:
                        ft = str(im.get("title") or "").strip()
                        if not ft or ft in seen_files:
                            continue
                        low = ft.lower()
                        if not low.endswith((".jpg", ".jpeg", ".png", ".webp")):
                            continue
                        if any(tok in low for tok in _WIKI_SKIP_FILE_TOKENS):
                            continue
                        seen_files.add(ft)
                        file_titles.append(ft)

                if not file_titles:
                    return out

                # Prioritize files mentioning cover/album/front or query words
                def _file_prio(ft: str) -> int:
                    low = ft.lower()
                    score = 0
                    if "cover" in low or "borito" in low or "borító" in low:
                        score += 4
                    if "album" in low or "front" in low:
                        score += 2
                    for w in q_words:
                        if len(w) >= 3 and w in low:
                            score += 1
                    return score

                file_titles.sort(key=_file_prio, reverse=True)
                batch = file_titles[:20]

                ii = await self._http.get(
                    f"https://{lang}.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "titles": "|".join(batch),
                        "prop": "imageinfo",
                        "iiprop": "url|size|mime",
                        "format": "json",
                    },
                    timeout=httpx.Timeout(8.0, connect=4.0),
                )
                if ii.status_code != 200:
                    return out
                ii_pages = (ii.json().get("query") or {}).get("pages") or {}
                src_label = f"Wikipedia ({lang.upper()})"
                for page in ii_pages.values():
                    infos = page.get("imageinfo") or []
                    if not infos:
                        continue
                    info = infos[0]
                    mime = str(info.get("mime") or "").lower()
                    if mime not in ("image/jpeg", "image/png", "image/webp"):
                        continue
                    w = int(info.get("width") or 0)
                    h = int(info.get("height") or 0)
                    img_url = str(info.get("url") or "").strip()
                    if not img_url or w < 180 or h < 180:
                        continue
                    ratio = w / h
                    if ratio < 0.65 or ratio > 1.5:
                        continue
                    raw_title = str(page.get("title") or "").strip()
                    clean_title = re.sub(r"^(File|Fájl):", "", raw_title, flags=re.IGNORECASE)
                    clean_title = re.sub(r"\.(jpe?g|png|webp)$", "", clean_title, flags=re.IGNORECASE)
                    clean_title = clean_title.replace("_", " ").strip()
                    out.append(
                        {
                            "url": img_url,
                            "thumb_url": img_url,
                            "title": clean_title or raw_title,
                            "source": src_label,
                            "size": f"{w}×{h}",
                            "_match_text": clean_title,
                            "_w": w,
                            "_h": h,
                        }
                    )
            except Exception as exc:
                log.debug("Cover search Wikipedia (%s) error (%s): %s", lang, clean_q, exc)
            return out

        async def _search_caa() -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            try:
                mb_q = (
                    f'releasegroup:"{album}" AND artist:"{lookup_artist}"'
                    if (lookup_artist and album and clean_q.lower() == f"{lookup_artist} {album}".lower())
                    else clean_q
                )
                mb_data = await self._mb_get(
                    "https://musicbrainz.org/ws/2/release-group/",
                    {"query": mb_q, "fmt": "json", "limit": 5},
                )
                rg_list = (mb_data or {}).get("release-groups", [])[:4]
                if not rg_list:
                    return out

                async def _fetch_rg_cover(rg: dict[str, Any]) -> dict[str, Any] | None:
                    mbid = str(rg.get("id") or "").strip()
                    if not mbid:
                        return None
                    try:
                        resp = await self._http.get(
                            f"https://coverartarchive.org/release-group/{mbid}",
                            timeout=httpx.Timeout(4.0, connect=3.0),
                        )
                        if resp.status_code != 200:
                            return None
                        images = resp.json().get("images") or []
                        front = next((i for i in images if i.get("front")), images[0] if images else None)
                        if not front:
                            return None
                        full_url = str(front.get("image") or "").strip()
                        thumbs = front.get("thumbnails") or {}
                        thumb_url = str(
                            thumbs.get("500") or thumbs.get("large") or thumbs.get("250") or full_url
                        ).strip()
                        if not full_url:
                            return None
                        rg_title = str(rg.get("title") or "").strip()
                        ac = rg.get("artist-credit") or []
                        aname = str(ac[0].get("name") or "") if ac and isinstance(ac[0], dict) else ""
                        title = f"{aname} — {rg_title}" if (aname and rg_title) else (rg_title or aname)
                        return {
                            "url": full_url,
                            "thumb_url": thumb_url,
                            "title": title,
                            "source": "Cover Art Archive",
                            "size": "500×500+",
                            "_match_text": rg_title or title,
                            "_w": 500,
                            "_h": 500,
                        }
                    except Exception:
                        return None

                caa_items = await asyncio.gather(
                    *(_fetch_rg_cover(rg) for rg in rg_list), return_exceptions=True
                )
                for item in caa_items:
                    if isinstance(item, dict):
                        out.append(item)
            except Exception as exc:
                log.debug("Cover search CAA error (%s): %s", clean_q, exc)
            return out

        gathered = await asyncio.gather(
            _search_itunes(),
            _search_deezer(),
            _search_wikipedia("en"),
            _search_wikipedia("hu"),
            _search_caa(),
            return_exceptions=True,
        )

        seen_urls: set[str] = set()
        candidates: list[tuple[int, dict[str, Any]]] = []
        for batch in gathered:
            if not isinstance(batch, list):
                continue
            for item in batch:
                url = str(item.get("url") or "").strip()
                if not url or not _is_safe_public_image_url(url):
                    continue
                canon = url.split("#", 1)[0]
                if canon in seen_urls:
                    continue
                seen_urls.add(canon)

                w = int(item.get("_w") or 0)
                h = int(item.get("_h") or 0)
                ratio = (w / h) if (w and h) else 1.0
                mt = str(item.get("_match_text") or "")
                mt_norm = _normalize_match_text(mt)
                mt_words = set(mt_norm.split())
                full_norm = _normalize_match_text(item.get("title") or "")

                score = 0
                if norm_target and mt_norm == norm_target:
                    score += 8
                elif norm_target and _text_matches(norm_target, mt):
                    score += 5
                elif album and _text_matches(album, full_norm):
                    score += 4

                if q_words and mt_words:
                    overlap = len(q_words & mt_words)
                    score += min(4, overlap)

                if 0.85 <= ratio <= 1.18:
                    score += 3
                elif 0.75 <= ratio <= 1.35:
                    score += 1

                if w >= 500 and h >= 500:
                    score += 2
                elif w >= 300 and h >= 300:
                    score += 1

                low_t = str(item.get("title") or "").lower()
                if "cover" in low_t and item.get("source", "").startswith("Wikipedia"):
                    score += 2

                clean_item = {
                    "url": url,
                    "thumb_url": str(item.get("thumb_url") or url),
                    "title": str(item.get("title") or ""),
                    "source": str(item.get("source") or ""),
                    "size": str(item.get("size") or ""),
                }
                candidates.append((score, clean_item))

        candidates.sort(key=lambda pair: pair[0], reverse=True)
        return [c[1] for c in candidates[:24]]

    async def refresh_album_cover(
        self,
        artist: str,
        album: str,
        file_uri: str = "",
        player_cover_fn: Any = None,
    ) -> tuple[str, str]:
        album_key = _slug_key("album", artist, album)
        target = self.covers_dir / f"{album_key}.jpg"
        try:
            target.unlink(missing_ok=True)
        except Exception:
            pass
        return await self.fetch_cover_for_album(
            artist, album, file_uri=file_uri, player_cover_fn=player_cover_fn
        )

    async def scan_missing_covers(self, albums: list[dict[str, Any]]) -> dict[str, Any]:
        missing: list[dict[str, str]] = []
        with_cover = 0
        for a in albums:
            artist = str(a.get("artist") or "")
            album = str(a.get("album") or "")
            if self.has_cached_cover(artist, album):
                with_cover += 1
            else:
                missing.append(
                    {
                        "artist": artist,
                        "album": album,
                        "cover_file": str(a.get("cover_file") or ""),
                    }
                )
        return {
            "total": len(albums),
            "with_cover": with_cover,
            "missing_count": len(missing),
            "missing": missing,
            "job": self.get_cover_job_status(),
        }

    async def start_missing_covers_job(
        self,
        albums: list[dict[str, Any]],
        player_cover_fn: Any = None,
        on_progress: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> dict[str, Any]:
        if self._cover_job.get("running"):
            return self.get_cover_job_status()

        scan = await self.scan_missing_covers(albums)
        missing = scan["missing"]
        self._cover_job = {
            "running": True,
            "cancelled": False,
            "total": scan["total"],
            "with_cover": scan["with_cover"],
            "missing_total": len(missing),
            "processed": 0,
            "downloaded": 0,
            "local_found": 0,
            "not_found": 0,
            "current_artist": "",
            "current_album": "",
            "started_at": int(time.time()),
            "finished_at": 0,
            "results": [],
        }

        async def _emit() -> None:
            if on_progress is not None:
                try:
                    await on_progress(self.get_cover_job_status())
                except Exception as exc:
                    log.debug("Cover job progress callback error: %s", exc)

        async def _worker() -> None:
            await _emit()
            try:
                for item in missing:
                    if self._cover_job["cancelled"]:
                        break
                    artist = item["artist"]
                    album = item["album"]
                    self._cover_job["current_artist"] = artist
                    self._cover_job["current_album"] = album
                    await _emit()

                    status, source = await self.fetch_cover_for_album(
                        artist, album, file_uri=item.get("cover_file", ""), player_cover_fn=player_cover_fn
                    )
                    self._cover_job["processed"] += 1
                    if status == "downloaded":
                        self._cover_job["downloaded"] += 1
                        self._cover_job["with_cover"] += 1
                    elif status == "local":
                        self._cover_job["local_found"] += 1
                        self._cover_job["with_cover"] += 1
                    elif status == "exists":
                        self._cover_job["with_cover"] += 1
                    else:
                        self._cover_job["not_found"] += 1

                    results = self._cover_job["results"]
                    results.append(
                        {"artist": artist, "album": album, "status": status, "source": source}
                    )
                    if len(results) > 100:
                        del results[:-100]
                    await _emit()
            except asyncio.CancelledError:
                self._cover_job["cancelled"] = True
            finally:
                self._cover_job["running"] = False
                self._cover_job["current_artist"] = ""
                self._cover_job["current_album"] = ""
                self._cover_job["finished_at"] = int(time.time())
                await _emit()

        self._cover_task = asyncio.create_task(_worker(), name="missing-covers-job")
        return self.get_cover_job_status()

    def cancel_missing_covers_job(self) -> dict[str, Any]:
        if self._cover_job.get("running"):
            self._cover_job["cancelled"] = True
        return self.get_cover_job_status()

    async def get_cover_bytes(
        self,
        artist: str,
        album: str,
        file_uri: str = "",
        player_cover_fn: Any = None,
        allow_remote: bool = False,
    ) -> tuple[bytes, str]:
        album_key = _slug_key("album", artist, album)

        # 1. Local cached cover file
        cached_file = self.covers_dir / f"{album_key}.jpg"
        if cached_file.exists() and cached_file.stat().st_size > 500:
            data = cached_file.read_bytes()
            return data, _detect_cover_mime(data)

        # 2. Player-provided cover art (MPD readpicture/albumart or embedded FLAC)
        local_miss = self._local_cover_miss_at.get(album_key, 0.0)
        skip_local = (not allow_remote) and local_miss and (time.monotonic() - local_miss) < 600.0
        if file_uri and player_cover_fn is not None and not skip_local:
            try:
                found = await player_cover_fn(file_uri)
                if found:
                    data, mime = found
                    if len(data) > 500:
                        cached_file.write_bytes(data)
                        self._local_cover_miss_at.pop(album_key, None)
                    return data, mime
            except Exception:
                pass
            self._local_cover_miss_at[album_key] = time.monotonic()

        # 3. Fast DB lookup for an existing cached cover_path (never trigger MB/Wikipedia here)
        if artist and album and artist != "Ismeretlen előadó":
            cached_meta = await self.db.get_album_metadata(album_key)
            if cached_meta and cached_meta.get("cover_path"):
                p = self.covers_dir / cached_meta["cover_path"]
                if p.exists() and p.stat().st_size > 500:
                    data = p.read_bytes()
                    return data, _detect_cover_mime(data)

            # 4. Remote lookup: non-blocking background fetch for grids; fast Deezer->iTunes for hero views
            if not allow_remote:
                self._schedule_bg_cover_fetch(album_key, artist, album)
                return _placeholder_svg(artist, album), "image/svg+xml"

            lock = self._album_locks.setdefault(album_key, asyncio.Lock())
            async with lock:
                if cached_file.exists() and cached_file.stat().st_size > 500:
                    data = cached_file.read_bytes()
                    mime = "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"
                    return data, mime
                last_miss = self._cover_miss_at.get(album_key, 0.0)
                if last_miss and (time.monotonic() - last_miss) < 600.0:
                    return _placeholder_svg(artist, album), "image/svg+xml"
                fname = await self._fetch_deezer_cover(album_key, artist, album)
                if not fname:
                    fname = await self._fetch_itunes_cover(album_key, artist, album)
                if fname:
                    await self._update_db_cover_path(artist, album, album_key, fname)
                    self._cover_miss_at.pop(album_key, None)
                    p = self.covers_dir / fname
                    if p.exists():
                        data = p.read_bytes()
                        mime = "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"
                        return data, mime
                self._cover_miss_at[album_key] = time.monotonic()

        return _placeholder_svg(artist, album), "image/svg+xml"

    async def _fetch_deezer_artist_image(self, artist_key: str, artist: str) -> str:
        target = self.artists_dir / f"{artist_key}.jpg"
        if target.exists() and target.stat().st_size > 500:
            return target.name
        lookup = _lookup_artist_name(artist)
        try:
            resp = await self._http.get(
                "https://api.deezer.com/search/artist",
                params={"q": lookup, "limit": 5},
            )
            if resp.status_code != 200:
                return ""
            items = resp.json().get("data", [])
            if not items:
                return ""
            low = lookup.strip().lower()
            best = None
            best_score = 0
            for item in items:
                name = str(item.get("name", "")).strip().lower()
                if name == low:
                    score = 3
                elif _text_matches(lookup, name):
                    score = 2
                elif low in name or name in low:
                    score = 1
                else:
                    score = 0
                if score > best_score:
                    best_score = score
                    best = item
            if best is None:
                return ""
            for key in ("picture_big", "picture_medium", "picture_xl"):
                url = str(best.get(key) or "")
                if url and await self._download_and_save_image(url, target):
                    return target.name
        except Exception as exc:
            log.debug("Deezer artist image error for %s: %s", artist, exc)
        return ""

    async def _fetch_wikipedia_artist_image(self, artist_key: str, artist: str) -> str:
        target = self.artists_dir / f"{artist_key}.jpg"
        if target.exists() and target.stat().st_size > 500:
            return target.name
        lookup = _lookup_artist_name(artist)
        art_low = lookup.strip().lower()
        for lang in ("en", "hu"):
            for query in (f"{lookup} band", f"{lookup} musician", lookup):
                try:
                    sr = await self._http.get(
                        f"https://{lang}.wikipedia.org/w/api.php",
                        params={
                            "action": "query",
                            "list": "search",
                            "srsearch": query,
                            "srlimit": 1,
                            "format": "json",
                        },
                    )
                    if sr.status_code != 200:
                        continue
                    hits = sr.json().get("query", {}).get("search", [])
                    if not hits:
                        continue
                    title = hits[0].get("title", "")
                    if not title:
                        continue
                    title_low = title.strip().lower()
                    if not (_text_matches(lookup, title) or art_low in title_low or title_low in art_low):
                        continue
                    sum_r = await self._http.get(
                        f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{quote(title.replace(' ', '_'))}"
                    )
                    if sum_r.status_code != 200:
                        continue
                    data = sum_r.json()
                    img_url = (
                        (data.get("thumbnail") or {}).get("source")
                        or (data.get("originalimage") or {}).get("source")
                        or ""
                    )
                    if img_url and await self._download_and_save_image(img_url, target):
                        return target.name
                except Exception as exc:
                    log.debug("Wikipedia artist image error (%s/%s): %s", lang, artist, exc)
        return ""

    async def get_artist_image_bytes(
        self, artist: str, allow_remote: bool = False
    ) -> tuple[bytes, str]:
        clean = (artist or "").strip()
        if not clean or clean == "Ismeretlen előadó":
            return _artist_placeholder_svg(clean), "image/svg+xml"

        artist_key = _slug_key("artist", clean)
        cached = self.artists_dir / f"{artist_key}.jpg"
        if cached.exists() and cached.stat().st_size > 500:
            data = cached.read_bytes()
            mime = "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"
            return data, mime

        cached_meta = await self.db.get_artist_metadata(artist_key)
        if cached_meta and cached_meta.get("image_url") == "__none__":
            return _artist_placeholder_svg(clean), "image/svg+xml"

        if not allow_remote:
            self._schedule_bg_artist_fetch(artist_key, clean)
            return _artist_placeholder_svg(clean), "image/svg+xml"

        lock = self._artist_locks.setdefault(artist_key, asyncio.Lock())
        async with lock:
            if cached.exists() and cached.stat().st_size > 500:
                data = cached.read_bytes()
                mime = "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"
                return data, mime
            last_miss = self._artist_miss_at.get(artist_key, 0.0)
            if last_miss and (time.monotonic() - last_miss) < 600.0:
                return _artist_placeholder_svg(clean), "image/svg+xml"
            fname = await self._fetch_deezer_artist_image(artist_key, clean)
            if not fname:
                fname = await self._fetch_wikipedia_artist_image(artist_key, clean)
            if fname:
                self._artist_miss_at.pop(artist_key, None)
                p = self.artists_dir / fname
                if p.exists() and p.stat().st_size > 500:
                    data = p.read_bytes()
                    mime = "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"
                    return data, mime
            self._artist_miss_at[artist_key] = time.monotonic()

        return _artist_placeholder_svg(clean), "image/svg+xml"

    @staticmethod
    def _clean_lyrics_title(title: str) -> str:
        cleaned = re.sub(
            r"\s*[\(\[]\s*(?:\d{4}\s+)?(?:remaster(?:ed)?|super\s+deluxe|deluxe(?:\s+edition)?|bonus\s+track|mono|stereo|anniversary(?:\s+edition)?|expanded(?:\s+edition)?|re-?issue|version|edit)[^\)\]]*[\)\]]",
            "",
            title or "",
            flags=re.IGNORECASE,
        )
        return re.sub(r"\s+", " ", cleaned).strip() or (title or "").strip()

    @staticmethod
    def _norm_lyrics_tokens(text: str) -> set[str]:
        return {tok for tok in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(tok) > 1}

    @classmethod
    def _pick_best_lrclib_hit(
        cls,
        hits: list[dict[str, Any]],
        artist: str,
        title: str,
        duration: float = 0.0,
    ) -> dict[str, Any] | None:
        if not hits:
            return None
        req_artist = cls._norm_lyrics_tokens(artist)
        req_title = cls._norm_lyrics_tokens(cls._clean_lyrics_title(title))
        has_dur = bool(duration and duration > 10)

        def _is_match(h: dict[str, Any]) -> bool:
            cand_a = cls._norm_lyrics_tokens(str(h.get("artistName") or ""))
            cand_t = cls._norm_lyrics_tokens(cls._clean_lyrics_title(str(h.get("trackName") or "")))
            if req_artist and cand_a and not (req_artist & cand_a):
                return False
            if req_title and cand_t:
                overlap = len(req_title & cand_t) / len(req_title)
                if overlap < 0.6:
                    return False
            return True

        def _dur_diff(h: dict[str, Any]) -> float:
            hd = float(h.get("duration") or 0.0)
            if not has_dur or hd <= 0:
                return 9999.0
            return abs(hd - duration)

        matched = [h for h in hits if _is_match(h)]
        pool = matched if matched else hits

        synced_pool = [h for h in pool if (h.get("syncedLyrics") or "").strip()]
        if synced_pool:
            if has_dur:
                close = [h for h in synced_pool if _dur_diff(h) <= 15.0]
                if close:
                    return min(close, key=_dur_diff)
                # Prefer close match even outside primary matched pool? No, avoid wrong remix; fall back to closest synced in matched pool
                return min(synced_pool, key=_dur_diff)
            return synced_pool[0]

        plain_pool = [h for h in pool if (h.get("plainLyrics") or "").strip() or h.get("instrumental")]
        if plain_pool:
            return min(plain_pool, key=_dur_diff) if has_dur else plain_pool[0]
        return pool[0]

    async def get_lyrics(
        self,
        artist: str,
        title: str,
        album: str = "",
        duration: float = 0.0,
    ) -> dict[str, Any]:
        track_key = _slug_key("lyrics", artist, title)
        cached = await self.db.get_lyrics(track_key)
        if cached:
            age = time.time() - cached["fetched_at"]
            has_synced_or_inst = bool(cached.get("synced_lrc") or cached.get("instrumental"))
            if has_synced_or_inst and age < CACHE_TTL_SEC:
                return cached
            if (
                not has_synced_or_inst
                and cached["fetched_at"] >= LYRICS_SYNC_UPGRADE_TS
                and age < PLAIN_LYRICS_TTL_SEC
            ):
                return cached

        synced_lrc = ""
        plain_lyrics = ""
        instrumental = False

        if artist and title:
            lookup_artist = _lookup_artist_name(artist)
            clean_title = self._clean_lyrics_title(title)
            params: dict[str, Any] = {"artist_name": lookup_artist, "track_name": title}
            if album:
                params["album_name"] = album
            if duration and duration > 10:
                params["duration"] = int(round(duration))
            try:
                resp = await self._http.get("https://lrclib.net/api/get", params=params)
                if resp.status_code == 200:
                    data = resp.json()
                    synced_lrc = (data.get("syncedLyrics") or "").strip()
                    plain_lyrics = (data.get("plainLyrics") or "").strip()
                    instrumental = bool(data.get("instrumental", False))

                # Fall back to /api/search whenever we don't yet have synced lyrics (even if /api/get returned plain-only 200)
                if not synced_lrc and not instrumental:
                    queries = [f"{lookup_artist} {title}"]
                    if clean_title.lower() != title.strip().lower():
                        queries.append(f"{lookup_artist} {clean_title}")
                    for q in queries:
                        s_resp = await self._http.get(
                            "https://lrclib.net/api/search",
                            params={"q": q},
                        )
                        if s_resp.status_code != 200:
                            continue
                        hits = s_resp.json()
                        if not isinstance(hits, list) or not hits:
                            continue
                        pick = self._pick_best_lrclib_hit(hits, lookup_artist, title, duration)
                        if not pick:
                            continue
                        cand_synced = (pick.get("syncedLyrics") or "").strip()
                        cand_plain = (pick.get("plainLyrics") or "").strip()
                        cand_inst = bool(pick.get("instrumental", False))
                        if cand_synced:
                            synced_lrc = cand_synced
                            if not plain_lyrics and cand_plain:
                                plain_lyrics = cand_plain
                            break
                        if not plain_lyrics and cand_plain:
                            plain_lyrics = cand_plain
                        if cand_inst and not plain_lyrics:
                            instrumental = True
            except Exception as exc:
                log.debug("LRCLIB lookup error for %s - %s: %s", artist, title, exc)

        await self.db.save_lyrics(track_key, synced_lrc, plain_lyrics, instrumental)
        return {
            "track_key": track_key,
            "synced_lrc": synced_lrc,
            "plain_lyrics": plain_lyrics,
            "instrumental": instrumental,
            "fetched_at": int(time.time()),
        }

    # --- Lyrics translation (timestamp-preserving LRC + SQLite cached) ---
    async def _translate_text_chunk(self, text: str, target_lang: str = "hu") -> str:
        clean = (text or "").strip()
        if not clean:
            return ""
        # Primary: Google Translate unofficial gtx endpoint
        try:
            resp = await self._http.get(
                "https://translate.googleapis.com/translate_a/single",
                params={
                    "client": "gtx",
                    "sl": "auto",
                    "tl": target_lang,
                    "dt": "t",
                    "q": clean,
                },
                timeout=12.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list) and data and isinstance(data[0], list):
                    joined = "".join(str(seg[0]) for seg in data[0] if seg and seg[0])
                    if joined.strip():
                        return joined.strip()
        except Exception as exc:
            log.debug("Google translate chunk error: %s", exc)

        # Fallback: MyMemory API (max ~490 chars per query)
        try:
            resp = await self._http.get(
                "https://api.mymemory.translated.net/get",
                params={"q": clean[:490], "langpair": f"autodetect|{target_lang}"},
                timeout=12.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                tr = str((data.get("responseData") or {}).get("translatedText") or "").strip()
                if tr and "MYMEMORY WARNING" not in tr.upper():
                    return tr
        except Exception as exc:
            log.debug("MyMemory translate fallback error: %s", exc)

        return ""

    async def _translate_batch_strict(
        self, batch: list[str], target_lang: str = "hu"
    ) -> dict[str, str]:
        if not batch:
            return {}
        joined = "\n".join(batch)
        translated = await self._translate_text_chunk(joined, target_lang=target_lang)
        out_lines = [ln.strip() for ln in translated.splitlines() if ln.strip()]
        if len(out_lines) == len(batch):
            return dict(zip(batch, out_lines))
        if len(batch) == 1:
            return {batch[0]: out_lines[0] if out_lines else batch[0]}
        # Line count mismatch -> split smaller so every single LRC timestamp stays strictly 1:1 aligned
        step = 5 if len(batch) > 5 else 1
        result: dict[str, str] = {}
        for i in range(0, len(batch), step):
            sub = batch[i : i + step]
            result.update(await self._translate_batch_strict(sub, target_lang=target_lang))
        return result

    async def _translate_lines(self, lines: list[str], target_lang: str = "hu") -> list[str]:
        unique_lines: list[str] = []
        seen: set[str] = set()
        for ln in lines:
            s = (ln or "").strip()
            if s and s not in seen:
                seen.add(s)
                unique_lines.append(s)

        mapping: dict[str, str] = {}
        chunk: list[str] = []
        chunk_len = 0
        for s in unique_lines:
            add_len = len(s) + 1
            if chunk and (len(chunk) >= 25 or chunk_len + add_len > 1400):
                mapping.update(await self._translate_batch_strict(chunk, target_lang=target_lang))
                chunk = []
                chunk_len = 0
            chunk.append(s)
            chunk_len += add_len
        if chunk:
            mapping.update(await self._translate_batch_strict(chunk, target_lang=target_lang))

        out: list[str] = []
        for ln in lines:
            s = (ln or "").strip()
            if not s:
                out.append("")
            else:
                out.append(mapping.get(s, s))
        return out

    async def _translate_lrc(self, synced_lrc: str, target_lang: str = "hu") -> str:
        if not synced_lrc:
            return ""
        ts_re = re.compile(r"^((?:\[\d{1,2}:\d{2}(?:\.\d{1,3})?\])+)\s*(.*)$")
        raw_lines = synced_lrc.splitlines()
        parsed: list[tuple[str, str, bool]] = []
        texts_to_tr: list[str] = []
        for raw in raw_lines:
            m = ts_re.match(raw.strip())
            if m:
                prefix, txt = m.group(1), m.group(2).strip()
                parsed.append((prefix, txt, True))
                if txt:
                    texts_to_tr.append(txt)
            else:
                parsed.append((raw, "", False))

        tr_texts = await self._translate_lines(texts_to_tr, target_lang=target_lang)
        tr_iter = iter(tr_texts)
        rebuilt: list[str] = []
        for prefix, txt, is_lrc in parsed:
            if not is_lrc:
                rebuilt.append(prefix)
            elif not txt:
                rebuilt.append(prefix)
            else:
                t_txt = next(tr_iter, txt)
                rebuilt.append(f"{prefix} {t_txt}")
        return "\n".join(rebuilt)

    async def translate_lyrics(
        self,
        artist: str,
        title: str,
        album: str = "",
        duration: float = 0.0,
        target_lang: str = "hu",
    ) -> dict[str, Any]:
        target = re.sub(r"[^a-zA-Z-]", "", (target_lang or "hu").lower())[:8] or "hu"
        base = await self.get_lyrics(artist, title, album=album, duration=duration)
        if base.get("instrumental") or (
            not (base.get("synced_lrc") or "").strip()
            and not (base.get("plain_lyrics") or "").strip()
        ):
            return {**base, "translated": False, "cached": False, "target_lang": target}

        tr_key = _slug_key("lyrics_tr", str(base.get("track_key") or ""), target)
        cached = await self.db.get_lyrics(tr_key)
        if cached and (time.time() - cached["fetched_at"] < CACHE_TTL_SEC):
            if (cached.get("synced_lrc") or "").strip() or (cached.get("plain_lyrics") or "").strip():
                return {
                    **cached,
                    "translated": True,
                    "cached": True,
                    "target_lang": target,
                }

        orig_synced = (base.get("synced_lrc") or "").strip()
        orig_plain = (base.get("plain_lyrics") or "").strip()
        tr_synced = await self._translate_lrc(orig_synced, target_lang=target) if orig_synced else ""
        if orig_plain:
            plain_lines = orig_plain.splitlines()
            tr_plain_lines = await self._translate_lines(plain_lines, target_lang=target)
            tr_plain = "\n".join(tr_plain_lines).strip()
        elif tr_synced:
            tr_plain = ""
        else:
            tr_plain = ""

        # Check whether translation actually changed anything meaningful
        did_translate = bool(
            (tr_synced and tr_synced != orig_synced)
            or (tr_plain and tr_plain != orig_plain)
        )
        if did_translate:
            await self.db.save_lyrics(tr_key, tr_synced, tr_plain, False)

        return {
            "track_key": tr_key,
            "synced_lrc": tr_synced or orig_synced,
            "plain_lyrics": tr_plain or orig_plain,
            "instrumental": False,
            "translated": did_translate,
            "cached": False,
            "target_lang": target,
            "fetched_at": int(time.time()),
        }

    # --- Track-specific metadata (Wikipedia full extract + infobox + MusicBrainz + Deezer BPM) ---
    async def _wikipedia_track_article(
        self, artist: str, title: str, album: str, lang: str
    ) -> dict[str, Any] | None:
        song_words = {
            "hu": "dal",
            "en": "song",
            "de": "Lied",
            "es": "canción",
            "ru": "песня",
            "pl": "piosenka",
        }
        queries: list[str] = [
            f'"{title}" {artist}',
            f"{title} {artist} {song_words.get(lang, 'song')}",
        ]
        if len(title.strip()) >= 8:
            queries.append(title.strip())

        artist_norm = _normalize_match_text(artist)
        album_norm = _normalize_match_text(album) if album else ""
        title_norm = _normalize_match_text(title)
        same_title_artist = bool(title_norm and artist_norm and title_norm == artist_norm)
        same_title_album = bool(title_norm and album_norm and title_norm == album_norm)

        good_disambigs = (
            "(song)",
            "(composition)",
            "(instrumental)",
            "(single)",
            "(dal)",
            "(lied)",
            "(canción)",
            "(cancion)",
            "(песня)",
            "(композиция)",
            "(piosenka)",
            "(utwór)",
            "song)",
            "composition)",
            "dal)",
        )
        bad_disambigs = (
            "(album)",
            "(nagylemez)",
            "(film)",
            "(tour)",
            "(turné)",
            "(disambiguation)",
            "discography",
            "diszkográfia",
            "(band)",
            "(együttes)",
            "(video)",
            "(dvd)",
            "(ep)",
            "(soundtrack)",
        )

        seen_titles: set[str] = set()
        candidates: list[tuple[int, str]] = []

        for q in queries:
            try:
                sr = await self._http.get(
                    f"https://{lang}.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": q,
                        "srlimit": 6,
                        "format": "json",
                    },
                )
                if sr.status_code != 200:
                    continue
                hits = sr.json().get("query", {}).get("search", [])
            except Exception as exc:
                log.debug("Wikipedia track search failed (%s/%s): %s", lang, q, exc)
                continue

            for h in hits:
                hit_title = str(h.get("title", "")).strip()
                if not hit_title or hit_title in seen_titles:
                    continue
                seen_titles.add(hit_title)

                if not _text_matches(title, hit_title):
                    continue
                ht_norm = _normalize_match_text(hit_title)
                ht_low = hit_title.lower()

                has_good = any(g in ht_low for g in good_disambigs)
                has_bad = any(b in ht_low for b in bad_disambigs)

                # Reject artist article unless self-titled track
                if not same_title_artist and artist_norm and ht_norm == artist_norm and not has_good:
                    continue
                # Reject album article unless title-track with explicit song disambiguator
                if not same_title_album and album_norm and ht_norm == album_norm and not has_good:
                    continue
                if has_bad and not has_good:
                    continue

                score = 6 if ht_norm == title_norm else 2
                if has_good:
                    score += 5
                if artist_norm and artist_norm in ht_low:
                    score += 4
                if has_bad:
                    score -= 6
                # Prefer clean song article over generic disambiguation/list pages
                if ht_low.startswith("list of "):
                    continue
                candidates.append((score, hit_title))

            # If we already have a strong exact/song match, avoid extra search calls
            if candidates and max(s for s, _ in candidates) >= 6:
                break

        candidates.sort(key=lambda x: x[0], reverse=True)
        for _score, hit_title in candidates[:3]:
            try:
                # Omit exchars so Wikimedia returns full extract (including Composition/Recording/Personnel)
                resp = await self._http.get(
                    f"https://{lang}.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "prop": "extracts|revisions",
                        "explaintext": 1,
                        "rvprop": "content",
                        "rvslots": "main",
                        "rvsection": 0,
                        "redirects": 1,
                        "titles": hit_title,
                        "format": "json",
                    },
                )
                if resp.status_code != 200:
                    continue
                pages = resp.json().get("query", {}).get("pages", {})
                for pid, page in pages.items():
                    if str(pid) == "-1":
                        continue
                    ext = str(page.get("extract") or "").strip()
                    if len(ext) < 80:
                        continue
                    head_norm = _normalize_match_text(ext[:2500])
                    if artist_norm and len(artist_norm) >= 3 and artist_norm not in head_norm:
                        continue
                    # Reject accidental album pages whose lead calls it a studio album instead of a song/track
                    lead_low = ext[:420].lower()
                    if (
                        "is a studio album" in lead_low
                        or "is the debut studio album" in lead_low
                        or "stúdióalbuma" in lead_low
                        or "koncepcióalbuma" in lead_low
                        or "nagylemeze" in lead_low
                    ) and not any(g in hit_title.lower() for g in good_disambigs):
                        continue

                    wikitext = ""
                    revs = page.get("revisions", [])
                    if revs:
                        wikitext = str(
                            (revs[0].get("slots", {}) or {}).get("main", {}).get("*") or ""
                        )

                    infobox = _parse_song_infobox(wikitext)
                    summary = _build_track_summary(ext, max_paragraphs=3, max_chars=1150)
                    facts = _extract_musical_facts(ext)
                    personnel = _extract_wiki_personnel(ext)
                    return {
                        "lang": lang,
                        "title": str(page.get("title") or hit_title),
                        "summary": summary,
                        "summary_source": f"Wikipedia ({lang.upper()})",
                        "recording_date": infobox.get("recording_date") or facts.get("recording_date") or "",
                        "studio": infobox.get("studio") or facts.get("studio") or "",
                        "musical_key": facts.get("musical_key") or "",
                        "chords": facts.get("chords") or "",
                        "bpm": facts.get("bpm") or "",
                        "writers": infobox.get("writers") or [],
                        "musicians": personnel,
                        "genres": infobox.get("genres") or [],
                    }
            except Exception as exc:
                log.debug("Wikipedia track fetch failed (%s/%s): %s", lang, hit_title, exc)
        return None

    async def _fetch_mb_recording_facts(
        self, artist: str, title: str, album: str
    ) -> dict[str, Any]:
        out: dict[str, Any] = {
            "mbid": "",
            "recording_date": "",
            "studio": "",
            "writers": [],
            "musicians": [],
            "genres": [],
        }
        mb_data = await self._mb_get(
            "https://musicbrainz.org/ws/2/recording",
            {
                "query": f'recording:"{title}" AND artist:"{artist}"',
                "fmt": "json",
                "limit": 8,
            },
        )
        recs = (mb_data or {}).get("recordings", [])
        if not recs:
            return out

        exp_title_norm = _normalize_match_text(title)
        exp_album_norm = _normalize_match_text(album) if album else ""

        best_rec = None
        best_score = -99
        for rec in recs:
            rec_title = str(rec.get("title", ""))
            if not _text_matches(title, rec_title):
                continue
            score = 5 if _normalize_match_text(rec_title) == exp_title_norm else 2
            score += _variant_penalty(title, rec_title)
            if exp_album_norm:
                for rel_item in rec.get("releases", []) or []:
                    if _text_matches(album, str(rel_item.get("title", ""))):
                        score += 5
                        break
            frd = str(rec.get("first-release-date") or "")
            if len(frd) >= 4 and frd[:4].isdigit():
                # Slight tie-break preference for original earlier studio recording
                score += max(0, (2030 - int(frd[:4])) // 25)
            if score > best_score:
                best_score = score
                best_rec = rec

        if not best_rec:
            return out

        mbid = str(best_rec.get("id") or "")
        if not mbid:
            return out
        out["mbid"] = mbid

        detail = await self._mb_get(
            f"https://musicbrainz.org/ws/2/recording/{mbid}",
            {
                "inc": "artist-rels+work-rels+work-level-rels+place-rels+tags",
                "fmt": "json",
            },
        )
        if not detail:
            return out

        writers: list[str] = []
        musicians: list[dict[str, str]] = []
        seen_mus: set[str] = set()
        seen_wr: set[str] = set()

        for rel in detail.get("relations", []) or []:
            rtype = str(rel.get("type") or "").lower()
            attrs = [str(a) for a in (rel.get("attributes") or []) if a]
            if rel.get("artist"):
                aname = str(rel["artist"].get("name") or "").strip()
                if aname and rtype in ("instrument", "vocal", "performer", "producer"):
                    role = ", ".join(attrs) if attrs else rtype.title()
                    key = aname.lower()
                    if key not in seen_mus:
                        seen_mus.add(key)
                        musicians.append({"name": aname, "role": role})
            if rel.get("place"):
                pname = str(rel["place"].get("name") or "").strip()
                if pname and "recorded" in rtype:
                    if not out["studio"]:
                        out["studio"] = pname
                    begin = str(rel.get("begin") or "")
                    end = str(rel.get("end") or "")
                    if begin and not out["recording_date"]:
                        out["recording_date"] = f"{begin} – {end}" if (end and end != begin) else begin
            if rel.get("work"):
                for wrel in rel["work"].get("relations", []) or []:
                    wrtype = str(wrel.get("type") or "").lower()
                    wname = str((wrel.get("artist") or {}).get("name") or "").strip()
                    if wname and wrtype in ("composer", "lyricist", "writer"):
                        if wname.lower() not in seen_wr:
                            seen_wr.add(wname.lower())
                            writers.append(wname)

        if not out["recording_date"]:
            frd = str(detail.get("first-release-date") or best_rec.get("first-release-date") or "")
            if frd:
                out["recording_date"] = frd

        tags = detail.get("tags", []) or []
        out["genres"] = [
            str(t["name"]).title()
            for t in sorted(tags, key=lambda x: x.get("count", 0), reverse=True)[:5]
            if t.get("name")
        ]
        out["writers"] = writers[:6]
        out["musicians"] = musicians[:12]
        return out

    async def _fetch_deezer_bpm(self, artist: str, title: str) -> str:
        try:
            resp = await self._http.get(
                "https://api.deezer.com/search/track",
                params={"q": f'artist:"{artist}" track:"{title}"', "limit": 3},
            )
            if resp.status_code != 200:
                return ""
            items = resp.json().get("data", []) or []
            for item in items:
                it_title = str(item.get("title") or "")
                it_artist = str((item.get("artist") or {}).get("name") or "")
                if not (_text_matches(title, it_title) and _text_matches(artist, it_artist)):
                    continue
                tid = item.get("id")
                if not tid:
                    continue
                tr_resp = await self._http.get(f"https://api.deezer.com/track/{tid}")
                if tr_resp.status_code != 200:
                    continue
                bpm_val = float(tr_resp.json().get("bpm") or 0)
                if bpm_val > 0:
                    return f"{int(round(bpm_val))} BPM"
        except Exception as exc:
            log.debug("Deezer BPM lookup error for %s - %s: %s", artist, title, exc)
        return ""

    async def get_track_metadata(
        self,
        artist: str,
        title: str,
        album: str = "",
        lang: str = "hu",
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        supported = {"hu", "en", "de", "es", "ru", "pl"}
        norm_lang = (lang or "hu").strip().lower()[:2]
        if norm_lang not in supported:
            norm_lang = "hu"

        clean_artist = (artist or "").strip()
        clean_title = (title or "").strip()
        clean_album = (album or "").strip()
        track_key = _slug_key("track", clean_artist, clean_title, norm_lang)

        result: dict[str, Any] = {
            "track_key": track_key,
            "artist": clean_artist,
            "title": clean_title,
            "album": clean_album,
            "lang": norm_lang,
            "mbid": "",
            "summary": "",
            "summary_source": "",
            "recording_date": "",
            "studio": "",
            "musical_key": "",
            "chords": "",
            "bpm": "",
            "writers": [],
            "musicians": [],
            "genres": [],
        }

        if not clean_artist or not clean_title or clean_artist == "Ismeretlen előadó":
            return result

        lock = self._track_locks.setdefault(track_key, asyncio.Lock())
        async with lock:
            if not force_refresh:
                cached = await self.db.get_track_metadata(track_key)
                if cached:
                    has_content = bool(
                        cached.get("summary")
                        or cached.get("musical_key")
                        or cached.get("chords")
                        or cached.get("bpm")
                        or cached.get("musicians")
                        or cached.get("writers")
                    )
                    ttl = CACHE_TTL_SEC if has_content else 86400
                    if time.time() - cached["fetched_at"] < ttl:
                        return cached

            # 1. Wikipedia track article (preferred UI language, fallback EN)
            lookup_artist = _lookup_artist_name(clean_artist)
            wiki = await self._wikipedia_track_article(lookup_artist, clean_title, clean_album, norm_lang)
            wiki_en: dict[str, Any] | None = None

            if wiki is None and norm_lang != "en":
                wiki_en = await self._wikipedia_track_article(lookup_artist, clean_title, clean_album, "en")
                wiki = wiki_en

            if wiki:
                result["summary"] = wiki.get("summary", "")
                result["summary_source"] = wiki.get("summary_source", "")
                result["recording_date"] = wiki.get("recording_date", "")
                result["studio"] = wiki.get("studio", "")
                result["musical_key"] = wiki.get("musical_key", "")
                result["chords"] = wiki.get("chords", "")
                result["bpm"] = wiki.get("bpm", "")
                result["writers"] = list(wiki.get("writers") or [])
                result["musicians"] = list(wiki.get("musicians") or [])
                result["genres"] = list(wiki.get("genres") or [])

            # 2. If localized wiki lacked structured facts, enrich from EN wiki (keep localized summary!)
            if (
                wiki
                and wiki.get("lang") != "en"
                and norm_lang != "en"
                and not all(
                    [
                        result["musical_key"],
                        result["chords"],
                        result["bpm"],
                        result["studio"],
                        result["musicians"],
                    ]
                )
            ):
                if wiki_en is None:
                    wiki_en = await self._wikipedia_track_article(
                        lookup_artist, clean_title, clean_album, "en"
                    )
                if wiki_en:
                    for field in ("recording_date", "studio", "musical_key", "chords", "bpm"):
                        if not result[field] and wiki_en.get(field):
                            result[field] = wiki_en[field]
                    if not result["writers"] and wiki_en.get("writers"):
                        result["writers"] = list(wiki_en["writers"])
                    if not result["musicians"] and wiki_en.get("musicians"):
                        result["musicians"] = list(wiki_en["musicians"])
                    if not result["genres"] and wiki_en.get("genres"):
                        result["genres"] = list(wiki_en["genres"])

            # 3. Enrich missing structured credits/studio/date/genres from MusicBrainz
            if not (result["musicians"] and result["writers"] and result["studio"] and result["recording_date"]):
                mb = await self._fetch_mb_recording_facts(lookup_artist, clean_title, clean_album)
                if mb.get("mbid"):
                    result["mbid"] = mb["mbid"]
                if not result["recording_date"] and mb.get("recording_date"):
                    result["recording_date"] = mb["recording_date"]
                if not result["studio"] and mb.get("studio"):
                    result["studio"] = mb["studio"]
                if not result["writers"] and mb.get("writers"):
                    result["writers"] = mb["writers"]
                if not result["musicians"] and mb.get("musicians"):
                    result["musicians"] = mb["musicians"]
                if not result["genres"] and mb.get("genres"):
                    result["genres"] = mb["genres"]

            # 4. Enrich missing BPM from Deezer
            if not result["bpm"]:
                bpm = await self._fetch_deezer_bpm(lookup_artist, clean_title)
                if bpm:
                    result["bpm"] = bpm

            # 5. Deduplicate and cap lists cleanly
            dedup_writers: list[str] = []
            seen_w: set[str] = set()
            for w in result["writers"]:
                wc = str(w).strip()
                if wc and wc.lower() not in seen_w:
                    seen_w.add(wc.lower())
                    dedup_writers.append(wc)
            result["writers"] = dedup_writers[:6]

            dedup_musicians: list[dict[str, str]] = []
            seen_m: set[str] = set()
            for m in result["musicians"]:
                if not isinstance(m, dict):
                    continue
                name = str(m.get("name") or "").strip()
                role = str(m.get("role") or "").strip()
                if name and name.lower() not in seen_m:
                    seen_m.add(name.lower())
                    dedup_musicians.append({"name": name, "role": role})
            result["musicians"] = dedup_musicians[:12]

            dedup_genres: list[str] = []
            seen_g: set[str] = set()
            for g in result["genres"]:
                gc = str(g).strip()
                if gc and gc.lower() not in seen_g:
                    seen_g.add(gc.lower())
                    dedup_genres.append(gc)
            result["genres"] = dedup_genres[:5]

            await self.db.save_track_metadata(result)
            result["fetched_at"] = int(time.time())
            return result

    async def verify_same_artist_online(
        self,
        artist_a: str,
        albums_a: list[str],
        artist_b: str,
        albums_b: list[str],
        track_count_a: int = 0,
        track_count_b: int = 0,
    ) -> dict[str, Any]:
        """Verify online via album catalogs (Deezer, iTunes, MusicBrainz) whether two near-duplicate artist names are the same artist."""

        def _prep_albums(raw_list: list[str]) -> list[str]:
            seen: set[str] = set()
            specific: list[str] = []
            generic: list[str] = []
            for raw in raw_list:
                cleaned = _BRACKET_RE.sub(" ", str(raw or "")).strip()
                cleaned = re.sub(r"\s+", " ", cleaned)
                if not cleaned or cleaned.lower() == "ismeretlen album":
                    continue
                norm = _normalize_match_text(cleaned)
                if not norm or norm in seen:
                    continue
                seen.add(norm)
                if norm in _GENERIC_ALBUM_TITLES:
                    generic.append(cleaned)
                else:
                    specific.append(cleaned)
            return (specific + generic)[:3]

        def _album_hit_accepted(
            side_artist: str, queried_alb: str, cand_artist: str, cand_album: str
        ) -> bool:
            if not _text_matches(queried_alb, cand_album):
                return False
            if _text_matches(side_artist, cand_artist):
                return True
            if (
                SequenceMatcher(
                    None, _artist_skeleton(side_artist), _artist_skeleton(cand_artist)
                ).ratio()
                >= 0.65
            ):
                return True
            qnorm = _normalize_match_text(queried_alb)
            if qnorm not in _GENERIC_ALBUM_TITLES and len(qnorm) >= 6:
                return True
            return False

        albs_a = _prep_albums(albums_a)
        albs_b = _prep_albums(albums_b)
        if not albs_a or not albs_b:
            return {
                "same_artist": False,
                "canonical_name": "",
                "source": "",
                "confidence": "unverified",
            }

        la_a = _lookup_artist_name(artist_a)
        la_b = _lookup_artist_name(artist_b)
        saw_disjoint = False
        last_disjoint_src = ""
        found_both_in_fast = False

        async def _check_deezer() -> tuple[dict[str, str], dict[str, str]]:
            map_a: dict[str, str] = {}
            map_b: dict[str, str] = {}
            for side_artist, la, albs, target in (
                (artist_a, la_a, albs_a, map_a),
                (artist_b, la_b, albs_b, map_b),
            ):
                for alb in albs:
                    try:
                        resp = await self._http.get(
                            "https://api.deezer.com/search/album",
                            params={"q": f"{la} {alb}", "limit": 6},
                            timeout=httpx.Timeout(8.0, connect=4.0),
                        )
                        if resp.status_code != 200:
                            continue
                        for item in resp.json().get("data", []):
                            cand_alb = str(item.get("title") or "")
                            ar = item.get("artist") or {}
                            cand_art = str(ar.get("name") or "")
                            aid = str(ar.get("id") or "")
                            if aid and _album_hit_accepted(side_artist, alb, cand_art, cand_alb):
                                target.setdefault(aid, cand_art)
                    except Exception as exc:
                        log.debug("Artist verify Deezer error (%s - %s): %s", la, alb, exc)
            return map_a, map_b

        async def _check_itunes() -> tuple[dict[str, str], dict[str, str]]:
            map_a: dict[str, str] = {}
            map_b: dict[str, str] = {}
            for side_artist, la, albs, target in (
                (artist_a, la_a, albs_a, map_a),
                (artist_b, la_b, albs_b, map_b),
            ):
                for alb in albs:
                    try:
                        resp = await self._http.get(
                            "https://itunes.apple.com/search",
                            params={"term": f"{la} {alb}", "entity": "album", "limit": 6},
                            timeout=httpx.Timeout(8.0, connect=4.0),
                        )
                        if resp.status_code != 200:
                            continue
                        for item in resp.json().get("results", []):
                            cand_alb = str(item.get("collectionName") or "")
                            cand_art = str(item.get("artistName") or "")
                            aid = str(item.get("artistId") or "")
                            if aid and _album_hit_accepted(side_artist, alb, cand_art, cand_alb):
                                target.setdefault(aid, cand_art)
                    except Exception as exc:
                        log.debug("Artist verify iTunes error (%s - %s): %s", la, alb, exc)
            return map_a, map_b

        async def _check_mb() -> tuple[dict[str, str], dict[str, str]]:
            map_a: dict[str, str] = {}
            map_b: dict[str, str] = {}
            for side_artist, la, albs, target in (
                (artist_a, la_a, albs_a[:2], map_a),
                (artist_b, la_b, albs_b[:2], map_b),
            ):
                for alb in albs:
                    data = await self._mb_get(
                        "https://musicbrainz.org/ws/2/release-group/",
                        {
                            "query": f'releasegroup:"{alb}" AND artist:"{la}"',
                            "fmt": "json",
                            "limit": 5,
                        },
                    )
                    for rg in (data or {}).get("release-groups", []):
                        cand_alb = str(rg.get("title") or "")
                        for ac in rg.get("artist-credit") or []:
                            if not isinstance(ac, dict):
                                continue
                            ar = ac.get("artist") or {}
                            aid = str(ar.get("id") or "")
                            cand_art = str(ar.get("name") or ac.get("name") or "")
                            if aid and _album_hit_accepted(side_artist, alb, cand_art, cand_alb):
                                target.setdefault(aid, cand_art)
            return map_a, map_b

        for src_name, checker in (
            ("Deezer", _check_deezer),
            ("iTunes", _check_itunes),
        ):
            map_a, map_b = await checker()
            shared = set(map_a.keys()) & set(map_b.keys())
            if shared:
                shared_id = sorted(shared)[0]
                api_can = map_a.get(shared_id) or map_b.get(shared_id) or ""
                canonical = choose_canonical_artist_name(
                    artist_a, artist_b, track_count_a, track_count_b, api_canonical=api_can
                )
                return {
                    "same_artist": True,
                    "canonical_name": canonical,
                    "source": src_name,
                    "confidence": "album_id_match",
                }
            if map_a and map_b:
                found_both_in_fast = True
                saw_disjoint = True
                last_disjoint_src = src_name

        if not found_both_in_fast:
            map_a, map_b = await _check_mb()
            shared = set(map_a.keys()) & set(map_b.keys())
            if shared:
                shared_id = sorted(shared)[0]
                api_can = map_a.get(shared_id) or map_b.get(shared_id) or ""
                canonical = choose_canonical_artist_name(
                    artist_a, artist_b, track_count_a, track_count_b, api_canonical=api_can
                )
                return {
                    "same_artist": True,
                    "canonical_name": canonical,
                    "source": "MusicBrainz",
                    "confidence": "album_id_match",
                }
            if map_a and map_b:
                saw_disjoint = True
                last_disjoint_src = "MusicBrainz"

        if saw_disjoint:
            return {
                "same_artist": False,
                "canonical_name": "",
                "source": last_disjoint_src,
                "confidence": "distinct_artist_ids",
            }
        return {
            "same_artist": False,
            "canonical_name": "",
            "source": "",
            "confidence": "unverified",
        }
