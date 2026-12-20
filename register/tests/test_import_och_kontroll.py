import datetime
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

from register import kontroll
from register.models import Arkiv, Arkivbildare, Enhetsid, Lkf, Namn

D = datetime.date

# Påhittad startdata i samma format som start-data/ (pipe-separerat).
FILER = {
    'arkivbildare.csv': [
        '"arkivbildarid"|"ansvarigid"|"orgnr"|"valid_from"|"valid_to"',
        '1|1|"2520000001"|"2000-01-01"|',
        '2|1|"2520000002"|"2000-01-01"|',
        '3|1||"2000-01-01"|',
    ],
    'ansvariga.csv': [
        '"arkivbildarid"|"grupp-id"|"namn"|"enhetsid"|"orgnr"',
        '1|10|"Testby pastorat"|101|"2520000001"',
    ],
    'names.csv': [
        '"ID"|"arkivbildarid"|"name"|"valid_from"|"valid_to"',
        '1|1|"Testby pastorat"|"2000-01-01"|',
        '2|2|"Testby gamla församling"|"2000-01-01"|"2009-12-31"',
        '3|2|"Testby församling"|"2010-01-01"|',
        '4|3|"Testby stiftelse"|"2000-01-01"|',
    ],
    'enhetsids.csv': ['"ID"|"arkivbildarid"|"enhetsid"|"valid_from"|"valid_to"', '1|1|101|"2000-01-01"|',
                      '2|2|102|"2000-01-01"|'],
    'enhetstyper.csv': ['"ID"|"arkivbildarid"|"enhetstyp"|"valid_from"|"valid_to"', '1|1|"SAM"|"2000-01-01"|',
                        '2|2|"FOR"|"2000-01-01"|'],
    'lkfs.csv': ['"ID"|"arkivbildarid"|"lkf"|"valid_from"|"valid_to"', '1|2|"010101"|"2000-01-01"|'],
    'samfs.csv': ['"ID"|"arkivbildarid"|"samf"|"valid_from"|"valid_to"', '1|2|"010100"|"2000-01-01"|'],
    'skps.csv': ['"ID"|"arkivbildarid"|"skp"|"valid_from"|"valid_to"', '1|2|"01"|"2000-01-01"|'],
    'arkiv.csv': [
        '"arkiv_id"|"aid"|"namn"|"valid_from"|"valid_to"|"klass_strukt"|"forteckn_strukt"',
        '"SE/SVK/000002/001"|2|"Församlingsarkiv"|2000-01-01|2023-12-31||"Förteckningsplan A"',
        '"SE/SVK/000002/002"|2|"Församlingsarkiv"|2024-01-01||"KlaSL2016_1.0"|"Förteckningsplan B"',
    ],
}


@pytest.fixture
def startdata(tmp_path: Path) -> Path:
    for namn, rader in FILER.items():
        (tmp_path / namn).write_text('\n'.join(rader) + '\n', encoding='utf-8')
    return tmp_path


def importera(katalog: Path, *args: str) -> str:
    ut = StringIO()
    call_command('importera_startdata', str(katalog), *args, stdout=ut)
    return ut.getvalue()


@pytest.mark.django_db
class TestImport:
    def test_import(self, startdata):
        importera(startdata)
        assert Arkivbildare.objects.count() == 3
        ab2 = Arkivbildare.objects.get(aid=2)
        assert ab2.ansvarig_id == 1
        assert ab2.namn == 'Testby församling'
        assert ab2.namn_set.count() == 2
        assert Arkivbildare.objects.get(aid=3).orgnr is None
        assert Arkiv.objects.get(arkiv_id='SE/SVK/000002/001').valid_to == D(2023, 12, 31)
        assert Arkiv.objects.get(arkiv_id='SE/SVK/000002/002').klassificeringsstruktur == 'KlaSL2016_1.0'

    def test_import_avbryts_om_registret_inte_ar_tomt(self, startdata):
        importera(startdata)
        with pytest.raises(CommandError):
            importera(startdata)

    def test_rensa_ersatter_data(self, startdata):
        importera(startdata)
        importera(startdata, '--rensa')
        assert Arkivbildare.objects.count() == 3
        assert Namn.objects.count() == 4

    def test_varnar_om_ansvariga_avviker_fran_arkivbildaren(self, startdata):
        (startdata / 'ansvariga.csv').write_text(
            '"arkivbildarid"|"grupp-id"|"namn"|"enhetsid"|"orgnr"\n1|10|"Fel namn"|101|"2520000001"\n',
            encoding='utf-8',
        )
        assert "namn 'Fel namn'" in importera(startdata)

    def test_saknad_fil_ger_fel_och_inget_sparas(self, startdata):
        (startdata / 'arkiv.csv').unlink()
        with pytest.raises(CommandError):
            importera(startdata)
        assert not Arkivbildare.objects.exists()


@pytest.mark.django_db
class TestKontroll:
    def test_rent_register_ger_inga_avvikelser(self, forsamling):
        assert kontroll.kontrollera_allt(D(2026, 1, 1)) == []

    def test_overlapp(self, forsamling):
        Lkf.objects.create(arkivbildare=forsamling, varde='010101', valid_from=D(2000, 1, 1), valid_to=D(2010, 12, 31))
        Lkf.objects.create(arkivbildare=forsamling, varde='010102', valid_from=D(2010, 1, 1))
        assert [a.kod for a in kontroll.kontrollera_overlapp()] == ['overlapp']

    def test_varde_utanfor_arkivbildarens_period(self, forsamling):
        forsamling.valid_to = D(2019, 12, 31)
        forsamling.save()
        avvikelser = kontroll.kontrollera_utanfor_period()
        # Namn, enhetsid och den öppna enhetstypen gäller längre än arkivbildaren.
        assert {a.kod for a in avvikelser} == {'utanfor_period'}
        assert len(avvikelser) == 3

    def test_saknar_ansvarig_och_upphord_ansvarig(self, forsamling, pastorat):
        Arkivbildare.objects.create(aid=9003, valid_from=D(2000, 1, 1))
        pastorat.valid_to = D(2020, 12, 31)
        pastorat.save()
        koder = {(a.kod, a.aid) for a in kontroll.kontrollera_ansvar(D(2021, 1, 1))}
        assert koder == {('saknar_ansvarig', 9003), ('ansvarig_upphord', 9002)}

    def test_dubbelt_enhetsid(self, forsamling):
        Enhetsid.objects.filter(arkivbildare=forsamling).update(varde=501)
        assert [a.kod for a in kontroll.kontrollera_dubbla_enhetsid(D(2020, 1, 1))] == ['dubbelt_enhetsid']

    def test_kommando(self, forsamling):
        ut = StringIO()
        call_command('kontrollera_register', '--datum', '2026-01-01', stdout=ut)
        assert '0 avvikelser' in ut.getvalue()


@pytest.mark.django_db
class TestArkivId:
    def test_kort_aid_och_fel_arkivbildare_flaggas(self, forsamling, pastorat):
        Arkiv.objects.create(arkiv_id='SE/SVK/9001/001', arkivbildare=pastorat, namn='X', valid_from=D(2014, 1, 1))
        Arkiv.objects.create(arkiv_id='SE/SVK/009001/002', arkivbildare=forsamling, namn='Y', valid_from=D(2014, 1, 1))
        Arkiv.objects.create(arkiv_id='SE/SVK/009002/001', arkivbildare=forsamling, namn='Z', valid_from=D(2014, 1, 1))
        Arkiv.objects.create(arkiv_id='SE/C020/000012/ark0161', arkivbildare=forsamling, namn='Ö',
                             valid_from=D(2014, 1, 1))
        assert {(a.kod, a.aid) for a in kontroll.kontrollera_arkiv_id()} == {
            ('arkiv_id_format', 9001), ('arkiv_id_aid', 9002)}
