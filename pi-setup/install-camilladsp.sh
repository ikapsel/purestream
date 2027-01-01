#!/usr/bin/env bash
# PureStream — Opcionális CamillaDSP telepítő Raspberry Pi OS (aarch64 / armv7l) rendszerre
# Futtatás: sudo bash /opt/purestream/pi-setup/install-camilladsp.sh
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Futtasd sudo-val: sudo bash $0" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CAMILLA_VER="v2.0.3"
ARCH="$(uname -m)"

case "${ARCH}" in
  aarch64|arm64)
    ASSET="camilladsp-linux-aarch64.tar.gz"
    ;;
  armv7l|armhf)
    ASSET="camilladsp-linux-armv7.tar.gz"
    ;;
  *)
    echo "Nem támogatott architektúra: ${ARCH}" >&2
    exit 1
    ;;
esac

echo "==> 1/5: CamillaDSP ${CAMILLA_VER} (${ARCH}) letöltése..."
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT
URL="https://github.com/HEnquist/camilladsp/releases/download/${CAMILLA_VER}/${ASSET}"
curl -fL --retry 3 -o "${TMP_DIR}/${ASSET}" "${URL}"
tar -xzf "${TMP_DIR}/${ASSET}" -C "${TMP_DIR}"
install -m 0755 "${TMP_DIR}/camilladsp" /usr/local/bin/camilladsp
/usr/local/bin/camilladsp --version

echo "==> 2/5: ALSA Loopback (snd-aloop) engedélyezése..."
echo "snd-aloop" > /etc/modules-load.d/purestream-aloop.conf
modprobe snd-aloop || true

echo "==> 3/5: CamillaDSP systemd service létrehozása (alapból kikapcsolva — Pure Direct marad az alapértelmezés)..."
mkdir -p /opt/purestream/data/fir
chown -R purestream:audio /opt/purestream/data
if [[ ! -f /opt/purestream/data/camilladsp.yml ]]; then
  cat > /opt/purestream/data/camilladsp.yml <<'EOF'
devices:
  samplerate: 96000
  chunksize: 1024
  enable_rate_adjust: true
  resampler:
    type: AsyncSinc
    profile: Balanced
  capture:
    type: Alsa
    channels: 2
    device: "hw:Loopback,1,0"
    format: S32LE
  playback:
    type: Alsa
    channels: 2
    device: "hw:CARD=sndallodigione,DEV=0"
    format: S24LE
filters:
  preamp:
    type: Gain
    parameters:
      gain: 0.0
pipeline:
EOF
  chown purestream:audio /opt/purestream/data/camilladsp.yml
fi

cat > /etc/systemd/system/camilladsp.service <<'EOF'
[Unit]
Description=PureStream CamillaDSP 64-bit Room Correction Engine
After=sound.target mpd.service

[Service]
Type=simple
ExecStart=/usr/local/bin/camilladsp /opt/purestream/data/camilladsp.yml
Nice=-12
IOSchedulingClass=best-effort
IOSchedulingPriority=1
Restart=on-failure
RestartSec=2

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl disable camilladsp.service >/dev/null 2>&1 || true

echo "==> 4/5: sudoers frissítése a camilladsp vezérléséhez..."
if [[ -f "${SCRIPT_DIR}/sudoers-purestream" ]]; then
  install -m 0440 "${SCRIPT_DIR}/sudoers-purestream" /etc/sudoers.d/purestream
  visudo -cf /etc/sudoers.d/purestream >/dev/null
fi

echo "==> 5/5: MPD Loopback kimenet hozzáadása / frissítése (alapból letiltva)..."
if [[ -f /etc/mpd.conf ]]; then
  if ! grep -q "PureStream DSP (CamillaDSP)" /etc/mpd.conf; then
    cat >> /etc/mpd.conf <<'EOF'

# Opcionális CamillaDSP 64-bites ág (szobakorrekció / FIR / Esti Loudness)
# Alapból letiltva, hogy induláskor 100% bit-perfect Pure Direct legyen aktív.
audio_output {
    type            "alsa"
    name            "PureStream DSP (CamillaDSP)"
    device          "hw:Loopback,0,0"
    mixer_type      "none"
    auto_resample   "yes"
    auto_channels   "yes"
    auto_format     "yes"
}
EOF
    systemctl restart mpd
    sleep 1
  else
    sed -i -E '/PureStream DSP \(CamillaDSP\)/,/^\}/ {
      s/(auto_resample[[:space:]]+)"no"/\1"yes"/
      s/(auto_channels[[:space:]]+)"no"/\1"yes"/
      s/(auto_format[[:space:]]+)"no"/\1"yes"/
    }' /etc/mpd.conf
    systemctl restart mpd
    sleep 1
  fi
fi

if command -v mpc >/dev/null 2>&1; then
  CAM_ID="$(mpc outputs | awk '/PureStream DSP \(CamillaDSP\)/ {print $2}' | head -n1 || true)"
  if [[ -n "${CAM_ID}" ]]; then
    mpc disable "${CAM_ID}" >/dev/null 2>&1 || true
  fi
fi

echo ""
echo "=================================================================="
echo " KÉSZ! A CamillaDSP telepítve lett."
echo " - Alapértelmezés: 100% bit-perfect Pure Direct (TransportPi Digi)"
echo " - Szobakorrekció (.wav FIR), Esti Loudness vagy EQ bekapcsolásakor"
echo "   a PureStream automatikusan átvált a 64-bites CamillaDSP ágra."
echo "=================================================================="
