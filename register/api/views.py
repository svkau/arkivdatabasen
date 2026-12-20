"""Vyer för läs-API:et.

Gemensam parameter för alla vyer: ``datum`` (ÅÅÅÅ-MM-DD, standard i dag)
anger vid vilket datum namn, enhetsid och andra tidsbundna värden ska gälla,
både i svaret och vid filtrering.
"""

from __future__ import annotations

import datetime

from django.db.models import Count, Prefetch
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError

from register.models import AnsvarigEnhet, Arkivbildare, Enhetsid, giltig_pa_q

from .serializers import (
    API_EGENSKAPER,
    AnsvarigEnhetSerializer,
    ArkivbildareDetaljSerializer,
    ArkivbildareListaSerializer,
    relaterat_namn,
)

SANT = {'true', '1', 'ja'}
FALSKT = {'false', '0', 'nej'}


def las_datum(request) -> datetime.date:
    """Läs parametern ``datum``; standard är dagens datum."""
    varde = request.query_params.get('datum')
    if not varde:
        return datetime.date.today()
    try:
        return datetime.date.fromisoformat(varde)
    except ValueError:
        raise ValidationError({'datum': 'Ange datum som ÅÅÅÅ-MM-DD.'}) from None


def las_heltal(request, namn: str) -> int | None:
    """Läs en heltalsparameter; None om den saknas."""
    varde = request.query_params.get(namn)
    if varde in (None, ''):
        return None
    try:
        return int(varde)
    except ValueError:
        raise ValidationError({namn: 'Ange ett heltal.'}) from None


def las_orgnr(request) -> str | None:
    """Läs parametern ``orgnr``. Bindestreck tas bort, så både 252000-0001 och 2520000001 fungerar."""
    varde = request.query_params.get('orgnr')
    return varde.replace('-', '').strip() if varde else None


def aider_med_enhetsid(enhetsid: int, datum: datetime.date):
    """Delfråga med aid för arkivbildare som har ``enhetsid`` vid ``datum``."""
    return Enhetsid.objects.filter(giltig_pa_q(datum), varde=enhetsid).values('arkivbildare_id')


class DatumMixin:
    """Lägger det tolkade datumet i serialiserarens kontext."""

    def get_serializer_context(self) -> dict:
        context = super().get_serializer_context()
        context['datum'] = las_datum(self.request)
        return context


class ArkivbildareViewSet(DatumMixin, viewsets.ReadOnlyModelViewSet):
    """Arkivbildare.

    Filter: ``aid``, ``orgnr``, ``enhetsid`` (giltigt vid ``datum``),
    ``ansvarig`` (den ansvariga enhetens aid), ``enhetstyp`` (vid ``datum``)
    och ``verksam`` (true/false, vid ``datum``).
    """

    lookup_field = 'aid'
    lookup_value_regex = r'\d+'

    def get_serializer_class(self):
        return ArkivbildareListaSerializer if self.action == 'list' else ArkivbildareDetaljSerializer

    def get_queryset(self):
        datum = las_datum(self.request)
        qs = Arkivbildare.objects.med_aktuella_varden(datum).select_related('kategori').order_by('aid')

        if self.action != 'list':
            return qs.select_related('ansvarig__arkivbildare', 'ansvarig_enhet').prefetch_related(
                'arkiv', *(relaterat_namn(m) for m in API_EGENSKAPER.values())
            )

        if (aid := las_heltal(self.request, 'aid')) is not None:
            qs = qs.filter(aid=aid)
        if orgnr := las_orgnr(self.request):
            qs = qs.filter(orgnr=orgnr)
        if (enhetsid := las_heltal(self.request, 'enhetsid')) is not None:
            qs = qs.filter(aid__in=aider_med_enhetsid(enhetsid, datum))
        if (ansvarig := las_heltal(self.request, 'ansvarig')) is not None:
            qs = qs.filter(ansvarig_id=ansvarig)
        if enhetstyp := self.request.query_params.get('enhetstyp'):
            qs = qs.filter(aktuell_enhetstyp=enhetstyp.upper())
        if verksam := self.request.query_params.get('verksam'):
            if verksam.lower() in SANT:
                qs = qs.filter(giltig_pa_q(datum))
            elif verksam.lower() in FALSKT:
                qs = qs.exclude(giltig_pa_q(datum))
            else:
                raise ValidationError({'verksam': 'Ange true eller false.'})
        return qs


class AnsvarigEnhetViewSet(DatumMixin, viewsets.ReadOnlyModelViewSet):
    """Ansvariga enheter.

    Filter: ``aid``, ``orgnr``, ``grupp_id`` och ``enhetsid`` (giltigt vid ``datum``).
    """

    serializer_class = AnsvarigEnhetSerializer
    lookup_value_regex = r'\d+'

    def get_queryset(self):
        datum = las_datum(self.request)
        qs = (
            AnsvarigEnhet.objects.med_aktuella_varden(datum)
            .select_related('arkivbildare')
            .annotate(antal=Count('ansvarar_for', filter=giltig_pa_q(datum, 'ansvarar_for__')))
            .order_by('arkivbildare_id')
        )
        if (aid := las_heltal(self.request, 'aid')) is not None:
            qs = qs.filter(arkivbildare_id=aid)
        if orgnr := las_orgnr(self.request):
            qs = qs.filter(arkivbildare__orgnr=orgnr)
        if (grupp_id := las_heltal(self.request, 'grupp_id')) is not None:
            qs = qs.filter(grupp_id=grupp_id)
        if (enhetsid := las_heltal(self.request, 'enhetsid')) is not None:
            qs = qs.filter(arkivbildare_id__in=aider_med_enhetsid(enhetsid, datum))
        return qs
