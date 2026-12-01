"""PDF-pagina renderen, RapidOCR en afbeelding voorbereiden."""

import cv2
import numpy as np
import pymupdf
from rapidocr import RapidOCR

from .config import MAX_AFBEELDING_ZIJDE
from .normalisatie import herstel_tekst_encoding

# RapidOCR wordt pas bij het eerste gebruik geïnitialiseerd
# en daarna hergebruikt.
_OCR = None


def _get_ocr():
    global _OCR
    if _OCR is None:
        _OCR = RapidOCR()
    return _OCR


def render_pdf_pagina(pdf_pagina):
    """Zet een PDF-pagina om naar JPEG-bytes."""
    pixmap = pdf_pagina.get_pixmap(
        matrix=pymupdf.Matrix(2, 2),
        alpha=False,
    )

    afbeelding_bytes = pixmap.tobytes("png")

    afbeelding = cv2.imdecode(
        np.frombuffer(afbeelding_bytes, dtype=np.uint8),
        cv2.IMREAD_COLOR,
    )

    if afbeelding is None:
        raise RuntimeError("De PDF-pagina kon niet worden gerenderd.")

    succes, jpeg = cv2.imencode(
        ".jpg",
        afbeelding,
        [cv2.IMWRITE_JPEG_QUALITY, 90],
    )

    if not succes:
        raise RuntimeError("De PDF-afbeelding kon niet worden gecodeerd.")

    return jpeg.tobytes()


def herken_tekst_en_coordinaten(afbeelding_bytes):
    """Herken tekstregels en hun coördinaten met RapidOCR."""
    afbeelding = cv2.imdecode(
        np.frombuffer(afbeelding_bytes, dtype=np.uint8),
        cv2.IMREAD_COLOR,
    )

    if afbeelding is None:
        raise RuntimeError("RapidOCR kon de afbeelding niet openen.")

    resultaat = _get_ocr()(afbeelding)

    if resultaat is None or resultaat.txts is None:
        return []

    regels = []

    for index, tekst in enumerate(resultaat.txts):
        box = resultaat.boxes[index]

        score = (
            float(resultaat.scores[index])
            if resultaat.scores is not None
            else None
        )

        regels.append({
            "tekst": herstel_tekst_encoding(str(tekst)),
            "coordinaten": [
                [float(punt[0]), float(punt[1])]
                for punt in box
            ],
            "betrouwbaarheid_ocr": score,
        })

    return regels


def maak_tekst_crop(afbeelding_bytes, ocr_regels):
    """
    Maak een uitsnede rond alle door OCR herkende tekst en
    verklein die zodat ze niet te veel tokens kost.
    """
    afbeelding = cv2.imdecode(
        np.frombuffer(afbeelding_bytes, dtype=np.uint8),
        cv2.IMREAD_COLOR,
    )

    if afbeelding is None:
        raise RuntimeError("Afbeelding kon niet worden geopend.")

    crop = afbeelding

    if ocr_regels:
        hoogte, breedte = afbeelding.shape[:2]

        punten = [
            punt
            for regel in ocr_regels
            for punt in regel["coordinaten"]
        ]

        if punten:
            min_x = min(punt[0] for punt in punten)
            min_y = min(punt[1] for punt in punten)
            max_x = max(punt[0] for punt in punten)
            max_y = max(punt[1] for punt in punten)

            marge_x = int(breedte * 0.04)
            marge_y = int(hoogte * 0.04)

            x1 = max(0, int(min_x - marge_x))
            y1 = max(0, int(min_y - marge_y))
            x2 = min(breedte, int(max_x + marge_x))
            y2 = min(hoogte, int(max_y + marge_y))

            uitsnede = afbeelding[y1:y2, x1:x2]

            if uitsnede.size > 0:
                crop = uitsnede

    # Verkleinen: minder tokens, sneller, en de OCR-tekst bevat
    # de details toch al.
    h, w = crop.shape[:2]
    schaal = MAX_AFBEELDING_ZIJDE / max(h, w)

    if schaal < 1:
        crop = cv2.resize(
            crop,
            (int(w * schaal), int(h * schaal)),
            interpolation=cv2.INTER_AREA,
        )

    succes, jpeg = cv2.imencode(
        ".jpg",
        crop,
        [cv2.IMWRITE_JPEG_QUALITY, 80],
    )

    return jpeg.tobytes() if succes else afbeelding_bytes


def maak_ocr_tekst(ocr_regels):
    """
    Maak leesbare tekst uit de OCR-regels.

    Regels die een "pagina"-nummer dragen (meerpagina-documenten)
    worden per pagina gegroepeerd met een duidelijke marker, zodat
    het model weet welke tekst van welke pagina komt.
    """
    regels = [r for r in ocr_regels if r.get("tekst")]

    if not any("pagina" in r for r in regels):
        return "\n".join(r["tekst"] for r in regels)

    delen = []
    huidige_pagina = None

    for regel in regels:
        pagina = regel.get("pagina", 1)
        if pagina != huidige_pagina:
            delen.append(f"\n=== PAGINA {pagina} ===")
            huidige_pagina = pagina
        delen.append(regel["tekst"])

    return "\n".join(delen).strip()