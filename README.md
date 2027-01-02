# PureStream — Bit-Perfect Hi-Fi Streamer

![Platform](https://img.shields.io/badge/Platform-Raspberry%20Pi%203B%2B%20%2F%204%20%2F%205-c51a4a?style=flat-square)
![Audio](https://img.shields.io/badge/Audio-Bit--Perfect%20PCM%20%2F%20DSD%20DoP-d9a441?style=flat-square)
![DSP](https://img.shields.io/badge/DSP-CamillaDSP%2064--bit%20%7C%20FIR%20%7C%20ISO%20226-3b9eff?style=flat-square)
![i18n](https://img.shields.io/badge/Languages-6%20(614%20keys)-2ecc71?style=flat-square)
![PWA](https://img.shields.io/badge/Frontend-Zero--Dep%20PWA-111318?style=flat-square)

Saját, teljesen testreszabható, nulla előfizetéses, **bit-perfect** otthoni zenelejátszó és audiofil webes vezérlőfelület **Raspberry Pi** hardverre — **17 választható I2S DAC / Digi HAT**, **USB DAC** és **beépített Pi 3.5 mm / HDMI** hangkimenettel, alapértelmezettként **Ian Canada TransportPi Digi** + **UcPi** ultrakondenzátoros tápegységhez hangolva.

> 📘 **Teljes kézikönyv & technikai dokumentáció (képekkel, HU / EN):**  
> **[Magyar kézikönyv (PDF)](docs/PureStream-Manual-HU.pdf)** • **[English Manual (PDF)](docs/PureStream-Manual-EN.pdf)**  
> **Projektweboldal:** [https://purestream.pages.dev](https://purestream.pages.dev) • **Art Deco 3D ház & 3MF:** [https://purestream.pages.dev/enclosure.html](https://purestream.pages.dev/enclosure.html)

---

## Referencia hardver (Ian Canada + Art Deco 3D ház)

Habár a Raspberry Pi önmagában is kiváló digitális alap, a legtöbbet egy dedikált DAC / digitális transzport HAT-tel lehet kihozni belőle — audiofil szinten az **Ian Canada** moduláris megoldásai az egyik legjobbak:

- **Alap:** Raspberry Pi 3B (UTP Ethernet, Wi-Fi/BT kikapcsolva)
- **Tápegység:** [Ian Canada UcPi](https://www.audiophonics.fr/en/power-supply-modules/ian-canada-ucpi-universal-ultracapacitor-power-supply-board-for-raspberry-pi-p-16717.html) (ultrakondenzátoros 5 V GPIO PSU)
- **Digitális transzport:** [Ian Canada TransportPi Digi](https://www.audiophonics.fr/en/dac-and-interface-modules/ian-canada-transportpi-digi-atu-p-16714.html) (izolált koax RCA, Toslink, I²S HDMI/GPIO, 3-fokozatú S/PDIF re-clocker)
- **Órajelek:** [Accusilicon AS318-B 45.1584 MHz](https://www.audiophonics.fr/en/composants-electronique-horloges/accusilicon-as318-b-451584-ultra-low-jitter-clock-45mhz-p-14033.html) & [Accusilicon AS318-B 49.1520 MHz](https://www.audiophonics.fr/en/composants-electronique-horloges/accusilicon-as318-b-491520-ultra-low-jitter-clock-49mhz-p-14034.html) (`88 fs` RMS jitter)
- **Készülékház:** Saját tervezésű, passzív hűtésű **Art Deco 3D nyomtatott ház** — [részletek, 3D nézetek és alkatrészlista](https://purestream.pages.dev/enclosure.html)

---

## Látványvilág

| Lemezjátszó (`vinyl-lounge`) — élő nézet dalszöveggel | Album nézet (`retro-tube` / Kazettás magnó téma) |
| :---: | :---: |
| ![PureStream Lemezjátszó nézet](docs/images/ui-vinyl-player.jpg) | ![PureStream Album nézet](docs/images/ui-album-detail.jpg) |

| Kazettás magnó (`Technics RS-263AU`) | Szalagos magnó (`Revox B77`) |
| :---: | :---: |
| ![Kazettás magnó téma](docs/images/cassette-deck.jpg) | ![Szalagos magnó téma](docs/images/r2r-deck.jpg) |

| Streamer (`scandi-editorial`) | Webrádió (`Vintage 1950s csöves rádió`) |
| :---: | :---: |
| ![Streamer téma](docs/images/scandi-streamer.jpg) | ![Vintage csöves rádió](docs/images/vintage-radio.jpg) |

---

## Teljes funkciólista

### 1. Audiofil lejátszás & Hardvertámogatás
- **100% Bit-Perfect NAS FLAC / Hi-Res lejátszás:** közvetlen `MPD → ALSA hw:` útvonal, átmintavételezés és szoftveres hangerőszabályzás nélkül (`16-bit / 44.1 kHz` → `24-bit / 192 kHz` PCM, DSD DoP, valódi gapless).
- **17 választható audio kimeneti profil (`Beállítások → Audio kimenet / DAC HAT`):**
  - *I2S DAC / Digi HAT-ek:* Ian Canada TransportPi Digi / Allo DigiOne, Allo Boss / Boss2 / Piano / Katana, HiFiBerry DAC / DAC+ / DAC+ Pro / Amp2 / DAC2 HD / Digi / Digi+ / Digi+ Pro, IQaudio DAC+ / Pro / DigiAMP+, JustBoom DAC / Digi, Audiophonics I-Sabre ES9028Q2M / ES9038Q2M.
  - *Külső:* USB DAC (automatikus felismeréssel).
  - *Beépített:* Raspberry Pi 3.5 mm jack (`Headphones`) és HDMI audio (`dtparam=audio=on`).
  - Biztonságos root segédszkript (`pi-setup/apply-audio-output.sh`) frissíti a `/boot/firmware/config.txt`, `/etc/mpd.conf`, `/etc/shairport-sync.conf` és CamillaDSP beállításokat; `dtoverlay` változáskor beépített **Újraindítás most** gombbal.
- **1-gombos `Pure` (Silent Daemon + 100% Bit-Perfect) mód:** a felső sávból egyetlen koppintással kikapcsolja a DSP / FIR / Esti Loudness feldolgozást *(a feltöltött FIR fájlok megmaradnak!)*, leállítja az MPD VU-méter FIFO kimenetét és a háttér `vu_tap.py` olvasását, valamint szünetelteti a háttérbeli metaadat-/dalszöveg-lekéréseket.
- **24-bit/96–192 kHz XRUN-mentes optimalizálás:**
  - `16 MB` MPD `audio_buffer_size`, `128 MB` RAM `input_cache`, **`1.0 s` ALSA hardveres puffer** (`buffer_time "1000000"`).
  - Natív mintavételű **`*:16:2` VU-méter FIFO** (`backend/vu_tap.py`) — nulla resampling, nulla órajel-csúszás, valódi bal/jobb sztereó jelszintek.
  - CPU `performance` governor, `MPD Nice=-15 / IO=0`, `PureStream Nice=5 / IO=6`, **2,2 mp késleltetett metaadat-lekérés** dal-/albumváltáskor, CIFS `noserverino` + `rsize=1048576` alapértelmezés.
- **Apple Music támogatás (`shairport-sync` / AirPlay 1 & 2):** automatikus forrásváltás MPD ↔ AirPlay között; AirPlay 1 módban veszteségmentes `16-bit / 44.1 kHz` ALAC.
- **UcPi tápfeszültség-felügyelet & biztonságos leállítás:** `vcgencmd get_throttled` státuszjelzés, hőfok, RAM, üzemidő és megerősített leállítás/újraindítás gomb.

### 2. Szobakorrekció, CamillaDSP 64-bit, Esti Loudness & Jelút
- **64-bites CamillaDSP integráció (opcionális, alapból készenlétben):**
  - Amikor minden DSP/FIR/Loudness kikapcsolt, a `camilladsp` leáll és a jel közvetlenül az ALSA `hw:` kimenetre megy (**100% Pure Direct**).
  - Bekapcsoláskor automatikus átirányítás `hw:Loopback` → `camilladsp` (`S24LE` Digi/WM8804, `S32LE` I2S/USB DAC, `S16LE` beépített Pi audio) ágra, élő **`is-active` ellenőrzéssel** és azonnali **rollbackkel** direkt ALSA-ra hiba esetén.
- **`.wav` FIR szobakorrekció (REW / Acourate / AutoEQ):**
  - Beépített `.wav` feltöltés, törlés és profilválasztó (max 16 MB; `16/24/32-bit PCM`, `32/64-bit IEEE Float`, `WAVE_FORMAT_EXTENSIBLE`, monó és sztereó).
  - Kijelzi a mintavételi frekvenciát, a tap-számot és a csatornaszámot; figyelmeztet, ha **`> 65 536` tap** magasabb terhelést okozhat Pi 3B+-on.
- **1-gombos `Esti Loudness (ISO 226)`:** független kapcsoló a *Most szól* képernyőn és a DSP ablakban (`60 Hz +4 dB` low-shelf, `140 Hz +1.5 dB`, `11 kHz +2 dB` high-shelf + automatikus **`-4.5 dB` anti-clipping headroom**).
- **10 sávos Parametrikus EQ & REW / AutoEQ szöveg-import:** élő SVG frekvenciamenet-görbe (az Esti Loudness görbét is mutatja), 5 gyári preset (*Pure Direct, Warm Tube, Room Correction 55 Hz, Night Loudness, Harman Headphone*) és beilleszthető REW szűrősorok.
- **Roon-stílusú Jelút inspektor (Signal Path) & DR mérés:** minden aktív lépés és `DR` dinamikatartomány érték (`ffmpeg astats`) megjelenítése.

### 3. Könyvtár, Metaadatok, Dalszöveg & Felfedezés
- **Villámgyors NAS indexelés & böngészés:** streamelt MPD `listallinfo` + memóriás gyorsítótár, automatikus boot-kori SMB/NFS csatolás, SMB verzió választó (`auto` / `3.0` / `2.1` / `2.0` / `1.0`), írható (RW) csatolás.
- **Csak `album_artist` alapú előadók + Apple-stílusú A–Z sáv:** pontos első kattintásos görgetés (`content-visibility` becslés nélkül), visszalépéskor pontosan az aktuális előadóhoz áll vissza, `various` albumok közös **Válogatások** mappába kerülnek, `, The` nevek helyes rendezése/képkeresése, előadó-duplikációk összevonása.
- **Többlemezes albumok egyesítése:** `CD1/CD2` / `Disc 1/Disc 2` mappák **egy albumként** jelennek meg, helyes lemezsorrendben és szekció-elválasztókkal.
- **Aktív dal kiemelése & utolsó dal megőrzése:** az album nézetben animált EQ-jelzővel kiemeli az éppen szóló dalt; a lejátszási sor végén sem ugrik üres állapotra — megőrzi a legutolsó dalt **`Vissza az albumhoz`** gombbal.
- **Borító- és metaadat-kezelés:**
  - Automatikus borító- és előadófotó-letöltés (beágyazott FLAC, Cover Art Archive, Deezer, iTunes, Wikipedia) + megszakítható tömeges **Hiányzó borító beszerzés**.
  - **Borító beállítása booklet/extra scan képből**, **online képkeresés**, **URL beillesztés**, vagy **saját képfeltöltés**.
  - **Infó javítása (Identify):** félreazonosított előadó/album (pl. magyar vs külföldi névazonosság) pontosítása Wikipedia kereséssel vagy URL-lel, SQLite-ban tárolva.
- **Szinkronizált dalszöveg + 1-gombos magyar fordítás:** **LRCLIB** időbélyeges dalszöveg (remastered/deluxe kiadásoknál is időzített találat keresésével), **1 kattintásos `Fordítás magyarra`** gomb (megőrzi az összes `[mm:ss.xx]` időbélyeget, Zen módban is működik, SQLite cache-ben tárolva).
- **Digitális Booklet (PDF) & Extra scan nézegető** path-traversal védelemmel.
- **Felfedezés & Statisztikák:** *Album Roulette*, Top előadók/albumok, összes hallgatási idő, okos albumszűrők (`Hi-Res`, évtized, `DR10+`, `Sosem hallgatott`, `Kedvencek`), **ListenBrainz** és **Last.fm** scrobbling.

### 4. Webrádió, Playlistek, Időzítők & Karbantartás
- **Egységes, fotórealisztikus Vintage Csöves Webrádió:** bármelyik téma aktív, webrádióra kapcsolva egy **1950-es évekbeli európai diófa/réz csöves rádió** jelenik meg:
  - Valós bal/jobb sztereó jelszintekkel vezérelt zöld **`EM84` Magic Eye (varázsszem)**.
  - Adófrekvencia alapján (vagy determinisztikusan `88.4–107.6 MHz` között) simán **csúszó narancs-piros FM mutató**.
  - Meleg háttérvilágítás lejátszás közben, interaktív **tekerők** (`Lejátszás / Szünet` és `Webrádió adók`).
- **Radio Browser kereső:** magyar és nemzetközi adók, audiofil `FLAC` szűrés, kedvencek, egyéni HTTP/HTTPS URL.
- **Playlistek (EBU R128 / ReplayGain 2.0):** automata hangerő-illesztés csak playlisteknél (`-18 / -16 / -14 LUFS`, anti-clipping védelem); albumoknál 100% bit-perfect.
- **Ébresztés & Elalvásidőzítő (Sleep):** szerkeszthető ébresztések, **gépelős/ajánlós albumválasztó** 1000+ albumhoz, album / playlist / kedvenc rádió forrás, `15–90 perc` alvásidőzítő (`+15 perc` hosszabbítással).
- **Gyorsított, nem-blokkoló `FLAC + CUE` daraboló:**
  - Villámgyors `os.scandir` kereső élő WebSocket-haladással (`cue_scan`), kihagyva a `scan`/`artwork`/`booklet`/`.cue_backup` almappákat.
  - **Mappák / NAS** nézetből megnyitva azonnal csak az aktuális mappát vizsgálja át (< 1 mp), *„Teljes könyvtár keresése”* opcióval.
  - **UTF-16 BOM** `.cue` támogatás, több FLAC+CUE páros mappa felismerés, gyors `-ss` input seeking (`ffmpeg -threads 2`), törlés vagy `.cue_backup` mentés.
- **Könyvtár egészség (`flac -t`), éjszakai automata újraolvasás & 1-gombos JSON Backup/Restore.**

### 5. Témák, Nyelvek & Mobil PWA
- **4 fotórealisztikus téma + Téma Stúdió** (saját háttérkép, elmosás, kiemelőszín, mentett presetek):
  1. **Kazettás magnó (`retro-tube`)** — 1970-es évekbeli *Technics RS-263AU* fotórealisztikus deck, forgó orsókkal, dupla borostyán VU-méterrel, 3 számjegyű számlálóval és interaktív zongorabillentyűkkel; WCAG AA ≥ 4.53:1 világos UI kontraszt.
  2. **Szalagos magnó (`mcintosh-vu`)** — *Revox B77* ihletésű deck forgó kék 10,5"-os NAB orsókkal, szalagtekercs-átmérő változással, 4 számjegyű számlálóval és beépített kettős VU-méterrel.
  3. **Streamer (`scandi-editorial`)** — *Eversolo DMP-A6 Gen 2* stílusú előlapi OLED kijelzővel, valós dB sávokkal és interaktív tekerőgombbal.
  4. **Lemezjátszó (`vinyl-lounge`)** — felülnézeti diófa asztal, lemezjátszó forgó bakelittel, **album A/B oldal-követéssel és 3D lemezfordítással félidőnél**, a barázdált sávokra kalibrált hangszedőkar-követéssel, alatta elcsúsztatott papírtokkal, előadói lemez-stakkal és kristály whiskys pohárral.
- **6 nyelv (100% paritás, 614 kulcs/nyelv):** Magyar (`hu`), English (`en`), Deutsch (`de`), Español (`es`), Русский (`ru`), Polski (`pl`).
- **Jól látható LED állapotjelző gombok** minden témában (`Esti Loudness` borostyán, `Pure` smaragdzöld, `Pure Direct` menta, `FIR/EQ` kék).
- **Reszponzív iPhone PWA:** kétsoros mobil fejléc (hosszú előadónevek sem törnek keskeny oszlopba), alsó sáv: `Albumok | Előadók | Sor | Keresés | Beállítások`.
- **Billentyűparancsok:** `Space`, `← / →`, `N / P`, `Z` (Zen), `L` (dalszöveg), `I` (dal infó), `/` (keresés), `?` (súgó).

---

## Technikai specifikációk

| Réteg | Technológia / Érték |
| :--- | :--- |
| **Ajánlott hardver** | Raspberry Pi 3B+ / 4 / 5, UTP Ethernet (Wi-Fi/BT kikapcsolva) |
| **Alapértelmezett audio** | Ian Canada TransportPi Digi (`dtoverlay=allo-digione`) + UcPi PSU |
| **Támogatott kimenetek** | 14 I2S DAC/Digi HAT + USB DAC + Pi 3.5 mm jack + Pi HDMI |
| **Hangmotor** | MPD 0.24.x (`audio_buffer_size 16 MB`, `input_cache 128 MB`, `ALSA buffer 1.0 s`) |
| **DSP motor (opcionális)** | CamillaDSP 2.0.3 (64-bit, `AsyncSinc`, `S24LE` / `S32LE` / `S16LE`, `.wav` FIR) |
| **AirPlay** | `shairport-sync` (AirPlay 1 ALAC 16/44.1 / AirPlay 2) |
| **Backend** | Python 3, Starlette ASGI, Uvicorn, WebSocket, SQLite, `httpx`, `mutagen` |
| **Frontend** | Zero-build Vanilla ES Modules, Service Worker PWA, Canvas VU / EM84 |
| **Valós idejű VU** | Natív `*:16:2` FIFO leágazás (`backend/vu_tap.py`), `Pure` módban kikapcsolva |
| **Prioritások** | `MPD: Nice=-15 / IO=0` • `CamillaDSP: Nice=-12 / IO=1` • `PureStream: Nice=5 / IO=6` |
| **Hálózati tároló** | SMB/CIFS (`vers=3.1.1/2.1/1.0`, `noserverino`, `rsize=1048576`) & NFS |

---

## 1. Kipróbálás Mac-en (Demo mód)

```bash
chmod +x start-demo.sh
./start-demo.sh
```

Elérés: `http://localhost:8080` (saját FLAC mappával: `./start-demo.sh --music-dir "/eleresi/ut/FLAC"`).

---

## 2. Telepítés Raspberry Pi-re (UTP-only, headless)

1. Írj ki **Raspberry Pi OS Lite (64-bit)** rendszert microSD-re (`hostname: purestream`, SSH engedélyezve, Wi-Fi kikapcsolva).
2. Másold át a projektet Mac-ről:
   ```bash
   rsync -avz --exclude '.venv' --exclude 'data' --exclude 'config.json' --exclude '__pycache__' --exclude '.DS_Store' \
     ./ pi@purestream.local:~/purestream/
   ```
3. Futtasd a telepítőt a Pi-n:
   ```bash
   ssh pi@purestream.local
   cd ~/purestream
   sudo bash pi-setup/install.sh
   sudo reboot
   ```
4. **Opcionális — CamillaDSP 64-bites szobakorrekció / FIR / Esti Loudness telepítése:**
   ```bash
   ssh -t pi@purestream.local "sudo bash /opt/purestream/pi-setup/install-camilladsp.sh"
   ```
   *(Alapértelmezésben készenlétben marad — Pure Direct módban 100% érintetlen ALSA útvonal aktív.)*

---

## 3. Frissítés a Raspberry Pi-n

```bash
rsync -avz --exclude '.venv' --exclude 'data' --exclude 'config.json' --exclude '__pycache__' --exclude '.DS_Store' \
  ./ pi@purestream.local:~/purestream/
ssh -t pi@purestream.local "sudo rsync -a --exclude '.venv' --exclude 'data' --exclude 'config.json' ~/purestream/ /opt/purestream/ && sudo chown -R purestream:audio /opt/purestream && sudo chmod +x /opt/purestream/pi-setup/apply-audio-output.sh && sudo install -m 0440 /opt/purestream/pi-setup/sudoers-purestream /etc/sudoers.d/purestream && sudo systemctl restart purestream"
```

---

## 4. iPhone PWA

1. Nyisd meg Safariban: `http://purestream.local`
2. **Megosztás → Főképernyőhöz adás** — teljes képernyős, alkalmazásként futó vezérlőfelület.

---

## Projekt felépítése

```text
backend/      Starlette API + WebSocket, MPD/DemoMPD, Shairport, Metadata + fordítás,
              DR/Jelút, CamillaDSP/FIR/Loudness, Booklet, History/Scrobble,
              Radio, Scheduler, CUE splitter, Health, System/DAC HAT profilok
frontend/     Vanilla ES modules SPA, 4 fotórealisztikus téma, Vintage rádió (EM84),
              Canvas VU, Zen mód, 6 nyelv (614 kulcs), PWA Service Worker
pi-setup/     install.sh, optimize-audiophile.sh, install-camilladsp.sh,
              apply-audio-output.sh, MPD/Shairport sablonok, systemd, sudoers
docs/         PureStream-Manual-HU.pdf + PureStream-Manual-EN.pdf + képernyőképek
run.py        Belépési pont (--demo, --port, --music-dir, --data-dir)
start-demo.sh Gyors Mac/Linux demo indító
```
