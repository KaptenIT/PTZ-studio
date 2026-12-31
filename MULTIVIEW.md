# PTZ Studio 3.9 • Multiview 25 fps

Packa upp och öppna PTZ-Studio. Kör som samma användare som tidigare.

    bash video.sh
    bash update.sh
    systemctl --user restart ptz-studio

Vid manuell drift startar du i stället om processen. Omstart ger ett kort avbrott. video.sh kontrollerar Pillow och installerar vid behov med pip i en separat katalog under hemkatalogen. På Manjaro kan du alternativt installera python-pillow med pacman. Befintligt NDI-bibliotek, kameror och systemd-inställningar sparas. Nyinstallation beskrivs i START.md.

## Första testet

1. Öppna Multiview · video i webbpanelen. Välj Webbvideo och RTSP. Börja med 2×2, 1280 × 720, 25 fps och 4 Mbit/s.
2. Välj plats för varje kamera och spara. Rutorna fylls radvis. Tomma rutor är svarta. Vid avbrott visas kameranamnet och OFFLINE efter högst ett par sekunder. Återanslutning sker automatiskt.
3. Öppna rtsp://192.168.2.124:8554/multiview i VLC om serveradressen är oförändrad. Samma adresslista, eventuell inloggning och transport gäller som för cam1. Bilden kodas i H.264 Baseline utan ljud.
4. Välj NDI för att publicera samma komposition med namnet PTZ Studio - Multiview. NDI kräver fungerande libbridge.so. Namnet är reserverat när multivyn sänder NDI.
5. Till IRIZ kan du prova länken som Stream URL. Lämna VISCA-adressen och porten för respektive kanal oförändrade. Vid problem prova 720p25 med 2 Mbit/s. Spara alltid kamerans ursprungliga RTSP-källa i PTZ Studio. Använd aldrig multivyn som källa till sig själv.

## Prestanda och mätning

Frekvensval 15, 25 och 30 fps. Välj 720p eller 1080p. Ramarna följer OBS, vMix eller ATEM enligt kamerans tallyinställningar. De är inte fördröjningskompenserade.

Varje unik vald källa öppnas en extra gång med kamerans sparade RTSP-adress och transport. Dubbletter i rutnätet återanvänder samma läsare. Det görs ingen automatisk växling till sekundärström. Välj en lågupplöst RTSP-källa som separat kamerapost utan egen NDI eller VISCA om datorn är hårt belastad. Multivyn använder CPU för avkodning, skalning och kodning. Öka antalet kameror gradvis. Aktivera bara nödvändiga utgångar.

Kamerornas fps avser avkodade bilder, mix avser den sammansatta bildens takt, rtsp och web visar bilder matade till kodaren respektive JPEG-bilder skapade på servern och ndi räknar sändningsanrop som SDK-bryggan godkänt. Detta mäter inte mottagarens visade fps. Vid lägre källfrekvens används senaste bild flera gånger. Webbvideon är MJPEG och kan kräva hög bandbredd. JPEG-kodning för webben pausas när ingen tittar. För att stoppa själva kompositionen avmarkerar du alla tre utgångar och sparar. Den gamla Axis JPEG-vyn är kvar separat.

Lokalt integrationstest med simulerad källa och en offlinekamera körs med python3 tests/grid_check.py när tjänsten är av och portarna är lediga.

## Preview och Program

Under Multiview · video väljer du 1 × 4, 2 × 4 eller 2 × 8 under de två stora rutorna. Välj kameror radvis och spara. De gamla rutnäten finns kvar. Samma layout används för webbvideo, RTSP och NDI. Den enklare JPEG-vyn har enbart färgramar.

Auto visar första valda kameran med grön respektive röd tally. Vid flera träffar visas antalet. Saknas matchning visas Ingen källa. En källa som samtidigt ingår i båda lägena får rött. Välj en fast RTSP-retur i stället för Auto för att se mixerns faktiska bild inklusive eventuell grafik. Lägg först till returen som videokälla i PTZ Studio. Varje unik vald källa läses en gång av multivyn. Kontrollera faktisk bildfrekvens vid hög belastning.
