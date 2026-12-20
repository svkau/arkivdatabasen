"""Serialiserare för läs-API:et.

Värden som ändras över tid redovisas som de gäller vid ett visst datum,
som vyerna lägger i serialiserarens kontext under nyckeln ``datum``.
"""

from __future__ import annotations

import datetime

from django.urls import reverse
from rest_framework import serializers

from register.models import (
    EGENSKAP_NAMN,
    AnsvarigEnhet,
    Arkiv,
    Arkivbildare,
    Egenskap,
    Enhetsid,
    Lkf,
    Namn,
    Samf,
    Skp,
    relaterat_namn,
    varde_vid,
)

class EgenskapSerializer(serializers.Serializer):
    varde = serializers.ReadOnlyField()
    valid_from = serializers.DateField()
    valid_to = serializers.DateField()


class ArkivSerializer(serializers.ModelSerializer):
    class Meta:
        model = Arkiv
        fields = ['arkiv_id', 'namn', 'valid_from', 'valid_to', 'klassificeringsstruktur', 'forteckningsplan']


class ArkivbildareListaSerializer(serializers.ModelSerializer):
    """Kortfattad arkivbildare för listor. Kräver annoteringar från ``med_aktuella_varden``."""

    url = serializers.HyperlinkedIdentityField(view_name='api:arkivbildare-detail', lookup_field='aid')
    namn = serializers.CharField(source='aktuellt_namn')
    enhetsid = serializers.IntegerField(source='aktuellt_enhetsid')
    enhetstyp = serializers.CharField(source='aktuell_enhetstyp')
    ansvarig = serializers.IntegerField(source='ansvarig_id')
    kategori = serializers.StringRelatedField()

    class Meta:
        model = Arkivbildare
        fields = ['url', 'aid', 'orgnr', 'namn', 'enhetsid', 'enhetstyp', 'ansvarig', 'kategori',
                  'valid_from', 'valid_to']


class ArkivbildareDetaljSerializer(ArkivbildareListaSerializer):
    """Fullständig arkivbildare med giltiga värden, historik och arkiv."""

    lkf = serializers.SerializerMethodField()
    samf = serializers.SerializerMethodField()
    skp = serializers.SerializerMethodField()
    ansvarig = serializers.SerializerMethodField()
    ar_ansvarig_enhet = serializers.SerializerMethodField()
    historik = serializers.SerializerMethodField()
    arkiv = ArkivSerializer(many=True)

    class Meta(ArkivbildareListaSerializer.Meta):
        fields = [*ArkivbildareListaSerializer.Meta.fields, 'lkf', 'samf', 'skp', 'ar_ansvarig_enhet',
                  'historik', 'arkiv']

    def _datum(self) -> datetime.date:
        return self.context['datum']

    def _varde(self, obj: Arkivbildare, modell: type[Egenskap]):
        return varde_vid(getattr(obj, relaterat_namn(modell)).all(), self._datum())

    def get_lkf(self, obj: Arkivbildare) -> str | None:
        return self._varde(obj, Lkf)

    def get_samf(self, obj: Arkivbildare) -> str | None:
        return self._varde(obj, Samf)

    def get_skp(self, obj: Arkivbildare) -> str | None:
        return self._varde(obj, Skp)

    def get_ansvarig(self, obj: Arkivbildare) -> dict | None:
        if obj.ansvarig is None:
            return None
        ansvarig_ab = obj.ansvarig.arkivbildare
        return {
            'aid': ansvarig_ab.aid,
            'namn': ansvarig_ab.giltigt_varde(Namn, self._datum()),
            'orgnr': ansvarig_ab.orgnr,
            'enhetsid': ansvarig_ab.giltigt_varde(Enhetsid, self._datum()),
            'grupp_id': obj.ansvarig.grupp_id,
        }

    def get_ar_ansvarig_enhet(self, obj: Arkivbildare) -> bool:
        return hasattr(obj, 'ansvarig_enhet')

    def get_historik(self, obj: Arkivbildare) -> dict[str, list]:
        return {
            namn: EgenskapSerializer(
                sorted(getattr(obj, relaterat_namn(modell)).all(), key=lambda p: p.valid_from), many=True
            ).data
            for namn, modell in EGENSKAP_NAMN.items()
        }


class AnsvarigEnhetSerializer(serializers.ModelSerializer):
    """Ansvarig enhet. Kräver annoteringar från ``med_aktuella_varden`` och ``antal``."""

    url = serializers.HyperlinkedIdentityField(view_name='api:ansvarig-detail', lookup_field='pk')
    aid = serializers.IntegerField(source='arkivbildare_id')
    namn = serializers.CharField(source='aktuellt_namn')
    orgnr = serializers.CharField(source='arkivbildare.orgnr')
    enhetsid = serializers.IntegerField(source='aktuellt_enhetsid')
    antal_verksamma_arkivbildare = serializers.IntegerField(source='antal')
    arkivbildare = serializers.SerializerMethodField()

    class Meta:
        model = AnsvarigEnhet
        fields = ['url', 'aid', 'namn', 'orgnr', 'enhetsid', 'grupp_id', 'antal_verksamma_arkivbildare',
                  'arkivbildare']

    def get_arkivbildare(self, obj: AnsvarigEnhet) -> str:
        """Länk till listan över arkivbildare som enheten är ansvarig för."""
        request = self.context.get('request')
        sokvag = f"{reverse('api:arkivbildare-list')}?ansvarig={obj.arkivbildare_id}"
        return request.build_absolute_uri(sokvag) if request else sokvag
