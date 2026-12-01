"""
Test één PDF zonder iets te verplaatsen of hernoemen.

Gebruik:
    python test_pdf.py pdfs\test.pdf
Het resultaat komt in test_output\resultaat.json.
"""

import sys

from ai_extractor import analyseer_document, sla_resultaten_op
from ai_extractor.config import setup_logging


def main():
    setup_logging()  # logt naar logs/ai_extractor.log

    if len(sys.argv) < 2:
        print("Gebruik: python test_pdf.py <pad naar pdf>")
        sys.exit(1)

    # Alle pagina's worden gelezen; het resultaat bevat één entry per
    # overledene in 'overledenen'.
    resultaat = analyseer_document(sys.argv[1])
    pad = sla_resultaten_op(resultaat)

    personen = resultaat.get("overledenen") or [resultaat]
    print(f"\nAantal overledenen gevonden: {len(personen)}")

    for nr, persoon in enumerate(personen, start=1):
        print(f"\n--- Overledene {nr} ---")
        for veld in (
            "voornaam", "achternaam", "geboortedatum", "overlijdensdatum",
            "geboorteplaats", "overlijdensplaats", "controle_nodig",
        ):
            print(f"{veld:18}: {persoon.get(veld)}")

    if resultaat.get("onzekerheden"):
        print("\nOnzekerheden (document):")
        for onzekerheid in resultaat["onzekerheden"]:
            print(f"  - {onzekerheid}")

    print(f"\nVolledig resultaat: {pad}")


if __name__ == "__main__":
    main()