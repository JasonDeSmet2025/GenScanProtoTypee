# De AI-extractor (`ai_extractor/`)

Deze map haalt de gegevens uit een gescand doodsprentje of overlijdensbericht. De GSW-backend
(`gs_processor.py`) roept één functie aan: `analyseer_document(pad)`. Die werkt in twee fasen:
**visueel** (pagina's renderen en OCR) en **analyseren** (AI + correcties).

## Wat `analyseer_document()` doet

1. **Alle pagina's renderen** — PyMuPDF zet elke pagina om naar een afbeelding (`ocr.py`).
2. **RapidOCR op elke pagina** — tekst plus coördinaten en betrouwbaarheidsscore.
3. **Uitsnede maken** — rond de OCR-tekst wordt een uitsnede gemaakt en verkleind tot
   `max_image_side` (standaard 1280 px). Dat is meestal één leesbare tekstkolom in plaats van de
   hele scan.
4. **Eén AI-aanroep** — het eerste prompt (`prompts.py`) gaat mee met maximaal `max_images`
   (standaard 4) pagina-afbeeldingen **plus de OCR-tekst van alle pagina's**. Het model antwoordt
   in JSON: kandidaten met rol (overledene, echtgenoot, …), en per kandidaat de gegevens met
   bewijs.
5. **Normaliseren** (`normalisatie.py`) — datums, typografie en veldnamen opschonen; onbruikbare
   waarden weg.
6. **Valse overledenen wegfilteren** — staat iemand die het model zelf als levend (bv. echtgenoot)
   bestempelde toch tussen de overledenen, dan wordt die persoon verwijderd.
7. **Per overledene, in volgorde:**
   - `splits_gekozen_naam` — volledige naam → voornaam / tussenvoegsel / achternaam (Nederlandse
     tussenvoegsels zoals `van der`, `de` worden herkend).
   - `herstel_ontbrekende_gegevens` — een **tweede AI-ronde** alleen voor de nog lege velden van
     deze persoon.
   - `gok_ontbrekende_gegevens` — een **gokronde** voor wat dan nog leeg is (bv. een
     overlijdensdatum afleiden uit "bedroevenderwijze overleden op …"). Wat er gegokt is, komt in
     `gegokt_velden` te staan en in de log.
8. **Partner tergvullen** — noemde het model de echtgenoot als kandidaat maar bleef `partner1_*`
   leeg, dan wordt die naam deterministisch overgenomen (geen AI meer).

Resultaat: één dict met `overledenen` (lijst; één entry per persoon), plus documentbrede
`kandidaten`, `onzekerheden` en de OCR-tekst.

## Wat de backend ermee doet (`gs_processor.py` via `gs_ai_tools.py`)

- Informatie uit de **bestandsnaam** (afdelingssjabloon) blijft leidend; de AI vult alleen lege
  velden. Bij ingebedde (zoekbare) PDF-tekst blijft die tekst de voorkeur voor de inhoud.
- **Per overledene** wordt een eigen Wordpress-bericht gemaakt met eigen webafbeelding en eigen
  JSON in `ai_results\`.
- De AI geeft géén "twijfelvlag" door aan de website: `controle_nodig` wordt bewust op `False`
  gezet. Nakijken is een menselijke workflow, geen AI-confidence-vlag. Twijfels staan alleen in
  de log en het JSON (`gegokt_velden`, `onzekerheden`).
- **Loopt de AI vast** (Ollama uit, model weg, of het model geeft drie keer onbruikbaar antwoord):
  er komt een rode melding `AI-analyse mislukt`, het document **blijft staan** en wordt de
  volgende cyclus opnieuw geprobeerd.

## Bestanden in deze map

| Bestand | Wat het doet |
|---|---|
| `pipeline.py` | de flow hierboven; `analyseer_document()`. `analyseer_pagina()` is een oude compatibiliteitswrapper voor één pagina |
| `ocr.py` | PDF renderen (PyMuPDF), RapidOCR, tekst-uitsnede, leesvolgorde van kolommen |
| `prompts.py` | alle instructies aan het model (eerste ronde, herstelronde, gokronde) |
| `ollama_client.py` | HTTP naar Ollama, JSON-parsing, 3 pogingen, afkap-meldingen in de log |
| `normalisatie.py` | datums en tenalen opschonen, validatie, onzekerheden |
| `herstel.py` | naam splitsen, tweede AI-ronde, gokronde |
| `config.py` | instellingen en synoniemenlijsten (documenttypes, geslacht); wordt vanuit de backend via omgevingsvariabelen ingesteld |
| `feestdagen.py` | **plaatshouder** — het echte bestand uit genscan2 ontbreekt; geeft een lege hint |

## Instellingen

De backend zet de waarden uit `[AI]` in `config` om naar omgevingsvariabelen **voordat** deze map
geladen wordt (`gs_ai_tools.py`): `model` → `OLLAMA_MODEL`, `ollama_url` → `OLLAMA_URL`,
`num_ctx` / `num_predict`, `max_image_side` → `GS_MAX_AFBEELDING_ZIJDE` en
`max_images` → `GS_MAX_AI_BEELDEN`. Zonder die variabelen gebruikt `config.py` eigen
standaardwaarden.
