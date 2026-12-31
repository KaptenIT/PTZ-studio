# PTZ Studio 4.5 för Axis och IRIZ

Kör `bash install.sh` som tidigare användare utanför sändning. Tjänsten kan startas om. Välj Axis VAPIX. Under **Drift → kamerans pil → Positioner, WDR och sensor → Läs sensorvärden** visas en ögonblicksbild av kamerans konfigurerade värden, inklusive modell, firmware och alternativ för flera reglage. Automatik kan göra att faktiska optiska värden skiljer sig från de sparade manuella inställningarna.

## IRIZ och V5915 med firmware 8.45.4.5

Ändringarna är testade med simulerade svar. Prova först utanför sändning. Anteckna befintliga värden och kontrollera resultatet på kameran efter varje ändring. Sensorinställningar kan sparas i kameran och påverka SDI-bilden. VAPIX-kontot behöver skrivrättigheter.

| Reglage | VISCA efter 81 01 04 | Översättning |
|---|---|---|
| Mode-A / Mode-M | 39 00 / 03 | Auto respektive helmanuell exponering |
| SAE / AAE | 39 0A / 0B | Auto med manuell slutare respektive bländare |
| Bright | 39 0D | Manuellt Bright-läge |
| Shutter | 0A / 4A | Steg eller direktindex i kamerans 22 slutartider. Välj Mode-M eller SAE. |
| Gain | 0C / 4C | Kamerans gainsteg i Mode-M |
| Indoor / Outdoor | 35 01 / 02 | fixed_indoor / fixed_outdoor1 |
| Brightness upp / ned | A1 00 00 00 01 / 00 | Ett steg i Brightness 0–100. Separat från Bright-läget. |
| Flip-Off / HV | A4 00 / 03 | VideoRotation 0° / 180° |
| AF Normal / Low | 58 02 / 03 | AutoFocusSensitivity normal / low |
| WDR | 3D 02 / 03 | På / av med kontrolläsning. Även från webbpanelen. |

Sensorvägen för grundläggande exponering, slutare, gain, skärpa och WDR används vid ONVIF-felet NoImagingForSource. VISCA använder index för slutartid. IRIZ kan visa andra tidsbeteckningar. Jämför med kamerans läsbara sensorvärden. Manuellt shutter-underläge visas som Mode-M. Att välja Mode-M på nytt väljer helmanuellt läge.

## Begränsningar

- One Push WB skickade bara lägesvalet 35 03 i inspelningen. Version 4.4 kunde då visa One Push utan att kameran låste färgerna. Version 4.5 avvisar valet när VAPIX saknar hold. Använd AWB eller manuell R/B.
- Flip-H, Flip-V och hög AF-känslighet saknar motsvarande sensorval. ExposureWindow är en exponeringszon och används inte som fokuszon.
- Exp Comp, flimmerreducering, DRC-steg, AWB-känslighet, kontrast, fokuszoner och POS Speed saknar verifierad mappning i denna sensorgrupp. DRC-steg översätts inte till binär WDR. BLC-kommandot skickas fortfarande men status saknades i positionssvaret.
- Kopplingen mellan IRIZ-knappar och tillverkarspecifika koder bygger på knappordningen. Kontrollera särskilt A1, A4 och 58 på utrustningen.
- Vid lokal uppspelning av 59 paket med simulerade kameravärden hanterades 18 av 38 styrpaket och 13 av 21 frågor. Två av styrpaketen var POS Speed med prefix 81 0A. Loggen innehöll ingen vridning av slutarratten eller WDR-växling. Dessa har testats separat med simulerade svar.
