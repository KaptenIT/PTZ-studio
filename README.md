# PTZ Studio 4.8.1 för Linux

[Skapa en Proxmox-CT med skript 4.8.2](LXC.md) · Installerar PTZ Studio 4.8.1

[Nyheter och mätningar i 4.8](NYTT-4.8.md) · [Docker Compose på Proxmox och Linux](CONTAINER.md)

Läs [Nytt i 4.7](NYTT-4.7.md) för bildkontroll och återställning av inställningar.

Läs [Nytt i 4.6](NYTT-4.6.md) för kamerafrekvens och bildformat inför SDI-produktion.
Läs [Nytt i 4.5](NYTT-4.5.md) för sensorvärden och IRIZ-kommandon.
Läs [Nytt i 4.4](NYTT-4.4.md) för vitbalans och felsökning av IRIZ-displayen.
Se NYTT-4.2.md för kapacitetstest och val av styrprotokoll.
Läs även NYTT-4.1.md för att välja SDI-profil och öppna den klassiska vyn.
Se DRIFT.md för snabbprofiler, mätvärden, positioner och WDR.
Packa upp och kör följande i PTZ-Studio som ditt vanliga konto. Samma kommando gäller för nyinstallation och uppdatering.

    bash install.sh

Skriptet installerar saknade paket med sudo via apt eller pacman på Debian, Ubuntu, Manjaro och Arch. Det kontrollerar Python 3.10+, pip, FFmpeg, FFprobe, DejaVu, Pillow samt OBS- och ATEM-stöd. Internet behövs för hämtning. Pythonpaketen installeras vid behov i ~/.local/share/ptz-studio-mix. Medföljande MediaMTX är för x86-64.

Befintliga kameror, tallyval och tjänstefiler bevaras. En aktiv användartjänst startas om med ett kort avbrott. Vid nyinstallation startas tjänsten om en systemd-användarsession finns. Autostart vid inloggning är valfri. Aktivera den med `systemctl --user enable ptz-studio`. En tidigare stoppad tjänst förblir stoppad. Utan systemd startar du manuellt med `~/.local/bin/ptz-studio serve`. Starta om manuella processer efter uppdatering.

Öppna http://127.0.0.1:8080 eller din tidigare adress.

## Webbpanelen

**Drift** visar åtta demokameror med IRIZ-styrning och NDI avstängt.

![Drift med åtta demokameror](docs/drift.png)

**Prestanda** visar ett sparat kapacitetstest med virtuella RTSP-källor. Resultatet gäller testmiljön.

![Kapacitetstest med mätvärden per profil](docs/kapacitet.png)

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

## 2. Webbgränssnitt

```bash
ptz-studio serve
```

Öppna **http://127.0.0.1:8080**. Lägg till en kamera och ge den ett unikt kamera-ID och ett unikt NDI-namn. Exempel för en Axis-kamera, anpassa adress och profil:

```text
Kamera-ID: axis-1
NDI-namn: Axis V5915
RTSP: rtsp://192.168.1.100/axis-media/media.amp
Transport: TCP
Upplösning: Automatisk
Bildfrekvens: Automatisk
```

Om kameran kräver inloggning, använd `rtsp://användare:lösenord@IP/axis-media/media.amp`. URL-koda specialtecken såsom @ i lösenordet (exempel: %40). Använd ett separat kamera-konto med läsrättigheter.

När status är **Skickar NDI**, sök efter källan i din NDI-kompatibla mottagare, till exempel NDI Studio Monitor eller OBS med en kompatibel NDI-plugin (DistroAV). Källan brukar visas som **värdnamn (NDI-namn)**. Tänk på att status endast bekräftar att bryggan skickar bilddata till SDK:t, inte att en mottagare har etablerat en anslutning.

## 3. Terminal

Alla följande kommandon (utom `run` och `doctor`) styr den befintliga webbservern. Starta den först, eller använd systemd.

```bash
# Lägg till kamera; RTSP-adressen efterfrågas utan att visas i terminalen.
ptz-studio add "Axis V5915" --id axis-1

# Lista och styr
ptz-studio list
ptz-studio list --json
ptz-studio stop axis-1
ptz-studio start axis-1
ptz-studio edit axis-1 --resolution 1920x1080 --fps 25
ptz-studio edit axis-1 --no-audio
ptz-studio delete axis-1

# Fristående kamera i förgrunden, utan webbserver:
ptz-studio run "Testkamera"
# Ctrl+C avslutar. Detta kommando ändrar inte den sparade konfigurationen.
```

För skriptning kan du ange `--url 'rtsp://...'` men undvik lösenord i skalhistoriken. Övriga val: `--transport tcp|udp`, `--resolution auto|1280x720|1920x1080|3840x2160`, `--fps auto|25|30|50|60|30000/1001|60000/1001`, `--audio` eller `--no-audio`. `add --disabled` sparar en kamera utan att starta den. Kommandona har hjälp med `--help`.

## 4. Kör dygnet runt (systemd)

Installationsskriptet skapar en **användartjänst**. Starta inte samtidigt en separat `serve` med samma konfiguration.

```bash
systemctl --user daemon-reload
systemctl --user enable --now ptz-studio
systemctl --user status ptz-studio
journalctl --user -u ptz-studio -f
```

På en server som ska starta tjänsten redan vid boot utan interaktiv inloggning kan du aktivera linger för användaren:

```bash
sudo loginctl enable-linger "$USER"
```

Stoppa permanent med `systemctl --user disable --now ptz-studio`.

Konfigurationen sparas i `~/.config/ptz-studio/cameras.json` (eller `$XDG_CONFIG_HOME/ptz-studio/cameras.json`). Statusen Startad/Stoppad överlever omstart. Filen innehåller RTSP-inloggningsuppgifter i klartext och skapas med behörighet 0600. Behandla den som hemlig även i backup. FFmpeg och FFprobe får URL som processargument, vilket på vissa system kan vara synligt för andra lokala användare. Kör programmet på en betrodd värd, gärna under ett dedikerat konto. Adresser/lösenord ingår inte i list-API:t eller normala statusmeddelanden.

## 5. Webbåtkomst från en annan dator

Webbservern lyssnar som standard ENDAST på localhost. NDI-sändningen går ändå ut på nätverket.

**Rekommenderat: SSH-tunnel** från din dator (lokal port 8080 måste vara ledig):
```bash
ssh -N -L 8080:127.0.0.1:8080 användare@serverns-ip
```
Öppna http://127.0.0.1:8080. Utan webblösenord kontrollerar bryggan Host-headern för att förhindra DNS-rebinding; använd därför samma lokala port som serverns port.

Alternativ: explicit LAN-bindning med lösenord (Basic Auth). Använd endast i ett betrott nät bakom en TLS-proxy, eller använd SSH-tunnel istället, eftersom HTTP inte krypterar lösenord eller konfiguration.
```bash
umask 077
mkdir -p "$HOME/.config/ptz-studio"
read -r -s -p "Webblösenord (minst 12 tecken): " PW; echo
printf '%s\n' "$PW" > "$HOME/.config/ptz-studio/web-password"
unset PW
ptz-studio serve --host 0.0.0.0 --password-file "$HOME/.config/ptz-studio/web-password"
```
Logga in som `bridge` med valt lösenord. Kör inte detta direkt mot internet; brandväggsbegränsa port 8080. Om systemd används, skapa en tjänsteoverride med motsvarande argument och starta om tjänsten. CLI mot en annan server kan använda `--server https://...` och `--password-file /sökväg/till/web-password` (eller miljövariabeln BRIDGE_PASSWORD). Använd betrodd server och TLS.

## 6. Nätverk och prestanda

- NDI High Bandwidth är inte RTSP-passthrough: H.264/H.265 eller andra FFmpeg-stödda videokodekar avkodas till UYVY och kodas på nytt av NDI SDK. CPU-belastning och bitrate ökar.
- En 1080p60 NDI High Bandwidth-ström kan använda upp till ungefär 150 Mbit/s enligt NDI. 10 Gbit/s är en bra idé för flera samtidiga kameror, särskilt vid flera mottagare.
- Börja med 1080p25/30 och kontrollera verklig CPU- och nätverksbelastning. Sätt kamera, brygga och mottagare i samma VLAN vid första testet. Vid olika VLAN kan discovery behöva NDI Discovery Server och anpassade brandväggsregler.
- Debian-LXC kan vara en lämplig värd i Proxmox, men testa discovery och trafik mellan container och mottagare. Programmet kräver inte privilegierad LXC eller root.
- Denna version använder CPU-avkodning. NVIDIA/CUDA, Quadro P2200, exakt A/V-synkronisering med ursprungliga RTSP-tidsstämplar, NDI HX-utsändning och NDI-fjärrkontroll av PTZ ingår inte.
- Bildfrekvens och upplösning avläses vid varje återanslutning. Auto väljer upp till 3840×2160 och 120 fps; fast upplösning kan skala och lägga till svarta kanter. Bilden avflätas om FFmpeg markerar den som interlaced. Ljudet (om det finns) resamplas till stereo 48 kHz float PCM.
- Vid avbrott försöker varje kamera ansluta igen efter 3–30 sekunders väntan. Om inga bildstatusar kommer på 32 sekunder startas arbetsprocessen om. En dålig kamera ska därför inte stoppa de andra.
- NDI får SDK-syntetiserade tidskoder. Råbild/ljud över separata FFmpeg-pipes bevarar inte originalens PTS. Verifiera därför läppsynk och latency i din faktiska produktion innan kritiskt bruk.

## 7. Felsökning och test

```bash
ptz-studio doctor
ptz-studio list
```

Om bryggan inte ser kameran, kontrollera RTSP i VLC eller FFplay från samma maskin, testa TCP och korrekt streamprofil. Om status är Skickar NDI men mottagaren inte hittar källan, kontrollera brandvägg, VLAN, discovery och NDI-mottagaren.

Utvecklartest: `python3 -m unittest discover -s tests -v`. Testerna använder riktiga FFmpeg/FFprobe med en lokalt genererad H.264/AAC-testfil, och simulerar NDI-sändaren. De kontrollerar bild, ljud, återanslutning vid otillgänglig RTSP, konfiguration och HTTP-API. För äkta NDI-test krävs det officiella SDK:t, en kamera och en NDI-mottagare. Kör `doctor` efter installation och kontrollera sedan mottagen bild och ljud.

### Officiell dokumentation

- NDI SDK: <https://ndi.video/for-developers/ndi-sdk/>
- NDI SDK-nedladdning: <https://ndi.video/for-developers/ndi-sdk/download/>
- NDI Send API: <https://docs.ndi.video/all/developing-with-ndi/sdk/ndi-send>
- NDI-bandbredd: <https://docs.ndi.video/all/getting-started/white-paper/bandwidth>
- FFmpeg RTSP: <https://www.ffmpeg.org/ffmpeg-protocols.html#rtsp>

NDI® is a registered trademark of Vizrt NDI AB.
