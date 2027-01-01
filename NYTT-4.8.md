# PTZ Studio 4.8

Välj en installation per dator. Kör som vanlig användare i den uppackade katalogen.

| Installation | Kommando | Lokal webbpanel |
|---|---|---|
| Linux med valfritt NDI | `bash install.sh` | http://127.0.0.1:8080 |
| Docker Compose utan NDI | `bash container.sh` | http://127.0.0.1:18080 |
| Docker med Intel-enhet | `bash container.sh intel` | http://127.0.0.1:18080 |

Se [Docker och flytt](CONTAINER.md) för Proxmox och [uppdatering](UPPDATERA.md) för Linux. Säkerhetskopiera inställningarna före uppdatering. Docker använder data/ och den vanliga installationen använder normalt ~/.config/ptz-studio/.

## Multiview

Med fasta källor för både Preview och Program behöver bara de två stora rutorna full storlek. Övriga källor skalas direkt till miniatyrstorlek. Dynamiska rutor kan fortfarande växla till alla kameror. En vald 360p-delström kan förstoras vid visning. En vilande RTSP- eller NDI-utgång kräver ingen extra råbild när bara webbvideon används. Utgångarna väcks när en ny bild finns.

För att prova Intel-kodning av multivyns RTSP, välj Intel som avkodare på minst en kamera i multivyn och slå på Spara CPU. Kontrollera Kodare i multivyn. Programmet testar H.264 Baseline med VAAPI och använder CPU om provet misslyckas eller skrivningen till kodaren avbryts. IRIZ-proxyn behåller sin befintliga kodning. GPU-stöd förutsätter drivrutin och behörighet till render-enheten. På Debian med identifierad Intel-grafik försöker install.sh installera intel-media-va-driver om den saknas och paketet finns tillgängligt.

## Kort belastningstest

Två körningar per version med cirka åtta sekunders mätning vardera. Tio lokala RTSP-adresser cam1–cam10 med samma syntetiska 360p25 H.264-klipp över TCP. Webbmultivyn kördes med 1080p25, pv16, fasta cam1 och cam2, Spara CPU och vilande RTSP-utgång. CPU avser hela testmiljön med kvot motsvarande två kärnor, inklusive trafikgeneratorn.

| Version | Webbvideo, fps | CPU i respektive körning |
|---|---|---|
| 4.7.1 | 9,5 och 7,6 | 100,0 % och 100,3 % |
| 4.8 | 22,6 och 24,3 | 93,1 % och 68,6 % |

Kort mätintervall och schemaläggning kan ge värden strax över 100 %. Endast sista körningen klarade kapacitetstestets gränser. Resultaten gäller denna layout och visar inte garanterade 25 fps, effektförbrukning, SDI-latens eller prestanda på N150. Intel-hårdvara och fysisk IRIZ ingick inte i testet.
