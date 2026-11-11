"""
Configuratie en constanten van de AI-extractor.

Dit bestand heeft bewust GEEN neveneffecten bij het importeren: het maakt
geen mappen aan en configureert geen logging. Dat gebeurt pas wanneer
setup_logging() wordt aangeroepen (de losse scripts test_pdf.py en
standalone_hernoemen.py doen dat) of wanneer de GSW-backend zijn eigen
logbestand koppelt (zie gs_ai_tools.py).

Instellingen kunnen overschreven worden met omgevingsvariabelen:

    OLLAMA_MODEL              Ollama-model            (standaard qwen2.5vl:7b)
    OLLAMA_URL                chat-endpoint van Ollama
    OLLAMA_NUM_CTX            contextgrootte          (standaard 8192)
    OLLAMA_NUM_PREDICT        maximale antwoordlengte (standaard 800)
    GS_MAX_AFBEELDING_ZIJDE   langste zijde (px) van de afbeelding voor het model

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

MODEL = os.environ.get("OLLAMA_MODEL") or "qwen2.5vl:7b"

# Context en maximale antwoordlengte. De afbeelding en OCR-tekst
# kosten veel tokens; 4096 was te krap en kapte de prompt af.
NUM_CTX = _env_int("OLLAMA_NUM_CTX", 8192)
NUM_PREDICT = _env_int("OLLAMA_NUM_PREDICT", 800)

# Langste zijde (in pixels) van de afbeelding die naar het model gaat.
MAX_AFBEELDING_ZIJDE = _env_int("GS_MAX_AFBEELDING_ZIJDE", 1280)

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
]

PERSOONSVELDEN = [
    "voornaam",
    "achternaam",
    "geboortedatum",
    "overlijdensdatum",
    "geboorteplaats",
    "overlijdensplaats",
]

TUSSENVOEGSELS = {
    "van", "de", "den", "der", "te", "ten", "ter",
    "vande", "vander", "vanden", "du", "le", "la", "het",
}
