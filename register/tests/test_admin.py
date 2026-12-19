import datetime

import pytest
from django.contrib.admin.models import LogEntry
from django.forms import inlineformset_factory

from register.admin import EgenskapForm, EgenskapFormSet
from register.models import AnsvarigEnhet, Arkivbildare, Lkf, Namn

D = datetime.date


def formset_data(rader: list[dict], initiala: int = 0) -> dict[str, str]:
    """Bygg POST-data för ett Namn-formset med prefixet 'namn'."""
    data = {
        'namn-TOTAL_FORMS': str(len(rader)),
        'namn-INITIAL_FORMS': str(initiala),
        'namn-MIN_NUM_FORMS': '0',
        'namn-MAX_NUM_FORMS': '1000',
    }
    for i, rad in enumerate(rader):
        for nyckel, varde in rad.items():
            data[f'namn-{i}-{nyckel}'] = varde
    return data


def namn_formset(modell=Namn):
    return inlineformset_factory(
        Arkivbildare, modell, form=EgenskapForm, formset=EgenskapFormSet, fields=('varde', 'valid_from', 'valid_to'), extra=0
    )


@pytest.mark.django_db
class TestEgenskapFormSet:
    def test_avsluta_gammalt_och_lagg_till_nytt_i_samma_sparning(self, pastorat):
        gammalt = pastorat.namn_set.get()
        data = formset_data(
            [
                {'id': str(gammalt.pk), 'varde': 'Testby pastorat', 'valid_from': '2014-01-01', 'valid_to': '2026-12-31'},
                {'varde': 'Nya Testby pastorat', 'valid_from': '2027-01-01', 'valid_to': ''},
            ],
            initiala=1,
        )
        fs = namn_formset()(data, instance=pastorat, prefix='namn')
        assert fs.is_valid(), (fs.non_form_errors(), fs.errors)
        fs.save()
        assert pastorat.namn_set.count() == 2

    def test_overlappande_perioder_nekas(self, pastorat):
        gammalt = pastorat.namn_set.get()
        data = formset_data(
            [
                {'id': str(gammalt.pk), 'varde': 'Testby pastorat', 'valid_from': '2014-01-01', 'valid_to': '2027-06-30'},
                {'varde': 'Nya Testby pastorat', 'valid_from': '2027-01-01', 'valid_to': ''},
            ],
            initiala=1,
        )
        fs = namn_formset()(data, instance=pastorat, prefix='namn')
        assert not fs.is_valid()
        assert 'överlappar' in str(fs.non_form_errors())

    def test_tva_oppna_varden_nekas(self, pastorat):
        gammalt = pastorat.namn_set.get()
        data = formset_data(
            [
                {'id': str(gammalt.pk), 'varde': 'Testby pastorat', 'valid_from': '2014-01-01', 'valid_to': ''},
                {'varde': 'Nya Testby pastorat', 'valid_from': '2027-01-01', 'valid_to': ''},
            ],
            initiala=1,
        )
        fs = namn_formset()(data, instance=pastorat, prefix='namn')
        assert not fs.is_valid()
        assert 'slutdatum' in str(fs.non_form_errors())

    def test_raderade_rader_raknas_inte(self, pastorat):
        gammalt = pastorat.namn_set.get()
        data = formset_data(
            [
                {'id': str(gammalt.pk), 'varde': 'Testby pastorat', 'valid_from': '2014-01-01', 'valid_to': '',
                 'DELETE': 'on'},
                {'varde': 'Nya Testby pastorat', 'valid_from': '2014-01-01', 'valid_to': ''},
            ],
            initiala=1,
        )
        fs = namn_formset()(data, instance=pastorat, prefix='namn')
        assert fs.is_valid(), (fs.non_form_errors(), fs.errors)

    def test_tillat_overlapp_slapper_igenom_overlapp_men_inte_tva_oppna(self, pastorat, monkeypatch):
        monkeypatch.setattr(Lkf, 'tillat_overlapp', True)
        overlapp = formset_data(
            [
                {'varde': '010101', 'valid_from': '2014-01-01', 'valid_to': '2020-12-31'},
                {'varde': '010102', 'valid_from': '2014-01-01', 'valid_to': ''},
            ]
        )
        assert namn_formset(Lkf)(overlapp, instance=pastorat, prefix='namn').is_valid()

        tva_oppna = formset_data(
            [
                {'varde': '010101', 'valid_from': '2014-01-01', 'valid_to': ''},
                {'varde': '010102', 'valid_from': '2014-01-01', 'valid_to': ''},
            ]
        )
        assert not namn_formset(Lkf)(tva_oppna, instance=pastorat, prefix='namn').is_valid()


@pytest.mark.django_db
class TestArkivbildareAdmin:
    @pytest.mark.parametrize(
        'url',
        [
            '/admin/register/arkivbildare/',
            '/admin/register/arkivbildare/?q=Testby',
            '/admin/register/arkivbildare/?q=502',
            '/admin/register/arkivbildare/?enhetstyp=FOR&verksam=ja',
            '/admin/register/arkivbildare/?enhetstyp=ingen&har_ansvarig=nej',
            '/admin/register/arkivbildare/9002/change/',
            '/admin/register/arkivbildare/add/',
            '/admin/register/ansvarigenhet/',
            '/admin/register/ansvarigenhet/9001/change/',
            '/admin/register/arkiv/',
        ],
    )
    def test_sidor_laddas(self, admin_client, forsamling, url):
        assert admin_client.get(url).status_code == 200

    def test_byt_ansvarig_for_markerade(self, admin_client, forsamling, pastorat):
        nytt = Arkivbildare.objects.create(aid=9100, orgnr='2520000100', valid_from=D(2027, 1, 1))
        AnsvarigEnhet.objects.create(arkivbildare=nytt, grupp_id=2)
        url = '/admin/register/arkivbildare/'

        # Första steget visar bekräftelsesidan.
        svar = admin_client.post(url, {'action': 'byt_ansvarig', '_selected_action': ['9002']})
        assert svar.status_code == 200
        assert 'Byt ansvarig enhet' in svar.content.decode()

        svar = admin_client.post(
            url, {'action': 'byt_ansvarig', '_selected_action': ['9002'], 'verkstall': '1', 'ansvarig': '9100'}
        )
        assert svar.status_code == 302
        forsamling.refresh_from_db()
        pastorat.refresh_from_db()
        assert forsamling.ansvarig_id == 9100
        assert pastorat.ansvarig_id == 9001  # inte markerad, oförändrad
        assert LogEntry.objects.filter(object_id='9002').exists()


def postdata_fran_andringssida(svar) -> dict[str, str]:
    """Bygg POST-data som motsvarar ett oförändrat formulär på ändringssidan."""

    def text(varde) -> str:
        if varde is None:
            return ''
        if hasattr(varde, 'pk'):
            return str(varde.pk)
        if isinstance(varde, datetime.date):
            return varde.isoformat()
        return str(varde)

    adminform = svar.context['adminform'].form
    data = {namn: text(adminform[namn].value()) for namn in adminform.fields}
    for inline in svar.context['inline_admin_formsets']:
        fs = inline.formset
        for namn in fs.management_form.fields:
            data[f'{fs.prefix}-{namn}'] = text(fs.management_form[namn].value())
        for form in fs.forms:
            for namn in form.fields:
                if namn != 'DELETE':
                    data[form.add_prefix(namn)] = text(form[namn].value())
    return data


@pytest.mark.django_db
def test_andringsvy_avsluta_namn_och_lagg_till_nytt(admin_client, forsamling):
    url = f'/admin/register/arkivbildare/{forsamling.aid}/change/'
    data = postdata_fran_andringssida(admin_client.get(url))
    data['namn_set-0-valid_to'] = '2026-12-31'
    data['namn_set-TOTAL_FORMS'] = '2'
    data.update({'namn_set-1-varde': 'Nya Testby församling', 'namn_set-1-valid_from': '2027-01-01',
                 'namn_set-1-valid_to': '', 'namn_set-1-arkivbildare': str(forsamling.aid)})

    svar = admin_client.post(url, data)

    assert svar.status_code == 302, svar.context['errors'] if svar.context else svar
    assert list(forsamling.namn_set.order_by('valid_from').values_list('varde', 'valid_to')) == [
        ('Testby församling', D(2026, 12, 31)),
        ('Nya Testby församling', None),
    ]
