import unittest
from unittest.mock import patch

from ai_extractor.herstel import (
    gok_ontbrekende_gegevens,
    herstel_ontbrekende_gegevens,
)
from ai_extractor.ocr import maak_ocr_tekst
from ai_extractor.prompts import maak_gokprompt, maak_herstelprompt


def _regel(tekst, x1, y1, x2, y2, pagina=1):
    return {
        "tekst": tekst,
        "pagina": pagina,
        "coordinaten": [
            [x1, y1],
            [x2, y1],
            [x2, y2],
            [x1, y2],
        ],
    }


class TestMaakOcrTekst(unittest.TestCase):
    def test_reads_columns_top_to_bottom_then_left_to_right(self):
        regels = [
            _regel("Links boven", 10, 10, 35, 15),
            _regel("Rechts boven", 75, 10, 100, 15),
            _regel("Links onder", 10, 30, 35, 35),
            _regel("Rechts onder", 75, 30, 100, 35),
        ]

        self.assertEqual(
            maak_ocr_tekst(regels),
            "=== PAGINA 1 ===\n\n"
            "Links boven\nLinks onder\n\n"
            "Rechts boven\nRechts onder",
        )

    def test_keeps_single_column_order(self):
        regels = [
            _regel("Eerste", 10, 10, 35, 15),
            _regel("Tweede", 10, 30, 45, 35),
            _regel("Derde", 10, 50, 40, 55),
            _regel("Vierde", 10, 70, 42, 75),
        ]

        self.assertEqual(
            maak_ocr_tekst(regels),
            "=== PAGINA 1 ===\n\nEerste\nTweede\nDerde\nVierde",
        )


class TestPartnerRecoveryPrompt(unittest.TestCase):
    def test_partner_fields_are_requested_during_recovery(self):
        prompt = maak_herstelprompt(
            {},
            "Echtgenoot van Mevrouw X",
            "Persoon X",
            [{"naam": "Mevrouw X", "rol": "echtgenote"}],
        )

        self.assertIn("partner1_first_name", prompt)
        self.assertIn("partner3_last_name", prompt)
        self.assertIn("ook in als", prompt)
        self.assertIn('"rol": "echtgenote"', prompt)


class TestGuessPrompt(unittest.TestCase):
    def test_requires_a_best_estimate_for_ambiguous_values(self):
        prompt = maak_gokprompt(
            {},
            "Overleden op 7 juni 1965.",
            ["overlijdensdatum", "partner1_first_name"],
            "Fernand Wouters",
        )

        self.assertIn("vul ieder", prompt)
        self.assertIn("beredeneerde", prompt)
        self.assertIn("70%", prompt)


class TestGokOntbrekendeGegevens(unittest.TestCase):
    def test_guesses_death_and_partner_fields_without_setting_review_flag(self):
        resultaat = {
            "gekozen_overledene": "Fernand Wouters",
            "bewijs_overlijden": None,
            "onzekerheden": [],
            "overlijdensdatum": None,
            "overlijdensplaats": None,
            "partner1_first_name": None,
            "partner1_last_name": None,
            "partner2_first_name": None,
            "partner2_last_name": None,
            "partner3_first_name": None,
            "partner3_last_name": None,
        }

        with patch(
            "ai_extractor.herstel.vraag_ollama",
            return_value={
                "overlijdensdatum": "1965-06-07",
                "overlijdensplaats": "Beernem",
                "partner1_first_name": "Alma",
                "partner1_last_name": "Watteeuw",
            },
        ):
            uitkomst = gok_ontbrekende_gegevens(
                resultaat,
                "overleden op 7 juni 1965",
            )

        self.assertEqual(uitkomst["overlijdensdatum"], "1965-06-07")
        self.assertEqual(uitkomst["overlijdensplaats"], "Beernem")
        self.assertEqual(uitkomst["partner1_first_name"], "Alma")
        self.assertEqual(uitkomst["partner1_last_name"], "Watteeuw")
        self.assertIn("overlijdensdatum", uitkomst["gegokt_velden"])
        self.assertIn("partner1_first_name", uitkomst["gegokt_velden"])
        self.assertFalse(uitkomst["controle_nodig"])

    def test_uses_only_explicit_death_event_as_flagged_guess(self):
        ocr = (
            "Heer Fernand Wouters; Heer Emile Watteeuw; "
            "overleden in de kliniek te Beernem op 7 juni 1965."
        )
        resultaat = {
            "gekozen_overledene": "Fernand Wouters",
            "overlijdensdatum": None,
            "overlijdensplaats": None,
            "onzekerheden": [],
        }

        with patch("ai_extractor.herstel.vraag_ollama", return_value={}):
            uitkomst = gok_ontbrekende_gegevens(
                resultaat,
                ocr,
                kandidaten=[
                    {"naam": "Heer FERNAND WOUTERS", "rol": "overledene"},
                ],
            )

        self.assertEqual(uitkomst["overlijdensdatum"], "1965-06-07")
        self.assertEqual(uitkomst["overlijdensplaats"], "Beernem")
        self.assertIn("overlijdensdatum", uitkomst["gegokt_velden"])
        self.assertFalse(uitkomst["controle_nodig"])

    def test_does_not_transfer_death_event_to_a_family_candidate(self):
        resultaat = {
            "gekozen_overledene": "Walter Wouters",
            "overlijdensdatum": None,
            "overlijdensplaats": None,
            "onzekerheden": [],
        }

        with patch("ai_extractor.herstel.vraag_ollama", return_value={}):
            uitkomst = gok_ontbrekende_gegevens(
                resultaat,
                "Emile overleden te Beernem op 7 juni 1965.",
                kandidaten=[
                    {"naam": "Jongeheer WALTER WOUTERS", "rol": "kind"},
                ],
            )

        self.assertIsNone(uitkomst["overlijdensdatum"])
        self.assertIsNone(uitkomst["overlijdensplaats"])


class TestHerstelControleertBestaandeWaarden(unittest.TestCase):
    def test_corrects_fields_misattributed_in_first_result(self):
        resultaat = {
            "gekozen_overledene": "Fernand Wouters",
            "voornaam": "Fernand",
            "achternaam": "Wouters",
            "geboortedatum": "1922-08-16",
            "overlijdensdatum": None,
            "geboorteplaats": "Brugge",
            "overlijdensplaats": None,
            "bewijs_overlijden": None,
            "partner1_first_name": None,
            "partner1_last_name": None,
            "partner2_first_name": None,
            "partner2_last_name": None,
            "partner3_first_name": None,
            "partner3_last_name": None,
            "onzekerheden": [],
        }

        with patch(
            "ai_extractor.herstel.vraag_ollama",
            return_value={
                "gekozen_overledene": "Fernand Wouters",
                "voornaam": "Fernand",
                "achternaam": "Wouters",
                "geboortedatum": None,
                "overlijdensdatum": None,
                "geboorteplaats": None,
                "overlijdensplaats": None,
                "bewijs_overlijden": "Gedenk in uw gebeden de zielen van Fernand Wouters",
                "partner1_first_name": "Alma",
                "partner1_last_name": "Watteeuw",
                "partner2_first_name": None,
                "partner2_last_name": None,
                "partner3_first_name": None,
                "partner3_last_name": None,
            },
        ):
            uitkomst = herstel_ontbrekende_gegevens(
                resultaat,
                "Heer Fernand Wouters echtgenoot van Mevrouw Alma Watteeuw",
            )

        self.assertIsNone(uitkomst["geboortedatum"])
        self.assertEqual(uitkomst["partner1_first_name"], "Alma")
        self.assertEqual(uitkomst["partner1_last_name"], "Watteeuw")


if __name__ == "__main__":
    unittest.main()
