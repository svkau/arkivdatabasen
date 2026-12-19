"""Rapportera avvikelser i registret."""

from __future__ import annotations

import datetime

from django.core.management.base import BaseCommand

from register.kontroll import kontrollera_allt


class Command(BaseCommand):
    help = 'Kontrollerar registrets konsistens och listar avvikelser.'

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            '--datum',
            type=datetime.date.fromisoformat,
            default=None,
            help='Datum (ÅÅÅÅ-MM-DD) som giltighet bedöms mot. Standard: i dag.',
        )

    def handle(self, datum: datetime.date | None, **options) -> None:
        avvikelser = kontrollera_allt(datum)
        for avvikelse in avvikelser:
            self.stdout.write(str(avvikelse))
        stil = self.style.WARNING if avvikelser else self.style.SUCCESS
        self.stdout.write(stil(f'{len(avvikelser)} avvikelser.'))
