# PureStream — Bit-Perfect Hi-Fi Streamer

Saját, teljesen testreszabható, nulla előfizetéses otthoni zenelejátszó **Raspberry Pi 3B+**, **Ian Canada TransportPi Digi** (`dtoverlay=allo-digione`) és **Ian Canada UcPi** ultrakondenzátoros tápegység hardverre — teljes telefonos (iPhone PWA) és asztali böngészős vezérléssel.

---

## Fő funkciók

### Audiofil lejátszás & Hardver
- **100% bit-perfect NAS FLAC lejátszás:** közvetlen `MPD → ALSA hw:X,0` kimenet, resampling és szoftveres hangerőszabályzás nélkül (gapless, 16/44.1 → 24/192 FLAC, DSD DoP). Párhuzamos `/tmp/mpd.fifo` leágazással **valós bal/jobb sztereó VU-méter** (`backend/vu_tap.py`) anélkül, hogy az ALSA bit-perfect jelet érintené.
- **Villámgyors nagy könyvtár & automatikus NAS csatolás:** 1etlen streamelt MPD `listallinfo` hívás + memóriás cache (600 album ≈ 180 ms hidegen, < 1 ms melegen), `command_list` batch lejátszás, NAS szerkesztés + SMB verzió választó (`auto` / `3.0` / `2.1` / `2.0` / `1.0`) és automatikus NAS csatolás Raspberry Pi induláskor.
- **Apple Music támogatás (`shairport-sync` / AirPlay):** automatikus forrásváltás MPD ↔ AirPlay között; AirPlay 1 módban veszteségmentes 16-bit / 44.1 kHz ALAC. AirPlay közben is működik a **szinkronizált dalszöveg**, a **Zen mód** és a **Dal infó**.
- **Roon-stílusú Jelút inspektor (Signal Path) & Dinamikatartomány (DR):** egy kattintással látható a teljes digitális lánc (`Forrás → Dekóder → EBU R128 → DSP/Pure Direct → Hangerő → ALSA / TransportPi Digi`), valamint az albumok/dalok színkódolt **DR** értéke (`ffmpeg astats`).
- **Pure Direct / Parametrikus EQ (`CamillaDSP`):** 1-gombos váltás bit-perfect **Pure Direct (Ki)** és parametrikus EQ között; 5 audiofil preset (*Pure Direct, Warm Tube, Room Correction 55 Hz, Night Loudness, Harman Headphone*), élő **SVG frekvenciamenet-görbe** és **REW / AutoEQ szűrő import** (`camilladsp.yml` generálással).
- **Hajszálpontos progress bar:** szerveridőbélyeges WebSocket + `performance.now()` / `requestAnimationFrame` óra, `visibilitychange` és `pageshow` azonnali újraszinkronizálással (iPhone feloldásnál sem csúszik el).
- **UcPi tápfeszültség-figyelés & biztonságos leállítás:** `vcgencmd get_throttled` alapú valós idejű tápállapot-jelzés a Beállítások → Rendszer kártyán, valamint megerősített leállítás gomb áramtalanítás előtt.

### Könyvtár, Metaadatok & Felfedezés
- **Dal-specifikus információk (SQLite cache):** a **Most szól** nézetben, a jobb oldali **`Infó`** fülön és a **`Dal infó`** ablakban magáról a **konkrét dalról** szóló 2–3 tömör bekezdés (**Wikipedia** a kiválasztott UI nyelven, EN fallback/kiegészítéssel), strukturált címkékkel (**hangnem**, **akkordmenet**, **BPM**, **felvétel ideje**, **stúdió**, **szerzők**, **zenészek** — **MusicBrainz** + **Deezer** kiegészítéssel).
- **Album- és előadó-leírások, nagy felbontású borítók & előadófotók:** **MusicBrainz**, **Wikipedia**, **Cover Art Archive**, **iTunes** és **Deezer** (szigorú címegyezéssel).
- **Hiányzó borító beszerzés:** háttérben futó, megszakítható tömeges borítóletöltés élő haladásjelzővel.
- **Digitális Booklet (PDF) & Extra borító nézegető:** automatikusan felismeri az album mappájában lévő `.pdf` bookletet és extra scaneket (`Back`, `Disc`, `scans/`, `artwork/`) path-traversal védelemmel.
- **Szinkronizált dalszöveg & Zen mód:** **LRCLIB** dalszöveg; Zen módban teljes albumborító és alul élőben futó dalszöveg-sáv (webrádiónál állomás-információval).
- **Felfedezés & Előzmények:** *„Mit hallgassak ma?”* (**Album Roulette**), hallgatási statisztikák (Top előadók/albumok, összes idő), `Nemrég hallgatott` lista, valamint opcionális **ListenBrainz** és **Last.fm** scrobbling.
- **Okos album-szűrők & Válogatás mappa:** szűrés **Hi-Res**, **évtized**, **DR10+**, **Sosem hallgatott**, **Kedvencek** alapján; a `various` szót tartalmazó `album_artist` albumok automatikusan egy közös **`Válogatások / Compilations`** mappába kerülnek az Előadók nézetben.

### Playlistek, Webrádió, Időzítők & Karbantartás
- **Playlistek EBU R128 / ReplayGain automata hangerő-illesztéssel:** saját listák létrehozása, szerkesztése, sorrend-módosítása, lejátszás közbeni 1 kattintásos hozzáadás. Album módban 100% bit-perfect, playlist módban automatikus hangerő-illesztés (`-18 / -16 / -14 LUFS`, anti-clipping védelemmel).
- **Webrádió (Radio Browser):** kereső több ezer adó között (magyar adók, audiofil **FLAC**, Jazz, Komolyzene, Rock, Ambient, ország-szűrés), kedvencek mentése és saját HTTP/HTTPS stream URL hozzáadása.
- **Ébresztés & Elalvásidőzítő (Sleep):** ütemezhető ébresztések (egyszer / minden nap / hétköznap / hétvége) albumról, playlistről vagy kedvenc rádióról; visszaszámláló alvásidőzítő (`15–90 perc` vagy egyéni, `+15 perc` hosszabbítással) — jól látható állapotcsíkkal és 1 kattintásos törléssel.
- **FLAC + CUE daraboló:** egyetlen nagy `.flac` + `.cue` album képfájl bit-pontos szétbontása sorszámozott, felcímkézett dalokra (`.cue_backup` biztonsági mentéssel vagy törléssel).
- **Könyvtár egészség (`flac -t`), éjszakai újraolvasás & Backup/Restore:** háttérben futó FLAC CRC-, hiányzó tag- és duplikátum-ellenőrzés; napi ütemezett NAS újraszkennelés; valamint **1 gombos teljes JSON export/import**.

### Megjelenés, Nyelvek & Kényelem
- **4 exkluzív audiofil téma (Téma Stúdió):**
  1. **Retro Csöves & VU** *(alapértelmezett)* — diófa oldallapok, szálcsiszolt titán előlap, izzó vákuumcsövek és kettős borostyán mutatós VU-méter.
  2. **Fekete Üveg & Kék VU** — *McIntosh / Nagra* stílus, zafírkék mutatós VU-méter csúcs-LED-del.
  3. **Skandináv Audiofil** — *B&O / Braun* inspirálta matt grafit dizájn szerifes tipográfiával.
  4. **Éjféli Vinyl Lounge** — eszpresszó/réz hangulat, forgó bakelitlemez és miniatűr cső-jelző.
  - Minden témához saját háttérkép tölthető fel (láthatóság és elmosás állításával), valamint saját presetek menthetők.
- **6 nyelv (100% egyezés, 520 kulcs/nyelv):** Magyar (`hu`), English (`en`), Deutsch (`de`), Español (`es`), Русский (`ru`), Polski (`pl`) — azonnali váltás újratöltés nélkül.
- **Billentyűparancsok & Media Session API:** `Space` (lejátszás/szünet), `← / →` (±10 mp), `N / P` (következő/előző), `Z` (Zen mód), `L` (dalszöveg), `I` (dal infó), `/` (keresés), `?` (súgó).

---

## 1. Kipróbálás Mac-en (Demo mód)

```bash
chmod +x start-demo.sh
./start-demo.sh
```

Megnyitás:
- Mac-en: `http://localhost:8080`
- Telefonon (azonos Wi-Fi): a terminálban kiírt `http://192.168.x.x:8080` címen.

Saját FLAC mappával:
```bash
./start-demo.sh --music-dir "/eleresi/ut/FLAC"
```

---

## 2. Telepítés Raspberry Pi 3B+-ra (UTP-only, headless)

1. Írj ki egy **Raspberry Pi OS Lite (64-bit)** rendszert egy microSD kártyára (**Raspberry Pi Imager**):
   - Hostname: `purestream`
   - User / Password: pl. `pi` + saját jelszó
   - **Enable SSH** (password authentication) — *Wi-Fi-t és Raspberry Pi Connect-et hagyd kikapcsolva*.
2. Másold át a projektet Mac-ről a Pi-re:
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
   A telepítő (`pi-setup/install.sh`) automatikusan feltelepíti az összes csomagot (`mpd`, `mpc`, `shairport-sync`, `ffmpeg`, `flac`, `cifs-utils`, `nfs-common`, `avahi-daemon`), beállítja a `dtoverlay=allo-digione` kártyát, létrehozza a systemd szolgáltatást **80-as porton** (`http://purestream.local`), majd lefuttatja a `pi-setup/optimize-audiophile.sh` UTP-only optimalizálást (Wi-Fi/BT, swap és felesleges szolgáltatások tiltása, RAM-os journald).
   - Wi-Fi / BT visszaállítása szükség esetén:
     ```bash
     sudo bash /opt/purestream/pi-setup/optimize-audiophile.sh --revert
     sudo reboot
     ```
4. **Ellenőrzés újraindítás után:**
   ```bash
   aplay -l
   sudo systemctl status purestream mpd shairport-sync --no-pager
   cat /proc/asound/card*/pcm0p/sub0/hw_params
   ```

---

## 3. Frissítés a Raspberry Pi-n

```bash
rsync -avz --exclude '.venv' --exclude 'data' --exclude 'config.json' --exclude '__pycache__' --exclude '.DS_Store' \
  ./ pi@purestream.local:~/purestream/
ssh pi@purestream.local "sudo rsync -a --exclude '.venv' --exclude 'data' --exclude 'config.json' ~/purestream/ /opt/purestream/ && sudo chown -R purestream:audio /opt/purestream && sudo systemctl restart purestream"
```

---

## 4. iPhone PWA („appként”)

1. Nyisd meg Safariban: `http://purestream.local`
2. **Megosztás** → **Főképernyőhöz adás** — teljes képernyős, címsor nélküli PWA módban indul.

---

## Projekt felépítése

```text
backend/      Starlette API + WebSocket, MPD/DemoMPD, Shairport, Metadata, DR/Signal Path,
              CamillaDSP/EQ, Booklet, History/Scrobble, Radio, Scheduler, CUE splitter, Health
frontend/     Vanilla ES modules SPA, 4 audiofil téma, SVG VU/csövek, Zen mód, 6 nyelv, PWA SW
pi-setup/     install.sh, optimize-audiophile.sh, MPD/Shairport sablonok, systemd, sudoers
run.py        Belépési pont (--demo, --port, --music-dir, --data-dir)
start-demo.sh Gyors Mac/Linux demo indító
```
