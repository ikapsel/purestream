#!/usr/bin/env bash
set -euo pipefail

# PureStream telepítő szkript — Raspberry Pi 3B+ + Ian Canada TransportPi Digi + UcPi
# Használat: sudo bash pi-setup/install.sh

if [[ "${EUID}" -ne 0 ]]; then
  echo "Kérlek sudo-val futtasd: sudo bash pi-setup/install.sh"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
INSTALL_DIR="/opt/purestream"

echo "==> 1/8: Rendszer csomagok telepítése..."
apt-get update
apt-get install -y --no-install-recommends \
  mpd mpc shairport-sync ffmpeg flac \
  cifs-utils nfs-common \
  python3 python3-venv python3-pip \
  avahi-daemon alsa-utils rsync

echo "==> 2/8: Raspberry Pi boot config.txt beállítása (TransportPi Digi = allo-digione)..."
BOOT_CFG="/boot/firmware/config.txt"
if [[ ! -f "${BOOT_CFG}" ]]; then
  BOOT_CFG="/boot/config.txt"
fi

if [[ -f "${BOOT_CFG}" ]]; then
  cp "${BOOT_CFG}" "${BOOT_CFG}.purestream.bak.$(date +%Y%m%d%H%M%S)"
  grep -q '^dtparam=audio=off' "${BOOT_CFG}" || echo 'dtparam=audio=off' >> "${BOOT_CFG}"
  grep -q '^dtoverlay=allo-digione' "${BOOT_CFG}" || echo 'dtoverlay=allo-digione' >> "${BOOT_CFG}"
  grep -q '^gpu_mem=16' "${BOOT_CFG}" || echo 'gpu_mem=16' >> "${BOOT_CFG}"
  echo "   Frissítve: ${BOOT_CFG}"
else
  echo "   FIGYELEM: config.txt nem található — kézzel add hozzá: dtoverlay=allo-digione"
fi

echo "==> 3/8: purestream felhasználó és könyvtárak létrehozása..."
if ! id -u purestream >/dev/null 2>&1; then
  useradd -r -m -s /usr/sbin/nologin -G audio purestream
fi
mkdir -p /mnt/nas "${INSTALL_DIR}" "${INSTALL_DIR}/data/covers" /var/lib/mpd/playlists
chown purestream:audio /mnt/nas && chmod 775 /mnt/nas
chown -R purestream:audio "${INSTALL_DIR}/data"
chown -R mpd:audio /var/lib/mpd || true

echo "==> 4/8: ALSA kártya detektálása..."
ALSA_DEV="hw:CARD=sndallodigione,DEV=0"
if aplay -l 2>/dev/null | grep -qi "digione"; then
  CARD_NUM="$(aplay -l | grep -i "digione" | head -n1 | sed -E 's/^card ([0-9]+):.*/\1/')"
  if [[ -n "${CARD_NUM}" ]]; then
    ALSA_DEV="hw:${CARD_NUM},0"
  fi
fi
echo "   Használt ALSA kimenet: ${ALSA_DEV}"

echo "==> 5/8: Alkalmazás fájlok másolása és Python környezet telepítése..."
rsync -a --delete --exclude '.venv' --exclude 'data' --exclude '__pycache__' "${REPO_DIR}/" "${INSTALL_DIR}/"
chown -R purestream:audio "${INSTALL_DIR}"
if [[ ! -d "${INSTALL_DIR}/.venv" ]]; then
  python3 -m venv "${INSTALL_DIR}/.venv"
fi
"${INSTALL_DIR}/.venv/bin/pip" install --upgrade pip
"${INSTALL_DIR}/.venv/bin/pip" install -r "${INSTALL_DIR}/requirements.txt"

if [[ ! -f "${INSTALL_DIR}/config.json" ]]; then
  cp "${INSTALL_DIR}/config.example.json" "${INSTALL_DIR}/config.json"
  chown purestream:audio "${INSTALL_DIR}/config.json"
fi

echo "==> 6/8: MPD, Shairport-Sync és sudoers beállítása..."
sed "s|__ALSA_DEVICE__|${ALSA_DEV}|g" "${SCRIPT_DIR}/mpd.conf.template" > /etc/mpd.conf
sed "s|__ALSA_DEVICE__|${ALSA_DEV}|g" "${SCRIPT_DIR}/shairport-sync.conf.template" > /etc/shairport-sync.conf

if [[ ! -p /tmp/shairport-sync-metadata ]]; then
  mkfifo -m 644 /tmp/shairport-sync-metadata || true
fi
if [[ ! -p /tmp/mpd.fifo ]]; then
  mkfifo -m 644 /tmp/mpd.fifo || true
fi
chown mpd:audio /tmp/mpd.fifo || true

cp "${SCRIPT_DIR}/sudoers-purestream" /etc/sudoers.d/purestream
chmod 440 /etc/sudoers.d/purestream

echo "==> 7/8: Systemd szolgáltatások és hostname (purestream.local) engedélyezése..."
hostnamectl set-hostname purestream || true
cp "${SCRIPT_DIR}/purestream.service" /etc/systemd/system/purestream.service
systemctl daemon-reload
systemctl enable avahi-daemon mpd shairport-sync purestream
systemctl restart avahi-daemon mpd shairport-sync purestream || true

echo "==> 8/8: Audiofil UTP-only optimalizálás (Wi-Fi, Bluetooth és felesleges szolgáltatások tiltása)..."
chmod +x "${SCRIPT_DIR}/optimize-audiophile.sh" "${INSTALL_DIR}/pi-setup/optimize-audiophile.sh" || true
bash "${SCRIPT_DIR}/optimize-audiophile.sh"

echo ""
echo "=================================================================="
echo " KÉSZ! A PureStream telepítése sikeresen lefutott."
echo " Következő lépés: sudo reboot"
echo " Újraindítás után nyisd meg böngészőben: http://purestream.local"
echo " iPhone-on: Megosztás → Főképernyőhöz adás (teljes PWA mód)"
echo "=================================================================="
