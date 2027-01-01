#!/usr/bin/env bash
# PureStream — Biztonságos hangkimenet / DAC HAT átkapcsoló helper
# Használat: sudo /opt/purestream/pi-setup/apply-audio-output.sh <profile_id> <overlay|none> <on|off> <alsa_device> <display_name> <bit_perfect:0|1>
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Futtasd sudo-val!" >&2
  exit 1
fi

PROFILE_ID="${1:-}"
OVERLAY="${2:-none}"
DTPARAM_AUDIO="${3:-off}"
ALSA_DEV="${4:-}"
DISPLAY_NAME="${5:-PureStream Audio}"
BIT_PERFECT="${6:-1}"

# Szigorú allowlist ellenőrzés (sudoers biztonság)
case "${OVERLAY}" in
  none|allo-digione|allo-boss-dac-pcm512x-audio|allo-boss2-dac-audio|allo-piano-dac-pcm512x-audio|allo-katana-dac-audio|hifiberry-dac|hifiberry-dacplus|hifiberry-dacplushd|hifiberry-digi|hifiberry-digi-pro|iqaudio-dacplus|justboom-dac|justboom-digi|i-sabre-q2m)
    ;;
  *)
    echo "Tiltott dtoverlay: ${OVERLAY}" >&2
    exit 2
    ;;
esac

if [[ "${DTPARAM_AUDIO}" != "on" && "${DTPARAM_AUDIO}" != "off" ]]; then
  echo "Érvénytelen dtparam_audio: ${DTPARAM_AUDIO}" >&2
  exit 2
fi

if [[ "${BIT_PERFECT}" != "0" && "${BIT_PERFECT}" != "1" ]]; then
  echo "Érvénytelen bit_perfect érték: ${BIT_PERFECT}" >&2
  exit 2
fi

if [[ ! "${ALSA_DEV}" =~ ^(plug)?hw:(CARD=[A-Za-z0-9_.-]+,DEV=[0-9]+|[0-9]+,[0-9]+)$ ]]; then
  echo "Érvénytelen ALSA eszköz: ${ALSA_DEV}" >&2
  exit 2
fi

# Biztonságos megjelenített név (idézőjelek és vezérlőkarakterek nélkül)
SAFE_NAME="$(printf '%s' "${DISPLAY_NAME}" | tr -cd 'A-Za-z0-9 ._+/()-' | cut -c1-80)"
[[ -n "${SAFE_NAME}" ]] || SAFE_NAME="PureStream Audio"

# 1. /boot/firmware/config.txt frissítése
BOOT_CFG="/boot/firmware/config.txt"
[[ -f "${BOOT_CFG}" ]] || BOOT_CFG="/boot/config.txt"
if [[ -f "${BOOT_CFG}" ]]; then
  cp "${BOOT_CFG}" "${BOOT_CFG}.purestream.bak"
  # Csak az ismert audio HAT overlay sorokat töröljük
  sed -i -E '/^dtoverlay=(allo-digione|allo-boss-dac-pcm512x-audio|allo-boss2-dac-audio|allo-piano-dac-pcm512x-audio|allo-katana-dac-audio|hifiberry-dac|hifiberry-dacplus|hifiberry-dacplushd|hifiberry-digi|hifiberry-digi-pro|iqaudio-dacplus|justboom-dac|justboom-digi|i-sabre-q2m)(,.*)?$/d' "${BOOT_CFG}"
  if grep -qE '^#?dtparam=audio=' "${BOOT_CFG}"; then
    sed -i -E "s/^#?dtparam=audio=.*/dtparam=audio=${DTPARAM_AUDIO}/" "${BOOT_CFG}"
  else
    echo "dtparam=audio=${DTPARAM_AUDIO}" >> "${BOOT_CFG}"
  fi
  if [[ "${OVERLAY}" != "none" ]]; then
    echo "dtoverlay=${OVERLAY}" >> "${BOOT_CFG}"
  fi
fi

# 2. /etc/mpd.conf elsődleges direkt ALSA kimenetének frissítése (VU FIFO és CamillaDSP blokk megtartásával)
MPD_CONF="/etc/mpd.conf"
if [[ -f "${MPD_CONF}" ]]; then
  cp "${MPD_CONF}" "${MPD_CONF}.purestream.bak"
  if [[ "${BIT_PERFECT}" == "1" ]]; then
    RESAMPLE="no"
    DOP="yes"
  else
    RESAMPLE="yes"
    DOP="no"
  fi
  python3 - "${MPD_CONF}" "${ALSA_DEV}" "${SAFE_NAME}" "${RESAMPLE}" "${DOP}" <<'PY'
import re, sys
from pathlib import Path

path = Path(sys.argv[1])
alsa_dev, disp_name, resample, dop = sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
txt = path.read_text(encoding="utf-8", errors="replace")

pattern = re.compile(r'(audio_output\s*\{[^}]*\})', re.DOTALL)
updated = False

def _repl(match):
    global updated
    block = match.group(1)
    if updated:
        return block
    if re.search(r'type\s+"alsa"', block) and "camilladsp" not in block.lower() and "loopback" not in block.lower():
        updated = True
        block = re.sub(r'(name\s+)"[^"]*"', f'\\1"{disp_name}"', block, count=1)
        block = re.sub(r'(device\s+)"[^"]*"', f'\\1"{alsa_dev}"', block, count=1)
        for key, val in (
            ("auto_resample", resample),
            ("auto_channels", resample),
            ("auto_format", resample),
            ("dop", dop),
        ):
            if re.search(rf'^\s*{key}\s+"[^"]*"', block, re.MULTILINE):
                block = re.sub(rf'({key}\s+)"[^"]*"', f'\\1"{val}"', block, count=1)
        return block
    return block

new_txt = pattern.sub(_repl, txt)
if updated:
    path.write_text(new_txt, encoding="utf-8")
PY
fi

# 3. /etc/shairport-sync.conf frissítése (ha létezik)
SHP_CONF="/etc/shairport-sync.conf"
if [[ -f "${SHP_CONF}" ]]; then
  sed -i -E "s|^([[:space:]]*output_device[[:space:]]*=[[:space:]]*)\"[^\"]*\";|\\1\"${ALSA_DEV}\";|" "${SHP_CONF}" || true
fi

# 4. Szolgáltatások újraindítása (hiba nélkül, ha még reboot kell az overlayhez)
systemctl restart mpd >/dev/null 2>&1 || true
if systemctl is-active --quiet shairport-sync; then
  systemctl restart shairport-sync >/dev/null 2>&1 || true
fi

echo "OK:${PROFILE_ID}:${ALSA_DEV}"
