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
