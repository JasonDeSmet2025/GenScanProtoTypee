"""Communicatie met Ollama en het inlezen van het JSON-antwoord."""

import json
import logging
import re

import requests

from .config import MODEL, NUM_CTX, NUM_PREDICT, OLLAMA_URL

logger = logging.getLogger(__name__)


def parse_json_antwoord(tekst):
    """Lees een JSON-object uit het antwoord van Ollama."""
    if not isinstance(tekst, str) or not tekst.strip():
        raise ValueError("Ollama gaf een leeg antwoord.")

    tekst = tekst.strip()

    # Vang eventuele Markdown-codeblokken op.
    tekst = re.sub(
        r"^\s*```(?:json)?\s*",
        "",
        tekst,
        flags=re.IGNORECASE,
    )
    tekst = re.sub(r"\s*```\s*$", "", tekst)

    try:
        data = json.loads(tekst)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass

    # Zoek een JSON-object als het model toch extra tekst gaf.
    begin = tekst.find("{")

    if begin != -1:
        decoder = json.JSONDecoder()

        try:
            data, _ = decoder.raw_decode(tekst[begin:])
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

    raise ValueError("Ollama gaf geen geldig JSON-object.")


def vraag_ollama(
    prompt,
    afbeelding_base64=None,
    num_predict=NUM_PREDICT,
    timeout=600,
    pogingen=3,
):
    """
    Vraag Ollama om een JSON-object met diagnostische logging.

    'afbeelding_base64' mag één base64-afbeelding zijn of een lijst
    van base64-afbeeldingen (bv. één per pagina van het document).
    """

    bericht = {
        "role": "user",
        "content": prompt,
    }

    if afbeelding_base64:
        if isinstance(afbeelding_base64, (str, bytes)):
            bericht["images"] = [afbeelding_base64]
        else:
            bericht["images"] = list(afbeelding_base64)

    laatste_fout = None

    for poging in range(pogingen):
        payload = {
            "model": MODEL,
            "messages": [bericht],
            "stream": False,
            # Geen format="json": dat veroorzaakte problemen bij de
            # eerdere beeldanalyse. JSON wordt via de prompt gevraagd.
            "options": {
                # Eerste poging deterministisch; bij een herpoging
                # lichte variatie, anders krijg je exact dezelfde fout.
                "temperature": 0 if poging == 0 else 0.3,
                "num_ctx": NUM_CTX,
                "num_predict": num_predict,
                "repeat_penalty": 1.1,
            },
        }

        try:
            antwoord = requests.post(
                OLLAMA_URL,
                json=payload,
                timeout=timeout,
            )

            logger.info(
                "Ollama HTTP-status: %s; poging %s/%s",
                antwoord.status_code,
                poging + 1,
                pogingen,
            )

            if not antwoord.ok:
                logger.error(
                    "Ollama HTTP-fout: %s",
                    antwoord.text[:2000],
                )
                antwoord.raise_for_status()

            data = antwoord.json()
            bericht_data = data.get("message") or {}
            inhoud = bericht_data.get("content") or ""

            prompt_tokens = data.get("prompt_eval_count")
            eval_tokens = data.get("eval_count")

            logger.info(
                "Ollama done=%r, done_reason=%r, "
                "prompt_eval_count=%r, eval_count=%r, "
                "inhoud_lengte=%s",
                data.get("done"),
                data.get("done_reason"),
                prompt_tokens,
                eval_tokens,
                len(inhoud),
            )

            # Waarschuwingen voor de twee klassieke oorzaken van
            # "onbekend": prompt afgekapt en antwoord afgekapt.
            if (
                isinstance(prompt_tokens, int)
                and prompt_tokens >= NUM_CTX - 50
            ):
                logger.warning(
                    "Prompt zit tegen num_ctx (%s) aan: mogelijk "
                    "afgekapt. Verklein de afbeelding of verhoog "
                    "NUM_CTX.",
                    NUM_CTX,
                )

            if data.get("done_reason") == "length":
                logger.warning(
                    "Antwoord afgekapt door num_predict (%s).",
                    num_predict,
                )

            if not inhoud.strip():
                logger.warning(
                    "Lege Ollama-respons: %s",
                    antwoord.text[:2000],
                )
                raise ValueError("Ollama gaf geen tekst terug.")

            return parse_json_antwoord(inhoud)

        except (
            requests.RequestException,
            ValueError,
        ) as fout:
            laatste_fout = fout

            logger.warning(
                "Ollama-poging %s/%s mislukt: %s",
                poging + 1,
                pogingen,
                fout,
            )

    raise RuntimeError(
        f"Ollama gaf na {pogingen} pogingen geen geldig antwoord: "
        f"{laatste_fout}"
    )