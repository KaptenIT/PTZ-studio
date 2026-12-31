# PTZ Studio 4.0 · tio samtidiga RTSP-källor

Linux x86-64 med en CPU-kvot på två kärnor och 8 GiB minnesgräns. FFmpeg 7.1.5 och MediaMTX. Tio publicerare spelade samma sex sekunder långa, förkodade rörliga testmönster i en slinga som separata RTSP-strömmar cam1–cam10 över lokal TCP. H.264 Main för 1080p50 och 720p25, Baseline för 360p25. Ingen ljudkanal. Inga fysiska kameror, IRIZ-skärmar eller NDI-sändare.

Varje körning hade cirka tio sekunders uppvärmning efter anslutning och därefter cirka 15 sekunders mätning. Mottagarna räknade videopaket med FFmpeg i kopieringsläge. Avläsningarna uppdaterades var 250 ms, vilket kan ge mindre avvikelser från 25 fps. Högre värden kan även bero på att tidigare buffrade bilder lästes ikapp. CPU inkluderar källor, mottagare, servrar och övrigt arbete i samma container. 100 % avser hela kvoten.

## Tio separata mottagare

Snabb-profilerna kodar om till Baseline 25 fps. Kopiering bevarar insignalen.

| In | Ut | Medel fps | Min–max | CPU |
|---|---|---:|---:|---:|
| 1080p50 | Snabb 360p | 6,0 | 5,1–6,9 | 100,0 % |
| 720p25 | Snabb 360p | 17,8 | 14,4–25,7 | 100,0 % |
| 720p25 | Snabb 720p | 15,4 | 14,4–17,1 | 100,0 % |
| 360p25 | Kopiering | 24,9 | 24,5–25,1 | 32,5 % |
| 360p25 | Snabb 360p | 25,0 | 24,6–25,3 | 82,0 % |

### Mottagen bildtakt per kanal

| Kanal | 1080p50 → Snabb 360p | 720p25 → Snabb 360p | 720p25 → Snabb 720p | 360p25 → Kopiering | 360p25 → Snabb 360p |
|---|---:|---:|---:|---:|---:|
| cam1 | 6,1 | 14,8 | 17,0 | 25,1 | 24,6 |
| cam2 | 6,3 | 18,5 | 17,1 | 25,0 | 25,0 |
| cam3 | 5,1 | 24,5 | 14,4 | 24,9 | 25,0 |
| cam4 | 6,9 | 14,8 | 14,4 | 25,0 | 24,7 |
| cam5 | 5,4 | 14,8 | 14,8 | 24,5 | 25,0 |
| cam6 | 6,0 | 25,7 | 15,6 | 25,1 | 25,0 |
| cam7 | 6,1 | 18,6 | 14,4 | 25,0 | 25,0 |
| cam8 | 6,1 | 14,4 | 16,3 | 25,0 | 24,9 |
| cam9 | 5,6 | 14,8 | 14,4 | 24,9 | 25,3 |
| cam10 | 6,5 | 17,0 | 15,4 | 25,0 | 25,3 |

## Multiview med tio ingångar

Separata körningar med tio ingångar, en 4×3-mosaik i 1280×720 och en mottagare. Målet var 25 fps. Inga parallella IRIZ-omkodningar i dessa körningar. Utgående fps är mottagarens mätning. Ingångarnas fps är medelvärdet av fem stickprov per källa i multivyn.

| In | Antal med bild | In per källa, medel | Ut fps | CPU |
|---|---:|---:|---:|---:|
| 1080p50 | 10 | 10,0 | 6,0 | 100,0 % |
| 720p25 | 10 | 19,0 | 4,5 | 100,0 % |
| 360p25 | 10 | 25,0 | 18,2 | 96,5 % |
| 360p25 · Spara CPU | 10 | 25,1 | 23,4 | 79,5 % |

Spara CPU testades med samma 360p25-källor och snabbare RTSP-kodning. Källorna var redan lågupplösta. Automatisk profilförhandling med Axis har inte testats.

Två inledande anslutningar till multivyn gav HTTP 404 vid för tidig anslutning. Tabellen använder omkörningar där mottagaren väntade på publiceringen. Rådata innehåller även de två försöken. Mätningen avser genomströmning under kort belastning. Den mäter varken långsiktig stabilitet eller total fördröjning till en fysisk bildskärm.
