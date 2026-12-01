"""Hoofdfuncties per PDF-document en opslag van resultaten."""

import base64
import json
import logging
from pathlib import Path

import pymupdf

from .config import MAX_AI_BEELDEN, MODEL, NUM_PREDICT, OUTPUT_DIR
from .herstel import (
    gok_ontbrekende_gegevens,
    herstel_ontbrekende_gegevens,
    splits_gekozen_naam,
)
from .normalisatie import (
    controleer_ontbrekende_velden,
    maak_basis_resultaat,
    normaliseer_resultaat,
    voeg_onzekerheid_toe,
)
from .ocr import (
    herken_tekst_en_coordinaten,
    maak_ocr_tekst,
    maak_tekst_crop,
    render_pdf_pagina,
)
from .ollama_client import vraag_ollama
from .prompts import maak_eerste_prompt

logger = logging.getLogger(__name__)


def _render_en_ocr_pagina(pdf_pagina, pagina_nummer):
    """Render één pagina en OCR haar. Geeft (regels, base64-beeld) terug."""
    afbeelding_bytes = render_pdf_pagina(pdf_pagina)

    regels = herken_tekst_en_coordinaten(afbeelding_bytes)

    for regel in regels:
        regel["pagina"] = pagina_nummer

    crop_bytes = maak_tekst_crop(afbeelding_bytes, regels)

    return regels, base64.b64encode(crop_bytes).decode("ascii")


def _analyseer_kern(ocr_regels, afbeeldingen_base64):
    """
    Kern van de analyse: alle OCR-tekst en de pagina-afbeeldingen
    gaan in ÉÉN AI-vraag; daarna krijgt elke overledene een eigen
    herstel- en gokronde.
    """
    ocr_tekst = maak_ocr_tekst(ocr_regels)

    if len(afbeeldingen_base64) > MAX_AI_BEELDEN:
        logger.warning(
            "Document bevat %s afbeeldingen; alleen de eerste %s gaan "
            "naar het model (de OCR-tekst van álle pagina's gaat altijd mee).",
            len(afbeeldingen_base64),
            MAX_AI_BEELDEN,
        )
        afbeeldingen_base64 = afbeeldingen_base64[:MAX_AI_BEELDEN]

    logger.info(
        "Eerste AI-analyse: %s pagina-afbeelding(en) en %s tekens OCR-tekst.",
        len(afbeeldingen_base64),
        len(ocr_tekst),
    )

    eerste_prompt = maak_eerste_prompt(ocr_tekst)

    try:
        ai_resultaat = vraag_ollama(
            prompt=eerste_prompt,
            afbeelding_base64=afbeeldingen_base64,
            # Een meerdelig antwoord wordt al snel langer dan één persoon.
            num_predict=NUM_PREDICT * 3,
        )
    except Exception as fout:
        logger.exception("Eerste AI-analyse is mislukt.")

        # Een technische fout wordt niet als een geslaagde
        # extractie voorgesteld.
        raise RuntimeError(
            "De eerste AI-analyse is mislukt. "
            "Er is geen betrouwbaar resultaat voor dit document."
        ) from fout

    document_resultaat = normaliseer_resultaat(ai_resultaat)
    personen = document_resultaat["overledenen"]

    if not personen:
        voeg_onzekerheid_toe(
            document_resultaat,
            "Het model heeft in dit document geen overledene "
            "kunnen herkennen.",
        )
        document_resultaat["controle_nodig"] = True

    for index, persoon in enumerate(personen, start=1):
        logger.info(
            "Verwerking overledene %s/%s: %s",
            index,
            len(personen),
            persoon.get("gekozen_overledene") or "(naam onbekend)",
        )

        # Als het model de naam wel koos maar niet splitste.
        splits_gekozen_naam(persoon)

        # Tweede AI-analyse voor de ontbrekende velden van deze persoon.
        herstel_ontbrekende_gegevens(
            resultaat=persoon,
            ocr_tekst=ocr_tekst,
            afbeelding_base64=afbeeldingen_base64,
        )

        # Gokronde: toch een beste inschatting voor lege velden.
        # Dit moet na de normalisaties, want die functies verwijderen
        # onbekende sleutels zoals 'gegokt_velden' en 'controle_nodig'.
        gok_ontbrekende_gegevens(persoon, ocr_tekst, afbeeldingen_base64)

        ontbrekend = controleer_ontbrekende_velden(persoon)

        if ontbrekend:
            logger.warning(
                "Gegevens van %s onvolledig. Ontbrekend: %s",
                persoon.get("gekozen_overledene") or "(naam onbekend)",
                ", ".join(ontbrekend),
            )
            persoon["controle_nodig"] = True

        # Zonder letterlijk bewijs van overlijden kan deze persoon
        # een ter vermelding genoemde levende zijn: altijd nazicht.
        if not persoon.get("bewijs_overlijden"):
            logger.warning(
                "Geen overlijdensbewijs voor %s: persoon gaat naar "
                "nazicht.",
                persoon.get("gekozen_overledene") or "(naam onbekend)",
            )
            persoon["controle_nodig"] = True

    document_resultaat["rapidocr_tekst"] = ocr_tekst
    document_resultaat["rapidocr_regels"] = ocr_regels

    if any(persoon.get("controle_nodig") for persoon in personen):
        logger.info("Eén of meer personen moeten handmatig gecontroleerd worden.")

    logger.info("Analyse afgerond (%s overledene[n]).", len(personen))

    return document_resultaat


def analyseer_document(pdf_pad):
    """
    Analyseer een volledig PDF-document: álle pagina's worden
    gerenderd en geOCRt en in één AI-analyse gestopt.

    Het resultaat bevat 'overledenen': één entry per echte
    overledene, met dezelfde velden als het oude pagina-resultaat
    (inclusief 'controle_nodig' en 'gegokt_velden').
    """
    with pymupdf.open(pdf_pad) as document:
        logger.info(
            "Document-analyse gestart (model: %s, %s pagina('s)).",
            MODEL,
            len(document),
        )

        alle_regels = []
        afbeeldingen_base64 = []

        for index, pdf_pagina in enumerate(document, start=1):
            try:
                regels, afbeelding_base64 = _render_en_ocr_pagina(
                    pdf_pagina,
                    index,
                )
            except RuntimeError as fout:
                logger.warning("Pagina %s overgeslagen: %s", index, fout)
                continue

            alle_regels.extend(regels)
            afbeeldingen_base64.append(afbeelding_base64)

    logger.info(
        "RapidOCR herkende in totaal %s tekstregels.",
        len(alle_regels),
    )

    return _analyseer_kern(alle_regels, afbeeldingen_base64)


def analyseer_pagina(pdf_pagina):
    """
    Oude instap: één PyMuPDF-pagina analyseren en het resultaat van
    de hoofdoverledene teruggeven als plat (oud-formaat) dict, voor
    achterwaartse compatibiliteit.
    """
    logger.info("Pagina-analyse gestart (model: %s).", MODEL)

    regels, afbeelding_base64 = _render_en_ocr_pagina(pdf_pagina, 1)

    document_resultaat = _analyseer_kern(regels, [afbeelding_base64])

    personen = document_resultaat.get("overledenen") or []

    flat = maak_basis_resultaat()
    flat["kandidaten"] = document_resultaat.get("kandidaten", [])
    flat["overleden"] = document_resultaat.get("overleden")
    flat["rapidocr_tekst"] = document_resultaat.get("rapidocr_tekst")
    flat["rapidocr_regels"] = document_resultaat.get("rapidocr_regels")

    onzekerheden = list(document_resultaat.get("onzekerheden", []))

    if personen:
        persoon = personen[0]
        for veld in (
            "gekozen_overledene",
            "voornaam",
            "achternaam",
            "geboortedatum",
            "overlijdensdatum",
            "geboorteplaats",
            "overlijdensplaats",
            "bewijs_overlijden",
        ):
            flat[veld] = persoon.get(veld)
        flat["gegokt_velden"] = persoon.get("gegokt_velden", [])
        flat["controle_nodig"] = bool(persoon.get("controle_nodig"))
        onzekerheden.extend(persoon.get("onzekerheden", []))
    else:
        flat["controle_nodig"] = True

    flat["onzekerheden"] = list(
        dict.fromkeys(str(item) for item in onzekerheden if item)
    )

    logger.info("Pagina-analyse afgerond.")

    return flat


def sla_resultaten_op(resultaten, uitvoerbestand=None):
    """
    Sla resultaten op als UTF-8 JSON.

    Geef een pad mee of gebruik standaard test_output/resultaat.json.
    """
    if uitvoerbestand is None:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        uitvoerbestand = OUTPUT_DIR / "resultaat.json"
    else:
        uitvoerbestand = Path(uitvoerbestand)
        uitvoerbestand.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

    with uitvoerbestand.open(
        "w",
        encoding="utf-8",
    ) as bestand:
        json.dump(
            resultaten,
            bestand,
            ensure_ascii=False,
            indent=2,
        )

    logger.info(
        "Resultaten opgeslagen in %s",
        uitvoerbestand.resolve(),
    )

    return uitvoerbestand