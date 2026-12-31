# PTZ Studio 1.0 – RTSP till NDI®

Ett litet Linuxprogram för att konvertera IP-kameror till **NDI High Bandwidth** (inte NDI HX). Samma program för Debian och Manjaro, med webbgränssnitt och terminal. En isolerad arbetsprocess per kamera; FFmpeg avkodar RTSP och det officiella NDI SDK:t sänder bild och ljud.

## 1. Installera

Förväntad plattform: Debian 12/13 eller aktuell Manjaro, x86-64 eller aarch64, Python 3.9+, FFmpeg 5+ och NDI Linux SDK 6.x. Installera först beroendena:

**Debian**
```bash
sudo apt update
sudo apt install python3 ffmpeg g++ unzip
```

**Manjaro**
```bash
sudo pacman -S --needed python ffmpeg gcc unzip
```

Hämta **NDI SDK för Linux** på <https://ndi.video/for-developers/ndi-sdk/download/>. Packa upp den officiella distributionen och följ dess installations-/licensinstruktioner tills du har en SDK-katalog med `include/Processing.NDI.Lib.h` och `lib/` med en NDI-biblioteksfil för din arkitektur. SDK-licensen måste accepteras separat; SDK:t ingår inte i detta ZIP-arkiv. Standard-SDK:t skickar High Bandwidth, och har enligt NDI stöd för videoprogram samt privata/icke-kommersiella integrationer. Kontrollera de aktuella licensvillkoren för ditt användningsfall.

Packa upp PTZ Studio. Kör i katalogen som vanligt användarkonto, inte root:

```bash
cd ptz-studio
./install.sh "/sökväg/till/NDI SDK for Linux"
export PATH="$HOME/.local/bin:$PATH"
ptz-studio doctor
```

Byt SDK-sökvägen mot din faktiska katalog. Skriptet bygger en liten C++-brygga mot ditt SDK och installerar programmet i `~/.local/share/ptz-studio` (eller `$XDG_DATA_HOME/ptz-studio`). Det kopierar **inte** NDI SDK-filerna till systemet. Låt SDK-katalogen ligga kvar på samma sökväg.

`doctor` kontrollerar att FFmpeg och NDI-biblioteket går att ladda och att SDK:t kan skapa en NDI-sändare. Det är inte ett nätverkstest. Stoppa tjänsten innan ominstallation.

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
