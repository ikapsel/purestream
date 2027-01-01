(() => {
  'use strict';

  const TRANSLATIONS = {
    hu: {
      skip_to_content: 'Ugrás a tartalomhoz',
      brand_sub: 'BIT-PERFECT HI-FI',
      nav_features: 'Funkciók',
      nav_showcase: 'Témák',
      nav_signal: 'Jelút',
      nav_hardware: 'Hardver',
      nav_install: 'Telepítés',
      nav_pdf: 'PDF Kézikönyv',
      hero_eyebrow: 'Raspberry Pi 3B+ / 4 / 5 • Bit-Perfect Hi-Fi Streamer',
      hero_title: 'Audiofil zenehallgatás. Nulla előfizetés. Teljes kontroll.',
      hero_lead:
        'A PureStream egy közvetlen MPD → ALSA bit-perfect otthoni streamer és villámgyors webes vezérlőfelület Raspberry Pi-re. 17 választható DAC HAT / USB / Pi profillal, opcionális 64-bites CamillaDSP szobakorrekcióval, ISO 226 esti loudnessszel, valamint 4 fotórealisztikus készülék-témával és vintage EM84 webrádióval.',
      hero_cta_install: 'Telepítés Raspberry Pi-re',
      hero_cta_pdf: 'PDF Kézikönyv letöltése (HU)',
      spec_pcm: 'Bit-Perfect PCM & DSD DoP',
      spec_profiles_val: '17 profil',
      spec_profiles: 'DAC HAT, USB & Pi audio',
      spec_dsp: 'CamillaDSP & ISO 226',
      spec_langs_val: '6 nyelv',
      spec_langs: '614 kulcs, iPhone PWA',
      zoom_hint: 'Nagyítás',
      showcase_kicker: 'VIZUÁLIS ÉLMÉNY',
      showcase_title: 'Négy fotórealisztikus készülék és egy csöves webrádió',
      showcase_desc:
        'Válts témát egyetlen kattintással — mindegyik valós sztereó kivezérlésjelzővel, animált mechanikával és magas kontrasztú, mobilbarát vezérlőfelülettel érkezik.',
      tab_vinyl: 'Lemezjátszó',
      tab_cassette: 'Kazettás magnó',
      tab_r2r: 'Szalagos magnó',
      tab_streamer: 'Streamer',
      tab_radio: 'Vintage Webrádió',
      tab_album: 'Album & Könyvtár',
      vinyl_sub_caption: 'A/B oldal közelkép & barázdakövetés',
      sc_vinyl_title: 'Lemezjátszó (Vinyl Player)',
      sc_vinyl_desc:
        'Felülnézeti diófa asztal forgó bakelittel, valódi album A/B oldal-követéssel és félidős 3D lemezfordítással. A hangszedőkar kizárólag a barázdált sávon halad, az előadó további lemezei alatta fekszenek, mellettük elcsúsztatott papírtok és kristály whiskys pohár.',
      sc_vinyl_li1: 'Pontos barázdakövető hangszedőkar és félidős Side A → Side B átfordítás',
      sc_vinyl_li2: 'Valós idejű dalszöveg-oldalsáv 1-gombos magyar fordítással',
      sc_vinyl_li3: 'Automatikus előadói borító-stakk a játszott lemez alatt',
      sc_cassette_title: 'Kazettás magnó (Technics RS-263AU)',
      sc_cassette_desc:
        'Az 1970-es évek ikonikus szálcsiszolt alumínium kazettás deckjének fotórealisztikus megvalósítása. A plexifedél alatt valódi, sebességarányosan forgó orsók, dupla borostyán VU-méter, 3 számjegyű számláló és kattintható zongorabillentyűk.',
      sc_cassette_li1: 'Finom patina, karcok és tükröződő szálcsiszolt fémfelület',
      sc_cassette_li2: 'WCAG AA ≥ 4.53:1 kontrasztú világos gombok és aktív LED jelzők',
      sc_cassette_li3: 'Interaktív mechanikus lejátszás- és szünetvezérlés',
      sc_r2r_title: 'Szalagos magnó (Reel to Reel)',
      sc_r2r_desc:
        'A legendás Revox B77 hangulatát idéző stúdiómagnó forgó kék 10,5"-os NAB orsókkal. A két tekercs szalagátmérője a dal előrehaladásával folyamatosan változik, miközben a kettős analóg VU-méter valós sztereó jelet követ.',
      sc_r2r_li1: 'Dinamikusan fogyó és telő szalagtekercsek a dal hossza alapján',
      sc_r2r_li2: 'Beépített 4 számjegyű szalagszámláló és dupla analóg tű',
      sc_r2r_li3: 'Natív mintavételű FIFO jelből vezérelt, nulla resampling VU',
      sc_streamer_title: 'Streamer (Modern Hi-Fi OLED)',
      sc_streamer_desc:
        'Minimalista, Eversolo DMP-A6 Gen 2 ihletésű alumínium hálózati lejátszó előlapi kijelzővel. A képernyő közvetlenül a készülék előlapján jeleníti meg a borítót, a dal- és formátuminformációt, valamint a valós idejű dB kivezérlésjelző sávokat.',
      sc_streamer_li1: 'Letisztult előlapi OLED kijelző borítóval és bitrátával',
      sc_streamer_li2: 'Valós bal/jobb sztereó dB sávos jelszintmérés',
      sc_streamer_li3: 'Interaktív forgatható hangerő- és vezérlőgomb',
      sc_radio_title: 'Egységes Vintage Csöves Webrádió',
      sc_radio_desc:
        'Bármelyik téma is aktív, webrádióra váltva azonnal egy 1950-es évekbeli európai diófa és sárgaréz csöves rádió jelenik meg. Meleg skálavilágítás, valós sztereó jelet követő zöld EM84 varázsszem és csúszó FM mutató.',
      sc_radio_li1: 'Élő zöld EM84 Magic Eye varázsszem valós sztereó modulációval',
      sc_radio_li2: '88.4–107.6 MHz között simán csúszó narancs-piros FM mutató',
      sc_radio_li3: 'Interaktív forgatógombok: Lejátszás/Szünet és adóválasztó',
      sc_album_title: 'Album nézet, Könyvtár & Booklet',
      sc_album_desc:
        'Átlátható album- és előadónézet csak album_artist rendezéssel, Apple-stílusú A–Z gyorsugrással és többlemezes albumok automatikus egyesítésével. A lejátszási sor végén is megőrzi a legutóbbi dalt Vissza az albumhoz gombbal.',
      sc_album_li1: 'Aktív dal kiemelése animált EQ-jelzővel a dallistában',
      sc_album_li2: 'Borítócsere bookletből, online kereséssel vagy saját feltöltéssel',
      sc_album_li3: 'Félreazonosított előadók és albumok Wikipedia-alapú javítása',
      features_kicker: 'FUNKCIÓLISTA',
      features_title: 'Minden, amire egy komoly otthoni streamernek szüksége van',
      features_desc:
        'Kompromisszummentes digitális jelút a mindennapi kényelemmel ötvözve — külső felhő és előfizetés nélkül.',
      f1_title: 'Bit-Perfect & Pure mód',
      f1_desc:
        'Közvetlen MPD 0.24 → ALSA hw: útvonal, 16 MB audio puffer, 128 MB RAM input_cache és 1,0 s ALSA puffer a 24-bit/96–192 kHz XRUN-mentes lejátszásért. Egyetlen koppintással aktiválható Pure Silent Daemon.',
      f2_title: '64-bit CamillaDSP & Esti Loudness',
      f2_desc:
        'Opcionális .wav FIR szobakorrekció (REW, Acourate, AutoEQ), 10 sávos parametrikus EQ élő SVG görbével és ISO 226 Esti Loudness (-4.5 dB anti-clipping headroom). Hiba esetén azonnali rollback direkt ALSA-ra.',
      f3_title: 'Intelligens Könyvtár & Metaadatok',
      f3_desc:
        'SMB/CIFS és NFS NAS támogatás, album_artist alapú előadólista, pontos A–Z sáv, CD1/CD2 egyesítés, automata borítókeresés, borítócsere bookletből és Identify (Wikipedia) javítás SQLite cache-sel.',
      f4_title: 'Szinkronizált dalszöveg + fordítás',
      f4_desc:
        'LRCLIB időbélyeges dalszövegek remastered kiadásoknál is, 1-gombos magyar fordítással, amely megőrzi az összes [mm:ss.xx] időbélyeget. Teljes képernyős Zen mód, digitális PDF Booklet és Extra scan nézegető.',
      f5_title: 'Webrádió, Playlistek & Ébresztés',
      f5_desc:
        'Radio Browser magyar/nemzetközi és FLAC adókereső, EBU R128 / ReplayGain 2.0 kizárólag playlisteknél (albumoknál bit-perfect), szerkeszthető gépelős album-ébresztő 1000+ lemezhez és Sleep időzítő.',
      f6_title: 'FLAC + CUE daraboló & AirPlay',
      f6_desc:
        'Villámgyors os.scandir keresés élő WebSocket-haladással, UTF-16 BOM .cue támogatás, ffmpeg -ss vágás, flac -t egészség-ellenőrzés, 1-gombos JSON Backup/Restore, shairport-sync AirPlay 1/2 és UcPi felügyelet.',
      signal_kicker: 'KETTŐS JELÚT',
      signal_title: 'Teljesen átlátható digitális lánc',
      signal_desc:
        'Válts a Pure Direct, a Pure Silent Daemon és a 64-bites CamillaDSP ág között — a LED állapotjelzők és a Roon-stílusú Jelút inspektor mindig pontosan mutatják az aktív feldolgozást.',
      sig_tab_direct: 'Pure Direct',
      sig_tab_silent: 'Pure Silent Daemon',
      sig_tab_dsp: 'CamillaDSP 64-bit FIR + Loudness',
      node_nas: 'SMB 3.1.1 / NFS • noserverino',
      node_mpd_ram: '128 MB RAM Cache • 16 MB Buffer',
      node_alsa_zero: 'Zero Resample • 1.0 s Buffer',
      node_dac_bp: '100% Bit-Perfect',
      node_vu_off: 'VU FIFO ki • Háttér API szünet',
      node_dac_min: 'Minimális CPU / IRQ zaj',
      node_mpd_src: 'MPD → ALSA Loopback',
      node_dsp_64: '64-bit FIR .wav • PEQ • ISO 226',
      node_headroom: '-4.5 dB anti-clipping védelem',
      node_alsa_fmt: 'S24LE / S32LE / S16LE auto',
      sig_note_direct:
        'Alapértelmezett mód: a CamillaDSP szolgáltatás teljesen leállítva marad, így a PCM / DSD DoP adatfolyam minden átalakítás nélkül, natív órajellel jut el a DAC-hoz.',
      sig_note_silent:
        'Egyetlen koppintás a felső sávban: kikapcsolja a DSP/FIR/Loudness feldolgozást (a feltöltött FIR fájlok megmaradnak), leállítja a vu_tap.py FIFO olvasását, és szünetelteti a háttér metaadat- és dalszöveg-lekéréseket.',
      sig_note_dsp:
        'Bekapcsoláskor a rendszer élő is-active ellenőrzéssel indítja a CamillaDSP motort (Nice=-12 / IO=1) a profilnak megfelelő mintavételi formátummal; hiba esetén 0,4 mp alatt automatikusan visszaáll direkt ALSA-ra.',
      hw_kicker: 'HARDVERTÁMOGATÁS',
      hw_title: '17 választható DAC HAT, USB és beépített Pi kimenet',
      hw_desc:
        'A Beállítások menüből kiválasztható profil biztonságosan frissíti a config.txt, MPD, Shairport és CamillaDSP beállításokat — dtoverlay váltásnál egykattintásos újraindítással.',
      hw_all: 'Összes (17)',
      hw_hat: 'I2S DAC / Digi HAT (14)',
      hw_usb: 'USB DAC (1)',
      hw_builtin: 'Beépített Pi (2)',
      tech_audio_title: 'Hangmotor & Prioritások',
      tech_stack_title: 'Szoftverstack & Felület',
      dt_hw: 'Ajánlott hardver',
      dt_mpd: 'Hangmotor',
      dt_dsp: 'DSP motor',
      dt_prio: 'Prioritások',
      dt_airplay: 'AirPlay',
      dt_backend: 'Backend',
      dt_frontend: 'Frontend',
      dt_vu: 'Valós idejű VU',
      dt_nas: 'Hálózati tároló',
      dt_i18n: 'Nyelvek',
      inst_kicker: 'GYORS INDÍTÁS',
      inst_title: 'Telepítés percek alatt',
      inst_desc:
        'Próbáld ki helyben Mac-en vagy Linuxon demo módban, vagy telepítsd headless UTP-only Raspberry Pi OS Lite rendszerre.',
      inst_1_title: 'Mac / Linux Demo',
      inst_1_note: 'Elérés: http://localhost:8080 (saját mappával: --music-dir).',
      inst_2_title: 'Raspberry Pi teljes telepítés',
      inst_2_note: '64-bit Raspberry Pi OS Lite (hostname: purestream, UTP Ethernet).',
      inst_3_title: 'Opcionális CamillaDSP 64-bit',
      inst_3_note: 'Alapértelmezésben készenlétben marad — Pure Direct módban 100% érintetlen ALSA útvonal.',
      copy_btn: 'Másolás',
      copied_btn: 'Másolva',
      manual_kicker: 'DOKUMENTÁCIÓ',
      manual_title: 'Illusztrált magyar használati utasítás & technikai leírás',
      manual_desc:
        '7 oldalas A4-es PDF kézikönyv képernyőképekkel, minden audiofil beállítással, DSP és DAC HAT profillal, valamint hibaelhárítási útmutatóval.',
      manual_btn: 'PDF letöltése (3.3 MB)',
      footer_tagline: 'Előfizetés-mentes, nyílt forrású szemléletű bit-perfect Hi-Fi streamer Raspberry Pi-re.',
      footer_pdf: 'PDF Kézikönyv',
      footer_top: 'Vissza a tetejére',
      lb_vinyl_player: 'PureStream — Lemezjátszó (vinyl-lounge) élő nézet dalszöveggel',
      lb_vinyl_side_a: 'PureStream — Lemezjátszó közelkép A/B oldal-követéssel és barázdára kalibrált hangszedőkarral',
      lb_cassette: 'PureStream — Kazettás magnó (Technics RS-263AU ihletésű téma)',
      lb_r2r: 'PureStream — Szalagos magnó (Revox B77 ihletésű téma)',
      lb_streamer: 'PureStream — Streamer (Eversolo DMP-A6 Gen 2 stílusú OLED téma)',
      lb_radio: 'PureStream — Egységes 1950-es évekbeli vintage csöves webrádió (EM84 Magic Eye)',
      lb_album: 'PureStream — Album részletek, dallista és aktív dal kiemelés',
    },
    en: {
      skip_to_content: 'Skip to content',
      brand_sub: 'BIT-PERFECT HI-FI',
      nav_features: 'Features',
      nav_showcase: 'Themes',
      nav_signal: 'Signal Path',
      nav_hardware: 'Hardware',
      nav_install: 'Install',
      nav_pdf: 'PDF Manual (HU)',
      hero_eyebrow: 'Raspberry Pi 3B+ / 4 / 5 • Bit-Perfect Hi-Fi Streamer',
      hero_title: 'Audiophile listening. Zero subscriptions. Full control.',
      hero_lead:
        'PureStream is a direct MPD → ALSA bit-perfect home streamer and fast web UI for Raspberry Pi. Includes 17 selectable DAC HAT / USB / Pi audio profiles, optional 64-bit CamillaDSP room correction, ISO 226 night loudness, 4 photorealistic decks, and a vintage EM84 web radio.',
      hero_cta_install: 'Install on Raspberry Pi',
      hero_cta_pdf: 'Download PDF Manual (HU)',
      spec_pcm: 'Bit-Perfect PCM & DSD DoP',
      spec_profiles_val: '17 profiles',
      spec_profiles: 'DAC HAT, USB & Pi audio',
      spec_dsp: 'CamillaDSP & ISO 226',
      spec_langs_val: '6 languages',
      spec_langs: '614 keys, iPhone PWA',
      zoom_hint: 'Expand',
      showcase_kicker: 'VISUAL EXPERIENCE',
      showcase_title: 'Four photorealistic decks and a tube web radio',
      showcase_desc:
        'Switch themes in one click — each paired with real stereo metering, animated mechanics, and a high-contrast, mobile-friendly control interface.',
      tab_vinyl: 'Vinyl Player',
      tab_cassette: 'Cassette Deck',
      tab_r2r: 'Reel to Reel',
      tab_streamer: 'Streamer',
      tab_radio: 'Vintage Web Radio',
      tab_album: 'Album & Library',
      vinyl_sub_caption: 'Side A/B close-up & groove tracking',
      sc_vinyl_title: 'Vinyl Player (vinyl-lounge)',
      sc_vinyl_desc:
        'Overhead walnut table with spinning vinyl, album Side A/B tracking, and a 3D flip at the midpoint. The tonearm tracks strictly across the grooved area, accompanied by the artist’s other sleeves, a sliding paper inner sleeve, and a crystal whisky glass.',
      sc_vinyl_li1: 'Groove-calibrated tonearm and midpoint Side A → Side B flip',
      sc_vinyl_li2: 'Live synced lyrics sidebar with 1-click Hungarian translation',
      sc_vinyl_li3: 'Automatic artist cover stack beneath the playing record',
      sc_cassette_title: 'Cassette Deck (Technics RS-263AU)',
      sc_cassette_desc:
        'Photorealistic tribute to the classic 1970s brushed-aluminum deck. Features spinning cassette reels beneath the window, dual amber VU meters, a 3-digit counter, and interactive piano-key transport controls.',
      sc_cassette_li1: 'Subtle patina, micro-scratches, and reflective brushed metal',
      sc_cassette_li2: 'WCAG AA ≥ 4.53:1 contrast light UI and crisp LED mode pills',
      sc_cassette_li3: 'Interactive mechanical play and pause transport keys',
      sc_r2r_title: 'Reel to Reel (Revox B77 style)',
      sc_r2r_desc:
        'Studio open-reel deck with spinning blue 10.5" NAB reels. Supply and take-up tape pack diameters evolve continuously with playback progress alongside dual analog VU meters driven by real stereo signal.',
      sc_r2r_li1: 'Dynamically shrinking and growing tape packs during playback',
      sc_r2r_li2: 'Integrated 4-digit tape counter and dual needle meters',
      sc_r2r_li3: 'Native-rate FIFO tap for zero-resampling stereo metering',
      sc_streamer_title: 'Streamer (Modern Hi-Fi OLED)',
      sc_streamer_desc:
        'Minimalist Eversolo DMP-A6 Gen 2-inspired aluminum network streamer with a recessed front OLED display showing cover art, track format info, and real-time stereo dB bar meters.',
      sc_streamer_li1: 'Clean front-panel OLED display with cover art and bitrate',
      sc_streamer_li2: 'Real-time left/right stereo dB bar metering',
      sc_streamer_li3: 'Interactive rotary knob for playback and control',
      sc_radio_title: 'Unified Vintage Tube Web Radio',
      sc_radio_desc:
        'Whenever Web Radio is active—under any theme—PureStream switches to a photorealistic 1950s European walnut & brass tube radio with warm dial lighting, a live green EM84 Magic Eye, and a gliding FM pointer.',
      sc_radio_li1: 'Live green EM84 Magic Eye driven by real stereo signal',
      sc_radio_li2: 'Smoothly gliding orange-red FM dial pointer (88.4–107.6 MHz)',
      sc_radio_li3: 'Interactive rotary knobs for Play/Pause and station browsing',
      sc_album_title: 'Album View, Library & Booklet',
      sc_album_desc:
        'Clean album and artist views sorted strictly by album_artist, Apple-style A–Z index bar, and automatic merging of multi-disc albums. Preserves the last played track at queue end with a Back to Album button.',
      sc_album_li1: 'Active track highlighted with an animated EQ indicator',
      sc_album_li2: 'Set cover art from booklet scans, online search, or upload',
      sc_album_li3: 'Wikipedia-based Identify tool to fix mismatched artists/albums',
      features_kicker: 'FEATURES',
      features_title: 'Everything a serious home streamer needs',
      features_desc:
        'Uncompromising digital audio combined with everyday convenience — no cloud lock-in, no subscriptions.',
      f1_title: 'Bit-Perfect & Pure Mode',
      f1_desc:
        'Direct MPD 0.24 → ALSA hw: path, 16 MB audio buffer, 128 MB RAM input_cache, and 1.0 s ALSA buffer for XRUN-free 24-bit/96–192 kHz playback. One-tap Pure Silent Daemon mode.',
      f2_title: '64-bit CamillaDSP & Night Loudness',
      f2_desc:
        'Optional .wav FIR room correction (REW, Acourate, AutoEQ), 10-band parametric EQ with live SVG curve, and ISO 226 Night Loudness (-4.5 dB anti-clipping headroom) with automatic rollback.',
      f3_title: 'Smart Library & Metadata',
      f3_desc:
        'SMB/CIFS & NFS NAS mounts, album_artist library, accurate A–Z index, CD1/CD2 merging, automatic artwork fetching, booklet cover picker, and Wikipedia Identify overrides in SQLite.',
      f4_title: 'Synced Lyrics + Translation',
      f4_desc:
        'LRCLIB time-synced lyrics (even for remastered/deluxe editions) with 1-click Hungarian translation preserving all [mm:ss.xx] timestamps, fullscreen Zen mode, and PDF Booklet viewer.',
      f5_title: 'Web Radio, Playlists & Alarms',
      f5_desc:
        'Radio Browser station search with FLAC filter, EBU R128 / ReplayGain 2.0 on playlists only (albums stay bit-perfect), editable type-to-search album alarms, and Sleep timer.',
      f6_title: 'FLAC + CUE Splitter & AirPlay',
      f6_desc:
        'Fast os.scandir scanning with live WebSocket progress, UTF-16 BOM .cue support, ffmpeg -ss splitting, flac -t health checks, 1-click JSON backup, shairport-sync AirPlay 1/2, and UcPi power monitoring.',
      signal_kicker: 'DUAL SIGNAL PATH',
      signal_title: 'Fully transparent digital chain',
      signal_desc:
        'Switch cleanly between Pure Direct, Pure Silent Daemon, and the 64-bit CamillaDSP path — LED indicators and the Roon-style Signal Path inspector always show active processing.',
      sig_tab_direct: 'Pure Direct',
      sig_tab_silent: 'Pure Silent Daemon',
      sig_tab_dsp: 'CamillaDSP 64-bit FIR + Loudness',
      node_nas: 'SMB 3.1.1 / NFS • noserverino',
      node_mpd_ram: '128 MB RAM Cache • 16 MB Buffer',
      node_alsa_zero: 'Zero Resample • 1.0 s Buffer',
      node_dac_bp: '100% Bit-Perfect',
      node_vu_off: 'VU FIFO off • Background API paused',
      node_dac_min: 'Minimal CPU / IRQ noise',
      node_mpd_src: 'MPD → ALSA Loopback',
      node_dsp_64: '64-bit FIR .wav • PEQ • ISO 226',
      node_headroom: '-4.5 dB anti-clipping headroom',
      node_alsa_fmt: 'S24LE / S32LE / S16LE auto',
      sig_note_direct:
        'Default mode: CamillaDSP remains stopped so PCM / DSD DoP audio flows straight to your DAC with zero resampling or software volume.',
      sig_note_silent:
        'One tap in the top bar disables DSP/FIR/Loudness processing (uploaded FIR files remain safe), stops vu_tap.py FIFO polling, and pauses background metadata/lyrics requests.',
      sig_note_dsp:
        'When enabled, CamillaDSP starts (Nice=-12 / IO=1) with the exact sample format required by your output profile, backed by a live is-active check and 0.4 s automatic rollback.',
      hw_kicker: 'HARDWARE SUPPORT',
      hw_title: '17 selectable DAC HAT, USB, and built-in Pi outputs',
      hw_desc:
        'Selecting a profile in Settings safely updates config.txt, MPD, Shairport, and CamillaDSP — with a one-click reboot button whenever dtoverlay changes.',
      hw_all: 'All (17)',
      hw_hat: 'I2S DAC / Digi HAT (14)',
      hw_usb: 'USB DAC (1)',
      hw_builtin: 'Built-in Pi (2)',
      tech_audio_title: 'Audio Engine & Priorities',
      tech_stack_title: 'Software Stack & UI',
      dt_hw: 'Recommended hardware',
      dt_mpd: 'Audio engine',
      dt_dsp: 'DSP engine',
      dt_prio: 'Priorities',
      dt_airplay: 'AirPlay',
      dt_backend: 'Backend',
      dt_frontend: 'Frontend',
      dt_vu: 'Real-time VU',
      dt_nas: 'Network storage',
      dt_i18n: 'Languages',
      inst_kicker: 'QUICK START',
      inst_title: 'Up and running in minutes',
      inst_desc:
        'Try it locally on Mac or Linux in demo mode, or deploy headless on UTP-only Raspberry Pi OS Lite.',
      inst_1_title: 'Mac / Linux Demo',
      inst_1_note: 'Open http://localhost:8080 (use --music-dir for your own FLAC folder).',
      inst_2_title: 'Full Raspberry Pi Install',
      inst_2_note: '64-bit Raspberry Pi OS Lite (hostname: purestream, UTP Ethernet).',
      inst_3_title: 'Optional CamillaDSP 64-bit',
      inst_3_note: 'Stays idle by default — Pure Direct mode always uses the untouched ALSA path.',
      copy_btn: 'Copy',
      copied_btn: 'Copied',
      manual_kicker: 'DOCUMENTATION',
      manual_title: 'Illustrated Hungarian manual & technical guide',
      manual_desc:
        '7-page A4 PDF documentation with live screenshots, audiophile tuning details, DSP & DAC HAT profiles, and troubleshooting tips.',
      manual_btn: 'Download PDF (3.3 MB)',
      footer_tagline: 'Subscription-free, bit-perfect Hi-Fi streamer built for Raspberry Pi.',
      footer_pdf: 'PDF Manual (HU)',
      footer_top: 'Back to top',
      lb_vinyl_player: 'PureStream — Vinyl Player (vinyl-lounge) live view with lyrics',
      lb_vinyl_side_a: 'PureStream — Vinyl Player close-up with Side A/B tracking and calibrated tonearm',
      lb_cassette: 'PureStream — Cassette Deck (Technics RS-263AU inspired theme)',
      lb_r2r: 'PureStream — Reel to Reel (Revox B77 inspired theme)',
      lb_streamer: 'PureStream — Streamer (Eversolo DMP-A6 Gen 2 style OLED theme)',
      lb_radio: 'PureStream — Unified 1950s vintage tube web radio (EM84 Magic Eye)',
      lb_album: 'PureStream — Album detail view with active track highlight',
    },
  };

  let currentLang = 'hu';
  try {
    const saved = localStorage.getItem('purestream_site_lang');
    if (saved === 'hu' || saved === 'en') currentLang = saved;
  } catch {
    /* ignore storage errors */
  }

  function applyLanguage(lang) {
    currentLang = lang === 'en' ? 'en' : 'hu';
    document.documentElement.lang = currentLang;
    const dict = TRANSLATIONS[currentLang];

    document.querySelectorAll('[data-i18n]').forEach((el) => {
      const key = el.getAttribute('data-i18n');
      if (key && dict[key] !== undefined) {
        if (el.classList.contains('copy-btn') && el.classList.contains('copied')) return;
        el.textContent = dict[key];
      }
    });

    document.querySelectorAll('.lang-btn').forEach((btn) => {
      btn.setAttribute('aria-pressed', String(btn.dataset.lang === currentLang));
    });

    try {
      localStorage.setItem('purestream_site_lang', currentLang);
    } catch {
      /* ignore storage errors */
    }
  }

  document.querySelectorAll('.lang-btn').forEach((btn) => {
    btn.addEventListener('click', () => applyLanguage(btn.dataset.lang));
  });
  applyLanguage(currentLang);

  // Mobile nav menu toggle
  const navToggle = document.getElementById('nav-toggle');
  const mobileMenu = document.getElementById('mobile-menu');
  if (navToggle && mobileMenu) {
    navToggle.addEventListener('click', () => {
      const expanded = navToggle.getAttribute('aria-expanded') === 'true';
      navToggle.setAttribute('aria-expanded', String(!expanded));
      mobileMenu.hidden = expanded;
    });
    mobileMenu.querySelectorAll('a').forEach((link) => {
      link.addEventListener('click', () => {
        navToggle.setAttribute('aria-expanded', 'false');
        mobileMenu.hidden = true;
      });
    });
  }

  // Accessible tabs with hidden="until-found" + beforematch sync
  document.querySelectorAll('[data-tabs-group]').forEach((group) => {
    const tabs = Array.from(group.querySelectorAll('[role="tab"]'));
    const panels = tabs.map((t) => document.getElementById(t.dataset.panel)).filter(Boolean);

    function selectTab(selected, focus = false) {
      tabs.forEach((tab, idx) => {
        const isActive = tab === selected;
        tab.setAttribute('aria-selected', String(isActive));
        tab.tabIndex = isActive ? 0 : -1;
        const panel = panels[idx];
        if (panel) {
          if (isActive) {
            panel.removeAttribute('hidden');
          } else {
            panel.setAttribute('hidden', 'until-found');
          }
        }
      });
      if (focus) selected.focus();
      selected.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }

    tabs.forEach((tab, idx) => {
      tab.addEventListener('click', () => selectTab(tab));
      tab.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowRight') {
          e.preventDefault();
          selectTab(tabs[(idx + 1) % tabs.length], true);
        } else if (e.key === 'ArrowLeft') {
          e.preventDefault();
          selectTab(tabs[(idx - 1 + tabs.length) % tabs.length], true);
        } else if (e.key === 'Home') {
          e.preventDefault();
          selectTab(tabs[0], true);
        } else if (e.key === 'End') {
          e.preventDefault();
          selectTab(tabs[tabs.length - 1], true);
        }
      });
    });

    panels.forEach((panel, idx) => {
      panel.addEventListener('beforematch', () => selectTab(tabs[idx]));
    });
  });

  // Hardware filter tabs
  const hwButtons = Array.from(document.querySelectorAll('.hw-filter-btn'));
  const hwItems = Array.from(document.querySelectorAll('#hw-grid .hw-item'));

  function filterHardware(selectedBtn, focus = false) {
    const filter = selectedBtn.dataset.hwFilter || 'all';
    hwButtons.forEach((btn) => {
      const isActive = btn === selectedBtn;
      btn.setAttribute('aria-selected', String(isActive));
      btn.tabIndex = isActive ? 0 : -1;
    });
    hwItems.forEach((item) => {
      const match = filter === 'all' || item.dataset.category === filter;
      item.hidden = !match;
    });
    if (focus) selectedBtn.focus();
  }

  hwButtons.forEach((btn, idx) => {
    btn.addEventListener('click', () => filterHardware(btn));
    btn.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight') {
        e.preventDefault();
        filterHardware(hwButtons[(idx + 1) % hwButtons.length], true);
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        filterHardware(hwButtons[(idx - 1 + hwButtons.length) % hwButtons.length], true);
      } else if (e.key === 'Home') {
        e.preventDefault();
        filterHardware(hwButtons[0], true);
      } else if (e.key === 'End') {
        e.preventDefault();
        filterHardware(hwButtons[hwButtons.length - 1], true);
      }
    });
  });

  // Scroll fade affordance fallback for browsers without scroll-driven animations
  if (!CSS.supports || !CSS.supports('animation-timeline', 'scroll()')) {
    document.querySelectorAll('.scroller').forEach((scroller) => {
      const first = scroller.firstElementChild;
      const last = scroller.lastElementChild;
      if (!first || !last) return;
      const observer = new IntersectionObserver(
        (entries) => {
          entries.forEach(({ target, intersectionRatio }) => {
            if (target === first) scroller.classList.toggle('more-start', intersectionRatio < 1);
            if (target === last) scroller.classList.toggle('more-end', intersectionRatio < 1);
          });
        },
        { root: scroller, threshold: 1, rootMargin: '1px' }
      );
      observer.observe(first);
      observer.observe(last);
    });
  }

  // Copy-to-clipboard buttons
  document.querySelectorAll('.copy-btn').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const target = document.getElementById(btn.dataset.copyTarget);
      if (!target) return;
      const text = target.textContent.trim();
      try {
        await navigator.clipboard.writeText(text);
      } catch {
        const range = document.createRange();
        range.selectNodeContents(target);
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
        document.execCommand('copy');
        sel.removeAllRanges();
      }
      btn.classList.add('copied');
      btn.textContent = TRANSLATIONS[currentLang].copied_btn;
      setTimeout(() => {
        btn.classList.remove('copied');
        btn.textContent = TRANSLATIONS[currentLang].copy_btn;
      }, 1800);
    });
  });

  // Lightbox native <dialog closedby="any"> + Safari fallback
  const lightbox = document.getElementById('lightbox');
  const lightboxImg = document.getElementById('lightbox-img');
  const lightboxCaption = document.getElementById('lightbox-caption');

  if (lightbox && lightboxImg && lightboxCaption) {
    document.querySelectorAll('.lightbox-trigger').forEach((trigger) => {
      trigger.addEventListener('click', () => {
        const src = trigger.dataset.lightboxSrc;
        const captionKey = trigger.dataset.lightboxCaptionKey;
        const caption = (captionKey && TRANSLATIONS[currentLang][captionKey]) || '';
        lightboxImg.src = src;
        lightboxImg.alt = caption;
        lightboxCaption.textContent = caption;
        lightbox.showModal();
      });
    });

    if (!('closedBy' in HTMLDialogElement.prototype)) {
      lightbox.addEventListener('click', (event) => {
        if (event.target !== lightbox) return;
        const rect = lightbox.getBoundingClientRect();
        const inside =
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width;
        if (!inside) lightbox.close();
      });
    }
  }
})();
