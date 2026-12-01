"""
ai_extractor: extractie van gegevens uit doodsprentjes.

analyseer_document() leest alle pagina's van een PDF (of JPG) en geeft één
resultaat per overledene terug in 'overledenen'. analyseer_pagina() blijft
behouden als compatibiliteitswrapper voor één enkele pymupdf-pagina.
"""

from .config import MODEL, OUTPUT_DIR, PDF_CONTROLE_DIR  # noqa: F401
from .pipeline import (  # noqa: F401
    analyseer_document,
    analyseer_pagina,
    sla_resultaten_op,
)

__all__ = [
    "analyseer_document",
    "analyseer_pagina",
    "sla_resultaten_op",
    "MODEL",
    "OUTPUT_DIR",
    "PDF_CONTROLE_DIR",
]