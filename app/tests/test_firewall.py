# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import unittest
from typing import Any

from danaco_diagnostic import firewall as z
from danaco_diagnostic.actions import Akcje
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.authentication import BladAkcji

from .base import ustawienia_probne
from .management_helpers import PodstawaZarzadzania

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
            {"komentarz": "z\nnowa linia"}, {"komentarz": "O'Brien"}, {"interfejs": "-i"}, {"interfejs": "--help"},
        ):
            with self.subTest(zmiana=zmiana):
                with self.assertRaises(BladAkcji) as kontekst:
                    z.waliduj_cel(z.DODAJ, {**baza, **zmiana})
                self.assertEqual(kontekst.exception.kod, "zle-zadanie")
        with self.assertRaises(BladAkcji):
            z.waliduj_cel(z.DODAJ, {"port": 80})

    def test_komentarz_z_nazwami_regul_nie_jest_odrzucany(self) -> None:
        for komentarz in ("ssh dla biura", "Danaco-Diagnostic", "mój wireguard"):
            with self.subTest(komentarz=komentarz):
                self.assertEqual(z.waliduj_cel(z.DODAJ, {"port": 80, "protokol": "tcp", "zrodlo": "", "interfejs": "", "komentarz": komentarz})["komentarz"], komentarz)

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
        self.porty_sshd: list[int] = [22]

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
        if argv[:2] == ["sshd", "-T"]:
            return 0, "addressfamily any\n" + "".join(f"port {p}\n" for p in self.porty_sshd) + "loglevel INFO\n"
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

    def test_lista_domyslne_i_krytyczne_reguly(self) -> None:
        dane = self.odczyt()
        self.assertTrue(dane["aktywna"])
        self.assertEqual(dane["domyslne"], {"incoming": "deny", "outgoing": "allow", "routed": "deny", "logowanie": "on (low)"})
        ochrona = {r["cel"]: r["krytyczna"] for r in dane["reguly"]}
        self.assertIn("SSH", ochrona["22/tcp"])
        self.assertIn("WireGuard", ochrona["51820/udp"])
        self.assertIn("diagnostyki", ochrona["9180/tcp on danaco-vrack"])
        self.assertIsNone(ochrona["80/tcp"])
        self.assertIsNone(ochrona["25/tcp"])

    def ochrona(self, *reguly: tuple[str, str, str]) -> dict[str, str | None]:
        self.reguly = list(reguly)
        return {r["cel"]: r["krytyczna"] for r in self.odczyt()["reguly"]}

    def test_komentarz_nie_decyduje_o_krytycznosci(self) -> None:
        ochrona = self.ochrona(("8081/tcp", "Anywhere", "ssh"), ("8082/tcp", "Anywhere", "danaco-diagnostic"), ("8083/tcp", "Anywhere", "WireGuard"), ("22/tcp", "Anywhere", "inny opis"))
        self.assertEqual([ochrona[c] is None for c in ("8081/tcp", "8082/tcp", "8083/tcp")], [True, True, True])
        self.assertIn("SSH", ochrona["22/tcp"])

    def test_port_ssh_pochodzi_z_sshd_a_nie_ze_stalej(self) -> None:
        self.porty_sshd = [2222]
        ochrona = self.ochrona(("22/tcp", "Anywhere", ""), ("2222/tcp", "Anywhere", ""))
        self.assertIsNone(ochrona["22/tcp"])
        self.assertIn("SSH", ochrona["2222/tcp"])

    def test_wiele_portow_sshd_i_awaria_sshd_t(self) -> None:
        self.porty_sshd = [22, 2200]
        self.assertIn("SSH", self.ochrona(("2200/tcp", "Anywhere", ""))["2200/tcp"])
        self.porty_sshd = []
        self.assertIn("SSH", self.ochrona(("22/tcp", "Anywhere", ""))["22/tcp"])

    def test_zakres_i_lista_portow_z_portem_ssh_albo_diagnostyki(self) -> None:
        ochrona = self.ochrona(
            ("20:30/tcp", "Anywhere", ""), ("80,22/tcp", "Anywhere", ""), ("9000:9200/tcp", "Anywhere", ""), ("9100,9200/tcp", "Anywhere", ""),
            ("23:30/tcp", "Anywhere", ""), ("80,443/tcp", "Anywhere", ""),
        )
        self.assertIn("SSH", ochrona["20:30/tcp"])
        self.assertIn("SSH", ochrona["80,22/tcp"])
        self.assertIn("diagnostyki", ochrona["9000:9200/tcp"])
        self.assertIsNone(ochrona["9100,9200/tcp"])
        self.assertIsNone(ochrona["23:30/tcp"])
        self.assertIsNone(ochrona["80,443/tcp"])

    def test_diagnostyka_krytyczna_na_dowolnym_lączu(self) -> None:
        self.assertIn("diagnostyki", self.ochrona(("9180/tcp", "Anywhere", ""))["9180/tcp"])

    def test_reguly_bez_portu_sa_krytyczne(self) -> None:
        reguly = [r for r in z.rozbierz_status("""Status: active

[ 1] Anywhere on danaco-vrack   ALLOW IN    Anywhere
[ 2] Anywhere                   ALLOW IN    10.77.0.0/24
[ 3] 10.0.0.5                   ALLOW IN    Anywhere
[ 4] Anywhere (v6)              ALLOW IN    2001:db8::/32
[ 5] 8080/tcp                   ALLOW IN    Anywhere
""")["reguly"]]
        wyniki = [z.skutek_krytycznej_reguly(self.u, r, {22}) for r in reguly]
        self.assertEqual([w is not None for w in wyniki], [True, True, True, True, False])
        self.assertTrue(all("bez wskazanego portu" in w for w in wyniki[:4] if w))
        self.assertEqual(reguly[0]["interfejs"], "danaco-vrack")

    def test_lacza_wireguard_i_vrack_z_ustawien(self) -> None:
        ochrona = self.ochrona(
            ("8085/tcp on wg0", "Anywhere", ""), ("8086/tcp on wg-nexus", "Anywhere", ""), ("8087/tcp on enp7s0", "Anywhere", ""), ("8088/tcp on danaco-vrack", "Anywhere", ""),
            ("8089/tcp on eth0", "Anywhere", ""), ("8090/tcp on lo", "Anywhere", ""),
        )
        for cel in ("8085/tcp on wg0", "8086/tcp on wg-nexus", "8087/tcp on enp7s0", "8088/tcp on danaco-vrack"):
            self.assertIn("sieci prywatnej", ochrona[cel], cel)
        self.assertIsNone(ochrona["8089/tcp on eth0"])
        self.assertIsNone(ochrona["8090/tcp on lo"])

    def test_czytelne_opisy_reguly(self) -> None:
        self.reguly = [("Anywhere on danaco-vrack", "Anywhere", ""), ("22/tcp", "10.1.1.1", "")]
        opisy = {r["cel"]: (r["cel_opis"], r["zrodlo_opis"]) for r in self.odczyt()["reguly"]}
        self.assertEqual(opisy["Anywhere on danaco-vrack"], ("Każdy port na łączu danaco-vrack", "każdy adres"))
        self.assertEqual(opisy["22/tcp"], ("22/tcp", "10.1.1.1"))

    def test_blad_polecenia(self) -> None:
        self.kod_ufw = 1
        with self.assertRaises(BladAkcji) as kontekst:
            self.odczyt()
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("zapora odmawia", kontekst.exception.komunikat)


class TestDodaniaReguly(PodstawaZapory):
    CEL = {"port": 8080, "protokol": "tcp", "zrodlo": "10.0.0.0/24", "interfejs": "", "komentarz": "biuro"}

    def test_opis_bez_pola_do_wpisania_numeru_portu(self) -> None:
        opis = self.przygotuj(z.DODAJ, self.CEL)
        self.assertEqual(opis["opis"], "Otworzyć port 8080/tcp z 10.0.0.0/24 na serwerze danaco-nexus?")
        self.assertEqual(opis["ryzyko"], "srednie")
        self.assertNotIn("potwierdzenie_dodatkowe", opis)

    def test_regula_dla_calego_internetu_ma_wysokie_ryzyko(self) -> None:
        opis = self.przygotuj(z.DODAJ, {**self.CEL, "zrodlo": ""})
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertIn("całego internetu", " ".join(opis["ostrzezenia"]))

    def test_zrodlo_obejmujace_caly_internet_ma_wysokie_ryzyko(self) -> None:
        for zrodlo in ("0.0.0.0/0", "::/0"):
            with self.subTest(zrodlo=zrodlo):
                opis = self.przygotuj(z.DODAJ, {**self.CEL, "zrodlo": zrodlo})
                self.assertEqual(opis["ryzyko"], "wysokie")
                self.assertIn("z całego internetu", opis["opis"])
                self.assertEqual({s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}["Źródło"], "cały internet")
        self.assertEqual(self.przygotuj(z.DODAJ, {**self.CEL, "zrodlo": "0.0.0.0/0", "interfejs": "lo"})["ryzyko"], "srednie")

    def test_dodanie_dodaje_regule_po_zatwierdzeniu(self) -> None:
        self.przygotuj(z.DODAJ, self.CEL)
        self.assertFalse(any(a[:2] == ["ufw", "allow"] for a in self.wewnetrzne()))
        wynik = self.wykonaj(self.przygotuj(z.DODAJ, self.CEL)["token"])
        self.assertIn("Reguła została dodana", wynik["komunikat"])
        self.assertIn(["ufw", "allow", "in", "from", "10.0.0.0/24", "to", "any", "port", "8080", "proto", "tcp", "comment", "biuro"], self.wewnetrzne())
        self.assertIn(("8080/tcp", "10.0.0.0/24", "biuro"), self.reguly)

    def test_powtorzona_regula_jest_odmowa(self) -> None:
        self.reguly.append(("8080/tcp", "10.0.0.0/24", "biuro"))
        token = self.przygotuj(z.DODAJ, self.CEL)["token"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-niedozwolony")

    def test_wylaczona_zapora(self) -> None:
        self.aktywna = False
        self.assertEqual(self.kod_bledu(self.przygotuj, z.DODAJ, self.CEL), "cel-niedozwolony")

    def test_blad_ufw_wraca_z_przyczyna(self) -> None:
        token = self.przygotuj(z.DODAJ, self.CEL)["token"]
        self.kod_ufw = 1
        with self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(token)
        self.assertIn("zapora odmawia", kontekst.exception.komunikat)


class TestUsunieciaReguly(PodstawaZapory):
    def cel(self, do: str) -> dict[str, Any]:
        regula = next(r for r in z.rozbierz_status(self.tekst_statusu())["reguly"] if r["cel"] == do)
        return {"numery": regula["numery"], "regula": regula["id"]}

    def test_usuniecie_kasuje_wiersz_ipv4_i_ipv6(self) -> None:
        cel = self.cel("25/tcp")
        opis = self.przygotuj(z.USUN, cel)
        self.assertEqual(opis["ryzyko"], "srednie")
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        wynik = self.wykonaj(opis["token"])
        self.assertIn("Reguła została usunięta", wynik["komunikat"])
        self.assertNotIn("25/tcp", [r[0] for r in self.reguly])

    def test_kasowanie_od_najwyzszego_numeru(self) -> None:
        cel = self.cel("80/tcp")
        self.wykonaj(self.przygotuj(z.USUN, cel)["token"])
        numery = [int(a[3]) for a in self.wewnetrzne() if a[:3] == ["ufw", "--force", "delete"]]
        self.assertEqual(numery, sorted(numery, reverse=True))
        self.assertEqual(len(numery), len(cel["numery"]))

    def test_port_caddy_ma_wysokie_ryzyko(self) -> None:
        self.assertEqual(self.przygotuj(z.USUN, self.cel("443/tcp"))["ryzyko"], "wysokie")

    def test_regula_z_komentarzem_ssh_na_innym_porcie_jest_usuwalna(self) -> None:
        self.reguly.append(("8081/tcp", "10.0.0.0/8", "ssh tymczasowo"))
        self.wykonaj(self.przygotuj(z.USUN, self.cel("8081/tcp"))["token"])
        self.assertNotIn("8081/tcp", [r[0] for r in self.reguly])

    def test_opis_usuwanej_reguly_jest_po_polsku(self) -> None:
        self.reguly.append(("8081/tcp on lo", "Anywhere", ""))
        self.assertIn("od każdego adresu", self.przygotuj(z.USUN, self.cel("8081/tcp on lo"))["opis"])

    def test_reguly_krytyczne_maja_okno_z_opisem_skutku_zamiast_odmowy(self) -> None:
        for do, fragment in (("22/tcp", "nie połączysz się z serwerem przez SSH"), ("51820/udp", "serwery stracą ze sobą łączność"), ("9180/tcp on danaco-vrack", "strona przestanie być dostępna")):
            with self.subTest(regula=do):
                opis = self.przygotuj(z.USUN, self.cel(do))
                self.assertEqual(opis["ryzyko"], "wysokie")
                self.assertIn(fragment, opis["krytyczne"])
                self.assertTrue(opis["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))

    def test_zwykla_regula_nie_ma_pola_krytycznego(self) -> None:
        self.assertIsNone(self.przygotuj(z.USUN, self.cel("25/tcp"))["krytyczne"])

    def test_lista_zmienila_sie(self) -> None:
        cel = self.cel("25/tcp")
        self.assertEqual(self.kod_bledu(self.przygotuj, z.USUN, {**cel, "numery": [cel["numery"][0] + 1]}), "cel-zmienil-sie")
        token = self.przygotuj(z.USUN, cel)["token"]
        self.reguly = [r for r in self.reguly if r[0] != "25/tcp"]
        self.assertEqual(self.kod_bledu(self.wykonaj, token), "cel-zmienil-sie")

    def test_regule_krytyczna_da_sie_usunac(self) -> None:
        cel = self.cel("22/tcp")
        wynik = z.wykonaj(Kontekst(self.u, korzen=self.korzen, wykonawca=self.wykonawca), self.u, z.USUN, cel)
        self.assertIn("Reguła została usunięta", wynik["komunikat"])
        self.assertNotIn("22/tcp", [r[0] for r in self.reguly])


if __name__ == "__main__":
    unittest.main()
