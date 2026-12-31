# IRIZ / AXIS 2.0

Packa upp katalogen IRIZ-2 i din hemkatalog. Python 3.9 eller senare räcker. Stoppa först gamla bryggan med Ctrl+C så att 52381 blir ledig. Spara version 1.1 som reserv.

    cd ~/IRIZ-2
    python3 studio.py

Detta använder laptopens IP 192.168.2.78. På Companion-datorn kör du i stället

    python3 studio.py --bind 192.168.9.194

Öppna http://127.0.0.1:8787 på samma dator. Från en annan dator kan du använda ssh -L 8787:127.0.0.1:8787 user@192.168.9.194 och öppna samma lokala adress om SSH är tillgängligt.

1. Välj kamera 01. Kontrollera adressen 192.168.2.111 och kontot ptz. Ange lösenord, kryssa i Aktivera kanal och spara. Uppdatera status efter några sekunder. Lyssnar betyder att startkontrollen lyckats och UDP-porten är öppen. Det är ingen löpande hälsokontroll.
2. Välj en ny plats för varje annan Axis-kamera med VAPIX PTZ. Ange eget namn, unik IPv4-adress och inloggning. Avmarkera för att inaktivera. Rensa IP och avmarkera för att även ta bort sparat lösenord. Gör ändringar med joysticken i vila. Bara den sparade kanalen startar om.
3. I IRIZ anger du samma brygg-IP för alla kanaler och olika portnummer 52381–52390 i ordning. VISCAIP, LAN, Payload ON. Kontrollern är 192.168.2.119, kan ändras med --controller. Tillåt UDP från den adressen på använda portar. Kontrollera att IRIZ sparar flera poster med samma IP och olika portar. Bild går separat via varje kameras RTSP-adress.
4. Testa låg hastighet och en kamera i taget. Bryggan försöker stoppa kontinuerlig rörelse efter två sekunders tystnad. Vid nätverksfel kan stopp utebli. Ha kamerans egen kontroll tillgänglig. Bildfunktioner beror på firmware och behörigheter. För diagnostik kör python3 iriz.py --probe --camera http://192.168.2.111 --user ptz med respektive kamera.

Konfiguration inklusive lösenord ligger lokalt i ~/.config/iriz-axis/cameras.json i klartext med rättighet 600. Använd en betrodd dator och ett skyddat LAN. Lokala användare kan använda webbsidan utan inloggning. VISCA UDP saknar autentisering. HTTP Digest krypterar inte trafiken. Exponera inte tjänsterna mot internet.

## Frivillig autostart på Companion-datorn med systemd

Stoppa manuell körning först. Tjänstefilen är för 192.168.9.194. Ändra den om datorns adress är en annan.

    mkdir -p ~/.config/systemd/user
    cp ~/IRIZ-2/iriz.service ~/.config/systemd/user/
    systemctl --user daemon-reload
    systemctl --user enable --now iriz.service
    journalctl --user -u iriz.service -f

För start även utan inloggning kan du aktivera loginctl enable-linger "$USER". Stoppa och inaktivera med systemctl --user disable --now iriz.service.

Testa lokalt med python3 test_iriz.py och python3 test_studio.py när bryggan är stoppad. Det senare testet binder tio portar på loopback.
