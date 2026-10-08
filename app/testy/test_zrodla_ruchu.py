import unittest

from danaco_diagnostic import zrodla_ruchu as z


class TestZrodel(unittest.TestCase):
    def test_wejscie_bezposrednie(self) -> None:
        self.assertEqual(z.zrodlo("", "/", "example.pl"), (z.ZRODLO_BEZPOSREDNIO, ""))
        self.assertEqual(z.zrodlo("https://www.example.pl/inna", "/", "example.pl"), (z.ZRODLO_BEZPOSREDNIO, ""))
        self.assertEqual(z.zrodlo("https://example.pl/", "/x", "www.example.pl"), (z.ZRODLO_BEZPOSREDNIO, ""))

    def test_wyszukiwarki(self) -> None:
        przypadki = {
            "https://www.google.com/": "Google", "https://www.google.pl/search?q=x": "Google", "https://duckduckgo.com/": "DuckDuckGo",
            "https://www.bing.com/search?q=x": "Bing", "https://search.yahoo.com/": "Yahoo", "https://yandex.ru/": "Yandex",
            "https://chatgpt.com/": "ChatGPT", "https://gemini.google.com/": "Gemini", "https://search.brave.com/": "Brave",
        }
        for adres, nazwa in przypadki.items():
            with self.subTest(adres=adres):
                self.assertEqual(z.zrodlo(adres, "/", "example.pl"), (z.ZRODLO_WYSZUKIWARKA, nazwa))

    def test_serwisy_spolecznosciowe_i_inne_strony(self) -> None:
        self.assertEqual(z.zrodlo("https://l.facebook.com/l.php?u=x", "/", "example.pl"), (z.ZRODLO_SPOLECZNOSC, "Facebook"))
        self.assertEqual(z.zrodlo("https://t.co/abc", "/", "example.pl"), (z.ZRODLO_SPOLECZNOSC, "X"))
        self.assertEqual(z.zrodlo("https://www.youtube.com/watch", "/", "example.pl"), (z.ZRODLO_SPOLECZNOSC, "YouTube"))
        self.assertEqual(z.zrodlo("https://blog.partner.pl/wpis", "/", "example.pl"), (z.ZRODLO_STRONA, "blog.partner.pl"))
        self.assertEqual(z.zrodlo("android-app://com.google.android.gm/", "/", "example.pl"), (z.ZRODLO_STRONA, "com.google.android.gm"))
        self.assertEqual(z.zrodlo("nie adres", "/", "example.pl")[0], z.ZRODLO_BEZPOSREDNIO)

    def test_kampania_ma_pierwszenstwo(self) -> None:
        self.assertEqual(z.zrodlo("https://www.google.com/", "/?utm_source=newsletter&utm_medium=email", "example.pl"), (z.ZRODLO_KAMPANIA, "newsletter"))
        self.assertEqual(z.zrodlo("", "/?utm_campaign=wiosna", "example.pl"), (z.ZRODLO_KAMPANIA, "wiosna"))
        self.assertIsNone(z.kampania("/?q=1"))

    def test_jezyk(self) -> None:
        self.assertEqual(z.jezyk("pl-PL,pl;q=0.9,en;q=0.8"), "pl")
        self.assertEqual(z.jezyk("en-US"), "en")
        self.assertEqual(z.jezyk("de"), "de")
        self.assertEqual(z.jezyk("*"), "")
        self.assertEqual(z.jezyk(""), "")


if __name__ == "__main__":
    unittest.main()
