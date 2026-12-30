#!/usr/bin/env bash
set -euo pipefail

# PureStream Audiofil Rendszer-Optimalizáló — Raspberry Pi 3B+ (csak UTP Ethernet)
# Letiltja a Wi-Fi-t, Bluetooth-ot és minden felesleges háttérfolyamatot / időzítőt,
# miközben megtartja: SSH, Ethernet, NTP időszinkron (ébresztés + HTTPS),
# Avahi (purestream.local + AirPlay), MPD, Shairport-Sync és PureStream.
#
# Használat:
#   sudo bash pi-setup/optimize-audiophile.sh           # alkalmazás
#   sudo bash pi-setup/optimize-audiophile.sh --revert  # Wi-Fi / BT visszaállítása

if [[ "${EUID}" -ne 0 ]]; then
  echo "Kérlek sudo-val futtasd: sudo bash pi-setup/optimize-audiophile.sh"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

MODE="apply"
if [[ "${1:-}" == "--revert" ]]; then
  MODE="revert"
fi

BOOT_CFG="/boot/firmware/config.txt"
if [[ ! -f "${BOOT_CFG}" ]]; then
  BOOT_CFG="/boot/config.txt"
fi

_ensure_cfg_line() {
  local line="$1"
  if [[ -f "${BOOT_CFG}" ]] && ! grep -qxF "${line}" "${BOOT_CFG}"; then
    echo "${line}" >> "${BOOT_CFG}"
  fi
}

_disable_unit() {
  local unit="$1"
  local stop_now="${2:-true}"
  if systemctl list-unit-files "${unit}" --no-legend 2>/dev/null | grep -q "^${unit}"; then
    if [[ "${stop_now}" == "true" ]]; then
      systemctl stop "${unit}" >/dev/null 2>&1 || true
    fi
    systemctl disable "${unit}" >/dev/null 2>&1 || true
    echo "   Letiltva: ${unit}"
  fi
}

_is_ethernet_up() {
  local p
  for p in /sys/class/net/eth*/operstate /sys/class/net/en*/operstate; do
    if [[ -f "${p}" ]] && [[ "$(cat "${p}" 2>/dev/null || true)" == "up" ]]; then
      return 0
    fi
  done
  return 1
}

if [[ "${MODE}" == "revert" ]]; then
  echo "==> Wi-Fi és Bluetooth visszaállítása..."
  if [[ -f "${BOOT_CFG}" ]]; then
    cp "${BOOT_CFG}" "${BOOT_CFG}.purestream.revert.bak.$(date +%Y%m%d%H%M%S)"
    sed -i '/^dtoverlay=disable-wifi$/d' "${BOOT_CFG}"
    sed -i '/^dtoverlay=disable-bt$/d' "${BOOT_CFG}"
    echo "   Frissítve: ${BOOT_CFG}"
  fi
  if command -v rfkill >/dev/null 2>&1; then
    rfkill unblock wifi bluetooth >/dev/null 2>&1 || true
  fi
  systemctl enable wpa_supplicant.service >/dev/null 2>&1 || true
  systemctl enable bluetooth.service hciuart.service >/dev/null 2>&1 || true
  systemctl disable purestream-cpufreq.service >/dev/null 2>&1 || true
  rm -f /etc/systemd/system/purestream-cpufreq.service
  for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do
    if [[ -f "${g}" ]]; then
      echo ondemand > "${g}" 2>/dev/null || true
    fi
  done
  systemctl daemon-reload >/dev/null 2>&1 || true
  echo "KÉSZ! A Wi-Fi és Bluetooth visszaállításához futtasd: sudo reboot"
  exit 0
fi

echo "==> 1/5: Boot config.txt RF és felesleges hardverek tiltása..."
if [[ -f "${BOOT_CFG}" ]]; then
  cp "${BOOT_CFG}" "${BOOT_CFG}.purestream.opt.bak.$(date +%Y%m%d%H%M%S)"
  _ensure_cfg_line "dtparam=audio=off"
  _ensure_cfg_line "dtoverlay=allo-digione"
  _ensure_cfg_line "gpu_mem=16"
  _ensure_cfg_line "dtoverlay=disable-wifi"
  _ensure_cfg_line "dtoverlay=disable-bt"
  _ensure_cfg_line "camera_auto_detect=0"
  _ensure_cfg_line "display_auto_detect=0"
  echo "   Frissítve: ${BOOT_CFG} (PWR/ACT LED megtartva az UcPi leállás jelzéséhez)"
else
  echo "   FIGYELEM: config.txt nem található!"
fi

echo "==> 2/5: UTP Ethernet ellenőrzés és Wi-Fi / Bluetooth rádiók kezelése..."
ETH_UP="false"
if _is_ethernet_up; then
  ETH_UP="true"
  echo "   UTP Ethernet kapcsolat AKTÍV — biztonságosan leállítható a Wi-Fi és BT."
  if command -v rfkill >/dev/null 2>&1; then
    rfkill block wifi bluetooth >/dev/null 2>&1 || true
  fi
else
  echo "   FIGYELEM: Jelenleg NINCS aktív UTP Ethernet kapcsolat!"
  echo "   A wpa_supplicant csak a következő újraindításkor lesz letiltva, hogy ne szakadjon meg a jelenlegi SSH."
  echo "   Újraindítás ELŐTT dugd be az UTP kábelt a Raspberry Pi-be!"
fi

echo "==> 3/5: Felesleges szolgáltatások és háttér-időzítők letiltása..."
# Wi-Fi és Bluetooth szolgáltatások
if [[ "${ETH_UP}" == "true" ]]; then
  _disable_unit "wpa_supplicant.service" "true"
  _disable_unit "wpa_supplicant@wlan0.service" "true"
else
  _disable_unit "wpa_supplicant.service" "false"
  _disable_unit "wpa_supplicant@wlan0.service" "false"
fi

_disable_unit "bluetooth.service" "true"
_disable_unit "hciuart.service" "true"
_disable_unit "bthelper@hci0.service" "true"

# Nem használt perifériák / asztali / nyomtatási szolgáltatások
_disable_unit "triggerhappy.service" "true"
_disable_unit "triggerhappy.socket" "true"
_disable_unit "cups.service" "true"
_disable_unit "cups-browsed.service" "true"
_disable_unit "ModemManager.service" "true"
_disable_unit "udisks2.service" "true"
_disable_unit "lightdm.service" "true"
_disable_unit "gdm.service" "true"
_disable_unit "plymouth-start.service" "true"
_disable_unit "serial-getty@ttyAMA0.service" "true"
_disable_unit "serial-getty@ttyS0.service" "true"

# SD-kártya írás / háttér CPU-tüskék minimalizálása
if command -v swapoff >/dev/null 2>&1; then
  swapoff -a >/dev/null 2>&1 || true
fi
_disable_unit "dphys-swapfile.service" "true"
_disable_unit "apt-daily.timer" "true"
_disable_unit "apt-daily.service" "true"
_disable_unit "apt-daily-upgrade.timer" "true"
_disable_unit "apt-daily-upgrade.service" "true"
_disable_unit "man-db.timer" "true"
_disable_unit "e2scrub_all.timer" "true"
_disable_unit "fstrim.timer" "true"
_disable_unit "rpi-eeprom-update.service" "true"

echo "==> 4/5: Low-jitter kernel, TCP puffer és RAM journald beállítások..."
mkdir -p /etc/sysctl.d /etc/systemd/journald.conf.d
cat > /etc/sysctl.d/99-purestream-audio.conf <<'EOF'
# PureStream audiofil hangolás — minimális SD-kártya írás, alacsony késleltetés és nagy TCP puffer
vm.swappiness=1
vm.dirty_writeback_centisecs=1500
net.core.rmem_max=16777216
net.core.rmem_default=262144
net.ipv4.tcp_rmem=4096 262144 16777216
EOF
sysctl --system >/dev/null 2>&1 || true

cat > /etc/systemd/journald.conf.d/purestream.conf <<'EOF'
[Journal]
Storage=volatile
RuntimeMaxUse=16M
EOF
systemctl restart systemd-journald >/dev/null 2>&1 || true

echo "==> 5/5: MPD 24-bit/Hi-Res hangolás, prioritás és CPU performance governor..."
# 5a) CPU performance governor (megszünteti a 600->1400 MHz felpörgési akadást számváltáskor)
cat > /etc/systemd/system/purestream-cpufreq.service <<'EOF'
[Unit]
Description=PureStream CPU performance governor
After=multi-user.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c 'for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do [ -f "$g" ] && echo performance > "$g" || true; done'

[Install]
WantedBy=multi-user.target
EOF
for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do
  if [[ -f "${g}" ]]; then
    echo performance > "${g}" 2>/dev/null || true
  fi
done
systemctl daemon-reload >/dev/null 2>&1 || true
systemctl enable purestream-cpufreq.service >/dev/null 2>&1 || true

# 5b) MPD magasabb CPU/IO prioritás + PureStream háttér-prioritás alacsonyabbra
mkdir -p /etc/systemd/system/mpd.service.d /etc/systemd/system/purestream.service.d
cat > /etc/systemd/system/mpd.service.d/purestream-audio.conf <<'EOF'
[Service]
Nice=-15
IOSchedulingClass=best-effort
IOSchedulingPriority=0
LimitRTPRIO=95
LimitMEMLOCK=infinity
EOF
cat > /etc/systemd/system/purestream.service.d/purestream-prio.conf <<'EOF'
[Service]
Nice=5
IOSchedulingClass=best-effort
IOSchedulingPriority=6
EOF

# 5c) /etc/mpd.conf biztonságos frissítése (automatikus rollback hiba esetén)
MPD_TPL="${SCRIPT_DIR}/mpd.conf.template"
if [[ -f "${MPD_TPL}" ]]; then
  ALSA_DEV=""
  if [[ -f /etc/mpd.conf ]]; then
    ALSA_DEV="$(sed -nE 's/^[[:space:]]*device[[:space:]]+"([^"]+)".*/\1/p' /etc/mpd.conf | head -n1 || true)"
  fi
  if [[ -z "${ALSA_DEV}" ]] && command -v aplay >/dev/null 2>&1 && aplay -l 2>/dev/null | grep -qi "digione"; then
    CARD_NUM="$(aplay -l | grep -i "digione" | head -n1 | sed -E 's/^card ([0-9]+):.*/\1/' || true)"
    if [[ -n "${CARD_NUM}" ]]; then
      ALSA_DEV="hw:${CARD_NUM},0"
    fi
  fi
  if [[ -z "${ALSA_DEV}" ]]; then
    ALSA_DEV="hw:CARD=sndallodigione,DEV=0"
  fi

  MPD_BAK=""
  if [[ -f /etc/mpd.conf ]]; then
    MPD_BAK="/etc/mpd.conf.purestream.bak.$(date +%Y%m%d%H%M%S)"
    cp /etc/mpd.conf "${MPD_BAK}"
  fi

  if [[ ! -p /tmp/mpd.fifo ]]; then
    mkfifo -m 644 /tmp/mpd.fifo || true
  fi
  chown mpd:audio /tmp/mpd.fifo >/dev/null 2>&1 || true

  sed "s|__ALSA_DEVICE__|${ALSA_DEV}|g" "${MPD_TPL}" > /etc/mpd.conf
  echo "   Frissítve: /etc/mpd.conf (ALSA: ${ALSA_DEV}, 16 MB buffer, 128 MB input_cache, 1.0s ALSA buffer, native-rate *:16:2 VU FIFO)"

  systemctl daemon-reload >/dev/null 2>&1 || true
  if ! systemctl restart mpd >/dev/null 2>&1; then
    echo "   FIGYELEM: Az MPD újraindítása sikertelen az új konfiggal — visszaállítás a biztonsági mentésből..."
    if [[ -n "${MPD_BAK}" && -f "${MPD_BAK}" ]]; then
      cp "${MPD_BAK}" /etc/mpd.conf
      systemctl restart mpd >/dev/null 2>&1 || true
    fi
  else
    echo "   MPD újraindítva az új audiofil beállításokkal."
  fi
else
  systemctl daemon-reload >/dev/null 2>&1 || true
  systemctl restart mpd >/dev/null 2>&1 || true
fi

echo ""
echo "=================================================================="
echo " KÉSZ! A Raspberry Pi UTP-only audiofil módba lett optimalizálva."
echo " Megtartott szolgáltatások:"
echo "   - Ethernet + SSH"
echo "   - NTP időszinkron (ébresztés + HTTPS tanúsítványok)"
echo "   - avahi-daemon (purestream.local + AirPlay)"
echo "   - mpd, shairport-sync, purestream"
echo "   - rpcbind (NFS NAS támogatás)"
echo " Wi-Fi / BT visszaállításához: sudo bash ${SCRIPT_DIR:-/opt/purestream/pi-setup}/optimize-audiophile.sh --revert"
echo "=================================================================="
