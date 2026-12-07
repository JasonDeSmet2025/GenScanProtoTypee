"""
Configuratie en constanten van de AI-extractor.

Dit bestand heeft bewust GEEN neveneffecten bij het importeren: het maakt
geen mappen aan en configureert geen logging. Dat gebeurt pas wanneer
setup_logging() wordt aangeroepen (de losse scripts test_pdf.py en
standalone_hernoemen.py doen dat) of wanneer de GSW-backend zijn eigen
logbestand koppelt (zie gs_ai_tools.py).

Instellingen kunnen overschreven worden met omgevingsvariabelen:

    OLLAMA_MODEL              Ollama-model            (standaard qwen3-vl:8b-instruct)
    OLLAMA_URL                chat-endpoint van Ollama
    OLLAMA_NUM_CTX            contextgrootte          (standaard 8192)
    OLLAMA_NUM_PREDICT        maximale antwoordlengte (standaard 800)
    GS_MAX_AFBEELDING_ZIJDE   langste zijde (px) van de afbeelding voor het model
    GS_MAX_AI_BEELDEN         max. aantal pagina-afbeeldingen per AI-vraag (standaard 4)

In de GSW-backend zet je die via de [AI]-sectie in het bestand 'config'.
"""

import logging
import os
from pathlib import Path


def _env_int(naam, standaard):
    """Lees een geheel getal uit een omgevingsvariabele."""
    waarde = os.environ.get(naam, "").strip()

    try:
        return int(waarde) if waarde else standaard
    except ValueError:
        return standaard


OLLAMA_URL = os.environ.get("OLLAMA_URL") or "http://localhost:11434/api/chat"

MODEL = os.environ.get("OLLAMA_MODEL") or "qwen3-vl:8b-instruct"

# Context en maximale antwoordlengte. De afbeelding en OCR-tekst
# kosten veel tokens; 4096 was te krap en kapte de prompt af.
NUM_CTX = _env_int("OLLAMA_NUM_CTX", 8192)
NUM_PREDICT = _env_int("OLLAMA_NUM_PREDICT", 800)

# Langste zijde (in pixels) van de afbeelding die naar het model gaat.
MAX_AFBEELDING_ZIJDE = _env_int("GS_MAX_AFBEELDING_ZIJDE", 1280)

# Maximaal aantal pagina-afbeeldingen dat in één AI-vraag gaat.
# OCR-tekst wordt wél van alle pagina's meegestuurd; alleen de
# afbeeldingen worden bij zeer lange documenten afgekapt.
MAX_AI_BEELDEN = _env_int("GS_MAX_AI_BEELDEN", 4)

OUTPUT_DIR = Path("test_output")
LOG_DIR = Path("logs")

# PDF's waarbij het model moest gokken of gegevens ontbreken, komen
# hier terecht zodat je ze handmatig kunt controleren (alleen in
# standalone_hernoemen.py; de GSW-backend heeft de review op de website).
PDF_CONTROLE_DIR = Path("pdf_controle")


def setup_logging(log_dir=None, level=logging.INFO):
    """
    Log naar een bestand in plaats van naar de terminal.

    Wordt aangeroepen door de losse scripts. De GSW-backend gebruikt
    dit niet maar koppelt zijn eigen logbestand aan de logger
    'ai_extractor'.
    """
    map_ = Path(log_dir) if log_dir else LOG_DIR
    map_.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        filename=str(map_ / "ai_extractor.log"),
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        encoding="utf-8",
    )


VERWACHTE_VELDEN = [
    "kandidaten",
    "documenttype",
    "geslacht",
    "gekozen_overledene",
    "voornaam",
    "achternaam",
    "geboortedatum",
    "overlijdensdatum",
    "geboorteplaats",
    "overlijdensplaats",
    "overleden",
    "bewijs_overlijden",
    "onzekerheden",
    "partner1_first_name",
    "partner1_last_name",
    "partner2_first_name",
    "partner2_last_name",
    "partner3_first_name",
    "partner3_last_name",
]

PERSOONSVELDEN = [
    "voornaam",
    "achternaam",
    "geboortedatum",
    "overlijdensdatum",
    "geboorteplaats",
    "overlijdensplaats",
]

# Synoniemen voor het documenttype zoals het model dat mag invullen.
# De codes komen overeen met obituary_type in de GSW-backend:
# rb=rouwbrief, bp=bidprentje, ob=overlijdensbericht,
# kb=krantenbericht, ko=krantenoverlijdensbericht.
DOCUMENTTYPE_SYNONYMEN = {
    "rouwbrief": "rb",
    "rouwkaart": "rb",
    "doodsbrief": "rb",
    "bidprentje": "bp",
    "doodsprentje": "bp",
    "gebedprentje": "bp",
    "prentje": "bp",
    "overlijdensbericht": "ob",
    "doodsbericht": "ob",
    "rouwbericht": "ob",
    "krantenbericht": "kb",
    "krantenknipsel": "kb",
    "krantenoverlijdensbericht": "ko",
}

# Synoniemen voor het geslacht van de overledene: M=mannelijk,
# V=vrouwelijk, X=onbekend of niet eenduidig.
GESLACHT_SYNONYMEN = {
    "m": "M",
    "man": "M",
    "mannelijk": "M",
    "male": "M",
    "hij": "M",
    "v": "V",
    "vrouw": "V",
    "vrouwelijk": "V",
    "female": "V",
    "zij": "V",
    "x": "X",
    "onbekend": "X",
    "onzeker": "X",
    "unknown": "X",
}

PARTNERVELDEN = [
    "partner1_first_name",
    "partner1_last_name",
    "partner2_first_name",
    "partner2_last_name",
    "partner3_first_name",
    "partner3_last_name",
]

HERSTELVELDEN = [
    "gekozen_overledene",
    *PERSOONSVELDEN,
    "geslacht",
    "bewijs_overlijden",
    *PARTNERVELDEN,
]

GOKVELDEN = [*PERSOONSVELDEN, "geslacht", *PARTNERVELDEN]

# Velden van één persoon in de "overledenen"-lijst.
PER_PERSOON_VELDEN = [
    "gekozen_overledene",
    "voornaam",
    "achternaam",
    "geslacht",
    "geboortedatum",
    "overlijdensdatum",
    "geboorteplaats",
    "overlijdensplaats",
    "bewijs_overlijden",
    "onzekerheden",
    *PARTNERVELDEN,
]

TUSSENVOEGSELS = {
    "van", "de", "den", "der", "te", "ten", "ter",
    "vande", "vander", "vanden", "du", "le", "la", "het",
}
