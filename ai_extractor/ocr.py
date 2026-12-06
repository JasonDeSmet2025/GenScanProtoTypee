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


def _kolommen_leesvolgorde(regels):
    """Scheid duidelijk gescande kolommen en lees elke kolom van bovenaf."""
    vakken = []
    for regel in regels:
        coordinaten = regel.get("coordinaten")
        if not coordinaten:
            return [regels]

        xs = [punt[0] for punt in coordinaten]
        ys = [punt[1] for punt in coordinaten]
        vakken.append((regel, min(xs), min(ys), max(xs), max(ys)))

    if len(vakken) < 4:
        return [regels]

    paginabreedte = max(vak[3] for vak in vakken) - min(
        vak[1] for vak in vakken
    )
    if paginabreedte <= 0:
        return [regels]

    op_midden_x = sorted(vakken, key=lambda vak: (vak[1] + vak[3]) / 2)
    beste_splitsing = None

    for index in range(2, len(op_midden_x) - 1):
        links = op_midden_x[:index]
        rechts = op_midden_x[index:]
        lege_ruimte = min(vak[1] for vak in rechts) - max(
            vak[3] for vak in links
        )
        if lege_ruimte > paginabreedte * 0.025 and (
            beste_splitsing is None or lege_ruimte > beste_splitsing[0]
        ):
            beste_splitsing = (lege_ruimte, links, rechts)

    if beste_splitsing is None:
        return [regels]

    return [
        [vak[0] for vak in sorted(kolom, key=lambda vak: (vak[2], vak[1]))]
        for kolom in beste_splitsing[1:]
    ]


def maak_ocr_tekst(ocr_regels):
    """
    Maak leesbare tekst uit de OCR-regels.

    Regels worden per pagina gegroepeerd. Duidelijk gescheiden
    kolommen worden links-naar-rechts en per kolom van bovenaf gelezen.
    """
    regels = [r for r in ocr_regels if r.get("tekst")]

    if not any("pagina" in r for r in regels):
        kolommen = _kolommen_leesvolgorde(regels)
        return "\n\n".join(
            "\n".join(regel["tekst"] for regel in kolom)
            for kolom in kolommen
        )

    delen = []
    pagina_regels = {}

    for regel in regels:
        pagina = regel.get("pagina", 1)
        pagina_regels.setdefault(pagina, []).append(regel)

    for pagina, regels_op_pagina in pagina_regels.items():
        delen.append(f"=== PAGINA {pagina} ===")
        kolommen = _kolommen_leesvolgorde(regels_op_pagina)
        delen.extend(
            "\n".join(regel["tekst"] for regel in kolom)
            for kolom in kolommen
        )

    return "\n\n".join(delen).strip()