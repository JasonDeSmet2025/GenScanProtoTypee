"""
GenScan AI tools

Koppelt de lokale AI-extractor (map ai_extractor: RapidOCR + een vision-model
via Ollama) aan het GSW-uploadproces.

Dit vervangt de vroegere Tesseract + regex-extractie van naam, geboorte- en
overlijdensgegevens. Alles wat daarna kwam (gezichtsdetectie, gender,
notities, upload naar Wordpress, database, Excel-index, ...) is ongewijzigd.
"""

import json
import logging
import os
from logging.handlers import RotatingFileHandler

import emoji
import requests

import gs_config
from gs_helpers import (
    clean_city_names,
    join_data,
    validate_day,
    validate_month,
    validate_year,
)

logger = logging.getLogger("gsw_logger")

# De extractor wordt pas bij het eerste gebruik geladen (cv2, RapidOCR en
# pymupdf zijn zware imports) zodat de backend snel opstart en downloads
# gewoon werken als de AI-onderdelen ontbreken.
_EXTRACTOR = None


class AIExtractionError(Exception):
    """Technische fout tijdens de AI-extractie (Ollama uit, onleesbaar bestand, ...)."""


# --------------------------------------------------------------------------
# Laden en controleren
# --------------------------------------------------------------------------


def _apply_ai_settings():
    """
    Zet de [AI]-instellingen uit het config-bestand om naar omgevingsvariabelen.
    Moet gebeuren VOOR ai_extractor wordt geimporteerd, want ai_extractor.config
    leest die variabelen bij het importeren.
    """
    mapping = {
        "ai_model": "OLLAMA_MODEL",
        "ai_url": "OLLAMA_URL",
        "ai_num_ctx": "OLLAMA_NUM_CTX",
        "ai_num_predict": "OLLAMA_NUM_PREDICT",
        "ai_max_image_side": "GS_MAX_AFBEELDING_ZIJDE",
        "ai_max_images": "GS_MAX_AI_BEELDEN",
    }
    for key, env_name in mapping.items():
        value = gs_config.APP_CONFIG.get(key)
        if value not in (None, "", 0):
            os.environ[env_name] = str(value)
            logger.debug("%15s: %s=%s", "AI setting", env_name, value)


def _attach_logger():
    """
    Laat de logregels van ai_extractor in logs/ai_extractor.log terechtkomen,
    naast gsw.log. De extractor heeft daar zijn eigen, uitgebreide logging.
    """
    ai_logger = logging.getLogger("ai_extractor")
    if any(getattr(h, "_gsw_ai_handler", False) for h in ai_logger.handlers):
        return

    logs_folder = gs_config.APP_CONFIG["logs_folder"]
    os.makedirs(logs_folder, exist_ok=True)

    handler = RotatingFileHandler(
        os.path.join(logs_folder, "ai_extractor.log"),
        maxBytes=50 * 1024 * 1024,
        backupCount=20,
        encoding="utf-8",
    )
    handler._gsw_ai_handler = True  # pylint: disable=protected-access
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    ai_logger.addHandler(handler)
    ai_logger.setLevel(
        logging.DEBUG
        if gs_config.APP_CONFIG.get("loglevel") == "DEBUG"
        else logging.INFO
    )
    ai_logger.propagate = False


def _load_extractor():
    """Laad analyseer_document() uit ai_extractor (eenmalig)."""
    global _EXTRACTOR  # pylint: disable=global-statement

    if _EXTRACTOR is None:
        _apply_ai_settings()
        _attach_logger()
        # pylint: disable-next=import-outside-toplevel
        from ai_extractor import analyseer_document

        _EXTRACTOR = analyseer_document

    return _EXTRACTOR


def ai_is_ready():
    """
    Controleer of de AI-extractor kan werken: pakketten aanwezig, Ollama
    bereikbaar en het gekozen model opgehaald.

    Return:
      (ok, message): ok is True/False, message is een Nederlandse melding
    """
    try:
        _load_extractor()
    except (ImportError, OSError) as err:
        logger.error("AI extractor can't be loaded: %s", err)
        return False, (
            f"AI-extractor kan niet geladen worden ({err}). "
            "Draai: python -m pip install -r requirements.txt"
        )

    # pylint: disable-next=import-outside-toplevel
    from ai_extractor import config as ai_config

    base_url = ai_config.OLLAMA_URL.split("/api/")[0]
    try:
        response = requests.get(f"{base_url}/api/tags", timeout=5)
        response.raise_for_status()
        installed = [m.get("name", "") for m in response.json().get("models", [])]
    except (requests.RequestException, ValueError) as err:
        logger.error("Ollama not reachable at %s: %s", base_url, err)
        return False, (
            f"Ollama is niet bereikbaar op {base_url}. "
            "Start de Ollama-app (of 'ollama serve') en probeer opnieuw."
        )

    model = ai_config.MODEL
    if model not in installed and f"{model}:latest" not in installed:
        logger.error("Ollama model %s not installed", model)
        return False, (
            f"Het model '{model}' staat niet in Ollama. Draai: ollama pull {model}"
        )

    logger.info("AI extractor ready (model %s)", model)
    return True, f"AI-extractor klaar (model {model})"


# --------------------------------------------------------------------------
# Resultaat omzetten naar het Obituary-object
# --------------------------------------------------------------------------


def _is_empty(value):
    """True voor '', None en 0 (zo kent het Obituary-object 'nog niet ingevuld')."""
    return value in ("", None, 0)


def _fill_text(obituary, attribute, value, normalize=None):
    """Vul een tekstveld alleen in als het nog leeg is (info uit bestandsnaam wint)."""
    if not _is_empty(getattr(obituary, attribute)):
        logger.debug("%15s: %s (kept from filename)", attribute, getattr(obituary, attribute))
        return

    if not isinstance(value, str) or not value.strip():
        return

    value = value.strip()
    if normalize:
        value = normalize(value)
    setattr(obituary, attribute, value)
    logger.debug("%15s: %s (from AI)", attribute, value)


def _name_case(name):
    """Namen die helemaal in hoofdletters staan krijgen een hoofdletter per woord."""
    return name.title() if len(name) > 1 and name.isupper() else name


def _fill_date(obituary, prefix, iso_date):
    """
    Zet een ISO-datum (YYYY-MM-DD) om naar jaar/maand/dag op het Obituary-object.

    Alleen lege velden worden ingevuld. Een deel dat nog steeds leeg is wordt
    None, net zoals de oude regex-extractie deed.
    """
    parts = {"year": None, "month": None, "day": None}

    if isinstance(iso_date, str):
        pieces = iso_date.strip().split("-")
        if len(pieces) == 3:
            parts["year"] = validate_year(pieces[0])
            parts["month"] = validate_month(pieces[1])
            parts["day"] = validate_day(pieces[2])

    for part, value in parts.items():
        attribute = f"{prefix}_{part}"
        if _is_empty(getattr(obituary, attribute)):
            setattr(obituary, attribute, value)


def _readable_text(ocr_text):
    """Leesbare tekst voor de Wordpress-post, in dezelfde vorm als voorheen."""
    lines = [line.strip() for line in ocr_text.splitlines() if line.strip()]
    text = "\n" + "".join(f" {line} \n" for line in lines)
    return emoji.replace_emoji(text, replace="")


def apply_ai_result(obituary, result):
    """
    Zet het resultaat van de AI-extractor over op het Obituary-object.

    Informatie die al uit de bestandsnaam kwam blijft voorrang houden, zoals
    in de oude werkwijze.
    """
    # Documenttype: stond er een expliciet typekeyword in het pad (bp/ob/kb/ko),
    # dan blijft dat winnen. Staat er niets in het pad (standaard 'rb'), dan
    # neemt de AI-detectie het stokje over.
    ai_type = result.get("documenttype")
    if ai_type in ("rb", "bp", "ob", "kb", "ko") and obituary.obituary_type == "rb":
        obituary.obituary_type = ai_type
        logger.debug("%15s: %s (from AI)", "obituary_type", ai_type)

    # Geslacht op basis van de Paginatext (aanspreekvormen, titels). De
    # lookup op voornaam in de database gebeurt later en gaat daar boven;
    # deze waarde is de opvolger wanneer de database het niet weet.
    ai_gender = result.get("geslacht")
    if ai_gender in ("M", "V", "X"):
        obituary.ai_gender = ai_gender
        logger.debug("%15s: %s (from AI)", "ai_gender", ai_gender)

    _fill_text(obituary, "first_name", result.get("voornaam"), _name_case)
    _fill_text(obituary, "last_name", result.get("achternaam"), _name_case)
    _fill_text(obituary, "birth_place", result.get("geboorteplaats"), clean_city_names)
    _fill_text(obituary, "death_place", result.get("overlijdensplaats"), clean_city_names)
    _fill_date(obituary, "birth", result.get("geboortedatum"))
    _fill_date(obituary, "death", result.get("overlijdensdatum"))
    for partner_number in range(1, 4):
        for name_part in ("first_name", "last_name"):
            attribute = f"partner{partner_number}_{name_part}"
            _fill_text(obituary, attribute, result.get(attribute), _name_case)

    # De OCR-tekst: 'content' wordt getoond op de website, 'ocr_text' (woorden
    # met underscores) wordt gebruikt voor o.a. de notities (oud-strijder, ...).
    # Alleen invullen als er nog geen tekst staat: de processor zet eerst de
    # ingebedde tekst van een doorzoekbare pdf, en die blijft voorrang houden.
    if not obituary.content:
        ocr_text = result.get("rapidocr_tekst") or ""
        obituary.content = _readable_text(ocr_text)
        obituary.ocr_text = join_data(ocr_text)


def save_ai_result(obituary, result):
    """
    Bewaar het volledige AI-resultaat als JSON (kandidaten, bewijs, onzekerheden,
    gegokte velden). Handig om achteraf te zien waarom de AI iets koos.
    """
    if not gs_config.APP_CONFIG.get("ai_save_results", True):
        return

    folder = gs_config.APP_CONFIG["ai_results_folder"]
    # De coordinaten van elke tekstregel maken de bestanden groot en zijn
    # voor controle achteraf niet nodig.
    data = {key: value for key, value in result.items() if key != "rapidocr_regels"}
    data["bestand"] = obituary.file_path

    try:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{obituary.obituary_id}.json")
        with open(path, "w", encoding="utf-8") as json_file:
            json.dump(data, json_file, ensure_ascii=False, indent=2)
        logger.debug("%15s: %s", "AI result saved", path)
    except OSError as err:
        # Een mislukte kopie voor controle mag het uploaden niet tegenhouden.
        logger.warning("Could not save AI result JSON: %s", err)


# --------------------------------------------------------------------------
# Hoofdfunctie
# --------------------------------------------------------------------------


def extract_info_with_ai(obituary):
    """
    Analyseer het volledige document (alle pagina's) met de AI-extractor.

    De persoonsgegevens worden hier NIET meer toegepast: het document kan
    over meerdere overledenen gaan. Het resultaat bevat daarom een lijst
    'overledenen'; de processor maakt per persoon een eigen Obituary aan
    en roept daarvoor apply_ai_result() en save_ai_result() op.

    Enkel de document-gegevens (OCR-tekst voor content/ocr_text) worden
    meteen op het meegegeven Obituary-object gezet; de extra personen
    kopiëren die daarna over.

    Parameters:
      obituary (Obituary object): het te verwerken document (PDF of JPG)

    Return:
      result (dict): het AI-resultaat met 'overledenen' (lijst van dicts,
        elk met onzekerheden en eventueel 'gegokt_velden')

    Raises:
      AIExtractionError: bij een technische fout (Ollama uit, onleesbaar bestand)
    """
    analyse_document = _load_extractor()

    try:
        import pymupdf  # pylint: disable=import-outside-toplevel

        # pymupdf opent zowel PDF als JPG (een afbeelding is een document van 1 pagina)
        with pymupdf.open(obituary.file_path) as document:
            if document.page_count == 0:
                raise AIExtractionError("Het document heeft geen pagina's.")

            logger.debug(
                "%15s: %s pagina('s)", "AI analysis", document.page_count
            )

        # analyseer_document opent het bestand zelf (ook JPG = 1 pagina)
        result = analyse_document(obituary.file_path)

    except AIExtractionError:
        raise
    except Exception as err:  # pylint: disable=broad-exception-caught
        logger.error(
            "AI extraction failed for %s: %s", obituary.file_name, err, exc_info=True
        )
        raise AIExtractionError(str(err)) from err

    # Zet de persoonslijst op een consistente vorm (oud eenpersoonsresultaat
    # wordt omgezet naar één persoon in de lijst).
    persons = result.get("overledenen")
    if not isinstance(persons, list) or not persons:
        persons = [result]
        result["overledenen"] = persons

    # Document-tekst onmiddellijk zetten: de processor laat de extra
    # personen deze waarde overnemen.
    ocr_text = result.get("rapidocr_tekst") or ""
    obituary.content = _readable_text(ocr_text)
    obituary.ocr_text = join_data(ocr_text)

    logger.info(
        "AI result: %s overledene(n) gevonden in %s",
        len(persons),
        obituary.file_name,
    )

    return result


def ai_result_for_person(document_result, person):
    """
    Maak van één persoon uit een documentresultaat een apart resultaat-dict
    met dezelfde velden als het oude eenpersoonsresultaat, zodat
    apply_ai_result() en save_ai_result() onveranderd werken.
    """
    result = dict(person)
    result["kandidaten"] = document_result.get("kandidaten", [])
    result["documenttype"] = document_result.get("documenttype")
    result["overleden"] = document_result.get("overleden")
    result["rapidocr_tekst"] = document_result.get("rapidocr_tekst", "")
    result["rapidocr_regels"] = document_result.get("rapidocr_regels", [])
    return result
