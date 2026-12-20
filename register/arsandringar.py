"""Jämförelse med indelningssystemet och årliga ändringsförslag.

Arkivbildare identifieras strikt via organisationsnummer. En enhet i
indelningssystemet med ett organisationsnummer som inte finns i registret
blir därför en ny arkivbildare, även om indelningssystemet ser den som en
fortsättning på en tidigare enhet.

Regler för arkivansvar ett nytt år ``ar``:

* En verksam arkivbildare har den ekonomiska enheten som ansvarig, dvs.
  sig själv om den är ekonomisk och annars sin ekonomiska förälder.
* En arkivbildare som inte längre är verksam behåller sin ansvariga enhet
  om den fortfarande är en ekonomisk enhet. Annars ärvs ansvaret av den
  enhet som det ekonomiska ansvaret övergår till (``economical``), eller i
  andra hand den enhet som den ansvariga enheten går upp i (``standard``).
  Leder det till mer än en möjlig enhet flaggas förslaget för manuellt val.
"""

from __future__ import annotations

import datetime
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone

from .indelning import Enhet
from .models import (
    EGENSKAP_NAMN,
    Andringsforslag,
    AnsvarigEnhet,
    Arkiv,
    Arkivbildare,
    Enhetstyp,
    relaterat_namn,
    varde_vid,
)

Typ = Andringsforslag.Typ

#: Enhetstyper i indelningssystemet som är församlingar respektive samfälligheter/pastorat.
FORSAMLINGSTYPER = {Enhetstyp.FOR, Enhetstyp.FORE}
SAMFALLIGHETSTYPER = {Enhetstyp.SAM, Enhetstyp.PSAM}

#: Mallar för arkiv som skapas för nya arkivbildare.
LOKAL_PLAN = 'Förteckningsplan för lokal nivå (SvKB 2017:1)'
LOKAL_KLASS = 'KlaSL2016_1.0'
BV_PLAN = 'Förteckningsplan för begravningsverksamhet enligt RA-MS 2001:7'
KAE_PLAN = 'Förteckningsplan för KAE enligt RA-MS 2005:11'

#: Serien som nya pastorat får aid ur.
PASTORATSSERIE = range(9000, 10000)


def arkiv_id(aid: int, nummer: int) -> str:
    """Arkiv-id med sexsiffrigt, nollutfyllt aid, t.ex. SE/SVK/009120/001."""
    return f'SE/SVK/{aid:06d}/{nummer:03d}'


def ar_bv_arkiv(arkiv: Arkiv) -> bool:
    return 'begravningsverksamhet' in arkiv.forteckningsplan or arkiv.namn.startswith('BV-')


def ar_kae_arkiv(arkiv: Arkiv) -> bool:
    return 'KAE' in arkiv.forteckningsplan or arkiv.namn.startswith('KAE-')


def arkiv_for_ny(namn: str, enhetstyp: str) -> list[dict]:
    """Arkiv som skapas för en ny arkivbildare, enligt praxis sedan 2024."""
    if enhetstyp in SAMFALLIGHETSTYPER:
        huvud = f'Pastoratsarkiv för {namn}'
    elif enhetstyp in FORSAMLINGSTYPER:
        huvud = f'Församlingsarkiv för {namn}'
    else:
        huvud = f'Arkiv för {namn}'
    arkiv = [{'nummer': 1, 'namn': huvud, 'klassificeringsstruktur': LOKAL_KLASS, 'forteckningsplan': LOKAL_PLAN}]
    if enhetstyp != Enhetstyp.FOR:
        arkiv += [
            {'nummer': 3, 'namn': f'BV-Arkiv för {namn}', 'klassificeringsstruktur': '', 'forteckningsplan': BV_PLAN},
            {'nummer': 4, 'namn': f'KAE-Arkiv för {namn}', 'klassificeringsstruktur': '', 'forteckningsplan': KAE_PLAN},
        ]
    return arkiv


# ---------------------------------------------------------------------------
# Registrets läge
# ---------------------------------------------------------------------------


class Registerlage:
    """Registrets innehåll, hämtat en gång, med uppslag på aid och organisationsnummer."""

    def __init__(self) -> None:
        qs = Arkivbildare.objects.select_related('ansvarig__arkivbildare', 'ansvarig_enhet').prefetch_related(
            'arkiv', *(relaterat_namn(m) for m in EGENSKAP_NAMN.values())
        )
        self.alla: list[Arkivbildare] = list(qs)
        self.per_aid = {ab.aid: ab for ab in self.alla}
        self.per_orgnr = {ab.orgnr: ab for ab in self.alla if ab.orgnr}
        self.alla_namn: dict[str, set[int]] = defaultdict(set)
        for ab in self.alla:
            for post in ab.namn_set.all():
                self.alla_namn[post.varde].add(ab.aid)

    def varden(self, ab: Arkivbildare, datum: datetime.date) -> dict:
        """Arkivbildarens egenskapsvärden vid ``datum``."""
        return {namn: varde_vid(getattr(ab, relaterat_namn(m)).all(), datum) for namn, m in EGENSKAP_NAMN.items()}

    @staticmethod
    def verksam(ab: Arkivbildare, datum: datetime.date) -> bool:
        return ab.valid_from <= datum and (ab.valid_to is None or ab.valid_to >= datum)


# ---------------------------------------------------------------------------
# Jämförelse
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Skillnad:
    """En skillnad mellan registret och indelningssystemet."""

    orgnr: str
    aid: int | None
    falt: str
    register: object
    indelning: object

    def __str__(self) -> str:
        vem = f'aid {self.aid}' if self.aid else 'saknas i registret'
        return f'{self.orgnr} ({vem}) {self.falt}: register={self.register!r}, indelning={self.indelning!r}'


def jamfor(ar: int, enheter: dict[str, Enhet], lage: Registerlage | None = None) -> list[Skillnad]:
    """Jämför registrets värden den 1 januari ``ar`` med indelningssystemets enheter för ``ar``."""
    lage = lage or Registerlage()
    datum = datetime.date(ar, 1, 1)
    skillnader = []
    for orgnr, enhet in sorted(enheter.items()):
        ab = lage.per_orgnr.get(orgnr)
        if ab is None:
            skillnader.append(Skillnad(orgnr, None, 'arkivbildare', None, enhet.namn))
            continue
        if not lage.verksam(ab, datum):
            skillnader.append(Skillnad(orgnr, ab.aid, 'verksam', False, True))
        for falt, varde in lage.varden(ab, datum).items():
            if varde != enhet.varden[falt]:
                skillnader.append(Skillnad(orgnr, ab.aid, falt, varde, enhet.varden[falt]))
    for ab in lage.alla:
        if ab.orgnr and ab.orgnr not in enheter and lage.verksam(ab, datum):
            if lage.varden(ab, datum)['enhetstyp']:
                skillnader.append(Skillnad(ab.orgnr, ab.aid, 'arkivbildare', lage.varden(ab, datum)['namn'], None))
    return skillnader


# ---------------------------------------------------------------------------
# Förslag
# ---------------------------------------------------------------------------


class Forslagsgenerator:
    """Tar fram ändringsförslag för ``ar`` utifrån indelningssystemet för ``ar - 1`` och ``ar``."""

    def __init__(self, ar: int, fore: dict[str, Enhet], efter: dict[str, Enhet], lage: Registerlage | None = None):
        self.ar = ar
        self.fore = fore
        self.efter = efter
        self.lage = lage or Registerlage()
        self.sista_dag = datetime.date(ar - 1, 12, 31)
        self.forsta_dag = datetime.date(ar, 1, 1)
        self.upptagna_aid: set[int] = set(self.lage.per_aid)
        self.forslag: list[Andringsforslag] = []

    def skapa(self) -> list[Andringsforslag]:
        """Ta fram alla förslag (utan att spara dem)."""
        self._nya()
        self._andringar()
        self._upphor()
        self._ansvar()
        self._ta_bort_ansvariga_enheter()
        return self.forslag

    def _namn_pa(self, orgnr: str | None) -> str:
        if not orgnr:
            return ''
        if orgnr in self.efter:
            return self.efter[orgnr].namn
        ab = self.lage.per_orgnr.get(orgnr)
        return (ab and self.lage.varden(ab, self.sista_dag)['namn']) or orgnr

    def _forslag(self, typ: str, **falt) -> Andringsforslag:
        forslag = Andringsforslag(ar=self.ar, typ=typ, **falt)
        self.forslag.append(forslag)
        return forslag

    # --- Nya arkivbildare ---------------------------------------------------

    def _foregangare(self, orgnr: str) -> list[Arkivbildare]:
        """Arkivbildare i registret vars enhet går upp i, eller lever vidare i, enheten ``orgnr``."""
        resultat = []
        for enhet in self.fore.values():
            if orgnr in enhet.standard_till or enhet.overlever_till == orgnr:
                if ab := self.lage.per_orgnr.get(enhet.orgnr):
                    resultat.append(ab)
        return resultat

    def _foreslaget_aid(self, enhet: Enhet) -> tuple[int | None, str]:
        """Föreslå aid enligt praxis. Returnerar (aid, motivering)."""
        if enhet.enhetstyp in SAMFALLIGHETSTYPER:
            serie = [a for a in self.upptagna_aid if a in PASTORATSSERIE]
            kandidat = (max(serie) // 10 + 1) * 10 if serie else PASTORATSSERIE.start
            while kandidat in self.upptagna_aid:
                kandidat += 10
            return kandidat, 'nästa lediga i pastoratsserien'

        foregangare = [ab for ab in self._foregangare(enhet.orgnr) if ab.aid >= 100000]
        samma_namn = [a for a in self.lage.alla_namn.get(enhet.namn, ()) if a >= 100000]
        if samma_namn:
            bas, motivering = max(samma_namn), 'nära arkivbildare med samma namn'
        elif foregangare:
            bas, motivering = max(ab.aid for ab in foregangare), 'nära föregångare'
        else:
            return None, ''
        for steg in (2, 1, 3, 4, 5, 6, 7, 8, 9):
            if bas + steg not in self.upptagna_aid:
                return bas + steg, f'{motivering} ({bas})'
        return None, ''

    def _nya(self) -> None:
        for orgnr, enhet in sorted(self.efter.items(), key=lambda p: p[1].namn):
            if orgnr in self.lage.per_orgnr:
                continue
            aid, motivering = self._foreslaget_aid(enhet)
            anmarkning = '' if aid else 'Ange aid.'
            if aid:
                self.upptagna_aid.add(aid)
            self._forslag(
                Typ.NY,
                aid=aid,
                orgnr=orgnr,
                namn=enhet.namn,
                ny_ansvarig_orgnr=enhet.ekonomisk_enhet or '',
                beskrivning=(
                    f'{enhet.namn} ({enhet.enhetstyp}, enhetsid {enhet.enhetsid}) blir ny arkivbildare '
                    f'från {self.forsta_dag}. Ansvarig: {self._namn_pa(enhet.ekonomisk_enhet)}.'
                ),
                anmarkning=anmarkning,
                detaljer={
                    'aid_motivering': motivering,
                    'ekonomisk': enhet.ekonomisk,
                    'varden': enhet.varden,
                    'arkiv': arkiv_for_ny(enhet.namn, enhet.enhetstyp),
                },
            )

    # --- Ändrade värden ----------------------------------------------------

    def _andringar(self) -> None:
        for orgnr, enhet in sorted(self.efter.items(), key=lambda p: p[1].namn):
            ab = self.lage.per_orgnr.get(orgnr)
            if ab is None or not self.lage.verksam(ab, self.sista_dag):
                continue
            gamla = self.lage.varden(ab, self.sista_dag)
            andrade = {
                falt: [gamla[falt], nytt] for falt, nytt in enhet.varden.items() if gamla[falt] != nytt
            }
            var_ekonomisk = self.fore[orgnr].ekonomisk if orgnr in self.fore else hasattr(ab, 'ansvarig_enhet')
            stang_arkiv, nya_arkiv, skapa_ansvarig_enhet = [], [], False
            if var_ekonomisk and not enhet.ekonomisk:
                stang_arkiv = [
                    a.arkiv_id for a in ab.arkiv.all() if a.valid_to is None and (ar_bv_arkiv(a) or ar_kae_arkiv(a))
                ]
            elif enhet.ekonomisk and not var_ekonomisk:
                nya_arkiv = [a for a in arkiv_for_ny(enhet.namn, enhet.enhetstyp) if a['nummer'] != 1]
                skapa_ansvarig_enhet = not hasattr(ab, 'ansvarig_enhet')
            if not (andrade or stang_arkiv or nya_arkiv or skapa_ansvarig_enhet):
                continue

            delar = [f'{falt}: {g!r} → {n!r}' for falt, (g, n) in andrade.items()]
            if stang_arkiv:
                delar.append(f'blir enhet utan egen ekonomi; BV- och KAE-arkiv avslutas ({", ".join(stang_arkiv)})')
            if nya_arkiv:
                delar.append('blir ekonomisk enhet; BV- och KAE-arkiv påbörjas')
            self._forslag(
                Typ.ANDRING,
                aid=ab.aid,
                orgnr=orgnr,
                namn=enhet.namn,
                beskrivning='; '.join(delar),
                detaljer={
                    'varden': andrade,
                    'stang_arkiv': stang_arkiv,
                    'nya_arkiv': nya_arkiv,
                    'skapa_ansvarig_enhet': skapa_ansvarig_enhet,
                },
            )

    # --- Arkivbildare som upphör -------------------------------------------

    def _upphor(self) -> None:
        for orgnr in sorted(self.fore):
            ab = self.lage.per_orgnr.get(orgnr)
            if orgnr in self.efter or ab is None or not self.lage.verksam(ab, self.sista_dag):
                continue
            oppna_arkiv = [a.arkiv_id for a in ab.arkiv.all() if a.valid_to is None or a.valid_to > self.sista_dag]
            self._forslag(
                Typ.UPPHOR,
                aid=ab.aid,
                orgnr=orgnr,
                namn=self.lage.varden(ab, self.sista_dag)['namn'] or '',
                beskrivning=(
                    f'Upphör {self.sista_dag}. Öppna värden och arkiv avslutas'
                    + (f' ({", ".join(oppna_arkiv)}).' if oppna_arkiv else '.')
                ),
                detaljer={'stang_arkiv': oppna_arkiv},
            )

    # --- Arkivansvar -------------------------------------------------------

    def _ekonomisk_efterfoljare(self, orgnr: str) -> set[str]:
        """Möjliga ekonomiska enheter ``ar`` för en ansvarig enhet som inte längre är ekonomisk."""
        enhet = self.fore.get(orgnr)
        if enhet is None:
            return set()
        efterfoljare = enhet.ekonomisk_till or enhet.standard_till or ((enhet.overlever_till,) if enhet.overlever_till else ())
        return {self.efter[o].ekonomisk_enhet for o in efterfoljare if o in self.efter and self.efter[o].ekonomisk_enhet}

    def _ny_ansvarig(self, ab: Arkivbildare) -> tuple[str | None, set[str]]:
        """Organisationsnumret för arkivbildarens ansvariga enhet ``ar``.

        Returnerar (orgnr, kandidater). Orgnr är None om det inte går att avgöra
        entydigt; kandidaterna anger då de möjliga enheterna.
        """
        if ab.ansvarig is None:
            return None, set()
        nuvarande = ab.ansvarig.arkivbildare.orgnr
        if ab.orgnr and ab.orgnr in self.efter:
            return self.efter[ab.orgnr].ekonomisk_enhet or nuvarande, set()
        if nuvarande is None or (nuvarande in self.efter and self.efter[nuvarande].ekonomisk):
            return nuvarande, set()
        if nuvarande not in self.fore:
            # Den ansvariga enheten finns inte i indelningssystemet (t.ex. egna kategorier).
            return nuvarande, set()
        kandidater = self._ekonomisk_efterfoljare(nuvarande)
        return (next(iter(kandidater)), set()) if len(kandidater) == 1 else (None, kandidater)

    def _ansvar(self) -> None:
        grupper: dict[tuple[int, str | None, frozenset], list[int]] = defaultdict(list)
        for ab in self.lage.alla:
            if ab.ansvarig is None:
                continue
            ny, kandidater = self._ny_ansvarig(ab)
            if ny == ab.ansvarig.arkivbildare.orgnr and not kandidater:
                continue
            grupper[(ab.ansvarig_id, ny, frozenset(kandidater))].append(ab.aid)

        for (fran, till, kandidater), aider in sorted(grupper.items(), key=lambda p: (p[0][0], p[0][1] or '')):
            fran_namn = self._namn_pa(self.lage.per_aid[fran].orgnr)
            if till:
                beskrivning = (
                    f'Arkivansvaret för {len(aider)} arkivbildare flyttas från {fran} {fran_namn} '
                    f'till {self._namn_pa(till)}.'
                )
                anmarkning = ''
            else:
                beskrivning = f'Arkivansvaret för {len(aider)} arkivbildare med ansvarig {fran} {fran_namn} måste avgöras.'
                alternativ = ', '.join(f'{o} {self._namn_pa(o)}' for o in sorted(kandidater)) or 'inga'
                anmarkning = f'Ny ansvarig kunde inte avgöras entydigt. Möjliga enheter: {alternativ}.'
            self._forslag(
                Typ.ANSVARIG,
                aid=None,
                namn=fran_namn,
                ny_ansvarig_orgnr=till or '',
                beskrivning=beskrivning,
                anmarkning=anmarkning,
                detaljer={'fran': fran, 'arkivbildare': sorted(aider)},
            )

    def _ta_bort_ansvariga_enheter(self) -> None:
        for ab in self.lage.alla:
            if not hasattr(ab, 'ansvarig_enhet') or not ab.orgnr or ab.orgnr not in self.fore:
                continue
            if ab.orgnr in self.efter and self.efter[ab.orgnr].ekonomisk:
                continue
            self._forslag(
                Typ.TA_BORT_ANSVARIG_ENHET,
                aid=ab.aid,
                orgnr=ab.orgnr,
                namn=self.lage.varden(ab, self.sista_dag)['namn'] or '',
                beskrivning='Är inte längre ekonomisk enhet. Tas bort när arkivansvaret har flyttats.',
            )


@transaction.atomic
def spara_forslag(ar: int, forslag: list[Andringsforslag]) -> int:
    """Ersätt årets ej behandlade förslag med ``forslag``. Returnerar antalet sparade."""
    Andringsforslag.objects.filter(ar=ar, status=Andringsforslag.Status.FORESLAGEN).delete()
    Andringsforslag.objects.bulk_create(forslag)
    return len(forslag)


# ---------------------------------------------------------------------------
# Genomförande
# ---------------------------------------------------------------------------


class GenomforandeFel(Exception):
    """Ett förslag kan inte genomföras."""


def _ansvarig_enhet(orgnr: str) -> AnsvarigEnhet:
    try:
        return AnsvarigEnhet.objects.get(arkivbildare__orgnr=orgnr)
    except AnsvarigEnhet.DoesNotExist:
        raise GenomforandeFel(
            f'Det finns ingen ansvarig enhet med organisationsnummer {orgnr}. '
            'Genomför först förslaget som skapar den.'
        ) from None


def _avsluta_oppna_varden(ab: Arkivbildare, sista_dag: datetime.date, falt: Iterable[str] | None = None) -> None:
    for namn, modell in EGENSKAP_NAMN.items():
        if falt is None or namn in falt:
            modell.objects.filter(arkivbildare=ab, valid_to__isnull=True, valid_from__lte=sista_dag).update(
                valid_to=sista_dag
            )


def _avsluta_arkiv(ab: Arkivbildare, arkiv_ider: list[str], sista_dag: datetime.date) -> None:
    for arkiv in Arkiv.objects.filter(arkivbildare=ab, arkiv_id__in=arkiv_ider):
        if arkiv.valid_to is None or arkiv.valid_to > sista_dag:
            arkiv.valid_to = sista_dag
            arkiv.save(update_fields=['valid_to'])


def _skapa_arkiv(ab: Arkivbildare, mallar: list[dict], forsta_dag: datetime.date) -> None:
    upptagna = {int(a.split('/')[-1]) for a in ab.arkiv.values_list('arkiv_id', flat=True) if a.split('/')[-1].isdigit()}
    for mall in mallar:
        nummer = mall['nummer']
        while nummer in upptagna:
            nummer += 1
        upptagna.add(nummer)
        Arkiv.objects.create(
            arkiv_id=arkiv_id(ab.aid, nummer),
            arkivbildare=ab,
            namn=mall['namn'],
            valid_from=forsta_dag,
            klassificeringsstruktur=mall['klassificeringsstruktur'],
            forteckningsplan=mall['forteckningsplan'],
        )


def _skapa_varden(ab: Arkivbildare, varden: dict, forsta_dag: datetime.date) -> None:
    for namn, varde in varden.items():
        if varde is not None:
            EGENSKAP_NAMN[namn].objects.create(arkivbildare=ab, varde=varde, valid_from=forsta_dag)


def _genomfor_ny(f: Andringsforslag, forsta_dag: datetime.date) -> None:
    if f.aid is None:
        raise GenomforandeFel('Ange aid innan förslaget genomförs.')
    if Arkivbildare.objects.filter(aid=f.aid).exists():
        raise GenomforandeFel(f'Aid {f.aid} finns redan.')
    if Arkivbildare.objects.filter(orgnr=f.orgnr).exists():
        raise GenomforandeFel(f'Organisationsnummer {f.orgnr} finns redan.')
    ab = Arkivbildare.objects.create(aid=f.aid, orgnr=f.orgnr, valid_from=forsta_dag)
    _skapa_varden(ab, f.detaljer['varden'], forsta_dag)
    _skapa_arkiv(ab, f.detaljer['arkiv'], forsta_dag)
    if f.detaljer.get('ekonomisk'):
        AnsvarigEnhet.objects.create(arkivbildare=ab)
    if f.ny_ansvarig_orgnr:
        ab.ansvarig = _ansvarig_enhet(f.ny_ansvarig_orgnr)
        ab.save(update_fields=['ansvarig'])


def _genomfor_andring(f: Andringsforslag, sista_dag: datetime.date, forsta_dag: datetime.date) -> None:
    ab = Arkivbildare.objects.get(aid=f.aid)
    andrade = f.detaljer.get('varden', {})
    _avsluta_oppna_varden(ab, sista_dag, andrade)
    _skapa_varden(ab, {falt: nytt for falt, (_, nytt) in andrade.items()}, forsta_dag)
    _avsluta_arkiv(ab, f.detaljer.get('stang_arkiv', []), sista_dag)
    _skapa_arkiv(ab, f.detaljer.get('nya_arkiv', []), forsta_dag)
    if f.detaljer.get('skapa_ansvarig_enhet') and not hasattr(ab, 'ansvarig_enhet'):
        AnsvarigEnhet.objects.create(arkivbildare=ab)


def _genomfor_upphor(f: Andringsforslag, sista_dag: datetime.date) -> None:
    ab = Arkivbildare.objects.get(aid=f.aid)
    ab.valid_to = sista_dag
    ab.save(update_fields=['valid_to'])
    _avsluta_oppna_varden(ab, sista_dag)
    _avsluta_arkiv(ab, f.detaljer.get('stang_arkiv', []), sista_dag)


def _genomfor_ansvarig(f: Andringsforslag) -> None:
    if not f.ny_ansvarig_orgnr:
        raise GenomforandeFel('Ange ny ansvarig (orgnr) innan förslaget genomförs.')
    ny = _ansvarig_enhet(f.ny_ansvarig_orgnr)
    Arkivbildare.objects.filter(aid__in=f.detaljer['arkivbildare'], ansvarig_id=f.detaljer['fran']).update(ansvarig=ny)


def _genomfor_ta_bort(f: Andringsforslag) -> None:
    enhet = AnsvarigEnhet.objects.filter(pk=f.aid).first()
    if enhet is None:
        return
    if enhet.ansvarar_for.exists():
        raise GenomforandeFel(
            f'Ansvarig enhet {f.aid} ansvarar fortfarande för {enhet.ansvarar_for.count()} arkivbildare. '
            'Flytta arkivansvaret först.'
        )
    enhet.delete()


@transaction.atomic
def genomfor(forslag: Andringsforslag) -> None:
    """Genomför ett förslag i registret. Kastar :class:`GenomforandeFel` om det inte går."""
    if forslag.status != Andringsforslag.Status.FORESLAGEN:
        raise GenomforandeFel('Förslaget är redan behandlat.')
    sista_dag = datetime.date(forslag.ar - 1, 12, 31)
    forsta_dag = datetime.date(forslag.ar, 1, 1)
    match forslag.typ:
        case Typ.NY:
            _genomfor_ny(forslag, forsta_dag)
        case Typ.ANDRING:
            _genomfor_andring(forslag, sista_dag, forsta_dag)
        case Typ.UPPHOR:
            _genomfor_upphor(forslag, sista_dag)
        case Typ.ANSVARIG:
            _genomfor_ansvarig(forslag)
        case Typ.TA_BORT_ANSVARIG_ENHET:
            _genomfor_ta_bort(forslag)
    forslag.status = Andringsforslag.Status.GENOMFORD
    forslag.genomford = timezone.now()
    forslag.save(update_fields=['status', 'genomford'])


def sortera_for_genomforande(forslag: Iterable[Andringsforslag]) -> list[Andringsforslag]:
    """Sortera förslag i den ordning de måste genomföras.

    Nya ekonomiska enheter skapas före nya enheter utan egen ekonomi, eftersom
    de senare behöver sin ansvariga enhet.
    """
    return sorted(
        forslag,
        key=lambda f: (f.ar, f.ordningstal, not (f.typ == Typ.NY and f.detaljer.get('ekonomisk')), f.pk or 0),
    )
