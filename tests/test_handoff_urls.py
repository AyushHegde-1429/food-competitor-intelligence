import unittest

from handoff_urls import validated_handoff_url


class HandoffUrlTests(unittest.TestCase):
    def test_accepts_https_urls_for_their_platform_hosts(self):
        talabat = "https://www.talabat.com/uae/restaurant/123/example?aid=1"
        noon = "https://food.noon.com/uae-en/outlet/EXAMPLE/"
        self.assertEqual(validated_handoff_url(talabat, "Talabat"), talabat)
        self.assertEqual(validated_handoff_url("https://talabat.com/menu", "Talabat"), "https://talabat.com/menu")
        self.assertEqual(validated_handoff_url(noon, "Noon Food"), noon)

    def test_rejects_http_urls(self):
        self.assertIsNone(validated_handoff_url("http://www.talabat.com/menu", "Talabat"))

    def test_rejects_unapproved_hosts_and_platform_mismatches(self):
        self.assertIsNone(validated_handoff_url("https://example.com/menu", "Talabat"))
        self.assertIsNone(validated_handoff_url("https://food.noon.com/menu", "Talabat"))

    def test_rejects_credentials(self):
        self.assertIsNone(validated_handoff_url("https://user:password@www.talabat.com/menu", "Talabat"))

    def test_rejects_fragments(self):
        self.assertIsNone(validated_handoff_url("https://www.talabat.com/menu#item", "Talabat"))
        self.assertIsNone(validated_handoff_url("https://www.talabat.com/menu#", "Talabat"))

    def test_rejects_empty_and_malformed_urls(self):
        for url in (None, "", "https://[::1", "https://www.talabat.com:invalid/menu"):
            with self.subTest(url=url):
                self.assertIsNone(validated_handoff_url(url, "Talabat"))


if __name__ == "__main__":
    unittest.main()
