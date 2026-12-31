# PTZ Studio 3.9 • fysisk tally

Från en installerad version 3.x, kör i den uppackade katalogen PTZ-Studio som samma användare som tidigare.

    bash update.sh
    systemctl --user restart ptz-studio

Vid manuell körning startar du i stället om processen. Installera valfritt OBS- och ATEM-stöd med bash mixers.sh före omstart. Det kräver pip och internet. Biblioteken installeras separat under ~/.local/share/ptz-studio-mix. Manuell styrning och vMix kräver inga nya beroenden.

## Kontrollera först en kamera utanför sändning

1. Öppna http://127.0.0.1:8080 och välj Tallyinställningar på rätt kamerakort. Kontrollera adressen. Lampan styrs via RTSP-källans IPv4-adress på HTTP 80, även om RTSP använder en annan port. Använd kamerans egen IP, inte proxyn.
2. Välj Manuell. Ange ett separat Axis-konto med behörighet att läsa och ändra TallyLED.Usage. Använd lägsta behörighet som fungerar. Byt tidigare delade lösenord innan de används. Tryck Spara tally.
3. Läs hämtar nuvarande parameter. Test 3 s sätter on (off om den redan är on) och återställer det avlästa värdet. Titta på de fysiska lamporna. Prova Släck, Tänd, Auto. Auto betyder kamerans vanliga nätverksindikering, som kan lysa under strömning. En avläst parameter är ingen optisk bekräftelse.
4. Vid HTTP 401/403 kontrollera tallykontot. Vid nekad ändring eller saknad parameter, anteckna feltexten. Skicka aldrig lösenord. PTZ- och videoanvändaren påverkas inte.

## Automatiska källor

Ställ in en gemensam dator per typ av mixer. Välj sedan källa per kamera. Ändringar av lampinställningarna gäller direkt utan omstart av video eller PTZ.

Under Tallyinställningar på kamerakortet väljer du från anslutna mixrar. Markera Endast färgramar om du vill köra utan fysisk lampa. Rött visar Program, grönt Preview. Rött prioriteras.

- OBS Studio 28 eller senare. Aktivera WebSocket och ange IP, port (normalt 4455) och lösenord under Tally · OBS och ATEM. Välj en scen eller källa. Källor följer aktiverade objekt även i grupper och underliggande scener. Ett aktiverat objekt kan vara skymt. Preview kräver studioläge.
- ATEM. Ange IP under Tally · OBS och ATEM. Tillåt UDP 9910. Namn och tally beror på vad switchern rapporterar till PyATEMMax.
- vMix. Ange IP under Multiview för TCP 8099. Välj ingång från listan eller ange nummer under Ändra. Ett eget nummer i Tallyinställningar har företräde. Kontrollera numren efter omordning.

Ingångar för vMix och ATEM sparas som nummer, OBS-val som namn. Listorna hämtas automatiskt när en mixer är ansluten. Du kan också fylla i uppgifterna manuellt.

Program tänder och övriga lägen släcker. Invertering växlar logiken. Fördröjning 0–5000 ms filtrerar korta växlingar och tillkommer utöver avläsningsintervallet. Vid okänd signal begärs off även med invertering. Tänd, Släck och Auto åsidosätter mixern tills du trycker Följ mixer eller startar om. Test återgår automatiskt.

Vid normal avstängning eller avaktivering försöker programmet återställa det ursprungligen avlästa värdet. Vid strömavbrott, nätverksfel eller krasch kan lampan stå kvar. Kontrollera manuellt. Upprepade identiska mixerbesked ger inga nya skrivningar. Axis-parametern kan vara beständig. Kontrollera med Axis hur täta ändringar påverkar lagringen före långvarig användning med många klipp.

## Uppgifter

Separata konton finns i cameras.tally.json bredvid kamerafilen, klartext med rättighet 600. De returneras inte som lösenord till webbpanelen. Tomt lösenord behåller det gamla för samma värd och konto. Avaktiverad tar bort tallykontot. Om du byter kamera-IP tas kopplingen bort. Använd endast i betrott nät. Håll webbpanelen lokal eller använd SSH-tunnel.
