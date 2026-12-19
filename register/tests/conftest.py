"""Gemensamma fixturer. All testdata är påhittad."""

import datetime

import pytest

from register.models import AnsvarigEnhet, Arkivbildare, Enhetsid, EnhetstypVarde, Namn

D = datetime.date


@pytest.fixture
def pastorat(db) -> Arkivbildare:
    """Ett påhittat pastorat som är sin egen ansvariga enhet."""
    ab = Arkivbildare.objects.create(aid=9001, orgnr='2520000001', valid_from=D(2014, 1, 1))
    AnsvarigEnhet.objects.create(arkivbildare=ab, grupp_id=1)
    ab.ansvarig_id = ab.aid
    ab.save()
    Namn.objects.create(arkivbildare=ab, varde='Testby pastorat', valid_from=D(2014, 1, 1))
    Enhetsid.objects.create(arkivbildare=ab, varde=501, valid_from=D(2014, 1, 1))
    EnhetstypVarde.objects.create(arkivbildare=ab, varde='SAM', valid_from=D(2014, 1, 1))
    return ab


@pytest.fixture
def forsamling(pastorat) -> Arkivbildare:
    """En påhittad församling som ingår i pastoratet."""
    ab = Arkivbildare.objects.create(
        aid=9002, orgnr='2520000002', ansvarig_id=pastorat.aid, valid_from=D(2000, 1, 1)
    )
    Namn.objects.create(arkivbildare=ab, varde='Testby församling', valid_from=D(2000, 1, 1))
    Enhetsid.objects.create(arkivbildare=ab, varde=502, valid_from=D(2000, 1, 1))
    EnhetstypVarde.objects.create(arkivbildare=ab, varde='FORE', valid_from=D(2000, 1, 1), valid_to=D(2013, 12, 31))
    EnhetstypVarde.objects.create(arkivbildare=ab, varde='FOR', valid_from=D(2014, 1, 1))
    return ab
