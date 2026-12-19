"""Importera startdata från CSV-filer (pipe-separerade) till registret.

Förväntade filer i katalogen: arkivbildare.csv, ansvariga.csv, names.csv,
enhetsids.csv, enhetstyper.csv, lkfs.csv, samfs.csv, skps.csv och arkiv.csv.
orgnrs.csv ignoreras eftersom organisationsnumret är ett fast värde på
arkivbildaren.
"""

from __future__ import annotations

import csv
import datetime
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from register.kontroll import kontrollera_allt
from register.models import (
    EGENSKAPER,
    AnsvarigEnhet,
    Arkiv,
    Arkivbildare,
    Enhetsid,
    EnhetstypVarde,
    Lkf,
    Namn,
    Samf,
    Skp,
)

#: Fil och värdekolumn för varje egenskapsmodell.
EGENSKAPSFILER = {
    Namn: ('names.csv', 'name'),
    Enhetsid: ('enhetsids.csv', 'enhetsid'),
    EnhetstypVarde: ('enhetstyper.csv', 'enhetstyp'),
    Lkf: ('lkfs.csv', 'lkf'),
    Samf: ('samfs.csv', 'samf'),
    Skp: ('skps.csv', 'skp'),
}


def las_csv(sokvag: Path) -> list[dict[str, str]]:
    """Läs en pipe-separerad CSV-fil med rubrikrad."""
    if not sokvag.exists():
        raise CommandError(f'Filen saknas: {sokvag}')
    with sokvag.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f, delimiter='|'))


def datum(varde: str) -> datetime.date | None:
    """Tolka ett ISO-datum; tom sträng ger None."""
    return datetime.date.fromisoformat(varde) if varde else None


class Command(BaseCommand):
    help = 'Importerar startdata från en katalog med CSV-filer.'

    def add_arguments(self, parser) -> None:
        parser.add_argument('katalog', type=Path, help='Katalog med CSV-filerna.')
        parser.add_argument(
            '--rensa',
            action='store_true',
            help='Töm registret innan import. Utan flaggan avbryts importen om registret inte är tomt.',
        )

    def handle(self, katalog: Path, rensa: bool, **options) -> None:
        if not katalog.is_dir():
            raise CommandError(f'Katalogen finns inte: {katalog}')
        if Arkivbildare.objects.exists() and not rensa:
            raise CommandError('Registret innehåller redan data. Använd --rensa för att ersätta det.')

        with transaction.atomic():
            if rensa:
                self._rensa()
            self._importera(katalog)

        avvikelser = kontrollera_allt()
        if avvikelser:
            self.stdout.write(self.style.WARNING(f'{len(avvikelser)} avvikelser hittades:'))
            for avvikelse in avvikelser:
                self.stdout.write(f'  {avvikelse}')
        else:
            self.stdout.write(self.style.SUCCESS('Inga avvikelser hittades.'))

    def _rensa(self) -> None:
        Arkiv.objects.all().delete()
        for modell in EGENSKAPER:
            modell.objects.all().delete()
        Arkivbildare.objects.update(ansvarig=None)
        AnsvarigEnhet.objects.all().delete()
        Arkivbildare.objects.all().delete()

    def _importera(self, katalog: Path) -> None:
        rader = las_csv(katalog / 'arkivbildare.csv')
        # Ansvarig enhet sätts i ett andra steg, eftersom den själv är en arkivbildare.
        Arkivbildare.objects.bulk_create(
            Arkivbildare(
                aid=int(r['arkivbildarid']),
                orgnr=r['orgnr'] or None,
                valid_from=datum(r['valid_from']),
                valid_to=datum(r['valid_to']),
            )
            for r in rader
        )
        self.stdout.write(f'Arkivbildare: {len(rader)}')

        ansvariga = las_csv(katalog / 'ansvariga.csv')
        AnsvarigEnhet.objects.bulk_create(
            AnsvarigEnhet(arkivbildare_id=int(r['arkivbildarid']), grupp_id=int(r['grupp-id'])) for r in ansvariga
        )
        self.stdout.write(f'Ansvariga enheter: {len(ansvariga)}')

        Arkivbildare.objects.bulk_update(
            [Arkivbildare(aid=int(r['arkivbildarid']), ansvarig_id=int(r['ansvarigid'])) for r in rader if r['ansvarigid']],
            ['ansvarig'],
            batch_size=500,
        )

        for modell, (filnamn, kolumn) in EGENSKAPSFILER.items():
            egenskapsrader = las_csv(katalog / filnamn)
            modell.objects.bulk_create(
                modell(
                    arkivbildare_id=int(r['arkivbildarid']),
                    varde=r[kolumn],
                    valid_from=datum(r['valid_from']),
                    valid_to=datum(r['valid_to']),
                )
                for r in egenskapsrader
            )
            self.stdout.write(f'{modell._meta.verbose_name_plural.capitalize()}: {len(egenskapsrader)}')

        arkivrader = las_csv(katalog / 'arkiv.csv')
        Arkiv.objects.bulk_create(
            Arkiv(
                arkiv_id=r['arkiv_id'],
                arkivbildare_id=int(r['aid']),
                namn=r['namn'],
                valid_from=datum(r['valid_from']),
                valid_to=datum(r['valid_to']),
                klassificeringsstruktur=r['klass_strukt'],
                forteckningsplan=r['forteckn_strukt'],
            )
            for r in arkivrader
        )
        self.stdout.write(f'Arkiv: {len(arkivrader)}')

        self._jamfor_ansvariga(ansvariga)

    def _jamfor_ansvariga(self, ansvariga: list[dict[str, str]]) -> None:
        """Varna om namn, orgnr eller enhetsid i ansvariga.csv skiljer sig från arkivbildarens värden."""
        for r in ansvariga:
            ab = Arkivbildare.objects.get(aid=int(r['arkivbildarid']))
            skillnader = []
            if r['namn'] != (ab.namn or ''):
                skillnader.append(f'namn {r["namn"]!r} ≠ {ab.namn!r}')
            if (r['orgnr'] or None) != ab.orgnr:
                skillnader.append(f'orgnr {r["orgnr"]!r} ≠ {ab.orgnr!r}')
            if r['enhetsid'] and int(r['enhetsid']) != ab.enhetsid:
                skillnader.append(f'enhetsid {r["enhetsid"]} ≠ {ab.enhetsid}')
            if skillnader:
                self.stdout.write(
                    self.style.WARNING(f'ansvariga.csv, aid {ab.aid}: ' + '; '.join(skillnader))
                )
