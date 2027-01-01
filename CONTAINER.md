# PTZ Studio 4.8 i Docker

Kör på Linux x86-64 med Docker Engine och Compose v2 som stöder `up --wait`. På Proxmox rekommenderas en egen Debian 13-VM med bryggat nätverkskort på kamerornas VLAN. Börja med 4 vCPU (CPU-typ host) och 4 GB RAM och följ belastningen. Detta är ett startförslag, inte ett uppmätt krav. Installera [Docker Engine och Compose i gästen](https://docs.docker.com/engine/install/debian/). Ingen Docker-installation behövs på Proxmox-värden.

## Start

Packa upp och gå till PTZ-Studio i gästen. Kör som vanlig användare med Docker-behörighet eller använd `sudo bash container.sh` från kontot. Kör inte install.sh samtidigt. Det installerar den separata systemd-versionen.

```bash
bash container.sh
docker compose ps
docker compose logs --tail 50 studio
```

Bygget hämtar Python, FFmpeg, Intel-drivrutin, Pillow och mixerbibliotek vid första start. MediaMTX ingår. NDI SDK och NDI-utgång ingår inte i containeravbilden. Stäng av NDI före migrering. Kontrollera även att Auto för multivyn använder en tillgänglig RTSP-källa.

Öppna en SSH-tunnel från din dator. Byt ut användare och gäst-IP i exemplet.

```bash
ssh -N -L 18080:127.0.0.1:18080 andreas@192.168.2.124
```

Öppna http://127.0.0.1:18080 i webbläsaren. Låt tunneln vara öppen.

## Kamera och nätverk

Containern delar gästens nätverk för RTSP, VISCA IP och mixerkommunikation. Vanlig Docker krävs eftersom rootless har annan nätverks- och filägarmappning. Appen körs utan root, med skrivskyddat program och tillfällig /tmp. Begränsa åtkomst i gästens brandvägg till produktionsnätet. Webbpanelen är lokal och saknar lösenord, så använd en betrodd gäst.

Ge gästen en fast adress. Peka IRIZ på gästens IP. Behåll kanalens VISCA-port (första kanalen UDP 52381), RTSP TCP 8554 och vid UDP även 8000–8001. Standard för IRIZ är 192.168.2.119. Ändra vid behov via PTZ_CONTROLLER i en lokal .env bredvid compose.yaml. Kontrollera även tillåtna RTSP-klienter och vald lokal IP i webbpanelen.

## Intel N150

Börja på CPU. För VAAPI måste Linux-gästen själv ha tillgång till /dev/dri/renderD128. Vid Proxmox kräver detta normalt att grafiken tilldelas VM:n. Det kan påverka värdens bildutgång. Skriptet ändrar inget i Proxmox.

```bash
bash container.sh intel
docker compose exec studio python -c "import relay; print(relay.decoder('intel'))"
```

Välj Intel eller Auto i kamerans GPU-inställning. Tom parentes betyder att provavkodningen inte hittade en fungerande Intel-väg. Detta gäller befintlig H.264-avkodning för IRIZ. IRIZ kodas på CPU. Multivyn kan även använda Intel för RTSP-kodning med Spara CPU och Intel valt på minst en kamera i multivyn. Kör samma startkommando med intel vid uppdateringar. Utan argument tas enhetsåtkomsten bort.

## Flytt och uppdatering

Stoppa med `docker compose down`. Flytta hela projektet inklusive data/ och eventuell .env privat till nästa Linux-dator. För en tidigare systemd-installation, stoppa den först med `systemctl --user stop ptz-studio` och kopiera innehållet från ~/.config/ptz-studio/ till en ny data/ i projektet. Bevara en separat kopia före byte. Filerna innehåller lösenord. Se till att det nya kontot äger katalogen och filerna. Starta sedan med samma skript. Vid uppdatering kan du packa upp den nya versionen separat och flytta över data/ och .env efter stopp.

Kontrollera nätverksval, IRIZ-bild, joystick och tally innan produktion. Låt bara en instans styra kamerorna. Inställningar och .bak ligger kvar efter stopp. Docker startar om tjänsten efter processfel eller omstart av värden om du inte stoppat den manuellt. Hälsokontrollen rapporterar status men startar inte själv om en hängande process.
