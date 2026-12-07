"""Opschonen en valideren van resultaten (geen interpretatie)."""

from datetime import date

from .config import (
    DOCUMENTTYPE_SYNONYMEN,
    GESLACHT_SYNONYMEN,
    PARTNERVELDEN,
    PER_PERSOON_VELDEN,
    PERSOONSVELDEN,
)


def herstel_tekst_encoding(tekst):
    """Herstel waar mogelijk foutieve UTF-8-encoding."""
    if not isinstance(tekst, str):
        return tekst

    try:
        hersteld = tekst.encode("latin1").decode("utf-8")
        if hersteld:
            return hersteld
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass

    return (
        tekst
        .replace("Ã©", "é")
        .replace("Ã¨", "è")
        .replace("Ã«", "ë")
        .replace("Ã¯", "ï")
        .replace("Ã¢", "â")
        .replace("Ã´", "ô")
        .replace("Ã»", "û")
        .replace("Ã ", "à")
    )


def maak_basis_persoon_resultaat():
    """Maak een leeg resultaat voor één overledene."""
    return {
        "gekozen_overledene": None,
        "voornaam": None,
        "achternaam": None,
        "geslacht": None,
        "geboortedatum": None,
        "overlijdensdatum": None,
        "geboorteplaats": None,
        "overlijdensplaats": None,
        "bewijs_overlijden": None,
        "onzekerheden": [],
        **dict.fromkeys(PARTNERVELDEN),
    }


def maak_basis_resultaat():
    """Maak een leeg documentresultaat (kan meerdere personen bevatten)."""
    return {
        "kandidaten": [],
        "documenttype": None,
        "overledenen": [],
        "overleden": None,
        "onzekerheden": [],
    }


def is_lege_waarde(waarde):
    """Controleer of een veld leeg is."""
    return (
        waarde is None
        or (
            isinstance(waarde, str)
            and not waarde.strip()
        )
    )


def voeg_onzekerheid_toe(resultaat, tekst):
    """Voeg een onzekerheid slechts één keer toe."""
    if not isinstance(resultaat.get("onzekerheden"), list):
        resultaat["onzekerheden"] = []

    if tekst not in resultaat["onzekerheden"]:
        resultaat["onzekerheden"].append(tekst)


# Aanspreektitels die nooit deel van een naam zijn.
# Let op: kaal "de" staat hier NIET, want het kan deel zijn van
# een achternaam zoals "De Pretere".
TITELS = {
    "heer", "mevrouw", "mevr", "mw", "dhr", "jongeheer", "jonkheer",
    "jonkvrouw", "jonkv", "juffrouw", "mejuffer", "weduwe",
    "weduwnaar", "wijlen", "eerwaarde", "eerw", "abbe", "abbé",
    "kap", "kapelaan", "jhr", "jkvr",
}
# Meewoordige titels: "de heer", "de mevrouw", "mevrouw de".
MEERWOORDIGE_TITELS = {"de heer", "de mevrouw", "de juffrouw"}


def _strip_titel(waarde):
    """Haal voorloopse aanspreektitels uit een naam."""
    if not isinstance(waarde, str) or not waarde.strip():
        return waarde

    titels = {t.casefold() for t in TITELS}
    meerwoordig = {t.casefold() for t in MEERWOORDIGE_TITELS}

    woorden = waarde.strip().split()
    while woorden:
        eerste = woorden[0].casefold().rstrip(".")
        if len(woorden) > 1 and " ".join(
            w.casefold().rstrip(".") for w in woorden[:2]
        ) in meerwoordig:
            woorden = woorden[2:]
        elif eerste in titels:
            woorden = woorden[1:]
        else:
            break

    if not woorden:
        return None
    return " ".join(woorden)


def _normaliseer_geslacht(waarde):
    """Normaliseer een geslachtsopgaaf naar 'M', 'V', 'X' of None."""
    if not isinstance(waarde, str):
        return None

    sleutel = waarde.strip().casefold().rstrip(".")

    return GESLACHT_SYNONYMEN.get(sleutel)


def _normaliseer_documenttype(waarde):
    """Normaliseer een documenttype-opgaaf naar een GSW-code of None."""
    if not isinstance(waarde, str):
        return None

    sleutel = waarde.strip().casefold().replace(" ", "").replace("-", "")

    return DOCUMENTTYPE_SYNONYMEN.get(sleutel)


def normaliseer_persoon_resultaat(persoon):
    """Normaliseer de velden en datums van één overledene."""
    if not isinstance(persoon, dict):
        persoon = {}

    genormaliseerd = maak_basis_persoon_resultaat()

    for veld in PER_PERSOON_VELDEN:
        if veld in persoon:
            genormaliseerd[veld] = persoon[veld]

    for veld in (
        "voornaam",
        "achternaam",
        "gekozen_overledene",
        "geboorteplaats",
        "overlijdensplaats",
        "bewijs_overlijden",
        *PARTNERVELDEN,
    ):
        waarde = genormaliseerd[veld]

        if isinstance(waarde, str):
            waarde = herstel_tekst_encoding(waarde).strip()
            if (
                veld in ("voornaam", "achternaam", "gekozen_overledene")
                or veld.endswith(("_first_name", "_last_name"))
            ):
                waarde = _strip_titel(waarde)
            genormaliseerd[veld] = waarde or None
        elif waarde is not None:
            # Het model gaf bv. een getal of lijst: niet bruikbaar.
            genormaliseerd[veld] = None

    for veld in ("geboortedatum", "overlijdensdatum"):
        waarde = genormaliseerd[veld]

        if waarde is None or waarde == "":
            genormaliseerd[veld] = None
            continue

        if isinstance(waarde, str):
            try:
                date.fromisoformat(waarde.strip())
                genormaliseerd[veld] = waarde.strip()
            except ValueError:
                genormaliseerd[veld] = None
                voeg_onzekerheid_toe(
                    genormaliseerd,
                    f"{veld} bevat geen geldige ISO-datum: {waarde}",
                )
        else:
            genormaliseerd[veld] = None

    genormaliseerd["geslacht"] = _normaliseer_geslacht(
        genormaliseerd["geslacht"]
    )

    genormaliseerd["onzekerheden"] = _schone_onzekerheden(
        genormaliseerd["onzekerheden"]
    )

    # Zonder letterlijk bewijs van overlijden is de persoon niet
    # betrouwbaar: markeer voor nazicht in plaats van stil te zwijgen.
    if is_lege_waarde(genormaliseerd["bewijs_overlijden"]):
        voeg_onzekerheid_toe(
            genormaliseerd,
            "Geen letterlijk bewijs van overlijden voor deze persoon "
            "in het document gevonden.",
        )

    # Zonder volledige naam maar met voor- en achternaam: reconstrueer
    # gekozen_overledene, zodat latere stappen (dedupe, prompts) hem kennen.
    if is_lege_waarde(genormaliseerd["gekozen_overledene"]):
        delen = [
            genormaliseerd["voornaam"],
            genormaliseerd["achternaam"],
        ]
        if all(delen):
            genormaliseerd["gekozen_overledene"] = " ".join(delen)

    return genormaliseerd


def _schone_onzekerheden(waarde):
    """Lijst van unieke strings, in volgorde."""
    if not isinstance(waarde, list):
        return []

    return list(dict.fromkeys(str(item) for item in waarde if item))


def _naam_sleutel(persoon):
    """Zoeksleutel om dezelfde overledene twee keer te herkennen."""
    naam = persoon.get("gekozen_overledene")

    if not isinstance(naam, str) or not naam.strip():
        naam = " ".join(
            str(v)
            for v in (persoon.get("voornaam"), persoon.get("achternaam"))
            if v
        )

    if not isinstance(naam, str):
        return ""

    return " ".join(naam.casefold().split())


def _dedupe_personen(personen):
    """Voeg dubbele namen samen: de eerste niet-lege waarde wint."""
    samengevoegd = {}
    zonder_naam = []

    for persoon in personen:
        sleutel = _naam_sleutel(persoon)

        if not sleutel:
            zonder_naam.append(persoon)
            continue

        if sleutel not in samengevoegd:
            samengevoegd[sleutel] = persoon
            continue

        bestaande = samengevoegd[sleutel]

        for veld in PER_PERSOON_VELDEN:
            if veld == "onzekerheden":
                continue
            if is_lege_waarde(bestaande.get(veld)) and not is_lege_waarde(
                persoon.get(veld)
            ):
                bestaande[veld] = persoon[veld]

        for onzekerheid in persoon.get("onzekerheden", []):
            voeg_onzekerheid_toe(bestaande, onzekerheid)

    return list(samengevoegd.values()) + zonder_naam


def normaliseer_resultaat(resultaat):
    """
    Normaliseer een volledig AI-resultaat.

    Het resultaat bevat "overledenen": één object per overleden
    persoon. Uit oud éénpersoonsformaat (persoonsvelden op het
    hoogste niveau) wordt automatisch één persoon gemaakt.
    """
    if not isinstance(resultaat, dict):
        resultaat = {}

    genormaliseerd = maak_basis_resultaat()

    # Kandidaten: alleen een lijst van dicts met een naam bewaren.
    kandidaten = resultaat.get("kandidaten")
    if not isinstance(kandidaten, list):
        kandidaten = []
    genormaliseerd["kandidaten"] = [
        item for item in kandidaten
        if isinstance(item, dict) and item.get("naam")
    ]

    genormaliseerd["onzekerheden"] = _schone_onzekerheden(
        resultaat.get("onzekerheden")
    )

    overleden = resultaat.get("overleden")

    if isinstance(overleden, str):
        waarde = overleden.strip().lower()

        if waarde in ("true", "ja", "yes"):
            overleden = True
        elif waarde in ("false", "nee", "no"):
            overleden = False
        else:
            overleden = None

    if not isinstance(overleden, bool):
        overleden = None

    genormaliseerd["overleden"] = overleden

    # Documenttype: documentniveau, met terugval op een waarde die
    # het model per persoon invulde of op het oude éénpersoonsformaat.
    documenttype = _normaliseer_documenttype(resultaat.get("documenttype"))

    personen_raw = resultaat.get("overledenen")

    if not isinstance(personen_raw, list) or not personen_raw:
        # Oud éénpersoonsformaat: velden stonden op het hoogste niveau.
        heeft_persoon = any(
            not is_lege_waarde(resultaat.get(veld))
            for veld in ("gekozen_overledene", *PERSOONSVELDEN)
        )
        personen_raw = [resultaat] if heeft_persoon else []

    if documenttype is None:
        for persoon in personen_raw:
            if isinstance(persoon, dict):
                documenttype = _normaliseer_documenttype(
                    persoon.get("documenttype")
                )
                if documenttype is not None:
                    break

    genormaliseerd["documenttype"] = documenttype

    personen = [
        normaliseer_persoon_resultaat(persoon)
        for persoon in personen_raw
        if isinstance(persoon, dict)
    ]

    genormaliseerd["overledenen"] = _dedupe_personen(personen)

    return genormaliseerd


def controleer_ontbrekende_velden(resultaat):
    """Markeer ontbrekende gegevens zonder ze zelf te verzinnen."""
    ontbrekend = [
        veld
        for veld in PERSOONSVELDEN
        if is_lege_waarde(resultaat.get(veld))
    ]

    if ontbrekend:
        voeg_onzekerheid_toe(
            resultaat,
            "Gegevens ontbreken of konden niet betrouwbaar "
            "worden vastgesteld: " + ", ".join(ontbrekend),
        )

    return ontbrekend