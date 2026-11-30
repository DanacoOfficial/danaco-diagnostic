# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Historia logowań: normalizacja zdarzeń SSH, sudo, su, konsoli i Diagnostic z wycinków dziennika systemd (`tests/data/login-history`), podsumowanie,
nowe adresy, adresy własne, lokalizacja, filtry, sortowanie, strony oraz odczyt przez rejestr odczytów zarządzania (także dla drugiego serwera)."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import official_addresses, management_reads
from danaco_diagnostic import login_history as lh
from danaco_diagnostic.context import BladPolecenia
from danaco_diagnostic.authentication import BladAkcji

from . import login_history_helpers as pomoc
from . import mmdb_sample
from .login_history_helpers import TERAZ, TERAZ_UNIX, polecenie_probne, rozpakuj_polecenie, wpis_utmp
from .base import PrzypadekZKatalogiem, ustawienia_probne

G, D = 3600, 86400


class PodstawaHistorii(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        lh.wyczysc_pamiec()
        self.addCleanup(lh.wyczysc_pamiec)
        self.wywolania: list[list[str]] = []
        self.inne_wywolania: list[list[str]] = []
        self.awarie: dict[str, Exception] = {}
        self.korzen = self.katalog / "korzen"
        (self.korzen / "var" / "log").mkdir(parents=True)

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        """Zastępnik poleceń systemu (`journalctl` na wycinkach dziennika, `fail2ban-client`, `ufw`); `wywolania` to odczyty dziennika, `inne_wywolania` pozostałe polecenia.
        Wybrany identyfikator dziennika albo nazwa polecenia może kończyć się awarią (`awarie`)."""
        wewnetrzne = rozpakuj_polecenie(argv)
        (self.wywolania if wewnetrzne[0] == "journalctl" else self.inne_wywolania).append(argv)
        for nazwa in [wewnetrzne[0], *(argv[i + 1] for i, a in enumerate(argv) if a == "-t")]:
            if nazwa in self.awarie:
                raise self.awarie[nazwa]
        return polecenie_probne(argv, czas_s)

    def zapisz_utmp(self, nazwa: str, *rekordy: bytes) -> None:
        (self.korzen / "var" / "log" / nazwa).write_bytes(b"".join(rekordy))

    def odczyt(self, parametry: dict[str, Any] | None = None, **ustawienia: Any) -> dict[str, Any]:
        kontekst = self.kontekst(ustawienia_probne(self.katalog, **ustawienia), wykonawca=self.wykonawca, teraz=TERAZ, korzen=self.korzen)
        return lh.odczytaj(kontekst, parametry)

    def zdarzenia(self, usluga: str = "") -> list[dict[str, Any]]:
        """Wszystkie zdarzenia z okna 30 dni (bez filtrów listy), od najnowszych."""
        kontekst = self.kontekst(wykonawca=self.wykonawca, teraz=TERAZ, korzen=self.korzen)
        zdarzenia, _ = lh._zbierz(kontekst, TERAZ_UNIX - 30 * D, TERAZ_UNIX - 7 * D)
        return sorted((z for z in zdarzenia if not usluga or z["usluga"] == usluga), key=lambda z: z["czas"], reverse=True)

    def kod(self, parametry: dict[str, Any]) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            self.odczyt(parametry)
        return kontekst.exception.kod


class TestParametrow(PodstawaHistorii):
    def test_domyslne(self) -> None:
        w = lh.waliduj_parametry(None)
        self.assertEqual((w["okres"], w["usluga"], w["wynik"], w["sortuj"], w["kierunek"], w["strona"], w["na_stronie"]), ("7d", "dostep", "", "czas", "malejaco", 1, 50))

    def test_zle_parametry(self) -> None:
        for parametry in (
            {"okres": "rok"}, {"okres": "dowolny"}, {"od": "wczoraj"}, {"od": "2026-10-07T10:00:00Z", "do": "2026-10-07T09:00:00Z"}, {"usluga": "telnet"}, {"wynik": "zle"},
            {"konto": "x" * 65}, {"konto": "a\nb"}, {"konto": 5}, {"adres": "x; reboot"}, {"adres": "1.2.3.4 or 1=1"}, {"sortuj": "haslo"}, {"kierunek": "w bok"},
            {"strona": 0}, {"strona": "1"}, {"strona": True}, {"na_stronie": 30}, {"nieznane": 1},
        ):
            with self.subTest(parametry=parametry):
                self.assertEqual(self.kod(parametry), "zle-zadanie")

    def test_dobre_parametry(self) -> None:
        w = lh.waliduj_parametry({"okres": "dowolny", "od": "2026-10-01T00:00:00Z", "usluga": "ssh", "wynik": "failed", "konto": " admin ", "adres": "198.51.100.0/24", "na_stronie": 25})
        self.assertEqual((w["od"], w["konto"], w["adres"]), (datetime(2026, 10, 1, tzinfo=timezone.utc).timestamp(), "admin", "198.51.100.0/24"))
        self.assertEqual(lh.waliduj_parametry({"adres": "2001:db8::5"})["adres"], "2001:db8::5")


class TestPolecenDziennika(PodstawaHistorii):
    def test_jedno_polecenie_na_zrodlo_z_oknem_i_wzorcem(self) -> None:
        self.odczyt()
        identyfikatory = [tuple(a[i + 1] for i, x in enumerate(a) if x == "-t") for a in self.wywolania]
        self.assertEqual(identyfikatory, [("sshd", "sshd-session", "sshd-auth"), ("sudo",), ("su", "su-l"), ("login",), ("danaco-diagnostic",)])
        for argv in self.wywolania:
            self.assertEqual(argv[:2], ["journalctl", "--no-pager"])
            self.assertEqual(argv[argv.index("--until") + 1], "2026-10-21 12:00:00 UTC")
            self.assertIn("-g", argv)
            self.assertEqual(argv[argv.index("-o") + 1], "json")
        ssh, sudo = self.wywolania[0], self.wywolania[1]
        # Adresy i logowania z 30 dni, polecenia z 7 dni; wszystko od najnowszych z limitem.
        self.assertEqual(ssh[ssh.index("--since") + 1], "2026-09-21 12:00:00 UTC")
        self.assertEqual(sudo[sudo.index("--since") + 1], "2026-10-14 12:00:00 UTC")
        self.assertEqual((ssh[ssh.index("-n") + 1], sudo[sudo.index("-n") + 1]), (str(lh.MAKS_WPISOW_SSH), str(lh.MAKS_WPISOW_SUDO)))
        self.assertIn("-r", ssh)

    def test_okres_dluzszy_niz_30_dni_rozszerza_odczyt(self) -> None:
        self.odczyt({"okres": "dowolny", "od": "2026-08-01T00:00:00Z", "do": "2026-08-10T00:00:00Z"})
        self.assertEqual(self.wywolania[1][self.wywolania[1].index("--since") + 1], "2026-08-01 00:00:00 UTC")

    def test_odczyt_nic_nie_zmienia(self) -> None:
        self.odczyt()
        for argv in self.wywolania:
            self.assertEqual(argv[0], "journalctl")
            for niedozwolone in ("--vacuum-size", "--vacuum-time", "--rotate", "--flush"):
                self.assertNotIn(niedozwolone, argv)


class TestSsh(PodstawaHistorii):
    def test_udane_logowania(self) -> None:
        udane = [z for z in self.zdarzenia("ssh") if z["wynik"] == "ok"]
        self.assertEqual([(z["konto"], z["adres"], z["metoda"]) for z in udane], [
            ("admin", "203.0.113.10", "klucz SSH"), ("legacy", "203.0.113.10", "hasło"), ("deploy", "10.77.0.2", "klucz SSH"), ("deploy", "203.0.113.77", "klucz SSH"),
            ("admin", "203.0.113.10", "klucz SSH"), ("admin", "203.0.113.99", "klucz SSH"), ("admin", "203.0.113.10", "klucz SSH"),
        ])
        self.assertTrue(udane[0]["klucz"].startswith("ED25519 SHA256:"))
        self.assertIsNone(udane[1].get("klucz"))

    def test_jedna_nieudana_proba_to_jedno_zdarzenie(self) -> None:
        nieudane = [z for z in self.zdarzenia("ssh") if z["wynik"] == "failed"]
        przyklady = {(z["konto"], z["adres"], z["powod"]) for z in nieudane}
        # „Invalid user” + „Failed password for invalid user” + zamknięcie to jedna próba z powodem „nieznane konto”.
        self.assertEqual(sum(1 for z in nieudane if z["konto"] == "oracle"), 1)
        self.assertIn(("oracle", "198.51.100.7", "nieznane konto"), przyklady)
        # Samo „Invalid user” z zamknięciem (logowanie tylko kluczem) też jedna próba.
        self.assertEqual(sum(1 for z in nieudane if z["konto"] == "admin" and z["adres"] == "198.51.100.7"), 1)
        # Trzy błędne hasła istniejącego konta to trzy zdarzenia, a „maximum authentication attempts” ich nie dubluje.
        trzy = [z for z in nieudane if z["adres"] == "198.51.100.8"]
        self.assertEqual((len(trzy), {z["powod"] for z in trzy}, {z["metoda"] for z in trzy}), (3, {"błędne hasło"}, {"hasło"}))
        self.assertIn(("root", "192.0.2.50", lh.POWOD_ZAMKNIECIE), przyklady)
        # Konto spoza AllowUsers i zamknięcie połączenia tego konta to jedna próba.
        self.assertEqual([(z["konto"], z["powod"]) for z in nieudane if z["adres"] == "192.0.2.60"], [("backup", "konto niedozwolone")])
        self.assertEqual(len(nieudane), 10)

    def test_wiersze_bez_logowania_nie_daja_zdarzen(self) -> None:
        adresy = {z["adres"] for z in self.zdarzenia("ssh")}
        self.assertNotIn("203.0.113.200", adresy)

    def test_konto_z_niedrukowalnym_znakiem_i_adres_ipv6(self) -> None:
        z = next(z for z in self.zdarzenia("ssh") if z["adres"] == "2001:db8::5")
        self.assertEqual((z["konto"], z["konto_pelne"], z["powod"]), ("(nieprawidłowa nazwa, 5 znaków)", "ro?ot", "nieznane konto"))

    def test_polaczenia_o_tym_samym_porcie_po_dlugiej_przerwie_sa_osobne(self) -> None:
        godz = TERAZ_UNIX
        wiersze = [(godz - 3 * G, "Invalid user a from 198.51.100.1 port 5"), (godz - 2 * G, "Invalid user a from 198.51.100.1 port 5")]
        self.assertEqual(len(lh.zdarzenia_ssh(wiersze)), 2)
        self.assertEqual(len(lh.zdarzenia_ssh([(godz - 10, "Invalid user a from 198.51.100.1 port 5"), (godz - 9, "Connection closed by invalid user a 198.51.100.1 port 5 [preauth]")])), 1)

    def test_odrzucony_klucz_istniejacego_konta(self) -> None:
        z = lh.zdarzenia_ssh([(1.0, "Failed publickey for root from 198.51.100.1 port 22 ssh2: RSA SHA256:abc")])[0]
        self.assertEqual((z["konto"], z["metoda"], z["powod"], z["wynik"]), ("root", "klucz SSH", "klucz odrzucony", "failed"))


class TestSudoISu(PodstawaHistorii):
    def test_sudo_udane_i_nieudane(self) -> None:
        zdarzenia = self.zdarzenia("sudo")
        udane = [(z["konto"], z["cel"], z["program"], z.get("terminal")) for z in zdarzenia if z["wynik"] == "ok"]
        self.assertEqual(udane, [("admin", "root", "apt", "pts/0"), ("deploy", "root", "mysql", "pts/1"), ("danaco-diagnostic-service", "admin", "ssh", None), ("admin", "postgres", "psql", "pts/0")])
        nieudane = [(z["konto"], z["powod"], z["program"]) for z in zdarzenia if z["wynik"] == "failed"]
        self.assertEqual(sorted(nieudane), [("admin", "błędne hasło (3 prób)", "ls"), ("guest", "konto bez uprawnień sudo", "cat"), ("web", "wymagane hasło", "true")])

    def test_argumenty_polecenia_sudo_nie_wychodza_poza_zaplecze(self) -> None:
        wynik = self.odczyt({"usluga": "sudo", "na_stronie": 100})
        tekst = json.dumps(wynik, ensure_ascii=False)
        for sekret in ("SEKRET-HASLO-123", "select 1", "BatchMode", "/etc/shadow"):
            self.assertNotIn(sekret, tekst)
        self.assertEqual(wynik["lista"]["razem"], 7)

    def test_sudo_bez_polecenia_i_bez_awarii_nie_daje_zdarzenia(self) -> None:
        self.assertEqual(lh.zdarzenia_sudo([(1.0, "pam_unix(sudo:session): session opened for user root(uid=0) by admin(uid=1000)"), (2.0, "admin : TTY=pts/0 ; PWD=/ ; USER=root")]), [])

    def test_su(self) -> None:
        zdarzenia = self.zdarzenia("su")
        self.assertEqual([(z["konto"], z["cel"], z["wynik"], z["powod"]) for z in zdarzenia], [("admin", "root", "ok", None), ("guest", "root", "failed", "błędne hasło")])


class TestKonsoli(PodstawaHistorii):
    def test_dziennik_i_pliki_wtmp_btmp_to_jedno_logowanie(self) -> None:
        self.zapisz_utmp(
            "wtmp", wpis_utmp(7, "tty1", "pi", 2 * G - 1), wpis_utmp(7, "pts/0", "admin", G, host="203.0.113.10"), wpis_utmp(7, "tty2", "kiosk", 9 * G), wpis_utmp(8, "tty1", "", G),
            wpis_utmp(1, "~", "reboot", 20 * D),
        )
        self.zapisz_utmp("btmp", wpis_utmp(6, "tty1", "pi", 7 * G + 2), wpis_utmp(6, "tty2", "kiosk", 8 * G), wpis_utmp(6, "ssh:notty", "root", G, host="198.51.100.7"))
        zdarzenia = self.zdarzenia("konsola")
        # Wiersze dziennika wygrywają z wpisami plików, ale terminal z pliku uzupełnia wiersz „session opened” (nie niesie terminala).
        self.assertEqual([(z["konto"], z["wynik"], z["terminal"]) for z in zdarzenia], [("pi", "ok", "tty1"), ("pi", "failed", "tty1"), ("kiosk", "failed", "tty2"), ("kiosk", "ok", "tty2")])
        self.assertNotIn("admin", {z["konto"] for z in zdarzenia})
        self.assertEqual(sorted(z["zrodlo_wpisu"] for z in zdarzenia if "zrodlo_wpisu" in z), ["btmp", "wtmp"])

    def test_bez_plikow_zostaje_dziennik(self) -> None:
        self.assertEqual([(z["konto"], z["wynik"]) for z in self.zdarzenia("konsola")], [("pi", "ok"), ("pi", "failed")])

    def test_uszkodzony_plik_nie_przerywa_odczytu(self) -> None:
        self.zapisz_utmp("wtmp", b"\x01\x02\x03")
        self.assertEqual(len(self.zdarzenia("konsola")), 2)

    def test_rekord_utmp_ma_384_bajty(self) -> None:
        self.assertEqual(lh.RAMKA_UTMP.size, 384)

    def test_adres_z_pola_ipv4_rekordu(self) -> None:
        self.zapisz_utmp("btmp", wpis_utmp(6, "tty3", "ktos", 5 * G, adres=bytes([198, 51, 100, 7]) + b"\0" * 12))
        z = next(z for z in self.zdarzenia("konsola") if z["konto"] == "ktos")
        self.assertEqual(z["adres"], "198.51.100.7")


class TestDiagnostic(PodstawaHistorii):
    def test_logowania_i_zdarzenia_profilu(self) -> None:
        zdarzenia = self.zdarzenia("diagnostic")
        opisy = [(z["rodzaj"], z["metoda"], z["wynik"], z["powod"], z["adres"]) for z in zdarzenia]
        self.assertIn(("logowanie", "klucz dostępu", "ok", None, "203.0.113.10"), opisy)
        self.assertIn(("logowanie", "hasło", "info", "hasło poprawne, czeka na drugi krok", "203.0.113.10"), opisy)
        self.assertIn(("logowanie", "kod z e-maila", "ok", None, "203.0.113.55"), opisy)
        self.assertIn(("logowanie", "hasło", "failed", "błędne hasło", "198.51.100.7"), opisy)
        self.assertIn(("logowanie", "hasło", "failed", "logowanie hasłem zablokowane", "10.77.0.2"), opisy)
        self.assertIn(("profil", "zmiana hasła", "ok", None, "203.0.113.10"), opisy)
        self.assertIn(("profil", "reset hasła", "info", "Prośba o zmianę zapomnianego hasła", "203.0.113.10"), opisy)
        self.assertIn(("profil", "wylogowanie", "ok", None, "203.0.113.10"), opisy)
        self.assertTrue(all(z["konto"] == "właściciel" for z in zdarzenia))
        # Wiersz o naprawie (akcja=…) nie jest zdarzeniem logowania.
        self.assertEqual(len(zdarzenia), 8)

    def test_komunikat_z_sekretem_jest_maskowany(self) -> None:
        wiersz = (TERAZ_UNIX, 'zdarzenie=logowanie zrodlo=198.51.100.1 wynik=odmowa:inny komunikat="Błąd: password=Tajne123 token=abcd1234efgh"')
        z = lh.zdarzenia_diagnostic([wiersz])[0]
        self.assertNotIn("Tajne123", json.dumps(z, ensure_ascii=False))
        self.assertNotIn("abcd1234efgh", json.dumps(z, ensure_ascii=False))

    def test_wiersz_bez_zdarzenia_logowania_jest_pomijany(self) -> None:
        self.assertEqual(lh.zdarzenia_diagnostic([(1.0, "zdarzenie=zadanie zrodlo=1.2.3.4 wynik=ok"), (2.0, "start")]), [])


class TestPodsumowania(PodstawaHistorii):
    def test_liczniki_24h_i_7d(self) -> None:
        p = self.odczyt()["podsumowanie"]
        # SSH 5/8 (24 h) i 7/9 (7 dni), Diagnostic 2/1 i 2/2 (wiersz „hasło poprawne” i zdarzenia profilu się nie liczą), konsola z dziennika 1/1.
        self.assertEqual(p["logowania"], {"24h": {"ok": 8, "failed": 10}, "7d": {"ok": 10, "failed": 12}})
        self.assertEqual(p["uprawnienia"], {"24h": {"ok": 4, "failed": 4}, "7d": {"ok": 5, "failed": 4}})
        uslugi = {u["usluga"]: u for u in p["uslugi"]}
        self.assertEqual((uslugi["ssh"]["ok_24h"], uslugi["ssh"]["failed_24h"], uslugi["ssh"]["ok_7d"], uslugi["ssh"]["failed_7d"]), (5, 8, 7, 9))
        self.assertEqual((uslugi["diagnostic"]["ok_24h"], uslugi["diagnostic"]["failed_24h"], uslugi["diagnostic"]["failed_7d"]), (2, 1, 2))
        self.assertEqual((uslugi["sudo"]["grupa"], uslugi["ssh"]["grupa"]), ("uprawnienia", "dostep"))

    def test_najczestsze_zrodla_nieudanych_prob(self) -> None:
        zrodla = self.odczyt()["podsumowanie"]["zrodla_nieudanych"]
        # Najpierw najwięcej prób w 7 dniach, przy remisie więcej w dobie, potem najświeższa; adres z samego 12 dni temu i adresy własne nie wchodzą.
        self.assertEqual([(z["adres"], z["nieudane_24h"], z["nieudane_7d"]) for z in zrodla], [
            ("198.51.100.7", 3, 3), ("198.51.100.8", 3, 3), ("192.0.2.50", 1, 1), ("192.0.2.60", 1, 1), ("2001:db8::5", 1, 1), ("198.51.100.9", 0, 1)])
        self.assertEqual(set(zrodla[0]["konta"]), {"oracle", "admin", "właściciel"})
        self.assertEqual(zrodla[1]["konta"], ["admin"])
        self.assertEqual((zrodla[0]["udane_7d"], zrodla[0]["ostatnia"]), (0, "2026-10-21T11:29:59Z"))
        self.assertNotIn("10.77.0.2", [z["adres"] for z in zrodla])

    def test_nowe_adresy_najpierw_z_udanym_logowaniem(self) -> None:
        p = self.odczyt()["podsumowanie"]
        self.assertEqual([n["adres"] for n in p["nowe_adresy"]], ["203.0.113.55", "203.0.113.77", "198.51.100.8", "192.0.2.50", "192.0.2.60", "2001:db8::5"])
        self.assertEqual(p["nowe_adresy_razem"], 6)
        self.assertEqual(p["nowe_adresy"][1]["ok"], 1)
        self.assertEqual(p["nowe_adresy"][2]["failed"], 3)
        self.assertEqual(p["porownanie_adresow"]["dni"], 30)
        # Znane wcześniej (12 dni, 5 dni, 3 dni) i własne adresy nie są nowe.
        adresy = {n["adres"] for n in p["nowe_adresy"]}
        for znany in ("198.51.100.7", "198.51.100.9", "203.0.113.10", "203.0.113.99", "10.77.0.2"):
            self.assertNotIn(znany, adresy)

    def test_adres_wlasciciela_nie_jest_nowy_ani_zrodlem_atakow(self) -> None:
        ustawienia = ustawienia_probne(self.katalog)
        official_addresses.dopisz(ustawienia.katalog_odwiedzin, "203.0.113.77", TERAZ_UNIX - 3 * G)
        official_addresses.dopisz(ustawienia.katalog_odwiedzin, "198.51.100.8", TERAZ_UNIX - 3 * G)
        wynik = self.odczyt({"usluga": ""})
        p = wynik["podsumowanie"]
        self.assertNotIn("203.0.113.77", [n["adres"] for n in p["nowe_adresy"]])
        self.assertNotIn("198.51.100.8", [z["adres"] for z in p["zrodla_nieudanych"]])
        wiersz = next(w for w in self.odczyt({"adres": "203.0.113.77"})["lista"]["wiersze"])
        self.assertEqual((wiersz["adres_typ"], wiersz["adres_wlasny"]), ("wlasciciel", True))

    def test_adresy_wewnetrzne_z_ustawien(self) -> None:
        wynik = self.odczyt({"usluga": "ssh", "adres": "10.77."})
        wiersz = wynik["lista"]["wiersze"][0]
        self.assertEqual((wiersz["adres"], wiersz["adres_typ"], wiersz["adres_wlasny"]), ("10.77.0.2", "wewnetrzny", True))
        # Adres z dokumentacyjnego zakresu staje się własny, gdy ustawienia go wymieniają.
        wynik = self.odczyt({"usluga": "ssh", "adres": "198.51.100.7"}, odwiedziny={"adresy_wewnetrzne": ["198.51.100.0/24"]})
        self.assertTrue(all(w["adres_wlasny"] and w["adres_typ"] == "wewnetrzny" for w in wynik["lista"]["wiersze"]))
        zrodla = self.odczyt(None, odwiedziny={"adresy_wewnetrzne": ["198.51.100.0/24"]})["podsumowanie"]["zrodla_nieudanych"]
        self.assertFalse([z for z in zrodla if z["adres"].startswith("198.51.100.")])


class TestLokalizacji(PodstawaHistorii):
    def zapisz_geo(self) -> None:
        katalog = ustawienia_probne(self.katalog).katalog_odwiedzin / "geo"
        katalog.mkdir(parents=True)
        (katalog / "dbip-city-lite.mmdb").write_bytes(mmdb_sample.zbuduj({
            "198.51.100.0/24": {"city": {"names": {"en": "Warsaw"}}, "country": {"iso_code": "PL"}}, "203.0.113.0/24": {"city": {"names": {"en": "Frankfurt am Main"}}, "country": {"iso_code": "DE"}},
        }, typ="DBIP-City-Lite"))
        (katalog / "dbip-asn-lite.mmdb").write_bytes(mmdb_sample.zbuduj({
            "198.51.100.0/24": {"autonomous_system_number": 64500, "autonomous_system_organization": "Scanner Net"},
        }, typ="DBIP-ASN-Lite"))

    def test_lokalizacja_z_baz_odwiedzin(self) -> None:
        self.zapisz_geo()
        wynik = self.odczyt()
        zrodlo = next(z for z in wynik["podsumowanie"]["zrodla_nieudanych"] if z["adres"] == "198.51.100.7")
        self.assertEqual((zrodlo["kraj"], zrodlo["kraj_nazwa"], zrodlo["miasto"], zrodlo["firma"], zrodlo["asn"]), ("PL", "Polska", "Warszawa", "Scanner Net", 64500))
        wiersz = next(w for w in wynik["lista"]["wiersze"] if w["adres"] == "203.0.113.77")
        self.assertEqual((wiersz["kraj"], wiersz["kraj_nazwa"]), ("DE", "Niemcy"))
        self.assertTrue(wynik["lokalizacja"]["dostepna"])
        self.assertEqual(wynik["lokalizacja"]["podpis"], "IP geolocation by DB-IP")
        self.assertEqual(wynik["ostrzezenia"], [])

    def test_adres_wlasny_nie_ma_lokalizacji(self) -> None:
        self.zapisz_geo()
        wiersz = next(w for w in self.odczyt({"adres": "10.77.0.2"})["lista"]["wiersze"])
        self.assertEqual((wiersz["kraj"], wiersz["firma"]), ("", ""))

    def test_bez_baz_odczyt_dziala_i_ostrzega(self) -> None:
        wynik = self.odczyt()
        self.assertFalse(wynik["lokalizacja"]["dostepna"])
        self.assertTrue(any("baz lokalizacji" in o for o in wynik["ostrzezenia"]))
        self.assertTrue(all(w["kraj"] == "" for w in wynik["lista"]["wiersze"]))

    def test_wylaczona_lokalizacja_nie_ostrzega(self) -> None:
        wynik = self.odczyt(None, odwiedziny={"geolokalizacja": False})
        self.assertFalse(wynik["lokalizacja"]["dostepna"])
        self.assertFalse(any("baz lokalizacji" in o for o in wynik["ostrzezenia"]))


class TestListy(PodstawaHistorii):
    def test_domyslnie_logowania_dostepu_z_7_dni_od_najnowszych(self) -> None:
        wynik = self.odczyt()
        wiersze = wynik["lista"]["wiersze"]
        self.assertEqual({w["usluga"] for w in wiersze}, {"ssh", "diagnostic", "konsola"})
        self.assertEqual([w["czas"] for w in wiersze], sorted((w["czas"] for w in wiersze), reverse=True))
        # 7 dni: SSH 7 udanych + 9 nieudanych, Diagnostic 9 zdarzeń minus profil poza 7 dniami nie ma, konsola 2.
        self.assertTrue(all(w["czas"] >= "2026-10-14T12:00:00Z" for w in wiersze))
        self.assertEqual(wynik["lista"]["razem"], len(wiersze))
        self.assertEqual(wynik["zakres"], {"od": "2026-10-14T12:00:00Z", "do": "2026-10-21T12:00:00Z", "okres": "7d"})

    def test_filtr_uslugi_wyniku_okresu(self) -> None:
        self.assertEqual({w["usluga"] for w in self.odczyt({"usluga": "ssh"})["lista"]["wiersze"]}, {"ssh"})
        self.assertEqual({w["usluga"] for w in self.odczyt({"usluga": ""})["lista"]["wiersze"]}, {"ssh", "diagnostic", "konsola", "sudo", "su"})
        nieudane = self.odczyt({"usluga": "ssh", "wynik": "failed"})["lista"]
        self.assertEqual((nieudane["razem"], {w["wynik"] for w in nieudane["wiersze"]}), (9, {"failed"}))
        self.assertEqual(self.odczyt({"usluga": "ssh", "okres": "24h"})["lista"]["razem"], 13)
        self.assertEqual(self.odczyt({"usluga": "ssh", "okres": "1h"})["lista"]["razem"], 2)
        wlasny = self.odczyt({"usluga": "ssh", "okres": "dowolny", "od": "2026-10-21T07:00:00Z", "do": "2026-10-21T09:00:00Z"})["lista"]
        self.assertEqual({w["konto"] for w in wlasny["wiersze"]}, {"admin", "root"})

    def test_filtr_konta_i_adresu(self) -> None:
        self.assertEqual({w["konto"] for w in self.odczyt({"usluga": "ssh", "konto": "ADM"})["lista"]["wiersze"]}, {"admin"})
        self.assertEqual({w["adres"] for w in self.odczyt({"usluga": "ssh", "adres": "198.51.100.8"})["lista"]["wiersze"]}, {"198.51.100.8"})
        siec = self.odczyt({"usluga": "ssh", "adres": "198.51.100.0/24"})["lista"]
        self.assertEqual({w["adres"] for w in siec["wiersze"]}, {"198.51.100.7", "198.51.100.8", "198.51.100.9"})
        self.assertEqual(self.odczyt({"usluga": "ssh", "adres": "2001:db8::/32"})["lista"]["razem"], 1)
        self.assertEqual(self.odczyt({"usluga": "ssh", "adres": "198.51.100.77"})["lista"]["razem"], 0)

    def test_sortowanie(self) -> None:
        po_koncie = [w["konto"] for w in self.odczyt({"usluga": "ssh", "sortuj": "konto", "kierunek": "rosnaco"})["lista"]["wiersze"]]
        self.assertEqual(po_koncie, sorted(po_koncie, key=str.lower))
        po_adresie = [w["adres"] for w in self.odczyt({"usluga": "ssh", "sortuj": "adres", "kierunek": "rosnaco"})["lista"]["wiersze"]]
        self.assertEqual(po_adresie[0], "10.77.0.2")
        self.assertEqual(po_adresie[-1], "2001:db8::5")
        rosnaco = [w["czas"] for w in self.odczyt({"usluga": "ssh", "kierunek": "rosnaco"})["lista"]["wiersze"]]
        self.assertEqual(rosnaco, sorted(rosnaco))
        bez_adresu = self.odczyt({"usluga": "", "sortuj": "adres", "kierunek": "malejaco"})["lista"]["wiersze"]
        self.assertIsNone(bez_adresu[-1]["adres"])
        wyniki = [w["wynik"] for w in self.odczyt({"usluga": "ssh", "sortuj": "wynik", "kierunek": "rosnaco"})["lista"]["wiersze"]]
        self.assertEqual(wyniki, sorted(wyniki))

    def test_strony(self) -> None:
        pierwsza = self.odczyt({"usluga": "ssh", "na_stronie": 25})["lista"]
        self.assertEqual((pierwsza["razem"], pierwsza["stron"], len(pierwsza["wiersze"]), pierwsza["strona"]), (16, 1, 16, 1))
        maly = self.odczyt({"usluga": "", "na_stronie": 25, "okres": "30d"})["lista"]
        self.assertEqual((len(maly["wiersze"]), maly["stron"]), (25, 2))
        druga = self.odczyt({"usluga": "", "na_stronie": 25, "okres": "30d", "strona": 2})["lista"]
        self.assertEqual(len(druga["wiersze"]), druga["razem"] - 25)
        # Strona poza zakresem wraca do ostatniej.
        self.assertEqual(self.odczyt({"usluga": "", "na_stronie": 25, "okres": "30d", "strona": 99})["lista"]["strona"], 2)
        puste = self.odczyt({"konto": "nie-ma-takiego"})["lista"]
        self.assertEqual((puste["razem"], puste["stron"], puste["wiersze"]), (0, 1, []))

    def test_wiersz_ma_pola_ze_specyfikacji(self) -> None:
        wiersz = self.odczyt({"usluga": "ssh", "wynik": "ok"})["lista"]["wiersze"][0]
        for pole in ("czas", "serwer", "usluga", "konto", "metoda", "adres", "wynik", "powod", "id"):
            self.assertIn(pole, wiersz)
        self.assertEqual((wiersz["serwer"], wiersz["czas"], wiersz["wynik"]), ("danaco-nexus", "2026-10-21T11:00:00Z", "ok"))
        self.assertRegex(wiersz["id"], r"^[0-9a-f]{12}$")

    def test_identyfikatory_wierszy_sa_unikalne(self) -> None:
        wiersze = self.odczyt({"usluga": "", "okres": "30d", "na_stronie": 100})["lista"]["wiersze"]
        self.assertEqual(len({w["id"] for w in wiersze}), len(wiersze))


class TestPamieciIAwarii(PodstawaHistorii):
    def test_kolejne_zapytania_nie_czytaja_dziennika_od_nowa(self) -> None:
        self.odczyt()
        ile = len(self.wywolania)
        self.odczyt({"usluga": "sudo"})
        self.odczyt({"strona": 2, "okres": "24h"})
        self.assertEqual(len(self.wywolania), ile)
        lh.wyczysc_pamiec()
        self.odczyt()
        self.assertEqual(len(self.wywolania), 2 * ile)

    def test_awaria_jednego_zrodla_nie_psuje_pozostalych(self) -> None:
        self.awarie["sudo"] = BladPolecenia("Polecenie journalctl nie jest zainstalowane na tym serwerze.")
        wynik = self.odczyt({"usluga": ""})
        zrodla = {z["usluga"]: z for z in wynik["zrodla"]}
        self.assertFalse(zrodla["sudo"]["dostepne"])
        self.assertIn("journalctl", zrodla["sudo"]["powod"])
        self.assertTrue(zrodla["ssh"]["dostepne"])
        self.assertEqual(zrodla["ssh"]["wpisow"] > 0, True)
        self.assertNotIn("sudo", {w["usluga"] for w in wynik["lista"]["wiersze"]})

    def test_kod_bledu_journalctl_to_niedostepne_zrodlo(self) -> None:
        with mock.patch.object(self, "wykonawca", side_effect=lambda argv, czas_s: (2, "Failed to parse")):
            kontekst = self.kontekst(wykonawca=self.wykonawca, teraz=TERAZ, korzen=self.korzen)
            wynik = lh.odczytaj(kontekst, None)
        self.assertTrue(all(not z["dostepne"] for z in wynik["zrodla"]))
        self.assertEqual(wynik["lista"]["razem"], 0)

    def test_pusty_wynik_to_kod_1_bez_bledu(self) -> None:
        with mock.patch.object(self, "wykonawca", side_effect=lambda argv, czas_s: (1, "")):
            kontekst = self.kontekst(wykonawca=self.wykonawca, teraz=TERAZ, korzen=self.korzen)
            wynik = lh.odczytaj(kontekst, None)
        self.assertTrue(all(z["dostepne"] and z["wpisow"] == 0 for z in wynik["zrodla"]))

    def test_obciete_zrodlo_jest_zgloszone(self) -> None:
        with mock.patch.object(lh, "MAKS_WPISOW_SSH", 3):
            wynik = self.odczyt()
        self.assertTrue(next(z for z in wynik["zrodla"] if z["usluga"] == "ssh")["obciete"])
        self.assertTrue(any("skrócony" in o and "SSH" in o for o in wynik["ostrzezenia"]))


class TestNazwKontZNieudanychProb(PodstawaHistorii):
    """Nazwę konta w nieudanej próbie podaje atakujący: maskowanie sekretów i opis zamiast nazwy, która nie wygląda na konto Linuksa."""

    @staticmethod
    def nieudane(*konta: str, usluga: str = "ssh", wynik: str = "failed") -> list[dict[str, Any]]:
        zdarzenia = [{"czas": 1.0, "usluga": usluga, "konto": konto, "metoda": "—", "adres": "198.51.100.1", "wynik": wynik, "powod": None, "rodzaj": "logowanie"} for konto in konta]
        lh.ukryj_nazwy_kont(zdarzenia)
        return zdarzenia

    def test_poprawne_nazwy_kont_zostaja(self) -> None:
        for z in self.nieudane("root", "admin", "oracle", "_apt", "deploy-2", "user.name", "samba$", "a" * 32):
            with self.subTest(konto=z["konto"]):
                self.assertNotIn("konto_pelne", z)
                self.assertFalse(z["konto"].startswith("("))

    def test_nazwa_niepodobna_do_konta_jest_opisem_z_dlugoscia(self) -> None:
        surowe = ("Admin", "A", "1abc", "a" * 33, "ro?ot", "ktoś", "user name", "x" * 64)
        wyniki = {nazwa: z["konto"] for nazwa, z in zip(surowe, self.nieudane(*surowe), strict=True)}
        self.assertEqual(wyniki["Admin"], "(nieprawidłowa nazwa, 5 znaków)")
        self.assertEqual(wyniki["A"], "(nieprawidłowa nazwa, 1 znak)")
        self.assertEqual(wyniki["1abc"], "(nieprawidłowa nazwa, 4 znaki)")
        self.assertEqual(wyniki["a" * 33], "(nieprawidłowa nazwa, 33 znaki)")
        self.assertEqual(wyniki["x" * 64], "(nieprawidłowa nazwa, 64 znaki)")
        self.assertEqual(wyniki["ktoś"], "(nieprawidłowa nazwa, 4 znaki)")
        self.assertEqual(wyniki["user name"], "(nieprawidłowa nazwa, 9 znaków)")

    def test_sekret_wpisany_jako_nazwa_jest_zamaskowany_w_obu_polach(self) -> None:
        z = self.nieudane("password=Tajne12345", "token=abcd1234efgh5678")
        for wpis in z:
            with self.subTest(konto=wpis["konto"]):
                self.assertTrue(wpis["konto"].startswith("(nieprawidłowa nazwa, "))
                self.assertNotIn("Tajne12345", json.dumps(wpis, ensure_ascii=False))
                self.assertNotIn("abcd1234efgh5678", json.dumps(wpis, ensure_ascii=False))

    def test_dotyczy_tylko_nieudanych_prob_z_zewnatrz(self) -> None:
        for z in (*self.nieudane("Admin", wynik="ok"), *self.nieudane("Admin", wynik="info"), *self.nieudane("Admin", usluga="sudo"), *self.nieudane("Admin", usluga="diagnostic")):
            self.assertEqual(z["konto"], "Admin")
        self.assertEqual(self.nieudane("Admin", usluga="konsola")[0]["konto"], "(nieprawidłowa nazwa, 5 znaków)")
        self.assertEqual(self.nieudane("—")[0]["konto"], "—")

    def test_odpowiedz_nie_zawiera_nazwy_poza_polem_szczegolow(self) -> None:
        wiersze = self.odczyt({"usluga": "ssh", "okres": "30d", "na_stronie": 100})["lista"]["wiersze"]
        z_opisem = [w for w in wiersze if "konto_pelne" in w]
        self.assertEqual([(w["konto"], w["konto_pelne"]) for w in z_opisem], [("(nieprawidłowa nazwa, 5 znaków)", "ro?ot")])
        self.assertTrue(all("konto_pelne" not in w for w in wiersze if w not in z_opisem))
        adres_v6 = next(z for z in self.odczyt()["podsumowanie"]["zrodla_nieudanych"] if z["adres"] == "2001:db8::5")
        self.assertEqual(adres_v6["konta"], ["(nieprawidłowa nazwa, 5 znaków)"])

    def test_filtr_konta_dziala_na_wyswietlanej_nazwie_a_nie_na_surowej(self) -> None:
        self.assertEqual(self.odczyt({"usluga": "ssh", "konto": "nieprawidłowa"})["lista"]["razem"], 1)
        self.assertEqual(self.odczyt({"usluga": "ssh", "konto": "ro?ot"})["lista"]["razem"], 0)


class TestBlokadAdresow(PodstawaHistorii):
    """Źródła nieudanych prób i nowe adresy niosą oznaczenie blokady z Fail2ban i zapory (odczyt `fail2ban-client` i `ufw status numbered`)."""

    def zrodla(self, **parametry: Any) -> dict[str, dict[str, Any]]:
        return {z["adres"]: z for z in self.odczyt(parametry or None)["podsumowanie"]["zrodla_nieudanych"]}

    def test_oznaczenie_fail2ban_i_zapory(self) -> None:
        zrodla = self.zrodla()
        self.assertEqual(zrodla["198.51.100.7"]["zablokowany"], {"fail2ban": ["sshd"], "zapora": False})
        self.assertEqual(zrodla["198.51.100.8"]["zablokowany"], {"fail2ban": [], "zapora": True})
        self.assertEqual(zrodla["192.0.2.50"]["zablokowany"], {"fail2ban": ["sshd"], "zapora": False})
        for wolny in ("192.0.2.60", "2001:db8::5", "198.51.100.9"):
            self.assertIsNone(zrodla[wolny]["zablokowany"], wolny)

    def test_nowe_adresy_tez_sa_oznaczone(self) -> None:
        nowe = {n["adres"]: n for n in self.odczyt()["podsumowanie"]["nowe_adresy"]}
        self.assertEqual(nowe["198.51.100.8"]["zablokowany"], {"fail2ban": [], "zapora": True})
        self.assertEqual(nowe["192.0.2.50"]["zablokowany"], {"fail2ban": ["sshd"], "zapora": False})
        self.assertIsNone(nowe["203.0.113.77"]["zablokowany"])

    def test_opis_stanu_sprawdzenia(self) -> None:
        self.assertEqual(self.odczyt()["blokady"], {"sprawdzone": True, "fail2ban": {"dostepne": True, "powod": None}, "zapora": {"dostepne": True, "powod": None}})

    def test_regula_dla_sieci_blokuje_adresy_z_sieci_a_reguly_z_portem_i_przepuszczajace_nie(self) -> None:
        status = ("Status: active\n\n[ 1] 22/tcp                     DENY IN     198.51.100.9\n[ 2] Anywhere                   ALLOW IN    192.0.2.60\n"
                  "[ 3] Anywhere                   REJECT IN   192.0.2.0/24\n[ 4] Anywhere (v6)              DENY IN     2001:db8::/32\n")
        with mock.patch.object(pomoc, "UFW_STATUS", status):
            zrodla = self.zrodla()
        self.assertTrue(zrodla["192.0.2.60"]["zablokowany"]["zapora"])
        self.assertTrue(zrodla["2001:db8::5"]["zablokowany"]["zapora"])
        self.assertIsNone(zrodla["198.51.100.9"]["zablokowany"])
        self.assertIsNone(zrodla["198.51.100.8"]["zablokowany"])

    def test_wylaczona_zapora_nie_oznacza_adresow(self) -> None:
        with mock.patch.object(pomoc, "UFW_STATUS", "Status: inactive\n"):
            zrodla = self.zrodla()
        self.assertFalse(any(z["zablokowany"] and z["zablokowany"]["zapora"] for z in zrodla.values()))

    def test_brak_fail2ban_nie_psuje_oznaczenia_zapory(self) -> None:
        self.awarie["fail2ban-client"] = BladPolecenia("Polecenie fail2ban-client nie jest zainstalowane na tym serwerze.")
        wynik = self.odczyt()
        self.assertEqual(wynik["blokady"]["fail2ban"], {"dostepne": False, "powod": "Fail2ban nie jest zainstalowany na tym serwerze."})
        self.assertTrue(wynik["blokady"]["zapora"]["dostepne"])
        zrodla = {z["adres"]: z for z in wynik["podsumowanie"]["zrodla_nieudanych"]}
        self.assertIsNone(zrodla["198.51.100.7"]["zablokowany"])
        self.assertEqual(zrodla["198.51.100.8"]["zablokowany"], {"fail2ban": [], "zapora": True})

    def test_brak_odczytu_zapory_nie_psuje_oznaczenia_fail2ban(self) -> None:
        self.awarie["ufw"] = BladPolecenia("Polecenie ufw nie jest zainstalowane na tym serwerze.")
        wynik = self.odczyt()
        self.assertEqual(wynik["blokady"]["zapora"], {"dostepne": False, "powod": "Polecenie ufw nie jest zainstalowane na tym serwerze."})
        zrodla = {z["adres"]: z for z in wynik["podsumowanie"]["zrodla_nieudanych"]}
        self.assertEqual(zrodla["198.51.100.7"]["zablokowany"], {"fail2ban": ["sshd"], "zapora": False})
        self.assertIsNone(zrodla["198.51.100.8"]["zablokowany"])

    def test_odmowa_ufw_z_kodem_to_niedostepny_odczyt_z_powodem(self) -> None:
        with mock.patch.object(lh.poza_sandbox, "uruchom", return_value=(1, "ERROR: You need to be root to run this script\n")):
            wynik = self.odczyt()
        self.assertFalse(wynik["blokady"]["zapora"]["dostepne"])
        self.assertIn("You need to be root", wynik["blokady"]["zapora"]["powod"])

    def test_blokady_sa_w_pamieci_krotko_i_nie_sa_sprawdzane_bez_adresow(self) -> None:
        self.odczyt()
        ile = len(self.inne_wywolania)
        self.assertEqual(ile, 3)
        self.odczyt({"usluga": "sudo"})
        self.assertEqual(len(self.inne_wywolania), ile)
        lh.wyczysc_pamiec()
        self.odczyt()
        self.assertEqual(len(self.inne_wywolania), 2 * ile)
        lh.wyczysc_pamiec()
        with mock.patch.object(self, "wykonawca", side_effect=lambda argv, czas_s: (1, "")):
            pusty = self.odczyt()
        self.assertEqual(pusty["blokady"], {"sprawdzone": False})

    def test_odczyt_blokad_niczego_nie_zmienia(self) -> None:
        self.odczyt()
        for argv in self.inne_wywolania:
            wewnetrzne = rozpakuj_polecenie(argv)
            self.assertIn(wewnetrzne, (["fail2ban-client", "status"], ["fail2ban-client", "status", "sshd"], ["ufw", "status", "numbered"]))


class TestPakietuWidoku(PodstawaHistorii):
    """Widok jest w pakiecie na żądanie `login-history`, a w stronie głównej zostaje tylko wpis trasy."""

    INDEX = Path(__file__).resolve().parents[1] / "template" / "index.html"

    @classmethod
    def setUpClass(cls) -> None:
        from danaco_diagnostic import interface_assembly
        cls.strona = interface_assembly.zloz_szablon(cls.INDEX)
        cls.pakiet = interface_assembly.zloz_pakiet(cls.INDEX, "login-history")
        cls.arkusz = interface_assembly.arkusz_pakietu(cls.INDEX, "login-history")

    def test_widok_i_model_sa_w_pakiecie_poza_strona_glowna(self) -> None:
        for fragment in ("function loginHistoryView(", "function loginHistoryFilters("):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, self.pakiet)
                self.assertNotIn(fragment, self.strona)
        self.assertIn('lazyPackage: "login-history", loader: "loginHistoryView"', self.strona)
        self.assertIn('case "logowania"', self.strona)
        self.assertTrue(self.pakiet.rstrip().endswith("return { loginHistoryView };\n};".rstrip()))

    def test_arkusz_idzie_z_pakietem(self) -> None:
        self.assertIn(".login-history-tresc", self.arkusz)
        self.assertNotIn(".login-history-tresc", self.strona)

    def test_blokada_adresu_tylko_przez_okno_akcji_zapory(self) -> None:
        """Komponent nie wywołuje blokady sam: przycisk otwiera okno akcji istniejącego modułu zapory, a zbiorczo działa wykonajNaprawe z jego akcją."""
        self.assertIn('kontekstZarzadzania("zablokuj-adres-w-zaporze"', self.pakiet)
        self.assertIn("otworzOknoAkcji(", self.pakiet)
        self.assertNotIn("/api/akcje/wykonaj", self.pakiet)
        self.assertNotIn("ufw", self.pakiet)

    def test_strona_glowna_miesci_sie_w_limicie_rozmiaru(self) -> None:
        self.assertLessEqual(len(self.strona.encode()), 1_750_000)

    def test_parametry_filtrow_sa_na_liscie_adresu(self) -> None:
        for nazwa in ("usluga:", "wynik:", "okres:", "sort:", "konto:", "adres:"):
            self.assertIn(nazwa, self.strona)


class TestRejestruOdczytow(PodstawaHistorii):
    def test_odczyt_jest_w_rejestrze_i_dziala_dla_obu_serwerow(self) -> None:
        self.assertIs(management_reads.ODCZYTY["logowania"], lh.odczytaj)
        kontekst = self.kontekst(wykonawca=self.wykonawca, teraz=TERAZ, korzen=self.korzen)
        wynik = management_reads.odczytaj(kontekst, "logowania", {"usluga": "ssh", "okres": "24h"})
        self.assertEqual(wynik["serwer"], "danaco-nexus")
        self.assertEqual(wynik["lista"]["razem"], 13)

    def test_zle_parametry_przez_rejestr_to_blad_zadania(self) -> None:
        kontekst = self.kontekst(wykonawca=self.wykonawca, teraz=TERAZ, korzen=self.korzen)
        with self.assertRaises(BladAkcji) as k:
            management_reads.odczytaj(kontekst, "logowania", {"okres": "rok"})
        self.assertEqual(k.exception.kod, "zle-zadanie")

    def test_odpowiedz_nie_zawiera_surowych_wierszy_dziennika(self) -> None:
        tekst = json.dumps(self.odczyt({"usluga": "", "okres": "30d", "na_stronie": 100}), ensure_ascii=False)
        for fragment in ("MESSAGE", "__REALTIME_TIMESTAMP", "pam_unix", "Received disconnect"):
            self.assertNotIn(fragment, tekst)
