"""Kontroller av registrets interna konsistens.

Kontrollerna blockerar inget utan returnerar en lista med avvikelser som
kan rapporteras, t.ex. efter import eller inför den årliga uppdateringen.
"""

from __future__ import annotations

import datetime
import re
from collections import defaultdict
from dataclasses import dataclass

from .models import EGENSKAPER, Arkiv, Arkivbildare, Enhetsid, giltig_pa_q, hitta_overlapp


@dataclass(frozen=True)
class Avvikelse:
    """En avvikelse som hittats vid kontroll."""

    kod: str
    aid: int | None
    beskrivning: str

    def __str__(self) -> str:
        return f'[{self.kod}] aid {self.aid}: {self.beskrivning}'


def _period(fran: datetime.date, till: datetime.date | None) -> str:
    return f'{fran.isoformat()}–{till.isoformat() if till else ""}'


def kontrollera_overlapp() -> list[Avvikelse]:
    """Egenskapsvärden vars perioder överlappar för samma arkivbildare."""
    avvikelser = []
    for modell in EGENSKAPER:
        if modell.tillat_overlapp:
            continue
        per_aid = defaultdict(list)
        for post in modell.objects.order_by('arkivbildare_id', 'valid_from'):
            per_aid[post.arkivbildare_id].append(post)
        for aid, poster in per_aid.items():
            for i, j in hitta_overlapp((p.valid_from, p.valid_to) for p in poster):
                a, b = poster[i], poster[j]
                avvikelser.append(
                    Avvikelse(
                        'overlapp',
                        aid,
                        f'{modell._meta.verbose_name}: {a.varde} ({_period(a.valid_from, a.valid_to)}) '
                        f'överlappar {b.varde} ({_period(b.valid_from, b.valid_to)})',
                    )
                )
    return avvikelser


def kontrollera_utanfor_period() -> list[Avvikelse]:
    """Egenskapsvärden som gäller utanför arkivbildarens egen giltighetsperiod."""
    avvikelser = []
    perioder = dict(
        (aid, (fran, till)) for aid, fran, till in Arkivbildare.objects.values_list('aid', 'valid_from', 'valid_to')
    )
    for modell in EGENSKAPER:
        for post in modell.objects.all():
            ab_fran, ab_till = perioder[post.arkivbildare_id]
            borjar_fore = post.valid_from < ab_fran
            slutar_efter = ab_till is not None and (post.valid_to is None or post.valid_to > ab_till)
            if borjar_fore or slutar_efter:
                avvikelser.append(
                    Avvikelse(
                        'utanfor_period',
                        post.arkivbildare_id,
                        f'{modell._meta.verbose_name}: {post.varde} ({_period(post.valid_from, post.valid_to)}) '
                        f'ligger utanför arkivbildarens period ({_period(ab_fran, ab_till)})',
                    )
                )
    return avvikelser


def kontrollera_ansvar(datum: datetime.date | None = None) -> list[Avvikelse]:
    """Verksamma arkivbildare som saknar ansvarig enhet eller vars ansvariga enhet har upphört."""
    datum = datum or datetime.date.today()
    avvikelser = []
    for ab in Arkivbildare.objects.verksamma(datum).select_related('ansvarig__arkivbildare'):
        if ab.ansvarig is None:
            avvikelser.append(Avvikelse('saknar_ansvarig', ab.aid, 'verksam arkivbildare utan ansvarig enhet'))
        elif ab.ansvarig.arkivbildare.valid_to is not None and ab.ansvarig.arkivbildare.valid_to < datum:
            avvikelser.append(
                Avvikelse(
                    'ansvarig_upphord',
                    ab.aid,
                    f'ansvarig enhet {ab.ansvarig_id} upphörde {ab.ansvarig.arkivbildare.valid_to.isoformat()}',
                )
            )
    return avvikelser


def kontrollera_dubbla_enhetsid(datum: datetime.date | None = None) -> list[Avvikelse]:
    """Enhetsid som vid ``datum`` gäller för mer än en arkivbildare."""
    datum = datum or datetime.date.today()
    per_enhetsid = defaultdict(list)
    for aid, enhetsid in Enhetsid.objects.filter(giltig_pa_q(datum)).values_list('arkivbildare_id', 'varde'):
        per_enhetsid[enhetsid].append(aid)
    return [
        Avvikelse('dubbelt_enhetsid', aider[0], f'enhetsid {enhetsid} gäller även för aid {", ".join(map(str, aider[1:]))}')
        for enhetsid, aider in sorted(per_enhetsid.items())
        if len(aider) > 1
    ]


SVK_ARKIV_ID = re.compile(r'SE/SVK/(\d+)/\d+')


def kontrollera_arkiv_id() -> list[Avvikelse]:
    """Arkiv-id i serien SE/SVK ska ha sexsiffrigt, nollutfyllt aid som stämmer med arkivbildaren."""
    avvikelser = []
    for arkiv_id, aid in Arkiv.objects.filter(arkiv_id__startswith='SE/SVK/').values_list('arkiv_id', 'arkivbildare_id'):
        traff = SVK_ARKIV_ID.fullmatch(arkiv_id)
        if traff is None or len(traff.group(1)) != 6:
            avvikelser.append(Avvikelse('arkiv_id_format', aid, f'{arkiv_id} har inte formen SE/SVK/nnnnnn/nnn'))
        elif int(traff.group(1)) != aid:
            avvikelser.append(Avvikelse('arkiv_id_aid', aid, f'{arkiv_id} hör till arkivbildare {aid}'))
    return avvikelser


def kontrollera_allt(datum: datetime.date | None = None) -> list[Avvikelse]:
    """Kör alla kontroller."""
    return (
        kontrollera_overlapp()
        + kontrollera_utanfor_period()
        + kontrollera_ansvar(datum)
        + kontrollera_dubbla_enhetsid(datum)
        + kontrollera_arkiv_id()
    )
