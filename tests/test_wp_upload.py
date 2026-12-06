import unittest

from gs_classes import Obituary
from gs_wp_tools import upload_wp_post


class _Response:
    content = b'{"id": 123}'
    elapsed = None

    def raise_for_status(self):
        pass


class _Session:
    def __init__(self):
        self.payload = None

    def post(self, endpoint, json):
        self.payload = json
        return _Response()


class TestUploadWpPost(unittest.TestCase):
    def test_includes_partner_names_in_acf_payload(self):
        obituary = Obituary(file_path=r"C:\test\letter.pdf")
        obituary.partner1_first_name = "Alma"
        obituary.partner1_last_name = "Watteeuw"
        obituary.partner2_first_name = "Coralie"
        obituary.partner2_last_name = "De Preeter"
        obituary.division_slug = ""
        obituary.review = False
        session = _Session()

        post_id = upload_wp_post(session, "https://example.test", obituary)

        self.assertEqual(post_id, "123")
        self.assertEqual(
            session.payload["acf"]["partner1"],
            {"voornaam": "Alma", "familienaam": "Watteeuw"},
        )
        self.assertEqual(
            session.payload["acf"]["partner2"],
            {"voornaam": "Coralie", "familienaam": "De Preeter"},
        )
        self.assertFalse(session.payload["acf"]["nazicht"])


if __name__ == "__main__":
    unittest.main()
