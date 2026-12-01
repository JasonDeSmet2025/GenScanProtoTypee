"""Herstelstappen: naam splitsen, OCR-herstel, tweede AI-ronde en gokronde."""

import logging
import re

from .config import PERSOONSVELDEN, TUSSENVOEGSELS
from .normalisatie import (
    herstel_tekst_encoding,
    is_lege_waarde,
    normaliseer_persoon_resultaat,
    voeg_onzekerheid_toe,
)


def _persoon_naam(resultaat):
    """Hintsnaam van deze persoon voor de herstel- en gokprompts."""
    naam = resultaat.get("gekozen_overledene")
    if isinstance(naam, str) and naam.strip():
        return naam.strip()
    delen = [
        resultaat.get("voornaam"),
        resultaat.get("achternaam"),
    ]
    return " ".join(d for d in delen if isinstance(d, str) and d.strip()) or None
from .ollama_client import vraag_ollama
from .prompts import maak_gokprompt, maak_herstelprompt

logger = logging.getLogger(__name__)


def splits_gekozen_naam(resultaat):
    """
    Als het model wel 'gekozen_overledene' invulde maar de naam niet
    splitste, probeer dat hier. Dit gebeurt alleen bij een duidelijk
    patroon: voornaam(en) in gewone letters, achternaam in HOOFDLETTERS
    (eventueel met tussenvoegsel ervoor), zoals 'Louise Van MIDDELEM'.
    """
    if not isinstance(resultaat, dict):
        return resultaat

    if resultaat.get("voornaam") and resultaat.get("achternaam"):
        return resultaat

    volledig = resultaat.get("gekozen_overledene")
    if not isinstance(volledig, str) or not volledig.strip():
        return resultaat

    woorden = herstel_tekst_encoding(volledig).split()
    if len(woorden) < 2:
        return resultaat

    begin = len(woorden)
    while begin > 0 and woorden[begin - 1].isupper():
        begin -= 1

    # Geen hoofdletterwoorden of alles in hoofdletters: onduidelijk
    # waar de grens ligt, dus niets raden.
    if begin == len(woorden) or begin == 0:
        return resultaat

    while begin > 0 and woorden[begin - 1].casefold() in TUSSENVOEGSELS:
        begin -= 1

    if begin == 0:
        return resultaat

    voornaam = " ".join(woorden[:begin])
    achternaam = " ".join(
        w.capitalize() if w.isupper() else w
        for w in woorden[begin:]
    )

    gewijzigd = False

    if is_lege_waarde(resultaat.get("voornaam")):
        resultaat["voornaam"] = voornaam
        gewijzigd = True

    if is_lege_waarde(resultaat.get("achternaam")):
        resultaat["achternaam"] = achternaam
        gewijzigd = True

    if gewijzigd:
        logger.info(
            "Naam gesplitst uit gekozen_overledene: %s | %s",
            voornaam,
            achternaam,
        )
        voeg_onzekerheid_toe(
            resultaat,
            "Voor- en achternaam zijn afgeleid uit "
            f"gekozen_overledene: {volledig}",
        )

    return resultaat


def herstel_naam_via_ocr(resultaat: dict, ocr_tekst: str) -> dict:
    """Vul een ontbrekende voornaam aan met expliciet OCR-bewijs."""

    if not isinstance(resultaat, dict):
        return resultaat

    if resultaat.get("voornaam"):
        return resultaat

    achternaam = resultaat.get("achternaam")
    if not isinstance(achternaam, str) or not achternaam.strip():
        return resultaat

    def normaliseer(tekst):
        return " ".join(
            re.findall(r"[^\W\d_]+(?:['’.-][^\W\d_]+)*", tekst.casefold())
        )

    doel = normaliseer(achternaam)
    titels = {
        "de", "heer", "mevrouw", "meneer", "mw", "dhr",
        "juffrouw", "juf", "weduwe", "weduwnaar",
    }

    for regel in ocr_tekst.splitlines():
        regel = regel.strip()

        if not regel or not any(c.isalpha() for c in regel):
            continue

        # Gebruik alleen regels die volledig in hoofdletters staan.
        letters = [c for c in regel if c.isalpha()]
        if not letters or not all(c.isupper() for c in letters):
            continue

        woorden = re.findall(
            r"[^\W\d_]+(?:['’.-][^\W\d_]+)*",
            regel,
            flags=re.UNICODE,
        )

        # Zoek de bekende achternaam aan het einde van de regel.
        for begin in range(len(woorden)):
            kandidaat_achternaam = " ".join(woorden[begin:])

            if normaliseer(kandidaat_achternaam) != doel:
                continue

            voornaam_woorden = woorden[:begin]

            while voornaam_woorden and (
                voornaam_woorden[0].casefold() in titels
            ):
                voornaam_woorden = voornaam_woorden[1:]

            if not voornaam_woorden or len(voornaam_woorden) > 4:
                break

            voornaam = " ".join(voornaam_woorden).title()
            resultaat["voornaam"] = voornaam

            onzekerheden = resultaat.get("onzekerheden", [])
            if isinstance(onzekerheden, list):
                resultaat["onzekerheden"] = [
                    melding for melding in onzekerheden
                    if not (
                        isinstance(melding, str)
                        and "voornaam" in melding.casefold()
                    )
                ]

            logger.info(
                "Voornaam hersteld via expliciet OCR-bewijs: %s",
                voornaam,
            )
            return resultaat

    return resultaat


def herstel_ontbrekende_gegevens(
    resultaat,
    ocr_tekst,
    afbeelding_base64=None,
):
    """
    Laat het model ontbrekende velden opnieuw onderzoeken.

    Er worden geen vaste overlijdenswoorden of nieuwe regex-
    uitzonderingen toegevoegd. De AI krijgt de context opnieuw.
    """
    ontbrekend = [
        veld
        for veld in PERSOONSVELDEN
        if is_lege_waarde(resultaat.get(veld))
    ]

    if not ontbrekend:
        return resultaat

    persoon_naam = _persoon_naam(resultaat)

    logger.info(
        "Tweede AI-analyse voor %s, ontbrekende velden: %s",
        persoon_naam or "de overledene",
        ", ".join(ontbrekend),
    )

    prompt = maak_herstelprompt(resultaat, ocr_tekst, persoon_naam)

    try:
        herstel = vraag_ollama(
            prompt=prompt,
            afbeelding_base64=afbeelding_base64,
        )

        herstel = normaliseer_persoon_resultaat(herstel)

        # De eerste analyse blijft behouden voor alle velden die
        # al een waarde hadden. De tweede analyse vult alleen aan.
        for veld in PERSOONSVELDEN:
            if is_lege_waarde(resultaat.get(veld)):
                nieuwe_waarde = herstel.get(veld)
                if not is_lege_waarde(nieuwe_waarde):
                    resultaat[veld] = nieuwe_waarde

        if is_lege_waarde(resultaat.get("gekozen_overledene")):
            resultaat["gekozen_overledene"] = herstel.get(
                "gekozen_overledene"
            )

        if is_lege_waarde(resultaat.get("bewijs_overlijden")):
            bewijs = herstel.get("bewijs_overlijden")
            if not is_lege_waarde(bewijs):
                resultaat["bewijs_overlijden"] = bewijs

        for onzekerheid in herstel.get("onzekerheden", []):
            voeg_onzekerheid_toe(resultaat, onzekerheid)

    except Exception:
        # De oorspronkelijke analyse blijft bewaard.
        logger.exception("Tweede AI-analyse is mislukt.")

        voeg_onzekerheid_toe(
            resultaat,
            "De tweede AI-analyse kon ontbrekende gegevens "
            "niet opnieuw beoordelen.",
        )

    resultaat = splits_gekozen_naam(resultaat)
    resultaat = herstel_naam_via_ocr(resultaat, ocr_tekst)
    return resultaat


def gok_ontbrekende_gegevens(
    resultaat,
    ocr_tekst,
    afbeelding_base64=None,
):
    """
    Laatste ronde: vul nog lege persoonsvelden aan met de beste
    inschatting van het model, in plaats van ze leeg/onbekend te laten.

    Gegokte velden worden bijgehouden in 'gegokt_velden' en de vlag
    'controle_nodig' wordt gezet, zodat main.py de PDF naar
    pdf_controle/ kan verplaatsen voor handmatige controle.
    """
    resultaat["gegokt_velden"] = []
    resultaat["controle_nodig"] = False

    ontbrekend = [
        veld
        for veld in PERSOONSVELDEN
        if is_lege_waarde(resultaat.get(veld))
    ]

    if not ontbrekend:
        return resultaat

    persoon_naam = _persoon_naam(resultaat)

    logger.info(
        "Gokronde voor %s, ontbrekende velden: %s",
        persoon_naam or "de overledene",
        ", ".join(ontbrekend),
    )

    try:
        gok = vraag_ollama(
            prompt=maak_gokprompt(
                resultaat, ocr_tekst, ontbrekend, persoon_naam
            ),
            afbeelding_base64=afbeelding_base64,
        )
        gok = normaliseer_persoon_resultaat(gok)
    except Exception:
        logger.exception("Gokronde is mislukt.")
        resultaat["controle_nodig"] = True
        voeg_onzekerheid_toe(
            resultaat,
            "De gokronde is mislukt; handmatige controle nodig.",
        )
        return resultaat

    for veld in ontbrekend:
        waarde = gok.get(veld)
        if not is_lege_waarde(waarde):
            resultaat[veld] = waarde
            resultaat["gegokt_velden"].append(veld)

    if resultaat["gegokt_velden"]:
        voeg_onzekerheid_toe(
            resultaat,
            "Beste inschatting van het model (niet zeker), "
            "handmatig controleren: "
            + ", ".join(resultaat["gegokt_velden"]),
        )

        logger.info(
            "Gegokte velden: %s",
            ", ".join(resultaat["gegokt_velden"]),
        )

    # Alles wat gegokt is of nog steeds leeg blijft, moet gecontroleerd
    # worden.
    resultaat["controle_nodig"] = bool(resultaat["gegokt_velden"]) or any(
        is_lege_waarde(resultaat.get(veld))
        for veld in PERSOONSVELDEN
    )

    return resultaat