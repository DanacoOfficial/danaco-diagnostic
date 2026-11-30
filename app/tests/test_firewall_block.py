# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import socket
import threading
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import address_protection as oa
from danaco_diagnostic import firewall as z
from danaco_diagnostic.actions import Akcje
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.authentication import BladAkcji, Uwierzytelnianie

from .base import LIMIT_AWARYJNY_S, ustawienia_probne
from .management_helpers import PodstawaZarzadzania

ADRES = "203.0.113.7"
ADRES_V6 = "2001:db8:bad::1"
INTERFEJSY = [
    {"ifname": "lo", "addr_info": [{"local": "127.0.0.1", "prefixlen": 8}]},
    {"ifname": "enp6s0", "addr_info": [{"local": "198.51.100.10", "prefixlen": 24}]},
    {"ifname": "enp7s0", "addr_info": [{"local": "192.168.77.2", "prefixlen": 24}]},
    {"ifname": "danaco-vrack", "addr_info": [{"local": "10.77.0.2", "prefixlen": 24}]},
]


class PodstawaBlokad(PodstawaZarzadzania):
    """Mock UFW z numeracją i walidacją pozycji jak w prawdziwym ufw: wiersze IPv4 przed IPv6, pozycja liczona wspólnie."""

    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(
            self.katalog, haslo_modul=str(self.modul), port=9180, katalog_stanu=str(self.katalog / "stan"),
            sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}],
            siec={"monitoring_json": None, "vrack": "enp7s0", "wireguard": "danaco-vrack"},
        )
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        self.wiersze: list[dict[str, Any]] = [
            {"do": "22/tcp", "od": "Anywhere", "akcja": "ALLOW", "kom": "", "v6": False},
            {"do": "443/tcp", "od": "Anywhere", "akcja": "ALLOW", "kom": "Caddy HTTPS", "v6": False},
            {"do": "22/tcp", "od": "Anywhere", "akcja": "ALLOW", "kom": "", "v6": True},
            {"do": "443/tcp", "od": "Anywhere", "akcja": "ALLOW", "kom": "Caddy HTTPS", "v6": True},
        ]
        self.interfejsy = INTERFEJSY
        self.kod_ufw = 0
        self.hosty_ssh: dict[str, str] = {}
        self.root_bez_aliasow = False

    def uporzadkowane(self) -> list[dict[str, Any]]:
        return [w for w in self.wiersze if not w["v6"]] + [w for w in self.wiersze if w["v6"]]

    def tekst_statusu(self) -> str:
        linie = ["Status: active", "", "     To                         Action      From", "     --                         ------      ----"]
        for numer, w in enumerate(self.uporzadkowane(), 1):
            do = (w["do"].replace("/", " (v6)/", 1) if "/" in w["do"] else w["do"] + " (v6)") if w["v6"] else w["do"]
            od = w["od"] + (" (v6)" if w["v6"] and w["od"] == "Anywhere" else "")
            linie.append(f"[{numer:2}] {do:27} {w['akcja']} IN     {od:26}" + (f" # {w['kom']}" if w["kom"] else ""))
        return "\n".join(linie) + "\n"

    def symuluj(self, argv: list[str]) -> tuple[int, str] | None:
        if argv[:2] == ["sshd", "-T"]:
            return 0, "port 22\n"
        if argv[:3] == ["ip", "-j", "addr"]:
            return 0, json.dumps(self.interfejsy)
        if argv[:2] == ["ssh", "-G"] or (argv[0] == "setpriv" and argv[-3:-1] == ["ssh", "-G"]):
            alias = argv[-1]
            if argv[0] == "ssh" and self.root_bez_aliasow:
                return 0, f"user root\nhostname {alias}\nport 22\n"
            return (0, f"user admin\nhostname {self.hosty_ssh[alias]}\nport 22\n") if alias in self.hosty_ssh else (1, "")
        if argv[0] != "ufw":
            return None
        if self.kod_ufw:
            return self.kod_ufw, "ERROR: zapora odmawia\n"
        if argv[1:3] == ["status", "numbered"]:
            return 0, self.tekst_statusu()
        if argv[1:3] == ["status", "verbose"]:
            return 0, "Status: active\nDefault: deny (incoming), allow (outgoing), deny (routed)\n"
        if argv[1:3] == ["--force", "delete"]:
            self.wiersze.remove(self.uporzadkowane()[int(argv[3]) - 1])
            return 0, "Rule deleted\n"
        pozycja = 0
        if argv[1] == "insert":
            pozycja, argv = int(argv[2]), [argv[0], *argv[3:]]
        assert argv[1:4] == ["deny", "in", "from"] and argv[5:7] == ["to", "any"], argv
        v6 = ":" in argv[4]
        ile_v4 = sum(1 for w in self.wiersze if not w["v6"])
        ile_v6 = len(self.wiersze) - ile_v4
        if pozycja and (pozycja > ile_v4 + ile_v6 or (not v6 and pozycja > ile_v4) or (v6 and pozycja <= ile_v4)):
            return 1, f"ERROR: Invalid position '{pozycja}'\n"
        nowy = {"do": "Anywhere", "od": argv[4], "akcja": "DENY", "kom": argv[argv.index("comment") + 1] if "comment" in argv else "", "v6": v6}
        indeksy = [i for i, w in enumerate(self.wiersze) if w["v6"] == v6]
        miejsce = (indeksy[pozycja - 1 - (ile_v4 if v6 else 0)] if indeksy else len(self.wiersze)) if pozycja else (indeksy[-1] + 1 if indeksy else len(self.wiersze))
        self.wiersze.insert(miejsce, nowy)
        return 0, "Rule inserted\n"

    def blokuj(self, adres: str = ADRES, komentarz: str = "", zrodlo: str = "10.0.0.1") -> dict[str, Any]:
        opis = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": adres, "komentarz": komentarz}}, zrodlo)
        return self.akcje.wykonaj({"token": opis["token"], "haslo": ""}, zrodlo, zalogowany=True)

    def widok(self) -> dict[str, Any]:
        return z.odczytaj(Kontekst(self.u, korzen=self.korzen, wykonawca=self.wykonawca))


class TestWalidacjiBlokady(unittest.TestCase):
    def test_poprawne_cele_sa_normalizowane(self) -> None:
        self.assertEqual(z.waliduj_cel(z.ZABLOKUJ_ADRES, {"adres": " 203.0.113.7 ", "komentarz": " atak "}), {"adres": "203.0.113.7", "komentarz": "atak"})
        self.assertEqual(z.waliduj_cel(z.ZABLOKUJ_ADRES, {"adres": "203.0.113.9/24", "komentarz": ""})["adres"], "203.0.113.0/24")
        self.assertEqual(z.waliduj_cel(z.ZABLOKUJ_ADRES, {"adres": "2001:DB8:0:0::1", "komentarz": ""})["adres"], "2001:db8::1")
        self.assertEqual(z.waliduj_cel(z.ZABLOKUJ_ADRES, {"adres": "::ffff:203.0.113.7", "komentarz": ""})["adres"], "203.0.113.7")

    def test_zle_cele(self) -> None:
        for cel in (
            {"adres": "nie-adres", "komentarz": ""}, {"adres": "", "komentarz": ""}, {"adres": 5, "komentarz": ""}, {"adres": "0.0.0.0", "komentarz": ""}, {"adres": "::", "komentarz": ""},
            {"adres": ADRES, "komentarz": "x" * 81}, {"adres": ADRES, "komentarz": "O'Brien"}, {"adres": ADRES, "komentarz": "a\nb"}, {"adres": ADRES}, {"adres": "1.2.3.4; id", "komentarz": ""}, None,
        ):
            with self.subTest(cel=cel):
                with self.assertRaises(BladAkcji) as kontekst:
                    z.waliduj_cel(z.ZABLOKUJ_ADRES, cel)
                self.assertEqual(kontekst.exception.kod, "zle-zadanie")

    def test_szerokie_sieci_nie_sa_odrzucane(self) -> None:
        """Szerokość blokady nie jest zakazana (okno opisze skutek); odrzucany jest tylko adres nieokreślony i zapis, który nie jest adresem."""
        for adres in ("203.0.0.0/16", "2001:db8:1::/48", "10.0.0.0/8", "0.0.0.0/0", "::/0", "2001:db8::/32"):
            with self.subTest(adres=adres):
                self.assertEqual(z.waliduj_cel(z.ZABLOKUJ_ADRES, {"adres": adres, "komentarz": ""})["adres"], adres)


class TestBlokadyAdresu(PodstawaBlokad):
    def test_opis_bez_pola_do_wpisania_adresu(self) -> None:
        opis = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": ADRES, "komentarz": "atak"}}, "10.0.0.1")
        self.assertEqual(opis["opis"], f"Zablokować adres {ADRES} w zaporze serwera danaco-nexus?")
        self.assertEqual(opis["ryzyko"], "srednie")
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        self.assertIn("Docker", " ".join(opis["ostrzezenia"]))

    def test_siec_ma_wysokie_ryzyko(self) -> None:
        opis = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": "203.0.113.0/24", "komentarz": ""}}, "10.0.0.1")
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertIn("256 adresów", " ".join(opis["ostrzezenia"]))

    def test_bardzo_duza_siec_ma_dodatkowe_ostrzezenie(self) -> None:
        opis = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": "203.0.0.0/8", "komentarz": ""}}, "10.0.0.1")
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertIn("bardzo duża sieć", " ".join(opis["ostrzezenia"]))
        mala = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": "203.0.0.0/16", "komentarz": ""}}, "10.0.0.1")
        self.assertNotIn("bardzo duża sieć", " ".join(mala["ostrzezenia"]))

    def test_blokada_staje_na_poczatku_listy_i_jest_widoczna_od_razu(self) -> None:
        wynik = self.blokuj(ADRES, "atak z sieci")
        self.assertIn(f"Adres {ADRES} został zablokowany", wynik["komunikat"])
        self.assertIn(["ufw", "insert", "1", "deny", "in", "from", ADRES, "to", "any", "comment", "atak z sieci"], self.wewnetrzne())
        reguly = self.widok()["reguly"]
        self.assertEqual((reguly[0]["dzialanie"], reguly[0]["zrodlo"], reguly[0]["komentarz"], reguly[0]["numery"]), ("DENY", ADRES, "atak z sieci", [1]))
        self.assertEqual([r["cel"] for r in reguly[1:]], ["22/tcp", "443/tcp"])

    def test_blokada_ipv6_idzie_na_poczatek_wierszy_ipv6(self) -> None:
        self.blokuj(ADRES_V6)
        self.assertIn(["ufw", "insert", "3", "deny", "in", "from", ADRES_V6, "to", "any"], self.wewnetrzne())
        regula = next(r for r in self.widok()["reguly"] if r["dzialanie"] == "DENY")
        self.assertEqual((regula["zrodlo"], regula["numery"], regula["ipv6"]), (ADRES_V6, [3], True))

    def test_pusta_lista_i_pusta_rodzina_adresow_nie_uzywaja_insert(self) -> None:
        self.wiersze = []
        self.blokuj(ADRES)
        self.assertIn(["ufw", "deny", "in", "from", ADRES, "to", "any"], self.wewnetrzne())
        self.wiersze = [w for w in self.wiersze] + [{"do": "22/tcp", "od": "Anywhere", "akcja": "ALLOW", "kom": "", "v6": False}]
        self.blokuj(ADRES_V6)
        self.assertIn(["ufw", "deny", "in", "from", ADRES_V6, "to", "any"], self.wewnetrzne())

    def test_ponowna_blokada_tego_samego_adresu_jest_odmowa(self) -> None:
        self.blokuj(ADRES)
        with self.assertRaises(BladAkcji) as kontekst:
            self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": ADRES, "komentarz": ""}}, "10.0.0.1")
        self.assertEqual((kontekst.exception.kod, kontekst.exception.komunikat), ("cel-niedozwolony", "Ten adres jest już zablokowany w zaporze."))

    def test_zlecenie_z_tokenu_po_zmianie_stanu_nie_dubluje_reguly(self) -> None:
        opis = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": ADRES, "komentarz": ""}}, "10.0.0.1")
        self.wiersze.insert(0, {"do": "Anywhere", "od": ADRES, "akcja": "DENY", "kom": "", "v6": False})
        with self.assertRaises(BladAkcji) as kontekst:
            self.akcje.wykonaj({"token": opis["token"], "haslo": ""}, "10.0.0.1", zalogowany=True)
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertEqual(sum(1 for w in self.wiersze if w["akcja"] == "DENY"), 1)

    def test_samo_przygotowanie_nie_blokuje_adresu(self) -> None:
        self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": ADRES, "komentarz": ""}}, "10.0.0.1")
        self.assertFalse(any(w["akcja"] == "DENY" for w in self.wiersze))

    def test_blad_ufw_wraca_z_przyczyna(self) -> None:
        opis = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": ADRES, "komentarz": ""}}, "10.0.0.1")
        self.kod_ufw = 1
        with self.assertRaises(BladAkcji) as kontekst:
            self.akcje.wykonaj({"token": opis["token"], "haslo": ""}, "10.0.0.1", zalogowany=True)
        self.assertIn("zapora odmawia", kontekst.exception.komunikat)

    def test_wylaczona_zapora(self) -> None:
        stary = self.symuluj
        self.symuluj = lambda argv: (0, "Status: inactive\n") if argv[:3] == ["ufw", "status", "numbered"] else stary(argv)  # type: ignore[method-assign]
        with self.assertRaises(BladAkcji) as kontekst:
            self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": ADRES, "komentarz": ""}}, "10.0.0.1")
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")

    def test_regula_blokujaca_jest_usuwalna_i_znika_z_widoku(self) -> None:
        self.blokuj(ADRES)
        regula = next(r for r in self.widok()["reguly"] if r["dzialanie"] == "DENY")
        self.assertIsNone(regula["krytyczna"])
        opis = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.USUN, "cel": {"numery": regula["numery"], "regula": regula["id"]}}, "10.0.0.1")
        self.assertTrue(opis["opis"].startswith("Zdjąć blokadę zapory"))
        self.akcje.wykonaj({"token": opis["token"], "haslo": ""}, "10.0.0.1", zalogowany=True)
        self.assertFalse(any(r["dzialanie"] == "DENY" for r in self.widok()["reguly"]))

    def test_usuniecie_reguly_blokujacej_port_ostrzega_o_otwarciu_portu(self) -> None:
        self.wiersze.insert(0, {"do": "5432/tcp", "od": "Anywhere", "akcja": "DENY", "kom": "", "v6": False})
        regula = next(r for r in self.widok()["reguly"] if r["dzialanie"] == "DENY")
        self.assertIsNone(regula["krytyczna"])
        opis = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.USUN, "cel": {"numery": regula["numery"], "regula": regula["id"]}}, "10.0.0.1")
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertIn("zamyka port", " ".join(opis["ostrzezenia"]))
        self.assertNotIn("potwierdzenie_dodatkowe", opis)

    def test_wpis_w_dzienniku_akcji(self) -> None:
        self.blokuj(ADRES, "atak")
        wpis = next(w for w in self.dziennik.ostatnie_akcje(10) if w["akcja"] == z.ZABLOKUJ_ADRES and w["zdarzenie"] == "wykonanie")
        self.assertEqual((wpis["wynik"], wpis["cel"]), ("ok", {"adres": ADRES, "komentarz": "atak"}))


class TestBezpiecznikowBlokady(PodstawaBlokad):
    def odmowa(self, adres: str, zrodlo: str = "10.0.0.1") -> str:
        """Skutek blokady adresu krytycznego: blokada nie jest zabroniona, okno mówi wprost, kogo odetnie, i ma wysokie ryzyko."""
        opis = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": adres, "komentarz": ""}}, zrodlo)
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertTrue(opis["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))
        return opis["krytyczne"]

    def test_adres_z_ktorego_laczy_sie_wlasciciel(self) -> None:
        self.assertIn("właśnie łączysz się", self.odmowa("198.18.0.5", zrodlo="198.18.0.5"))
        self.assertIn("właśnie łączysz się", self.odmowa("198.18.0.0/24", zrodlo="198.18.0.5"))
        self.assertIn("właśnie łączysz się", self.odmowa("2001:db8:77::/48", zrodlo="2001:db8:77::5"))
        self.assertIn("właśnie łączysz się", self.odmowa("198.18.0.5", zrodlo="::ffff:198.18.0.5"))

    def test_adres_logowania_wlasciciela_z_ostatniej_doby(self) -> None:
        from danaco_diagnostic import official_addresses
        teraz = Kontekst(self.u).teraz_unix()
        official_addresses.dopisz(self.u.katalog_odwiedzin, "198.18.5.5", teraz - 3600)
        official_addresses.dopisz(self.u.katalog_odwiedzin, "198.18.6.6", teraz - 3 * 86400)
        self.assertIn("zalogowałeś się", self.odmowa("198.18.5.5"))
        self.assertTrue(self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": "198.18.6.6", "komentarz": ""}}, "10.0.0.1")["token"])

    def test_adresy_serwerow_danaco(self) -> None:
        for adres in ("10.77.0.1", "10.77.0.2", "10.77.0.10", "127.0.0.1", "198.51.100.10"):
            with self.subTest(adres=adres):
                self.assertIn("serwer", self.odmowa(adres).lower())

    def test_siec_prywatna_vrack_i_tunel(self) -> None:
        for adres in ("192.168.77.50", "192.168.77.0/24", "10.77.0.55"):
            with self.subTest(adres=adres):
                self.assertIn("sieć prywatna", self.odmowa(adres).lower())
        self.assertIn("serwery stracą ze sobą łączność", self.odmowa("10.77.0.0/24"))

    def test_siec_zawierajaca_adres_krytyczny_ma_ostrzezenie(self) -> None:
        self.assertIn("serwer", self.odmowa("198.51.100.0/24").lower())
        self.assertIn("łączysz się", self.odmowa("198.18.0.0/16", zrodlo="198.18.200.1"))

    def test_petla_zwrotna(self) -> None:
        for adres in ("127.0.0.1", "127.5.5.5", "127.0.0.0/16", "::1"):
            with self.subTest(adres=adres):
                self.assertIn("pętla zwrotna", self.odmowa(adres))

    def test_adres_z_ustawien_strony_i_nasluchu(self) -> None:
        self.u = ustawienia_probne(
            self.katalog, haslo_modul=str(self.modul), katalog_stanu=str(self.katalog / "stan"), adresy_strony=["https://diagnostyka.example", "http://198.51.100.99:9180"],
            nasluch=["127.0.0.1", "198.51.100.88"], siec={"monitoring_json": None},
        )
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)
        self.assertIn("serwer", self.odmowa("198.51.100.99").lower())
        self.assertIn("serwer", self.odmowa("198.51.100.88").lower())

    def test_brak_polecenia_ip_nie_wylacza_pozostalych_zabezpieczen(self) -> None:
        self.interfejsy = []
        stary = self.symuluj
        self.symuluj = lambda argv: (127, "") if argv[:1] == ["ip"] else stary(argv)  # type: ignore[method-assign]
        self.assertIn("pętla zwrotna", self.odmowa("127.0.0.1"))
        self.assertIn("serwer", self.odmowa("10.77.0.1").lower())
        self.assertTrue(self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": ADRES, "komentarz": ""}}, "10.0.0.1")["token"])

    def test_samo_przygotowanie_nie_zmienia_zapory(self) -> None:
        for adres in ("127.0.0.1", "10.77.0.1", "198.18.0.5"):
            self.assertTrue(self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": adres, "komentarz": ""}}, "198.18.0.5")["token"])
        self.assertFalse(any(a[:2] in (["ufw", "insert"], ["ufw", "deny"]) for a in self.wewnetrzne()))

    def test_adres_krytyczny_da_sie_zablokowac_po_oknie_z_opisem_skutku(self) -> None:
        wynik = self.wykonaj_blokade("198.18.0.5", "198.18.0.5")
        self.assertIn("został zablokowany w zaporze", wynik["komunikat"])
        self.assertTrue(any(a[:2] in (["ufw", "insert"], ["ufw", "deny"]) for a in self.wewnetrzne()))

    def wykonaj_blokade(self, adres: str, zrodlo: str) -> dict[str, Any]:
        token = self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": adres, "komentarz": ""}}, zrodlo)["token"]
        return self.akcje.wykonaj({"token": token, "haslo": "", "potwierdzenie": adres}, zrodlo, zalogowany=True)


class TestBlokadyNaDrugimSerwerze(PodstawaBlokad):
    """Serwer odbierający podpisane polecenie dostaje adres właściciela w poleceniu i sam sprawdza bezpieczniki."""

    def odbiorca(self) -> Akcje:
        ustawienia = ustawienia_probne(self.katalog, serwer="danaco-server", serwer_akcji="danaco-nexus", katalog_stanu=str(self.katalog / "stan-odbiorcy"), siec={"monitoring_json": None})
        return Akcje(ustawienia, Uwierzytelnianie(ustawienia, self.zegar, self.zegar_unix), self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)

    def polecenie(self, adres: str, zrodlo: str | None) -> tuple[str, str]:
        tresc: dict[str, Any] = {"akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": adres, "komentarz": ""}, "tryb": "przygotuj"}
        if zrodlo is not None:
            tresc["zrodlo_wlasciciela"] = zrodlo
        return self.uw.podpisz(tresc)

    def test_adres_wlasciciela_z_polecenia_ma_ostrzezenie_na_drugim_serwerze(self) -> None:
        opis = self.odbiorca().wykonaj_podpisane(*self.polecenie("198.18.0.5", "198.18.0.5"), "10.77.0.2")
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertIn("właśnie łączysz się", opis["krytyczne"])

    def test_inny_adres_przechodzi_przygotowanie_na_drugim_serwerze(self) -> None:
        self.assertEqual(self.odbiorca().wykonaj_podpisane(*self.polecenie(ADRES, "198.18.0.5"), "10.77.0.2")["ryzyko"], "srednie")

    def test_zrodlo_z_polecenia_musi_byc_tekstem(self) -> None:
        tresc, podpis = self.uw.podpisz({"akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": ADRES, "komentarz": ""}, "tryb": "przygotuj", "zrodlo_wlasciciela": ["x"]})
        with self.assertRaises(BladAkcji) as kontekst:
            self.odbiorca().wykonaj_podpisane(tresc, podpis, "10.77.0.2")
        self.assertEqual(kontekst.exception.kod, "zle-zadanie")

    def test_zlecenie_z_nexusa_niesie_adres_wlasciciela_w_poleceniu(self) -> None:
        self.sasiedzi.odpowiedzi = [{"ok": False, "kod": "cel-niedozwolony", "komunikat": "x"}]
        with self.assertRaises(BladAkcji):
            self.akcje.przygotuj({"serwer": "danaco-server", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": ADRES, "komentarz": ""}}, "198.18.0.5")
        self.assertEqual(self.sasiedzi.wyslane[0][1]["zrodlo_wlasciciela"], "198.18.0.5")


class TestNazwSerwerow(PodstawaBlokad):
    """Serwery zapisane nazwą (domena strony, adres sąsiada, alias SSH) są rozwiązywane na adresy IPv4 i IPv6."""

    def ustaw(self, **nadpisania: Any) -> None:
        self.u = ustawienia_probne(
            self.katalog, haslo_modul=str(self.modul), katalog_stanu=str(self.katalog / "stan"), siec={"monitoring_json": None}, **nadpisania,
        )
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, korzen=self.korzen)

    def blokada(self, adres: str) -> dict[str, Any]:
        return self.akcje.przygotuj({"serwer": "danaco-nexus", "akcja": z.ZABLOKUJ_ADRES, "cel": {"adres": adres, "komentarz": ""}}, "10.0.0.1")

    def odmowa(self, adres: str) -> str:
        opis = self.blokada(adres)
        self.assertEqual(opis["ryzyko"], "wysokie")
        return opis["krytyczne"]

    def test_sasiad_zapisany_nazwa_domenowa_ma_ostrzezenie_pod_wszystkimi_adresami(self) -> None:
        self.ustaw(sasiedzi=[{"serwer": "danaco-server", "adresy": ["https://serwer2.example.pl:9180"]}])
        with mock.patch.object(oa, "_rozwiaz", return_value=["198.51.100.77", "2001:db8:77::1"]) as rozwiaz:
            self.assertIn("serwera Danaco", self.odmowa("198.51.100.77"))
            self.assertIn("serwera Danaco", self.odmowa("2001:db8:77::/48"))
            self.assertTrue(self.blokada("203.0.113.9")["token"])
        rozwiaz.assert_called_with("serwer2.example.pl")

    def test_domena_strony_jest_rozwiazywana(self) -> None:
        self.ustaw(adresy_strony=["https://diagnostyka.example.pl", "http://127.0.0.1:18999"])
        with mock.patch.object(oa, "_rozwiaz", return_value=["198.51.100.10"]):
            self.assertIn("serwera Danaco", self.odmowa("198.51.100.10"))

    def test_alias_ssh_sasiada_jest_zamieniany_na_host(self) -> None:
        self.hosty_ssh = {"danaco-server": "198.51.100.88"}
        self.ustaw(sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": "admin"}])
        self.assertIn("serwera Danaco", self.odmowa("198.51.100.88"))
        self.hosty_ssh = {"danaco-server": "serwer2.example.pl"}
        with mock.patch.object(oa, "_rozwiaz", return_value=["198.51.100.99"]):
            self.assertIn("serwera Danaco", self.odmowa("198.51.100.99"))

    def test_alias_jest_czytany_z_konfiguracji_konta_laczacego_serwery(self) -> None:
        self.root_bez_aliasow = True
        self.hosty_ssh = {"danaco-web": "198.51.100.66"}
        self.ustaw(sasiedzi=[{"serwer": "danaco-web", "adresy": [], "ssh": "danaco-web", "ssh_konto": "admin"}])
        with mock.patch.object(oa, "_rozwiaz", side_effect=socket.gaierror("brak DNS")):
            self.assertIn("serwera Danaco", self.odmowa("198.51.100.66"))
            self.assertTrue(self.blokada("203.0.113.9")["token"])
        polecenie = next(a for a in self.wewnetrzne() if a[0] == "setpriv")
        self.assertEqual(polecenie[:3], ["setpriv", "--reuid", "admin"])

    def test_nieudane_rozwiazanie_nazwy_ostrzega_zamiast_wstrzymac_blokade(self) -> None:
        self.ustaw(sasiedzi=[{"serwer": "danaco-server", "adresy": ["https://serwer2.example.pl:9180"]}])
        with mock.patch.object(oa, "_rozwiaz", side_effect=socket.gaierror("brak DNS")):
            komunikat = self.odmowa("203.0.113.9")
            self.assertIn("Nie udało się ustalić adresów serwerów Danaco (nazwa: serwer2.example.pl)", komunikat)
            self.assertIn("pętla zwrotna", self.odmowa("127.0.0.1"))
        self.assertFalse(any(a[:2] == ["ufw", "insert"] for a in self.wewnetrzne()))

    def test_pusta_odpowiedz_resolvera_tez_ostrzega(self) -> None:
        self.ustaw(sasiedzi=[{"serwer": "danaco-server", "adresy": ["https://serwer2.example.pl:9180"]}])
        with mock.patch.object(oa, "_rozwiaz", return_value=[]):
            self.assertIn("Nie udało się ustalić", self.odmowa("203.0.113.9"))

    def test_zbyt_wolne_rozwiazanie_tez_ostrzega(self) -> None:
        self.ustaw(sasiedzi=[{"serwer": "danaco-server", "adresy": ["https://serwer2.example.pl:9180"]}])
        # Resolver nie odpowiada, dopóki test się nie skończy (a nie przez stałe 0,5 s), więc opóźnienia planisty nie dają odpowiedzi przed limitem.
        zwolnij = threading.Event()
        self.addCleanup(zwolnij.set)
        with mock.patch.object(oa, "_rozwiaz", side_effect=lambda _: zwolnij.wait(LIMIT_AWARYJNY_S) and ["198.51.100.1"]), mock.patch.object(oa, "LIMIT_ROZWIAZANIA_S", 0.05):
            self.assertIn("Nie udało się ustalić", self.odmowa("203.0.113.9"))

    def test_alias_ssh_bez_odpowiedzi_ostrzega(self) -> None:
        self.ustaw(sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-server", "ssh_konto": "admin"}])
        self.assertIn("Nie udało się ustalić adresów serwerów Danaco (nazwa: danaco-server)", self.odmowa("203.0.113.9"))

    def test_adresy_zapisane_liczbowo_nie_wymagaja_resolvera(self) -> None:
        self.ustaw(sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}])
        with mock.patch.object(oa, "_rozwiaz", side_effect=AssertionError("resolver nie powinien być użyty")):
            self.assertTrue(self.blokada("203.0.113.9")["token"])


class TestPomocniczeOchrony(unittest.TestCase):
    def test_siec_z_tekstu(self) -> None:
        self.assertEqual(str(oa.siec("203.0.113.7")), "203.0.113.7/32")
        self.assertEqual(str(oa.siec("::ffff:203.0.113.7")), "203.0.113.7/32")
        self.assertIsNone(oa.siec("zły"))


if __name__ == "__main__":
    unittest.main()
