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
      nav_compare: 'Összehasonlítás',
      nav_enclosure: '3D Ház',
      nav_install: 'Telepítés',
      nav_pdf: 'PDF Kézikönyv',
      hero_eyebrow: 'Raspberry Pi 3B+ / 4 / 5 • Bit-Perfect Hi-Fi Streamer',
      hero_doc_rev: 'MPD 0.24 • CamillaDSP 2.0.3 • Ed. 2027',
      hero_title: 'Bit-perfect zenehallgatás. Előfizetés nélkül.',
      hero_lead:
        'Közvetlen MPD → ALSA otthoni hálózati lejátszó és gyors webes vezérlőfelület Raspberry Pi-re. 17 választható DAC HAT / USB / Pi profillal, opcionális 64-bites CamillaDSP szobakorrekcióval, ISO 226 esti loudnessszel és 4 fotórealisztikus készülék-témával.',
      hero_cta_install: 'Telepítés Raspberry Pi-re',
      hero_cta_pdf: 'PDF Kézikönyv (HU)',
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
      hw_col_profile: 'Profil',
      hw_col_overlay: 'Overlay / Kártya',
      hw_col_format: 'Formátum',
      hw_col_path: 'Jelút',
      hw_col_type: 'Típus',
      ref_kicker: 'REFERENCIA RENDSZER • IAN CANADA',
      ref_title: 'Miért érdemes DAC / Digi HAT-tel kiépíteni a Raspberry Pi-t?',
      ref_intro:
        'Habár a Raspberry Pi önmagában is remek, zajmentes és alacsony fogyasztású digitális alap, a beépített 3.5 mm-es hangkimenet nem audiofil célra készült. A legtöbbet egy dedikált I2S DAC vagy re-clockolt digitális transzport HAT-tel lehet kihozni belőle — csúcskategóriás megoldásként pedig az Ian Canada moduláris rendszere az egyik legjobb választás.',
      ref_pill_sub: 'Kettős Accusilicon AS318-B órajellel',
      ref_pi_desc:
        'Alacsony fogyasztású, ventilátormentes digitális streamer alap. Wi-Fi és Bluetooth letiltva, UTP Ethernetről üzemeltetve a minimális RF-zajért.',
      ref_pi_foot: 'Központi platform',
      ref_ucpi_desc:
        'Univerzális ultrakondenzátoros 5 V-os tápegység modul, amely alulról, rugós GPIO-érintkezőkön át táplálja a Pi-t rendkívül alacsony zajjal és kimeneti impedanciával.',
      ref_tpi_desc:
        'Master-mode digitális transzport HAT izolált koax RCA, Toslink optikai és I²S HDMI/GPIO kimenetekkel, 3-fokozatú 1-bit diszkrét S/PDIF re-clockerrel és 4 rétegű árnyékolt PCB-vel.',
      ref_clk45_desc:
        'Ultra alacsony fáziszajú CMOS oszcillátor a 44.1 / 88.2 / 176.4 kHz mintavételi családhoz (< −100 dBc/Hz @ 10 Hz, 88 fs RMS 10 Hz–1 MHz).',
      ref_clk49_desc:
        'Ultra alacsony fáziszajú CMOS oszcillátor a 48 / 96 / 192 kHz mintavételi családhoz (< −100 dBc/Hz @ 10 Hz, 88 fs RMS 10 Hz–1 MHz).',
      ref_view_product: 'Audiophonics adatlap',
      ref_spikes_title: '4× Hi-Fi izolációs tüske + alátét (UcPi-hez)',
      ref_spikes_desc:
        'Négy darab aranyozott rezgéscsillapító tüske alátétekkel az UcPi / Art Deco készülékház mechanikai elcsatolásához.',
      enc_banner_kicker: '3D NYOMTATOTT KÉSZÜLÉKHÁZ',
      enc_banner_title: 'Saját tervezésű Art Deco stílusú 3D ház',
      enc_banner_desc:
        'A teljes UcPi + Raspberry Pi 3B + TransportPi Digi torony egyedi, süllyesztett analóg órával, bordázott pezsgőszínű vízesés-lamellákkal és passzív hűtéssel tervezett 3D nyomtatott Art Deco házban kap helyet.',
      enc_banner_btn: '3D Ház & Alkatrészek →',
      hw_profiles_subhead: 'Összes támogatott audio profil (17)',
      enc_nav_home: '← Főoldal',
      enc_nav_gallery: 'Galéria',
      enc_nav_stack: 'Felépítés',
      enc_nav_stl: '3MF fájlok',
      enc_nav_acc: 'Alkatrészek',
      enc_nav_print: 'Nyomtatás',
      enc_nav_hw: 'Referencia hardver',
      enc_eyebrow: 'Saját tervezés • 3D nyomtatott Art Deco Hi-Fi ház',
      enc_hero_title: 'Art Deco készülékház a PureStream referencia toronyhoz',
      enc_hero_lead:
        'A Raspberry Pi 3B + Ian Canada UcPi ultrakondenzátoros tápegység + TransportPi Digi (kettős Accusilicon AS318-B órajellel) pontos méreteire tervezett, süllyesztett analóg órával, bordázott pezsgőszínű lamellákkal és passzív hűtéssel ellátott Art Deco 3D nyomtatott készülékház.',
      enc_gal_kicker: '3D CAD NÉZETEK',
      enc_gal_title: 'A készülékház minden nézetből',
      enc_gal_desc:
        'Lépcsőzött Art Deco vállrész, bordázott pezsgőszínű vízesés-lamellák, gravírozott oldalsó betétek, süllyesztett analóg óra és oldalsó szellőzőrések — kattints bármelyik képre a teljes mérethez.',
      enc_cap_hero: '3/4 perspektíva',
      enc_cap_front: 'Elölnézet órával',
      enc_cap_iso: 'Izometrikus felülnézet',
      enc_cap_rear: 'Hátlapi I/O panel',
      enc_real_badge: 'Elkészült 3D nyomtatott példány',
      lb_enc_real: 'PureStream Art Deco 3D készülékház — elkészült, kinyomtatott példány',
      lb_enc_hero: 'PureStream Art Deco 3D készülékház — 3/4 perspektíva',
      lb_enc_front: 'PureStream Art Deco 3D készülékház — elölnézet süllyesztett analóg órával',
      lb_enc_iso: 'PureStream Art Deco 3D készülékház — izometrikus felülnézet',
      lb_enc_rear: 'PureStream Art Deco 3D készülékház — hátlapi I/O kivágások',
      enc_cta_stl: '3D alkatrészek & MakerWorld',
      enc_cta_hw: 'Referencia komponensek',
      enc_stack_kicker: 'BELSŐ ELRENDEZÉS',
      enc_stack_title: 'Háromszintes Ian Canada torony felépítése',
      enc_stack_desc:
        'A készülékház pontosan illeszkedik a három egymásra épített panelhez, biztosítva a légáramlást és a hátlapi digitális kimenetek kényelmes elérését.',
      enc_layer_top:
        'Izolált Coax S/PDIF RCA • Toslink optikai • I²S HDMI & GPIO • 45.1584 MHz & 49.1520 MHz órajelek',
      enc_layer_mid: 'UTP Ethernet • Wi-Fi / BT letiltva • Alacsony zajú digitális mag (PureStream MPD 0.24)',
      enc_layer_bot: 'Alulról csatlakozó rugós GPIO tápérintkezők • 5 V ultrakondenzátoros pufferelés • Alacsony ESR',
      enc_stl_kicker: '3D ALKATRÉSZEK • MAKERWORLD',
      enc_stl_title: 'Mind a 8 nyomtatható 3MF alkatrész',
      enc_stl_desc:
        'Nézd meg mind a 8 nyomtatható alkatrész 3D előnézetét — a kész .3mf fájlok és nyomtatási profilok a MakerWorldön lesznek letölthetők.',
      enc_bundle_kicker: 'MAKERWORLD',
      enc_bundle_title: 'ArtDecoStreamer — 8 db .3mf alkatrész MakerWorldön',
      enc_bundle_desc: 'A nyomtatható .3mf fájlokat és a szeletelő-profilokat közvetlenül MakerWorldön publikáljuk.',
      enc_bundle_btn: 'Hamarosan MakerWorldön',
      stl_soon: 'Hamarosan',
      stl_makerworld_soon: 'MakerWorld — Hamarosan',
      stl_makerworld_link: 'MakerWorld ↗',
      stl_download: '3MF letöltése',
      stl_front_name: 'Front — Art Deco fő előlap',
      stl_front_desc: 'Lépcsőzött fő előlapi háztest a süllyesztett analóg óra kivágásával és oldalsó szellőzőrésekkel.',
      stl_rear_name: 'Rear — Hátlapi I/O panel',
      stl_rear_desc: 'Hátlapi burkolat pontos kivágásokkal az UTP Ethernet, digitális kimenetek és 5 V DC tápcsatlakozó számára.',
      stl_ctrl_name: 'Control plate — Alsó vezérlő-/gombpanel',
      stl_ctrl_desc: 'Alsó középső bordázott Art Deco vezérlőbetét a kerek bekapcsoló/állapotjelző nyílással.',
      stl_top_name: 'Top Ribs — Felső vízesés-lamellák',
      stl_top_desc: 'A készülékház tetején és homlokzatán átívelő 7-tagú bordázott Art Deco dísz- és szellőzőlamella.',
      stl_lribs_name: 'Left Ribs — Bal oldali alsó bordázat',
      stl_lribs_desc: 'Háromszoros ívelt sávos Art Deco lábazati díszítőelem a bal alsó élre.',
      stl_rribs_name: 'Right Ribs — Jobb oldali alsó bordázat',
      stl_rribs_desc: 'Háromszoros ívelt sávos Art Deco lábazati díszítőelem a jobb alsó élre.',
      stl_lins_name: 'Left Insert — Bal oldali gravírozott betét',
      stl_lins_desc: 'Függőleges geometrikus Art Deco dombormintás betét a bal előlapi oszlopba.',
      stl_rins_name: 'Right Insert — Jobb oldali gravírozott betét',
      stl_rins_desc: 'Függőleges geometrikus Art Deco dombormintás betét a jobb előlapi oszlopba.',
      enc_acc_kicker: 'KIEGÉSZÍTŐ ALKATRÉSZEK (BOM)',
      enc_acc_title: 'Szükséges óra, szövet, tüskék, kapcsoló és kábelek',
      enc_acc_desc:
        'A 3D nyomtatott elemek és az Ian Canada panelek mellé az alábbi hét kiegészítő kell a teljes elő-, alsó és hátlapi szereléshez.',
      acc_cloth_name: 'Hangszóró rácsszövet (előlapi szellőzőnyílások mögé)',
      acc_cloth_desc:
        'Kétrétegű, áttetsző vintage vászon hangszórószövet, amelyet belülről az előlap Top Ribs alatti nyílásai mögé kell ragasztani — porvédelem és klasszikus rádiós megjelenés.',
      acc_clock_name: 'Beépíthető mini analóg kvarcóra (foszforeszkáló számlap)',
      acc_clock_desc:
        'Kompakt, szögletes autós kvarcóra világító mutatókkal és számjegyekkel, amely pontosan a Front.3mf süllyesztett előlapi kivágásába illeszkedik.',
      acc_spikes_name: '4× Hi-Fi izolációs tüske + alátét (UcPi-hez)',
      acc_spikes_desc:
        'Négy darab aranyozott rezgéscsillapító tüske és alátét az UcPi panel / készülékház mechanikai elcsatolásához és stabil felfekvéséhez.',
      acc_sd_name: 'MicroSD / TF rugalmas hosszabbító kábel',
      acc_sd_desc:
        'Kivezeti a Raspberry Pi belső microSD kártyahelyét a hátlapi nyílásba, így a kártya a ház szétszerelése nélkül elérhető.',
      acc_rj45_name: 'Panelbe csavarozható RJ45 Ethernet hosszabbító',
      acc_rj45_desc:
        'Két csavarral közvetlenül a hátlapi Ethernet kivágásba rögzíthető, masszív apa–anya LAN hosszabbító.',
      acc_btn_name: '12 mm fekete alumínium nyomógomb (zöld LED gyűrű)',
      acc_btn_desc:
        'Süllyesztett, lapos fejű, reteszelős (self-locking) fém kapcsoló, amely pontosan a Control plate előlapi 12 mm-es furatába illeszkedik.',
      acc_wire_name: '4-eres bekötőkábel-készlet a 12 mm-es gombhoz',
      acc_wire_desc:
        'Előkrimpelhető csatlakozós vezetékek zsugorcsővel a 12 mm-es kapcsoló forrasztás nélküli, tiszta bekötéséhez.',
      acc_view_ali: 'AliExpress adatlap ↗',
      enc_print_kicker: 'AJÁNLOTT BEÁLLÍTÁSOK',
      enc_print_title: '3D nyomtatási és szerelési tippek',
      enc_print_params: 'Nyomtatási paraméterek',
      enc_dt_mat: 'Ajánlott anyag',
      enc_dd_mat: 'Matt fekete PLA+ / PETG + selyem ezüst/pezsgő rátétek',
      enc_dt_layer: 'Rétegmagasság',
      enc_dt_walls: 'Falvastagság',
      enc_dd_walls: '3–4 kontúr (perimeters) a merev rezonanciamentes vázhoz',
      enc_dt_infill: 'Kitöltés',
      enc_asm_title: 'Összeszerelés',
      enc_dt_screws: 'Rögzítés',
      enc_dd_screws: 'M2.5 sárgaréz távtartók és csavarok (panelrétegenként)',
      enc_dt_ucpi: 'UcPi illesztés',
      enc_dd_ucpi: 'Ellenőrizd a rugós 5 V / GND GPIO érintkezők pontos felfekvését',
      enc_dt_cool: 'Hűtés',
      enc_dd_cool: '100% passzív (lamellás előlap + alsó szellőzőrések — nulla ventilátorzaj)',
      enc_dt_power: 'Kikapcsolás',
      enc_dd_power: 'Áramtalanítás előtt mindig: Beállítások → Biztonságos leállítás',
      enc_back_title: 'További részletek és az összes kompatibilis DAC HAT',
      enc_back_desc:
        'Nézd meg a főoldalon az Audiophonics komponens-linkeket és a 17 támogatott audio profilt, vagy töltsd le a teljes PDF kézikönyvet.',
      enc_back_btn: '← Vissza a főoldalra',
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
      mob_kicker: 'IPHONE PWA • MOBIL VEZÉRLÉS',
      mob_title: 'Teljes vezérlés a telefonodról',
      mob_desc:
        'Valódi mobilnézetre optimalizált felület kétsoros fejléccel, mini-lejátszóval és gyors alsó menüsávval — natív alkalmazás nélkül.',
      mob_c1_title: 'Most szól & Pure mód',
      mob_c1_desc:
        'A PURE és Esti Loudness állapotjelző mindig szem előtt van; alatta a mini-lejátszóval egyből elérhető a lejátszás.',
      mob_c2_title: 'Album nézet & aktív dal',
      mob_c2_desc:
        'Hosszú előadónevek is törés nélkül elférnek a kétsoros fejlécben; a játszott dal kiemelve látszik a listában.',
      mob_c3_title: 'Beállítások & DAC HAT',
      mob_c3_desc:
        'Az alsó menüsávból közvetlenül elérhető a 17 profilos DAC HAT választó, NAS csatolás és biztonságos leállítás.',
      mob_pwa_tip:
        'iPhone telepítés: nyisd meg Safariban a http://purestream.local címet → Megosztás → Főképernyőhöz adás.',
      faq_kicker: 'GYAKORI KÉRDÉSEK',
      faq_title: 'Rövid válaszok indulás előtt',
      faq_desc:
        'A leggyakoribb kérdések a Raspberry Pi kompatibilitásról, hangkártyákról, frissítésről és az UcPi tápegységről.',
      faq_q1: 'Működik Raspberry Pi 4 és Pi 5 hardveren is?',
      faq_a1:
        'Igen. A referencia rendszer Pi 3B-n fut, de a telepítőszkript 64-bites Raspberry Pi OS Lite rendszerrel Pi 3B+, Pi 4 és Pi 5 gépeken is gond nélkül működik — erősebb Pi-n a 65 536 tap feletti FIR szűrők is könnyedén elfutnak.',
      faq_q2: 'Feltétlenül kell külön DAC HAT?',
      faq_a2:
        'Nem. A Beállításokban 17 kimeneti profil közül választhatsz: USB DAC-kal, sőt a Raspberry Pi saját 3.5 mm-es jack vagy HDMI kimenetével is azonnal indul. Igazi audiofil hanghoz azonban dedikált I2S DAC vagy digitális transzport HAT ajánlott.',
      faq_q3: 'Megy rajta Apple Music, Tidal vagy Spotify?',
      faq_a3:
        'A beépített shairport-sync révén bármelyik iPhone-os vagy Mac-es szolgáltatás (Apple Music, Tidal, Spotify) átküldhető AirPlay 1 (veszteségmentes 16/44.1 ALAC) vagy AirPlay 2 kapcsolattal — az MPD ↔ AirPlay forrásváltás automatikus.',
      faq_q4: 'Mennyi hely kell a microSD kártyán és mennyi RAM ajánlott?',
      faq_a4:
        'Minimum 16 GB-os (ajánlott 32 GB) jó minőségű microSD kártya elég a rendszernek, a metaadat- és dalszöveg-cache-nek. A zenék a NAS-ról érkeznek, ezért 1 GB RAM (Pi 3B+) is bőven elegendő a 128 MB-os MPD input_cache-hez.',
      faq_q5: 'Hogyan frissíthető adatvesztés nélkül?',
      faq_a5:
        'Az rsync parancs kihagyja a data/, config.json és .venv/ mappákat, így a NAS csatolások, lejátszási listák, kedvencek, ébresztések, dalszöveg-fordítások és feltöltött FIR szűrők minden frissítéskor megmaradnak.',
      faq_q6: 'Biztonságos az áramtalanítás Ian Canada UcPi tápegységgel?',
      faq_a6:
        'Igen. Az optimalizáló szkript szándékosan megtartja a Pi ACT és PWR LED-jeit: használd a Beállítások → Biztonságos leállítás gombot, és várd meg, míg a zöld ACT LED abbahagyja a villogást — ezután biztonságosan lekapcsolható az UcPi.',
      faq_q7: 'Mi történik, ha egy feltöltött .wav FIR szűrő hibás?',
      faq_a7:
        'A PureStream aktiváláskor élő is-active ellenőrzést futtat a CamillaDSP-n. Hiba esetén 0,4 másodperc alatt automatikusan visszaáll direkt ALSA kimenetre, így a lejátszó sosem marad néma — a felső PURE gombbal pedig bármikor kikapcsolható minden DSP.',
      asm_kicker: 'BEKÖTÉS ÉS ÖSSZESZERELÉS',
      asm_title: 'Bekötési vázlat és szerelési lépések',
      asm_desc:
        'A 12 mm-es LED kapcsoló 4 vezetékének bekötése, a hangszórószövet elhelyezése, az M2.5 távtartók és a 4 UcPi izolációs tüske.',
      asm_s1_title: 'Hangszórószövet beragasztása',
      asm_s1_desc:
        'Vágj egy ~85 × 95 mm-es darabot a vászon szövetből, és belülről rögzítsd vékony kétoldalas szalaggal vagy B-7000 ragasztóval pontosan a Top Ribs mögötti szellőzőnyílások takarásához.',
      asm_s2_title: '12 mm-es kapcsoló 4-eres bekötése',
      asm_s2_desc:
        'Csúsztasd a zöld gyűrűs gombot a Control plate furatába. A piros (+LED) és fekete (−LED) vezeték a kapcsolt 5 V/GND tüskékre megy, a két zöld (C / NO) pedig az UcPi ON/OFF kapcsolóheaderre.',
      asm_s3_title: 'M2.5 távtartók és GPIO ellenőrzés',
      asm_s3_desc:
        'Az UcPi és a Pi 3B közé M2.5 × 11 mm, a Pi 3B és a TransportPi Digi közé M2.5 × 12 mm sárgaréz távtartó ajánlott — meghúzás előtt ellenőrizd a rugós 5 V / GND GPIO érintkezők felfekvését.',
      asm_s4_title: 'Hátlapi I/O és 4× izolációs tüske',
      asm_s4_desc:
        'Csavarozd be hátul a panel-mount RJ45 hosszabbítót és vezesd ki a rugalmas MicroSD szalagkábelt. Végül helyezd a 4 aranyozott izolációs tüskét és alátétet az UcPi alsó sarkaiba.',
      comm_kicker: 'KÖZÖSSÉG & TÁMOGATÁS',
      comm_title: 'Tetszik a PureStream vagy az Art Deco ház?',
      comm_desc:
        'Egy GitHub csillag, visszajelzés vagy hamarosan egy MakerWorld Boost sokat segít a projekt továbbfejlesztésében.',
      comm_star: 'GitHub Star ↗',
      comm_mw: 'MakerWorld Boost (Hamarosan)',
      comm_mw_live: 'MakerWorld Boost ↗',
      comm_issues: 'Visszajelzés / Issues ↗',
      cmp_kicker: 'ÖSSZEHASONLÍTÁS',
      cmp_title: 'PureStream vs. Volumio, moOde és Roon',
      cmp_desc: 'Tárgyilagos áttekintés helyi FLAC / Hi-Res Raspberry Pi rendszerekre fókuszálva.',
      cmp_col_feat: 'Szempont',
      cmp_r1_label: 'Ár / Előfizetés',
      cmp_r1_ps: 'Ingyenes, nincs előfizetés',
      cmp_r1_vol: 'Ingyenes / €6.49 hó',
      cmp_r1_moode: 'Ingyenes',
      cmp_r1_roon: '$14.99 hó / $829',
      cmp_r2_label: 'Bit-Perfect MPD → ALSA',
      cmp_r2_ps: 'Igen (alapértelmezett)',
      cmp_r2_vol: 'Igen',
      cmp_r2_moode: 'Igen',
      cmp_r2_roon: 'RAAT (nem MPD)',
      cmp_r3_label: '64-bit CamillaDSP & .wav FIR',
      cmp_r3_ps: 'Beépített feltöltés + rollback',
      cmp_r3_vol: 'Plugin (FusionDSP)',
      cmp_r3_moode: 'Igen (haladó UI)',
      cmp_r3_roon: 'Igen (MUSE)',
      cmp_r4_label: '1-gombos Pure & ISO 226 Loudness',
      cmp_r4_ps: 'Igen (-4.5 dB headroom)',
      cmp_r4_vol: 'Részleges',
      cmp_r4_moode: 'Külön menüpont',
      cmp_r4_roon: 'Nincs gyári preset',
      cmp_r5_label: 'Fotórealisztikus Hi-Fi témák & EM84',
      cmp_r5_ps: '4 deck + csöves webrádió',
      cmp_r5_vol: 'PeppyMeter (kézi)',
      cmp_r5_moode: 'Standard UI',
      cmp_r5_roon: 'Modern magazinos UI',
      cmp_r6_label: 'Időzített dalszöveg + magyar fordítás',
      cmp_r6_ps: 'Igen (1-gomb, cache-elt)',
      cmp_r6_vol: 'Nincs',
      cmp_r6_moode: 'Nincs',
      cmp_r6_roon: 'Csak eredeti nyelv',
      cmp_r7_label: 'FLAC+CUE daraboló & flac -t',
      cmp_r7_ps: 'Beépített webes eszköz',
      cmp_r7_vol: 'Nincs',
      cmp_r7_moode: 'Nincs',
      cmp_r7_roon: 'Nincs',
      cmp_r8_label: 'Hardverigény (Pi 3B+)',
      cmp_r8_ps: 'Könnyű, UTP-only mód',
      cmp_r8_vol: 'Közepes / nehezebb',
      cmp_r8_moode: 'Könnyű',
      cmp_r8_roon: 'Külön Core szerver kell',
      cmp_note:
        'Megjegyzés: ha natív Tidal/Qobuz integrációra vagy sokszobás (multi-room) ökoszisztémára van szükséged, a Volumio Premium és a Roon erősebb választás. A PureStream kifejezetten saját NAS FLAC/Hi-Res gyűjteményre, AirPlay-re és webrádióra optimalizált.',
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
      manual_title: 'Illusztrált használati utasítás & technikai leírás (HU / EN)',
      manual_desc:
        '8 oldalas A4-es PDF kézikönyv magyarul és angolul: élő képernyőképekkel, referencia Ian Canada hardverleírással, Art Deco 3D házzal, DSP és DAC HAT profilokkal, valamint hibaelhárítási útmutatóval.',
      manual_btn_hu: 'PDF — Magyar (5.3 MB)',
      manual_btn_en: 'PDF — English (5.2 MB)',
      footer_tagline: 'Előfizetés-mentes, bit-perfect Hi-Fi streamer Raspberry Pi-re.',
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
      nav_compare: 'Compare',
      nav_enclosure: '3D Case',
      nav_install: 'Install',
      nav_pdf: 'PDF Manual (EN)',
      hero_eyebrow: 'Raspberry Pi 3B+ / 4 / 5 • Bit-Perfect Hi-Fi Streamer',
      hero_doc_rev: 'MPD 0.24 • CamillaDSP 2.0.3 • Ed. 2027',
      hero_title: 'Bit-perfect listening. Zero subscriptions.',
      hero_lead:
        'A direct MPD → ALSA network music player and responsive web UI for Raspberry Pi. Ships with 17 selectable DAC HAT / USB / Pi output profiles, optional 64-bit CamillaDSP room correction, ISO 226 night loudness, and 4 photorealistic decks.',
      hero_cta_install: 'Install on Raspberry Pi',
      hero_cta_pdf: 'PDF Manual (EN)',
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
      hw_col_profile: 'Profile',
      hw_col_overlay: 'Overlay / Card',
      hw_col_format: 'Format',
      hw_col_path: 'Path',
      hw_col_type: 'Type',
      ref_kicker: 'REFERENCE BUILD • IAN CANADA',
      ref_title: 'Why pair Raspberry Pi with a dedicated DAC / Digi HAT?',
      ref_intro:
        'While Raspberry Pi is a fantastic, quiet, low-power digital foundation, its built-in 3.5 mm jack is not designed for audiophile playback. Unlocking its full potential calls for a dedicated I2S DAC or re-clocked digital transport HAT — and for flagship builds, Ian Canada’s modular ecosystem is among the very best.',
      ref_pill_sub: 'With dual Accusilicon AS318-B clocks',
      ref_pi_desc:
        'Low-power, fanless digital streamer base. Wi-Fi and Bluetooth disabled, running over UTP Ethernet for minimal RF noise.',
      ref_pi_foot: 'Core platform',
      ref_ucpi_desc:
        'Universal ultracapacitor 5 V power supply board powering the Pi from underneath via spring GPIO pins for ultra-low noise and output impedance.',
      ref_tpi_desc:
        'Master-mode digital transport HAT with isolated coax RCA, Toslink optical, and I²S HDMI/GPIO outputs, 3-stage 1-bit discrete S/PDIF re-clocker, and 4-layer shielded PCB.',
      ref_clk45_desc:
        'Ultra-low phase noise CMOS oscillator for the 44.1 / 88.2 / 176.4 kHz family (< −100 dBc/Hz @ 10 Hz, 88 fs RMS 10 Hz–1 MHz).',
      ref_clk49_desc:
        'Ultra-low phase noise CMOS oscillator for the 48 / 96 / 192 kHz family (< −100 dBc/Hz @ 10 Hz, 88 fs RMS 10 Hz–1 MHz).',
      ref_view_product: 'Audiophonics page',
      ref_spikes_title: '4× Hi-Fi Isolation Spikes & Pads (for UcPi)',
      ref_spikes_desc:
        'Four gold-plated isolation spikes with base pads to mechanically decouple the UcPi / Art Deco chassis from shelf vibrations.',
      enc_banner_kicker: '3D-PRINTED ENCLOSURE',
      enc_banner_title: 'Custom Art Deco 3D-printed chassis',
      enc_banner_desc:
        'The entire UcPi + Raspberry Pi 3B + TransportPi Digi stack sits inside a bespoke Art Deco 3D-printed chassis with a recessed analog clock, ribbed champagne waterfall flutes, and passive cooling.',
      enc_banner_btn: '3D Case & Parts →',
      hw_profiles_subhead: 'All supported audio profiles (17)',
      enc_nav_home: '← Home',
      enc_nav_gallery: 'Gallery',
      enc_nav_stack: 'Stack',
      enc_nav_stl: '3MF files',
      enc_nav_acc: 'Parts',
      enc_nav_print: 'Printing',
      enc_nav_hw: 'Reference build',
      enc_eyebrow: 'Custom design • 3D-printed Art Deco Hi-Fi chassis',
      enc_hero_title: 'Art Deco enclosure for the PureStream reference stack',
      enc_hero_lead:
        'A passively cooled Art Deco 3D-printed chassis tailored to Raspberry Pi 3B + Ian Canada UcPi ultracapacitor PSU + TransportPi Digi (dual Accusilicon AS318-B clocks), featuring a recessed analog clock and ribbed champagne flutes.',
      enc_gal_kicker: '3D CAD VIEWS',
      enc_gal_title: 'Every angle of the enclosure',
      enc_gal_desc:
        'Stepped Art Deco shoulders, ribbed champagne waterfall flutes, engraved side inlays, a recessed analog clock, and side ventilation slots — click any image to inspect full size.',
      enc_cap_hero: '3/4 perspective',
      enc_cap_front: 'Front with clock',
      enc_cap_iso: 'Isometric top view',
      enc_cap_rear: 'Rear I/O panel',
      enc_real_badge: 'Finished 3D-printed build',
      lb_enc_real: 'PureStream Art Deco 3D enclosure — finished 3D-printed build',
      lb_enc_hero: 'PureStream Art Deco 3D enclosure — 3/4 perspective',
      lb_enc_front: 'PureStream Art Deco 3D enclosure — front view with recessed analog clock',
      lb_enc_iso: 'PureStream Art Deco 3D enclosure — isometric top view',
      lb_enc_rear: 'PureStream Art Deco 3D enclosure — rear I/O panel cutouts',
      enc_cta_stl: '3D Parts & MakerWorld',
      enc_cta_hw: 'Reference components',
      enc_stack_kicker: 'INTERNAL LAYOUT',
      enc_stack_title: 'Three-tier Ian Canada stack architecture',
      enc_stack_desc:
        'Precision-fitted around all three stacked boards to ensure natural passive airflow and clean rear access to every digital output.',
      enc_layer_top:
        'Isolated Coax S/PDIF RCA • Toslink optical • I²S HDMI & GPIO • 45.1584 MHz & 49.1520 MHz clocks',
      enc_layer_mid: 'UTP Ethernet • Wi-Fi / BT disabled • Low-noise digital core (PureStream MPD 0.24)',
      enc_layer_bot: 'Bottom-contact spring GPIO power pins • 5 V ultracapacitor buffering • Low ESR',
      enc_stl_kicker: '3D PARTS • MAKERWORLD',
      enc_stl_title: 'All 8 printable 3MF parts',
      enc_stl_desc:
        'Inspect 3D previews of all 8 printable modules — the .3mf files and ready-to-print profiles will be hosted on MakerWorld.',
      enc_bundle_kicker: 'MAKERWORLD',
      enc_bundle_title: 'ArtDecoStreamer — All 8 .3mf parts on MakerWorld',
      enc_bundle_desc: 'Printable .3mf models and tuned Bambu Studio / OrcaSlicer profiles will be published on MakerWorld.',
      enc_bundle_btn: 'Coming soon on MakerWorld',
      stl_soon: 'Coming soon',
      stl_makerworld_soon: 'MakerWorld — Soon',
      stl_makerworld_link: 'MakerWorld ↗',
      stl_download: 'Download 3MF',
      stl_front_name: 'Front — Art Deco Main Body',
      stl_front_desc: 'Stepped Art Deco main front shell with the recessed analog clock cutout and side cooling louvers.',
      stl_rear_name: 'Rear — I/O Backplate',
      stl_rear_desc: 'Rear enclosure shell with precision cutouts for UTP Ethernet, digital outputs, and 5 V DC power input.',
      stl_ctrl_name: 'Control plate — Lower Accent Panel',
      stl_ctrl_desc: 'Lower center ribbed Art Deco control fascia with the circular power/indicator opening.',
      stl_top_name: 'Top Ribs — Waterfall Top Louvers',
      stl_top_desc: 'Seven-ribbed Art Deco waterfall trim spanning across the top crown and upper front grille.',
      stl_lribs_name: 'Left Ribs — Left Lower Flutes',
      stl_lribs_desc: 'Triple-band stepped Art Deco plinth fluting for the lower-left edge and corner.',
      stl_rribs_name: 'Right Ribs — Right Lower Flutes',
      stl_rribs_desc: 'Triple-band stepped Art Deco plinth fluting for the lower-right edge and corner.',
      stl_lins_name: 'Left Insert — Left Decorative Inlay',
      stl_lins_desc: 'Vertical geometric Art Deco relief inlay panel for the left front pillar.',
      stl_rins_name: 'Right Insert — Right Decorative Inlay',
      stl_rins_desc: 'Vertical geometric Art Deco relief inlay panel for the right front pillar.',
      enc_acc_kicker: 'ADDITIONAL HARDWARE (BOM)',
      enc_acc_title: 'Required clock, grille cloth, spikes, switch & cables',
      enc_acc_desc:
        'Alongside the 3D-printed parts and Ian Canada boards, these seven small components complete the full front, base, and rear assembly.',
      acc_cloth_name: 'Antique Linen Speaker Grille Cloth (behind Top Ribs)',
      acc_cloth_desc:
        'Double-layer antique linen acoustic mesh glued inside the front shell behind the Top Ribs cutouts — blocks dust while giving an authentic vintage radio grille look.',
      acc_clock_name: 'Recessed Mini Analog Quartz Clock (Luminous Dial)',
      acc_clock_desc:
        'Compact rectangular quartz clock with luminous hands and markers sized to fit precisely inside the Front.3mf recessed front bezel.',
      acc_spikes_name: '4× Hi-Fi Isolation Spikes & Pads (for UcPi)',
      acc_spikes_desc:
        'Four gold-plated anti-vibration spikes with matching pads for decoupling the UcPi mount and enclosure base.',
      acc_sd_name: 'Flexible MicroSD / TF Extension Cable',
      acc_sd_desc:
        'Routes the Raspberry Pi’s internal microSD slot out to the rear cutout so you can access the card without opening the case.',
      acc_rj45_name: 'Panel-Mount RJ45 Ethernet Extension Cable',
      acc_rj45_desc:
        'Rugged male-to-female LAN extension that bolts directly into the rear panel Ethernet cutout with two screws.',
      acc_btn_name: '12 mm Black Aluminum Push Button (Green Ring LED)',
      acc_btn_desc:
        'Flat-head, self-locking metal switch sized precisely for the 12 mm opening on the front Control plate.',
      acc_wire_name: '4-Wire Harness Set for the 12 mm Switch',
      acc_wire_desc:
        'Pre-crimped terminal leads with heat-shrink sleeves for clean, solderless wiring of the 12 mm switch.',
      acc_view_ali: 'AliExpress page ↗',
      enc_print_kicker: 'RECOMMENDED SETTINGS',
      enc_print_title: '3D printing & assembly tips',
      enc_print_params: 'Print parameters',
      enc_dt_mat: 'Material',
      enc_dd_mat: 'Matte black PLA+ / PETG + silk silver/champagne accents',
      enc_dt_layer: 'Layer height',
      enc_dt_walls: 'Perimeters',
      enc_dd_walls: '3–4 perimeters for a rigid, resonance-free shell',
      enc_dt_infill: 'Infill',
      enc_asm_title: 'Assembly',
      enc_dt_screws: 'Fasteners',
      enc_dd_screws: 'M2.5 brass standoffs and screws (per board tier)',
      enc_dt_ucpi: 'UcPi alignment',
      enc_dd_ucpi: 'Verify clean seating of the spring 5 V / GND GPIO pins',
      enc_dt_cool: 'Cooling',
      enc_dd_cool: '100% passive (louvered front + bottom vents — zero fan noise)',
      enc_dt_power: 'Shutdown',
      enc_dd_power: 'Always use Settings → Safe shutdown before cutting power',
      enc_back_title: 'More details & all 17 compatible DAC HATs',
      enc_back_desc:
        'See the Audiophonics component links and all 17 supported audio profiles on the main page, or download the full PDF manual.',
      enc_back_btn: '← Back to home',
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
      mob_kicker: 'IPHONE PWA • MOBILE CONTROL',
      mob_title: 'Full control from your phone',
      mob_desc:
        'Purpose-built mobile interface with a two-row header, persistent mini-player, and bottom navigation bar — zero native app install needed.',
      mob_c1_title: 'Now Playing & Pure Mode',
      mob_c1_desc:
        'PURE and Night Loudness indicators stay visible right at the top, paired with thumb-friendly transport controls.',
      mob_c2_title: 'Album View & Active Track',
      mob_c2_desc:
        'Long artist names wrap cleanly across the two-row header while the playing track stays highlighted inside the list.',
      mob_c3_title: 'Settings & DAC HAT',
      mob_c3_desc:
        'Jump straight from the bottom tab bar to the 17-profile DAC HAT selector, NAS mounts, and safe shutdown.',
      mob_pwa_tip:
        'iPhone install: open http://purestream.local in Safari → Share → Add to Home Screen.',
      faq_kicker: 'FAQ',
      faq_title: 'Quick answers before you build',
      faq_desc:
        'The most common questions covering Raspberry Pi models, DAC HATs, streaming apps, updates, and the UcPi PSU.',
      faq_q1: 'Does PureStream work on Raspberry Pi 4 and Pi 5?',
      faq_a1:
        'Yes. The reference build runs on a Pi 3B, and the installer supports Pi 3B+, Pi 4, and Pi 5 running 64-bit Raspberry Pi OS Lite — newer Pi models easily handle FIR filters above 65,536 taps.',
      faq_q2: 'Do I have to buy a dedicated DAC HAT?',
      faq_a2:
        'No. Settings includes 17 output profiles: USB DACs and even the built-in Raspberry Pi 3.5 mm jack or HDMI audio work out of the box. For audiophile performance, a dedicated I2S DAC or digital transport HAT is strongly recommended.',
      faq_q3: 'Does it support Apple Music, Tidal, or Spotify?',
      faq_a3:
        'Yes, via shairport-sync. Any iPhone or Mac streaming service (Apple Music, Tidal, Spotify) plays seamlessly over AirPlay 1 (lossless 16/44.1 ALAC) or AirPlay 2 with automatic MPD ↔ AirPlay switching.',
      faq_q4: 'How much microSD storage and RAM do I need?',
      faq_a4:
        'A reliable 16 GB microSD card (32 GB recommended) comfortably holds the OS, metadata cache, and lyrics translations. Because music streams from your NAS, even 1 GB RAM (Pi 3B+) is plenty for the 128 MB MPD input_cache.',
      faq_q5: 'How do I update without losing my settings?',
      faq_a5:
        'The rsync update command excludes data/, config.json, and .venv/, preserving all NAS mounts, playlists, favorites, alarms, translated lyrics, and uploaded FIR filters across every update.',
      faq_q6: 'Is safe shutdown supported with the Ian Canada UcPi?',
      faq_a6:
        'Yes. The optimizer intentionally keeps the Pi’s ACT and PWR LEDs active. Use Settings → Safe Shutdown and wait until the green ACT LED stops blinking before powering down the UcPi.',
      faq_q7: 'What happens if an uploaded .wav FIR filter fails to load?',
      faq_a7:
        'PureStream checks camilladsp is-active after 0.4 s upon activation. If anything fails, it automatically rolls back to direct ALSA output so your player never stays silent — and the top PURE button disables DSP anytime.',
      asm_kicker: 'WIRING & ASSEMBLY',
      asm_title: 'Wiring blueprint & assembly steps',
      asm_desc:
        'Four-wire hookup for the 12 mm LED switch, antique linen cloth placement behind Top Ribs, M2.5 standoffs, and the 4 UcPi isolation spikes.',
      asm_s1_title: 'Glue the speaker grille cloth',
      asm_s1_desc:
        'Cut a ~85 × 95 mm piece of antique linen cloth and attach it inside the front shell behind the Top Ribs cutouts using thin double-sided tape or B-7000 adhesive.',
      asm_s2_title: 'Wire the 12 mm LED switch (4 wires)',
      asm_s2_desc:
        'Mount the green-ring button in the Control plate opening. Connect red (+LED) and black (−LED) to switched 5 V/GND pins, and both green leads (C / NO) to the UcPi ON/OFF switch header.',
      asm_s3_title: 'M2.5 standoffs & GPIO alignment',
      asm_s3_desc:
        'Use M2.5 × 11 mm brass standoffs between UcPi and Pi 3B, and M2.5 × 12 mm between Pi 3B and TransportPi Digi — verify all spring 5 V / GND GPIO pins seat cleanly before tightening.',
      asm_s4_title: 'Rear I/O & 4× isolation spikes',
      asm_s4_desc:
        'Bolt in the panel-mount RJ45 LAN extender and route the flexible MicroSD ribbon cable through the rear cutout. Finish by placing the 4 gold isolation spikes and pads beneath the UcPi base.',
      comm_kicker: 'COMMUNITY & SUPPORT',
      comm_title: 'Enjoying PureStream or the Art Deco enclosure?',
      comm_desc:
        'A GitHub star, feedback issue, or soon a MakerWorld Boost helps keep the project evolving.',
      comm_star: 'GitHub Star ↗',
      comm_mw: 'MakerWorld Boost (Soon)',
      comm_mw_live: 'MakerWorld Boost ↗',
      comm_issues: 'Feedback / Issues ↗',
      cmp_kicker: 'COMPARISON',
      cmp_title: 'PureStream vs. Volumio, moOde & Roon',
      cmp_desc: 'An objective look focused on local FLAC / Hi-Res Raspberry Pi listening setups.',
      cmp_col_feat: 'Criterion',
      cmp_r1_label: 'Price / Subscription',
      cmp_r1_ps: 'Free, zero subscriptions',
      cmp_r1_vol: 'Free / €6.49 mo',
      cmp_r1_moode: 'Free',
      cmp_r1_roon: '$14.99 mo / $829',
      cmp_r2_label: 'Bit-Perfect MPD → ALSA',
      cmp_r2_ps: 'Yes (default)',
      cmp_r2_vol: 'Yes',
      cmp_r2_moode: 'Yes',
      cmp_r2_roon: 'RAAT (not MPD)',
      cmp_r3_label: '64-bit CamillaDSP & .wav FIR',
      cmp_r3_ps: 'Built-in upload + rollback',
      cmp_r3_vol: 'Plugin (FusionDSP)',
      cmp_r3_moode: 'Yes (advanced UI)',
      cmp_r3_roon: 'Yes (MUSE)',
      cmp_r4_label: '1-tap Pure & ISO 226 Loudness',
      cmp_r4_ps: 'Yes (-4.5 dB headroom)',
      cmp_r4_vol: 'Partial',
      cmp_r4_moode: 'Separate menu',
      cmp_r4_roon: 'No built-in preset',
      cmp_r5_label: 'Photorealistic Hi-Fi decks & EM84',
      cmp_r5_ps: '4 decks + tube web radio',
      cmp_r5_vol: 'PeppyMeter (manual)',
      cmp_r5_moode: 'Standard UI',
      cmp_r5_roon: 'Editorial magazine UI',
      cmp_r6_label: 'Synced lyrics + Hungarian translation',
      cmp_r6_ps: 'Yes (1-click, cached)',
      cmp_r6_vol: 'No',
      cmp_r6_moode: 'No',
      cmp_r6_roon: 'Original language only',
      cmp_r7_label: 'FLAC+CUE splitter & flac -t',
      cmp_r7_ps: 'Built-in web tool',
      cmp_r7_vol: 'No',
      cmp_r7_moode: 'No',
      cmp_r7_roon: 'No',
      cmp_r8_label: 'Hardware footprint (Pi 3B+)',
      cmp_r8_ps: 'Light, UTP-only mode',
      cmp_r8_vol: 'Moderate / heavier',
      cmp_r8_moode: 'Light',
      cmp_r8_roon: 'Requires separate Core server',
      cmp_note:
        'Note: if you need native Tidal/Qobuz integration or a multi-room ecosystem, Volumio Premium and Roon are stronger choices. PureStream is built specifically for local NAS FLAC/Hi-Res collections, AirPlay, and web radio.',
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
      manual_title: 'Illustrated user manual & technical guide (EN / HU)',
      manual_desc:
        '8-page A4 PDF documentation in English and Hungarian with live screenshots, Ian Canada reference hardware guide, Art Deco 3D enclosure, DSP & DAC HAT profiles, and troubleshooting tips.',
      manual_btn_hu: 'PDF — Hungarian (5.3 MB)',
      manual_btn_en: 'PDF — English (5.2 MB)',
      footer_tagline: 'Subscription-free, bit-perfect Hi-Fi streamer built for Raspberry Pi.',
      footer_pdf: 'PDF Manual (EN)',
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

    document.querySelectorAll('a[data-pdf-link="1"]').forEach((link) => {
      link.setAttribute(
        'href',
        currentLang === 'en' ? './PureStream-Manual-EN.pdf' : './PureStream-Manual-HU.pdf',
      );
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
    document.addEventListener('click', (event) => {
      const trigger = event.target.closest('.lightbox-trigger');
      if (!trigger) return;
      const src = trigger.dataset.lightboxSrc;
      const captionKey = trigger.dataset.lightboxCaptionKey;
      const caption =
        (captionKey && TRANSLATIONS[currentLang][captionKey]) ||
        trigger.dataset.lightboxCaption ||
        '';
      lightboxImg.src = src;
      lightboxImg.alt = caption;
      lightboxImg.classList.toggle('lightbox-img-light', trigger.dataset.lightboxLight === '1');
      lightboxCaption.textContent = caption;
      lightbox.showModal();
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

  // Dynamic STL download cards on enclosure.html (falls back cleanly on file://)
  const stlGrid = document.getElementById('stl-grid');
  let stlManifest = null;

  function renderStlManifest() {
    if (!stlGrid || !stlManifest || !Array.isArray(stlManifest.parts)) return;
    const dict = TRANSLATIONS[currentLang];
    const mwUrl = (stlManifest.makerworld_url || '').trim();
    const mwCta = document.getElementById('makerworld-cta');

    if (mwCta && mwUrl) {
      const liveBtn = document.createElement('a');
      liveBtn.id = 'makerworld-cta';
      liveBtn.className = 'btn btn-primary';
      liveBtn.href = mwUrl;
      liveBtn.target = '_blank';
      liveBtn.rel = 'noopener';
      liveBtn.textContent = dict.stl_makerworld_link;
      mwCta.replaceWith(liveBtn);
    }

    if (mwUrl) {
      document.querySelectorAll('[data-makerworld-boost="1"]').forEach((el) => {
        const a = document.createElement('a');
        a.className = 'btn btn-outline btn-sm';
        a.href = mwUrl;
        a.target = '_blank';
        a.rel = 'noopener';
        a.textContent = dict.comm_mw_live;
        el.replaceWith(a);
      });
    }

    stlGrid.replaceChildren(
      ...stlManifest.parts.map((part) => {
        const card = document.createElement('article');
        card.className = part.thumb ? 'stl-card stl-card-has-thumb' : 'stl-card';

        const titleText = currentLang === 'en' ? part.name_en : part.name_hu;

        if (part.thumb) {
          const thumbBtn = document.createElement('button');
          thumbBtn.type = 'button';
          thumbBtn.className = 'stl-thumb lightbox-trigger';
          thumbBtn.dataset.lightboxSrc = `./images/${part.thumb}`;
          thumbBtn.dataset.lightboxCaption = titleText;
          thumbBtn.dataset.lightboxLight = '1';
          const img = document.createElement('img');
          img.src = `./images/${part.thumb}`;
          img.alt = titleText;
          img.width = 640;
          img.height = 480;
          img.loading = 'lazy';
          thumbBtn.appendChild(img);
          card.appendChild(thumbBtn);
        }

        const body = document.createElement('div');
        body.className = 'stl-card-body';

        const head = document.createElement('div');
        head.className = 'stl-card-head';
        const title = document.createElement('strong');
        title.textContent = titleText;
        head.appendChild(title);

        if (part.size) {
          const sizeBadge = document.createElement('span');
          sizeBadge.className = 'badge badge-gold';
          sizeBadge.textContent = part.size;
          head.appendChild(sizeBadge);
        }

        const desc = document.createElement('p');
        desc.textContent = currentLang === 'en' ? part.desc_en : part.desc_hu;

        const meta = document.createElement('div');
        meta.className = 'stl-meta';
        const mat = document.createElement('code');
        mat.textContent = part.material || 'PETG / PLA+';
        meta.appendChild(mat);

        if (mwUrl) {
          const link = document.createElement('a');
          link.className = 'btn btn-primary btn-sm';
          link.href = mwUrl;
          link.target = '_blank';
          link.rel = 'noopener';
          link.textContent = dict.stl_makerworld_link;
          meta.appendChild(link);
        } else if (part.ready && part.file) {
          const link = document.createElement('a');
          link.className = 'btn btn-primary btn-sm';
          link.href = `./stl/${part.file}`;
          link.setAttribute('download', part.file);
          link.textContent = dict.stl_download;
          meta.appendChild(link);
        } else {
          const soon = document.createElement('span');
          soon.className = 'badge badge-amber';
          soon.textContent = dict.stl_makerworld_soon;
          meta.appendChild(soon);
        }

        body.append(head, desc, meta);
        card.appendChild(body);
        return card;
      })
    );
  }

  if (stlGrid && location.protocol.startsWith('http')) {
    fetch('./stl/manifest.json')
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data) {
          stlManifest = data;
          renderStlManifest();
        }
      })
      .catch(() => {
        /* keep static HTML fallback */
      });
    document.querySelectorAll('.lang-btn').forEach((btn) => {
      btn.addEventListener('click', () => renderStlManifest());
    });
  }
})();
