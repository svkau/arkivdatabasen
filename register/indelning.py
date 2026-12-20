"""Klient för Svenska kyrkans indelningssystem (API:et "Enheter – Kyrklig organisation").

API:et är öppet och returnerar alla enheter för ett visst år. Här hämtas de
uppgifter som behövs för jämförelse och årliga ändringsförslag, och läses
in i den enklare strukturen :class:`Enhet`. Enheter utan organisationsnummer
(t.ex. kontrakt) tas inte med, eftersom arkivbildare alltid identifieras
via organisationsnummer.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from django.conf import settings

STANDARD_URL = 'https://api.svenskakyrkan.se/enheter/kyrklig-organisation/v1'
TIMEOUT_SEKUNDER = 120


class IndelningsFel(Exception):
    """Fel vid hämtning eller tolkning av data från indelningssystemet."""


@dataclass(frozen=True)
class Enhet:
    """En enhet i indelningssystemet ett visst år."""

    ar: int
    orgnr: str
    enhetsid: int
    enhetstyp: str
    namn: str
    ekonomisk: bool
    lkf: str | None = None
    samf: str | None = None
    skp: str | None = None
    #: Organisationsnummer för ekonomisk förälder (tomt om enheten själv är ekonomisk).
    ekonomisk_foralder: str | None = None
    #: Organisationsnummer för enheter som denna enhet går till året efter (``translations.to``).
    standard_till: tuple[str, ...] = field(default_factory=tuple)
    ekonomisk_till: tuple[str, ...] = field(default_factory=tuple)
    #: Organisationsnummer för enheten som denna enhet anses leva vidare i (``survival``).
    overlever_till: str | None = None

    @property
    def ekonomisk_enhet(self) -> str | None:
        """Organisationsnumret för den enhet som har det ekonomiska ansvaret, dvs. arkivansvaret."""
        return self.orgnr if self.ekonomisk else self.ekonomisk_foralder

    @property
    def varden(self) -> dict[str, str | int | None]:
        """Enhetens tidsbundna värden med samma namn som i API:et för registret."""
        return {
            'namn': self.namn,
            'enhetsid': self.enhetsid,
            'enhetstyp': self.enhetstyp,
            'lkf': self.lkf,
            'samf': self.samf,
            'skp': self.skp,
        }


def _orgnr_lista(poster: list[dict] | None) -> tuple[str, ...]:
    return tuple(
        p['attributes']['orgnummer'] for p in poster or [] if p.get('attributes', {}).get('orgnummer')
    )


def tolka_enhet(ar: int, data: dict) -> Enhet | None:
    """Tolka en enhet från API:ets svar. Enheter utan organisationsnummer ger None."""
    attribut = data.get('attributes', {})
    orgnr = attribut.get('orgnummer')
    if not orgnr:
        return None
    foraldrar = _orgnr_lista(data.get('parents', {}).get('ek'))
    till = data.get('translations', {}).get('to', {}) or {}
    overlever = _orgnr_lista([till['survival']]) if till.get('survival') else ()
    return Enhet(
        ar=ar,
        orgnr=orgnr,
        enhetsid=int(data['enhetsId']),
        enhetstyp=data['enhetsTyp'],
        namn=data['enhetsNamn'],
        ekonomisk=bool(data.get('isEkonomiskEnhet')),
        lkf=attribut.get('lkF1'),
        samf=attribut.get('samf'),
        skp=attribut.get('skP1'),
        ekonomisk_foralder=foraldrar[0] if foraldrar else None,
        standard_till=_orgnr_lista(till.get('standard')),
        ekonomisk_till=_orgnr_lista(till.get('economical')),
        overlever_till=overlever[0] if overlever else None,
    )


def hamta_json(url: str) -> dict:
    """Hämta och tolka JSON från ``url``."""
    begaran = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'arkivdatabasen'})
    try:
        with urllib.request.urlopen(begaran, timeout=TIMEOUT_SEKUNDER) as svar:
            return json.load(svar)
    except (OSError, ValueError) as fel:
        raise IndelningsFel(f'Kunde inte hämta {url}: {fel}') from fel


def hamta_ar(ar: int, med_overgangar: bool = False) -> dict[str, Enhet]:
    """Hämta alla enheter med organisationsnummer för ``ar``, nycklade på organisationsnummer.

    Med ``med_overgangar`` hämtas även vart enheterna går året efter.
    """
    falt = ['basic', 'attributes_*', 'parents_ek']
    if med_overgangar:
        falt.append('translations_to_*')
    bas = getattr(settings, 'INDELNING_API_URL', STANDARD_URL)
    url = f'{bas}/by-year/{ar}?' + urllib.parse.urlencode({'fields': ','.join(falt)})
    data = hamta_json(url)
    try:
        poster = data['result'][str(ar)]['enheter']
    except (KeyError, TypeError) as fel:
        raise IndelningsFel(f'Oväntat svar från indelningssystemet för {ar}.') from fel
    enheter = (tolka_enhet(ar, p) for p in poster)
    return {e.orgnr: e for e in enheter if e is not None}
