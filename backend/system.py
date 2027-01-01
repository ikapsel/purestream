from __future__ import annotations

import asyncio
import logging
import os
import platform
import re
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

log = logging.getLogger("purestream.system")


def _read_text(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="ignore").strip()
    except Exception:
        return ""


def get_cpu_temp_c() -> float | None:
    raw = _read_text("/sys/class/thermal/thermal_zone0/temp")
    if raw.isdigit():
        return round(int(raw) / 1000.0, 1)
    return None


def get_memory_info() -> dict[str, Any]:
    meminfo = _read_text("/proc/meminfo")
    if meminfo:
        kv: dict[str, int] = {}
        for line in meminfo.splitlines():
            m = re.match(r"^(\w+):\s+(\d+)\s+kB", line)
            if m:
                kv[m.group(1)] = int(m.group(2))
        total = kv.get("MemTotal", 0)
        avail = kv.get("MemAvailable", kv.get("MemFree", 0))
        used = max(0, total - avail)
        return {
            "total_mb": round(total / 1024, 1),
            "used_mb": round(used / 1024, 1),
            "available_mb": round(avail / 1024, 1),
            "used_percent": round((used / total) * 100, 1) if total else 0.0,
        }
    return {"total_mb": 0, "used_mb": 0, "available_mb": 0, "used_percent": 0.0}


def get_uptime_sec() -> int:
    raw = _read_text("/proc/uptime")
    if raw:
        try:
            return int(float(raw.split()[0]))
        except Exception:
            pass
    return 0


AUDIO_OUTPUT_PROFILES: list[dict[str, Any]] = [
    {
        "id": "allo-digione",
        "name": "Ian Canada TransportPi Digi / Allo DigiOne",
        "short_name": "TransportPi Digi",
        "dtoverlay": "allo-digione",
        "default_alsa": "hw:CARD=sndallodigione,DEV=0",
        "card_match": ["sndallodigione", "digione", "wm8804"],
        "bit_perfect": True,
        "camilla_format": "S24LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "allo-boss",
        "name": "Allo Boss DAC",
        "short_name": "Allo Boss DAC",
        "dtoverlay": "allo-boss-dac-pcm512x-audio",
        "default_alsa": "hw:CARD=BossDAC,DEV=0",
        "card_match": ["bossdac", "boss"],
        "bit_perfect": True,
        "camilla_format": "S32LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "allo-boss2",
        "name": "Allo Boss2 DAC",
        "short_name": "Allo Boss2 DAC",
        "dtoverlay": "allo-boss2-dac-audio",
        "default_alsa": "hw:CARD=Boss2,DEV=0",
        "card_match": ["boss2"],
        "bit_perfect": True,
        "camilla_format": "S32LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "allo-piano",
        "name": "Allo Piano DAC",
        "short_name": "Allo Piano DAC",
        "dtoverlay": "allo-piano-dac-pcm512x-audio",
        "default_alsa": "hw:CARD=PianoDAC,DEV=0",
        "card_match": ["piano"],
        "bit_perfect": True,
        "camilla_format": "S32LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "allo-katana",
        "name": "Allo Katana DAC",
        "short_name": "Allo Katana DAC",
        "dtoverlay": "allo-katana-dac-audio",
        "default_alsa": "hw:CARD=Katana,DEV=0",
        "card_match": ["katana"],
        "bit_perfect": True,
        "camilla_format": "S32LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "hifiberry-dac",
        "name": "HiFiBerry DAC / Zero / Generic I2S (PCM5102A)",
        "short_name": "HiFiBerry DAC",
        "dtoverlay": "hifiberry-dac",
        "default_alsa": "hw:CARD=sndrpihifiberry,DEV=0",
        "card_match": ["hifiberry"],
        "bit_perfect": True,
        "camilla_format": "S32LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "hifiberry-dacplus",
        "name": "HiFiBerry DAC+ / DAC+ Pro / Amp2",
        "short_name": "HiFiBerry DAC+",
        "dtoverlay": "hifiberry-dacplus",
        "default_alsa": "hw:CARD=sndrpihifiberry,DEV=0",
        "card_match": ["hifiberry"],
        "bit_perfect": True,
        "camilla_format": "S32LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "hifiberry-dacplushd",
        "name": "HiFiBerry DAC2 HD",
        "short_name": "HiFiBerry DAC2 HD",
        "dtoverlay": "hifiberry-dacplushd",
        "default_alsa": "hw:CARD=sndrpihifiberry,DEV=0",
        "card_match": ["hifiberry"],
        "bit_perfect": True,
        "camilla_format": "S32LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "hifiberry-digi",
        "name": "HiFiBerry Digi / Digi+",
        "short_name": "HiFiBerry Digi+",
        "dtoverlay": "hifiberry-digi",
        "default_alsa": "hw:CARD=sndrpihifiberry,DEV=0",
        "card_match": ["hifiberry"],
        "bit_perfect": True,
        "camilla_format": "S24LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "hifiberry-digi-pro",
        "name": "HiFiBerry Digi+ Pro / Digi2 Pro",
        "short_name": "HiFiBerry Digi+ Pro",
        "dtoverlay": "hifiberry-digi-pro",
        "default_alsa": "hw:CARD=sndrpihifiberry,DEV=0",
        "card_match": ["hifiberry"],
        "bit_perfect": True,
        "camilla_format": "S24LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "iqaudio-dacplus",
        "name": "IQaudio DAC+ / DAC Pro / DigiAMP+",
        "short_name": "IQaudio DAC+",
        "dtoverlay": "iqaudio-dacplus",
        "default_alsa": "hw:CARD=IQaudIODAC,DEV=0",
        "card_match": ["iqaudio"],
        "bit_perfect": True,
        "camilla_format": "S32LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "justboom-dac",
        "name": "JustBoom DAC / Amp HAT",
        "short_name": "JustBoom DAC",
        "dtoverlay": "justboom-dac",
        "default_alsa": "hw:CARD=sndrpijustboomd,DEV=0",
        "card_match": ["justboom"],
        "bit_perfect": True,
        "camilla_format": "S32LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "justboom-digi",
        "name": "JustBoom Digi HAT",
        "short_name": "JustBoom Digi",
        "dtoverlay": "justboom-digi",
        "default_alsa": "hw:CARD=sndrpijustboomd,DEV=0",
        "card_match": ["justboom"],
        "bit_perfect": True,
        "camilla_format": "S24LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "i-sabre-q2m",
        "name": "Audiophonics I-Sabre ES9028Q2M / ES9038Q2M",
        "short_name": "I-Sabre Q2M",
        "dtoverlay": "i-sabre-q2m",
        "default_alsa": "hw:CARD=ISabreQ2M,DEV=0",
        "card_match": ["isabre", "sabre"],
        "bit_perfect": True,
        "camilla_format": "S32LE",
        "dtparam_audio": "off",
        "category": "hat",
    },
    {
        "id": "usb-dac",
        "name": "USB DAC (Külső USB-s DAC)",
        "short_name": "USB DAC",
        "dtoverlay": "",
        "default_alsa": "",
        "card_match": ["usb"],
        "bit_perfect": True,
        "camilla_format": "S32LE",
        "dtparam_audio": "off",
        "category": "usb",
    },
    {
        "id": "rpi-headphones",
        "name": "Raspberry Pi beépített 3.5 mm jack (Headphones)",
        "short_name": "Pi 3.5mm Audio",
        "dtoverlay": "",
        "default_alsa": "hw:CARD=Headphones,DEV=0",
        "card_match": ["headphones", "bcm2835"],
        "bit_perfect": False,
        "camilla_format": "S16LE",
        "dtparam_audio": "on",
        "category": "builtin",
    },
    {
        "id": "rpi-hdmi",
        "name": "Raspberry Pi beépített HDMI audio",
        "short_name": "Pi HDMI Audio",
        "dtoverlay": "",
        "default_alsa": "hw:CARD=vc4hdmi,DEV=0",
        "card_match": ["vc4hdmi", "hdmi", "b1"],
        "bit_perfect": False,
        "camilla_format": "S16LE",
        "dtparam_audio": "on",
        "category": "builtin",
    },
]

_AUDIO_PROFILES_BY_ID = {p["id"]: p for p in AUDIO_OUTPUT_PROFILES}
_KNOWN_AUDIO_OVERLAYS = {p["dtoverlay"] for p in AUDIO_OUTPUT_PROFILES if p.get("dtoverlay")}
_ALSA_DEVICE_RE = re.compile(r"^(?:plug)?hw:(?:CARD=[A-Za-z0-9_.-]+,DEV=\d+|\d+,\d+)$")
_ALSA_CARD_LINE_RE = re.compile(r"^\s*(\d+)\s+\[([^\]]+)\]:\s*(\S+)\s*-\s*(.+)$")


def get_audio_profile(profile_id: str) -> dict[str, Any]:
    return dict(_AUDIO_PROFILES_BY_ID.get(str(profile_id or "").strip(), _AUDIO_PROFILES_BY_ID["allo-digione"]))


def detect_alsa_playback_cards(demo_mode: bool = False) -> list[dict[str, Any]]:
    if demo_mode or platform.system() != "Linux":
        return [
            {
                "index": 1,
                "id": "sndallodigione",
                "name": "snd_allo_digione (TransportPi Digi)",
                "device": "hw:CARD=sndallodigione,DEV=0",
                "is_usb": False,
                "is_builtin": False,
            },
            {
                "index": 0,
                "id": "Headphones",
                "name": "bcm2835 Headphones (3.5 mm)",
                "device": "hw:CARD=Headphones,DEV=0",
                "is_usb": False,
                "is_builtin": True,
            },
        ]

    cards: list[dict[str, Any]] = []
    cards_raw = _read_text("/proc/asound/cards")
    for line in cards_raw.splitlines():
        m = _ALSA_CARD_LINE_RE.match(line)
        if not m:
            continue
        idx = int(m.group(1))
        cid = m.group(2).strip()
        drv = m.group(3).strip()
        name = m.group(4).strip()
        low = f"{cid} {drv} {name}".lower()
        if "loopback" in low:
            continue
        is_usb = "usb" in low
        is_builtin = any(k in low for k in ("headphones", "bcm2835", "vc4hdmi", "vc4-hdmi"))
        cards.append(
            {
                "index": idx,
                "id": cid,
                "name": name,
                "device": f"hw:CARD={cid},DEV=0",
                "is_usb": is_usb,
                "is_builtin": is_builtin,
            }
        )
    return cards


def resolve_audio_output_device(
    profile_id: str, custom_alsa_device: str = "", demo_mode: bool = False
) -> tuple[str, dict[str, Any], bool]:
    profile = get_audio_profile(profile_id)
    cards = detect_alsa_playback_cards(demo_mode=demo_mode)
    custom = str(custom_alsa_device or "").strip()
    if custom and _ALSA_DEVICE_RE.match(custom):
        present = any(
            c["device"] == custom or f"hw:{c['index']},0" == custom for c in cards
        )
        return custom, profile, present

    matches = [s.lower() for s in profile.get("card_match") or []]
    for c in cards:
        blob = f"{c['id']} {c['name']}".lower()
        if profile["id"] == "usb-dac" and c.get("is_usb"):
            return c["device"], profile, True
        if matches and any(tok in blob for tok in matches):
            return c["device"], profile, True

    fallback = str(profile.get("default_alsa") or "")
    if not fallback and cards:
        fallback = str(cards[0]["device"])
    if not fallback:
        fallback = "hw:CARD=Headphones,DEV=0"
    return fallback, profile, False


def detect_active_boot_overlay() -> str:
    if platform.system() != "Linux":
        return "allo-digione"
    cfg_text = _read_text("/boot/firmware/config.txt") or _read_text("/boot/config.txt")
    for raw_line in cfg_text.splitlines():
        line = raw_line.strip()
        if not line.startswith("dtoverlay="):
            continue
        ov = line.split("=", 1)[1].split(",", 1)[0].strip()
        if ov in _KNOWN_AUDIO_OVERLAYS:
            return ov
    return ""


async def apply_audio_output(
    profile_id: str, custom_alsa_device: str = "", demo_mode: bool = False
) -> dict[str, Any]:
    global _ALSA_CACHE
    if str(profile_id or "").strip() not in _AUDIO_PROFILES_BY_ID:
        return {"ok": False, "error": f"Ismeretlen hangkimenet profil: {profile_id}"}
    custom = str(custom_alsa_device or "").strip()
    if custom and not _ALSA_DEVICE_RE.match(custom):
        return {"ok": False, "error": f"Érvénytelen ALSA eszköz azonosító: {custom}"}

    alsa_dev, profile, _present = resolve_audio_output_device(
        profile_id, custom, demo_mode=demo_mode
    )
    target_overlay = str(profile.get("dtoverlay") or "")
    active_overlay = detect_active_boot_overlay()
    reboot_required = (target_overlay != active_overlay) and (
        bool(target_overlay) or bool(active_overlay)
    )

    if demo_mode or platform.system() != "Linux":
        return {
            "ok": True,
            "simulated": True,
            "profile": profile,
            "alsa_device": alsa_dev,
            "reboot_required": reboot_required,
            "message": f"[Demo mód] Hangkimenet beállítva: {profile['name']} ({alsa_dev}).",
        }

    helper = Path("/opt/purestream/pi-setup/apply-audio-output.sh")
    if not helper.exists():
        return {
            "ok": False,
            "error": "Hiányzik a /opt/purestream/pi-setup/apply-audio-output.sh segédszkript.",
        }

    cmd = [
        "sudo",
        str(helper),
        str(profile["id"]),
        target_overlay or "none",
        str(profile.get("dtparam_audio") or "off"),
        alsa_dev,
        str(profile["name"]),
        "1" if profile.get("bit_perfect") else "0",
    ]
    res = await asyncio.to_thread(
        subprocess.run, cmd, capture_output=True, text=True, timeout=25
    )
    _ALSA_CACHE = None
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip() or f"exit {res.returncode}"
        return {"ok": False, "error": f"Hangkimenet alkalmazása sikertelen: {err}"}

    return {
        "ok": True,
        "profile": profile,
        "alsa_device": alsa_dev,
        "reboot_required": reboot_required,
        "message": (
            f"Beállítva: {profile['name']} ({alsa_dev}). Újraindítás szükséges a kernel overlay aktiválásához."
            if reboot_required
            else f"Beállítva: {profile['name']} ({alsa_dev})."
        ),
    }


_ALSA_CACHE: tuple[float, dict[str, Any]] | None = None


def detect_alsa_info(demo_mode: bool = False) -> dict[str, Any]:
    global _ALSA_CACHE
    if demo_mode or platform.system() != "Linux":
        return {
            "driver": "allo-digione (TransportPi Digi — Szimuláció)",
            "cards": ["snd_rpi_allo_digione — Ian Canada TransportPi Digi"],
            "hw_params": "access: RW_INTERLEAVED\nformat: S24_LE\nrate: 96000 (96000/1)\nchannels: 2",
            "bit_perfect": True,
            "active_rate": "96000 Hz",
            "active_format": "S24_LE",
        }

    now = time.monotonic()
    if _ALSA_CACHE is not None and (now - _ALSA_CACHE[0]) < 3.0:
        return dict(_ALSA_CACHE[1])

    cards_raw = _read_text("/proc/asound/cards")
    cards = [line.strip() for line in cards_raw.splitlines() if line.strip()]
    driver = "Ismeretlen"
    low_cards = cards_raw.lower()
    if "digione" in low_cards or "wm8804" in low_cards:
        driver = "allo-digione (Ian Canada TransportPi Digi)"
    elif "hifiberry" in low_cards:
        driver = "HiFiBerry I2S HAT"
    elif "boss2" in low_cards:
        driver = "Allo Boss2 DAC"
    elif "boss" in low_cards:
        driver = "Allo Boss DAC"
    elif "katana" in low_cards:
        driver = "Allo Katana DAC"
    elif "piano" in low_cards:
        driver = "Allo Piano DAC"
    elif "iqaudio" in low_cards:
        driver = "IQaudio DAC HAT"
    elif "justboom" in low_cards:
        driver = "JustBoom HAT"
    elif "sabre" in low_cards:
        driver = "I-Sabre DAC HAT"
    elif "usb" in low_cards:
        driver = "USB DAC"
    elif "headphones" in low_cards or "bcm2835" in low_cards:
        driver = "Raspberry Pi 3.5mm Audio"
    elif "vc4hdmi" in low_cards or "hdmi" in low_cards:
        driver = "Raspberry Pi HDMI Audio"
    elif cards:
        driver = cards[0]

    hw_params = ""
    active_rate = ""
    active_format = ""
    for p in sorted(Path("/proc/asound").glob("card*/pcm0p/sub0/hw_params")):
        txt = _read_text(str(p))
        if txt and txt != "closed":
            hw_params = txt
            mr = re.search(r"rate:\s*(\d+)", txt)
            mf = re.search(r"format:\s*(\S+)", txt)
            if mr:
                active_rate = f"{mr.group(1)} Hz"
            if mf:
                active_format = mf.group(1)
            break

    info = {
        "driver": driver,
        "cards": cards,
        "hw_params": hw_params or "closed",
        "bit_perfect": True,
        "active_rate": active_rate,
        "active_format": active_format,
    }
    _ALSA_CACHE = (now, info)
    return dict(info)


def detect_network_audio_mode(demo_mode: bool = False) -> dict[str, Any]:
    if demo_mode or platform.system() != "Linux":
        return {
            "ethernet_up": True,
            "wifi_disabled": True,
            "bt_disabled": True,
            "label": "UTP Ethernet • Wi-Fi/BT letiltva (Demo)",
        }

    net_dir = Path("/sys/class/net")
    eth_up = False
    wifi_up = False
    if net_dir.exists():
        for iface in net_dir.iterdir():
            name = iface.name
            state = _read_text(str(iface / "operstate"))
            if name.startswith(("eth", "en")) and state == "up":
                eth_up = True
            elif name.startswith("wlan") and state == "up":
                wifi_up = True

    cfg_text = _read_text("/boot/firmware/config.txt") or _read_text("/boot/config.txt")
    wifi_disabled = ("dtoverlay=disable-wifi" in cfg_text) or not wifi_up
    bt_disabled = "dtoverlay=disable-bt" in cfg_text

    if eth_up and wifi_disabled and bt_disabled:
        label = "UTP Ethernet • Wi-Fi/BT letiltva"
    elif eth_up and wifi_up:
        label = "UTP Ethernet • Wi-Fi aktív"
    elif eth_up:
        label = "UTP Ethernet • Wi-Fi ki"
    elif wifi_up:
        label = "Wi-Fi kapcsolat aktív"
    else:
        label = "Ismeretlen hálózat"

    return {
        "ethernet_up": eth_up,
        "wifi_disabled": wifi_disabled,
        "bt_disabled": bt_disabled,
        "label": label,
    }


def detect_power_health(demo_mode: bool = False) -> dict[str, Any]:
    """Read Raspberry Pi throttling/under-voltage flags via vcgencmd for UcPi PSU health."""
    if demo_mode or platform.system() != "Linux":
        return {
            "status": "ok",
            "hex": "0x0",
            "under_voltage_now": False,
            "under_voltage_past": False,
            "throttled_now": False,
            "throttled_past": False,
            "label": "UcPi 5.0V Stabil (0x0 • Demo)",
        }

    try:
        proc = subprocess.run(
            ["vcgencmd", "get_throttled"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        out = (proc.stdout or "").strip()
        m = re.search(r"throttled=(0x[0-9a-fA-F]+)", out)
        if not m:
            return {
                "status": "unknown",
                "hex": "",
                "under_voltage_now": False,
                "under_voltage_past": False,
                "throttled_now": False,
                "throttled_past": False,
                "label": "N/A",
            }
        hx = m.group(1)
        val = int(hx, 16)
        uv_now = bool(val & 0x1)
        fc_now = bool(val & 0x2)
        th_now = bool(val & 0x4)
        uv_past = bool(val & 0x10000)
        th_past = bool(val & 0x40000)
        if uv_now or th_now or fc_now:
            status = "critical"
            label = f"Feszültségesés / throttling aktív! ({hx})"
        elif uv_past or th_past:
            status = "warn"
            label = f"Korábbi feszültségesés észlelve ({hx})"
        else:
            status = "ok"
            label = f"UcPi 5.0V Stabil ({hx})"
        return {
            "status": status,
            "hex": hx,
            "under_voltage_now": uv_now,
            "under_voltage_past": uv_past,
            "throttled_now": th_now,
            "throttled_past": th_past,
            "label": label,
        }
    except Exception:
        return {
            "status": "unknown",
            "hex": "",
            "under_voltage_now": False,
            "under_voltage_past": False,
            "throttled_now": False,
            "throttled_past": False,
            "label": "vcgencmd nem elérhető",
        }


def get_system_info(demo_mode: bool = False, airplay_mode: str = "airplay1") -> dict[str, Any]:
    return {
        "hostname": socket.gethostname(),
        "platform": f"{platform.system()} {platform.machine()}",
        "hardware": (
            "Raspberry Pi 3B+ • Ian Canada TransportPi Digi • UcPi PSU"
            if not demo_mode
            else "Demo mód (szimulált Raspberry Pi 3B+ • TransportPi Digi • UcPi)"
        ),
        "demo_mode": demo_mode,
        "cpu_temp_c": get_cpu_temp_c(),
        "memory": get_memory_info(),
        "uptime_sec": get_uptime_sec(),
        "alsa": detect_alsa_info(demo_mode=demo_mode),
        "network": detect_network_audio_mode(demo_mode=demo_mode),
        "power": detect_power_health(demo_mode=demo_mode),
        "airplay_mode": airplay_mode,
        "timestamp_ms": int(time.time() * 1000),
    }


def is_mounted(mount_point: str) -> bool:
    if platform.system() != "Linux":
        return False
    mounts = _read_text("/proc/mounts")
    for line in mounts.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == mount_point:
            return True
    return False


def _build_cifs_options_list(mount: dict[str, Any]) -> tuple[list[str], bool]:
    """Build CIFS mount options without duplicating user-supplied vers=/iocharset=/file_mode= flags."""
    writable = bool(mount.get("writable", True))
    rw_flag = "rw" if writable else "ro"
    extra_tokens = [tok.strip() for tok in str(mount.get("options", "")).split(",") if tok.strip()]
    extra_keys = {tok.split("=", 1)[0].strip().lower() for tok in extra_tokens}

    opts = [rw_flag]
    if "iocharset" not in extra_keys:
        opts.append("iocharset=utf8")
    if "cache" not in extra_keys:
        opts.append("cache=strict")
    if "actimeo" not in extra_keys:
        opts.append("actimeo=60")
    if "noserverino" not in extra_keys and "serverino" not in extra_keys:
        opts.append("noserverino")
    if "rsize" not in extra_keys:
        opts.append("rsize=1048576")
    if writable:
        if "file_mode" not in extra_keys:
            opts.append("file_mode=0666")
        if "dir_mode" not in extra_keys:
            opts.append("dir_mode=0777")
    user = mount.get("username", "").strip()
    pwd = mount.get("password", "")
    if user:
        if "username" not in extra_keys and "user" not in extra_keys:
            opts.append(f"username={user}")
        if "password" not in extra_keys and "pass" not in extra_keys:
            opts.append(f"password={pwd}")
    elif "guest" not in extra_keys and "username" not in extra_keys:
        opts.append("guest")
    opts.extend(extra_tokens)
    has_vers = "vers" in extra_keys
    return opts, has_vers


def _redact_mount_options(opts: list[str]) -> str:
    return ",".join(
        "password=***" if o.lower().startswith(("password=", "pass=")) else o
        for o in opts
    )


async def mount_nas_share(mount: dict[str, Any], demo_mode: bool = False) -> dict[str, Any]:
    proto = mount["protocol"].lower()
    extra_str = str(mount.get("options", "")).strip()
    if demo_mode or platform.system() != "Linux":
        if proto in ("smb", "cifs"):
            opts, has_vers = _build_cifs_options_list(mount)
            if not has_vers:
                opts.append("vers=auto")
            used = _redact_mount_options(opts)
        else:
            used = extra_str or ("rw" if mount.get("writable", True) else "ro")
        return {
            "ok": True,
            "simulated": True,
            "used_options": used,
            "message": f"[Demo mód] A megosztás ({mount['host']}/{mount['share_path'].lstrip('/')}) csatolása sikeresen szimulálva → {mount['mount_point']} ({used}).",
        }

    try:
        mp = Path(mount["mount_point"])
        try:
            mp.mkdir(parents=True, exist_ok=True)
        except PermissionError:
            mk = await asyncio.to_thread(
                subprocess.run,
                ["sudo", "mkdir", "-p", str(mp)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if mk.returncode != 0:
                return {
                    "ok": False,
                    "message": mk.stderr.strip()
                    or mk.stdout.strip()
                    or f"Nincs jogosultság a könyvtár létrehozásához: {mp}",
                }

        host = mount["host"].strip()
        share = mount["share_path"].strip()
        writable = bool(mount.get("writable", True))
        rw_flag = "rw" if writable else "ro"

        # Unmount cleanly if already mounted so remounting after edits never fails
        if is_mounted(str(mp)):
            await asyncio.to_thread(
                subprocess.run, ["sudo", "umount", str(mp)], capture_output=True, text=True, timeout=15
            )

        if proto in ("smb", "cifs"):
            src = f"//{host}/{share.lstrip('/')}"
            base_opts, has_vers = _build_cifs_options_list(mount)
            attempts: list[list[str]] = (
                [base_opts]
                if has_vers
                else [
                    base_opts,
                    [*base_opts, "vers=3.0"],
                    [*base_opts, "vers=2.1"],
                    [*base_opts, "vers=1.0"],
                ]
            )
            last_err = ""
            for opts in attempts:
                cmd = ["sudo", "mount", "-t", "cifs", src, str(mp), "-o", ",".join(opts)]
                proc = await asyncio.to_thread(
                    subprocess.run, cmd, capture_output=True, text=True, timeout=20
                )
                if proc.returncode == 0:
                    used = _redact_mount_options(opts)
                    return {
                        "ok": True,
                        "used_options": used,
                        "message": f"Sikeresen csatolva: {mp} ({used})",
                    }
                last_err = proc.stderr.strip() or proc.stdout.strip() or "Csatolási hiba"
            return {
                "ok": False,
                "used_options": _redact_mount_options(attempts[-1]),
                "message": last_err or "Csatolási hiba",
            }
        elif proto == "nfs":
            src = f"{host}:/{share.lstrip('/')}"
            extra_tokens = [tok.strip() for tok in extra_str.split(",") if tok.strip()]
            opts = [rw_flag, "soft", "intr", "timeo=100", *extra_tokens]
            cmd = ["sudo", "mount", "-t", "nfs", "-o", ",".join(opts), src, str(mp)]
            proc = await asyncio.to_thread(
                subprocess.run, cmd, capture_output=True, text=True, timeout=20
            )
            used = ",".join(opts)
            if proc.returncode == 0:
                return {"ok": True, "used_options": used, "message": f"Sikeresen csatolva: {mp}"}
            return {
                "ok": False,
                "used_options": used,
                "message": proc.stderr.strip() or proc.stdout.strip() or "Csatolási hiba",
            }
        else:
            return {"ok": False, "message": f"Ismeretlen protokoll: {proto}"}
    except Exception as exc:
        log.exception("NAS mount error for %s", mount.get("mount_point"))
        return {"ok": False, "message": str(exc) or "Csatolási hiba"}


async def unmount_nas_share(
    mount: dict[str, Any], demo_mode: bool = False, remove_dir: bool = False
) -> dict[str, Any]:
    mp_str = str(mount.get("mount_point") or "").strip()
    if demo_mode or platform.system() != "Linux":
        return {
            "ok": True,
            "simulated": True,
            "message": f"[Demo mód] A megosztás leválasztása szimulálva: {mp_str}.",
        }
    try:
        if mp_str and is_mounted(mp_str):
            proc = await asyncio.to_thread(
                subprocess.run,
                ["sudo", "umount", mp_str],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode != 0:
                lazy = await asyncio.to_thread(
                    subprocess.run,
                    ["sudo", "umount", "-l", mp_str],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                if lazy.returncode != 0:
                    return {
                        "ok": False,
                        "message": lazy.stderr.strip()
                        or proc.stderr.strip()
                        or "Leválasztási hiba",
                    }

        if remove_dir and mp_str and not is_mounted(mp_str):
            mp_path = Path(mp_str)
            if mp_path.parent == Path("/mnt/nas") and mp_path.exists() and mp_path.is_dir():
                try:
                    mp_path.rmdir()
                except PermissionError:
                    try:
                        await asyncio.to_thread(
                            subprocess.run,
                            ["sudo", "rmdir", mp_str],
                            capture_output=True,
                            text=True,
                            timeout=10,
                        )
                    except Exception:
                        pass
                except OSError:
                    # Directory not empty or busy — leave it safely alone
                    pass

        return {"ok": True, "message": f"Sikeresen leválasztva: {mp_str}"}
    except Exception as exc:
        log.exception("NAS unmount error for %s", mp_str)
        return {"ok": False, "message": str(exc) or "Leválasztási hiba"}


async def safe_power_action(action: str, demo_mode: bool = False) -> dict[str, Any]:
    if action not in ("shutdown", "reboot"):
        return {"ok": False, "message": "Ismeretlen művelet"}
    if demo_mode or platform.system() != "Linux":
        label = "leállítás" if action == "shutdown" else "újraindítás"
        return {
            "ok": True,
            "simulated": True,
            "message": f"[Demo mód] Biztonságos {label} szimulálva — Raspberry Pi-n ez szabályosan leállítja a rendszert az UcPi áramtalanítása előtt.",
        }

    cmd = ["sudo", "/sbin/poweroff"] if action == "shutdown" else ["sudo", "/sbin/reboot"]

    async def _delayed() -> None:
        await asyncio.sleep(1.0)
        try:
            subprocess.Popen(cmd)
        except Exception as exc:
            log.exception("Power action %s failed: %s", action, exc)

    asyncio.create_task(_delayed())
    return {
        "ok": True,
        "message": "A Raspberry Pi biztonságosan leáll. Pár másodperc múlva áramtalaníthatod az UcPi tápegységet."
        if action == "shutdown"
        else "A Raspberry Pi újraindul…",
    }
