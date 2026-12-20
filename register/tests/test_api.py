import datetime

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient
from rest_framework_api_key.models import APIKey

from register.models import Arkiv, Arkivbildare, Enhetsid, Namn

D = datetime.date


@pytest.fixture
def klient(db) -> APIClient:
    """Klient med giltig API-nyckel."""
    _, nyckel = APIKey.objects.create_key(name='test')
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f'Api-Key {nyckel}')
    return c


@pytest.fixture
def register(forsamling, pastorat):
    """Pastorat och församling från conftest, plus historik och en upphörd församling."""
    namn = forsamling.namn_set.get()
    namn.valid_to = D(2013, 12, 31)
    namn.save()
    Namn.objects.create(arkivbildare=forsamling, varde='Nya Testby församling', valid_from=D(2014, 1, 1))
    Arkiv.objects.create(arkiv_id='SE/SVK/009002/001', arkivbildare=forsamling, namn='Församlingsarkiv',
                         valid_from=D(2000, 1, 1))
    upphord = Arkivbildare.objects.create(
        aid=9003, orgnr='2520000003', ansvarig_id=pastorat.aid, valid_from=D(2000, 1, 1), valid_to=D(2013, 12, 31)
    )
    Namn.objects.create(arkivbildare=upphord, varde='Gamla församlingen', valid_from=D(2000, 1, 1),
                        valid_to=D(2013, 12, 31))
    Enhetsid.objects.create(arkivbildare=upphord, varde=503, valid_from=D(2000, 1, 1), valid_to=D(2013, 12, 31))
    return {'pastorat': pastorat, 'forsamling': forsamling, 'upphord': upphord}


def aider(svar) -> list[int]:
    assert svar.status_code == 200, svar.content
    return [r['aid'] for r in svar.json()['results']]


@pytest.mark.django_db
class TestBehorighet:
    def test_utan_nyckel_nekas(self, register):
        assert APIClient().get('/api/v1/arkivbildare/').status_code == 403

    def test_ogiltig_nyckel_nekas(self, register):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION='Api-Key ogiltig.nyckel')
        assert c.get('/api/v1/arkivbildare/').status_code == 403

    def test_aterkallad_nyckel_nekas(self, register):
        api_nyckel, nyckel = APIKey.objects.create_key(name='gammal')
        api_nyckel.revoked = True
        api_nyckel.save()
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f'Api-Key {nyckel}')
        assert c.get('/api/v1/arkivbildare/').status_code == 403

    def test_giltig_nyckel_slapps_igenom(self, klient, register):
        assert klient.get('/api/v1/arkivbildare/').status_code == 200

    def test_inloggad_administrator_slapps_igenom(self, admin_client, register):
        assert admin_client.get('/api/v1/arkivbildare/').status_code == 200

    def test_inloggad_vanlig_anvandare_nekas(self, client, register):
        client.force_login(User.objects.create_user('vanlig'))
        assert client.get('/api/v1/arkivbildare/').status_code == 403

    @pytest.mark.parametrize('metod', ['post', 'put', 'patch', 'delete'])
    def test_skrivande_anrop_nekas(self, klient, register, metod):
        url = '/api/v1/arkivbildare/' if metod == 'post' else '/api/v1/arkivbildare/9002/'
        assert getattr(klient, metod)(url, {}).status_code in (403, 405)
        assert Arkivbildare.objects.filter(aid=9002).exists()


@pytest.mark.django_db
class TestArkivbildare:
    def test_lista(self, klient, register):
        svar = klient.get('/api/v1/arkivbildare/')
        assert aider(svar) == [9001, 9002, 9003]
        forsamling = svar.json()['results'][1]
        assert forsamling['namn'] == 'Nya Testby församling'
        assert forsamling['enhetstyp'] == 'FOR'
        assert forsamling['ansvarig'] == 9001

    @pytest.mark.parametrize(
        ('parametrar', 'forvantat'),
        [
            ('aid=9002', [9002]),
            ('orgnr=2520000002', [9002]),
            ('orgnr=252000-0002', [9002]),
            ('enhetsid=502', [9002]),
            ('enhetsid=503', []),  # upphörd i dag
            ('enhetsid=503&datum=2010-01-01', [9003]),
            ('ansvarig=9001', [9001, 9002, 9003]),
            ('ansvarig=9001&verksam=true', [9001, 9002]),
            ('verksam=false', [9003]),
            ('enhetstyp=for', [9002]),
            ('enhetstyp=FORE&datum=2010-01-01', [9002]),
        ],
    )
    def test_filter(self, klient, register, parametrar, forvantat):
        assert aider(klient.get(f'/api/v1/arkivbildare/?{parametrar}')) == forvantat

    @pytest.mark.parametrize('parametrar', ['datum=2020-13-01', 'aid=abc', 'enhetsid=x', 'verksam=kanske'])
    def test_ogiltiga_parametrar_ger_400(self, klient, register, parametrar):
        assert klient.get(f'/api/v1/arkivbildare/?{parametrar}').status_code == 400

    def test_detalj(self, klient, register):
        data = klient.get('/api/v1/arkivbildare/9002/').json()
        assert data['namn'] == 'Nya Testby församling'
        assert data['ansvarig'] == {
            'aid': 9001, 'namn': 'Testby pastorat', 'orgnr': '2520000001', 'enhetsid': 501, 'grupp_id': 1,
        }
        assert data['ar_ansvarig_enhet'] is False
        assert [n['varde'] for n in data['historik']['namn']] == ['Testby församling', 'Nya Testby församling']
        assert [e['varde'] for e in data['historik']['enhetstyp']] == ['FORE', 'FOR']
        assert data['arkiv'][0]['arkiv_id'] == 'SE/SVK/009002/001'

    def test_detalj_vid_datum(self, klient, register):
        data = klient.get('/api/v1/arkivbildare/9002/?datum=2010-06-01').json()
        assert (data['namn'], data['enhetstyp']) == ('Testby församling', 'FORE')

    def test_pastorat_ar_ansvarig_enhet(self, klient, register):
        assert klient.get('/api/v1/arkivbildare/9001/').json()['ar_ansvarig_enhet'] is True

    @pytest.mark.parametrize('aid', ['1', 'abc'])
    def test_okand_arkivbildare_ger_404(self, klient, register, aid):
        assert klient.get(f'/api/v1/arkivbildare/{aid}/').status_code == 404

    def test_antal_fragor_beror_inte_pa_antal_rader(self, klient, register, django_assert_max_num_queries):
        for aid in range(9100, 9150):
            Arkivbildare.objects.create(aid=aid, valid_from=D(2000, 1, 1))
        with django_assert_max_num_queries(5):
            klient.get('/api/v1/arkivbildare/')


@pytest.mark.django_db
class TestAnsvariga:
    def test_lista(self, klient, register):
        resultat = klient.get('/api/v1/ansvariga/').json()['results']
        assert len(resultat) == 1
        enhet = resultat[0]
        assert {k: enhet[k] for k in ('aid', 'namn', 'orgnr', 'enhetsid', 'grupp_id')} == {
            'aid': 9001, 'namn': 'Testby pastorat', 'orgnr': '2520000001', 'enhetsid': 501, 'grupp_id': 1,
        }
        # Pastoratet och församlingen är verksamma, den upphörda räknas inte.
        assert enhet['antal_verksamma_arkivbildare'] == 2
        assert enhet['arkivbildare'].endswith('/api/v1/arkivbildare/?ansvarig=9001')

    @pytest.mark.parametrize(
        ('parametrar', 'forvantat'),
        [
            ('aid=9001', [9001]),
            ('aid=9002', []),
            ('orgnr=252000-0001', [9001]),
            ('grupp_id=1', [9001]),
            ('grupp_id=2', []),
            ('enhetsid=501', [9001]),
            ('enhetsid=502', []),
        ],
    )
    def test_filter(self, klient, register, parametrar, forvantat):
        assert aider(klient.get(f'/api/v1/ansvariga/?{parametrar}')) == forvantat

    def test_detalj(self, klient, register):
        assert klient.get('/api/v1/ansvariga/9001/').json()['grupp_id'] == 1
        assert klient.get('/api/v1/ansvariga/9002/').status_code == 404
