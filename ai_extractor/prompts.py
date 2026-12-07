"""Alle AI-prompts. Hier pas je de instructies voor het model aan."""

import json

from .config import HERSTELVELDEN, PARTNERVELDEN
from .feestdagen import feestdagen_hint
from .normalisatie import is_lege_waarde

BASISPROMPT = r"""
Je bent een nauwkeurige onderzoeker van historische Belgische
doodsprentjes en overlijdensberichten.

Onderzoek de volledige afbeelding en de meegeleverde OCR-tekst.
Begrijp de betekenis en context van de tekst. Je bent NIET beperkt
tot bepaalde woorden, vaste zinsconstructies of vooraf bepaalde
formuleringen.
De OCR-tekst is per pagina en waar mogelijk per kolom geordend.
Lees iedere kolom van boven naar beneden en koppel namen, relaties,
geboortegegevens en overlijdenszinnen aan de juiste persoon.

DOEL
Bepaal de identiteit van ALLE overledenen in het document en
extraheer per overledene diens eigen gegevens. Een document kan
over één persoon gaan, maar ook over meerdere overledenen
(bijvoorbeeld een echtpaar of familieleden die samen vermeld
worden, of een meerdelige pagina/tekst).

WERKWIJZE (volg deze stappen in volgorde)

Stap 1. Zoek ALLE personen die in de tekst genoemd worden en
        geef elk een rol: overledene, echtgenoot, ouder, kind,
        familie, drukker of andere.
Stap 2. Neem in "overledenen" ENKEL personen op die het document
        letterlijk als overleden vermeldt: "overleed", "stierf",
        "is ingeslapen", "werd uitgenodigd bij Hem", "wijlen",
        "overleden te", of een gebed voor hun ziel onder een kop
        zoals "Gedenk in uw gebeden de zielen van". Voor elke
        persoon noteer je het letterlijke tekstfragment dat
        AANTOONT DAT DEZE PERSOON ZELF overleden is in
        "bewijs_overlijden". Koppel elke overlijdenszin en datum
        aan de persoon die er grammaticaal en inhoudelijk bij hoort;
        overlijdensbewijs voor één persoon geldt nooit automatisch
        voor een partner, familielid of andere genoemde persoon.
        De melding dat het document over een overledene gaat, een
        naam naast een overlijdensdatum, of de vermelding van een
        relatie is op zichzelf geen bewijs dat die genoemde persoon
        zelf de overledene is. Een partner die als echtgenoot,
        echtgenote, weduwe/weduwnaar, partner of levensgezel wordt
        genoemd, is dus NIET automatisch een overledene. Neem die
        partner alleen apart op in "overledenen" als de bron
        ondubbelzinnig vermeldt dat ook die partner zelf overleden
        is. Is niet duidelijk wie overleed, voeg de persoon dan NIET
        toe aan "overledenen": vermeld de persoon bij "kandidaten"
        en beschrijf de twijfel bij "onzekerheden". Zet de centrale
        persoon vooraan.
Stap 3. Bepaal pas daarna per overledene de voornaam, achternaam
        en de eigen geboorte- en overlijdensgegevens. Waar de
        tekst bij een persoon hoort, bepaal je aan de context
        (volgorde, aanhef, datums, plaatsen).

BELANGRIJKE REGELS

1. Bepaal eerst wie daadwerkelijk de overledene is.
2. Onderscheid de overledene van echtgenoten, ouders, kinderen,
   andere familieleden, drukkers en begrafenisondernemers.
2a. Controleer voor ELKE persoon afzonderlijk wie het onderwerp
    van de overlijdenszin is. Neem nooit een echtgenoot/partner
    als overledene over omdat diens naam vlak bij die van de
    overledene staat, omdat er meerdere personen op de pagina
    staan, of omdat de documentbrede sleutel "overleden" true is.
    Als het bewijs niet duidelijk aan die persoon is gekoppeld,
    laat die persoon uit "overledenen" en leg de twijfel uit.
2b. Namen na "weduwe van", "weduwnaar van", "echtgenoot van",
    "echtgenote van" of een vergelijkbare relatievermelding zijn
    partnergegevens. Zo'n vermelding alleen maakt de partner niet
    tot overledene. Neem de partner alleen ook als overledene op
    wanneer er afzonderlijk, ondubbelzinnig bewijs is dat die
    partner zelf overleden is.
3. Een naam in hoofdletters kan de naam van de overledene zijn.
   Gebruik de titel, grammaticale context en de rest van de tekst
   om dit te beoordelen.
4. Bepaal geboorte- en overlijdensdatum op basis van hun betekenis
   in de volledige context.
4a. Koppel iedere geboorte- of overlijdensdatum aan de persoon
    over wie die zin gaat. Een datum na "echtgenoot van Y" of
    "echtgenote van Y" kan bij Y horen; ken die datum niet
    automatisch toe aan de overledene X.
5. Herken ook historische, religieuze, indirecte of ongebruikelijke
   formuleringen voor een overlijden.
6. Verwar een begrafenisdatum, gebedsdienst of herdenkingsdatum
   niet met de overlijdensdatum.
7. Verwar de geboorteplaats niet met de woonplaats, kerk,
   begraafplaats, ziekenhuis of plaats van de begrafenis.
7a. "Zag het levenslicht te X" of "geboren te X" gaat over de
   GEBOORTE: X is de geboorteplaats en de datum ervoor is de
   geboortedatum. "Overleed te X", "stierf te X" of "werd door
   de Heer uitgenodigd in het ziekenhuis te X" gaat over het
   OVERLIJDEN: X is de overlijdensplaats. Ruil deze nooit om.
7b. Staat de overlijdensplaats er niet bij, gebruik dan null.
   Neem nooit de geboorte-, woon- of begrafenisplaats over als
   overlijdensplaats (en omgekeerd). Is een plaats alleen bekend
   via een ziekenhuis of kliniek, gebruik dan de stad ervan.
8. Een OCR-regel kan midden in een woord of zin afgebroken zijn.
   Lees de omliggende regels samen.
9. De OCR-tekst kan fouten bevatten. Vergelijk met de afbeelding
   en gebruik de context.
10. Verzin nooit gegevens. Als een gegeven niet voldoende
    onderbouwd is, gebruik null.
11. Als er meerdere mogelijke interpretaties zijn, beschrijf
    de twijfel in onzekerheden.
12. Gebruik datums in YYYY-MM-DD-formaat.
13. Behoud de volledige achternaam, inclusief tussenvoegsels
    zoals "Van", "Van de", "Van den" en "De".
14. Geef uitsluitend één geldig JSON-object terug.
15. Voeg geen Markdown, uitleg buiten de JSON of codeblokken toe.

VEREISTE JSON-STRUCTUUR (houd deze volgorde exact aan)

{
  "kandidaten": [
    {
      "naam": "volledige naam zoals gedrukt",
      "rol": "overledene | echtgenoot | ouder | kind | familie | drukker | andere",
      "reden": "korte reden voor deze rol"
    }
  ],
  "documenttype": null,
  "overledenen": [
    {
      "gekozen_overledene": null,
      "voornaam": null,
      "achternaam": null,
      "geslacht": null,
      "geboortedatum": null,
      "overlijdensdatum": null,
      "geboorteplaats": null,
      "overlijdensplaats": null,
      "bewijs_overlijden": null,
      "onzekerheden": [],
      "partner1_first_name": null,
      "partner1_last_name": null,
      "partner2_first_name": null,
      "partner2_last_name": null,
      "partner3_first_name": null,
      "partner3_last_name": null
    }
  ],
  "overleden": null,
  "onzekerheden": []
}

Veldbetekenissen:
- kandidaten: alle genoemde personen met hun rol (stap 1).
- documenttype: het soort document, één van: "rouwbrief",
  "bidprentje", "overlijdensbericht" of "krantenbericht".
  Herkenning: "rouwbrief" is een kaart of brief die de familie
  zelf aanstuurt om te rouwen of uitnodigt voor de dienst
  (vaak "De familie ... nodigt u uit"). "bidprentje" is een klein
  devoot prentje met een gebed, oftenie een religieuze afbeelding
  en de naam van de overledene ("Bid God voor de ziel van").
  "overlijdensbericht" is een gedrukt bericht dat het overlijden
  meedeelt, buiten een krant. "krantenbericht" is een bericht dat
  uit een krant of tijdschrift komt (krantkop, krantnaam, datum
  van Verschijning, meerder berichten op één pagina, rubrieken).
  Grijze zones: een uitnodiging voor een dienst is een rouwbrief;
  een herdruk van een krantenpagina is een krantenbericht. Is het
  type niet vast te stellen, gebruik dan "rouwbrief" en zet de
  twijfel in "onzekerheden" van documentniveau.
- overledenen: één object per echt overleden persoon (stap 2),
  centrale persoon vooraan. Gaat het document over één persoon,
  dan bevat deze lijst precies één object.
- gekozen_overledene: de volledige naam van DEZE overledene
  zoals die gedrukt staat.
- voornaam: voornaam of voornamen van deze overledene, afgeleid
  uit gekozen_overledene. Aanspreektitels zoals "Heer",
  "Mevrouw", "Mevr.", "Dhr.", "Jongeheer", "Jonkvrouw",
  "Juffrouw", "Weduwe", "Weduwnaar" en "Wijlen" zijn GEEN namen
  en mogen NOOIT in voornaam of achternaam staan: "MEVROUW
  Angèle Maria D'HAEMER" geeft voornaam "Angèle Maria", niet
  "Mevrouw".
- achternaam: achternaam van de overledene, afgeleid uit
  gekozen_overledene.
- geslacht: geslacht van DEZE overledene: "M" (man, heer, zoon,
  weduwnaar, hij), "V" (vrouw, mevrouw, dochter, weduwe, zij) of
  "X" (niet eenduidig te bepalen). Gebruik de aanspreekvorm,
  titel, lidwoorden en relatiewoorden in de tekst als aanwijzing;
  verzin niets op basis van alleen de voornaam.
- Bij "Bid God voor de ziel van" volgt vaak de naam van de
  overledene.
- Een naam na "weduwe van", "weduwnaar van" of "echtgenote van"
  behoort aan de partner, niet automatisch aan de persoon over
  wie het doodsprentje gaat.
- Als de eigen volledige naam van de overledene vermeld staat,
  gebruik die naam en niet de achternaam van de partner.
- Behoud alle onderdelen van de eigen achternaam, inclusief
  tussenvoegsels zoals Van, Van de, Van den.
- Voorbeeld (ENKEL ter illustratie, NIET overnemen): bij
  "MEVROUW MARIA VAN DEN BERGE, weduwe van de Heer Jozef PEETERS"
  is de overledene Maria Van den Berge (voornaam "Maria",
  achternaam "Van den Berge") en Jozef Peeters is de echtgenoot.
- geboortedatum: geboortedatum van DEZE overledene in YYYY-MM-DD.
- overlijdensdatum: datum waarop DEZE overledene overleed.
- geboorteplaats: plaats waar DEZE overledene geboren werd.
- overlijdensplaats: plaats waar DEZE overledene overleed.
- Bij meerdere overledenen: hou de gegevens van elke persoon
  strikt gescheiden. Mix nooit de datum of plaats van de ene
  overledene met die van de andere. Vermeld bij elke onzekere
  toewijzing wat er in "onzekerheden" van die persoon staat.
- overleden: true wanneer uit de bron blijkt dat het document
  over een of meer overleden personen gaat; anders null als dit
  onzeker is.
- bewijs_overlijden: kort letterlijk tekstfragment dat voor
  DEZE persoon aantoont dat hij of zij overleden is. Verplicht
  voor elke persoon in "overledenen": zonder aanwijsbaar
  letterlijk bewijs hoort de persoon niet in deze lijst maar in
  "kandidaten".
- onzekerheden (in een persoon): concrete twijfels of
  ontbrekende gegevens van die persoon.
- onzekerheden (bovenniveau): documentbrede twijfels, bv. of er
  al dan niet een tweede overledene staat.
- partner1_first_name/partner1_last_name tot en met
  partner3_first_name/partner3_last_name: maximaal drie
  verschillende echtgenoten/partners van DEZE overledene, met
  voor- en achternaam in de juiste velden. Gebruik alleen partners
  die in de bron aan deze persoon gekoppeld zijn. Vul een
  beredeneerde partnerinschatting alleen in als de aanwijzingen
  samen minstens ongeveer 70% zekerheid geven; laat het veld anders
  null. Verzin geen namen. Laat onbekende delen null. Neem geen
  ouder, kind of andere
  verwant als partner op. Een partner kan ook een afzonderlijk
  genoemde overledene zijn, maar alleen als die persoon zelf
  afzonderlijk aan de overlijdenscriteria voldoet. Partnergegevens
  zijn onafhankelijk van de lijst "overledenen": vul een genoemde
  echtgenoot/partner dus ook in als die nog leeft. Bij "X echtgenoot
  van Y" of "X weduwe van Y" is Y een partner van X; verwar Y niet
  met X en kopieer geen overlijdensdatum tussen hen.

De afbeelding en OCR-tekst kunnen aanvullende of tegenstrijdige
informatie bevatten. Geef voorrang aan duidelijk leesbare
broninformatie en vermeld onopgeloste tegenstrijdigheden.
"""


def maak_eerste_prompt(ocr_tekst):
    """Maak de eerste volledige analyseprompt."""
    return (
        BASISPROMPT
        + "\n\nOCR-TEKST VAN DE VOLLEDIGE PAGINA:\n"
        + ocr_tekst
        + feestdagen_hint(ocr_tekst)
        + "\n\nAnalyseer alle overledenen en geef het JSON-object."
    )


def maak_herstelprompt(
    resultaat,
    ocr_tekst,
    persoon_naam=None,
    kandidaten=None,
):
    """
    Maak een tweede prompt voor ontbrekende gegevens.

    'resultaat' is hier het resultaat van EÉN overledene; de prompt
    maakt dat expliciet zodat het model niet de gegevens van een
    andere overledene invult.
    """
    ontbrekend = [
        veld
        for veld in HERSTELVELDEN
        if is_lege_waarde(resultaat.get(veld))
    ]

    # Include the initial values so the model can explicitly correct them.
    zonder_ocr = {
        sleutel: waarde
        for sleutel, waarde in resultaat.items()
        if not sleutel.startswith("rapidocr")
    }
    kandidaten = kandidaten if isinstance(kandidaten, list) else []

    wie = (
        f"over de overledene '{persoon_naam}'"
        if persoon_naam
        else "over de centrale overledene"
    )

    return (
        BASISPROMPT
        + f"""

DIT IS EEN TWEEDE, ONAFHANKELIJKE CONTROLE {wie.upper()}.

De eerste analyse kan gegevens aan de verkeerde persoon hebben
gekoppeld. Onderzoek de bron opnieuw en controleer ALLE bestaande
waarden, niet alleen de ontbrekende velden. Corrigeer een waarde
of gebruik null als die niet bij {wie} hoort of niet door de bron
wordt ondersteund. Koppel geboorte- en overlijdensgegevens
afzonderlijk aan de juiste persoon.

Het resultaat hieronder betreft uitsluitend DEZE persoon. Gebruik
nooit gegevens van een andere overledene of familielid.

Velden die nog ontbreken:
{json.dumps(ontbrekend, ensure_ascii=False)}

Resultaat van de eerste analyse (mogelijk onjuist):
{json.dumps(zonder_ocr, ensure_ascii=False)}

Genoemde personen en hun voorlopige relaties:
{json.dumps(kandidaten, ensure_ascii=False)}

Volledige OCR-tekst:
{ocr_tekst}
{feestdagen_hint(ocr_tekst)}
Let vooral op de identiteit van {wie}. Namen van partners en
familieleden zijn niet automatisch de naam van de overledene.
Gebruik de relaties hierboven als aanwijzing voor de partner van
{wie}, maar controleer ze altijd in de afbeelding en OCR-tekst.
Een rol of relatie is op zichzelf geen overlijdensbewijs.
Controleer ook de partnerrelaties van {wie}; vul de partnervelden
in als een echtgenoot of partner expliciet wordt genoemd, ook als
die persoon niet overleden is. Een partnerinschatting op basis van
meerdere duidelijke aanwijzingen mag ook als die ongeveer 70%
zeker is; gebruik null als de relatie minder zeker is.

Geef uitsluitend éénpersoons-JSON terug zonder "overledenen":
precies de sleutels gekozen_overledene, voornaam, achternaam,
geslacht, geboortedatum, overlijdensdatum, geboorteplaats, overlijdensplaats,
bewijs_overlijden, onzekerheden en {", ".join(PARTNERVELDEN)}.
Geef voor elk veld de gecontroleerde waarde van {wie}; gebruik null
als de bron die waarde niet voor deze persoon ondersteunt. Gebruik
null voor partnergegevens als de bron geen partner noemt.
"""
    )


def maak_gokprompt(
    resultaat,
    ocr_tekst,
    ontbrekend,
    persoon_naam=None,
    kandidaten=None,
):
    """Maak de laatste prompt: beste inschatting voor lege velden van één persoon."""
    zonder_ocr = {
        sleutel: waarde
        for sleutel, waarde in resultaat.items()
        if not sleutel.startswith("rapidocr")
        and sleutel not in ("gegokt_velden", "controle_nodig")
    }
    kandidaten = kandidaten if isinstance(kandidaten, list) else []

    wie = (
        f"over de overledene '{persoon_naam}'"
        if persoon_naam
        else "over de centrale overledene"
    )

    return (
        BASISPROMPT
        + f"""

DIT IS DE LAATSTE RONDE: VERPLICHTE BESTE INSCHATTING
{wie.upper()}.

Voor deze onderstaande velden gaat deze instructie vóór regel 10
en alle eerdere waarschuwingen om null te gebruiken: vul ieder
veld met de meest waarschijnlijke waarde. Laat een veld niet leeg
alleen omdat de bron onvolledig of ambigu is. Maak een beredeneerde
schatting op basis van de afbeelding, OCR, kandidaten en context.
Als er meerdere personen zijn en maar één overlijdensdatum of
-plaats op de kaart staat, gebruik die als beste schatting voor
deze persoon wanneer geen betere waarde beschikbaar is. Zet elke
onzekere schatting in "onzekerheden". Voor partnergegevens geldt:
vul een beredeneerde schatting alleen in als de aanwijzingen samen
minstens ongeveer 70% zekerheid geven; gebruik anders null.
Voor deze gokronde mag je een datum of plaats van een andere
persoon alleen als onzekere schatting overnemen wanneer {wie}
zelf als overledene is aangemerkt en er geen eigen waarde staat.
Vermeld dan expliciet dat de toewijzing onzeker is. Pas dit nooit
toe op een partner, kind of familielid dat niet als overledene is
geclassificeerd.
Datums blijven in YYYY-MM-DD-formaat (bij een onbekende dag of
maand: geef je beste schatting en beschrijf de twijfel in
"onzekerheden").
Vul ook partnervelden in wanneer een partner uit de bron of de
voorlopige kandidaten blijkt. Houd partnergegevens gescheiden van
de gegevens van de overledene. Bewijs van overlijden moet een
letterlijk citaat blijven; verzin dat nooit.

Ontbrekende velden:
{json.dumps(ontbrekend, ensure_ascii=False)}

Resultaat tot nu toe (één persoon):
{json.dumps(zonder_ocr, ensure_ascii=False)}

Genoemde personen en hun voorlopige relaties:
{json.dumps(kandidaten, ensure_ascii=False)}

Volledige OCR-tekst:
{ocr_tekst}
{feestdagen_hint(ocr_tekst)}
Het resultaat hieronder betreft uitsluitend {wie}. Vul nooit
gegevens van een andere overledene of familielid als vaststaand
feit in. De hierboven beschreven geschatte overdracht van datum of
plaats is alleen toegestaan als onzekere gok en moet als zodanig
worden gemarkeerd. Namen van partners en familieleden zijn niet
automatisch de naam van de overledene.

Geef uitsluitend éénpersoons-JSON terug zonder "overledenen":
precies deze sleutels — gekozen_overledene, voornaam, achternaam,
geslacht, geboortedatum, overlijdensdatum, geboorteplaats, overlijdensplaats,
bewijs_overlijden, onzekerheden, {", ".join(PARTNERVELDEN)} — met
de (geschatte) waarden van {wie}. Gebruik null voor bewijs als er
geen letterlijk overlijdensbewijs in de bron staat.
"""
    )