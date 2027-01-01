# Skapa CT automatiskt med create-ct.sh 4.8.2

Kör som root i **Proxmox-nodens Shell** på x86-64. Skriptet skapar en ny CT med PTZ Studio 4.8.1 låst till en bestämd Git-version. 4.8.2 avser installationsverktyget. Webbpanelen visar därför 4.8.1.

```bash
curl -fL https://raw.githubusercontent.com/KaptenIT/PTZ-studio/version/4.8.2/create-ct.sh -o /root/create-ct.sh &&
bash /root/create-ct.sh
```

Välj lagring för mall och disk, brygga, eventuell VLAN-tagg, DHCP eller ledig fast IPv4 med prefix och gateway samt IRIZ-adressen. Vid DHCP rekommenderas reservation. Välj Intel om renderD128 erbjuds. Granska sammanfattningen och skriv **ja**. Debian-mallen och paketen kräver internet och DNS. Kör i en interaktiv terminal. Skriptet skapar en oprivilegierad CT med autostart, 4 kärnor, 4 GiB RAM och 12 GiB disk. Det installerar även SSH i gästen och frågar efter nytt lösenord för ptzweb. Använd SSH-kommandot som skrivs ut på din laptop. Webbpanelen på http://127.0.0.1:18080 nås genom tunneln. NDI ingår inte.

Tidigare installationer och kameror kopieras inte automatiskt. Vid fel efter skapandet lämnas CT:n kvar. Använd `pct list` och `pct enter CTID` på noden med det nya numret. En ny körning skapar en ny CT. Vid problem med lösenordsdialogen kan du köra `passwd ptzweb` inuti CT:n. Vid GPU-problem, följ den manuella guiden nedan. Proxmox måste stödja dev0 för automatisk enhetstilldelning. Flödet är testat med simulerade Proxmox-kommandon.

## Manuell installation i befintlig CT


Använd en ny **oprivilegierad Debian 13 Standard CT, amd64** med systemd. Ingen Docker, nesting eller privilegierad CT behövs. Börja med 4 kärnor, 4 GB RAM och 12 GB disk. Det är ett startförslag. Välj rätt brygga och VLAN för kamerorna, en egen stabil IP, DNS, internet för installationen och Start at boot. Använd en separat CT som du litar på. LXC delar värdens kärna.

## 1. I CT-konsolen som root

```bash
apt-get update
apt-get install -y git ca-certificates
git clone --branch version/4.8.1 --depth 1 https://github.com/KaptenIT/PTZ-studio.git /root/PTZ-studio
cd /root/PTZ-studio
bash install-lxc.sh
```

Ange IRIZ-kontrollerns IPv4-adress. Tjänsten startar automatiskt under kontot ptz-studio. Installationsskriptet kan köras igen i samma källkatalog. Det sparar IRIZ-adressen i /etc/default/ptz-studio-lxc och behåller befintliga kamerafiler i /var/lib/ptz-studio/. För byte av kontroller, kör skriptet med den nya adressen som argument och uppdatera tillåtna RTSP-klienter i webbpanelen. Vid första start tillåts endast localhost och kontrollern för RTSP. NDI ingår inte i LXC-installationen.

## 2. Intel-grafik på ZimaBoard 2

**På Proxmox-värden** kontrollerar du först vilken renderingsenhet som tillhör Intel.

```bash
ls -l /dev/dri/renderD*
cat /sys/class/drm/renderD128/device/vendor
```

Fortsätt om svaret är 0x8086. Om noden saknas behöver värden först känna igen grafiken. Den här guiden förutsätter renderD128. Vid flera grafikkort ska du kontrollera rätt enhet före tilldelning.

**Inuti CT**, efter första installationen, hämta gruppnumret.

```bash
getent group render | cut -d: -f3
```

Stäng av CT:n. I Proxmox med stöd för Device Passthrough väljer du **CT → Resources → Add → Device Passthrough**. Ange sökväg `/dev/dri/renderD128`, GID från CT:n, UID 0 och rättigheter 0660. Låt CT:n vara oprivilegierad. Dela endast renderingsenheten. Värden behåller grafiken. Grafiken kan inte samtidigt vara helt tilldelad en VM via PCI-passthrough.

Starta CT:n och kör där som root. Installationsskriptet hämtar nu Intel-drivrutinen och startar om tjänsten. Det går också att installera intel-media-va-driver direkt med apt och starta om tjänsten.

```bash
cd /root/PTZ-studio
bash install-lxc.sh
ptz-gpu-check
```

Kontrollen använder tjänstekontot och syntetisk H.264. Den provar avkodning samt Baseline-kodning vid 720p25 och 1080p25. Vid behörighetsfel jämför du `ls -ln /dev/dri/renderD128` och `id ptz-studio` i CT:n. Om kodningen inte stöds kan avkodningen ändå fungera.

Välj **Intel** för kamerans avkodning i PTZ Studio. För multivyns RTSP-kodning väljer du även **Spara CPU**. Kontrollera Kodare i multivyn under drift. IRIZ-proxyn kodas fortfarande på CPU. Mät verklig belastning med dina egna kameror.

## 3. Webbpanel och drift

Om CT:n saknar SSH-konto kan du som root i CT:n köra följande och välja ett lösenord för det nya kontot. Använd befintligt konto om du redan har ett.

```bash
apt-get install -y openssh-server
adduser operator
systemctl enable --now ssh
hostname -I
```

Öppna tunneln **på laptopen**. Ersätt CT-IP med containerns adress. Låt terminalen vara öppen.

```bash
ssh -N -L 18080:127.0.0.1:18080 operator@CT-IP
```

Öppna http://127.0.0.1:18080 på laptopen. Webbpanelen är lokal utan inloggning. Ge bara betrodda personer konto i containern. Peka IRIZ på CT-IP med samma VISCA-port per kanal som tidigare. Tillåt SSH från administrationen, VISCA UDP från IRIZ samt RTSP TCP 8554 och vid behov UDP 8000–8001 från godkända klienter.

```bash
systemctl status ptz-studio-lxc
journalctl -u ptz-studio-lxc -f
systemctl restart ptz-studio-lxc
```

## Flytt från Docker

Säkerhetskopiera data/ privat. Stoppa Docker-instansen före övergång. Stoppa sedan LXC-tjänsten med `systemctl stop ptz-studio-lxc`. Kopiera önskade cameras*.json från data/ till /var/lib/ptz-studio/ med ägare och grupp ptz-studio och rättighet 0600. Filerna kan innehålla lösenord. Utelämna cameras.network.json när nätet ändrats och behåll LXC:s nya cameras.rtsp.json om du vill börja med den nya tillåtelselistan. Starta med `systemctl start ptz-studio-lxc`. Kontrollera adresser, åtkomst, bild, styrning och tally före produktion.
