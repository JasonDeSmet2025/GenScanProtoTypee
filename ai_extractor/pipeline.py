"""Hoofdfuncties per PDF-document en opslag van resultaten."""

import base64
import json
import logging
import re
from pathlib import Path

import pymupdf

from .config import MAX_AI_BEELDEN, MODEL, NUM_PREDICT, OUTPUT_DIR
from .herstel import (
    _naam_sleutel,
    gok_ontbrekende_gegevens,
    herstel_ontbrekende_gegevens,
    splits_gekozen_naam,
)
from .normalisatie import (
    herstel_tekst_encoding,
    controleer_ontbrekende_velden,
    is_lege_waarde,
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


def _is_overledene_rol(rol):
    """True als een kandidatenrol deze persoon als overleden aanduidt."""
    tekst = re.sub(
        r"^(de|het|een|wijlen(\s+de)?)\s+",
        "",
        str(rol or "").casefold().strip(),
    )
    return tekst.startswith(
        (
            "overledene",
            "overleden",
            "medeoverledene",
            "medeoverleden",
            "mede-overledene",
            "mede-overleden",
            "mede overledene",
        )
    )


def _subreeks(klein, groot):
    """True als woordreeks 'klein' aaneengesloten in 'groot' voorkomt."""
    if not klein or len(klein) > len(groot):
        return False
    return any(
        groot[start : start + len(klein)] == klein
        for start in range(len(groot) - len(klein) + 1)
    )


def _persoon_sleutel(persoon):
    """Naamwoordreeks van een persoon voor vergelijking met kandidaten."""
    sleutel = _naam_sleutel(persoon.get("gekozen_overledene"))
    if sleutel:
        return sleutel
    delen = " ".join(
        str(persoon.get(veld))
        for veld in ("voornaam", "achternaam")
        if persoon.get(veld)
    )
    return _naam_sleutel(delen)


def _filter_valselijk_overledenen(document_resultaat):
    """
    Verwijder personen uit 'overledenen' die de eerste analyse zelf
    in 'kandidaten' als levend (echtgenoot, familie, ...) heeft
    aangemerkt. De prompt verbiedt dit al, maar een lokaal model
    volgt die regel niet consequent; dit is de hardmaking.
    """
    personen = document_resultaat.get("overledenen") or []
    kandidaten = [
        kandidaat
        for kandidaat in (document_resultaat.get("kandidaten") or [])
        if isinstance(kandidaat, dict) and kandidaat.get("naam")
    ]
    if not personen or not kandidaten:
        return

    behouden = []
    verwijderd = []
    for persoon in personen:
        sleutel = _persoon_sleutel(persoon)
        matches = [
            kandidaat
            for kandidaat in kandidaten
            if _naam_sleutel(kandidaat.get("naam")) and sleutel
            and (
                _naam_sleutel(kandidaat.get("naam")) == sleutel
                or _subreeks(sleutel, _naam_sleutel(kandidaat.get("naam")))
                or _subreeks(_naam_sleutel(kandidaat.get("naam")), sleutel)
            )
        ]

        if (
            matches
            and not any(
                _is_overledene_rol(kandidaat.get("rol"))
                for kandidaat in matches
            )
        ):
            verwijderd.append((persoon, matches))
            continue

        behouden.append(persoon)

    # Vangnet: zijn álle personen weggefilterd, interpreteer dat dan
    # als onbetrouwbare kandidatenlijst en behoud het originele resultaat.
    if not behouden and personen:
        return

    for persoon, matches in verwijderd:
        rollen = ", ".join(
            sorted(
                {
                    str(kandidaat.get("rol") or "onbekend").strip()
                    for kandidaat in matches
                }
            )
        )
        naam = (
            persoon.get("gekozen_overledene")
            or persoon.get("voornaam")
            or "(naam onbekend)"
        )
        logger.warning(
            "%s staat in de kandidatenlijst als '%s' (geen overledene) "
            "en wordt uit 'overledenen' verwijderd.",
            naam,
            rollen,
        )
        voeg_onzekerheid_toe(
            document_resultaat,
            f"{naam} werd in de eerste analyse als '{rollen}' "
            "(geen overledene) aangemerkt en is daarom als overledene "
            "verwijderd.",
        )

    document_resultaat["overledenen"] = behouden


def _is_partner_rol(rol):
    """True als een kandidatenrol op een echtgenoot/partner wijst."""
    tekst = re.sub(
        r"^(de|het|een|wijlen(\s+de)?)\s+",
        "",
        str(rol or "").casefold().strip(),
    )
    return tekst.startswith(
        (
            "echtgenoot",
            "echtgenote",
            "echtgoot",
            "husband",
            "wife",
            "echtgenoot of echtgenote",
            "weduwe",
            "weduwnaar",
            "partner",
            "levensgezel",
            "samenwonende",
        )
    )


# Nederlandse tussenvoegsels die vóór de achternaam horen, bv. 'De' in
# 'Anita De Smet' of 'van den' in 'Georgette van den Bossche'.
# Nederlandse tussenvoegsels die vóór de achternaam horen, bv. 'De' in
# 'Anita De Smet' of 'van den' in 'Georgette van den Bossche'.
TUSSENVOEGSELS = {
   "de", "den", "ter", "ten", "van", "der", "des", "dos", "du", "la",
   "le", "el", "het", "vande", "vander", "vanden", "van", "ver", "op",
   "in", "onder", "boven", "te", "toe", "aan", "bij", "met", "sen",
   "bin", "al", "da", "di", "e", "st", "ste", "ter", "thor",
}


def _splits_volledige_naam(naam):
    """Splits 'Georgette Ghevaert' in ('Georgette', 'Ghevaert')."""
    tekst = herstel_tekst_encoding(str(naam or ""))
    # Voorvoegsels zoals 'Mw.', 'De Heer' of 'Weduwe Jan' zijn geen deel
    # van de naam; verwijder ze (ook zonder punt, bv. 'Mevrouw Anna').
    woorden = tekst.split()
    titels = {
        "mevrouw", "mevr", "mw", "madame", "rouw", "ob",
        "heer", "dhr", "deheer", "jongeheer", "jongmevrouw",
        "wijlen", "wijlende", "weduwe", "weduwnaar", "echtgenote",
        "echtgenoot", "gehuwd", "geboren", "geb", "naamloos",
    }
    while woorden and woorden[0].casefold().strip(".,").replace(" ", "") in titels:
        woorden = woorden[1:]
    if len(woorden) < 2:
        return (woorden[0] if woorden else None), None
    split_index = len(woorden) - 1
    # Zet een tussenvoegsel vooraan de achternaam, bv. 'De' in 'De Vries'.
    while (split_index > 1
           and woorden[split_index - 1].casefold().strip(".,").replace(" ", "")
           in TUSSENVOEGSELS):
        split_index -= 1
    return " ".join(woorden[:split_index]), " ".join(woorden[split_index:])


def _backfill_partner_uit_kandidaten(document_resultaat):
    """
    Vul partner1 van elke overledene aan met de echtgenoot/partner uit
    de eigen kandidatenlijst als het model die partner vergat in te
    vullen. De prompt vraagt de partner al, maar een lokaal model
    laat het veld soms leeg; dit is de hardmaking.
    """
    personen = document_resultaat.get("overledenen") or []
    kandidaten = [
        kandidaat
        for kandidaat in (document_resultaat.get("kandidaten") or [])
        if isinstance(kandidaat, dict)
        and kandidaat.get("naam")
        and _is_partner_rol(kandidaat.get("rol"))
    ]
    if not personen or not kandidaten:
        return
    if len(personen) > 1:
        # Met meerdere overledenen is niet zeker bij wie een partner
        # hoort; laten we het modelresultaat ongemoeid.
        return

    for persoon in personen:
        if not all(
            is_lege_waarde(persoon.get(veld))
            for veld in (
                "partner1_first_name",
                "partner1_last_name",
                "partner2_first_name",
                "partner2_last_name",
                "partner3_first_name",
                "partner3_last_name",
            )
        ):
            # Het model vulde al een partner in: niets aan raken.
            continue

        sleutel = _persoon_sleutel(persoon)
        for kandidaat in kandidaten:
            kandidaat_sleutel = _naam_sleutel(kandidaat.get("naam"))
            if not kandidaat_sleutel:
                continue
            if (
                sleutel
                and kandidaat_sleutel == sleutel
            ):
                # Een partner met dezelfde naam is onlogisch; sla over.
                continue

            voornaam, achternaam = _splits_volledige_naam(
                kandidaat.get("naam")
            )
            if not voornaam or not achternaam:
                continue

            persoon["partner1_first_name"] = voornaam
            persoon["partner1_last_name"] = achternaam
            logger.info(
                "Partner1 van %s aangevuld met %s (rol '%s' uit de "
                "kandidatenlijst).",
                persoon.get("gekozen_overledene") or "(naam onbekend)",
                kandidaat.get("naam"),
                kandidaat.get("rol"),
            )
            break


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

    # Extra beveiliging: een persoon die het model zelf bij de
    # kandidaten als echtgenoot/familie (geen overledene) plaatste,
    # kan niet tegelijk in 'overledenen' thuishoren.
    _filter_valselijk_overledenen(document_resultaat)

    personen = document_resultaat["overledenen"]

    if not personen:
        voeg_onzekerheid_toe(
            document_resultaat,
            "Het model heeft in dit document geen overledene "
            "kunnen herkennen.",
        )
        document_resultaat["controle_nodig"] = False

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
            kandidaten=document_resultaat.get("kandidaten", []),
        )

        # Gokronde: toch een beste inschatting voor lege velden.
        # Dit moet na de normalisaties, want die functies verwijderen
        # onbekende sleutels zoals 'gegokt_velden' en 'controle_nodig'.
        gok_ontbrekende_gegevens(
            persoon,
            ocr_tekst,
            afbeeldingen_base64,
            document_resultaat.get("kandidaten", []),
        )

        ontbrekend = controleer_ontbrekende_velden(persoon)

        if ontbrekend:
            logger.warning(
                "Gegevens van %s onvolledig. Ontbrekend: %s",
                persoon.get("gekozen_overledene") or "(naam onbekend)",
                ", ".join(ontbrekend),
            )
        # Without literal proof this may be a living person mentioned
        # in the document; keep the warning in logs, not in human review.
        if not persoon.get("bewijs_overlijden"):
            logger.warning(
                "Geen overlijdensbewijs voor %s.",
                persoon.get("gekozen_overledene") or "(naam onbekend)",
            )
        persoon["controle_nodig"] = False

    # Als het model de partner vergat in te vullen (of een herstelronde
    # hem wiste), maar de kandidatenlijst bevat wél een echtgenoot/
    # partner, vul die dan hier deterministisch aan. Dit gebeurt na de
    # herstel- en gokrondes zodat geen enkele AI-ronde de data kan
    # overschrijven.
    _backfill_partner_uit_kandidaten(document_resultaat)

    document_resultaat["rapidocr_tekst"] = ocr_tekst
    document_resultaat["rapidocr_regels"] = ocr_regels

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
    flat["documenttype"] = document_resultaat.get("documenttype")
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
            "geslacht",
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
        flat["controle_nodig"] = False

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