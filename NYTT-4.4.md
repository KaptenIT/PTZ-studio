# PTZ Studio 4.4

Kör `bash install.sh` som samma användare som tidigare utanför sändning. Tjänsten kan startas om. Ladda om webbpanelen.

## Kontrollera återkopplingen

Välj Axis VAPIX som styrutgång. Öppna Drift och fäll ut kameran med pilen. Under **VISCA · senaste svar per reglage** syns senast behandlade kommando och fråga per reglage med tid och VISCA-data. Webbpanelen uppdateras ungefär varannan sekund. Uppgifterna kommer från trafiken och visar vad bryggan skickade. Mottagandet på kontrollern går inte att bekräfta där.

Vrid på fokusringen, släpp och jämför **Fokusratt** och **Fokus · fråga**. Om bara rattens tid ändras har bryggan inte sett en ny fokusfråga. Om frågevärdet ändras och displayen står still behöver man kontrollera mottagningen och tolkningen i kontrollern. Läs fokus visar kamerans egen skala medan VISCA använder 4096–49152. Frågor läses på nytt även vid återanvänt sekvensnummer. Dubblettskydd för kommandon finns kvar.

## Vitbalans

När ONVIF Imaging svarar NoImagingForSource används VAPIX ImageSource.I0.Sensor för vitbalans. Kontot måste få läsa och ändra sensorparametrarna. Välj manuell vitbalans och prova R-Gain och B-Gain var för sig. Reglagen skriver WhiteBalanceManualR respektive WhiteBalanceManualB och väljer manuellt läge. Kamerans Gain för exponering ändras inte. VISCA använder 0–255. Om kameran saknar intervallinformation antas samma skala för dessa två parametrar när värdet ryms där.

AWB väljer automatisk vitbalans. VISCA One Push (04 35 03 följt av 04 10 05) simuleras med cirka två sekunders automatik och låsning. Håll kameran stilla på en vit referens. VAPIX kräver att kameran annonserar auto och hold. ONVIF kräver läsbara färgvärden i AUTO och stöd för MANUAL. Kontrollera resultatet på kamerakortet. Kvittensen på startkommandot gäller mätstarten. Vid fel under låsning kan kameran stå kvar i AUTO.

Reservvägen gäller vitbalans. Slutartid och exponeringsläge kan fortfarande ge NoImagingForSource. OBS-anslutningar visar status i panelen med mindre loggutskrift vid nekad anslutning.
