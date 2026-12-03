import unittest
from unittest.mock import patch

from discover_aiam_member_websites import extract_profile_links, verify_website


class FakeResponse:
    def __init__(self, body, url="https://coroliricosiciliano.it/"):
        self.status = 200
        self.headers = {"Content-Type": "text/html; charset=utf-8"}
        self.body = body
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return self.body

    def geturl(self):
        return self.url


class AiamMemberWebsiteDiscoveryTests(unittest.TestCase):
    def test_extracts_external_websites_and_social_profiles_separately(self):
        html = """
        <a href="/socio/example">AIAM profile</a>
        <a href="https://example.org/">Sito ufficiale</a>
        <a href="https://www.facebook.com/example">Facebook</a>
        <a href="mailto:info@example.org">Email</a>
        <p>Contatti: contact@coro-lirico.it, another@gmail.com</p>
        """
        result = extract_profile_links(html, "https://www.aiam-musica.it/socio/example")
        self.assertEqual(result["website_candidates"], [
            {"url": "https://example.org/", "anchor_text": "Sito ufficiale", "discovery_basis": "member_profile_external_link"},
            {"url": "https://coro-lirico.it/", "anchor_text": "机构联系邮箱域名", "discovery_basis": "contact_email_domain"}
        ])
        self.assertEqual(result["social_profiles"], ["https://www.facebook.com/example"])

    def test_verifies_website_only_when_member_identity_matches(self):
        body = b"<html><head><title>Coro Lirico Siciliano</title></head><body>Attivita del Coro Lirico Siciliano</body></html>"
        with patch("discover_aiam_member_websites.urllib.request.urlopen", return_value=FakeResponse(body)):
            result = verify_website("https://coroliricosiciliano.it/", "Coro Lirico Siciliano")
        self.assertTrue(result["verified"])
        self.assertEqual(result["reason"], "organization_identity_match")

    def test_rejects_unrelated_external_website(self):
        body = b"<html><head><title>Welcome</title></head><body>Generic company homepage</body></html>"
        with patch("discover_aiam_member_websites.urllib.request.urlopen", return_value=FakeResponse(body, "https://generic.example/")):
            result = verify_website("https://generic.example/", "Coro Lirico Siciliano")
        self.assertFalse(result["verified"])
        self.assertEqual(result["reason"], "organization_identity_not_found")


if __name__ == "__main__":
    unittest.main()
