"""Tester för jämförelse och årliga ändringsförslag. All data är påhittad.

Scenario inför år 2031 (indelningssystemet 2030 → 2031):

* Pastoratet P (aid 9010) med församlingarna A (aid 200010) och B (aid 200020)
  läggs samman till en ny församling N med egen ekonomi. P upphör och det
  ekonomiska ansvaret går till N. Den sedan tidigare upphörda församlingen C
  (aid 200005) har P som ansvarig.
* Församlingen E (aid 200100, FORE) blir FOR i det nya pastoratet Q.
* Församlingen D (aid 200200, FOR i pastoratet R) byter namn.
"""

import datetime
from io import StringIO

import pytest
from django.core.management import call_command

from register import arsandringar
from register.arsandringar import Forslagsgenerator, GenomforandeFel, genomfor, jamfor, sortera_for_genomforande
from register.indelning import Enhet, IndelningsFel, hamta_ar, tolka_enhet
from register.kontroll import kontrollera_allt
from register.models import (
    Andringsforslag,
    AnsvarigEnhet,
    Arkiv,
    Arkivbildare,
    Enhetsid,
    EnhetstypVarde,
    Namn,
)

D = datetime.date
Typ = Andringsforslag.Typ
START = D(2014, 1, 1)

ORG = {
    'P': '2529000010', 'A': '2529000020', 'B': '2529000030', 'C': '2529000040', 'E': '2529000050',
    'R': '2529000060', 'D': '2529000070', 'N': '2529000080', 'Q': '2529000090',
}


def enhet(nyckel: str, ar: int, enhetsid: int, typ: str, namn: str, ekonomisk: bool, **ovrigt) -> Enhet:
    return Enhet(ar=ar, orgnr=ORG[nyckel], enhetsid=enhetsid, enhetstyp=typ, namn=namn, ekonomisk=ekonomisk, **ovrigt)


def skapa_ab(aid, nyckel, namn, enhetsid, typ, ansvarig=None, fran=START, till=None, ekonomisk=False):
    ab = Arkivbildare.objects.create(aid=aid, orgnr=ORG[nyckel], valid_from=fran, valid_to=till)
    Namn.objects.create(arkivbildare=ab, varde=namn, valid_from=fran, valid_to=till)
    Enhetsid.objects.create(arkivbildare=ab, varde=enhetsid, valid_from=fran, valid_to=till)
    EnhetstypVarde.objects.create(arkivbildare=ab, varde=typ, valid_from=fran, valid_to=till)
    Arkiv.objects.create(arkiv_id=arkivbildare_arkiv(aid, 1), arkivbildare=ab, namn=f'Arkiv för {namn}',
                         valid_from=fran, valid_to=till)
    if ekonomisk:
        AnsvarigEnhet.objects.create(arkivbildare=ab, grupp_id=aid)
        for nr, plan in ((3, arsandringar.BV_PLAN), (4, arsandringar.KAE_PLAN)):
            Arkiv.objects.create(arkiv_id=arkivbildare_arkiv(aid, nr), arkivbildare=ab, namn=f'Arkiv {nr}',
                                 valid_from=fran, valid_to=till, forteckningsplan=plan)
    ab.ansvarig_id = ansvarig if ansvarig is not None else (aid if ekonomisk else None)
    ab.save()
    return ab


def arkivbildare_arkiv(aid, nr):
    return arsandringar.arkiv_id(aid, nr)


@pytest.fixture
def register(db):
    skapa_ab(9010, 'P', 'Testby pastorat', 10, 'SAM', ekonomisk=True)
    skapa_ab(9020, 'R', 'Ränneby pastorat', 20, 'SAM', ekonomisk=True)
    skapa_ab(200005, 'C', 'Gamla Cby församling', 5, 'FOR', ansvarig=9010, fran=D(2000, 1, 1), till=D(2013, 12, 31))
    skapa_ab(200010, 'A', 'Aby församling', 11, 'FOR', ansvarig=9010)
    skapa_ab(200020, 'B', 'Bby församling', 12, 'FOR', ansvarig=9010)
    skapa_ab(200100, 'E', 'Eby församling', 30, 'FORE', ekonomisk=True)
    skapa_ab(200200, 'D', 'Dby församling', 21, 'FOR', ansvarig=9020)


@pytest.fixture
def ar_2030():
    """Indelningssystemet 2030, med övergångar till 2031."""
    enheter = [
        enhet('P', 2030, 10, 'SAM', 'Testby pastorat', True, standard_till=(ORG['N'],), ekonomisk_till=(ORG['N'],)),
        enhet('A', 2030, 11, 'FOR', 'Aby församling', False, ekonomisk_foralder=ORG['P'], standard_till=(ORG['N'],)),
        enhet('B', 2030, 12, 'FOR', 'Bby församling', False, ekonomisk_foralder=ORG['P'], standard_till=(ORG['N'],)),
        enhet('E', 2030, 30, 'FORE', 'Eby församling', True, standard_till=(ORG['E'],), ekonomisk_till=(ORG['Q'],)),
        enhet('R', 2030, 20, 'SAM', 'Ränneby pastorat', True),
        enhet('D', 2030, 21, 'FOR', 'Dby församling', False, ekonomisk_foralder=ORG['R']),
    ]
    return {e.orgnr: e for e in enheter}


@pytest.fixture
def ar_2031():
    """Indelningssystemet 2031."""
    enheter = [
        enhet('N', 2031, 40, 'FORE', 'Testby församling', True, lkf='010101', samf='010101', skp='010101'),
        enhet('Q', 2031, 50, 'SAM', 'Quarnby pastorat', True, samf='020202'),
        enhet('E', 2031, 51, 'FOR', 'Eby församling', False, ekonomisk_foralder=ORG['Q']),
        enhet('R', 2031, 20, 'SAM', 'Ränneby pastorat', True),
        enhet('D', 2031, 21, 'FOR', 'Nya Dby församling', False, ekonomisk_foralder=ORG['R']),
    ]
    return {e.orgnr: e for e in enheter}


def forslag_for(ar_2030, ar_2031) -> list[Andringsforslag]:
    forslag = Forslagsgenerator(2031, ar_2030, ar_2031).skapa()
    arsandringar.spara_forslag(2031, forslag)
    return list(Andringsforslag.objects.filter(ar=2031))


def av_typ(forslag, typ):
    return [f for f in forslag if f.typ == typ]


class TestTolkning:
    def test_tolka_enhet(self):
        data = {
            'enhetsId': '23911', 'enhetsTyp': 'FOR', 'enhetsNamn': 'Testby församling', 'isEkonomiskEnhet': False,
            'attributes': {'orgnummer': '2529000001', 'lkF1': '010101', 'samf': '010100', 'skP1': '010100'},
            'parents': {'ek': [{'enhetsId': '1', 'attributes': {'orgnummer': '2529000002'}}]},
            'translations': {'to': {
                'survival': {'attributes': {'orgnummer': '2529000003'}},
                'standard': [{'attributes': {'orgnummer': '2529000004'}}],
                'economical': [],
            }},
        }
        e = tolka_enhet(2030, data)
        assert (e.enhetsid, e.lkf, e.samf, e.skp) == (23911, '010101', '010100', '010100')
        assert e.ekonomisk_enhet == '2529000002'
        assert (e.overlever_till, e.standard_till, e.ekonomisk_till) == ('2529000003', ('2529000004',), ())

    def test_enhet_utan_orgnr_hoppas_over(self):
        assert tolka_enhet(2030, {'enhetsId': '1', 'enhetsTyp': 'KON', 'enhetsNamn': 'Kontrakt',
                                  'attributes': {}}) is None

    def test_hamta_ar(self, monkeypatch):
        svar = {'result': {'2030': {'enheter': [
            {'enhetsId': '1', 'enhetsTyp': 'STI', 'enhetsNamn': 'Teststift', 'isEkonomiskEnhet': True,
             'attributes': {'orgnummer': '2529000001'}},
            {'enhetsId': '2', 'enhetsTyp': 'KON', 'enhetsNamn': 'Kontrakt', 'attributes': {}},
        ]}}}
        anropade = []
        monkeypatch.setattr('register.indelning.hamta_json', lambda url: anropade.append(url) or svar)
        enheter = hamta_ar(2030, med_overgangar=True)
        assert list(enheter) == ['2529000001']
        assert 'translations_to_' in anropade[0]

    def test_ovantat_svar_ger_fel(self, monkeypatch):
        monkeypatch.setattr('register.indelning.hamta_json', lambda url: {'result': {}})
        with pytest.raises(IndelningsFel):
            hamta_ar(2030)


@pytest.mark.django_db
class TestJamforelse:
    def test_registret_stammer_med_2030(self, register, ar_2030):
        assert jamfor(2030, ar_2030) == []

    def test_skillnader(self, register, ar_2030):
        ar_2030[ORG['D']] = enhet('D', 2030, 99, 'FOR', 'Dby församling', False, ekonomisk_foralder=ORG['R'])
        ar_2030[ORG['N']] = enhet('N', 2030, 40, 'FORE', 'Ny', True)
        del ar_2030[ORG['A']]
        skillnader = {(s.orgnr, s.falt, s.register, s.indelning) for s in jamfor(2030, ar_2030)}
        assert skillnader == {
            (ORG['D'], 'enhetsid', 21, 99),
            (ORG['N'], 'arkivbildare', None, 'Ny'),
            (ORG['A'], 'arkivbildare', 'Aby församling', None),
        }


@pytest.mark.django_db
class TestForslag:
    def test_nya_arkivbildare(self, register, ar_2030, ar_2031):
        nya = {f.orgnr: f for f in av_typ(forslag_for(ar_2030, ar_2031), Typ.NY)}
        assert set(nya) == {ORG['N'], ORG['Q']}
        n, q = nya[ORG['N']], nya[ORG['Q']]
        assert n.aid == 200022  # två steg efter största föregångare (200020)
        assert q.aid == 9030  # nästa lediga i pastoratsserien
        assert n.ny_ansvarig_orgnr == ORG['N']
        assert [a['nummer'] for a in n.detaljer['arkiv']] == [1, 3, 4]
        assert n.detaljer['varden']['lkf'] == '010101'

    def test_aid_nara_arkivbildare_med_samma_namn(self, register, ar_2030, ar_2031):
        Namn.objects.filter(arkivbildare_id=200005).update(varde='Testby församling')
        n = next(f for f in forslag_for(ar_2030, ar_2031) if f.orgnr == ORG['N'])
        assert n.aid == 200007

    def test_andringar(self, register, ar_2030, ar_2031):
        andringar = {f.aid: f for f in av_typ(forslag_for(ar_2030, ar_2031), Typ.ANDRING)}
        assert set(andringar) == {200100, 200200}
        assert andringar[200200].detaljer['varden'] == {'namn': ['Dby församling', 'Nya Dby församling']}
        e = andringar[200100]
        assert e.detaljer['varden']['enhetstyp'] == ['FORE', 'FOR']
        assert e.detaljer['stang_arkiv'] == ['SE/SVK/200100/003', 'SE/SVK/200100/004']

    def test_upphor(self, register, ar_2030, ar_2031):
        upphor = {f.aid: f for f in av_typ(forslag_for(ar_2030, ar_2031), Typ.UPPHOR)}
        assert set(upphor) == {9010, 200010, 200020}
        assert upphor[9010].detaljer['stang_arkiv'] == ['SE/SVK/009010/001', 'SE/SVK/009010/003', 'SE/SVK/009010/004']

    def test_arkivansvar(self, register, ar_2030, ar_2031):
        ansvar = {f.detaljer['fran']: f for f in av_typ(forslag_for(ar_2030, ar_2031), Typ.ANSVARIG)}
        assert set(ansvar) == {9010, 200100}
        assert ansvar[9010].ny_ansvarig_orgnr == ORG['N']
        # Även den sedan länge upphörda församlingen C följer med.
        assert ansvar[9010].detaljer['arkivbildare'] == [9010, 200005, 200010, 200020]
        assert ansvar[200100].ny_ansvarig_orgnr == ORG['Q']
        assert ansvar[200100].detaljer['arkivbildare'] == [200100]

    def test_ansvariga_enheter_tas_bort(self, register, ar_2030, ar_2031):
        assert {f.aid for f in av_typ(forslag_for(ar_2030, ar_2031), Typ.TA_BORT_ANSVARIG_ENHET)} == {9010, 200100}

    def test_oklart_arkivansvar_flaggas(self, register, ar_2030, ar_2031):
        # P delas upp på två ekonomiska enheter: ansvaret för C kan inte avgöras.
        ar_2030[ORG['P']] = enhet('P', 2030, 10, 'SAM', 'Testby pastorat', True, ekonomisk_till=(ORG['N'], ORG['Q']))
        ansvar = next(f for f in av_typ(forslag_for(ar_2030, ar_2031), Typ.ANSVARIG) if 200005 in f.detaljer['arkivbildare'])
        assert ansvar.ny_ansvarig_orgnr == ''
        assert 'kunde inte avgöras' in ansvar.anmarkning
        assert ORG['N'] in ansvar.anmarkning and ORG['Q'] in ansvar.anmarkning

    def test_nya_forslag_ersatter_obehandlade(self, register, ar_2030, ar_2031):
        forsta = forslag_for(ar_2030, ar_2031)
        forsta[0].status = Andringsforslag.Status.AVVISAD
        forsta[0].save()
        andra = forslag_for(ar_2030, ar_2031)
        assert Andringsforslag.objects.filter(status=Andringsforslag.Status.AVVISAD).count() == 1
        assert len(andra) == len(forsta) + 1


@pytest.mark.django_db
class TestGenomforande:
    def test_alla_forslag_ger_register_som_stammer_med_2031(self, register, ar_2030, ar_2031):
        for f in sortera_for_genomforande(forslag_for(ar_2030, ar_2031)):
            genomfor(f)

        assert jamfor(2031, ar_2031) == []
        assert kontrollera_allt(D(2031, 1, 1)) == []

        n = Arkivbildare.objects.get(aid=200022)
        assert n.ansvarig_id == 200022 and n.ansvarig_enhet.grupp_id is None
        assert list(n.arkiv.values_list('arkiv_id', flat=True)) == [
            'SE/SVK/200022/001', 'SE/SVK/200022/003', 'SE/SVK/200022/004']
        assert Arkivbildare.objects.get(aid=200005).ansvarig_id == 200022
        assert Arkivbildare.objects.get(aid=9010).valid_to == D(2030, 12, 31)
        assert not AnsvarigEnhet.objects.filter(pk__in=[9010, 200100]).exists()

        e = Arkivbildare.objects.get(aid=200100)
        assert e.ansvarig_id == 9030
        assert e.giltigt_varde(EnhetstypVarde, D(2031, 1, 1)) == 'FOR'
        assert set(e.arkiv.filter(valid_to=D(2030, 12, 31)).values_list('arkiv_id', flat=True)) == {
            'SE/SVK/200100/003', 'SE/SVK/200100/004'}
        assert e.arkiv.get(arkiv_id='SE/SVK/200100/001').valid_to is None
        assert Andringsforslag.objects.exclude(status=Andringsforslag.Status.GENOMFORD).count() == 0

    def test_ny_utan_aid_genomfors_inte(self, register, ar_2030, ar_2031):
        f = next(f for f in forslag_for(ar_2030, ar_2031) if f.orgnr == ORG['N'])
        f.aid = None
        with pytest.raises(GenomforandeFel, match='aid'):
            genomfor(f)
        assert not Arkivbildare.objects.filter(orgnr=ORG['N']).exists()

    def test_ansvarig_enhet_som_anvands_tas_inte_bort(self, register, ar_2030, ar_2031):
        f = next(f for f in forslag_for(ar_2030, ar_2031) if f.typ == Typ.TA_BORT_ANSVARIG_ENHET and f.aid == 9010)
        with pytest.raises(GenomforandeFel, match='ansvarar fortfarande'):
            genomfor(f)
        f.refresh_from_db()
        assert f.status == Andringsforslag.Status.FORESLAGEN

    def test_ansvar_till_enhet_som_inte_finns(self, register, ar_2030, ar_2031):
        f = next(f for f in forslag_for(ar_2030, ar_2031) if f.typ == Typ.ANSVARIG and f.detaljer['fran'] == 9010)
        with pytest.raises(GenomforandeFel, match='ingen ansvarig enhet'):
            genomfor(f)
        assert Arkivbildare.objects.get(aid=200010).ansvarig_id == 9010

    def test_behandlat_forslag_genomfors_inte_igen(self, register, ar_2030, ar_2031):
        f = next(f for f in forslag_for(ar_2030, ar_2031) if f.typ == Typ.ANDRING and f.aid == 200200)
        genomfor(f)
        with pytest.raises(GenomforandeFel):
            genomfor(f)

    def test_ny_ekonomisk_enhet_far_nya_bv_och_kae_arkiv_med_lediga_nummer(self, register):
        # D blir FORE: BV- och KAE-arkiv ska få nummer som inte redan används.
        Arkiv.objects.create(arkiv_id='SE/SVK/200200/003', arkivbildare_id=200200, namn='Gammalt',
                             valid_from=D(2000, 1, 1), valid_to=D(2005, 12, 31))
        fore = {ORG['D']: enhet('D', 2030, 21, 'FOR', 'Dby församling', False, ekonomisk_foralder=ORG['R'])}
        efter = {ORG['D']: enhet('D', 2031, 21, 'FORE', 'Dby församling', True)}
        f = next(f for f in Forslagsgenerator(2031, fore, efter).skapa() if f.typ == Typ.ANDRING)
        f.save()
        genomfor(f)
        d = Arkivbildare.objects.get(aid=200200)
        assert hasattr(d, 'ansvarig_enhet')
        assert set(d.arkiv.filter(valid_from=D(2031, 1, 1)).values_list('arkiv_id', flat=True)) == {
            'SE/SVK/200200/004', 'SE/SVK/200200/005'}


@pytest.mark.django_db
class TestKommandon:
    def test_foresla_och_jamfor(self, register, ar_2030, ar_2031, monkeypatch):
        data = {2030: ar_2030, 2031: ar_2031}
        hamta = lambda ar, med_overgangar=False: data[ar]  # noqa: E731
        monkeypatch.setattr('register.management.commands.foresla_arsandringar.hamta_ar', hamta)
        monkeypatch.setattr('register.management.commands.jamfor_med_indelning.hamta_ar', hamta)

        ut = StringIO()
        call_command('foresla_arsandringar', '--ar', '2031', stdout=ut)
        assert '11 förslag för 2031 sparade' in ut.getvalue()

        ut = StringIO()
        call_command('jamfor_med_indelning', '--ar', '2030', stdout=ut)
        assert '0 skillnader' in ut.getvalue()


@pytest.mark.django_db
class TestAdmin:
    def test_genomfor_via_admin_i_ratt_ordning(self, admin_client, register, ar_2030, ar_2031):
        forslag = forslag_for(ar_2030, ar_2031)
        # Markera i omvänd ordning för att visa att ordningen inte beror på urvalet.
        svar = admin_client.post('/admin/register/andringsforslag/', {
            'action': 'genomfor_markerade', '_selected_action': [str(f.pk) for f in reversed(forslag)],
        })
        assert svar.status_code == 302
        assert Andringsforslag.objects.filter(status=Andringsforslag.Status.GENOMFORD).count() == len(forslag)

    def test_genomforandet_stannar_vid_fel(self, admin_client, register, ar_2030, ar_2031):
        forslag = forslag_for(ar_2030, ar_2031)
        Andringsforslag.objects.filter(orgnr=ORG['N']).update(aid=None)
        admin_client.post('/admin/register/andringsforslag/', {
            'action': 'genomfor_markerade', '_selected_action': [str(f.pk) for f in forslag],
        })
        # Q (ekonomisk) skapas före N; N saknar aid och stoppar resten.
        assert Arkivbildare.objects.filter(aid=9030).exists()
        assert Andringsforslag.objects.filter(status=Andringsforslag.Status.GENOMFORD).count() == 1

    def test_avvisa(self, admin_client, register, ar_2030, ar_2031):
        forslag = forslag_for(ar_2030, ar_2031)
        admin_client.post('/admin/register/andringsforslag/', {
            'action': 'avvisa_markerade', '_selected_action': [str(forslag[0].pk)],
        })
        forslag[0].refresh_from_db()
        assert forslag[0].status == Andringsforslag.Status.AVVISAD

    def test_sidor_laddas(self, admin_client, register, ar_2030, ar_2031):
        forslag = forslag_for(ar_2030, ar_2031)
        assert admin_client.get('/admin/register/andringsforslag/').status_code == 200
        assert admin_client.get(f'/admin/register/andringsforslag/{forslag[0].pk}/change/').status_code == 200

    def test_aid_kan_andras_pa_nytt_forslag(self, admin_client, register, ar_2030, ar_2031):
        n = next(f for f in forslag_for(ar_2030, ar_2031) if f.orgnr == ORG['N'])
        svar = admin_client.post(f'/admin/register/andringsforslag/{n.pk}/change/', {
            'aid': '200025', 'ny_ansvarig_orgnr': ORG['N'], 'anmarkning': '',
        })
        assert svar.status_code == 302
        n.refresh_from_db()
        assert n.aid == 200025
