# PTZ Studio 3.7 • fysisk tally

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

- OBS Studio 28 eller senare. Under Verktyg aktiverar du WebSocket-servern. Ange IPv4, port (normalt 4455) och OBS-lösenord under Tally · OBS och ATEM. Ange exakt namn på en programscen för respektive kamera. Matchning sker mot den aktiva scenen, inte enskilda källor i grupper eller bild-i-bild.
- ATEM SDI. Ange switcherns IPv4-adress och välj fysisk ingång 1–8 beroende på modell. Tillåt UDP 9910. Kräver att switchern lämnar tally per källa till PyATEMMax. Väntar på ATEM-tally betyder att sådan information saknas.
- vMix. Ange IP i Multiview och ingång under Ändra. TCP 8099. Multivyns Program/Preview-ramar är fortfarande kopplade till vMix. Kamerakorten visar den fysiska lampans senast avlästa läge.

Program tänder och övriga lägen släcker. Invertering växlar logiken. Fördröjning 0–5000 ms filtrerar korta växlingar och tillkommer utöver avläsningsintervallet. Vid okänd signal begärs off även med invertering. Tänd, Släck och Auto åsidosätter mixern tills du trycker Följ mixer eller startar om. Test återgår automatiskt.

Vid normal avstängning eller avaktivering försöker programmet återställa det ursprungligen avlästa värdet. Vid strömavbrott, nätverksfel eller krasch kan lampan stå kvar. Kontrollera manuellt. Upprepade identiska mixerbesked ger inga nya skrivningar. Axis-parametern kan vara beständig. Kontrollera med Axis hur täta ändringar påverkar lagringen före långvarig användning med många klipp.

## Uppgifter

Separata konton finns i cameras.tally.json bredvid kamerafilen, klartext med rättighet 600. De returneras inte som lösenord till webbpanelen. Tomt lösenord behåller det gamla för samma värd och konto. Avaktiverad tar bort tallykontot. Om du byter kamera-IP tas kopplingen bort. Använd endast i betrott nät. Håll webbpanelen lokal eller använd SSH-tunnel.
