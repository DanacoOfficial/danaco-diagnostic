import unittest
from typing import Any

from danaco_diagnostic import fail2ban as f2b
from danaco_diagnostic import zapora as z
from danaco_diagnostic.akcje import Akcje
from danaco_diagnostic.kontekst import BladPolecenia, Kontekst
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import ustawienia_probne
from .pomoce_zarzadzania import PodstawaZarzadzania

STATUS = "Status\n|- Number of jail:\t2\n`- Jail list:\tsshd, recidive\n"
SSHD = (
    "Status for the jail: sshd\n|- Filter\n|  |- Currently failed:\t2\n|  |- Total failed:\t103\n|  `- File list:\t/var/log/auth.log\n"
    "`- Actions\n   |- Currently banned:\t2\n   |- Total banned:\t10\n   `- Banned IP list:\t203.0.113.7 2001:db8::5\n"
)
RECIDIVE = "Status for the jail: recidive\n|- Filter\n|  |- Currently failed:\t0\n|  `- Total failed:\t0\n`- Actions\n   |- Currently banned:\t0\n   |- Total banned:\t1\n   `- Banned IP list:\t\n"


class TestRozbioru(unittest.TestCase):
    def test_lista_wiezien(self) -> None:
        self.assertEqual(f2b.rozbierz_liste_wiezien(STATUS), ["sshd", "recidive"])
        self.assertEqual(f2b.rozbierz_liste_wiezien("Status\n|- Number of jail:\t0\n`- Jail list:\t\n"), [])

    def test_wiezienie_z_zablokowanymi_adresami(self) -> None:
        w = f2b.rozbierz_wiezienie("sshd", SSHD)
        self.assertEqual((w["zablokowane"], w["teraz_zablokowanych"], w["lacznie_zablokowanych"], w["teraz_nieudanych"], w["lacznie_nieudanych"]), (["203.0.113.7", "2001:db8::5"], 2, 10, 2, 103))
        self.assertEqual(f2b.rozbierz_wiezienie("recidive", RECIDIVE)["zablokowane"], [])

    def test_niepoprawne_adresy_sa_pomijane(self) -> None:
        self.assertEqual(f2b.rozbierz_wiezienie("x", "`- Banned IP list:\t203.0.113.7 nie-adres 999.1.1.1\n")["zablokowane"], ["203.0.113.7"])

    def test_walidacja_celu(self) -> None:
        self.assertEqual(f2b.waliduj_cel(f2b.ZDEJMIJ_BLOKADE, {"wiezienie": "sshd", "adres": "2001:DB8::5"}), {"wiezienie": "sshd", "adres": "2001:db8::5"})
        for cel in ({"wiezienie": "sshd"}, {"wiezienie": "ssh d", "adres": "1.2.3.4"}, {"wiezienie": "sshd", "adres": "1.2.3.0/24"}, {"wiezienie": "sshd", "adres": "x; id"},
                    {"wiezienie": "-v", "adres": "1.2.3.4"}, {"wiezienie": "sshd", "adres": 5}, None):
            with self.subTest(cel=cel), self.assertRaises(BladAkcji) as kontekst:
                f2b.waliduj_cel(f2b.ZDEJMIJ_BLOKADE, cel)
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")


class PodstawaFail2ban(PodstawaZarzadzania):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul), katalog_stanu=str(self.katalog / "stan"))
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        self.zablokowane = {"sshd": ["203.0.113.7", "2001:db8::5"], "recidive": []}
        self.brak_programu = False
        self.usluga_dziala = True
        self.kod_unban = 0

    def opis_wiezienia(self, nazwa: str) -> str:
        return f"Status for the jail: {nazwa}\n|- Filter\n|  `- Currently failed:\t0\n`- Actions\n   |- Currently banned:\t{len(self.zablokowane[nazwa])}\n   `- Banned IP list:\t{' '.join(self.zablokowane[nazwa])}\n"

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[0] != "fail2ban-client":
            return None
        if self.brak_programu:
            raise BladPolecenia("Polecenie fail2ban-client nie jest zainstalowane na tym serwerze.")
        if not self.usluga_dziala:
            return 255, ""
        if argv[1:] == ["status"]:
            return 0, f"Status\n|- Number of jail:\t{len(self.zablokowane)}\n`- Jail list:\t{', '.join(self.zablokowane)}\n"
        if argv[1] == "status":
            return 0, self.opis_wiezienia(argv[2])
        if argv[1] == "set" and argv[3] == "unbanip":
            if self.kod_unban:
                return self.kod_unban, "NOK: ('1.2.3.4 is not banned',)\n"
            self.zablokowane[argv[2]] = [a for a in self.zablokowane[argv[2]] if a != argv[4]]
            return 0, "1\n"
        return 1, ""

    def odczyt(self) -> dict[str, Any]:
        return f2b.odczytaj(Kontekst(self.u, korzen=self.korzen, wykonawca=self.wykonawca))

    def zdejmij(self, adres: str = "203.0.113.7", wiezienie: str = "sshd", potwierdzenie: str | None = None) -> dict[str, Any]:
        opis = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": f2b.ZDEJMIJ_BLOKADE, "cel": {"wiezienie": wiezienie, "adres": adres}}, "10.0.0.1")
        return self.akcje.wykonaj({"token": opis["token"], "haslo": "", "potwierdzenie": adres if potwierdzenie is None else potwierdzenie}, "10.0.0.1", zalogowany=True)


class TestOdczytuFail2ban(PodstawaFail2ban):
    def test_wiezienia_i_zablokowane_adresy(self) -> None:
        dane = self.odczyt()
        self.assertTrue(dane["dostepny"])
        self.assertEqual([(w["nazwa"], w["zablokowane"]) for w in dane["wiezienia"]], [("sshd", ["203.0.113.7", "2001:db8::5"]), ("recidive", [])])

    def test_brak_programu_to_stan_a_nie_blad(self) -> None:
        self.brak_programu = True
        dane = self.odczyt()
        self.assertEqual((dane["dostepny"], dane["powod"], dane["wiezienia"]), (False, f2b.POWOD_BRAKU_PROGRAMU, []))

    def test_usluga_nie_dziala(self) -> None:
        self.usluga_dziala = False
        self.assertEqual(self.odczyt()["powod"], f2b.POWOD_BRAKU_USLUGI)

    def test_widok_zapory_zawiera_fail2ban_i_docker(self) -> None:
        stary = self.symuluj
        self.symuluj = lambda argv: (0, "Status: active\n") if argv[:3] == ["ufw", "status", "numbered"] else ((0, "") if argv[:2] == ["ufw", "status"] else (stary(argv) if argv[0] != "sshd" else (1, "")))  # type: ignore[method-assign]
        dane = z.odczytaj(Kontekst(self.u, korzen=self.korzen, wykonawca=self.wykonawca))
        self.assertTrue(dane["fail2ban"]["dostepny"])
        self.assertFalse(dane["docker"]["dostepny"])


class TestZdejmowaniaBlokady(PodstawaFail2ban):
    def test_opis_ze_zdjeciem_i_potwierdzeniem_adresem(self) -> None:
        opis = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": f2b.ZDEJMIJ_BLOKADE, "cel": {"wiezienie": "sshd", "adres": "203.0.113.7"}}, "10.0.0.1")
        self.assertEqual((opis["ryzyko"], opis["potwierdzenie_dodatkowe"]["wpisz"], opis["odwracalne"]), ("srednie", "203.0.113.7", "tak"))
        self.assertIn("(więzienie sshd)", opis["opis"])

    def test_zdjecie_blokady_i_zniknięcie_z_odczytu(self) -> None:
        wynik = self.zdejmij()
        self.assertIn("została zdjęta", wynik["komunikat"])
        self.assertIn(["fail2ban-client", "set", "sshd", "unbanip", "203.0.113.7"], self.wewnetrzne())
        self.assertEqual(self.odczyt()["wiezienia"][0]["zablokowane"], ["2001:db8::5"])

    def test_zle_potwierdzenie(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            self.zdejmij(potwierdzenie="tak")
        self.assertEqual(kontekst.exception.kod, "potwierdzenie-niezgodne")
        self.assertEqual(self.zablokowane["sshd"], ["203.0.113.7", "2001:db8::5"])

    def test_adres_nie_jest_zablokowany(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            self.zdejmij(adres="198.51.100.1")
        self.assertEqual(kontekst.exception.kod, "cel-zmienil-sie")
        with self.assertRaises(BladAkcji) as kontekst:
            self.zdejmij(wiezienie="recidive")
        self.assertEqual(kontekst.exception.kod, "cel-zmienil-sie")

    def test_brak_fail2ban(self) -> None:
        self.brak_programu = True
        with self.assertRaises(BladAkcji) as kontekst:
            self.zdejmij()
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("cel-niedozwolony", f2b.POWOD_BRAKU_PROGRAMU))

    def test_blad_polecenia(self) -> None:
        self.kod_unban = 1
        with self.assertRaises(BladAkcji) as kontekst:
            self.zdejmij()
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")

    def test_wpis_w_dzienniku(self) -> None:
        self.zdejmij()
        wpis = next(w for w in self.dziennik.ostatnie_akcje(10) if w["akcja"] == f2b.ZDEJMIJ_BLOKADE and w["zdarzenie"] == "wykonanie")
        self.assertEqual((wpis["wynik"], wpis["cel"]), ("ok", {"wiezienie": "sshd", "adres": "203.0.113.7"}))


if __name__ == "__main__":
    unittest.main()
