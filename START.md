# PTZ Studio 4.2 för Linux

Se NYTT-4.2.md för kapacitetstest och val av styrprotokoll.
Läs även NYTT-4.1.md för att välja SDI-profil och öppna den klassiska vyn.
Se DRIFT.md för snabbprofiler, mätvärden, positioner och WDR.
Packa upp och kör följande i PTZ-Studio som ditt vanliga konto. Samma kommando gäller för nyinstallation och uppdatering.

    bash install.sh

Skriptet installerar saknade paket med sudo via apt eller pacman på Debian, Ubuntu, Manjaro och Arch. Det kontrollerar Python 3.10+, pip, FFmpeg, FFprobe, DejaVu, Pillow samt OBS- och ATEM-stöd. Internet behövs för hämtning. Pythonpaketen installeras vid behov i ~/.local/share/ptz-studio-mix. Medföljande MediaMTX är för x86-64.

Befintliga kameror, tallyval och tjänstefiler bevaras. En aktiv användartjänst startas om med ett kort avbrott. Vid nyinstallation startas tjänsten om en systemd-användarsession finns. Autostart vid inloggning är valfri. Aktivera den med `systemctl --user enable ptz-studio`. En tidigare stoppad tjänst förblir stoppad. Utan systemd startar du manuellt med `~/.local/bin/ptz-studio serve`. Starta om manuella processer efter uppdatering.

Öppna http://127.0.0.1:8080 eller din tidigare adress.

## NDI

En befintlig NDI-brygga återanvänds och testas. Behåll din tidigare SDK-katalog. Vid första installationen med NDI behöver du hämta [officiellt NDI Linux SDK](https://ndi.video/for-developers/ndi-sdk/download/), godkänna licensen och packa upp SDK:t. Skriptet hittar bland annat `~/NDI SDK for Linux` eller mappen `NDI-SDK` bredvid install.sh. För andra platser anger du sökvägen direkt vid installationen.

    bash install.sh "/sökväg/till/NDI SDK for Linux"

Skriptet installerar då även kompilatorn vid behov. Om varken SDK eller en tidigare brygga finns fungerar installationen utan NDI. Avmarkera då NDI för kameror och multiview. Du kan köra samma skript med SDK senare.

## Migrering från separata program

1. Stoppa gamla iriz.py, studio.py och RTSP-servern med Ctrl+C eller stoppa motsvarande användartjänster. Undvik dubbla NDI-namn och portkonflikter. Om de gamla tjänsterna har autostart, inaktivera den före nästa omstart.
2. Valfritt före första starten, kör `python3 importera.py`. Läser ~/.config/iriz-axis/cameras.json och ~/.config/rtsp-ndi/cameras.json. Matchar på IPv4 och samma konto, behåller NDI-läget och tar med aktiva IRIZ-kanaler. IRIZ-kameror utan videopost får NDI av. Kontrollera eventuella varningar. En gammal 1.1-brygga utan sparad konfiguration läggs in manuellt.

## Kamera 1

Ange ID axis-1, unikt NDI-namn och rtsp://ptz:LÖSENORD@192.168.2.111:554/axis-media/media.amp med utbytt och URL-kodat lösenord. Välj kanal 1. Kryssa i Skicka NDI om SDK är installerat. Testa först en kamera. Kontrollera bilden i en NDI-mottagare och använd joysticken försiktigt.

IRIZ använder VISCAIP, LAN, Payload ON, bryggans IP (automatiskt eller vald i panelen) och UDP 52381–52412 för kanal 1–32. Tillåt trafik från kontrollern 192.168.2.119, justerbar med --controller. RTSP i IRIZ kan gå direkt till kameran eller via proxyn. NDI överför bild och eventuellt ljud, PTZ går separat via VISCA. NDI-PTZ-kommandon stöds inte. Kontrollera att IRIZ sparar samma IP med olika portar. Fler samtidiga videoströmmar kräver tillräcklig CPU och nätkapacitet.

Stoppa NDI lämnar styrningen aktiv. Välj Ändra och PTZ av för att stänga enbart styrningen. Ändra visar hela RTSP-adressen inklusive lösenord. Redigera och tryck Spara. PTZ kräver samma konto för RTSP och Axis VAPIX via HTTP 80. Bildreglage via ONVIF kräver också motsvarande behörighet. Två sekunders mjukt rörelsestopp, som kan fördröjas eller utebli vid avbrott. Ha kamerans egen kontroll tillgänglig.

## Drift

För autostart på Companion, lägg till --bind 192.168.9.194 på ExecStart-raden i ~/.config/systemd/user/ptz-studio.service. Stoppa manuell körning. Kör sedan `systemctl --user daemon-reload && systemctl --user enable --now ptz-studio`. Logg med `journalctl --user -u ptz-studio -f`. Användartjänsten startar normalt vid inloggning.

Kör på betrott LAN. VISCA saknar autentisering och HTTP Digest krypterar inte trafiken. Kameralösenord lagras i klartext i ~/.config/ptz-studio/cameras.json med rättighet 600. Håll webbpanelen lokal. Se README.md för NDI-detaljer. Tester körs med python3 -m unittest discover -s tests när tjänsten är stoppad.
