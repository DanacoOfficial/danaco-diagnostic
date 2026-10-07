import unittest
from typing import Any

from danaco_diagnostic import zapora as z
from danaco_diagnostic.akcje import Akcje
from danaco_diagnostic.kontekst import Kontekst
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import ustawienia_probne
from .pomoce_zarzadzania import PodstawaZarzadzania

WIERSZE_POCZATKOWE = [
    ("22/tcp", "Anywhere", ""), ("80/tcp", "Anywhere", "Caddy HTTP"), ("443/tcp", "Anywhere", "Caddy HTTPS"),
    ("51820/udp", "Anywhere", "WireGuard siec prywatna"), ("9180/tcp on danaco-vrack", "Anywhere", "danaco-diagnostic"), ("25/tcp", "10.0.0.0/8", "poczta"),
]
OPIS_WYJSCIA = """Status: active

     To                         Action      From
     --                         ------      ----
[ 1] 22/tcp                     ALLOW IN    Anywhere                  
[ 2] 80/tcp                     ALLOW IN    Anywhere                   # Caddy HTTP
[ 3] 9180/tcp on danaco-vrack   ALLOW IN    Anywhere                   # danaco-diagnostic
[ 4] 22/tcp (v6)                ALLOW IN    Anywhere (v6)             
[ 5] 9180/tcp (v6) on danaco-vrack ALLOW IN    Anywhere (v6)              # danaco-diagnostic
[ 6] OpenSSH                    ALLOW IN    10.1.2.3                   # z biura
"""


class TestRozbioruStatusu(unittest.TestCase):
    def test_wiersze_ipv4_i_ipv6_tworza_jedna_regule(self) -> None:
        status = z.rozbierz_status(OPIS_WYJSCIA)
        self.assertTrue(status["aktywna"])
        self.assertEqual([r["numery"] for r in status["reguly"]], [[1, 4], [2], [3, 5], [6]])
        ssh = status["reguly"][0]
        self.assertEqual((ssh["cel"], ssh["port"], ssh["protokol"], ssh["ipv4"], ssh["ipv6"], ssh["komentarz"]), ("22/tcp", "22", "tcp", True, True, None))
        diag = status["reguly"][2]
        self.assertEqual((diag["port"], diag["interfejs"], diag["komentarz"]), ("9180", "danaco-vrack", "danaco-diagnostic"))
        profil = status["reguly"][3]
        self.assertEqual((profil["cel"], profil["port"], profil["zrodlo"], profil["komentarz"]), ("OpenSSH", None, "10.1.2.3", "z biura"))

    def test_zapora_wylaczona_i_pusta_lista(self) -> None:
        self.assertEqual(z.rozbierz_status("Stan: nieaktywny\n"), {"aktywna": False, "reguly": []})
        self.assertEqual(z.rozbierz_status("Status: active\n\n     To  Action  From\n     --  ------  ----\n")["reguly"], [])


class TestWalidacjiReguly(unittest.TestCase):
    def test_poprawny_cel_i_normalizacja_zrodla(self) -> None:
        cel = z.waliduj_cel(z.DODAJ, {"port": 8080, "protokol": "tcp", "zrodlo": "10.0.0.5/24", "interfejs": "eth0", "komentarz": " biuro "})
        self.assertEqual(cel, {"port": "8080", "protokol": "tcp", "zrodlo": "10.0.0.0/24", "interfejs": "eth0", "komentarz": "biuro"})
        self.assertEqual(z.waliduj_cel(z.DODAJ, {"port": "8000:8010", "protokol": "udp", "zrodlo": "", "interfejs": "", "komentarz": ""})["port"], "8000:8010")

    def test_zle_cele(self) -> None:
        baza: dict[str, Any] = {"port": 80, "protokol": "tcp", "zrodlo": "", "interfejs": "", "komentarz": ""}
        for zmiana in (
            {"port": 0}, {"port": 70000}, {"port": "80; id"}, {"port": True}, {"port": "10:5"}, {"port": "8000:8010", "protokol": "dowolny"}, {"protokol": "icmp"},
            {"zrodlo": "nie-adres"}, {"zrodlo": 5}, {"interfejs": "bardzo-dluga-nazwa-interfejsu"}, {"interfejs": "eth0 or"}, {"komentarz": "x" * 81},
            {"komentarz": "z\nnowa linia"}, {"komentarz": "Danaco-Diagnostic"}, {"komentarz": "mój wireguard"},
        ):
            with self.subTest(zmiana=zmiana):
                with self.assertRaises(BladAkcji) as kontekst:
                    z.waliduj_cel(z.DODAJ, {**baza, **zmiana})
                self.assertEqual(kontekst.exception.kod, "zle-zadanie")
        with self.assertRaises(BladAkcji):
            z.waliduj_cel(z.DODAJ, {"port": 80})

    def test_cel_usuniecia(self) -> None:
        self.assertEqual(z.waliduj_cel(z.USUN, {"numery": [4, 1], "regula": "x"}), {"numery": [1, 4], "regula": "x"})
        for cel in ({"numery": [], "regula": "x"}, {"numery": [1, 2, 3], "regula": "x"}, {"numery": ["1"], "regula": "x"}, {"numery": [1], "regula": ""}, {"numery": [1]}):
            with self.subTest(cel=cel), self.assertRaises(BladAkcji):
                z.waliduj_cel(z.USUN, cel)

    def test_polecenie_dodania(self) -> None:
        pelne = {"port": "8080", "protokol": "tcp", "zrodlo": "10.0.0.0/24", "interfejs": "eth0", "komentarz": "biuro"}
        self.assertEqual(z.polecenie_dodania(pelne), ["ufw", "allow", "in", "on", "eth0", "from", "10.0.0.0/24", "to", "any", "port", "8080", "proto", "tcp", "comment", "biuro"])
        minimalne = {"port": "53", "protokol": "dowolny", "zrodlo": "", "interfejs": "", "komentarz": ""}
        self.assertEqual(z.polecenie_dodania(minimalne), ["ufw", "allow", "in", "from", "any", "to", "any", "port", "53"])


class PodstawaZapory(PodstawaZarzadzania):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul), port=9180)
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        self.reguly = list(WIERSZE_POCZATKOWE)
        self.aktywna = True
        self.kod_ufw = 0

    def wiersze(self) -> list[tuple[str, str, str, bool]]:
        v4 = [(do, od, kom, False) for do, od, kom in self.reguly]
        return v4 + [(do.replace("/", " (v6)/", 1) if "/" in do else do, od, kom, True) for do, od, kom in self.reguly if od == "Anywhere"]

    def tekst_statusu(self) -> str:
        if not self.aktywna:
            return "Status: inactive\n"
        linie = ["Status: active", "", "     To                         Action      From", "     --                         ------      ----"]
        for numer, (do, od, kom, v6) in enumerate(self.wiersze(), 1):
            do_tekst = do if not v6 else do.replace("/tcp", "/tcp (v6)").replace("/udp", "/udp (v6)")
            linie.append(f"[{numer:2}] {do_tekst:27} ALLOW IN    {od + (' (v6)' if v6 else ''):26}" + (f" # {kom}" if kom else ""))
        return "\n".join(linie) + "\n"

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[0] != "ufw":
            return None
        if self.kod_ufw:
            return self.kod_ufw, "ERROR: zapora odmawia\n"
        if argv[1:3] == ["status", "numbered"]:
            return 0, self.tekst_statusu()
        if argv[1:3] == ["status", "verbose"]:
            return 0, "Status: active\nLogging: on (low)\nDefault: deny (incoming), allow (outgoing), deny (routed)\n"
        if argv[1] == "allow":
            port = argv[argv.index("port") + 1] + (("/" + argv[argv.index("proto") + 1]) if "proto" in argv else "")
            do = port + (f" on {argv[argv.index('on') + 1]}" if "on" in argv else "")
            od = argv[argv.index("from") + 1]
            nowa = (do, "Anywhere" if od == "any" else od, argv[argv.index("comment") + 1] if "comment" in argv else "")
            if nowa in self.reguly:
                return 0, "Skipping adding existing rule\n"
            self.reguly.append(nowa)
            return 0, "Rule added\n"
        if argv[1:3] == ["--force", "delete"]:
            wiersze = self.wiersze()
            numer = int(argv[3])
            usuwany = wiersze[numer - 1]
            self.reguly = [r for r in self.reguly if (r[0], r[1], r[2]) != (usuwany[0].replace(" (v6)", ""), usuwany[1], usuwany[2])] if not usuwany[3] else [
                r for r in self.reguly if (r[0].replace("/", " (v6)/", 1) if "/" in r[0] else r[0], r[1], r[2]) != (usuwany[0], usuwany[1], usuwany[2])
            ]
            return 0, "Rule deleted\n"
        return 1, ""


class TestOdczytuZapory(PodstawaZapory):
    def odczyt(self) -> dict[str, Any]:
        return z.odczytaj(Kontekst(self.u, korzen=self.korzen, wykonawca=self.wykonawca))

    def test_lista_domyslne_i_ochrona(self) -> None:
        dane = self.odczyt()
        self.assertTrue(dane["aktywna"])
        self.assertEqual(dane["domyslne"], {"incoming": "deny", "outgoing": "allow", "routed": "deny", "logowanie": "on (low)"})
        ochrona = {r["cel"]: r["powod_ochrony"] for r in dane["reguly"]}
        self.assertIn("SSH", ochrona["22/tcp"])
        self.assertIn("WireGuard", ochrona["51820/udp"])
        self.assertIn("diagnostyki", ochrona["9180/tcp on danaco-vrack"])
        self.assertIsNone(ochrona["80/tcp"])
        self.assertIsNone(ochrona["25/tcp"])

    def test_blad_polecenia(self) -> None:
        self.kod_ufw = 1
        with self.assertRaises(BladAkcji) as kontekst:
            self.odczyt()
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("zapora odmawia", kontekst.exception.komunikat)


class TestDodaniaReguly(PodstawaZapory):
    CEL = {"port": 8080, "protokol": "tcp", "zrodlo": "10.0.0.0/24", "interfejs": "", "komentarz": "biuro"}

    def test_opis_ma_podwojne_potwierdzenie_numerem_portu(self) -> None:
        opis = self.przygotuj(z.DODAJ, self.CEL)
        self.assertEqual(opis["opis"], "Otworzyć port 8080/tcp z 10.0.0.0/24 na serwerze danaco-nexus?")
        self.assertEqual((opis["ryzyko"], opis["potwierdzenie_dodatkowe"]["wpisz"]), ("srednie", "8080"))

    def test_regula_dla_calego_internetu_ma_wysokie_ryzyko(self) -> None:
        opis = self.przygotuj(z.DODAJ, {**self.CEL, "zrodlo": ""})
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertIn("całego internetu", " ".join(opis["ostrzezenia"]))

    def test_dodanie_wymaga_potwierdzenia_i_dodaje_regule(self) -> None:
        token = self.przygotuj(z.DODAJ, self.CEL)["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "potwierdzenie-niezgodne")
        wynik = self.wykonaj(self.przygotuj(z.DODAJ, self.CEL)["token"], potwierdzenie="8080")
        self.assertIn("Reguła została dodana", wynik["komunikat"])
        self.assertIn(["ufw", "allow", "in", "from", "10.0.0.0/24", "to", "any", "port", "8080", "proto", "tcp", "comment", "biuro"], self.wewnetrzne())
        self.assertIn(("8080/tcp", "10.0.0.0/24", "biuro"), self.reguly)

    def test_powtorzona_regula_jest_odmowa(self) -> None:
        self.reguly.append(("8080/tcp", "10.0.0.0/24", "biuro"))
        token = self.przygotuj(z.DODAJ, self.CEL)["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token, potwierdzenie="8080"), "cel-niedozwolony")

    def test_wylaczona_zapora(self) -> None:
        self.aktywna = False
        self.assertEqual(self.kod_bledu(self.przygotuj, z.DODAJ, self.CEL), "cel-niedozwolony")

    def test_blad_ufw_wraca_z_przyczyna(self) -> None:
        token = self.przygotuj(z.DODAJ, self.CEL)["token"]
        self.kod_ufw = 1
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(token, potwierdzenie="8080")
        self.assertIn("zapora odmawia", kontekst.exception.komunikat)


class TestUsunieciaReguly(PodstawaZapory):
    def cel(self, do: str) -> dict[str, Any]:
        regula = next(r for r in z.rozbierz_status(self.tekst_statusu())["reguly"] if r["cel"] == do)
        return {"numery": regula["numery"], "regula": regula["id"]}

    def test_usuniecie_kasuje_wiersz_ipv4_i_ipv6(self) -> None:
        cel = self.cel("25/tcp")
        opis = self.przygotuj(z.USUN, cel)
        self.assertEqual((opis["ryzyko"], opis["potwierdzenie_dodatkowe"]["wpisz"]), ("srednie", "usuń regułę"))
        wynik = self.wykonaj(opis["token"], potwierdzenie="usuń regułę")
        self.assertIn("Reguła została usunięta", wynik["komunikat"])
        self.assertNotIn("25/tcp", [r[0] for r in self.reguly])

    def test_kasowanie_od_najwyzszego_numeru(self) -> None:
        cel = self.cel("80/tcp")
        self.wykonaj(self.przygotuj(z.USUN, cel)["token"], potwierdzenie="usuń regułę")
        numery = [int(a[3]) for a in self.wewnetrzne() if a[:3] == ["ufw", "--force", "delete"]]
        self.assertEqual(numery, sorted(numery, reverse=True))
        self.assertEqual(len(numery), len(cel["numery"]))

    def test_port_bramy_ma_wysokie_ryzyko(self) -> None:
        self.assertEqual(self.przygotuj(z.USUN, self.cel("443/tcp"))["ryzyko"], "wysokie")

    def test_reguly_chronione_nie_przechodza(self) -> None:
        for do in ("22/tcp", "51820/udp", "9180/tcp on danaco-vrack"):
            with self.subTest(regula=do):
                self.assertEqual(self.kod_bledu(self.przygotuj, z.USUN, self.cel(do)), "cel-niedozwolony")

    def test_lista_zmienila_sie(self) -> None:
        cel = self.cel("25/tcp")
        self.assertEqual(self.kod_bledu(self.przygotuj, z.USUN, {**cel, "numery": [cel["numery"][0] + 1]}), "cel-zmienil-sie")
        token = self.przygotuj(z.USUN, cel)["token"]
        self.reguly = [r for r in self.reguly if r[0] != "25/tcp"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token, potwierdzenie="usuń regułę"), "cel-zmienil-sie")

    def test_reguly_chronione_takze_przy_wykonaniu(self) -> None:
        cel = self.cel("22/tcp")
        with self.assertRaises(BladAkcji) as kontekst:
            z.wykonaj(Kontekst(self.u, korzen=self.korzen, wykonawca=self.wykonawca), self.u, z.USUN, cel)
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")


if __name__ == "__main__":
    unittest.main()
