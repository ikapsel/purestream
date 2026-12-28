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


def detect_alsa_info(demo_mode: bool = False) -> dict[str, Any]:
    if demo_mode or platform.system() != "Linux":
        return {
            "driver": "allo-digione (TransportPi Digi — Szimuláció)",
            "cards": ["snd_rpi_allo_digione — Ian Canada TransportPi Digi"],
            "hw_params": "access: RW_INTERLEAVED\nformat: S24_LE\nrate: 96000 (96000/1)\nchannels: 2",
            "bit_perfect": True,
            "active_rate": "96000 Hz",
            "active_format": "S24_LE",
        }

    cards_raw = _read_text("/proc/asound/cards")
    cards = [line.strip() for line in cards_raw.splitlines() if line.strip()]
    driver = "Ismeretlen"
    if "digione" in cards_raw.lower() or "wm8804" in cards_raw.lower():
        driver = "allo-digione (Ian Canada TransportPi Digi)"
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

    return {
        "driver": driver,
        "cards": cards,
        "hw_params": hw_params or "closed",
        "bit_perfect": True,
        "active_rate": active_rate,
        "active_format": active_format,
    }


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


async def mount_nas_share(mount: dict[str, Any], demo_mode: bool = False) -> dict[str, Any]:
    if demo_mode or platform.system() != "Linux":
        return {
            "ok": True,
            "simulated": True,
            "message": f"[Demo mód] A megosztás ({mount['host']}{mount['share_path']}) csatolása sikeresen szimulálva → {mount['mount_point']}.",
        }

    mp = Path(mount["mount_point"])
    mp.mkdir(parents=True, exist_ok=True)
    proto = mount["protocol"].lower()
    host = mount["host"].strip()
    share = mount["share_path"].strip()
    extra = mount.get("options", "").strip()

    writable = bool(mount.get("writable", True))
    rw_flag = "rw" if writable else "ro"

    if proto in ("smb", "cifs"):
        src = f"//{host}/{share.lstrip('/')}"
        opts = [rw_flag, "vers=3.0", "iocharset=utf8"]
        if writable:
            opts.extend(["file_mode=0664", "dir_mode=0775"])
        user = mount.get("username", "").strip()
        pwd = mount.get("password", "")
        if user:
            opts.append(f"username={user}")
            opts.append(f"password={pwd}")
        else:
            opts.append("guest")
        if extra:
            opts.append(extra)
        cmd = ["sudo", "mount", "-t", "cifs", src, str(mp), "-o", ",".join(opts)]
    elif proto == "nfs":
        src = f"{host}:/{share.lstrip('/')}"
        opts = [rw_flag, "soft", "intr", "timeo=100"]
        if extra:
            opts.append(extra)
        cmd = ["sudo", "mount", "-t", "nfs", "-o", ",".join(opts), src, str(mp)]
    else:
        return {"ok": False, "message": f"Ismeretlen protokoll: {proto}"}

    proc = await asyncio.to_thread(
        subprocess.run, cmd, capture_output=True, text=True, timeout=20
    )
    if proc.returncode == 0:
        return {"ok": True, "message": f"Sikeresen csatolva: {mp}"}
    return {"ok": False, "message": proc.stderr.strip() or proc.stdout.strip() or "Csatolási hiba"}


async def unmount_nas_share(mount: dict[str, Any], demo_mode: bool = False) -> dict[str, Any]:
    if demo_mode or platform.system() != "Linux":
        return {
            "ok": True,
            "simulated": True,
            "message": f"[Demo mód] A megosztás leválasztása szimulálva: {mount['mount_point']}.",
        }
    cmd = ["sudo", "umount", mount["mount_point"]]
    proc = await asyncio.to_thread(
        subprocess.run, cmd, capture_output=True, text=True, timeout=15
    )
    if proc.returncode == 0:
        return {"ok": True, "message": f"Sikeresen leválasztva: {mount['mount_point']}"}
    return {"ok": False, "message": proc.stderr.strip() or "Leválasztási hiba"}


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
