"""Opschonen en valideren van resultaten (geen interpretatie)."""

from datetime import date

from .config import PERSOONSVELDEN, VERWACHTE_VELDEN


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


def maak_basis_resultaat():
    """Maak een resultaat met alle verwachte velden."""
    return {
        "kandidaten": [],
        "gekozen_overledene": None,
        "voornaam": None,
        "achternaam": None,
        "geboortedatum": None,
        "overlijdensdatum": None,
        "geboorteplaats": None,
        "overlijdensplaats": None,
        "overleden": None,
        "bewijs_overlijden": None,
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


def normaliseer_resultaat(resultaat):
    """Normaliseer de velden en datums van het AI-resultaat."""
    if not isinstance(resultaat, dict):
        resultaat = {}

    genormaliseerd = maak_basis_resultaat()

    for veld in VERWACHTE_VELDEN:
        if veld in resultaat:
            genormaliseerd[veld] = resultaat[veld]

    for veld in (
        "voornaam",
        "achternaam",
        "gekozen_overledene",
        "geboorteplaats",
        "overlijdensplaats",
        "bewijs_overlijden",
    ):
        waarde = genormaliseerd[veld]

        if isinstance(waarde, str):
            waarde = herstel_tekst_encoding(waarde).strip()
            genormaliseerd[veld] = waarde or None
        elif waarde is not None:
            # Het model gaf bv. een getal of lijst: niet bruikbaar.
            genormaliseerd[veld] = None

    # Kandidaten: alleen een lijst van dicts met een naam bewaren.
    kandidaten = genormaliseerd["kandidaten"]
    if not isinstance(kandidaten, list):
        kandidaten = []
    genormaliseerd["kandidaten"] = [
        item for item in kandidaten
        if isinstance(item, dict) and item.get("naam")
    ]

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

    if not isinstance(genormaliseerd["onzekerheden"], list):
        genormaliseerd["onzekerheden"] = []

    if isinstance(genormaliseerd["overleden"], str):
        waarde = genormaliseerd["overleden"].strip().lower()

        if waarde in ("true", "ja", "yes"):
            genormaliseerd["overleden"] = True
        elif waarde in ("false", "nee", "no"):
            genormaliseerd["overleden"] = False
        else:
            genormaliseerd["overleden"] = None

    if not isinstance(genormaliseerd["overleden"], bool):
        genormaliseerd["overleden"] = None

    # Verwijder dubbele onzekerheden.
    genormaliseerd["onzekerheden"] = list(
        dict.fromkeys(
            str(item)
            for item in genormaliseerd["onzekerheden"]
            if item
        )
    )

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