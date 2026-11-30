# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import unittest

from danaco_diagnostic import agents, data_center_network
from danaco_diagnostic.robot_verification import nazwa_w_domenie, rozwiaz_wiele

CHROME_WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
CHROME_ANDROID = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
TABLET_ANDROID = "Mozilla/5.0 (Linux; Android 13; SM-X700) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
SAFARI_IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1"
SAFARI_MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15"
FIREFOX_LINUX = "Mozilla/5.0 (X11; Linux x86_64; rv:125.0) Gecko/20100101 Firefox/125.0"
EDGE = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0"
GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
GOOGLEBOT_MOBILNY = "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"


class TestAgentow(unittest.TestCase):
    def test_przegladarki_i_urzadzenia(self) -> None:
        przypadki = [
            (CHROME_WINDOWS, ("komputer", "Windows", "Chrome")),
            (CHROME_ANDROID, ("telefon", "Android", "Chrome")),
            (TABLET_ANDROID, ("tablet", "Android", "Chrome")),
            (SAFARI_IPHONE, ("telefon", "iOS", "Safari")),
            (SAFARI_MAC, ("komputer", "macOS", "Safari")),
            (FIREFOX_LINUX, ("komputer", "Linux", "Firefox")),
            (EDGE, ("komputer", "Windows", "Edge")),
        ]
        for ua, oczekiwane in przypadki:
            with self.subTest(ua=ua[:40]):
                agent = agents.rozpoznaj(ua)
                self.assertIsNone(agent.robot)
                self.assertEqual((agent.urzadzenie, agent.system, agent.przegladarka), oczekiwane)

    def test_roboty_wyszukiwarek_z_domenami_potwierdzenia(self) -> None:
        for ua in (GOOGLEBOT, GOOGLEBOT_MOBILNY):
            robot = agents.rozpoznaj(ua).robot
            self.assertIsNotNone(robot)
            self.assertEqual((robot.nazwa, robot.rodzaj), ("Googlebot", agents.RODZAJ_WYSZUKIWARKA))
            self.assertIn("googlebot.com", robot.domeny)
        bing = agents.rozpoznaj("Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)").robot
        self.assertEqual((bing.nazwa, bing.domeny), ("Bingbot", ("search.msn.com",)))

    def test_rodzaje_robotow(self) -> None:
        przypadki = {
            "Mozilla/5.0 (compatible; AhrefsBot/7.0; +http://ahrefs.com/robot/)": ("Ahrefs", agents.RODZAJ_SEO),
            "Mozilla/5.0 AppleWebKit/537.36 (compatible; GPTBot/1.1; +https://openai.com/gptbot)": ("GPTBot (OpenAI)", agents.RODZAJ_SZTUCZNA_INTELIGENCJA),
            "curl/8.18.0": ("curl", agents.RODZAJ_NARZEDZIE),
            "python-requests/2.31.0": ("Python (requests)", agents.RODZAJ_NARZEDZIE),
            "Go-http-client/2.0": ("Go (biblioteka HTTP)", agents.RODZAJ_NARZEDZIE),
            "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)": ("Facebook (podgląd)", agents.RODZAJ_PODGLAD),
            "Mozilla/5.0+(compatible; UptimeRobot/2.0; http://www.uptimerobot.com/)": ("UptimeRobot", agents.RODZAJ_MONITORING),
            "danaco-diagnostic/1.0 (sprawdzanie stron)": ("Diagnostyka Danaco", agents.RODZAJ_MONITORING),
            "Mozilla/5.0 zgrab/0.x": ("zgrab", agents.RODZAJ_SKANER),
            "": ("Bez nazwy programu", agents.RODZAJ_NARZEDZIE),
            "-": ("Bez nazwy programu", agents.RODZAJ_NARZEDZIE),
            "Jakis-NieznanyBot/1.0 (+https://example.pl)": ("Inny robot", agents.RODZAJ_INNY),
        }
        for ua, (nazwa, rodzaj) in przypadki.items():
            with self.subTest(ua=ua):
                robot = agents.rozpoznaj(ua).robot
                self.assertIsNotNone(robot)
                self.assertEqual((robot.nazwa, robot.rodzaj), (nazwa, rodzaj))

    def test_telefon_z_nazwa_zawierajaca_bot_nie_jest_robotem(self) -> None:
        ua = "Mozilla/5.0 (Linux; Android 10; CUBOT_KINGKONG_5) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
        self.assertIsNone(agents.rozpoznaj(ua).robot)

    def test_program_bez_naglowka_przegladarki_jest_robotem(self) -> None:
        for ua in ("ekancelaria-alarm", "domain-harvester/dev (+https://github.com/esc-city/domain-harvester)", "MC2LeadIntelligence/1.0"):
            with self.subTest(ua=ua):
                self.assertEqual(agents.rozpoznaj(ua).robot, agents._INNY_ROBOT)
        self.assertEqual(agents.rozpoznaj("Claude-User (claude-code/2.1.286; +https://support.anthropic.com/)").robot.rodzaj, agents.RODZAJ_SZTUCZNA_INTELIGENCJA)
        self.assertIsNone(agents.rozpoznaj("Opera/9.80 (Windows NT 6.1; U; pl) Presto/2.12.388 Version/12.18").robot)

    def test_sam_naglowek_mozilla_to_robot(self) -> None:
        for ua in ("Mozilla/5.0", "mozilla/5.0", "  Mozilla/5.0 "):
            with self.subTest(ua=ua):
                robot = agents.rozpoznaj(ua).robot
                self.assertIsNotNone(robot)
                self.assertEqual(robot.rodzaj, agents.RODZAJ_INNY)
        self.assertIsNone(agents.rozpoznaj(CHROME_WINDOWS).robot)
        self.assertIsNone(agents.rozpoznaj("Mozilla/5.0 (Windows NT 10.0)").robot)

    def test_centrum_danych_po_numerze_sieci(self) -> None:
        przypadki = {
            "The Constant Company (Vultr)": 20473, "Clouvider": 62240, "ColocaTel": 213438, "QuickPacket": 46261, "GleSYS": 42708, "HostPapa": 36352,
            "Google Ireland Limited": 43515, "Google Singapore": 45566, "Google LLC": 15169, "Omniline": 58215, "OVH": 16276, "Amazon": 16509,
            "Hetzner": 24940, "DigitalOcean": 14061, "Microsoft": 8075, "Level 3": 3356, "GTT": 3257,
        }
        for nazwa, asn in przypadki.items():
            with self.subTest(nazwa=nazwa):
                self.assertTrue(data_center_network.z_centrum_danych(asn))
        for asn in (5617, 39603, 12912, 8374, 4134, 4837, 0, None):
            with self.subTest(asn=asn):
                self.assertFalse(data_center_network.z_centrum_danych(asn))

    def test_ruch_z_centrum_danych_zalezy_od_pobranych_plikow_strony(self) -> None:
        self.assertEqual(agents.ruch_z_centrum_danych(16276, False), ("Automat z centrum danych", "centrum danych"))
        self.assertEqual(agents.ruch_z_centrum_danych(16276, True), ("Automat z chmury z przeglądarką", "automat z chmury z przeglądarką"))
        self.assertEqual(agents.ruch_z_centrum_danych(16509, True)[1], agents.RODZAJ_AUTOMAT_Z_CHMURY)
        for zasoby in (False, True):
            for asn in (5617, 0, None):
                with self.subTest(asn=asn, zasoby=zasoby):
                    self.assertIsNone(agents.ruch_z_centrum_danych(asn, zasoby))
        for rodzaj in (agents.RODZAJ_AUTOMAT_Z_CHMURY, agents.RODZAJ_PRAWDOPODOBNY_AUTOMAT, agents.RODZAJ_RUCH_WEWNETRZNY):
            self.assertIn(rodzaj, agents.RODZAJE_ROBOTOW)


class TestWeryfikacjiRobotow(unittest.TestCase):
    def test_nazwa_w_domenie(self) -> None:
        self.assertTrue(nazwa_w_domenie("crawl-66-249-66-1.googlebot.com.", ("googlebot.com", "google.com")))
        self.assertTrue(nazwa_w_domenie("googlebot.com", ("googlebot.com",)))
        self.assertFalse(nazwa_w_domenie("googlebot.com.example.pl", ("googlebot.com",)))
        self.assertFalse(nazwa_w_domenie("fakegooglebot.com", ("googlebot.com",)))

    def test_rownolegle_sprawdzanie_z_brakiem_odpowiedzi(self) -> None:
        def rozwiaz(ip: str):
            if ip == "1.1.1.1":
                return "crawl.googlebot.com", True
            if ip == "2.2.2.2":
                return None
            raise RuntimeError("błąd rozwiązywania")
        wynik = rozwiaz_wiele(["1.1.1.1", "2.2.2.2", "3.3.3.3"], rozwiaz, limit_s=2.0)
        self.assertEqual(wynik, {"1.1.1.1": ("crawl.googlebot.com", True), "2.2.2.2": None, "3.3.3.3": None})
        self.assertEqual(rozwiaz_wiele([], rozwiaz), {})


if __name__ == "__main__":
    unittest.main()
