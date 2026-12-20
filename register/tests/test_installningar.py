"""Produktionsinställningarna prövas i en egen process, eftersom settings
läses en gång när Django startar."""

import os
import subprocess
import sys
from pathlib import Path

ROT = Path(__file__).resolve().parents[2]


def kor_i_produktion(kod: str, **extra: str) -> subprocess.CompletedProcess:
    """Kör Python-kod med produktionsmiljövariabler satta."""
    miljo = {
        **os.environ,
        'DJANGO_SETTINGS_MODULE': 'config.settings',
        'DJANGO_DEBUG': '0',
        'DJANGO_SECRET_KEY': 'testnyckel-' + 'abcdefghij' * 6,
        'DJANGO_ALLOWED_HOSTS': 'arkivdatabasen.example.se',
        **extra,
    }
    return subprocess.run(
        [sys.executable, '-c', kod], cwd=ROT, env=miljo, capture_output=True, text=True
    )


def test_driftkontrollen_ger_inga_anmarkningar():
    resultat = kor_i_produktion(
        'import django; django.setup();'
        'from django.core.management import call_command;'
        'call_command("check", deploy=True, fail_level="WARNING")'
    )
    assert resultat.returncode == 0, resultat.stderr


def test_csrf_betror_tillatna_vardar():
    resultat = kor_i_produktion(
        'from django.conf import settings;'
        'print(settings.CSRF_TRUSTED_ORIGINS, settings.SECURE_SSL_REDIRECT)'
    )
    assert resultat.stdout.strip() == "['https://arkivdatabasen.example.se'] True"


def test_produktion_kraver_hemlig_nyckel():
    resultat = kor_i_produktion(
        'from django.conf import settings; settings.SECRET_KEY', DJANGO_SECRET_KEY=''
    )
    assert 'DJANGO_SECRET_KEY' in resultat.stderr
