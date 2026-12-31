# PTZ Studio 4.1 · samtidig multiview och IRIZ

Tio separata lokala RTSP-källor cam1–cam10 spelade upp samma rörliga H.264 Baseline-testmönster med 640×360, 25 fps och cirka 1 Mbit/s via TCP. Multivyn sändes via RTSP i 1280×720 med layout 4×3, målfrekvens 25 fps, produktionsläge, Spara CPU och viloläge. Alla kameror använde delad ingång. Mottagarna var FFmpeg-processer som räknade mottagna videopaket. Testmiljön hade en Linux-kvot på två CPU-kärnor, 8 GiB minnesgräns, FFmpeg 7.1.5 och MediaMTX 1.12.3.

| Test med samtidig multiview | IRIZ i snitt per mottagare | Mottagen multiview | CPU av två kärnor |
|---|---:|---:|---:|
| En aktiv Snabb 360p | 24,7 fps | 22,9 fps | 84 % |
| Tio utan omkodning | 24,85 fps | 22,1 fps | 89,5 % |
| Tio aktiva Snabb 360p | 23,42 fps | 2,6 fps | 100 % |

Tio samtidiga omkodningar mättade servern. På denna maskin var en aktiv omkodning betydligt bättre för multivyn. Använd direkt vidarebefordran bara om kontrollern godtar kamerans eget format. Även vid en aktiv omkodning låg mottagen multiview under 25 fps.

## Mottagen bildtakt per sekund

| Kanal | Utan omkodning | Snabb 360p |
|---|---:|---:|
| cam1 | 23,4 | 23,7 |
| cam2 | 26,1 | 23,1 |
| cam3 | 25,6 | 22,9 |
| cam4 | 26,2 | 23,4 |
| cam5 | 24,1 | 21,6 |
| cam6 | 25,6 | 21,8 |
| cam7 | 24,1 | 24,8 |
| cam8 | 24,6 | 23,6 |
| cam9 | 23,2 | 24,3 |
| cam10 | 25,6 | 25,0 |

## Delning och vila

I alla tre körningarna rapporterade källservern noll läsare före start, en läsare per källa när multivyn startat och fortfarande en per källa när IRIZ-mottagarna var igång. Vid kontroll 14 sekunder efter att samtliga mottagare stängts var antalet läsare åter noll för varje källa och multivyn hade inga kvarvarande videoprocesser.

## Begränsningar

Cirka 16 sekunders mätning per körning efter uppvärmning. Källor, mottagare och PTZ Studio delade CPU-kvot. Uppvärmningen var 10 sekunder vid kopiering och 17 sekunder vid omkodning. Räknarna uppdaterades var 250 ms. I kopieringstestet anslöt vissa mottagare sent och läste ikapp buffrad video, vilket kan ge över 25 fps. Resultaten gäller dessa korta lokala körningar och fastställer inte långsiktig kapacitet eller fördröjning till IRIZ-skärmen. SDI, fysiska kontrollrar, kameror, GPU-avkodning och riktiga NDI-mottagare ingick inte.
