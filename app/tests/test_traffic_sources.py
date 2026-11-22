# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import unittest

from danaco_diagnostic import traffic_sources as z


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

    def test_identyfikatory_klikniecia_systemow_reklamowych_oznaczaja_kampanie(self) -> None:
        przypadki = {
            "/?gclid=Cj0KCQiA": "Google Ads", "/oferta?gbraid=0AAAAA": "Google Ads", "/?wbraid=CjkKCQ": "Google Ads",
            "/?fbclid=IwAR0abc": "Facebook", "/?msclkid=1a2b3c": "Microsoft Ads",
        }
        for uri, nazwa in przypadki.items():
            with self.subTest(uri=uri):
                self.assertEqual(z.zrodlo("", uri, "example.pl"), (z.ZRODLO_KAMPANIA, nazwa))
                self.assertEqual(z.zrodlo("https://www.google.com/", uri, "example.pl"), (z.ZRODLO_KAMPANIA, nazwa))
        self.assertEqual(z.zrodlo("", "/?gclid=x&utm_campaign=wiosna", "example.pl"), (z.ZRODLO_KAMPANIA, "Google Ads"))
        self.assertIsNone(z.kampania("/?gclid="))
        self.assertIsNone(z.kampania("/?q=gclid"))
        self.assertNotIn("Cj0KCQiA", z.zrodlo("", "/?gclid=Cj0KCQiA", "example.pl")[1])

    def test_ta_sama_kampania_google_ads_ma_jedna_pozycje_zrodla_a_nazwa_kampanii_jest_szczegolem(self) -> None:
        przypadki = (
            "/?utm_source=google&utm_medium=cpc&utm_campaign=wiosna", "/?utm_source=Google&utm_medium=PPC&utm_campaign=wiosna",
            "/?gclid=Cj0&utm_source=google&utm_medium=cpc&utm_campaign=wiosna", "/?utm_source=google&utm_medium=cpc&utm_campaign=wiosna&gbraid=0AAA",
        )
        for uri in przypadki:
            with self.subTest(uri=uri):
                self.assertEqual(z.zrodlo("", uri, "example.pl"), (z.ZRODLO_KAMPANIA, "Google Ads"))
                self.assertEqual(z.nazwa_kampanii(uri), "wiosna")
        self.assertEqual(z.zrodlo("", "/?utm_source=facebook&utm_medium=cpc", "example.pl"), (z.ZRODLO_KAMPANIA, "Facebook"))
        self.assertEqual(z.zrodlo("", "/?utm_source=bing&utm_medium=cpc", "example.pl"), (z.ZRODLO_KAMPANIA, "Microsoft Ads"))
        # Bez płatnego medium nazwa źródła zostaje taka, jak w adresie.
        self.assertEqual(z.zrodlo("", "/?utm_source=google&utm_medium=organic", "example.pl"), (z.ZRODLO_KAMPANIA, "google"))
        self.assertIsNone(z.nazwa_kampanii("/?gclid=x"))

    def test_odsylacz_aplikacji_google_na_androidzie_to_wyszukiwarka_google(self) -> None:
        self.assertEqual(z.zrodlo("android-app://com.google.android.googlequicksearchbox", "/", "example.pl"), (z.ZRODLO_WYSZUKIWARKA, "Google"))
        self.assertEqual(z.zrodlo("android-app://com.google.android.googlequicksearchbox/https/www.google.com", "/", "example.pl"), (z.ZRODLO_WYSZUKIWARKA, "Google"))
        self.assertEqual(z.zrodlo("android-app://com.facebook.katana", "/", "example.pl"), (z.ZRODLO_SPOLECZNOSC, "Facebook"))
        self.assertEqual(z.zrodlo("android-app://", "/", "example.pl")[0], z.ZRODLO_BEZPOSREDNIO)

    def test_jezyk(self) -> None:
        self.assertEqual(z.jezyk("pl-PL,pl;q=0.9,en;q=0.8"), "pl")
        self.assertEqual(z.jezyk("en-US"), "en")
        self.assertEqual(z.jezyk("de"), "de")
        self.assertEqual(z.jezyk("*"), "")
        self.assertEqual(z.jezyk(""), "")


if __name__ == "__main__":
    unittest.main()
