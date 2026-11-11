"""
Test één PDF zonder iets te verplaatsen of hernoemen.

Gebruik:
    python test_pdf.py pdfs\test.pdf
Het resultaat komt in test_output\resultaat.json.
"""

import sys

import pymupdf

from ai_extractor import analyseer_pagina, sla_resultaten_op
from ai_extractor.config import setup_logging


def main():
    setup_logging()  # logt naar logs/ai_extractor.log

    if len(sys.argv) < 2:
        print("Gebruik: python test_pdf.py <pad naar pdf>")
        sys.exit(1)

    with pymupdf.open(sys.argv[1]) as document:
        resultaat = analyseer_pagina(document[0])

    pad = sla_resultaten_op(resultaat)

    for veld in (
        "voornaam", "achternaam", "geboortedatum", "overlijdensdatum",
        "geboorteplaats", "overlijdensplaats", "controle_nodig",
    ):
        print(f"{veld:18}: {resultaat.get(veld)}")

    print(f"\nVolledig resultaat: {pad}")


if __name__ == "__main__":
    main()