"""
ai_extractor: extractie van gegevens uit doodsprentjes.

Door de pakketnaam gelijk te houden aan het oude bestand blijft
`from ai_extractor import analyseer_pagina` in main.py gewoon werken.
"""

from .config import MODEL, OUTPUT_DIR, PDF_CONTROLE_DIR  # noqa: F401
from .pipeline import analyseer_pagina, sla_resultaten_op  # noqa: F401

__all__ = [
    "analyseer_pagina",
    "sla_resultaten_op",
    "MODEL",
    "OUTPUT_DIR",
    "PDF_CONTROLE_DIR",
]