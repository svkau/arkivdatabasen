"""Admin för registret.

Arkivbildaren redigeras i en samlad vy där ansvarig enhet, alla tidsbundna
egenskaper och arkiven ligger som inlines.
"""

from __future__ import annotations

import datetime
import json

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.db.models import Count, F
from django.http import HttpRequest
from django.template.response import TemplateResponse
from django.utils.html import format_html

from . import arsandringar

from .models import (
    EGENSKAPER,
    Andringsforslag,
    AnsvarigEnhet,
    Arkiv,
    Arkivbildare,
    Arkivbildarkategori,
    Egenskap,
    Enhetstyp,
    giltig_pa_q,
    hitta_overlapp,
)


class EgenskapForm(forms.ModelForm):
    """Formulär för en egenskapsrad.

    Villkoret "högst ett värde utan slutdatum" kontrolleras inte per rad mot
    databasen, eftersom den gamla raden där fortfarande kan vara öppen när
    den avslutas i samma sparning. ``EgenskapFormSet`` kontrollerar i stället
    alla rader tillsammans, och formsetet sparar ändrade rader före nya.
    """

    def _get_validation_exclusions(self) -> set[str]:
        return {*super()._get_validation_exclusions(), 'arkivbildare'}


class EgenskapFormSet(forms.BaseInlineFormSet):
    """Formset som kontrollerar att giltighetsperioderna inte överlappar.

    Kontrollen görs på formulärdata, så att man i samma sparning kan sätta
    slutdatum på ett gammalt värde och lägga till ett nytt.
    """

    def clean(self) -> None:
        super().clean()
        perioder = []
        for form in self.forms:
            if not hasattr(form, 'cleaned_data') or not form.cleaned_data:
                continue
            if self.can_delete and self._should_delete_form(form):
                continue
            fran = form.cleaned_data.get('valid_from')
            if fran is None:
                continue
            perioder.append((fran, form.cleaned_data.get('valid_to')))

        if sum(1 for _, till in perioder if till is None) > 1:
            raise ValidationError('Högst ett värde får sakna slutdatum.')
        if not self.model.tillat_overlapp and (overlapp := hitta_overlapp(perioder)):
            i, j = overlapp[0]
            raise ValidationError(
                'Giltighetsperioderna %(a)s och %(b)s överlappar.',
                params={'a': _period(*perioder[i]), 'b': _period(*perioder[j])},
            )


def _period(fran: datetime.date, till: datetime.date | None) -> str:
    return f'{fran.isoformat()}–{till.isoformat() if till else ""}'


def egenskap_inline(modell: type[Egenskap]) -> type[admin.TabularInline]:
    """Skapa en tabulär inline för en egenskapsmodell."""
    return type(
        f'{modell.__name__}Inline',
        (admin.TabularInline,),
        {
            'model': modell,
            'form': EgenskapForm,
            'formset': EgenskapFormSet,
            'extra': 0,
            'fields': ('varde', 'valid_from', 'valid_to'),
            'ordering': ('valid_from',),
        },
    )


class AnsvarigEnhetInline(admin.StackedInline):
    model = AnsvarigEnhet
    fk_name = 'arkivbildare'
    extra = 0
    max_num = 1
    verbose_name = 'ansvarig enhet (enheten kan vara arkivansvarig)'
    verbose_name_plural = 'ansvarig enhet (enheten kan vara arkivansvarig)'


class ArkivInline(admin.TabularInline):
    model = Arkiv
    extra = 0
    fields = ('arkiv_id', 'namn', 'valid_from', 'valid_to', 'klassificeringsstruktur', 'forteckningsplan')
    ordering = ('arkiv_id',)


class VerksamFilter(admin.SimpleListFilter):
    title = 'verksam i dag'
    parameter_name = 'verksam'

    def lookups(self, request, model_admin):
        return (('ja', 'Ja'), ('nej', 'Nej'))

    def queryset(self, request, queryset):
        idag = giltig_pa_q(datetime.date.today())
        if self.value() == 'ja':
            return queryset.filter(idag)
        if self.value() == 'nej':
            return queryset.exclude(idag)
        return queryset


class EnhetstypFilter(admin.SimpleListFilter):
    title = 'enhetstyp i dag'
    parameter_name = 'enhetstyp'

    def lookups(self, request, model_admin):
        return [*Enhetstyp.choices, ('ingen', 'Ingen enhetstyp')]

    def queryset(self, request, queryset):
        if self.value() == 'ingen':
            return queryset.filter(aktuell_enhetstyp__isnull=True)
        if self.value():
            return queryset.filter(aktuell_enhetstyp=self.value())
        return queryset


class SaknarAnsvarigFilter(admin.SimpleListFilter):
    title = 'ansvarig enhet'
    parameter_name = 'har_ansvarig'

    def lookups(self, request, model_admin):
        return (('nej', 'Saknas'), ('egen', 'Är själv ansvarig'))

    def queryset(self, request, queryset):
        if self.value() == 'nej':
            return queryset.filter(ansvarig__isnull=True)
        if self.value() == 'egen':
            return queryset.filter(ansvarig_id=F('aid'))
        return queryset


class BytAnsvarigForm(forms.Form):
    ansvarig = forms.ModelChoiceField(
        queryset=AnsvarigEnhet.objects.med_aktuella_varden().order_by('arkivbildare'),
        label='Ny ansvarig enhet',
    )


@admin.register(Arkivbildare)
class ArkivbildareAdmin(admin.ModelAdmin):
    list_display = (
        'aid',
        'aktuellt_namn_kolumn',
        'orgnr',
        'aktuellt_enhetsid_kolumn',
        'aktuell_enhetstyp_kolumn',
        'ansvarig_id',
        'valid_from',
        'valid_to',
    )
    list_filter = (VerksamFilter, EnhetstypFilter, SaknarAnsvarigFilter, 'kategori')
    search_fields = ('=aid', '=orgnr', 'namn_set__varde', '=enhetsid_set__varde')
    search_help_text = 'Sök på aid, organisationsnummer, enhetsid eller namn (även tidigare namn).'
    autocomplete_fields = ('ansvarig',)
    fields = ('aid', 'orgnr', 'ansvarig', 'kategori', 'valid_from', 'valid_to')
    inlines = [AnsvarigEnhetInline, *(egenskap_inline(m) for m in EGENSKAPER), ArkivInline]
    actions = ['byt_ansvarig']
    list_per_page = 100

    def get_queryset(self, request: HttpRequest):
        return super().get_queryset(request).med_aktuella_varden()

    def get_readonly_fields(self, request, obj=None):
        # aid är primärnyckel och ska inte ändras efter att arkivbildaren skapats.
        return ('aid',) if obj else ()

    @admin.display(description='namn', ordering='aktuellt_namn')
    def aktuellt_namn_kolumn(self, obj: Arkivbildare) -> str | None:
        return obj.aktuellt_namn

    @admin.display(description='enhetsid', ordering='aktuellt_enhetsid')
    def aktuellt_enhetsid_kolumn(self, obj: Arkivbildare) -> int | None:
        return obj.aktuellt_enhetsid

    @admin.display(description='enhetstyp', ordering='aktuell_enhetstyp')
    def aktuell_enhetstyp_kolumn(self, obj: Arkivbildare) -> str | None:
        return obj.aktuell_enhetstyp

    @admin.action(description='Byt ansvarig enhet för markerade arkivbildare')
    def byt_ansvarig(self, request: HttpRequest, queryset):
        if 'verkstall' in request.POST:
            form = BytAnsvarigForm(request.POST)
            if form.is_valid():
                ny = form.cleaned_data['ansvarig']
                andrade = 0
                for ab in queryset:
                    if ab.ansvarig_id == ny.pk:
                        continue
                    gammal = ab.ansvarig_id
                    ab.ansvarig = ny
                    ab.save(update_fields=['ansvarig'])
                    self.log_change(request, ab, f'Ansvarig enhet ändrad från {gammal} till {ny.pk}.')
                    andrade += 1
                self.message_user(
                    request, f'Ansvarig enhet ändrad till {ny} för {andrade} arkivbildare.', messages.SUCCESS
                )
                return None
        else:
            form = BytAnsvarigForm()

        context = {
            **self.admin_site.each_context(request),
            'title': 'Byt ansvarig enhet',
            'opts': self.model._meta,
            'arkivbildare': queryset,
            'form': form,
            'action_checkbox_name': admin.helpers.ACTION_CHECKBOX_NAME,
        }
        return TemplateResponse(request, 'admin/register/arkivbildare/byt_ansvarig.html', context)


@admin.register(AnsvarigEnhet)
class AnsvarigEnhetAdmin(admin.ModelAdmin):
    list_display = ('aid', 'namn', 'orgnr', 'enhetsid', 'grupp_id', 'antal_arkivbildare')
    search_fields = ('=arkivbildare__aid', '=arkivbildare__orgnr', '=grupp_id', 'arkivbildare__namn_set__varde',
                     '=arkivbildare__enhetsid_set__varde')
    search_help_text = 'Sök på aid, organisationsnummer, grupp-id, enhetsid eller namn.'
    list_filter = (('grupp_id', admin.EmptyFieldListFilter),)
    autocomplete_fields = ('arkivbildare',)
    ordering = ('arkivbildare',)
    list_per_page = 100

    def get_queryset(self, request: HttpRequest):
        return (
            super()
            .get_queryset(request)
            .select_related('arkivbildare')
            .med_aktuella_varden()
            .annotate(antal=Count('ansvarar_for', distinct=True))
        )

    @admin.display(description='aid', ordering='arkivbildare')
    def aid(self, obj: AnsvarigEnhet) -> int:
        return obj.arkivbildare_id

    @admin.display(description='antal arkivbildare', ordering='antal')
    def antal_arkivbildare(self, obj: AnsvarigEnhet) -> int:
        return obj.antal


@admin.register(Arkiv)
class ArkivAdmin(admin.ModelAdmin):
    list_display = ('arkiv_id', 'namn', 'arkivbildare_id', 'valid_from', 'valid_to', 'klassificeringsstruktur')
    list_filter = ('klassificeringsstruktur', 'forteckningsplan')
    search_fields = ('arkiv_id', 'namn', '=arkivbildare__aid')
    autocomplete_fields = ('arkivbildare',)
    list_per_page = 100


@admin.register(Arkivbildarkategori)
class ArkivbildarkategoriAdmin(admin.ModelAdmin):
    list_display = ('namn', 'beskrivning')
    search_fields = ('namn',)


class HarAnmarkningFilter(admin.SimpleListFilter):
    title = 'anmärkning'
    parameter_name = 'anmarkning'

    def lookups(self, request, model_admin):
        return (('ja', 'Har anmärkning'), ('nej', 'Utan anmärkning'))

    def queryset(self, request, queryset):
        if self.value() == 'ja':
            return queryset.exclude(anmarkning='')
        if self.value() == 'nej':
            return queryset.filter(anmarkning='')
        return queryset


@admin.register(Andringsforslag)
class AndringsforslagAdmin(admin.ModelAdmin):
    """Granskning och genomförande av årliga ändringsförslag."""

    list_display = ('id', 'ar', 'typ', 'status', 'aid', 'namn', 'beskrivning', 'ny_ansvarig_orgnr', 'har_anmarkning')
    list_display_links = ('id', 'namn')
    list_filter = ('ar', 'status', 'typ', HarAnmarkningFilter)
    search_fields = ('namn', 'orgnr', '=aid', 'beskrivning')
    actions = ['genomfor_markerade', 'avvisa_markerade']
    list_per_page = 200
    readonly_fields = ('ar', 'typ', 'status', 'orgnr', 'namn', 'beskrivning', 'detaljer_formaterade', 'skapad',
                       'genomford')
    fields = ('ar', 'typ', 'status', 'aid', 'orgnr', 'namn', 'ny_ansvarig_orgnr', 'beskrivning', 'anmarkning',
              'detaljer_formaterade', 'skapad', 'genomford')

    def get_ordering(self, request):
        return ('ar', 'typ', 'id')

    def has_add_permission(self, request) -> bool:
        return False

    def get_readonly_fields(self, request, obj=None):
        last = list(self.readonly_fields)
        if obj is None or obj.status != Andringsforslag.Status.FORESLAGEN:
            return [*last, 'aid', 'ny_ansvarig_orgnr', 'anmarkning']
        if obj.typ != Andringsforslag.Typ.NY:
            last.append('aid')
        if obj.typ not in (Andringsforslag.Typ.NY, Andringsforslag.Typ.ANSVARIG):
            last.append('ny_ansvarig_orgnr')
        return last

    @admin.display(description='anm.', boolean=True)
    def har_anmarkning(self, obj: Andringsforslag) -> bool:
        return bool(obj.anmarkning)

    @admin.display(description='detaljer')
    def detaljer_formaterade(self, obj: Andringsforslag) -> str:
        return format_html('<pre>{}</pre>', json.dumps(obj.detaljer, ensure_ascii=False, indent=2))

    @admin.action(description='Genomför markerade förslag')
    def genomfor_markerade(self, request: HttpRequest, queryset):
        forslag = arsandringar.sortera_for_genomforande(
            queryset.filter(status=Andringsforslag.Status.FORESLAGEN)
        )
        genomforda = 0
        for f in forslag:
            try:
                arsandringar.genomfor(f)
            except arsandringar.GenomforandeFel as fel:
                self.message_user(
                    request,
                    f'Förslag {f.pk} ({f}) kunde inte genomföras: {fel} '
                    f'{genomforda} förslag genomfördes före felet; övriga är orörda.',
                    messages.ERROR,
                )
                return
            self.log_change(request, f, 'Genomfört.')
            genomforda += 1
        self.message_user(request, f'{genomforda} förslag genomfördes.', messages.SUCCESS)

    @admin.action(description='Avvisa markerade förslag')
    def avvisa_markerade(self, request: HttpRequest, queryset):
        antal = queryset.filter(status=Andringsforslag.Status.FORESLAGEN).update(
            status=Andringsforslag.Status.AVVISAD
        )
        self.message_user(request, f'{antal} förslag avvisades.', messages.SUCCESS)
