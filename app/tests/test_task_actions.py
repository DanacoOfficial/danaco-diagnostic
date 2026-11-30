# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import actions as akcje_modul
from danaco_diagnostic import task_actions
from danaco_diagnostic.actions import Akcje
from danaco_diagnostic.authentication import Uwierzytelnianie

from .base import ustawienia_probne
from .test_actions import FalszywiSasiedzi, PodstawaAkcji
from .test_tasks import TERAZ, blok, timer, usluga, znacznik


class PodstawaAkcjiZadan(PodstawaAkcji):
    def setUp(self) -> None:
        super().setUp()
        self.timery: dict[str, dict[str, Any]] = {}
        self.uslugi: dict[str, dict[str, Any]] = {}
        # Zmiany stanu, które „system” stosuje po `systemctl start` (nowy przebieg), albo None, gdy start niczego nie zmienia.
        self.po_starcie: dict[str, Any] | None = {"InactiveExitTimestamp": znacznik(5), "InactiveEnterTimestamp": znacznik(3), "Result": "success"}
        self.kody: dict[str, int] = {}
        self.zmiana_dziala = True
        self.u = ustawienia_probne(self.katalog, haslo_modul=str(self.modul), sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"]}])
        self.akcje = Akcje(self.u, self.uw, self.sasiedzi, wykonawca=self.wykonawca, sciezka_zrzutu_pamieci=str(self.katalog / "drop_caches"))
        # Prace w tle (weryfikacja zadania, które trwa dłużej niż czeka żądanie) test uruchamia sam, w wybranej chwili.
        self.w_tle: list[Any] = []
        self.akcje.uruchom_w_tle = lambda funkcja, nazwa: self.w_tle.append(funkcja)

    def dodaj(self, nazwa: str, **pola: Any) -> None:
        usluga_nazwa = nazwa.replace(".timer", ".service")
        self.timery[nazwa] = timer(nazwa, **pola.pop("timer", {}))
        self.uslugi[usluga_nazwa] = usluga(usluga_nazwa, **pola.pop("usluga", {}))

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        self.polecenia.append(argv)
        klucz = " ".join(argv)
        for fragment, kod in self.kody.items():
            if fragment in klucz:
                return kod, ""
        if argv[:2] == ["systemctl", "list-timers"]:
            return 0, "[]"
        if argv[:2] == ["systemctl", "show"]:
            nazwy = argv[argv.index("-p") + 2:]
            zrodlo = {**self.timery, **self.uslugi}
            return 0, "\n".join(blok(zrodlo.get(n, {"Id": n, "LoadState": "not-found"})) for n in nazwy)
        if argv[:2] == ["systemctl", "is-enabled"]:
            return 0, self.timery[argv[2]].get("UnitFileState", "enabled")
        if argv[:3] == ["systemctl", "start", "--no-block"] or argv[:3] == ["systemctl", "restart", "--no-block"]:
            if self.po_starcie is not None:
                self.uslugi[argv[3]].update(self.po_starcie)
            return 0, ""
        if argv[0] == "systemd-run" and "systemctl" in argv:
            czesc = argv[argv.index("systemctl"):]
            timer_nazwa = czesc[-1]
            if not self.zmiana_dziala:
                return 0, ""
            if czesc[1] == "enable":
                self.timery[timer_nazwa].update({"ActiveState": "active", "SubState": "waiting", "UnitFileState": "enabled", "NextElapseUSecRealtime": znacznik(-600)})
            elif czesc[1] == "disable":
                zostaje = self.timery[timer_nazwa].get("UnitFileState") == "enabled-runtime" and "--runtime" not in czesc
                self.timery[timer_nazwa].update({"ActiveState": "inactive", "SubState": "dead", "NextElapseUSecRealtime": "@0",
                                                 "UnitFileState": "enabled-runtime" if zostaje else "disabled"})
            return 0, ""
        return 1, ""

    def kontekst_czasu(self) -> Any:
        return mock.patch("danaco_diagnostic.context.Kontekst.teraz_unix", return_value=float(TERAZ.timestamp()))

    def przygotuj_zadanie(self, akcja: str, nazwa: str = "danaco-x.timer") -> dict[str, Any]:
        with self.kontekst_czasu():
            return self.przygotuj(akcja, {"jednostka": nazwa})

    def wykonaj_zadanie(self, akcja: str, nazwa: str = "danaco-x.timer") -> dict[str, Any]:
        token = self.przygotuj_zadanie(akcja, nazwa)["token"]
        with self.kontekst_czasu():
            return self.wykonaj(token)


class TestUruchomieniaTeraz(PodstawaAkcjiZadan):
    def test_opis_w_oknie_potwierdzenia(self) -> None:
        self.dodaj("danaco-x.timer")
        opis = self.przygotuj_zadanie("uruchom-zadanie-teraz")
        self.assertEqual(opis["opis"], "Uruchomić teraz zadanie danaco-x?")
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("niskie", "nie"))
        self.assertIn("także gdy zamkniesz tę stronę", opis["ostrzezenia"][0])
        etykiety = {s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}
        self.assertEqual(etykiety["Zadanie"], "danaco-x")
        self.assertEqual(etykiety["Harmonogram"], "codziennie o 21:45 UTC (23:45 w Polsce)")
        self.assertTrue(etykiety["Ostatnie uruchomienie"].endswith("zakończone bez błędu"))
        self.assertIn("Następne uruchomienie", etykiety)

    def test_kopia_i_kosz_maja_wyzsze_ryzyko(self) -> None:
        self.dodaj("danaco-aio-kopia.timer")
        self.dodaj("danaco-kosz-czysc.timer")
        kopia = self.przygotuj_zadanie("uruchom-zadanie-teraz", "danaco-aio-kopia.timer")
        self.assertEqual(kopia["ryzyko"], "srednie")
        self.assertTrue(any("kopia zapasowa" in o for o in kopia["ostrzezenia"]))
        kosz = self.przygotuj_zadanie("uruchom-zadanie-teraz", "danaco-kosz-czysc.timer")
        self.assertEqual(kosz["ryzyko"], "srednie")
        self.assertTrue(any("usuwa na stałe" in o for o in kosz["ostrzezenia"]))

    def test_opis_zadania_z_bledem_pokazuje_przyczyne(self) -> None:
        self.dodaj("danaco-x.timer", usluga={"ActiveState": "failed", "SubState": "failed", "Result": "exit-code", "ExecMainStatus": "4"})
        etykiety = {s["etykieta"]: s["wartosc"] for s in self.przygotuj_zadanie("uruchom-zadanie-teraz")["szczegoly"]}
        self.assertIn("zakończone błędem: program zadania zakończył pracę z błędem (kod wyjścia 4)", etykiety["Ostatnie uruchomienie"])

    def test_udane_uruchomienie_przez_systemd(self) -> None:
        self.dodaj("danaco-x.timer")
        wynik = self.wykonaj_zadanie("uruchom-zadanie-teraz")
        self.assertEqual(wynik["komunikat"], "Zadanie danaco-x zostało uruchomione i zakończyło się bez błędu w 2 s.")
        self.assertIn(["systemctl", "start", "--no-block", "danaco-x.service"], self.polecenia)
        self.assertEqual(wynik["szczegoly"]["jednostka"], "danaco-x.service")

    def test_uruchomienie_nie_idzie_przez_powloke_ani_sesje(self) -> None:
        self.dodaj("danaco-x.timer")
        self.wykonaj_zadanie("uruchom-zadanie-teraz")
        start = next(p for p in self.polecenia if p[:2] == ["systemctl", "start"])
        self.assertEqual(start, ["systemctl", "start", "--no-block", "danaco-x.service"])

    def test_krotkie_zadanie_z_czasem_trwania(self) -> None:
        self.dodaj("danaco-x.timer")
        self.po_starcie = {"InactiveExitTimestamp": znacznik(100), "InactiveEnterTimestamp": znacznik(40), "Result": "success"}
        self.assertEqual(self.wykonaj_zadanie("uruchom-zadanie-teraz")["komunikat"], "Zadanie danaco-x zostało uruchomione i zakończyło się bez błędu w 1 min.")

    def test_zadanie_konczy_sie_bledem(self) -> None:
        self.dodaj("danaco-x.timer")
        self.po_starcie = {"ActiveState": "failed", "SubState": "failed", "Result": "exit-code", "ExecMainStatus": "7", "InactiveExitTimestamp": znacznik(5), "InactiveEnterTimestamp": znacznik(3)}
        token = self.przygotuj_zadanie("uruchom-zadanie-teraz")["token"]
        with self.kontekst_czasu(), self.assertRaises(Exception) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("zakończyło się błędem: program zadania zakończył pracę z błędem (kod wyjścia 7)", kontekst.exception.komunikat)

    def test_dlugie_zadanie_zostaje_w_tle(self) -> None:
        self.dodaj("danaco-x.timer")
        self.po_starcie = {"ActiveState": "activating", "SubState": "start", "InactiveExitTimestamp": znacznik(1), "InactiveEnterTimestamp": znacznik(7000)}
        with mock.patch.object(task_actions, "LIMIT_OCZEKIWANIA_NA_WYNIK_S", 0.0):
            wynik = self.wykonaj_zadanie("uruchom-zadanie-teraz")
        self.assertEqual(
            wynik["komunikat"],
            "Zadanie danaco-x zostało uruchomione i trwa. Jego wynik pojawi się na stronie zadania po zakończeniu, a diagnostyka zapisze go w historii napraw.",
        )

    def trwajace_zadanie(self) -> dict[str, Any]:
        """Uruchomienie zadania dłuższego niż czeka żądanie: wynik akcji; wątek weryfikacji czeka w `self.w_tle`."""
        self.dodaj("danaco-x.timer")
        self.po_starcie = {"ActiveState": "activating", "SubState": "start", "InactiveExitTimestamp": znacznik(1), "InactiveEnterTimestamp": znacznik(7000)}
        with mock.patch.object(task_actions, "LIMIT_OCZEKIWANIA_NA_WYNIK_S", 0.0):
            return self.wykonaj_zadanie("uruchom-zadanie-teraz")

    def wpisy_weryfikacji(self) -> list[dict[str, Any]]:
        return [w for w in self.dziennik.ostatnie_akcje(50) if w.get("zdarzenie") == "weryfikacja"]

    def test_krotkie_zadanie_zglasza_skutek_ok(self) -> None:
        self.dodaj("danaco-x.timer")
        wynik = self.wykonaj_zadanie("uruchom-zadanie-teraz")
        self.assertEqual(wynik["skutek"], "ok")
        self.assertNotIn("weryfikacja", wynik)
        self.assertEqual(self.w_tle, [])

    def test_dlugie_zadanie_nie_blokuje_zadania_i_odracza_weryfikacje_do_watku(self) -> None:
        wynik = self.trwajace_zadanie()
        self.assertEqual(wynik["weryfikacja"], "odroczona")
        self.assertNotIn("skutek", wynik)
        self.assertEqual(len(self.w_tle), 1)
        wpis = next(w for w in self.dziennik.ostatnie_akcje(50) if w.get("zdarzenie") == "wykonanie")
        # Wpis wykonania nie udaje sukcesu: bez pola `skutek`, a wynik końcowy dopisze wątek weryfikacji.
        self.assertEqual((wpis["wynik"], "skutek" in wpis), ("ok", False))
        self.assertEqual(self.wpisy_weryfikacji(), [])

    def test_zadanie_wykonywane_dla_pozycji_kolejki_nie_dostaje_osobnego_watku_weryfikacji(self) -> None:
        # Wynik końcowy takiego zadania ocenia weryfikacja pozycji kolejki; osobny wpis „weryfikacja” bez pola `kolejka` dublowałby ją w historii.
        znacznik = akcje_modul.KOLEJKA_WYKONANIA.set("rep-20260921141320-deadbeef")
        try:
            self.trwajace_zadanie()
        finally:
            akcje_modul.KOLEJKA_WYKONANIA.reset(znacznik)
        self.assertEqual(self.w_tle, [])

    def test_koniec_dlugiego_zadania_bez_bledu_zapisuje_weryfikacje_ok(self) -> None:
        self.trwajace_zadanie()
        self.uslugi["danaco-x.service"].update(ActiveState="inactive", SubState="dead", Result="success", InactiveEnterTimestamp=znacznik(1))
        with self.kontekst_czasu():
            self.w_tle[0]()
        (wpis,) = self.wpisy_weryfikacji()
        self.assertEqual((wpis["akcja"], wpis["wynik"], wpis["cel"]), ("uruchom-zadanie-teraz", "ok", {"jednostka": "danaco-x.timer"}))
        self.assertEqual(wpis["kontrole"], [{"nazwa": "wynik zadania", "oczekiwane": "sukces", "zaobserwowane": "sukces", "ok": True}])

    def test_koniec_dlugiego_zadania_z_bledem_zapisuje_weryfikacje_blad_z_przyczyna(self) -> None:
        self.trwajace_zadanie()
        self.uslugi["danaco-x.service"].update(ActiveState="failed", SubState="failed", Result="exit-code", ExecMainStatus="7")
        with self.kontekst_czasu():
            self.w_tle[0]()
        (wpis,) = self.wpisy_weryfikacji()
        self.assertEqual(wpis["wynik"], "blad")
        self.assertFalse(wpis["kontrole"][0]["ok"])
        self.assertIn("kod wyjścia 7", wpis["komunikat"])

    def test_zadanie_ktore_nie_konczy_sie_w_terminie_dostaje_weryfikacje_brak_konca(self) -> None:
        self.trwajace_zadanie()
        self.uslugi["danaco-x.service"].update(ActiveState="activating", SubState="start")
        with self.kontekst_czasu(), mock.patch.object(task_actions, "LIMIT_WERYFIKACJI_ZADANIA_S", 0.0):
            self.w_tle[0]()
        (wpis,) = self.wpisy_weryfikacji()
        self.assertEqual(wpis["wynik"], "brak-konca")
        self.assertIn("nadal trwa", wpis["komunikat"])

    def test_system_nie_uruchomil_zadania(self) -> None:
        self.dodaj("danaco-x.timer")
        self.po_starcie = None
        token = self.przygotuj_zadanie("uruchom-zadanie-teraz")["token"]
        with mock.patch.object(task_actions, "LIMIT_OCZEKIWANIA_NA_WYNIK_S", 0.0), self.kontekst_czasu(), self.assertRaises(Exception) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("System nie uruchomił zadania danaco-x", kontekst.exception.komunikat)

    def test_systemctl_odmawia(self) -> None:
        self.dodaj("danaco-x.timer")
        self.kody = {"start --no-block": 1}
        token = self.przygotuj_zadanie("uruchom-zadanie-teraz")["token"]
        with self.kontekst_czasu(), self.assertRaises(Exception) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")

    def test_usluga_active_exited_dostaje_restart(self) -> None:
        self.dodaj("danaco-x.timer", usluga={"ActiveState": "active", "SubState": "exited", "RemainAfterExit": "yes"})
        self.wykonaj_zadanie("uruchom-zadanie-teraz")
        self.assertIn(["systemctl", "restart", "--no-block", "danaco-x.service"], self.polecenia)

    def test_odmowa_gdy_zadanie_trwa(self) -> None:
        self.dodaj("danaco-x.timer", usluga={"ActiveState": "activating", "SubState": "start", "InactiveExitTimestamp": znacznik(30)})
        self.assertEqual(self.kod_bledu(self.przygotuj_zadanie, "uruchom-zadanie-teraz"), "cel-niedozwolony")

    def test_odmowa_gdy_zadanie_zaczelo_trwac_po_przygotowaniu(self) -> None:
        self.dodaj("danaco-x.timer")
        token = self.przygotuj_zadanie("uruchom-zadanie-teraz")["token"]
        self.uslugi["danaco-x.service"].update({"ActiveState": "activating", "SubState": "start", "InactiveExitTimestamp": znacznik(2)})
        with self.kontekst_czasu(), self.assertRaises(Exception) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn("właśnie trwa", kontekst.exception.komunikat)
        self.assertFalse(any(p[:2] == ["systemctl", "start"] for p in self.polecenia))

    def test_zadanie_restartujace_usluge_ma_okno_z_opisem_skutku_zamiast_odmowy(self) -> None:
        self.dodaj("danaco-diagnostic-restart.timer", timer={"UnitFileState": "transient"})
        opis = self.przygotuj_zadanie("uruchom-zadanie-teraz", "danaco-diagnostic-restart.timer")
        self.assertEqual((opis["ryzyko"], opis["odwracalne"]), ("wysokie", "nie"))
        self.assertIn("uruchamia ponownie albo wyłącza serwer", opis["krytyczne"])
        self.assertTrue(opis["ostrzezenia"][0].startswith("Obiekt krytyczny dla serwera. "))

    def test_odmowa_dla_zadania_bez_uslugi(self) -> None:
        self.timery["danaco-y.timer"] = timer("danaco-y.timer")
        self.assertEqual(self.kod_bledu(self.przygotuj_zadanie, "uruchom-zadanie-teraz", "danaco-y.timer"), "cel-niedozwolony")

    def test_odmowa_dla_nieistniejacego_zadania(self) -> None:
        self.assertEqual(self.kod_bledu(self.przygotuj_zadanie, "uruchom-zadanie-teraz", "nie-ma.timer"), "cel-niedozwolony")

    def test_zle_cele(self) -> None:
        for cel in (None, {}, {"jednostka": "danaco-x.service"}, {"jednostka": "danaco-x.timer; reboot"}, {"jednostka": "danaco-x.timer\n"}, {"jednostka": 5},
                    {"jednostka": "danaco-x.timer", "dodatkowe": 1}, {"zadanie": "danaco-x.timer"}, {"jednostka": "../x.timer"}, {"jednostka": "-Hinny-host.timer"}, "danaco-x.timer"):
            with self.subTest(cel=cel):
                self.assertEqual(self.kod_bledu(self.przygotuj, "uruchom-zadanie-teraz", cel), "zle-zadanie")

    def test_wpis_w_dzienniku_akcji(self) -> None:
        self.dodaj("danaco-x.timer")
        self.wykonaj_zadanie("uruchom-zadanie-teraz")
        wpisy = [json.loads(w) for w in next((self.katalog / "logi").glob("akcje-*.jsonl")).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(w["akcja"], w["zdarzenie"], w["wynik"]) for w in wpisy if w["zdarzenie"] != "haslo"],
                         [("uruchom-zadanie-teraz", "przygotuj", "ok"), ("uruchom-zadanie-teraz", "wykonanie", "ok")])
        self.assertEqual(wpisy[0]["cel"], {"jednostka": "danaco-x.timer"})


class TestWlaczaniaIWylaczania(PodstawaAkcjiZadan):
    def test_wylaczenie_zwyklego_zadania(self) -> None:
        self.dodaj("danaco-x.timer")
        opis = self.przygotuj_zadanie("wylacz-zadanie")
        self.assertEqual((opis["opis"], opis["ryzyko"], opis["odwracalne"]), ("Wyłączyć zadanie danaco-x?", "srednie", "tak"))
        self.assertIn("także po ponownym starcie serwera", opis["ostrzezenia"][0])
        wynik = self.wykonaj_zadanie("wylacz-zadanie")
        self.assertEqual(wynik["komunikat"], "Zadanie danaco-x zostało wyłączone i nie będzie uruchamiać się samo.")
        polecenie = next(p for p in self.polecenia if p[0] == "systemd-run")
        self.assertEqual(polecenie[-4:], ["systemctl", "disable", "--now", "danaco-x.timer"])
        self.assertEqual(self.timery["danaco-x.timer"]["UnitFileState"], "disabled")

    def test_wylaczenie_zadania_wlaczonego_tylko_do_restartu(self) -> None:
        self.dodaj("danaco-x.timer", timer={"UnitFileState": "enabled-runtime"})
        wynik = self.wykonaj_zadanie("wylacz-zadanie")
        self.assertIn("zostało wyłączone", wynik["komunikat"])
        self.assertTrue(any(p[-4:] == ["systemctl", "disable", "--runtime", "danaco-x.timer"] for p in self.polecenia))
        self.assertEqual(self.timery["danaco-x.timer"]["UnitFileState"], "disabled")

    def test_wlaczenie_wylaczonego_zadania(self) -> None:
        self.dodaj("danaco-x.timer", timer={"ActiveState": "inactive", "SubState": "dead", "UnitFileState": "disabled", "NextElapseUSecRealtime": "@0"})
        opis = self.przygotuj_zadanie("wlacz-zadanie")
        self.assertEqual((opis["opis"], opis["ryzyko"], opis["odwracalne"]), ("Włączyć zadanie danaco-x?", "niskie", "tak"))
        wynik = self.wykonaj_zadanie("wlacz-zadanie")
        self.assertTrue(wynik["komunikat"].startswith("Zadanie danaco-x zostało włączone. Następne uruchomienie: "))
        polecenie = next(p for p in self.polecenia if p[0] == "systemd-run")
        self.assertEqual(polecenie[-4:], ["systemctl", "enable", "--now", "danaco-x.timer"])
        self.assertEqual(polecenie[:6], ["systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--service-type=exec"])

    def test_wlaczone_enabled_ale_martwy_timer_mozna_wlaczyc(self) -> None:
        self.dodaj("danaco-x.timer", timer={"ActiveState": "inactive", "SubState": "dead", "UnitFileState": "enabled", "NextElapseUSecRealtime": "@0"})
        self.assertTrue(self.przygotuj_zadanie("wlacz-zadanie")["ok"])

    def test_krytyczne_zadanie_mozna_wylaczyc_po_oknie_z_opisem_skutku(self) -> None:
        for nazwa in ("danaco-kosz-czysc.timer", "danaco-aio-kopia.timer", "danaco-poczta-cert.timer", "logrotate.timer", "danaco-nexus-kontrola.timer"):
            with self.subTest(nazwa=nazwa):
                self.dodaj(nazwa)
                opis = self.przygotuj_zadanie("wylacz-zadanie", nazwa)
                self.assertEqual(opis["ryzyko"], "wysokie")
                self.assertIn("po cichu pogarszał bezpieczeństwo albo groził utratą danych", opis["krytyczne"])
                self.assertNotIn("potwierdzenie_dodatkowe", opis)
        self.assertFalse(any(p[0] == "systemd-run" for p in self.polecenia))

    def test_krytyczne_zadanie_wylacza_sie_poleceniem_systemu(self) -> None:
        self.dodaj("danaco-kosz-czysc.timer")
        wynik = self.wykonaj_zadanie("wylacz-zadanie", "danaco-kosz-czysc.timer")
        self.assertEqual(wynik["komunikat"], "Zadanie danaco-kosz-czysc zostało wyłączone i nie będzie uruchamiać się samo.")
        polecenie = next(p for p in self.polecenia if p[0] == "systemd-run")
        self.assertEqual(polecenie[-4:], ["systemctl", "disable", "--now", "danaco-kosz-czysc.timer"])

    def test_zwykle_zadanie_nie_ma_pola_krytycznego(self) -> None:
        self.dodaj("danaco-x.timer")
        self.assertIsNone(self.przygotuj_zadanie("wylacz-zadanie")["krytyczne"])

    def test_krytyczne_zadanie_mozna_wlaczyc_gdy_zostalo_wylaczone(self) -> None:
        self.dodaj("danaco-aio-kopia.timer", timer={"ActiveState": "inactive", "SubState": "dead", "UnitFileState": "disabled", "NextElapseUSecRealtime": "@0"})
        self.assertTrue(self.przygotuj_zadanie("wlacz-zadanie", "danaco-aio-kopia.timer")["ok"])

    def test_wylaczenie_sprawdzane_ponownie_przy_wykonaniu(self) -> None:
        self.dodaj("danaco-x.timer")
        token = self.przygotuj_zadanie("wylacz-zadanie")["token"]
        self.timery["danaco-x.timer"].update({"ActiveState": "inactive", "SubState": "dead", "UnitFileState": "disabled"})
        with self.kontekst_czasu(), self.assertRaises(Exception) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn("już wyłączone", kontekst.exception.komunikat)

    def test_odmowa_gdy_stan_juz_taki_jak_zadany(self) -> None:
        self.dodaj("danaco-x.timer")
        self.assertEqual(self.kod_bledu(self.przygotuj_zadanie, "wlacz-zadanie"), "cel-niedozwolony")
        self.dodaj("danaco-y.timer", timer={"ActiveState": "inactive", "SubState": "dead", "UnitFileState": "disabled"})
        self.assertEqual(self.kod_bledu(self.przygotuj_zadanie, "wylacz-zadanie", "danaco-y.timer"), "cel-niedozwolony")

    def test_zadanie_tymczasowe_i_wbudowane_nie_maja_pliku_do_zmiany(self) -> None:
        self.dodaj("danaco-proba.timer", timer={"UnitFileState": "transient"})
        self.dodaj("danaco-stale.timer", timer={"UnitFileState": "static"})
        for akcja in ("wlacz-zadanie", "wylacz-zadanie"):
            for nazwa in ("danaco-proba.timer", "danaco-stale.timer"):
                with self.subTest(akcja=akcja, nazwa=nazwa):
                    self.assertEqual(self.kod_bledu(self.przygotuj_zadanie, akcja, nazwa), "cel-niedozwolony")

    def test_systemd_odmawia_zmiany(self) -> None:
        self.dodaj("danaco-x.timer")
        self.kody = {"disable --now": 1}
        token = self.przygotuj_zadanie("wylacz-zadanie")["token"]
        with self.kontekst_czasu(), self.assertRaises(Exception) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")

    def test_wylaczenie_ktore_nie_zadzialalo_nie_jest_raportowane_jako_sukces(self) -> None:
        self.dodaj("danaco-x.timer")
        self.zmiana_dziala = False
        token = self.przygotuj_zadanie("wylacz-zadanie")["token"]
        with self.kontekst_czasu(), self.assertRaises(Exception) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("nadal jest włączone", kontekst.exception.komunikat)

    def test_wlaczenie_ktore_nie_zadzialalo_nie_jest_raportowane_jako_sukces(self) -> None:
        self.dodaj("danaco-x.timer", timer={"ActiveState": "inactive", "SubState": "dead", "UnitFileState": "disabled", "NextElapseUSecRealtime": "@0"})
        self.zmiana_dziala = False
        token = self.przygotuj_zadanie("wlacz-zadanie")["token"]
        with self.kontekst_czasu(), self.assertRaises(Exception) as kontekst:
            self.wykonaj(token)
        self.assertEqual(kontekst.exception.kod, "blad-wykonania")
        self.assertIn("timer nie wystartował", kontekst.exception.komunikat)

    def test_zle_nazwy_przy_zmianie(self) -> None:
        for akcja in ("wlacz-zadanie", "wylacz-zadanie"):
            for cel in ({"jednostka": "danaco-x.service"}, {"jednostka": "x.timer && reboot"}, {}):
                with self.subTest(akcja=akcja, cel=cel):
                    self.assertEqual(self.kod_bledu(self.przygotuj, akcja, cel), "zle-zadanie")


class TestZadanNaDrugimSerwerze(PodstawaAkcjiZadan):
    def test_przygotowanie_i_wykonanie_ida_przez_sasiada(self) -> None:
        opis = {"ok": True, "opis": "Uruchomić teraz zadanie danaco-aio-kopia?", "skutek": "x", "ostrzezenia": ["x"], "ryzyko": "srednie", "ryzyko_opis": "Średnie ryzyko — x",
                "odwracalne": "nie", "cofniecie": "Nie.", "szczegoly": []}
        self.sasiedzi.odpowiedzi = [opis, {"ok": True, "komunikat": "Zadanie danaco-aio-kopia zostało uruchomione i trwa.", "szczegoly": {}}]
        cel = {"jednostka": "danaco-aio-kopia.timer"}
        przygotowanie = self.przygotuj("uruchom-zadanie-teraz", cel, serwer="danaco-server")
        self.assertEqual(przygotowanie["opis"], opis["opis"])
        self.assertEqual(self.sasiedzi.wyslane[0][:2], ("danaco-server", {"akcja": "uruchom-zadanie-teraz", "cel": cel, "tryb": "przygotuj", "zrodlo_wlasciciela": "10.0.0.1"}))
        wynik = self.wykonaj(przygotowanie["token"])
        self.assertIn("trwa", wynik["komunikat"])
        self.assertEqual(self.sasiedzi.wyslane[1][1]["tryb"], "wykonaj")
        self.assertFalse(any(p[:2] == ["systemctl", "start"] for p in self.polecenia))

    def test_drugi_serwer_wykonuje_polecenie_podpisane(self) -> None:
        ustawienia = ustawienia_probne(self.katalog, serwer="danaco-server", serwer_akcji="danaco-nexus", katalog_stanu=str(self.katalog / "stan-odbiorcy"))
        odbiorca = Akcje(ustawienia, Uwierzytelnianie(ustawienia, self.zegar, self.zegar_unix), FalszywiSasiedzi(), wykonawca=self.wykonawca)
        self.dodaj("danaco-x.timer")
        tresc, podpis = self.uw.podpisz({"akcja": "wylacz-zadanie", "cel": {"jednostka": "danaco-x.timer"}, "tryb": "przygotuj"})
        with self.kontekst_czasu():
            opis = odbiorca.wykonaj_podpisane(tresc, podpis, "10.77.0.2")
        self.assertEqual(opis["opis"], "Wyłączyć zadanie danaco-x?")
        tresc, podpis = self.uw.podpisz({"akcja": "wylacz-zadanie", "cel": {"jednostka": "danaco-x.timer"}, "tryb": "wykonaj"})
        with self.kontekst_czasu():
            wynik = odbiorca.wykonaj_podpisane(tresc, podpis, "10.77.0.2")
        self.assertIn("zostało wyłączone", wynik["komunikat"])
        self.assertTrue(any("zlecenie=zlecenie:danaco-nexus" in t for _, t in self.wpisy))

    def test_zle_polecenie_podpisane_dla_zadania(self) -> None:
        ustawienia = ustawienia_probne(self.katalog, serwer="danaco-server", serwer_akcji="danaco-nexus", katalog_stanu=str(self.katalog / "stan-odbiorcy2"))
        odbiorca = Akcje(ustawienia, Uwierzytelnianie(ustawienia, self.zegar, self.zegar_unix), FalszywiSasiedzi(), wykonawca=self.wykonawca)
        tresc, podpis = self.uw.podpisz({"akcja": "wylacz-zadanie", "cel": {"jednostka": "x.service"}, "tryb": "wykonaj"})
        self.assertEqual(self.kod_bledu(odbiorca.wykonaj_podpisane, tresc, podpis, "10.77.0.2"), "zle-zadanie")


if __name__ == "__main__":
    unittest.main()
