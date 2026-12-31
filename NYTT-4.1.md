# PTZ Studio 4.1

Kör `bash install.sh` från den uppackade katalogen som vanligt användarkonto. Tjänsten kan startas om, så välj en tid utanför sändning. Befintliga profiler och NDI-val bevaras. För nya kameror är Skicka NDI av i panelen. Aktivera de nya profilerna per kamera efter behov.

## Webbpanel

Drift visar en rad per kamera. Pennan öppnar redigering och pilen visar bland annat tally, positioner, WDR, NDI och IRIZ. Bildtakt visar IRIZ-utgången när den rapporterar fps, annars multivyns avkodade ingång om den finns. Bildmixrar samlar OBS, vMix och ATEM. Nätverk innehåller serveradress, åtkomst och transport. Du kan välja Klassisk vy eller öppna /classic på samma server. Båda använder samma inställningar.

## Förslag för produktion med SDI

1. Koppla kamerans SDI direkt till produktionsmixern. PTZ Studio hanterar nätverksvideo och styrning. Ingen SDI-ingång krävs på PTZ-servern.
2. Öppna pennan under Drift. Kontrollera Axis-adressen och välj kanal under Styrning och tally. Under IRIZ och multiview väljer du Använd SDI-profil för Axis. Spara. Prova först med en kamera.
3. Profilen begär H.264 360p25 från /axis-media/media.amp. Den ersätter streamprofile och videoformat för denna delström. Snabb 360p kodar vid behov om till Baseline för kontrollern. Om IRIZ redan accepterar kamerans video kan du välja Vidarebefordra utan omkodning för att minska CPU-belastningen. Huvudadressen för NDI ändras inte.
4. Under Multiview väljer du ingångar, exempelvis 4×3 för tio kameror. Markera Produktionsläge, Spara CPU och Vila utan tittare. Välj Webbvideo och önskade utgångar, sedan Spara multiview. Produktionsläge sänker Linux-prioriteten för multivyn och dess underprocesser. Vid överbelastning kan multivyn därför tappa bildtakt.
5. Under Prestanda ser du CPU per funktion, lokala tider, FFmpegs räknare och tidsdrift. Öppna testklockan och fotografera den tillsammans med IRIZ-skärmen för ett mått på total fördröjning. Positiv drift innebär att utgående medietid halkat efter serverklockan sedan första provet. Den kan påverkas av mätintervallet, anslutningsstart och tidsstämplar. Under Multiview syns senaste bildintervall och lokalt överhoppade rutor.

## Hur delning och vila fungerar

Delad ingång går via en intern, lösenordsskyddad MediaMTX-sökväg på servern. En läsare per kamera hämtar den komprimerade bilden och delar den till IRIZ och multivyn. Omkodning och avkodning kan fortfarande kosta CPU var för sig. Delning kräver en aktiv IRIZ-proxy. Profilerna Huvudström direkt och Separat Axis hämtar i stället sin egen RTSP-bild. Auto kan återanvända aktiv NDI-avkodning. Profilen vald för en kamera styr alla dess multiview-rutor.

Webbvideo vilar utan tittare. Med Vila utan tittare startas RTSP-multivyn på begäran och stängs efter en kort väntetid. Tillåt några sekunder vid anslutning. För en mottagare med kort timeout kan du stänga av vilan. När alla tittare kopplat ned stoppas multivyns ingångar. IRIZ-proxyn släpper sina ingångar efter några sekunder. PTZ och tally fortsätter oberoende av bilden.

Enskilda NDI-källor har egna upplösningar, bildfrekvenser och val för vila. När vila är vald hålls NDI-sändaren annonserad och videoarbetet pausas efter ungefär åtta sekunder utan mottagare. För NDI-multivyn styrs detta av multivyns vila. Kräver att biblioteket exponerar NDIlib_send_get_no_connections. Om funktionen saknas fortsätter video skickas. Även en förhandsvisning i ett annat program kan räknas som mottagare.

## Avkodning

CPU är grundvalet. Intel och AMD använder VA-API och NVIDIA använder CUDA/NVDEC via FFmpeg. Automatisk GPU provar tillgängliga enheter med ett lokalt H.264-test. Vid misslyckat test används CPU. Kontrollera GPU-drivrutiner och användarens behörigheter till renderingsenheterna. Testet garanterar inte stöd för varje codec eller profil. Välj CPU om en riktig källa inte fungerar. H.264-kodningen använder fortfarande x264 på CPU. Inga drivrutiner installeras automatiskt.
