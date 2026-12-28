from __future__ import annotations

import hashlib
import logging
import mimetypes
import secrets
from pathlib import Path
from typing import Any

log = logging.getLogger("purestream.booklet")

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
PRIMARY_COVER_NAMES = {"cover", "folder", "front", "albumart", "album"}


def _pdf_escape(text: str) -> str:
    safe = text.encode("latin-1", "replace").decode("latin-1")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_simple_pdf(title: str, subtitle: str, lines: list[str]) -> bytes:
    """Build a valid minimal single-page PDF booklet with zero external dependencies."""
    ops = [
        "BT",
        "/F1 20 Tf",
        "54 760 Td",
        f"({_pdf_escape(title)}) Tj",
        "/F1 12 Tf",
        "0 -26 Td",
        f"({_pdf_escape(subtitle)}) Tj",
        "0 -28 Td",
        "/F1 11 Tf",
    ]
    for line in lines[:34]:
        ops.append(f"({_pdf_escape(line[:92])}) Tj")
        ops.append("0 -18 Td")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1", "replace")

    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        f"5 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream\nendobj\n",
    ]

    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buf)


def build_demo_scan_svg(artist: str, album: str, label: str) -> bytes:
    h = int(hashlib.md5(f"{artist}:{album}:{label}".encode("utf-8")).hexdigest()[:6], 16)
    hue = h % 360
    hue2 = (hue + 48) % 360
    is_disc = "disc" in label.lower() or "cd" in label.lower()
    if is_disc:
        inner = f"""
  <circle cx="400" cy="300" r="215" fill="url(#g)" stroke="rgba(255,255,255,0.22)" stroke-width="4"/>
  <circle cx="400" cy="300" r="182" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="2"/>
  <circle cx="400" cy="300" r="68" fill="#121215" stroke="rgba(255,255,255,0.28)" stroke-width="3"/>
  <circle cx="400" cy="300" r="32" fill="#08080a" stroke="rgba(255,255,255,0.22)" stroke-width="2"/>
  <text x="400" y="185" text-anchor="middle" font-family="system-ui,sans-serif" font-size="28" font-weight="700" fill="#f7f4ec">{album[:28]}</text>
  <text x="400" y="425" text-anchor="middle" font-family="system-ui,sans-serif" font-size="18" fill="rgba(247,244,236,0.78)">{artist[:32]} • {label}</text>
"""
    else:
        inner = f"""
  <rect x="90" y="60" width="620" height="480" rx="18" fill="url(#g)" stroke="rgba(255,255,255,0.18)" stroke-width="2"/>
  <text x="400" y="140" text-anchor="middle" font-family="system-ui,sans-serif" font-size="26" font-weight="700" fill="#f7f4ec">{album[:30]}</text>
  <text x="400" y="176" text-anchor="middle" font-family="system-ui,sans-serif" font-size="16" fill="rgba(247,244,236,0.72)">{artist[:32]}</text>
  <line x1="160" y1="210" x2="640" y2="210" stroke="rgba(255,255,255,0.2)"/>
  <text x="400" y="290" text-anchor="middle" font-family="monospace" font-size="15" fill="rgba(247,244,236,0.75)">{label.upper()} • ARCHIVAL SCAN</text>
  <text x="400" y="328" text-anchor="middle" font-family="monospace" font-size="13" fill="rgba(247,244,236,0.55)">Mastered for PureStream Bit-Perfect Playback</text>
  <text x="400" y="492" text-anchor="middle" font-family="monospace" font-size="11" fill="rgba(247,244,236,0.45)">DIGITAL LINER NOTES &amp; ARTWORK PREVIEW</text>
"""
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="hsl({hue}, 32%, 22%)"/>
      <stop offset="100%" stop-color="hsl({hue2}, 36%, 10%)"/>
    </linearGradient>
  </defs>
  <rect width="800" height="600" fill="#0d0e11"/>
  {inner}
</svg>"""
    return svg.encode("utf-8")


class BookletService:
    """Safely discovers and serves album PDF booklets and extra artwork scans."""

    def __init__(self, music_dir: Path, demo_mode: bool = False) -> None:
        self.music_dir = music_dir
        self.demo_mode = demo_mode
        self._tokens: dict[str, dict[str, Any]] = {}

    def _register_token(self, entry: dict[str, Any]) -> str:
        token = secrets.token_urlsafe(16)
        self._tokens[token] = entry
        if len(self._tokens) > 400:
            oldest_key = next(iter(self._tokens))
            del self._tokens[oldest_key]
        return token

    def _safe_album_dir(self, sample_file: str) -> Path | None:
        if not sample_file or sample_file.startswith(("airplay://", "http://", "https://")):
            return None
        try:
            root = self.music_dir.resolve()
            if not root.exists():
                return None
            cand = Path(sample_file)
            full = cand.resolve() if cand.is_absolute() else (root / cand).resolve()
            if root not in full.parents and full != root:
                return None
            album_dir = full.parent if full.is_file() else full
            if album_dir.exists() and album_dir.is_dir() and (root in album_dir.parents or album_dir == root):
                return album_dir
        except Exception:
            return None
        return None

    def get_album_extras(
        self, artist: str, album: str, sample_file: str = ""
    ) -> dict[str, Any]:
        pdfs: list[dict[str, str]] = []
        images: list[dict[str, str]] = []

        album_dir = self._safe_album_dir(sample_file)
        if album_dir is not None:
            search_dirs = [album_dir]
            for sub in ("scans", "artwork", "booklet", "covers"):
                sp = album_dir / sub
                if sp.exists() and sp.is_dir():
                    search_dirs.append(sp)
            for sdir in search_dirs:
                for f in sorted(sdir.iterdir()):
                    if not f.is_file():
                        continue
                    ext = f.suffix.lower()
                    if ext == ".pdf":
                        tok = self._register_token({"kind": "file", "path": f, "mime": "application/pdf"})
                        pdfs.append(
                            {
                                "name": f.name,
                                "token": tok,
                                "url": f"/api/album/extras/file?token={tok}",
                            }
                        )
                    elif ext in IMAGE_EXTS:
                        if sdir == album_dir and f.stem.lower() in PRIMARY_COVER_NAMES:
                            continue
                        mime = mimetypes.guess_type(f.name)[0] or "image/jpeg"
                        tok = self._register_token({"kind": "file", "path": f, "mime": mime})
                        images.append(
                            {
                                "name": f.name,
                                "token": tok,
                                "url": f"/api/album/extras/file?token={tok}",
                            }
                        )

        if not pdfs and not images and self.demo_mode and album:
            pdf_tok = self._register_token(
                {
                    "kind": "demo_pdf",
                    "artist": artist or "PureStream",
                    "album": album,
                }
            )
            pdfs.append(
                {
                    "name": f"{album} — Digital Booklet.pdf",
                    "token": pdf_tok,
                    "url": f"/api/album/extras/file?token={pdf_tok}",
                }
            )
            for scan_label in ("Back Cover", "Disc"):
                img_tok = self._register_token(
                    {
                        "kind": "demo_svg",
                        "artist": artist or "PureStream",
                        "album": album,
                        "label": scan_label,
                    }
                )
                images.append(
                    {
                        "name": f"{scan_label}.svg",
                        "token": img_tok,
                        "url": f"/api/album/extras/file?token={img_tok}",
                    }
                )

        return {
            "artist": artist,
            "album": album,
            "pdfs": pdfs[:12],
            "images": images[:24],
            "has_extras": bool(pdfs or images),
            "demo_virtual": bool(self.demo_mode and album_dir is None and (pdfs or images)),
        }

    def get_extra_bytes(self, token: str) -> tuple[bytes, str, str] | None:
        entry = self._tokens.get(token)
        if not entry:
            return None
        kind = entry.get("kind")
        if kind == "file":
            p: Path = entry["path"]
            try:
                root = self.music_dir.resolve()
                rp = p.resolve()
                if root not in rp.parents or not rp.exists():
                    return None
                return rp.read_bytes(), str(entry["mime"]), rp.name
            except Exception:
                return None
        if kind == "demo_pdf":
            artist = str(entry.get("artist") or "")
            album = str(entry.get("album") or "")
            data = build_simple_pdf(
                title=album,
                subtitle=f"{artist}  |  PureStream Digital Liner Notes (Demo)",
                lines=[
                    "This preview PDF simulates a real booklet.pdf file stored inside your",
                    "album folder on the NAS. When you copy booklet.pdf, cover.pdf, Back.jpg,",
                    "or a scans/ subfolder next to your FLAC files, PureStream automatically",
                    "detects them and displays a Booklet button right inside the player.",
                    "",
                    "Playback Architecture:",
                    "  Source:   Lossless FLAC (Bit-Perfect, no resampling)",
                    "  Hardware: Raspberry Pi 3B+ -> Ian Canada TransportPi Digi",
                    "  Power:    Ian Canada UcPi Ultracapacitor PSU",
                    "",
                    "Tip: On real NAS shares, PDF files open inline inside the browser",
                    "and can also be zoomed or opened in a dedicated tab on iPhone/iPad.",
                ],
            )
            return data, "application/pdf", f"{album}.pdf"
        if kind == "demo_svg":
            data = build_demo_scan_svg(
                str(entry.get("artist") or ""),
                str(entry.get("album") or ""),
                str(entry.get("label") or "Scan"),
            )
            return data, "image/svg+xml", f"{entry.get('label', 'scan')}.svg"
        return None
