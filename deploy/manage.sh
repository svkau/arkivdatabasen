#!/bin/sh
# Kör manage.py med tjänstens miljö. Körs som tjänsteanvändaren:
#   sudo -u arkivdatabasen /opt/arkivdatabasen/deploy/manage.sh <kommando>
set -eu
set -a
. /etc/arkivdatabasen/env
set +a
cd /opt/arkivdatabasen
exec .venv/bin/python manage.py "$@"
