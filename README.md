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
  överlappande perioder, värden utanför arkivbildarens period och verksamma
  arkivbildare utan giltig ansvarig enhet.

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

## Tester

```sh
uv run pytest
```
