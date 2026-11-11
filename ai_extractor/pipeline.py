"""Hoofdfunctie per PDF-pagina en opslag van resultaten."""

import base64
import json
import logging
from pathlib import Path

from .config import MODEL, OUTPUT_DIR
from .herstel import (
    gok_ontbrekende_gegevens,
    herstel_ontbrekende_gegevens,
    splits_gekozen_naam,
)
from .normalisatie import (
    controleer_ontbrekende_velden,
    normaliseer_resultaat,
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


def analyseer_pagina(pdf_pagina):
    """
    Analyseer één PyMuPDF-pagina.

    Deze functie behoudt de interface analyseer_pagina(pagina),
    zodat ze vanuit main.py aangeroepen kan worden.

    Het resultaat bevat 'controle_nodig' (bool) en 'gegokt_velden'
    (lijst). main.py kan hiermee de PDF naar pdf_controle/ verplaatsen.
    """
    logger.info("Pagina-analyse gestart (model: %s).", MODEL)

    # 1. PDF omzetten naar afbeelding.
    afbeelding_bytes = render_pdf_pagina(pdf_pagina)

    # 2. OCR uitvoeren.
    ocr_regels = herken_tekst_en_coordinaten(afbeelding_bytes)
    ocr_tekst = maak_ocr_tekst(ocr_regels)

    logger.info(
        "RapidOCR herkende %s tekstregels.",
        len(ocr_regels),
    )

    # 3. Crop maken, verkleinen en naar base64 omzetten.
    crop_bytes = maak_tekst_crop(
        afbeelding_bytes,
        ocr_regels,
    )

    afbeelding_base64 = base64.b64encode(
        crop_bytes
    ).decode("ascii")

    # 4. Eerste AI-analyse.
    eerste_prompt = maak_eerste_prompt(ocr_tekst)

    try:
        ai_resultaat = vraag_ollama(
            prompt=eerste_prompt,
            afbeelding_base64=afbeelding_base64,
        )
    except Exception as fout:
        logger.exception("Eerste AI-analyse is mislukt.")

        # Een technische fout wordt niet als een geslaagde
        # extractie voorgesteld.
        raise RuntimeError(
            "De eerste AI-analyse is mislukt. "
            "Er is geen betrouwbaar resultaat voor deze pagina."
        ) from fout

    resultaat = normaliseer_resultaat(ai_resultaat)

    # Als het model de naam wel koos maar niet splitste.
    resultaat = splits_gekozen_naam(resultaat)

    # 5. Tweede AI-analyse voor ontbrekende velden.
    resultaat = herstel_ontbrekende_gegevens(
        resultaat=resultaat,
        ocr_tekst=ocr_tekst,
        afbeelding_base64=afbeelding_base64,
    )

    # 6. Definitieve normalisatie.
    resultaat = normaliseer_resultaat(resultaat)

    # 6b. Gokronde: toch een beste inschatting voor lege velden.
    # Dit moet NA normaliseer_resultaat, want die functie verwijdert
    # onbekende sleutels zoals 'gegokt_velden' en 'controle_nodig'.
    resultaat = gok_ontbrekende_gegevens(
        resultaat,
        ocr_tekst,
        afbeelding_base64,
    )

    # 6c. Validatie.
    ontbrekend = controleer_ontbrekende_velden(resultaat)

    if ontbrekend:
        logger.warning(
            "Pagina-analyse onvolledig. Ontbrekend: %s",
            ", ".join(ontbrekend),
        )
        resultaat["controle_nodig"] = True
    else:
        logger.info(
            "Alle verplichte persoonsvelden zijn ingevuld."
        )

    if resultaat.get("controle_nodig"):
        logger.info("Deze PDF moet handmatig gecontroleerd worden.")

    # 7. OCR-bewijsmateriaal bewaren voor controle achteraf.
    resultaat["rapidocr_tekst"] = ocr_tekst
    resultaat["rapidocr_regels"] = ocr_regels

    logger.info("Pagina-analyse afgerond.")

    return resultaat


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