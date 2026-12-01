"""
Losse modus (zonder Wordpress): bewaakt de map pdfs/ en verwerkt elk
doodsprentje met de AI-extractor. Dit was main.py in genscan2.

De GSW-backend (gsw.py) heeft hier niets mee te maken: dit script is alleen
bedoeld om scans snel te hernoemen of de AI-extractor op een map te
testen. De mappen (pdfs/, pdf_done/, ...) komen in de map waar je dit
script start.

Per PDF:
  1. analyseer_document() leest ALLE pagina's en haalt per overledene
     naam, datums en plaatsen op
  2. per overledene: de JSON komt in resultaten/ en de PDF wordt
     hernoemd naar achternaam_voornaam_geboortedatum_overlijdensdatum.pdf
     en verplaatst (of, bij meerdere overledenen, gekopieerd) naar
     pdf_done/ (of pdf_controle/ als het model moest gokken of gegevens
     ontbreken, of pdf_fout/ bij een fout)

Gebruik:
    python standalone_hernoemen.py              # blijft draaien en wacht op nieuwe PDF's
    python standalone_hernoemen.py --eenmalig   # verwerkt wat er nu in pdfs/ staat en stopt
"""

import argparse
import json
import re
import shutil
import time
import traceback
from pathlib import Path

from ai_extractor import PDF_CONTROLE_DIR, analyseer_document
from ai_extractor.config import setup_logging

# ============================================================
# INSTELLINGEN
# ============================================================

INVOER_DIR = Path("pdfs")
KLAAR_DIR = Path("pdf_done")
CONTROLE_DIR = PDF_CONTROLE_DIR          # pdf_controle/
FOUT_DIR = Path("pdf_fout")
RESULTATEN_DIR = Path("resultaten")

# Hoe vaak (in seconden) er naar nieuwe PDF's gekeken wordt.
CONTROLE_INTERVAL = 5


# ============================================================
# HULPFUNCTIES
# ============================================================

def veilig_deel(tekst):
    """Maak een stukje tekst geschikt voor een bestandsnaam."""
    if not isinstance(tekst, str) or not tekst.strip():
        return "onbekend"

    tekst = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", tekst)
    tekst = re.sub(r"\s+", "_", tekst.strip())
    tekst = tekst.strip("._")

    return tekst or "onbekend"


def maak_bestandsnaam(resultaat):
    """achternaam_voornaam_geboortedatum_overlijdensdatum (zonder .pdf)."""
    delen = [
        resultaat.get("achternaam"),
        resultaat.get("voornaam"),
        resultaat.get("geboortedatum"),
        resultaat.get("overlijdensdatum"),
    ]
    return "_".join(veilig_deel(deel) for deel in delen)


def uniek_pad(map_, naam, extensie):
    """Voorkom overschrijven: voeg _2, _3, ... toe als de naam bestaat."""
    pad = map_ / f"{naam}{extensie}"
    teller = 2

    while pad.exists():
        pad = map_ / f"{naam}_{teller}{extensie}"
        teller += 1

    return pad


def is_stabiel(pad):
    """True als de bestandsgrootte niet meer verandert (kopieer klaar)."""
    try:
        eerste = pad.stat().st_size
        time.sleep(1)
        return eerste > 0 and eerste == pad.stat().st_size
    except OSError:
        return False


def maak_mappen():
    for map_ in (
        INVOER_DIR, KLAAR_DIR, CONTROLE_DIR, FOUT_DIR, RESULTATEN_DIR,
    ):
        map_.mkdir(parents=True, exist_ok=True)


# ============================================================
# VERWERKING
# ============================================================

def verwerk_pdf(pdf_pad):
    """Verwerk één PDF (alle pagina's) per overledene enkopieer/verplaats die."""
    print(f"\n>> {pdf_pad.name}")

    try:
        # Alle pagina's worden gelezen; 'overledenen' bevat één entry per persoon.
        resultaat = analyseer_document(str(pdf_pad))
        personen = resultaat.get("overledenen") or [resultaat]
        print(f"   {len(personen)} overledene(n) gevonden")

        # Het document is nu gesloten, dus verplaatsen kan op Windows.
        for nr, persoon in enumerate(personen, start=1):
            naam = maak_bestandsnaam(persoon)
            controle = bool(persoon.get("controle_nodig")) or bool(
                resultaat.get("onzekerheden")
            )
            doelmap = CONTROLE_DIR if controle else KLAAR_DIR

            doelpad = uniek_pad(doelmap, naam, ".pdf")
            json_pad = RESULTATEN_DIR / f"{doelpad.stem}.json"

            # Persoonsgegevens + documentcontext (kandidaten, document-onzekerheden)
            per_persoon = dict(persoon)
            per_persoon["kandidaten"] = resultaat.get("kandidaten", [])
            if resultaat.get("onzekerheden"):
                per_persoon.setdefault("onzekerheden", []).extend(
                    resultaat["onzekerheden"]
                )

            json_pad.write_text(
                json.dumps(per_persoon, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            if len(personen) == 1 or nr == len(personen):
                # Laatste (of enige) persoon: verplaats het origineel zelf
                shutil.move(str(pdf_pad), str(doelpad))
            else:
                # Meerdere personen: elk krijgt een eigen kopie
                shutil.copy2(str(pdf_pad), str(doelpad))

            status = "CONTROLE NODIG" if controle else "OK"
            print(f"   Overledene {nr} - {status}: {doelpad}")

            for melding in persoon.get("onzekerheden", []):
                print(f"   - {melding}")

        if resultaat.get("onzekerheden"):
            for melding in resultaat["onzekerheden"]:
                print(f"   - {melding}")

    except Exception as fout:
        print(f"   FOUT: {fout}")
        traceback.print_exc()

        try:
            doelpad = uniek_pad(FOUT_DIR, pdf_pad.stem, pdf_pad.suffix)
            shutil.move(str(pdf_pad), str(doelpad))
            print(f"   Verplaatst naar {doelpad}")
        except Exception as verplaats_fout:
            print(f"   Kon PDF niet verplaatsen: {verplaats_fout}")


def verwerk_map():
    """Verwerk alle PDF's die nu in pdfs/ staan. Geeft het aantal terug."""
    aantal = 0

    for pdf_pad in sorted(INVOER_DIR.glob("*.pdf")):
        if not is_stabiel(pdf_pad):
            continue

        verwerk_pdf(pdf_pad)
        aantal += 1

    return aantal


def main():
    parser = argparse.ArgumentParser(description="Doodsprentjes extractor")
    parser.add_argument(
        "--eenmalig",
        action="store_true",
        help="verwerk de huidige PDF's en stop (niet blijven wachten)",
    )
    args = parser.parse_args()

    setup_logging()  # logt naar logs/ai_extractor.log
    maak_mappen()

    if args.eenmalig:
        aantal = verwerk_map()
        print(f"\nKlaar: {aantal} PDF('s) verwerkt.")
        return

    print(f"Wacht op PDF's in {INVOER_DIR.resolve()} (Ctrl+C om te stoppen)")

    try:
        while True:
            if verwerk_map() == 0:
                time.sleep(CONTROLE_INTERVAL)
    except KeyboardInterrupt:
        print("\nGestopt.")


if __name__ == "__main__":
    main()