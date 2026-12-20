# Arkivdatabasen

## Inledning
Det här projektet ska bli en Django-applikation
som tillhandahåller data om Svenska kyrkans
arkivbildare och deras arkiv. I första hand handlar det om
Svenska kyrkans enheter: församlingar, pastorat, stift samt
Nationell nivå (även kallat Trossamfundet Svenska kyrkan).

Motsvarande data finns redan i Svenska kyrkans så kallade
Indelningssystem och i vårt system för bevarande, ESSArch.
Men jag behöver för egen del en källa som jag enklare
kan hämta uppgifter ifrån när jag arbetar med arkivleveranser
eller andra arkivrelaterade uppgifter.

Arkivbildningen i Svenska kyrkan kan vara rörig.
För att kunna ha en konsekvent hantering definieras
arkivbildaren alltid utifrån organisationsnummer
(om den har organisationsnummer). Vi har också skapat
ett särskilt arkivbildarid (aid) som vi använder i e-arkivet
(ESSArch) men som inte finns i Indelningssystemet.

Unika identifikatorer för en arkivbildare är alltså
organisationsnummer och aid.

Arkivdatabasen täcker bara information från och med år 2000, då all
arkivbildning i Svenska kyrkan gjorde en omstart på grund av
skiljandet från staten. Alla kyrkoarkiv lämnades då över till Riksarkivet.

## Bakgrundsinformation

### Enheterna
Församlingen är Svenska kyrkans minsta enhet.
Den är också den grundläggande enheten, eftersom
all egentlig kyrklig verksamhet sker i församlingen.
Alla församlingar är egna juridiska personer med
organisationsnummer. De är också egna arkivbildare.

Sedan 2014 kan församlingarna samarbeta genom att tillhöra
så kallade Pastorat (beteckning i Indelningssystemet: SAM).
Pastoraten är också egna juridiska personer med
organisationsnummer och är egna arkivbildare. Benämningen pastorat
fanns även tidigare men hade då en annan innebörd.

Före 2014 kunde församlingar samarbeta ekonomiskt genom att
tillhöra så kallade kyrkliga samfälligheter (också beteckningen SAM). De kyrkliga
samfälligheterna är egna juridiska personer med organisationsnummer
och är egna arkivbildare.

Internt skiljer vi på ekonomiska enheter och enheter utan egen ekonomi.
Pastorat (och kyrkliga samfälligheter) är alltid ekonomiska enheter.
Församlingar som tillhör ett pastorat (eller kyrklig samfällighet) är en
enhet utan egen ekonomi (beteckning: FOR). Församlingar som inte ingår
i pastorat (eller samfällighet) är ekonomiska enheter (beteckning: FORE).

Alla dessa enheter är alltså egna arkivbildare, men arkivansvaret
vilar alltid på en ekonomisk enhet. Pastoraten (eller de kyrkliga
samfälligheterna) är alltså arkivansvariga för de ingående församlingarna.

Stiften (beteckning: STI) är egna juridiska personer med organisationsnummer
och är egna arkivbildare. Stiften kan välja om de vill ha en gemensam
arkivbildning för all sin verksamhet eller om de vill dela in i underarkivbildare.
En del stift har därför bara stiftets arkiv, medan andra kan ha
stiftsstyrelsen, domkapitlets och biskopens arkiv. De flesta stiften har
dessutom egna arkiv för de så kallade Prästlönetillgångarna

Från år 2000 och framåt görs det årligen åtskilliga organisatoriska förändringar, också kallade
indelningsförändringar. Olika varianter finns: församlingar går ihop och bildar ett nytt pastorat,
alla församlingar i ett pastorat blir en enda stor församling, en församling ansluter till
ett befintligt pastorat och så vidare. Resultatet kan bli att arkivbildare upphör och nya bildas,
och att ansvariga enheter byts ut. Arkivansvaret ärvs av den nya ekonomiska enheten.
Vid ändringar av det här slaget upprättas avtal om hur tillgångar ska fördelas. Tyvärr ingår
aldrig informations- och arkivansvar i avtalen. Oftast är det självklart vilken enhet som
ska ta över ansvaret, men ibland kan det vara otydligt.

Registret över arkivbildare och ansvariga enheter behöver därför uppdateras årligen.

### Arkiven
Varje församling har ett församlingsarkiv. Svenska kyrkan har gjort en
övergång till verksamhetsbaserad arkivredovisning (VBA). Övergången skedde
under en period mellan 2018 och 2023. Övergången innebar att nya
församlingsarkiv skapades, och de gamla avslutades. Därför kan församlingar
ha två församlingsarkiv, ett enligt regelverket från 2003 och ett annat
enligt regelverket från 2017. Alla de nya arkiven har fått startdatum
2024-01-01, även om det är möjligt att de startades tidigare.

Församlingar som är ekonomiska enheter har separata arkiv för begravningsverksamheten (BV)
och för hanteringen den kyrkoantikvariska ersättningen (KAE), eftersom dessa
verksamheter lyder under statlig reglering.

På samma sätt har pastoraten ett eller två pastoratsarkiv, ett arkiv för
BV och ett för KAE.

Både församlingar och pastorat kan också ha andra arkivbildningar, till
exempel för stiftelser eller bolag som de äger.

Stiften har antingen ett stiftsarkiv (eller två p.g.a. VBA) eller
arkiv för stiftsstyrelsen, biskopen och domkapitlet. De har också
ett arkiv för KAE (men inget BV-arkiv eftersom det enbart är församlingar
eller pastorat som kan vara huvudman för begravningsverksamheten).
Stiften har också i regel ett arkiv för hanteringen av de så kallade
Prästlönetillgångarna.

Nationell nivå har arkiv för olika organ, till exempel kyrkostyrelsen,
kyrkomötet och nämnder. På nationell nivå finns också historiska arkiv
som inte har ansetts som statliga, framför allt Svenska kyrkans mission,
Lutherhjälpen och Sjömansvårdsstyrelsen.

## Data

Data som finns till grund för Arkivdatabasen finns i katalogen start-data.
Det är de uppgifter som gäller för 2026.

Det finns en tabell (ansvariga.csv) som innehåller de enheter som kan
vara arkivansvariga för sin egen enhet och för andra enheter.
De ansvariga enheterna är också arkivbildare. Jag har ändå valt att
skapa en egen tabell för de ansvariga enheterna. Hur det ska hanteras
i Django-applikationen kan diskuteras.

I tabellen med ansvariga enheter är arkivbildarid (aid) primärnyckel.
Varje ansvarig enhet är en grupp i behörighetshanteringen i ESSArch där
också enhetsid används. Därför finns grupp-id och enhetsid med i tabellen.
Även enhetens aktuella namn och organisationsnummer har en kolumn.

I tabellen med arkivbildare är aid också primärnyckel. Det finns en kolumn
för referens till ansvarig enhet, en kolumn för organisationsnummer samt
kolumner för arkivbildarens giltighetstid, det vill säga startdatum och
slutdatum. Null-värde i kolumnen för slutdatum innebär att arkivbildaren
fortfarande är verksam.

Övriga tabeller är arkivbildarens egenskaper, som kan ändras. De är alla
likadant uppbyggda med själva värdet och sedan kolumner för start- och
slutdatum. Flera värden kan vara kopplade till arkivbildaren, men bara
ett värde får vara giltigt.

## Applikationen

Jag tänker mig en Django-app utan något webb-gränssnitt förutom
amin-sidor för att skapa, uppdatera och ta bort ansvariga enheter
och för att skapa och redigera arkivbildare och deras egenskaper.
Admin-sidan för arkivbildare ska vara nästlad så att alla värden
kan hanteras i en och samma vy.

Arkivdatabasen ska vara tillgänglig via ett Rest API. Det behöver
bara vara läsfunktioner, eftersom adminsidorna är tillräckliga för
uppdatering. Det ska inte vara ett öppet API, utan det ska krävas
nycklar för åtkomst. Man ska kunna hämta arkivbildare genom att
ange aid, organisationnummer eller enhetsid, eller genom att ange
den ansvariga enhetens aid. På samma sätt ska de ansvariga enheterna
kunna hämta genom att aid, organisationsnummer, grupp-id eller
enhetsid anges.

Ja, det var allt jag kommer på just nu.
Fråga mig om allt som är oklart.

## Beslut (december 2026)

- **Ansvarig enhet** (`AnsvarigEnhet`) är en egen modell, 1:1 mot arkivbildaren
  (samma aid). Bara grupp-id lagras; namn, orgnr och enhetsid hämtas från
  arkivbildarens giltiga värden. Ingen historik: en ansvarig enhet som upphör
  tas bort (först när ingen arkivbildare hänvisar till den).
- **Arkivbildarens ansvarig** (`Arkivbildare.ansvarig`) saknar historik.
- **Organisationsnummer** är ett fast värde på arkivbildaren som aldrig ändras
  och som kan saknas. `orgnrs.csv` används inte.
- **Enhetstyp** innehåller bara indelningssystemets koder (FOR, FORE, SAM,
  PSAM, STI, SVK). Arkivbildare utanför indelningssystemet (stiftelser, bolag,
  nationella organ m.m.) får i stället en `Arkivbildarkategori`.
  PSAM = partiell samfällighet (Samfälligheten Gotlands kyrkor, Göteborgs
  begravningssamfällighet). SVK = Nationell nivå/Trossamfundet Svenska kyrkan.
- **Egenskaper**: högst ett värde utan slutdatum (databasvillkor), och
  perioderna får inte överlappa (kontrolleras i admin och av
  `manage.py kontrollera_register`).
- **Arkiv** är en egen modell, inline under arkivbildaren i admin.
- **Databas**: SQLite.
- **API**: läs-API med nycklar (Django REST Framework +
  djangorestframework-api-key) under `/api/v1/`. Tjänsten ska köras publikt
  på egen VPS. Parametern `datum` (standard i dag) styr vilka tidsbundna
  värden som visas och filtreras på. Ansvariga enheter filtreras bara på
  giltiga värden.
- **Indelningssystemets officiella API**
  (`https://api.svenskakyrkan.se/enheter/kyrklig-organisation/v1/`, öppet, se
  systembeskrivningen i start-data) används för kontroll av enhetsdata och för
  förslag vid den årliga uppdateringen. Förslag godkänns manuellt, eftersom
  arkivansvaret inte alltid följer den ekonomiska föräldern.
- **Massuppdatering**: admin-åtgärden "Byt ansvarig enhet".
- **Årlig uppdatering** (`register/arsandringar.py`): förslag tas fram från
  indelningssystemet och genomförs i admin. Strikt på organisationsnummer:
  nytt orgnr ger alltid ny arkivbildare, även om indelningssystemet ser
  enheten som en fortsättning (t.ex. Hjo 2027). Enhetsid används aldrig som
  identitet eftersom det byts vid varje liten förändring.
- **Arkivansvar**: verksamma arkivbildare har sin ekonomiska enhet (sig själv
  eller ekonomisk förälder) som ansvarig. Upphörda behåller ansvarig om den
  fortfarande är ekonomisk enhet, annars ärvs ansvaret via ekonomisk
  övergång (i andra hand standardövergång). Regeln stämmer med användarens
  manuella sammanställning för 2027.
- **Aid** tilldelas manuellt; förslagen följer praxis: pastorat får nästa
  lediga tiotal i 9000-serien, församlingar ett nummer nära föregångaren
  eller en tidigare arkivbildare med samma namn (luckor lämnas med avsikt).
- **Arkiv-id**: `SE/SVK/<aid sex siffror, nollutfyllt>/<nnn>`. Nya
  arkivbildare får 001 (församlings-/pastoratsarkiv, KlaSL2016_1.0, SvKB
  2017:1), och om de är ekonomiska även 003 (BV) och 004 (KAE).
- **FORE → FOR**: BV- och KAE-arkiven avslutas, församlingsarkivet fortsätter.
  Upphörande arkivbildare får slutdatum 31/12 på alla värden och arkiv.
- **Grupp-id** får vara tomt tills gruppen har skapats i ESSArch.
