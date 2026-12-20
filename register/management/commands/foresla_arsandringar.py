"""Ta fram ändringsförslag inför ett nytt år från indelningssystemet."""

from __future__ import annotations

import datetime
from collections import Counter

from django.core.management.base import BaseCommand, CommandError

from register.arsandringar import Forslagsgenerator, Registerlage, jamfor, spara_forslag
from register.indelning import IndelningsFel, hamta_ar
from register.models import Andringsforslag


class Command(BaseCommand):
    help = (
        'Tar fram ändringsförslag för ett år utifrån indelningssystemet och sparar dem för granskning i admin. '
        'Tidigare ej behandlade förslag för samma år ersätts.'
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            '--ar', type=int, default=datetime.date.today().year + 1, help='Året ändringarna gäller (standard: nästa år).'
        )

    def handle(self, ar: int, **options) -> None:
        try:
            fore = hamta_ar(ar - 1, med_overgangar=True)
            efter = hamta_ar(ar)
        except IndelningsFel as fel:
            raise CommandError(str(fel)) from fel
        if not efter:
            raise CommandError(f'Indelningssystemet har inga enheter för {ar} ännu.')

        lage = Registerlage()
        skillnader = jamfor(ar - 1, fore, lage)
        if skillnader:
            self.stdout.write(self.style.WARNING(
                f'Registret skiljer sig från indelningssystemet {ar - 1} på {len(skillnader)} punkter. '
                'Kontrollera dem med jamfor_med_indelning; förslagen kan annars bli missvisande.'
            ))

        forslag = Forslagsgenerator(ar, fore, efter, lage).skapa()
        antal = spara_forslag(ar, forslag)
        typer = Counter(f.get_typ_display() for f in forslag)
        for typ, n in typer.items():
            self.stdout.write(f'  {typ}: {n}')
        anmarkningar = sum(1 for f in forslag if f.anmarkning)
        self.stdout.write(self.style.SUCCESS(f'{antal} förslag för {ar} sparade.'))
        if anmarkningar:
            self.stdout.write(self.style.WARNING(f'{anmarkningar} förslag har anmärkningar som behöver granskas.'))
        if Andringsforslag.objects.filter(ar=ar, status=Andringsforslag.Status.GENOMFORD).exists():
            self.stdout.write('Obs: det finns redan genomförda förslag för året.')
