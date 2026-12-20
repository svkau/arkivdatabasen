#!/bin/sh
# Säkerhetskopierar databasen med SQLite:s backup-kommando, som ger en
# konsistent kopia även medan tjänsten är igång. Kopior äldre än 30 dagar
# tas bort. Kopiera katalogen vidare från servern för att ha en kopia
# någon annanstans.
set -eu
KALLA=/var/lib/arkivdatabasen/db.sqlite3
MAL=/var/backups/arkivdatabasen
sqlite3 "$KALLA" ".backup '$MAL/db-$(date +%F).sqlite3'"
find "$MAL" -name 'db-*.sqlite3' -mtime +30 -delete
