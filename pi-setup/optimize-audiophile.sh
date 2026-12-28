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
  echo "KÉSZ! A Wi-Fi és Bluetooth visszaállításához futtasd: sudo reboot"
  exit 0
fi

echo "==> 1/4: Boot config.txt RF és felesleges hardverek tiltása..."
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

echo "==> 2/4: UTP Ethernet ellenőrzés és Wi-Fi / Bluetooth rádiók kezelése..."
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

echo "==> 3/4: Felesleges szolgáltatások és háttér-időzítők letiltása..."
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

echo "==> 4/4: Low-jitter kernel és RAM journald beállítások..."
mkdir -p /etc/sysctl.d /etc/systemd/journald.conf.d
cat > /etc/sysctl.d/99-purestream-audio.conf <<'EOF'
# PureStream audiofil hangolás — minimális SD-kártya írás és alacsony késleltetés
vm.swappiness=1
vm.dirty_writeback_centisecs=1500
EOF
sysctl --system >/dev/null 2>&1 || true

cat > /etc/systemd/journald.conf.d/purestream.conf <<'EOF'
[Journal]
Storage=volatile
RuntimeMaxUse=16M
EOF
systemctl restart systemd-journald >/dev/null 2>&1 || true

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
