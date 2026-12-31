# PTZ Studio 4.1

## Multiview

Lägg till en RTSP-källa, välj PTZ av om du inte vill styra en Axis och avmarkera Skicka NDI om du bara vill visa bilden. Öppna Multiview · RTSP. Välj layout, klicka på Fyll rutorna i kameraordning och spara. För tio kameror passar 4×3. Fyllning ersätter valen i de små rutorna först när du sparar. Bilden kräver att FFmpeg kan läsa källan. Tallyinställningar → Endast färgramar fungerar utan lampkonto.

En aktiv NDI-källa kan dela sin avkodade video med multivyn via en lokal Unix-socket. NDI-arbetaren väntar inte på multivyn. Multivyn får då NDI-källans upplösning och bildtakt före skalning. Vid start kan en separat RTSP-anslutning behövas. Samma adress och transport återanvänds i flera rutor. IRIZ-proxyn är fortfarande en separat signalväg.

## Kortare fördröjning

Välj Ändra → RTSP-proxy till IRIZ → Snabb 360p eller Snabb 720p. Spara och anslut kontrollern på nytt till samma adress. Byt profil utanför sändning eftersom anslutningen kan brytas. Båda använder H.264 Baseline, 25 fps, kortare intervall mellan nyckelbilder, liten kodarbuffert, snabbare kodning och direkt utmatning. Det kan ge sämre detaljåtergivning. Störningar på UDP kan ge bildfel. Börja med TCP och återgå till IRIZ Safe om videon är instabil. En 360p-profil minskar utgående upplösning men avkodar fortfarande hela insignalen. En lägre upplösning eller bildtakt i själva kameran kan därför hjälpa mer. Ändras den sparade RTSP-adressen påverkar det även NDI.

Under Prestanda → Prestanda per funktion visas processernas CPU i procent av en kärna. IRIZ visas när proxyn används. Bildmix, JPEG-kodning och skrivtid till utgångar mäts i ms per bild som glidande medelvärden. Skrivtiden inkluderar eventuell väntan på FFmpeg. Vid 25 fps finns 40 ms per bild. Parallella tider ska inte summeras. IRIZ-kortets FFmpeg-värden visar genomsnittlig utgående bildtakt och mediehastighet sedan start. Varaktigt under 1× kan tyda på att bearbetningen halkar efter. 1× utesluter inte buffrad fördröjning.

För att mäta hela fördröjningen, rikta kameran mot ett stoppur med millisekunder och fotografera stoppuret och IRIZ-skärmen i samma bild. Jämför tiderna flera gånger med samma källa och olika profiler. Stäng av multivyn med snabbknappen eller välj bort enskilda utgångar. NDI kan stoppas på varje kamerakort.

## Axis och VISCA-IP

Positioner och WDR visas för aktiverade Axis-kanaler. Läs position före en flytt. Pan och tilt anges i grader, zoom i Axis-enheter. Relativa värden är förändringar. Hem använder kamerans hemposition. IRIZ0 till IRIZ127 sparas i kameran via VAPIX. Antal och behörigheter beror på modell. Spara och Radera kan kräva utökad behörighet. Testa utanför sändning.

Bryggan hanterar kontinuerlig, absolut och relativ panorering och tilt, hem, positionsfråga, fråga om maxhastighet, zoom och fokus inklusive kombinerat direktkommando, fokusläge, ett kort AF-försök, presets, motljus, iris, ljusstyrka, exponering, slutare, gain, vitbalans, röd och blå förstärkning samt skärpa. Pan och tilt översätts med 16 enheter per grad. Bildfunktioner kräver stöd och behörighet i VAPIX eller ONVIF Imaging.

WDR använder VISCA 04 3D med 02 för på och 03 för av samt frågan 09 04 3D. Kamerans WideDynamicRange måste erbjuda läget via ONVIF. Efter skrivning läses läget tillbaka. Kontrollerns knapp kan använda en annan kommandovariant. Stöd på V5915 är inte verifierat. Detta är ett urval av VISCA-IP. Tillverkarspecifika kommandon, menyer, spårning och alla varianter av exponeringslägen täcks inte.

## Tio kameror

Testa först Spara CPU i Multiview. Det begär H.264 i 640×360 med 25 fps för Axis-adresser med sökvägen /axis-media/media.amp. För övriga adresser används ordinarie källa. Kameran måste stödja upplösningen. Aktiv delning från en NDI-arbetare har företräde. För 50 fps-källor väljer multivyn bilder före skalningen för att minska CPU-belastningen.

Under Ändra → IRIZ och multiview kan Källa för IRIZ-proxyn separat begära 360p25 eller 720p25 från Axis. Båda valen för delström ersätter streamprofile och inställningar för videoformat, upplösning, ljud och fps i den aktuella förfrågan. Kamerans sparade profil och huvudströmmen för NDI ändras inte. Välj Vidarebefordra utan omkodning om IRIZ accepterar kamerans egen H.264-profil. Om bilden blir svart, behåll delströmmen och välj Snabb 360p för omkodning till Baseline.

Spara CPU växlar även multivyns RTSP-kodare till x264 ultrafast. Det minskar beräkningsarbetet men kan ge sämre bildkvalitet vid samma bithastighet. Vid enbart webbvideo eller NDI påverkas ingen RTSP-kodare.
