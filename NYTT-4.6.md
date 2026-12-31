# PTZ Studio 4.6 · Kamerafrekvens och bildformat

Installera med `bash install.sh` som samma användare och ladda om webbpanelen. Uppdateringen i sig byter inget bildformat.

**Testa utanför sändning.** Formatbyte kan bryta SDI och nätverksvideo och kräva omstart. PTZ Studio startar inte om kameran. Kamerakontot behöver behörighet att ändra parametrarna.

1. Öppna **Drift → kamerans pil → Positioner, WDR, sensor och SDI → SDI · frekvens och bildformat** på en Axis VAPIX-kanal.
2. Välj **Läs kamerans format**. Notera båda ursprungsvärdena. Stoppa kamerarörelser.
3. Välj 50 eller 60 Hz. Tryck **Byt frekvens** och bekräfta. Alternativt väljer du **Tillåt IRIZ i 30 s** och trycker på motsvarande Flicker-knapp på samma kanal. Läs om formatet efteråt. En ny läsning från webbpanelen avbryter tillståndet. Att stänga dialogen återkallar inte tillståndet.
4. Välj det bildformat som matchar mixern och tryck **Byt bildformat**. Om kameran inte svarar, vänta tills den är tillgänglig och läs om båda värdena före fler ändringar. Kontrollera även kamerans webbgränssnitt vid krav på omstart.
5. Kontrollera faktisk SDI-signal med mottagare eller SDI-analysator före eventuell formatkonvertering. Kontrollera upplösning, progressivt eller sammanflätat format och exakt bildtakt. För återställning väljer du ursprunglig frekvens först och sedan ursprungligt format.

## Vad som styrs

PTZ Studio läser VAPIX-definitionerna för ImageSource.I0.CaptureFrequency och ImageSource.I0.Video.CaptureMode vid varje åtgärd. Endast annonserade alternativ kan skrivas. Vid ändring läses värdet tillbaka. Parametrarna gäller kamerans bildinsamling. SDI-utgångens signal mäts inte av programmet. Ett läge märkt 60 Hz garanterar varken 59,94 eller exakt 60 bilder/s. Matchande format garanterar inte fassynkronisering.

I den testade V5915-exporten erbjöds 720p25, 720p50, 1080p25, 1080p50 och 1080i50 vid 50 Hz. 60 Hz-format läses från kameran efter bytet.

IRIZ-kommandona 81 01 04 23 01 FF och 81 01 04 23 02 FF tolkas enligt knappordningen som 50 respektive 60 Hz. Bara den frekvens som bekräftats i webbpanelen kan aktiveras en gång inom 30 sekunder. Flicker Off ändrar inget. Ingen slutartid skrivs av funktionen. Mappningen och SDI-effekten behöver testas på den fysiska utrustningen.
