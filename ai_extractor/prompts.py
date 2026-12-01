"""Alle AI-prompts. Hier pas je de instructies voor het model aan."""

import json

from .config import PERSOONSVELDEN
from .feestdagen import feestdagen_hint
from .normalisatie import is_lege_waarde

BASISPROMPT = r"""
Je bent een nauwkeurige onderzoeker van historische Belgische
doodsprentjes en overlijdensberichten.

Onderzoek de volledige afbeelding en de meegeleverde OCR-tekst.
Begrijp de betekenis en context van de tekst. Je bent NIET beperkt
tot bepaalde woorden, vaste zinsconstructies of vooraf bepaalde
formuleringen.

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
        persoon noteer je het letterlijke tekstfragment in
        "bewijs_overlijden". Vind je geen letterlijk bewijs, dan
        is de persoon GEEN overledene: vermeld hem alleen in
        "kandidaten" met zijn rol. Twijfel je over WIE bij een
        overlijdenszin of bij een reeks datums hoort, kies dan
        niet blindelings een persoon: leg de twijfel in
        "onzekerheden" van wie het wel zou zijn. Een echtgenoot,
        ouder of kind dat louter ter vermelding staat ("weduwe
        van", "oudste zoon van") is GEEN overledene, tenzij hij
        of zij expliciet als overleden wordt genoemd ("wijlen").
        Zet de centrale persoon vooraan.
Stap 3. Bepaal pas daarna per overledene de voornaam, achternaam
        en de eigen geboorte- en overlijdensgegevens. Waar de
        tekst bij een persoon hoort, bepaal je aan de context
        (volgorde, aanhef, datums, plaatsen).

BELANGRIJKE REGELS

1. Bepaal eerst wie daadwerkelijk de overledene is.
2. Onderscheid de overledene van echtgenoten, ouders, kinderen,
   andere familieleden, drukkers en begrafenisondernemers.
3. Een naam in hoofdletters kan de naam van de overledene zijn.
   Gebruik de titel, grammaticale context en de rest van de tekst
   om dit te beoordelen.
4. Bepaal geboorte- en overlijdensdatum op basis van hun betekenis
   in de volledige context.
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
  "overledenen": [
    {
      "gekozen_overledene": null,
      "voornaam": null,
      "achternaam": null,
      "geboortedatum": null,
      "overlijdensdatum": null,
      "geboorteplaats": null,
      "overlijdensplaats": null,
      "bewijs_overlijden": null,
      "onzekerheden": []
    }
  ],
  "overleden": null,
  "onzekerheden": []
}

Veldbetekenissen:
- kandidaten: alle genoemde personen met hun rol (stap 1).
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


def maak_herstelprompt(resultaat, ocr_tekst, persoon_naam=None):
    """
    Maak een tweede prompt voor ontbrekende gegevens.

    'resultaat' is hier het resultaat van EÉN overledene; de prompt
    maakt dat expliciet zodat het model niet de gegevens van een
    andere overledene invult.
    """
    ontbrekend = [
        veld
        for veld in PERSOONSVELDEN
        if is_lege_waarde(resultaat.get(veld))
    ]

    # De rapidocr-velden horen niet in de prompt.
    zonder_ocr = {
        sleutel: waarde
        for sleutel, waarde in resultaat.items()
        if not sleutel.startswith("rapidocr")
    }

    wie = (
        f"over de overledene '{persoon_naam}'"
        if persoon_naam
        else "over de centrale overledene"
    )

    return (
        BASISPROMPT
        + f"""

DIT IS EEN TWEEDE, ONAFHANKELIJKE CONTROLE {wie.upper()}.

De eerste analyse heeft niet alle gegevens van deze persoon
kunnen bepalen. Onderzoek de bron opnieuw. Probeer de betekenis
en context zelfstandig opnieuw te interpreteren. Doorloop
opnieuw stap 1, 2 en 3.

Het resultaat hieronder betreft uitsluitend DEZE persoon. Vul de
ontbrekende velden alleen in met gegevens die volgens jou zeker
bij deze persoon horen. Gebruik nooit gegevens van een andere
overledene of familielid.

Velden die nog ontbreken:
{json.dumps(ontbrekend, ensure_ascii=False)}

Resultaat van de eerste analyse (één persoon):
{json.dumps(zonder_ocr, ensure_ascii=False)}

Volledige OCR-tekst:
{ocr_tekst}
{feestdagen_hint(ocr_tekst)}
Let vooral op de identiteit van {wie}. Namen van partners en
familieleden zijn niet automatisch de naam van de overledene.

Geef uitsluitend éénpersoons-JSON terug zonder "overledenen":
precies deze sleutels — gekozen_overledene, voornaam, achternaam,
geboortedatum, overlijdensdatum, geboorteplaats, overlijdensplaats,
bewijs_overlijden, onzekerheden — met de waarden van {wie}.
Vul een gegeven alleen in als de bron het ondersteunt.
"""
    )


def maak_gokprompt(resultaat, ocr_tekst, ontbrekend, persoon_naam=None):
    """Maak de laatste prompt: beste inschatting voor lege velden van één persoon."""
    zonder_ocr = {
        sleutel: waarde
        for sleutel, waarde in resultaat.items()
        if not sleutel.startswith("rapidocr")
        and sleutel not in ("gegokt_velden", "controle_nodig")
    }

    wie = (
        f"over de overledene '{persoon_naam}'"
        if persoon_naam
        else "over de centrale overledene"
    )

    return (
        BASISPROMPT
        + f"""

DIT IS DE LAATSTE RONDE: BESTE INSCHATTING {wie.upper()}.

Regel 10 (nooit gegevens verzinnen) geldt NIET meer voor de
onderstaande ontbrekende velden. Je hoeft er niet 100% zeker van
te zijn. Geef voor elk ontbrekend veld je meest waarschijnlijke
waarde op basis van de afbeelding, de OCR-tekst en de context.
Gebruik null alleen als er echt niets in de bron naar wijst.
Datums blijven in YYYY-MM-DD-formaat (bij een onbekende dag of
maand: geef je beste schatting en beschrijf de twijfel in
"onzekerheden").

Ontbrekende velden:
{json.dumps(ontbrekend, ensure_ascii=False)}

Resultaat tot nu toe (één persoon):
{json.dumps(zonder_ocr, ensure_ascii=False)}

Volledige OCR-tekst:
{ocr_tekst}
{feestdagen_hint(ocr_tekst)}
Het resultaat hieronder betreft uitsluitend {wie}. Vul nooit
gegevens van een andere overledene of familielid in. Namen van
partners en familieleden zijn niet automatisch de naam van de
overledene.

Geef uitsluitend éénpersoons-JSON terug zonder "overledenen":
precies deze sleutels — gekozen_overledene, voornaam, achternaam,
geboortedatum, overlijdensdatum, geboorteplaats, overlijdensplaats,
bewijs_overlijden, onzekerheden — met de (geschatte) waarden
van {wie}.
"""
    )