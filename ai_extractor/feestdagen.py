"""
Hint over feestdagen voor de prompts (prompts.py).

LET OP: DIT IS EEN PLAATSHOUDER.

prompts.py importeert `feestdagen_hint` uit dit bestand, maar het echte
feestdagen.py zat niet in de aangeleverde genscan2.zip. Zonder dit bestand
start de AI-extractor niet (ModuleNotFoundError).

Deze versie geeft een lege tekst terug, waardoor de prompts gewoon werken
maar zonder feestdag-hint. Heb je zelf een feestdagen.py (bijvoorbeeld om
"overleden op Kerstdag 1945" om te zetten naar een datum)? Kopieer dat
bestand dan over dit bestand heen. De functie moet blijven heten:

    feestdagen_hint(ocr_tekst) -> str
"""


def feestdagen_hint(ocr_tekst):
    """Geef een extra tekst voor de prompt terug (leeg = geen hint)."""
    return ""
