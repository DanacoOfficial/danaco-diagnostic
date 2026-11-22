# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import json
import os
import shlex
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import backup_restore as br
from danaco_diagnostic import backup_restore_actions as akcja_kopii
from danaco_diagnostic import server as modul_serwera
from danaco_diagnostic.backup_restore import Env, Source
from danaco_diagnostic.explorer import BladPliku, ZasadyKosza
from danaco_diagnostic.trash_entries import Korzen
from danaco_diagnostic.backup_points import Miejsca
from danaco_diagnostic.authentication import BladAkcji

from .test_actions import PodstawaAkcji
from .test_server import PodstawaSerwera

DAY = 86400
T0 = 1_792_000_000


class PodstawaPrzywracania(PodstawaAkcji):
    """Akcja `przywroc-z-kopii` na katalogu testowym z kopią plikową; operacje pomocnika roota wykonują się w procesie testu (bez systemd-run)."""

    def setUp(self) -> None:
        super().setUp()
        self.kopie = self.katalog / "kopie"
        self.kopie.mkdir()
        self.zywy = self.katalog / "zywy"
        self.zywy.mkdir()
        self.kosz = self.katalog / "kosz-przywracania"
        self.kosz.mkdir()
        nakladka = self.katalog / "rm-kosz"
        nakladka.write_text(f'#!/bin/sh\n[ "$1" = -r ] && [ "$2" = -- ] && exec mv -- "$3" {shlex.quote(str(self.kosz))}/\nexit 9\n', encoding="utf-8")
        nakladka.chmod(0o755)
        self.zasady = ZasadyKosza(nakladka)
        for nazwa, tresc, przesuniecie in (("dane-Tue.dump", b"PGDMP\x00wtorek", DAY), ("config-Tue.php", b"<?php\n$b = 3;\n", DAY)):
            (self.kopie / nazwa).write_bytes(tresc)
            os.utime(self.kopie / nazwa, (T0 + przesuniecie, T0 + przesuniecie))
        self.zrodlo = Source("test-baza", "Baza testowa", str(self.kopie), "Zrzut do prób.", "pg_dump", "7 dni", None, counterparts=((r"config-.*\.php", str(self.zywy / "config.php")),))
        self.wywolania: list[tuple[str, dict[str, Any]]] = []
        zalozenie = mock.patch.object(akcja_kopii, "pomocnik", self.pomocnik)
        zalozenie.start()
        self.addCleanup(zalozenie.stop)

    def env(self) -> Env:
        return Env(settings=self.u, sources=(self.zrodlo,), veeam=None, places=Miejsca.z_ustawien(self.u), trash=self.zasady, trash_roots=[Korzen(str(self.kosz), str(self.katalog))],
                   restore_dir=self.katalog / "przywrocone", now=lambda: float(T0))

    def pomocnik(self, ustawienia, operacja: str, parametry: dict[str, Any], limit_s: float) -> dict[str, Any]:
        self.wywolania.append((operacja, parametry))
        try:
            return br._HANDLERS[operacja](self.env(), parametry)
        except BladPliku as blad:
            raise BladAkcji(blad.kod, blad.komunikat) from blad

    def punkt(self) -> str:
        return br.op_points(self.env(), {})["points"][0]["id"]

    def cel(self, sciezki=("/config-Tue.php",), tryb="obok", **reszta) -> dict[str, Any]:
        return {"point": self.punkt(), "paths": list(sciezki), "mode": tryb, **reszta}

    def wpisy_dziennika(self, akcja: str = akcja_kopii.PRZYWROC) -> list[dict[str, Any]]:
        return [w for w in (json.loads(l) for p in (self.katalog / "logi").glob("akcje-*.jsonl") for l in p.read_text(encoding="utf-8").splitlines()) if w.get("akcja") == akcja]


class TestWalidacjiCelu(PodstawaPrzywracania):
    def test_poprawny_cel_jest_normalizowany(self) -> None:
        cel = akcja_kopii.waliduj_cel(akcja_kopii.PRZYWROC, {"point": "test-baza:2026-10-15T00:00:00Z", "paths": ["/a", "/b", "/a"], "mode": "obok", "directory": "/tmp/x"})
        self.assertEqual(cel, {"point": "test-baza:2026-10-15T00:00:00Z", "paths": ["/a", "/b"], "mode": "obok", "directory": "/tmp/x"})

    def test_niepoprawne_cele_sa_odrzucane(self) -> None:
        punkt = "test-baza:2026-10-15T00:00:00Z"
        przypadki = [None, {}, [], {"point": punkt}, {"point": punkt, "paths": [], "mode": "obok"}, {"point": punkt, "paths": "/a", "mode": "obok"},
                     {"point": punkt, "paths": ["a"], "mode": "obok"}, {"point": punkt, "paths": [5], "mode": "obok"}, {"point": punkt, "paths": ["/a"], "mode": "x"},
                     {"point": 5, "paths": ["/a"], "mode": "obok"}, {"point": punkt, "paths": ["/a"], "mode": "obok", "obce": 1},
                     {"point": punkt, "paths": ["/a"], "mode": "obok", "directory": "wzgledny"}, {"point": punkt, "paths": ["/a"], "mode": "obok", "targets": {"/a": "x"}},
                     {"point": punkt, "paths": [f"/p{i}" for i in range(br.MAX_ITEMS + 1)], "mode": "obok"}]
        for cel in przypadki:
            with self.subTest(cel=cel), self.assertRaises(BladAkcji) as kontekst:
                akcja_kopii.waliduj_cel(akcja_kopii.PRZYWROC, cel)
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")

    def test_akcja_jest_zarejestrowana_i_ma_walidator(self) -> None:
        from danaco_diagnostic import actions
        self.assertIn(akcja_kopii.PRZYWROC, actions.AKCJE)
        self.assertIn(akcja_kopii.PRZYWROC, actions.WALIDATORY_CELU)
        self.assertIn(akcja_kopii.PRZYWROC, actions.AKCJE_JEDNOCZESNE_POJEDYNCZO)


class TestPrzygotowania(PodstawaPrzywracania):
    def test_przywracanie_obok_ma_niskie_ryzyko_i_opisuje_miejsce(self) -> None:
        opis = self.przygotuj(akcja_kopii.PRZYWROC, self.cel(("/config-Tue.php", "/dane-Tue.dump")))
        self.assertEqual((opis["ryzyko"], opis["odwracalne"], opis["wymaga_hasla"]), ("niskie", "tak", False))
        self.assertIn("Przywrócić 2 wpisy z kopii z 15.10.2026", opis["opis"])
        self.assertTrue(any("Nic nie jest nadpisywane" in o for o in opis["ostrzezenia"]))
        self.assertTrue(any("SHA-256" in o for o in opis["ostrzezenia"]))
        etykiety = dict((s["etykieta"], s["wartosc"]) for s in opis["szczegoly"])
        self.assertEqual(etykiety["Tryb"], "obok, bez nadpisywania")
        self.assertIn("/config-Tue.php →", etykiety["Wpis 1"])
        self.assertIn(".przywrocone-2026-10-15", etykiety["Wpis 1"])
        self.assertTrue(any("Zostanie utworzony katalog" in o for o in opis["ostrzezenia"]))
        self.assertFalse((self.katalog / "przywrocone").exists(), "przygotowanie niczego nie zmienia")
        self.assertEqual([o for o, _ in self.wywolania], ["kopie-przywroc-plan"])

    def test_przywracanie_na_miejsce_ma_srednie_ryzyko_i_mowi_o_koszu(self) -> None:
        (self.zywy / "config.php").write_text("obecny", encoding="utf-8")
        opis = self.przygotuj(akcja_kopii.PRZYWROC, self.cel(tryb="na-miejsce"))
        self.assertEqual((opis["ryzyko"], opis["odwracalne"], opis["wymaga_hasla"]), ("srednie", "tak", False))
        self.assertTrue(any("trafi do kosza serwera" in o for o in opis["ostrzezenia"]))
        self.assertIn("Kosz", opis["cofniecie"])
        self.assertEqual((self.zywy / "config.php").read_text(), "obecny")

    def test_plik_krytyczny_na_miejscu_ma_wysokie_ryzyko_i_wymaga_hasla(self) -> None:
        etc = self.katalog / "etc"
        etc.mkdir()
        (etc / "fstab").write_text("stary")
        cel = self.cel(tryb="na-miejsce", targets={"/config-Tue.php": str(etc / "fstab")})
        with mock.patch.object(br.punkty_kopii, "rodzaj_krytyczny", return_value="fstab"):
            opis = self.przygotuj(akcja_kopii.PRZYWROC, cel)
            self.assertEqual((opis["ryzyko"], opis["wymaga_hasla"]), ("wysokie", True))
            self.assertIn("plik krytyczny", opis["krytyczne"])
            self.assertTrue(opis["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))
            self.assertTrue(akcja_kopii.wymaga_hasla(self.u, akcja_kopii.PRZYWROC, akcja_kopii.waliduj_cel(akcja_kopii.PRZYWROC, cel)))

    def test_odmowy_planu_wracaja_jako_odmowy_przygotowania(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj, akcja_kopii.PRZYWROC, self.cel(("/dane-Tue.dump",), "na-miejsce")), "brak-celu")
        self.assertEqual(self.kod_bledu(self.przygotuj, akcja_kopii.PRZYWROC, {"point": "test-baza:2020-01-01T00:00:00Z", "paths": ["/x"], "mode": "obok"}), "nie-ma-punktu")
        self.assertEqual(self.kod_bledu(self.przygotuj, akcja_kopii.PRZYWROC, {"point": "test-baza:x", "paths": [], "mode": "obok"}), "zle-zadanie")
        wpisy = self.wpisy_dziennika()
        self.assertTrue(wpisy and all(w["wynik"].startswith("odmowa:") for w in wpisy if w["zdarzenie"] == "przygotuj"))

    def test_plan_wielu_wpisow_ma_jedno_okno_z_podsumowaniem(self) -> None:
        opis = self.przygotuj(akcja_kopii.PRZYWROC, self.cel(("/config-Tue.php", "/dane-Tue.dump")))
        razem = next(s["wartosc"] for s in opis["szczegoly"] if s["etykieta"] == "Razem")
        self.assertTrue(razem.startswith("2 wpisy, "))


class TestWykonania(PodstawaPrzywracania):
    def test_przywrocenie_obok_kopiuje_i_zapisuje_wpis_w_dzienniku(self) -> None:
        opis = self.przygotuj(akcja_kopii.PRZYWROC, self.cel(("/config-Tue.php", "/dane-Tue.dump")))
        wynik = self.wykonaj(opis["token"])
        self.assertTrue(wynik["ok"])
        self.assertIn("Przywrócono 2 wpisy z kopii z 15.10.2026", wynik["komunikat"])
        self.assertIn("sumy kontrolne SHA-256 zgodne", wynik["komunikat"])
        self.assertEqual((wynik["szczegoly"]["wpisy"], wynik["szczegoly"]["tryb"], wynik["szczegoly"]["w_koszu"]), (2, "obok", 0))
        self.assertEqual(len(wynik["wiersze"]), 2)
        self.assertIn("SHA-256", wynik["wiersze"][0])
        przywrocone = sorted(p.name for p in (self.katalog / "przywrocone" / "test-baza").iterdir())
        self.assertEqual(przywrocone, ["config-Tue.php.przywrocone-2026-10-15", "dane-Tue.dump.przywrocone-2026-10-15"])
        self.assertEqual((self.kopie / "config-Tue.php").read_bytes(), b"<?php\n$b = 3;\n")
        wpis = next(w for w in self.wpisy_dziennika() if w["zdarzenie"] == "wykonanie")
        self.assertEqual((wpis["wynik"], wpis["serwer"], wpis["cel"]["mode"], wpis["cel"]["paths"]), ("ok", "danaco-nexus", "obok", ["/config-Tue.php", "/dane-Tue.dump"]))
        historia = br.history_entries(self.dziennik.ostatnie_akcje(50), "danaco-nexus")
        self.assertEqual((len(historia), historia[0]["result"], historia[0]["count"]), (1, "ok", 2))
        self.assertIn("Przywrócono 2 wpisy", historia[0]["message"])

    def test_przywrocenie_na_miejsce_wysyla_obecny_wpis_do_kosza(self) -> None:
        (self.zywy / "config.php").write_text("obecny", encoding="utf-8")
        opis = self.przygotuj(akcja_kopii.PRZYWROC, self.cel(tryb="na-miejsce"))
        wynik = self.wykonaj(opis["token"])
        self.assertEqual(wynik["szczegoly"]["w_koszu"], 1)
        self.assertIn("Poprzednie wersje są w koszu serwera", wynik["komunikat"])
        self.assertEqual((self.zywy / "config.php").read_bytes(), b"<?php\n$b = 3;\n")
        self.assertEqual([p.read_text() for p in self.kosz.iterdir()], ["obecny"])

    def test_bez_przygotowania_i_z_obcym_tokenem_nic_sie_nie_dzieje(self) -> None:
        opis = self.przygotuj(akcja_kopii.PRZYWROC, self.cel())
        self.assertEqual(self.kod_bledu(self.wykonaj, opis["token"] + "x"), "token-niewazny")
        self.assertEqual([o for o, _ in self.wywolania], ["kopie-przywroc-plan"])
        self.assertFalse((self.katalog / "przywrocone").exists())
        self.wykonaj(opis["token"])
        self.assertEqual(self.kod_bledu(self.wykonaj, opis["token"]), "token-niewazny", "token jest jednorazowy")

    def test_blad_czesciowy_to_odmowa_z_opisem_co_sie_udalo(self) -> None:
        opis = self.przygotuj(akcja_kopii.PRZYWROC, self.cel(("/config-Tue.php", "/dane-Tue.dump")))
        prawdziwe = br.kopiowanie.kopiuj

        def zawodzi(zadanie, zasady, korzenie):
            if zadanie["sciezka"].endswith("dane-Tue.dump"):
                raise BladPliku("brak-miejsca", "Brak miejsca na dysku.")
            return prawdziwe(zadanie, zasady, korzenie)

        with mock.patch.object(br.kopiowanie, "kopiuj", side_effect=zawodzi):
            with self.assertRaises(BladAkcji) as kontekst:
                self.wykonaj(opis["token"])
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("Przywrócono 1 z 2 wpisów", kontekst.exception.komunikat)
        self.assertIn("/dane-Tue.dump: Brak miejsca na dysku.", kontekst.exception.komunikat)
        wpis = next(w for w in self.wpisy_dziennika() if w["zdarzenie"] == "wykonanie")
        self.assertEqual(wpis["wynik"], "blad:blad-wykonania")  # kolejka napraw: błąd wykonania to „blad:”, odmowa to „odmowa:”

    def test_niezgodna_suma_to_blad_akcji(self) -> None:
        opis = self.przygotuj(akcja_kopii.PRZYWROC, self.cel())
        prawdziwe = br.kopiowanie.kopiuj

        def psuje(zadanie, zasady, korzenie):
            wynik = prawdziwe(zadanie, zasady, korzenie)
            Path(wynik["cel"]).write_bytes(b"cos innego")
            return wynik

        with mock.patch.object(br.kopiowanie, "kopiuj", side_effect=psuje), self.assertRaises(BladAkcji) as kontekst:
            self.wykonaj(opis["token"])
        self.assertIn("Suma kontrolna", kontekst.exception.komunikat)

    def test_punkt_zmieniony_miedzy_przygotowaniem_a_wykonaniem(self) -> None:
        opis = self.przygotuj(akcja_kopii.PRZYWROC, self.cel())
        (self.kopie / "config-Tue.php").unlink()
        (self.kopie / "dane-Tue.dump").unlink()
        self.assertEqual(self.kod_bledu(self.wykonaj, opis["token"]), "nie-ma-punktu")

    def test_ta_sama_akcja_nie_idzie_rownolegle(self) -> None:
        opis = self.przygotuj(akcja_kopii.PRZYWROC, self.cel())
        self.assertTrue(self.akcje._w_toku[akcja_kopii.PRZYWROC].acquire(blocking=False))
        try:
            self.assertEqual(self.kod_bledu(self.wykonaj, opis["token"]), "cel-niedozwolony")
        finally:
            self.akcje._w_toku[akcja_kopii.PRZYWROC].release()

    def test_na_drugim_serwerze_akcja_dostaje_dluzszy_limit_czasu(self) -> None:
        cel = self.cel()
        self.sasiedzi.odpowiedzi.append({"ok": True, "opis": "Przywrócić?", "skutek": "", "ostrzezenia": [], "ryzyko": "niskie", "ryzyko_opis": "Niskie ryzyko — x", "odwracalne": "tak",
                                         "cofniecie": "x", "szczegoly": []})
        opis = self.przygotuj(akcja_kopii.PRZYWROC, cel, serwer="danaco-server")
        self.sasiedzi.odpowiedzi.append({"ok": True, "komunikat": "Przywrócono.", "szczegoly": {}, "wiersze": ["a"]})
        wynik = self.wykonaj(opis["token"])
        self.assertEqual(wynik["wiersze"], ["a"])
        self.assertEqual(self.sasiedzi.wyslane[-1][2], akcja_kopii.LIMIT_ZDALNEGO_WYKONANIA_S)
        self.assertGreater(akcja_kopii.LIMIT_ZDALNEGO_WYKONANIA_S, akcja_kopii.LIMIT_WYKONANIA_S)


class TestPomocnika(PodstawaPrzywracania):
    def test_pomocnik_uruchamia_operacje_eksploratora_na_tym_serwerze(self) -> None:
        pliki = mock.Mock()
        pliki.json.return_value = {"ok": 1}
        with mock.patch.object(akcja_kopii, "PlikiSerwerow", return_value=pliki):
            self.assertEqual(akcja_kopii._uruchom_pomocnika(self.u, "kopie-przywroc", {"a": 1}, 77.0), {"ok": 1})
        pliki.json.assert_called_once_with(self.u.serwer, "kopie-przywroc", {"a": 1}, czas_s=77.0)

    def test_limity_czasu_pomocnika_mieszcza_sie_w_limitach_uslugi(self) -> None:
        self.assertGreater(akcja_kopii.LIMIT_WYKONANIA_S, br.VERIFY_TIME_LIMIT_S)
        self.assertGreaterEqual(modul_serwera.LIMIT_ODCZYTU_PUNKTU_S, 120)
        self.assertGreater(modul_serwera.LIMIT_SZUKANIA_W_KOPIACH_S, br.SEARCH_TIME_LIMIT_S)


class TestApi(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.usluga.pliki = mock.Mock()
        self.naglowki = {"Origin": "null"}

    def zaloguj_sie(self) -> None:
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def wywolaj(self, trasa: str, tresc: dict, oczekiwany: int = 200) -> dict:
        status, _, dane = self.json("POST", "/api/backup-restore/" + trasa, {"serwer": "danaco-nexus", **tresc}, self.naglowki)
        self.assertEqual(status, oczekiwany, dane)
        return dane

    def test_wszystkie_trasy_wymagaja_sesji(self) -> None:
        for trasa in ("zrodla", "punkty", "drzewo", "podglad", "porownaj", "szukaj", "przywroc-plan", "historia"):
            with self.subTest(trasa=trasa):
                status, _, dane = self.json("POST", "/api/backup-restore/" + trasa, {"serwer": "danaco-nexus"}, self.naglowki)
                self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.usluga.pliki.json.assert_not_called()

    def test_odczyty_przekazuja_tylko_znane_pola_do_operacji_na_serwerze(self) -> None:
        self.zaloguj_sie()
        oczekiwane = {
            "zrodla": ("kopie-zrodla", {}), "punkty": ("kopie-punkty", {"source": "aio-baza"}), "drzewo": ("kopie-drzewo", {"point": "p:1", "path": "/a"}),
            "podglad": ("kopie-podglad", {"point": "p:1", "path": "/a"}), "porownaj": ("kopie-porownaj", {"point": "p:1", "path": "/a", "target": "/b"}),
            "szukaj": ("kopie-szukaj", {"pattern": "x", "source": "veeam"}), "przywroc-plan": ("kopie-przywroc-plan", {"point": "p:1", "paths": ["/a"], "mode": "obok", "directory": "/d", "targets": {"/a": "/b"}}),
        }
        for trasa, (operacja, pola) in oczekiwane.items():
            with self.subTest(trasa=trasa):
                self.usluga.pliki.json.reset_mock()
                self.usluga.pliki.json.return_value = {"x": 1}
                self.wywolaj(trasa, {**pola, "obce": 1, "konflikt": "zamien"})
                self.assertEqual(self.usluga.pliki.json.call_args.args, ("danaco-nexus", operacja, pola))
        self.assertEqual([t for _, t in self.wpisy if "akcja=kopie-" in t], [], "odczyty nie trafiają do dziennika akcji")

    def test_szukanie_ma_dluzszy_limit_czasu(self) -> None:
        self.zaloguj_sie()
        self.usluga.pliki.json.return_value = {}
        self.wywolaj("szukaj", {"pattern": "ab"})
        self.assertEqual(self.usluga.pliki.json.call_args.kwargs["czas_s"], modul_serwera.LIMIT_SZUKANIA_W_KOPIACH_S)
        self.wywolaj("punkty", {})
        self.assertEqual(self.usluga.pliki.json.call_args.kwargs["czas_s"], modul_serwera.LIMIT_ODCZYTU_PUNKTU_S)

    def test_odmowy_operacji_maja_kody_http(self) -> None:
        self.zaloguj_sie()
        for kod, oczekiwany in (("zrodlo-nieznane", 404), ("nie-ma-punktu", 404), ("punkt-niezamontowany", 409), ("inny-punkt-zamontowany", 409), ("poza-punktem", 403),
                                ("brak-celu", 400), ("kopia-tylko-odczyt", 403), ("brak-miejsca", 507), ("program-przestarzaly", 502)):
            with self.subTest(kod=kod):
                self.usluga.pliki.json.side_effect = BladAkcji(kod, "Odmowa.")
                self.assertEqual(self.wywolaj("drzewo", {"point": "p:1"}, oczekiwany)["kod"], kod)

    def test_historia_zwraca_wpisy_przywracania_dla_serwera(self) -> None:
        self.zaloguj_sie()
        with mock.patch.object(modul_serwera.dziennik, "ostatnie_akcje", return_value=[
                {"akcja": "przywroc-z-kopii", "serwer": "danaco-nexus", "zdarzenie": "wykonanie", "czas": "t1", "wynik": "ok", "komunikat": "Przywrócono 1 wpis.",
                 "cel": {"point": "p:1", "paths": ["/a"], "mode": "obok"}},
                {"akcja": "przywroc-z-kopii", "serwer": "danaco-server", "zdarzenie": "wykonanie", "czas": "t2", "wynik": "ok"}]):
            wynik = self.wywolaj("historia", {})
        self.assertEqual([(w["time"], w["result"], w["point"]) for w in wynik["wpisy"]], [("t1", "ok", "p:1")])
