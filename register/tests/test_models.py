import datetime

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from register.models import (
    AnsvarigEnhet,
    Arkivbildare,
    Namn,
    hitta_overlapp,
    perioder_overlappar,
)

D = datetime.date


class TestPerioder:
    def test_angransande_perioder_overlappar_inte(self):
        assert not perioder_overlappar((D(2020, 1, 1), D(2026, 12, 31)), (D(2027, 1, 1), None))

    def test_samma_dag_overlappar(self):
        assert perioder_overlappar((D(2020, 1, 1), D(2026, 12, 31)), (D(2026, 12, 31), None))

    def test_tva_oppna_perioder_overlappar(self):
        assert perioder_overlappar((D(2000, 1, 1), None), (D(2020, 1, 1), None))

    def test_period_inuti_annan(self):
        assert perioder_overlappar((D(2000, 1, 1), D(2013, 12, 31)), (D(2002, 1, 1), D(2005, 12, 31)))

    def test_hitta_overlapp_returnerar_indexpar(self):
        perioder = [(D(2000, 1, 1), D(2009, 12, 31)), (D(2010, 1, 1), None), (D(2005, 1, 1), D(2005, 12, 31))]
        assert hitta_overlapp(perioder) == [(0, 2)]


@pytest.mark.django_db
class TestDatabasregler:
    def test_tva_oppna_varden_nekas(self, pastorat):
        with pytest.raises(IntegrityError), transaction.atomic():
            Namn.objects.create(arkivbildare=pastorat, varde='Annat namn', valid_from=D(2020, 1, 1))

    def test_slutdatum_fore_startdatum_nekas(self, pastorat):
        with pytest.raises(IntegrityError), transaction.atomic():
            Namn.objects.create(
                arkivbildare=pastorat, varde='X', valid_from=D(2010, 1, 1), valid_to=D(2009, 1, 1)
            )

    def test_tomt_orgnr_lagras_som_null(self, db):
        a = Arkivbildare.objects.create(aid=1, orgnr='', valid_from=D(2000, 1, 1))
        b = Arkivbildare.objects.create(aid=2, orgnr='', valid_from=D(2000, 1, 1))
        assert a.orgnr is None and b.orgnr is None

    def test_ansvarig_enhet_som_anvands_kan_inte_tas_bort(self, forsamling, pastorat):
        with pytest.raises(ProtectedError):
            pastorat.ansvarig_enhet.delete()


@pytest.mark.django_db
class TestAktuellaVarden:
    def test_framtida_namn_galler_forst_fran_startdatum(self, pastorat):
        namn = pastorat.namn_set.get()
        namn.valid_to = D(2026, 12, 31)
        namn.save()
        Namn.objects.create(arkivbildare=pastorat, varde='Nya Testby pastorat', valid_from=D(2027, 1, 1))

        assert pastorat.giltigt_varde(Namn, D(2026, 12, 31)) == 'Testby pastorat'
        assert pastorat.giltigt_varde(Namn, D(2027, 1, 1)) == 'Nya Testby pastorat'

    def test_annotering_ger_samma_varden_som_egenskaperna(self, forsamling):
        ab = Arkivbildare.objects.med_aktuella_varden(D(2010, 6, 1)).get(aid=forsamling.aid)
        assert (ab.aktuellt_namn, ab.aktuellt_enhetsid, ab.aktuell_enhetstyp) == ('Testby församling', 502, 'FORE')
        ab = Arkivbildare.objects.med_aktuella_varden(D(2020, 6, 1)).get(aid=forsamling.aid)
        assert ab.aktuell_enhetstyp == 'FOR'

    def test_verksamma(self, forsamling):
        forsamling.valid_to = D(2019, 12, 31)
        forsamling.save()
        assert list(Arkivbildare.objects.verksamma(D(2019, 12, 31))) == [Arkivbildare.objects.get(aid=9001), forsamling]
        assert forsamling not in Arkivbildare.objects.verksamma(D(2020, 1, 1))

    def test_ansvarig_enhet_hamtar_uppgifter_fran_arkivbildaren(self, pastorat):
        enhet = AnsvarigEnhet.objects.get(pk=pastorat.aid)
        assert (enhet.aid, enhet.namn, enhet.orgnr, enhet.enhetsid) == (9001, 'Testby pastorat', '2520000001', 501)
        annoterad = AnsvarigEnhet.objects.med_aktuella_varden().get(pk=pastorat.aid)
        assert str(annoterad) == '9001 Testby pastorat'
