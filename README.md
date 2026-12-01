# GenScan (GSW) met AI-extractor

Deze tool verwerkt gescande doodsprentjes en overlijdensberichten (PDF of JPG):

1. Ze **leest** het document: RapidOCR haalt de tekst eruit, een **lokaal vision-model via Ollama**
   bepaalt wie de overledene is (en niet de echtgenoot, ouder of drukker) en vult naam,
   geboorte- en overlijdensdatum en -plaats in.
2. Ze **uploadt** het resultaat samen met een afbeelding naar de Wordpress-site, waar vrijwilligers
   de gegevens nakijken (vier-ogenprincipe).
3. Ze **downloadt** de nagekeken gegevens en hernoemt het originele bestand.

Alles van de AI-extractie draait lokaal: er wordt niets naar een externe AI-dienst gestuurd.

## Wat is er veranderd t.o.v. de oude backend?

Alleen de manier waarop gegevens uit het document gehaald worden. Vroeger deed Tesseract de OCR en
zochten regex-regels naar de naam en datums. Dat is vervangen door de AI-extractor
(`ai_extractor/`, aangestuurd via `gs_ai_tools.py`). Op de plek in `gs_processor.py` waar de OCR
stond, wordt nu de AI aangeroepen.

Alles hierna is **ongewijzigd**: bestandsnaam-sjablonen, gezichtsdetectie, gender op voornaam,
notities (oud-strijder enz.), Wordpress-upload en -download, database, Excel-index, watermerk,
afdelingen en quota.

Gevolgen:

- **Tesseract is niet meer nodig.** `gs_ocr_tools.py` blijft bestaan maar wordt niet meer gebruikt.
- Informatie die al in de **bestandsnaam** staat (via het sjabloon van de afdeling) blijft voorrang
  houden. De AI vult alleen aan wat nog leeg is.
- Er wordt **één pagina** geanalyseerd (standaard de eerste), zoals in genscan2. Oude backend
  las alle pagina's samen. Staan de gegevens op de achterkant van een document met 2 pagina's,
  stel dan `page_index = 1` in (zie Instellingen).
- Als de AI twijfelt, gokt ze een beste inschatting (zie `gegokt_velden` in het JSON-bestand). Op de
  website zie je dat verschil niet: de vrijwilligers controleren altijd, maar let hierop bij het nakijken.

## Vereisten

| Wat | Waarom |
|---|---|
| **Python 3.13** | de backend is hierop vastgepind (`pyproject.toml`) |
| **[Ollama](https://ollama.com)** | draait het AI-model |
| **Poppler voor Windows** | de backend zet PDF-pagina's om naar afbeeldingen (`pdf2image`) |
| **GPU (sterk aanbevolen)** | op alleen CPU duurt één document met het 7B-model minuten |
| ~6 GB schijfruimte, 8 GB RAM/VRAM | voor het model |
| Internet bij installatie | voor pakketten en model |

## Installatie (Windows)

Open PowerShell in de projectmap.

### 1. Python-omgeving

Maak een **nieuwe** virtuele omgeving. Hergebruik geen oude `.venv` uit genscan2 (die draaide op
Python 3.14 en venvs zijn niet verplaatsbaar).

```powershell
py -3.13 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

Gebruik `python -m pip` (niet alleen `pip`): dat werkt ook als beveiligingssoftware `pip.exe` blokkeert.

### 2. Ollama en het model

Installeer Ollama, start het, en haal het model op:

```powershell
ollama pull qwen2.5vl:7b
ollama list        # controleer dat het model er staat
```

### 3. Poppler

Download Poppler voor Windows en pak het uit zodat deze map bestaat:

```
<projectmap>\poppler\Library\bin
```

Of zet de `bin`-map van Poppler in je `PATH`.

### 4. Configuratie

- Kopieer `config.default` naar `config`. Stel `[WORDPRESS] site` en
  **`[FOLDERS] working_folder`** in; dat laatste is de map waarin de documenten
  (`divisions\...`), logs en uploads staan. Zie `config.default` voor uitleg bij elke optie.
- Maak `.env` op basis van `.env.example` en vul `WP_USER` en `WP_API` in. Deel of commit `.env`
  nooit; het staat in `.gitignore`.

### 5. Het ontbrekende bestand `feestdagen.py`

`ai_extractor/prompts.py` importeert `feestdagen.py`, maar dat bestand zat **niet** in de
aangeleverde `genscan2.zip`. Zonder dat bestand start de extractor niet. Ik heb een
**plaatshouder** gemaakt (`ai_extractor/feestdagen.py`) die een lege hint teruggeeft, zodat alles
werkt maar zonder feestdag-hint. **Heb je het echte bestand? Kopieer het over de plaatshouder heen.**

## Starten

1. **Start Ollama** (de app, of `ollama serve` in een apart venster).
2. Activeer de omgeving en start:

```powershell
.venv\Scripts\activate
python gsw.py
```

Draait de app eenmalig of doorlopend? Dat bepaalt `[PROCESS] run_once` in `config`. Stoppen doe je met
`Ctrl+C`. Per document zie je in de console `AI-analyse bezig...`; dat duurt even. Als de AI
twijfelt, volgt een gele regel `AI twijfelt, extra nakijken: ...`.

Elke cyclus controleert de backend eerst of Ollama bereikbaar is en het model bestaat. Zo niet, dan
krijg je een duidelijke melding, wordt het **uploaden** overgeslagen en blijven je documenten
gewoon staan. **Downloaden** werkt dan nog steeds.

### Eén document testen (zonder Wordpress)

```powershell
python test_pdf.py pad\naar\document.pdf
```

Het resultaat staat in `test_output\resultaat.json`. Handig om model of prompts uit te proberen.

### Losse modus: map bewaken en hernoemen (optioneel)

`standalone_hernoemen.py` is de oude `main.py` van genscan2: het bewaakt `pdfs\` en hernoemt naar
`achternaam_voornaam_geboorte_overlijden.pdf` in `pdf_done\` (of `pdf_controle\` / `pdf_fout\`).
Het staat los van Wordpress en de backend.

```powershell
python standalone_hernoemen.py --eenmalig
```

## Documenten klaarzetten

Zet scans (PDF of JPG) in de werkmap, onder `divisions\<afdeling>\...`. Submappen mogen. Heeft de
map of een submap het woord `bidprentje` (of een andere bekende benaming) in de naam, dan wordt het
document zo behandeld. Mappen die met `_` beginnen (bv. `_ignore`) worden overgeslagen.

## Instellingen voor de AI (`[AI]` in `config`)

| Optie | Standaard | Betekenis |
|---|---|---|
| `model` | `qwen2.5vl:7b` | Ollama-model. `qwen2.5vl:3b` is sneller, maar maakt meer fouten. `qwen2.5vl:32b` is nauwkeuriger en veel zwaarder. |
| `ollama_url` | `http://localhost:11434/api/chat` | adres van Ollama |
| `num_ctx` / `num_predict` | 8192 / 800 | context- en antwoordgrootte |
| `max_image_side` | 1280 | langste zijde van de afbeelding voor het model. **Kleiner (bv. 768) = sneller.** |
| `page_index` | 0 | welke pagina van de PDF (0 = eerste) |
| `save_results` | true | bewaar per document het volledige AI-resultaat als JSON |
| `results_folder` | `ai_results` | map daarvoor, in de werkmap |

Wil je de instructies voor het model aanpassen? Dat doe je in `ai_extractor/prompts.py`.

## Mappen en bestanden

In de **werkmap** (`working_folder`):

| Map | Inhoud |
|---|---|
| `divisions\` | invoer: de te verwerken documenten per afdeling |
| `uploads\` | tijdelijke webafbeeldingen |
| `logs\` | `gsw.log` (backend) en `ai_extractor.log` (AI, per pagina en per AI-ronde) |
| `ai_results\` | JSON per document: kandidaten, gekozen overledene, bewijs, onzekerheden, `gegokt_velden`, OCR-tekst |
| `failed\`, `debug\` | zoals voorheen |

De JSON-bestanden en logs bevatten de volledige OCR-tekst van de scans, dus persoonsgegevens.
Bewaar ze zorgvuldig. Bij grote aantallen (tienduizenden) kun je `ai_results\` en de logs
periodiek opruimen.

## Wat als de AI een document niet kan verwerken?

- **Ollama uit of model ontbreekt:** het uploaden wordt die cyclus overgeslagen met een melding.
- **Fout bij één document** (bv. het model geeft drie keer onbruikbaar antwoord): het document
  blijft staan, krijgt een rode melding, en wordt de **volgende cyclus opnieuw** geprobeerd. De
  rest gaat gewoon door. Het staat in `logs\ai_extractor.log` en `gsw.log`.
- **Kapotte PDF of afbeelding te klein:** zoals voorheen naar `_corrupt`.

## Problemen oplossen

| Melding of probleem | Oorzaak en oplossing |
|---|---|
| `Ollama is niet bereikbaar` | Ollama draait niet. Start de Ollama-app of `ollama serve`. |
| `Het model '...' staat niet in Ollama` | Draai `ollama pull qwen2.5vl:7b` of zet `model` in `[AI]` op iets uit `ollama list`. |
| `AI-extractor kan niet geladen worden` | Omgeving niet actief of installatie mislukt. Activeer `.venv` en draai `python -m pip install -r requirements.txt`. |
| `DLL load failed ... Application Control policy` | Beveiligingssoftware blokkeert een bibliotheek. Gebruik een venv op een toegestane plek of vraag de beheerder. |
| `Script is already running or lock file not cleared properly` | Er draait al een instantie, of de vorige stopte niet netjes. Controleer dat er niets draait en verwijder dan `gsw.lock`. |
| Poppler-/`pdf2image`-fout | Poppler ontbreekt: zie stap 3. |
| Het duurt minuten per document | Normaal op CPU of met een groot model. Zie `max_image_side`, kleiner model, of een GPU (`ollama ps` moet `GPU` tonen). Volg de voortgang met `Get-Content logs\ai_extractor.log -Wait -Tail 20`. |
| Log: `Prompt zit tegen num_ctx aan` | Prompt wordt afgekapt: verlaag `max_image_side` of verhoog `num_ctx`. |
| Log: `Antwoord afgekapt door num_predict` | Verhoog `num_predict`. |

## Projectstructuur

```
gsw.py                    startpunt van de backend
gs_processor.py           upload-/downloadproces (hier wordt de AI aangeroepen)
gs_ai_tools.py            koppeling tussen backend en AI-extractor (NIEUW)
ai_extractor/             AI-extractor uit genscan2
  config.py               instellingen (geen neveneffecten bij import)
  prompts.py              alle instructies voor het model
  feestdagen.py           PLAATSHOUDER, zie hierboven
  ocr.py                  PDF renderen, RapidOCR, uitsnede
  ollama_client.py        communicatie met Ollama
  normalisatie.py         opschonen en valideren
  herstel.py              naam splitsen, tweede ronde, gokronde
  pipeline.py             analyseer_document() (alle pagina's, alle overledenen)
gs_*.py                   rest van de backend (Wordpress, database, bestanden, afbeeldingen, Excel)
test_pdf.py               één PDF testen
standalone_hernoemen.py   losse modus: map bewaken en hernoemen
config / config.default   lokale instellingen / voorbeeld
.env.example              voorbeeld voor Wordpress-inlogvariabelen
.env                      lokale Wordpress-gegevens (niet delen)
gsw.db                    lokale database
GSW\Gebruikershandleiding.pdf
```

## Frontend

De frontend is een Wordpress-site (alleen voor leden). Geregistreerde gebruikers kijken de gegevens
van de getoonde documenten na. Volgens het vier-ogenprincipe wordt elk document twee keer
bekeken, maar niemand krijgt een document te zien dat hij of zij al behandeld heeft.
