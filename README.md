# Arkivdatabasen

Register över Svenska kyrkans arkivbildare, deras arkiv och arkivansvariga
enheter från och med år 2000. Django-applikation med admin för redigering.
Se `CLAUDE.md` för bakgrund och beslut.

## Kom igång

```sh
uv sync
uv run python manage.py migrate
uv run python manage.py importera_startdata start-data   # --rensa för att ersätta befintlig data
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

Admin finns på <http://127.0.0.1:8000/admin/>.

## Kommandon

- `importera_startdata KATALOG [--rensa]`: importerar CSV-filerna och
  rapporterar avvikelser.
- `kontrollera_register [--datum ÅÅÅÅ-MM-DD]`: listar avvikelser, t.ex.
  överlappande perioder, värden utanför arkivbildarens period, verksamma
  arkivbildare utan giltig ansvarig enhet och felaktiga arkiv-id.
- `jamfor_med_indelning [--ar ÅÅÅÅ]`: jämför registret med indelningssystemet.
- `foresla_arsandringar [--ar ÅÅÅÅ]`: tar fram ändringsförslag (se nedan).

## Årlig uppdatering

Indelningssystemet publicerar nästa års indelning i förväg. Så här förs
ändringarna in:

1. `uv run python manage.py jamfor_med_indelning --ar <i år>`: kontrollera att
   registret stämmer med indelningssystemet innan förslagen tas fram.
2. `uv run python manage.py foresla_arsandringar --ar <nästa år>`: tar fram
   ändringsförslag och sparar dem. Körs kommandot igen ersätts de förslag som
   ännu inte behandlats.
3. Granska förslagen i admin under *Ändringsförslag*. Förslag med anmärkning
   behöver särskild uppmärksamhet. Justera föreslaget aid för nya
   arkivbildare och ny ansvarig där det behövs.
4. Markera förslagen och välj *Genomför markerade förslag*. De genomförs i rätt
   ordning (nya arkivbildare, ändringar, upphörande, arkivansvar, borttagna
   ansvariga enheter) och avbryts vid första fel.
5. Fyll i grupp-id för nya ansvariga enheter när grupperna finns i ESSArch
   (filtrera på tomt grupp-id under *Ansvariga enheter*).
6. `jamfor_med_indelning --ar <nästa år>` och `kontrollera_register` ska därefter
   inte visa några skillnader.

## REST API (läsning)

Alla anrop kräver en API-nyckel, som skapas i admin under *API Key
Permissions › API keys*. Nyckeln visas bara en gång när den skapas.

```sh
curl -H "Authorization: Api-Key <nyckel>" "https://<värd>/api/v1/arkivbildare/?orgnr=2520030145"
```

Inloggade administratörer kan också bläddra i API:et i webbläsaren.

| Ändpunkt | Filter |
|---|---|
| `/api/v1/arkivbildare/` | `aid`, `orgnr`, `enhetsid`, `ansvarig` (ansvarig enhets aid), `enhetstyp`, `verksam` (true/false) |
| `/api/v1/arkivbildare/<aid>/` | Fullständig post med historik och arkiv |
| `/api/v1/ansvariga/` | `aid`, `orgnr`, `grupp_id`, `enhetsid` |
| `/api/v1/ansvariga/<aid>/` | |

Alla ändpunkter tar `datum=ÅÅÅÅ-MM-DD` (standard: i dag). Datumet styr vilka
tidsbundna värden (namn, enhetsid, enhetstyp m.m.) som visas och filtreras på,
t.ex. `?enhetsid=7467&datum=2008-06-01`. Organisationsnummer kan anges med
eller utan bindestreck. Listor sidindelas med 100 poster per sida (`page=`).

## Miljövariabler (produktion)

| Variabel | Betydelse |
|---|---|
| `DJANGO_DEBUG` | `0` i produktion (standard `1`) |
| `DJANGO_SECRET_KEY` | Krävs när DEBUG är av |
| `DJANGO_ALLOWED_HOSTS` | Kommaseparerad lista |
| `DJANGO_DB_PATH` | Sökväg till SQLite-filen (standard `db.sqlite3`) |
| `DJANGO_HSTS_SECONDS` | HSTS-tid i sekunder när DEBUG är av (standard `3600`) |

När DEBUG är av krävs https, och `CSRF_TRUSTED_ORIGINS` sätts från
`DJANGO_ALLOWED_HOSTS`. Installation med nginx, gunicorn och systemd beskrivs
i [deploy/README.md](deploy/README.md).

## Tester

```sh
uv run pytest
```

## Licens

MIT, se [LICENSE](LICENSE).
