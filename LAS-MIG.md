# IRIZ PTC-TN till AXIS V5915

Python 3.9 eller senare på Linux. Inga extra paket, inget nc och ingen sudo behövs.
Kör från katalogen där du packat upp filerna. Använd ett betrott kameranät.
Byt tidigare delade lösenord. Använd ett vanligt Axis-konto med PTZ-behörighet och ett ONVIF-konto med samma uppgifter för bildinställningarna. Börja med Operator. Vissa ändringar kan kräva högre behörighet.

## Start på laptopen 192.168.2.78

    python3 iriz.py --probe
    python3 iriz.py

Första kommandot läser position, gränser och ONVIF Imaging. Det andra startar bryggan. Skriv lösenordet vid frågan. Vid HTTP 401/403 för position, kontrollera det vanliga kontots VAPIX-behörighet. Om endast Imaging misslyckas kan styrningen ändå fungera.

På Companion-datorn används i stället

    python3 iriz.py --bind 192.168.9.194

Ange samma datoradress i IRIZ. Tillåt inkommande UDP 52381 från 192.168.2.119 i datorns brandvägg och eventuell routing mellan näten. Bryggan tillåter endast den konfigurerade avsändaradressen. VISCA UDP saknar autentisering. HTTP Digest krypterar inte trafiken. Exponera inga portar mot internet.

## IRIZ

Skapa en ny kanal med VISCAIP, LAN och UDP 52381. Kameraadressen i kontrollern ska vara datorns adress. Börja med Payload ON. Prova OFF om handskakningen misslyckas. Både rå VISCA och Sony-huvud väljs automatiskt per paket. Spara, välj kanalen och testa en kort rörelse när kameran kan röra sig fritt. Använd först låg hastighet.

För bild används SP RTSP, RTSP Auth ON och kamerans konto. Ange kamerans adress i Stream URL även när kontrolladressen är datorns.

    rtsp://192.168.2.111:554/axis-media/media.amp

Bryggan skickar ingen video. Bild förutsätter att IRIZ tillåter separat strömadress och klarar formatet.

## Reglage och begränsningar

* VAPIX hanterar kontinuerlig pan/tilt, zoom, fokus, AF på/av/växla, home, motljus samt presets IRIZ0–IRIZ127. Lagra skriver över samma namn. Radering tar bort det namngivna presetet. Presets kräver rätt behörighet. One-push AF är en approximation med 450 ms autofokus.
* Absolut och relativ position använder 16 VISCA-enheter per grad. Direkt zoom och fokus kräver Min/Max i query=limits. Skalorna är ungefärliga.
* Iris och ljusstyrka använder VAPIX om respektive gränser annonseras, annars ONVIF Imaging. Vid manuell VAPIX-iris stängs autoiris av. Återställ autoiris i kamerans webbgränssnitt vid behov.
* Slutartid, gain, R-gain (CrGain), B-gain (CbGain), och skärpa använder ONVIF Imaging. Leta i --probe efter ExposureTime, Gain, Iris, CrGain, CbGain med Min/Max samt MANUAL i respektive grupp. Stöd kräver även att SetImagingSettings accepteras. Reglagen kan ändra exponeringsläge eller vitbalans till manuellt. Välj manuell exponering respektive manuell vitbalans före stegning om aktuella värden saknas. Prova direktvärde först. Auto/manuell exponering och vitbalans stöds. Steg, reset till mittvärde och direktvärden är ungefärliga. Ingen garanti för alla VISCA-varianter, tillverkarspecifika knappar eller exakt matchning av kamerans skala.
* Kameran kan spara ändringar. Anteckna bildinställningarna före test. VISCA completion betyder accepterat API-anrop, inte att mekaniken nått målet. Versions- och strömsvar är emulerade.
* Kontinuerlig rörelse stoppas efter två sekunder utan nytt körkommando för respektive funktion. Vissa kontroller skickar bara vid ändring, använd då korta rörelser eller t.ex. --timeout 4. Ctrl+C försöker stoppa pågående rörelser. Tidsgränsen är mjuk och kan fördröjas av API-anrop. Vid nätverksavbrott eller processkrasch kan stopp utebli. Ha kamerans webbkontroll tillgänglig.
* Bryggan använder /onvif/services med första videokällan från GetVideoSources och källa 0 som reserv. --source ändrar källan. --camera https://... kräver betrott certifikat. --user väljer konto. AXIS_PASSWORD kan anges via miljön i stället för lösenordsfrågan.

## Felsökning

RX betyder mottaget paket, TX är svaret. Om inget syns, kontrollera kanal, destination och brandvägg. Om bara första paketet syns, spara RX och TX och prova motsatt Payload-läge. Vid Avvisat, spara raden och närmast föregående RX. Kör bara en instans per port. För passiv loggning utan svar eller kamerakontakt används python3 iriz.py --listen.

Lokala tester körs med python3 test_iriz.py. De använder en simulerad HTTP-kamera och lokala UDP-paket. Ingen fysisk IRIZ eller Axis behövs.
Version 1.1. --probe visar även utvalda VAPIX-sensorparametrar och ONVIF-feltext om tillgänglig. Sensorparametrarna läses utan ändring.
