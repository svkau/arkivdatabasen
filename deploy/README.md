# Driftsättning

Arkivdatabasen körs som en egen tjänst på en Linux-server (Ubuntu) med systemd:

```
internet ──https──> nginx ──http──> gunicorn (127.0.0.1:8102) ──> Django ──> SQLite
                      └── /static/ serveras direkt från /opt/arkivdatabasen/staticfiles
```

| Vad | Var |
|---|---|
| Kod och virtuell miljö | `/opt/arkivdatabasen` (ägs av administratören) |
| Databas | `/var/lib/arkivdatabasen/db.sqlite3` (ägs av tjänsteanvändaren) |
| Hemligheter | `/etc/arkivdatabasen/env` (root:arkivdatabasen, 640) |
| Säkerhetskopior | `/var/backups/arkivdatabasen` (en per dag, sparas 30 dagar) |
| Loggar | `journalctl -u arkivdatabasen` |

Tjänsten körs som systemanvändaren `arkivdatabasen`, som bara kan skriva i
databaskatalogen. Koden kan den bara läsa.

I exemplen nedan står `arkivdatabasen.example.se` för den riktiga subdomänen
och 8102 för porten. Kontrollera porten med `sudo ss -tlnp` och ändra i
`arkivdatabasen.service` och nginx-konfigurationen om den är upptagen.

## Första installationen

Ta en snapshot av servern först.

**1. Paket och systemanvändare**

```sh
sudo apt install sqlite3          # för säkerhetskopiering och felsökning
sudo adduser --system --group --no-create-home --home /var/lib/arkivdatabasen arkivdatabasen
sudo install -d -o arkivdatabasen -g arkivdatabasen -m 750 /var/lib/arkivdatabasen /var/backups/arkivdatabasen
```

**2. Koden och den virtuella miljön**

```sh
sudo install -d -o $USER -g $USER /opt/arkivdatabasen
git clone https://github.com/svkau/arkivdatabasen.git /opt/arkivdatabasen
cd /opt/arkivdatabasen
python3 --version                 # måste vara 3.13 eller senare
uv sync --frozen --no-dev --python-preference only-system
```

`--python-preference only-system` gör att miljön använder systemets Python.
En Python som uv laddar ner hamnar i administratörens hemkatalog, och den kan
tjänsteanvändaren inte läsa.

**3. Hemligheter**

```sh
sudo install -d -m 750 -g arkivdatabasen /etc/arkivdatabasen
sudo install -m 640 -g arkivdatabasen deploy/env.example /etc/arkivdatabasen/env
python3 -c 'import secrets; print(secrets.token_urlsafe(50))'   # ny nyckel
sudo nano /etc/arkivdatabasen/env  # klistra in nyckeln, sätt DJANGO_ALLOWED_HOSTS
```

**4. Databas och statiska filer**

```sh
sudo install -d -o arkivdatabasen -g arkivdatabasen /opt/arkivdatabasen/staticfiles
sudo -u arkivdatabasen deploy/manage.sh check --deploy
sudo -u arkivdatabasen deploy/manage.sh migrate
sudo -u arkivdatabasen deploy/manage.sh collectstatic --noinput
sudo -u arkivdatabasen deploy/manage.sh importera_startdata start-data
sudo -u arkivdatabasen deploy/manage.sh createsuperuser
```

**5. Tjänsten**

```sh
sudo cp deploy/arkivdatabasen.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now arkivdatabasen
systemctl status arkivdatabasen
curl -sI -H 'Host: arkivdatabasen.example.se' http://127.0.0.1:8102/admin/
```

Svaret från curl ska vara en omdirigering (301) till https, eftersom anropet
inte kommer via nginx.

**6. nginx**

```sh
sudo cp deploy/nginx-arkivdatabasen.conf /etc/nginx/sites-available/arkivdatabasen
sudo nano /etc/nginx/sites-available/arkivdatabasen    # sätt server_name
sudo ln -s /etc/nginx/sites-available/arkivdatabasen /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

**7. Certifikat**

DNS-posten (A och eventuellt AAAA) för subdomänen måste finnas innan certbot
körs. Kontrollera med `dig +short arkivdatabasen.example.se`.

```sh
sudo certbot --nginx -d arkivdatabasen.example.se
```

**8. Säkerhetskopiering**

```sh
sudo cp deploy/arkivdatabasen-backup.service deploy/arkivdatabasen-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now arkivdatabasen-backup.timer
sudo systemctl start arkivdatabasen-backup.service   # prova direkt
ls -l /var/backups/arkivdatabasen
```

Kopiorna ligger kvar på samma server. Hämta dem regelbundet till en annan
plats, till exempel med `rsync` över Tailscale.

**9. Kontroll**

- Logga in på `https://arkivdatabasen.example.se/admin/`.
- Skapa en API-nyckel i admin och prova:
  `curl -H 'Authorization: Api-Key <nyckel>' https://arkivdatabasen.example.se/api/v1/arkivbildare/?aid=10`
- När allt fungerar: höj `DJANGO_HSTS_SECONDS` till 31536000 och starta om
  tjänsten.

## Uppdatera till en ny version

```sh
cd /opt/arkivdatabasen
git pull
uv sync --frozen --no-dev --python-preference only-system
sudo -u arkivdatabasen deploy/manage.sh migrate
sudo -u arkivdatabasen deploy/manage.sh collectstatic --noinput
sudo systemctl restart arkivdatabasen
```

Ta en säkerhetskopia först om uppdateringen innehåller migreringar:
`sudo systemctl start arkivdatabasen-backup.service`.

## Årlig uppdatering

```sh
sudo -u arkivdatabasen deploy/manage.sh foresla_arsandringar
```

Förslagen granskas och genomförs sedan i admin (se huvud-README).
