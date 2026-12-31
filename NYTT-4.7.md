# PTZ Studio 4.7

## Bildkontroll

Aktivera webbvideo under Multiview → Layout och utgångar. Öppna Bildkontroll och välj en kameraruta. Zebra markerar ljusa partier vid 90, 95 eller 100 procent. Välj Av för enbart histogram. Histogrammet bygger på bilden före markeringarna.

Webbläsaren tar fyra prover per sekund från den befintliga multivyn när panelen är öppen och fliken synlig. Analysen utgår från en förminskad JPEG-bild utan ram och namnlist. Små högdagrar kan försvinna. Använd värdena för jämförelser, inte som en kalibrerad SDI-mätning. Markeringarna syns bara i provbilden.

## Återställ en inställningsfil

Vid ändring sparas den tidigare läsbara JSON-versionen i samma katalog med ändelsen .bak. En identisk sparning behåller kopian. Om kopian inte kan skrivas avbryts sparningen. Kapacitetstestets rapport undantas. Kopiorna kan innehålla lösenord och är läsbara endast för ägaren med normala Linux-filrättigheter.

Exempel för kamerorna med standardkatalog och användartjänst. Kontrollera filens datum först. Kommandona sparar även en separat kopia av nuvarande fil.

```bash
cd "${XDG_CONFIG_HOME:-$HOME/.config}/ptz-studio" &&
ls -l cameras.json.bak &&
python3 -m json.tool cameras.json.bak >/dev/null &&
systemctl --user stop ptz-studio &&
cp -p cameras.json "cameras.json.before-$(date +%s)" &&
cp -p cameras.json.bak cameras.json &&
systemctl --user start ptz-studio
```

Om kopieringen avbryts efter stoppet, kontrollera filerna och starta tjänsten igen med `systemctl --user start ptz-studio`.

För multivyn används cameras.grid.json. Övriga filer har tilläggen .network.json, .rtsp.json, .tally.json och .vmix.json efter cameras. Varje fil har sin egen historik. Kontrollera kamerakopplingarna efter återställning. Kopior på samma disk skyddar inte mot diskfel eller ändringar i själva kameran.
