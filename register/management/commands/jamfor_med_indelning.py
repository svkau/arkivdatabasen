"""Jämför registret med indelningssystemet för ett år."""

from __future__ import annotations

import datetime

from django.core.management.base import BaseCommand, CommandError

from register.arsandringar import jamfor
from register.indelning import IndelningsFel, hamta_ar


class Command(BaseCommand):
    help = 'Jämför registrets värden den 1 januari med indelningssystemet för samma år.'

    def add_arguments(self, parser) -> None:
        parser.add_argument('--ar', type=int, default=datetime.date.today().year, help='År att jämföra (standard: i år).')

    def handle(self, ar: int, **options) -> None:
        try:
            enheter = hamta_ar(ar)
        except IndelningsFel as fel:
            raise CommandError(str(fel)) from fel
        skillnader = jamfor(ar, enheter)
        for skillnad in skillnader:
            self.stdout.write(str(skillnad))
        stil = self.style.WARNING if skillnader else self.style.SUCCESS
        self.stdout.write(stil(f'{len(skillnader)} skillnader mot indelningssystemet {ar}.'))
