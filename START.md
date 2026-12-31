# PTZ Studio 3.7 • Linux
Se MULTIVIEW.md för installation av den nya videomultivyn och dess utgångar.

En webbpanel för IRIZ och RTSP till NDI High Bandwidth. Installationen har egna sökvägar. Originalprogrammen finns kvar. Kör som samma vanliga användare som tidigare.

## Från den uppackade katalogen PTZ-Studio

1. Stoppa gamla iriz.py, studio.py och RTSP-servern med Ctrl+C eller stoppa motsvarande användartjänster. Undvik dubbla NDI-namn och portkonflikter. Om de gamla tjänsterna har autostart, inaktivera den före nästa omstart.
2. Valfritt före första starten, kör `python3 importera.py`. Läser ~/.config/iriz-axis/cameras.json och ~/.config/rtsp-ndi/cameras.json. Matchar på IPv4 och samma konto, behåller NDI-läget och tar med aktiva IRIZ-kanaler. IRIZ-kameror utan videopost får NDI av. Kontrollera eventuella varningar. En gammal 1.1-brygga utan sparad konfiguration läggs in manuellt.
3. För NDI krävs FFmpeg, g++, Python 3.10+ och officiellt NDI Linux SDK. Kör `bash install.sh "/sökväg/till/NDI SDK"` med den riktiga SDK-katalogen. Behåll SDK-katalogen efter installationen. Installationen testar biblioteket och skapar en användartjänst.
4. Kör `~/.local/bin/ptz-studio serve` på laptopen eller `~/.local/bin/ptz-studio serve --bind 192.168.9.194` på Companion-datorn. För enbart PTZ utan SDK kan du i stället köra `python3 bridge.py serve` direkt i källkatalogen och avmarkera Skicka NDI. Bara installerad version har det byggda NDI-biblioteket.
5. Öppna http://127.0.0.1:8080 på samma dator. Från annan dator kan du använda ssh -L 8080:127.0.0.1:8080 user@192.168.9.194 om SSH är aktivt.

## Kamera 1

Ange ID axis-1, unikt NDI-namn och rtsp://ptz:LÖSENORD@192.168.2.111:554/axis-media/media.amp med utbytt och URL-kodat lösenord. Välj kanal 1. Kryssa i Skicka NDI om SDK är installerat. Testa först en kamera. Kontrollera bilden i en NDI-mottagare och använd joysticken försiktigt.

IRIZ använder VISCAIP, LAN, Payload ON, bryggans IP (automatiskt eller vald i panelen) och UDP 52381–52390 för kanal 1–10. Tillåt trafik från kontrollern 192.168.2.119, justerbar med --controller. RTSP i IRIZ kan gå direkt till kameran eller via proxyn. NDI överför bild och eventuellt ljud, PTZ går separat via VISCA. NDI-PTZ-kommandon stöds inte. Kontrollera att IRIZ sparar samma IP med olika portar. Fler samtidiga videoströmmar kräver tillräcklig CPU och nätkapacitet.

Stoppa NDI lämnar styrningen aktiv. Välj Ändra och PTZ av för att stänga enbart styrningen. Ändra visar hela RTSP-adressen inklusive lösenord. Redigera och tryck Spara. PTZ kräver samma konto för RTSP och Axis VAPIX via HTTP 80. Bildreglage via ONVIF kräver också motsvarande behörighet. Två sekunders mjukt rörelsestopp, som kan fördröjas eller utebli vid avbrott. Ha kamerans egen kontroll tillgänglig.

## Drift

För autostart på Companion, lägg till --bind 192.168.9.194 på ExecStart-raden i ~/.config/systemd/user/ptz-studio.service. Stoppa manuell körning. Kör sedan `systemctl --user daemon-reload && systemctl --user enable --now ptz-studio`. Logg med `journalctl --user -u ptz-studio -f`. Användartjänsten startar normalt vid inloggning.

Kör på betrott LAN. VISCA saknar autentisering och HTTP Digest krypterar inte trafiken. Kameralösenord lagras i klartext i ~/.config/ptz-studio/cameras.json med rättighet 600. Håll webbpanelen lokal. Se README.md för NDI-detaljer. Tester körs med python3 -m unittest discover -s tests när tjänsten är stoppad.
