"""Modeller för arkivbildare, ansvariga enheter, arkiv och tidsbundna egenskaper.

Arkivbildaren identifieras av sitt arkivbildarid (aid) och, om det finns,
ett organisationsnummer som aldrig ändras. Övriga uppgifter (namn, enhetsid,
enhetstyp och koder) kan ändras över tid och lagras därför som egenskaper
med giltighetsperiod. En egenskap kan ha flera värden, men högst ett åt
gången får vara giltigt.
"""

from __future__ import annotations

import datetime
from collections.abc import Iterable

from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, OuterRef, Q, Subquery

ORGNR_VALIDATOR = RegexValidator(r'^\d{10}$', 'Organisationsnummer ska bestå av tio siffror.')
KOD_VALIDATOR = RegexValidator(r'^\d+$', 'Koden får bara innehålla siffror.')


def giltig_pa_q(datum: datetime.date, prefix: str = '') -> Q:
    """Villkor för poster vars giltighetsperiod omfattar ``datum``."""
    return Q(**{f'{prefix}valid_from__lte': datum}) & (
        Q(**{f'{prefix}valid_to__isnull': True}) | Q(**{f'{prefix}valid_to__gte': datum})
    )


def perioder_overlappar(
    a: tuple[datetime.date, datetime.date | None],
    b: tuple[datetime.date, datetime.date | None],
) -> bool:
    """Avgör om två perioder (från, till) överlappar. ``None`` som slut betyder öppen period."""
    a_fran, a_till = a
    b_fran, b_till = b
    return (b_till is None or a_fran <= b_till) and (a_till is None or b_fran <= a_till)


def hitta_overlapp(
    perioder: Iterable[tuple[datetime.date, datetime.date | None]],
) -> list[tuple[int, int]]:
    """Returnera indexpar för alla perioder som överlappar varandra."""
    lista = list(perioder)
    return [
        (i, j)
        for i in range(len(lista))
        for j in range(i + 1, len(lista))
        if perioder_overlappar(lista[i], lista[j])
    ]


class Enhetstyp(models.TextChoices):
    """Enhetstyper enligt Svenska kyrkans indelningssystem."""

    FOR = 'FOR', 'FOR – församling utan egen ekonomi'
    FORE = 'FORE', 'FORE – församling med egen ekonomi'
    SAM = 'SAM', 'SAM – pastorat eller kyrklig samfällighet'
    PSAM = 'PSAM', 'PSAM – partiell samfällighet'
    STI = 'STI', 'STI – stift'
    SVK = 'SVK', 'SVK – nationell nivå'


class Arkivbildarkategori(models.Model):
    """Kategori för arkivbildare utanför indelningssystemet, t.ex. stiftelse eller bolag."""

    namn = models.CharField(max_length=100, unique=True)
    beskrivning = models.TextField(blank=True)

    class Meta:
        ordering = ['namn']
        verbose_name = 'arkivbildarkategori'
        verbose_name_plural = 'arkivbildarkategorier'

    def __str__(self) -> str:
        return self.namn


def aktuella_varden(datum: datetime.date | None = None, aid_ref: str = 'pk') -> dict[str, Subquery]:
    """Annotationer med giltigt namn, enhetsid och enhetstyp vid ``datum`` (standard: i dag).

    ``aid_ref`` anger vilket fält i den yttre frågan som innehåller arkivbildarens aid.
    """
    datum = datum or datetime.date.today()

    def giltigt(modell: type[Egenskap]) -> Subquery:
        return Subquery(
            modell.objects.filter(giltig_pa_q(datum), arkivbildare=OuterRef(aid_ref))
            .order_by('-valid_from')
            .values('varde')[:1]
        )

    return {
        'aktuellt_namn': giltigt(Namn),
        'aktuellt_enhetsid': giltigt(Enhetsid),
        'aktuell_enhetstyp': giltigt(EnhetstypVarde),
    }


class ArkivbildareQuerySet(models.QuerySet):
    """QuerySet med hjälpmetoder för giltighet och aktuella värden."""

    def verksamma(self, datum: datetime.date | None = None) -> ArkivbildareQuerySet:
        """Arkivbildare som är verksamma vid ``datum`` (standard: i dag)."""
        return self.filter(giltig_pa_q(datum or datetime.date.today()))

    def med_aktuella_varden(self, datum: datetime.date | None = None) -> ArkivbildareQuerySet:
        """Annotera giltigt namn, enhetsid och enhetstyp vid ``datum`` (standard: i dag)."""
        return self.annotate(**aktuella_varden(datum))


class AnsvarigEnhetQuerySet(models.QuerySet):
    """QuerySet för ansvariga enheter."""

    def med_aktuella_varden(self, datum: datetime.date | None = None) -> AnsvarigEnhetQuerySet:
        """Annotera arkivbildarens giltiga namn, enhetsid och enhetstyp vid ``datum``."""
        return self.annotate(**aktuella_varden(datum, aid_ref='arkivbildare_id'))


class Arkivbildare(models.Model):
    """En arkivbildare. Primärnyckel är arkivbildarid (aid)."""

    aid = models.PositiveIntegerField('arkivbildarid (aid)', primary_key=True)
    orgnr = models.CharField(
        'organisationsnummer',
        max_length=10,
        unique=True,
        null=True,
        blank=True,
        validators=[ORGNR_VALIDATOR],
        help_text='Tio siffror utan bindestreck. Ändras aldrig. Kan saknas.',
    )
    ansvarig = models.ForeignKey(
        'AnsvarigEnhet',
        verbose_name='ansvarig enhet',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='ansvarar_for',
        help_text='Den enhet som har arkivansvaret för arkivbildaren.',
    )
    kategori = models.ForeignKey(
        Arkivbildarkategori,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='arkivbildare',
        help_text='Används för arkivbildare som inte finns i indelningssystemet.',
    )
    valid_from = models.DateField('giltig från')
    valid_to = models.DateField('giltig till', null=True, blank=True)

    objects = ArkivbildareQuerySet.as_manager()

    class Meta:
        ordering = ['aid']
        verbose_name = 'arkivbildare'
        verbose_name_plural = 'arkivbildare'
        constraints = [
            models.CheckConstraint(
                condition=Q(valid_to__isnull=True) | Q(valid_to__gte=F('valid_from')),
                name='register_arkivbildare_giltig_period',
            ),
        ]

    def __str__(self) -> str:
        namn = self.namn
        return f'{self.aid} {namn}' if namn else str(self.aid)

    def clean(self) -> None:
        # Tomt organisationsnummer lagras som NULL så att unikhetskravet inte slår till.
        if not self.orgnr:
            self.orgnr = None

    def save(self, *args, **kwargs) -> None:
        if not self.orgnr:
            self.orgnr = None
        super().save(*args, **kwargs)

    def giltigt_varde(self, modell: type[Egenskap], datum: datetime.date | None = None):
        """Värdet för egenskapen ``modell`` som gäller vid ``datum`` (standard: i dag)."""
        post = (
            modell.objects.filter(giltig_pa_q(datum or datetime.date.today()), arkivbildare=self)
            .order_by('-valid_from')
            .first()
        )
        return post.varde if post else None

    @property
    def namn(self) -> str | None:
        """Giltigt namn i dag. Använder annoteringen från ``med_aktuella_varden`` om den finns."""
        if 'aktuellt_namn' in self.__dict__:
            return self.aktuellt_namn
        return self.giltigt_varde(Namn)

    @property
    def enhetsid(self) -> int | None:
        """Giltigt enhetsid i dag. Använder annoteringen från ``med_aktuella_varden`` om den finns."""
        if 'aktuellt_enhetsid' in self.__dict__:
            return self.aktuellt_enhetsid
        return self.giltigt_varde(Enhetsid)


class AnsvarigEnhet(models.Model):
    """En arkivbildare som kan vara arkivansvarig, och dess grupp i ESSArch.

    Namn, organisationsnummer och enhetsid hämtas från arkivbildaren. Ingen
    historik sparas: en enhet som upphör tas bort när ingen arkivbildare
    längre hänvisar till den.
    """

    arkivbildare = models.OneToOneField(
        Arkivbildare,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name='ansvarig_enhet',
    )
    grupp_id = models.PositiveIntegerField(
        'grupp-id i ESSArch',
        unique=True,
        null=True,
        blank=True,
        help_text='Kan lämnas tomt tills gruppen har skapats i ESSArch.',
    )

    objects = AnsvarigEnhetQuerySet.as_manager()

    class Meta:
        ordering = ['arkivbildare']
        verbose_name = 'ansvarig enhet'
        verbose_name_plural = 'ansvariga enheter'

    def __str__(self) -> str:
        namn = self.namn
        return f'{self.aid} {namn}' if namn else str(self.aid)

    @property
    def aid(self) -> int:
        return self.arkivbildare_id

    @property
    def namn(self) -> str | None:
        if 'aktuellt_namn' in self.__dict__:
            return self.aktuellt_namn
        return self.arkivbildare.namn

    @property
    def orgnr(self) -> str | None:
        return self.arkivbildare.orgnr

    @property
    def enhetsid(self) -> int | None:
        if 'aktuellt_enhetsid' in self.__dict__:
            return self.aktuellt_enhetsid
        return self.arkivbildare.enhetsid


class Egenskap(models.Model):
    """Abstrakt bas för tidsbundna egenskaper hos en arkivbildare.

    Varje konkret egenskap definierar fältet ``varde``. Databasen garanterar
    att högst ett värde per arkivbildare saknar slutdatum; att perioderna inte
    överlappar kontrolleras i admin och av kommandot ``kontrollera_register``.
    """

    #: Sätts till True för egenskaper där flera värden får gälla samtidigt.
    tillat_overlapp: bool = False

    arkivbildare = models.ForeignKey(Arkivbildare, on_delete=models.CASCADE, related_name='%(class)s_set')
    valid_from = models.DateField('giltig från')
    valid_to = models.DateField('giltig till', null=True, blank=True)

    class Meta:
        abstract = True
        ordering = ['arkivbildare', 'valid_from']
        constraints = [
            models.UniqueConstraint(
                fields=['arkivbildare'],
                condition=Q(valid_to__isnull=True),
                name='%(app_label)s_%(class)s_ett_oppet_varde',
                violation_error_message='Arkivbildaren har redan ett värde utan slutdatum.',
            ),
            models.CheckConstraint(
                condition=Q(valid_to__isnull=True) | Q(valid_to__gte=F('valid_from')),
                name='%(app_label)s_%(class)s_giltig_period',
                violation_error_message='Slutdatum får inte vara före startdatum.',
            ),
        ]

    def __str__(self) -> str:
        till = self.valid_to.isoformat() if self.valid_to else ''
        return f'{self.varde} ({self.valid_from.isoformat()}–{till})'


class Namn(Egenskap):
    varde = models.CharField('namn', max_length=200)

    class Meta(Egenskap.Meta):
        verbose_name = 'namn'
        verbose_name_plural = 'namn'


class Enhetsid(Egenskap):
    varde = models.PositiveIntegerField('enhetsid')

    class Meta(Egenskap.Meta):
        verbose_name = 'enhetsid'
        verbose_name_plural = 'enhetsid'


class EnhetstypVarde(Egenskap):
    varde = models.CharField('enhetstyp', max_length=4, choices=Enhetstyp.choices)

    class Meta(Egenskap.Meta):
        verbose_name = 'enhetstyp'
        verbose_name_plural = 'enhetstyper'


class Lkf(Egenskap):
    """Läns-, kommun- och församlingskod."""

    varde = models.CharField('LKF-kod', max_length=10, validators=[KOD_VALIDATOR])

    class Meta(Egenskap.Meta):
        verbose_name = 'LKF-kod'
        verbose_name_plural = 'LKF-koder'


class Samf(Egenskap):
    """Samfällighetskod."""

    varde = models.CharField('samfällighetskod', max_length=10, validators=[KOD_VALIDATOR])

    class Meta(Egenskap.Meta):
        verbose_name = 'samfällighetskod'
        verbose_name_plural = 'samfällighetskoder'


class Skp(Egenskap):
    """Kod i indelningssystemet (skp)."""

    varde = models.CharField('skp-kod', max_length=10, validators=[KOD_VALIDATOR])

    class Meta(Egenskap.Meta):
        verbose_name = 'skp-kod'
        verbose_name_plural = 'skp-koder'


#: Alla konkreta egenskapsmodeller, i den ordning de visas.
EGENSKAPER: tuple[type[Egenskap], ...] = (Namn, Enhetsid, EnhetstypVarde, Lkf, Samf, Skp)

#: Egenskapernas korta namn, som används i API:et och vid jämförelse med indelningssystemet.
EGENSKAP_NAMN: dict[str, type[Egenskap]] = {
    'namn': Namn,
    'enhetsid': Enhetsid,
    'enhetstyp': EnhetstypVarde,
    'lkf': Lkf,
    'samf': Samf,
    'skp': Skp,
}


def relaterat_namn(modell: type[Egenskap]) -> str:
    """Namnet på arkivbildarens relation till egenskapsmodellen, t.ex. ``namn_set``."""
    return f'{modell._meta.model_name}_set'


def varde_vid(poster: Iterable[Egenskap], datum: datetime.date):
    """Värdet bland ``poster`` som gäller vid ``datum``, eller None.

    Arbetar på redan hämtade poster, t.ex. från ``prefetch_related``.
    """
    giltiga = [p for p in poster if p.valid_from <= datum and (p.valid_to is None or p.valid_to >= datum)]
    return max(giltiga, key=lambda p: p.valid_from).varde if giltiga else None


class Arkiv(models.Model):
    """Ett arkiv som tillhör en arkivbildare."""

    arkiv_id = models.CharField('arkiv-id', max_length=40, primary_key=True)
    arkivbildare = models.ForeignKey(Arkivbildare, on_delete=models.PROTECT, related_name='arkiv')
    namn = models.CharField(max_length=200)
    valid_from = models.DateField('giltig från')
    valid_to = models.DateField('giltig till', null=True, blank=True)
    klassificeringsstruktur = models.CharField(max_length=50, blank=True)
    forteckningsplan = models.CharField('förteckningsplan', max_length=200, blank=True)

    class Meta:
        ordering = ['arkiv_id']
        verbose_name = 'arkiv'
        verbose_name_plural = 'arkiv'
        constraints = [
            models.CheckConstraint(
                condition=Q(valid_to__isnull=True) | Q(valid_to__gte=F('valid_from')),
                name='register_arkiv_giltig_period',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.arkiv_id} {self.namn}'


class Andringsforslag(models.Model):
    """Ett förslag till ändring i registret inför ett nytt år, framtaget från indelningssystemet.

    Förslagen granskas och genomförs i admin. Typen avgör i vilken ordning de
    genomförs (se ``Typ.ORDNING``), eftersom t.ex. en ny ansvarig enhet måste
    finnas innan arkivansvaret kan flyttas till den.
    """

    class Typ(models.TextChoices):
        NY = 'ny', 'Ny arkivbildare'
        ANDRING = 'andring', 'Ändrade värden'
        UPPHOR = 'upphor', 'Arkivbildaren upphör'
        ANSVARIG = 'ansvarig', 'Arkivansvaret flyttas'
        TA_BORT_ANSVARIG_ENHET = 'ta_bort_ansvarig_enhet', 'Ansvarig enhet tas bort'

    class Status(models.TextChoices):
        FORESLAGEN = 'foreslagen', 'Föreslagen'
        GENOMFORD = 'genomford', 'Genomförd'
        AVVISAD = 'avvisad', 'Avvisad'

    #: Ordning som förslagstyperna genomförs i.
    ORDNING = (Typ.NY, Typ.ANDRING, Typ.UPPHOR, Typ.ANSVARIG, Typ.TA_BORT_ANSVARIG_ENHET)

    ar = models.PositiveSmallIntegerField('år')
    typ = models.CharField(max_length=30, choices=Typ.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.FORESLAGEN)
    aid = models.PositiveIntegerField(
        'aid',
        null=True,
        blank=True,
        help_text='Arkivbildarens aid. För nya arkivbildare är det ett förslag som kan ändras.',
    )
    orgnr = models.CharField('organisationsnummer', max_length=10, blank=True)
    namn = models.CharField(max_length=200, blank=True)
    ny_ansvarig_orgnr = models.CharField(
        'ny ansvarig (orgnr)',
        max_length=10,
        blank=True,
        validators=[ORGNR_VALIDATOR],
        help_text='Organisationsnummer för den enhet som ska ha arkivansvaret.',
    )
    beskrivning = models.TextField()
    anmarkning = models.TextField(
        'anmärkning', blank=True, help_text='Sådant som behöver granskas särskilt innan förslaget genomförs.'
    )
    detaljer = models.JSONField(default=dict, blank=True)
    skapad = models.DateTimeField(auto_now_add=True)
    genomford = models.DateTimeField('genomförd', null=True, blank=True)

    class Meta:
        ordering = ['ar', 'id']
        verbose_name = 'ändringsförslag'
        verbose_name_plural = 'ändringsförslag'

    def __str__(self) -> str:
        return f'{self.ar} {self.get_typ_display()}: {self.namn or self.aid}'

    @property
    def ordningstal(self) -> int:
        return self.ORDNING.index(self.typ)
