# PTZ Studio 4.8.1 för Linux

[Skapa en Proxmox-CT med skript 4.8.2](LXC.md) · Installerar PTZ Studio 4.8.1

[Nyheter och mätningar i 4.8](NYTT-4.8.md) · [Docker Compose på Proxmox och Linux](CONTAINER.md)

Läs [Nytt i 4.7](NYTT-4.7.md) för bildkontroll och återställning av inställningar.

Läs [Nytt i 4.6](NYTT-4.6.md) för kamerafrekvens och bildformat inför SDI-produktion.
Läs [Nytt i 4.5](NYTT-4.5.md) för sensorvärden och IRIZ-kommandon.
Läs [Nytt i 4.4](NYTT-4.4.md) för vitbalans och felsökning av IRIZ-displayen.
Se NYTT-4.2.md för kapacitetstest och val av styrprotokoll.
Läs även NYTT-4.1.md för att välja SDI-profil och öppna den klassiska vyn.
Packa upp och kör följande i PTZ-Studio som ditt vanliga konto. Samma kommando gäller för nyinstallation och uppdatering.

    bash install.sh

Skriptet installerar saknade paket med sudo via apt eller pacman på Debian, Ubuntu, Manjaro och Arch. Det kontrollerar Python 3.10+, pip, FFmpeg, FFprobe, DejaVu, Pillow samt OBS- och ATEM-stöd. Internet behövs för hämtning. Pythonpaketen installeras vid behov i ~/.local/share/ptz-studio-mix. Medföljande MediaMTX är för x86-64.

Befintliga kameror, tallyval och tjänstefiler bevaras. En aktiv användartjänst startas om med ett kort avbrott. Vid nyinstallation startas tjänsten om en systemd-användarsession finns. Autostart vid inloggning är valfri. Aktivera den med `systemctl --user enable ptz-studio`. En tidigare stoppad tjänst förblir stoppad. Utan systemd startar du manuellt med `~/.local/bin/ptz-studio serve`. Starta om manuella processer efter uppdatering.

Öppna http://127.0.0.1:8080 eller din tidigare adress.

## Valfritt NDI-stöd

Kör `bash install.sh` utan argument för grundinstallationen. En fungerande installerad NDI-brygga återanvänds. Om den saknas eller inte klarar starttestet stängs NDI av för alla kameror och multivyn. PTZ, tally, RTSP och webbmultivyn fungerar separat. Äldre NDI-val kan återkomma när SDK:t fungerar igen. Om du sparar kameror eller multivy medan stödet saknas sparas respektive NDI-val som avstängt.

### Lägg till NDI senare

1. Hämta [officiellt NDI SDK för Linux](https://ndi.video/for-developers/ndi-sdk/download/) och packa upp arkivet. Använd bara leverantörens installationsfil och läs licensvillkoren.
2. Kör ett av följande kommandon från versionsmappen som samma användare som installerade PTZ Studio. Anpassa sökvägen.

```bash
# Officiell interaktiv installationsfil
bash install-ndi.sh "/sökväg/till/install_ndi_sdk_linux.sh"

# Alternativt en redan uppackad SDK-katalog
bash install-ndi.sh "/sökväg/till/NDI SDK for Linux"
```

Skriptet installerar byggverktyget vid behov på apt- och pacman-system. Det kopierar SDK-huvudfiler och bibliotek för x86_64 eller aarch64 till en egen katalog under PTZ Studios datamapp, bygger bryggan och provar en sändare före bytet. Behåll mappen `ndi-sdk.*`. En aktiv systemd-användartjänst startas om. Starta om manuella processer själv. Planera ett kort avbrott utanför sändning.

Ladda om webbpanelen och välj **Ändra → NDI och avkodning → Skicka NDI** eller NDI under multivyns utgångar. `ptz-studio doctor` testar NDI och kräver en installerad brygga. För installation i ett steg fungerar även `bash install.sh "/sökväg/till/NDI SDK for Linux"`.

## Multiview och vMix

Öppna Bildmixrar och fyll i vMix-datorns IPv4-adress. TCP 8099 ska kunna nås från servern. Töm fältet för att koppla från. Välj Ändra på varje kamera och ange vMix-ingångens nummer. Kontrollera numren om du ändrar ordningen i vMix. Rött är Program och grönt Preview. Okänd betyder att tally saknas. Prova först i en testproduktion. Ingen styrning skickas till vMix.

Äldre Axis JPEG har ersatts av Multiview · RTSP. Alla kameror kan visas med PTZ av. Se MULTIVIEW.md och DRIFT.md.

De röda lamporna på V5915 indikerar enligt manualen nätverksöverföring eller inspelning. Lampstyrning är av tills du aktiverar den under Tallyinställningar. Utanför sändning kan du köra python3 lamp_probe.py 192.168.2.111 från den uppackade katalogen. Verktyget läser före och efter en manuell ändring av tallyinställningen. Det skickar inget ändringskommando. Om det inte hittar någon parameter behövs information om vad kamerans webbgränssnitt skickar. Dela inga lösenord eller autentiseringshuvuden.
## Kontrollera fokus

Läs fokus på kamerakortet visar en ögonblicksbild av fokus, autofokus och zoom. Jämför värdet före och efter en liten vridning i varje riktning vid samma zoom. Testa på ett kontrastrikt motiv. Reglaget för manuell fokus stänger av autofokus. Aktivera AF på IRIZ efter testet om du vill återgå till automatik.

Under Ändra är kontinuerlig fokus förvald. Steg 40 använder relativ VAPIX-fokus per mottaget rörelsekommando. Om det går för snabbt välj 10, om det går för långsamt välj 100. Omvänd riktning byter tecken. Steg kräver stöd för rfocus och kan ge en enda förflyttning om kontrollern bara skickar ett startkommando. Byt läge i vila, eftersom kanalens VISCA-lyssnare startas om.
## Svart bild på IRIZ med 720p25

Efter uppdatering, öppna Ändra på Kamera-1. Välj IRIZ Safe 640×360 i 25 fps och spara. Välj om kameran på kontrollern. Behåll rtsp://192.168.2.124:8554/cam1 om detta fortfarande är serverns adress. Ändra bara en inställning åt gången. Prova sedan IRIZ Low 640×360 i 15 fps och Legacy 640×480 i 25 fps. Legacy lägger till svarta fält för att behålla proportionerna. Alla omkodade profiler har H.264 Constrained Baseline, YUV420p, inga B-bilder och korta nyckelbildsintervall. FFmpeg konfigureras med repeat-headers och aud. Vidarebefordran behåller källans video.

RTSP-åtkomst och transport styr alla proxyutgångar samtidigt. Auto tillåter TCP och UDP. Ett låst läge kan avvisas av en klient som saknar stöd. Byte bryter pågående proxyvisning. Inställningen Transport från kameran avser ingående trafik.

Kamerakortet visar aktiva RTSP-läsare med adress, transport, starttid och skickad datamängd. När ingen längre är aktiv visas senast observerade session för samma kanal tills proxyns program avslutas. Historiken kan avse en tidigare profil. Mätning sker ungefär var 250 ms, så kortare anslutningar kan missas. Uppgifterna bekräftar inte avkodning.
## RTSP-åtkomst och transport

Efter uppdatering, öppna RTSP-åtkomst under nätverksinställningarna. Standard är inloggning av och tillåtna adresser 127.0.0.1, kontrollerns IP och 192.168.2.78. Anpassa listan till aktuella adresser. Om du tidigare redigerade relay.py manuellt ersätts ändringarna. Vill du tillåta båda näten, lägg till 192.168.2.0/24 och 192.168.9.0/24. Behåll 127.0.0.1 för lokal provning.

Med inloggning på måste även tillåtna klienter ange det gemensamma proxykontot. Aktivera RTSP Auth i IRIZ och uppdatera uppgifterna där. Tomt lösenordsfält behåller det sparade lösenordet även efter avstängning. Uppgifterna lagras i klartext i cameras.rtsp.json med filrättighet 600. Använd ett separat lösenord på ett betrott nät. Ändrad åtkomst startar om proxyn och avbryter pågående proxyvisning.

Kopiera RTSP-adress på kamerakortet ger länken utan inloggningsuppgifter. Antalet visar aktiva läsarsessioner, inte unika enheter. Panelen uppdateras ungefär varannan sekund. MediaMTX:s statistik-API använder en dynamisk lokal port med separat automatisk autentisering.
## Från installerad 3.0–3.6 på Linux x86-64

Packa upp och öppna katalogen PTZ-Studio. Kör som samma användare som tidigare.

    bash update.sh
    systemctl --user restart ptz-studio

Vid manuell körning använder du Ctrl+C och sedan ~/.local/bin/ptz-studio serve i stället för systemctl. Omstart av hela programmet ger ett kort avbrott i NDI och PTZ. Inställningar, tidigare tjänstefil och NDI-bibliotek lämnas kvar. För installation från grunden, se START.md.

## Panelen

Öppna http://127.0.0.1:8080 på servern. Uppdatera adresser läser lokala IPv4-adresser från aktiva nätkort via iproute2. Välj kortet som når IRIZ, exempelvis 192.168.9.194. Tryck Använd adress när joysticken är i vila. Valet sparas i cameras.network.json bredvid kamerafilen och har företräde framför --bind. Automatiskt väljer enligt routning till kontrollern vid start eller när du trycker Använd adress. Välj på nytt om DHCP-adressen ändras. VISCA binds till vald adress. Adressen används också i visade RTSP-länkar. Webben, NDI, utgående kameratrafik och serverns routning ändras inte.

Klicka Ändra på Kamera-1. Behåll den ursprungliga Axis-adressen med kamerakontot i RTSP-adress. Välj IRIZ-kanal 1 och RTSP-proxy. Prova först vidarebefordran, därefter H.264 Baseline 720p25 om IRIZ kräver lägre upplösning. Spara. Proxyn kräver en tilldelad IRIZ-kanal, är av från början och påverkar inte NDI-inställningarna. Omkodning använder CPU och FFmpeg med libx264. Kopieringsläget behåller videokodningen. Båda lägena tar bort ljud och öppnar en extra session mot kameran vid visning. Den stängs efter cirka fem sekunder utan tittare.

På IRIZ väljer du VISCAIP, LAN, Payload ON, serverns IP, UDP 52381, SP RTSP och RTSP Auth OFF vid avstängd inloggning. Använd adressen på kamerakortet, exempelvis rtsp://192.168.9.194:8554/cam1. Byt port och sökväg för nästa kamera, exempelvis 52382 och /cam2. Välj TCP för RTSP om möjligt. Ge första bilden några sekunder. Server igång visar att MediaMTX-processen körs. Det bekräftar inte bild i IRIZ.

## Åtkomst och felsökning

MediaMTX lyssnar på alla IPv4-kort för lokal publicering och läsning från kontrollern. Läsning följer den sparade listan i panelen. Begränsa också brandväggen till IRIZ. Använd betrott LAN utan portvidarebefordran. RTSP är okrypterat. Öppna TCP 8554, UDP 52381–52390 för styrning samt UDP 8000/8001 om RTP över UDP används. Inga andra processer får använda dessa serverportar. Lokal kontroll på servern, förutsatt att kanal 1 har aktiverad proxy

    ffprobe -hide_banner -rtsp_transport tcp rtsp://127.0.0.1:8554/cam1

För andra nät, ändra kontrollern med --controller och kontrollera att servern ser rätt källadress. Medföljande MediaMTX v1.12.3 för Linux amd64 kommer från https://github.com/bluenviron/mediamtx/releases/tag/v1.12.3 under MIT-licens. På ARM behövs kompatibel mediamtx i PATH. Lokalt integrationstest när tjänsten är avstängd, på x86-64 med lediga portar och FFmpeg, kör python3 tests/rtsp_check.py.
