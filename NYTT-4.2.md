# PTZ Studio 4.2

Uppdatera med `bash install.sh` som samma konto som tidigare. En aktiv tjänst startas om. Planera ett avbrott utanför sändning.

## Prestanda → Kapacitetstest

Välj profiler, avkodare och ett tak på 1–10 virtuella kameror. Starta testet och godkänn belastningen. Stäng gärna andra videoprocesser först. Inga kamerainställningar ändras. Testet kräver ledig CPU och kan störa pågående video. Avbryt stoppar testsessionen. Att stänga fliken stoppar inte serverns arbete.

- Automatisk sökning börjar vid valt tak, sedan provas mindre antal med binär sökning. Metoden antar stigande belastning med fler kameror. Det högsta faktiskt godkända antalet visas. Alla mellanliggande antal testas inte.
- Exakt antal kör en mätning för varje vald profil. Använd för att dubbelkolla gränsfall.
- Källorna är separata lokala RTSP-sökvägar cam1–cam10 via en tillfällig MediaMTX-instans på loopback. En FFmpeg-process spelar samma förkodade rörliga H.264-testvideo till varje källa. Inga verkliga kameror, användarkonton eller externa nätadresser används.
- En separat 4×3-multivy i 1280×720 arbetar med webbvideo. 360p15 ger 15 fps. Övriga profiler ger 25 fps. För 1080p50 väljs 25 bilder per sekund före skalningen. Webb-JPEG räknas vid kodning på servern. RTSP-utgång, NDI, IRIZ-omkodning, ljud och nätbelastning hos en verklig mottagare ingår inte.
- Varje steg mäts i åtta sekunder efter uppvärmning. Tabellen visar CPU-andel, lägsta uppmätta ingångsfrekvens, webbvideons fps och antalet komponerade bilder som webbvideon hoppade över. Det är inte ett mått på tappade nätverkspaket. Kraven är högst 70 % CPU totalt, minst 95 % av målfrekvensen på samtliga ingångar och utgången, högst 2 % överhopp. CPU mäts för maskinen eller en begränsad cgroup v2. Även andra processer kan bidra. Korta mätintervall kan ge små avvikelser över 100 % av en tidskvot.
- Rekommendationen prioriterar antal, därefter målfrekvens och upplösning. Kontrollera även längre drift med den avsedda konfigurationen. Kapacitetstestet använder aldrig resultatet för att ändra dina profiler.
- H.264-avkodning provas med Intel och AMD via VA-API och NVIDIA via CUDA. Ett lyckat prov garanterar inte stöd för andra kodekar. Antalet GPU-källor i tabellen avser valda avkodningsvägar, inte uppmätt GPU-belastning.
- Hämta rapport sparar JSON inklusive separata bildfrekvenser. Senast slutförda test finns i cameras.capacity.json bredvid kamerafilen. För ett avbrutet test visas eventuella delresultat bara i minnet.

## Drift → pennan → Styrning och tally

Varje kamerapost har en video-URL och kan kopplas till en egen IRIZ-kanal. Välj kamerans styrprotokoll, IPv4-adress och port. Styr-IP kan lämnas tom om RTSP och styrning finns på samma IP. Ange separat PTZ-konto på en annan styradress för Axis och ONVIF. Lösenord returneras inte i kameralistan och sparas lokalt i klartext. Tomt lösenord behåller det gamla vid oförändrad adress, port, protokoll och användare. Med samma IP och tomma kontofält används RTSP-kontot för Axis och ONVIF.

| Utgång | Förvald port | Funktion |
|---|---:|---|
| Axis VAPIX | HTTP 80 | Befintlig Axis-översättning inklusive positionsdialog och modellberoende bildfunktioner |
| ONVIF PTZ | HTTP 80 | Media1 och HTTP Digest, kontinuerlig pan/tilt/zoom, hem, spara, återkalla och radera IRIZ-presets |
| VISCA-IP | UDP 52381 | VISCA med IP-header och svar till kontrollern |
| Rå VISCA | UDP 1259 | VISCA utan IP-header |
| Rå VISCA | TCP 5678 | VISCA med FF som kommandoslut, utan IP-header |

Portarna är exempelvärden och kan ändras. Kontrollera respektive kameramanual. ONVIF frågar /onvif/device_service efter tjänsternas sökvägar och använder konfigurerad HTTP-värd och port för alla. Ange token manuellt om den första profilen med PTZ inte passar. Presetnamnen är IRIZ0–IRIZ127. Kameror som kräver WS-Security, HTTPS, olika tjänsteportar eller bara Media2 stöds inte av den här adaptern.

IRIZ skickar VISCA-IP till servern via UDP 52381–52412 för kanalerna 1–32. Samma portnummer kan användas på en annan maskin. Rikta aldrig utgången tillbaka till en ingång på servern. Endast den konfigurerade kontrollerns IPv4-adress accepteras. Den fysiska kontrollerns antal valbara kameror beror på modell. 32 kanaler är en konfigurationsgräns. Multivyn har fortfarande högst 16 små rutor och belastningstestet högst tio källor.

Vid direkt VISCA-vidarebefordran bestämmer mottagaren vilka kommandon som fungerar. Rå VISCA saknar sekvensnummer och svar med många samtidiga kommandon kan vara tvetydiga. Bryggan försöker stoppa kontinuerlig rörelse, zoom eller fokus efter två sekunder utan nytt kommando. Nätfel kan hindra stopp. Prova först med låg hastighet utanför sändning och ha kamerans egen styrning till hands.

Använd visuella tallyramar för andra märken. Fysisk lampstyrning är avsedd för Axis på RTSP-adressen och använder det separata tallykontot. Video krävs fortfarande för att registrera en kamerapost.
