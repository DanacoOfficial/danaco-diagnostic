import json
import unittest
from typing import Any
from unittest import mock

from danaco_diagnostic import akcje_zadan, poza_sandbox
from danaco_diagnostic.akcje import Akcje
from danaco_diagnostic.akcje.rejestr import REJESTR, ModulAkcji
from danaco_diagnostic.rdzen.opis_akcji import OpisAkcji
from danaco_diagnostic.uwierzytelnianie import BladAkcji, Uwierzytelnianie
from danaco_diagnostic.zbieracze import aktualizacje, kopie

from .podstawa import ustawienia_probne
from .test_akcje import FalszywiSasiedzi, PodstawaAkcji
from .test_zadania import TERAZ, blok, timer, usluga, znacznik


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
        return mock.patch("danaco_diagnostic.kontekst.Kontekst.teraz_unix", return_value=float(TERAZ.timestamp()))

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

    def test_zadanie_z_kosz_w_nazwie_ktore_nie_czysci_kosza_nie_dostaje_ostrzezenia_o_usuwaniu(self) -> None:
        # `danaco-kosze.timer` uzgadnia kosze z katalogami projektów: ostrzeżenie o usuwaniu wpisów dostaje tylko timer czyszczenia kosza.
        self.dodaj("danaco-kosze.timer")
        kosze = self.przygotuj_zadanie("uruchom-zadanie-teraz", "danaco-kosze.timer")
        self.assertEqual(kosze["ryzyko"], "niskie")
        self.assertFalse(any("usuwa na stałe" in o for o in kosze["ostrzezenia"]))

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
        with mock.patch.object(akcje_zadan, "LIMIT_OCZEKIWANIA_NA_WYNIK_S", 0.0):
            wynik = self.wykonaj_zadanie("uruchom-zadanie-teraz")
        self.assertEqual(wynik["komunikat"], "Zadanie danaco-x zostało uruchomione i trwa. Jego wynik pojawi się na stronie zadania po zakończeniu.")

    def test_system_nie_uruchomil_zadania(self) -> None:
        self.dodaj("danaco-x.timer")
        self.po_starcie = None
        token = self.przygotuj_zadanie("uruchom-zadanie-teraz")["token"]
        with mock.patch.object(akcje_zadan, "LIMIT_OCZEKIWANIA_NA_WYNIK_S", 0.0), self.kontekst_czasu(), self.assertRaises(Exception) as kontekst:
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


class TestModuluAkcjiZadan(PodstawaAkcjiZadan):
    """Zadania zaplanowane są modułem w protokole `ModulAkcji` (A03-08): opis to `OpisAkcji`, a odpowiedź dla okna składa `Akcje` w jednym miejscu."""

    def test_modul_jest_w_rejestrze_i_ogloszenia_trzy_akcje(self) -> None:
        self.assertIn(akcje_zadan, REJESTR)
        self.assertIsInstance(akcje_zadan, ModulAkcji)
        self.assertEqual(akcje_zadan.AKCJE, ("uruchom-zadanie-teraz", "wlacz-zadanie", "wylacz-zadanie"))
        self.assertEqual(akcje_zadan.AKCJE, akcje_zadan.AKCJE_ZADAN)

    def test_walidacja_celu_ma_wspolny_ksztalt_modulow_akcji(self) -> None:
        for akcja in akcje_zadan.AKCJE:
            with self.subTest(akcja=akcja):
                self.assertEqual(akcje_zadan.waliduj_cel(akcja, {"jednostka": "danaco-x.timer"}), {"jednostka": "danaco-x.timer"})
                for zly in ({}, None, {"jednostka": "danaco-x.service"}, {"jednostka": "danaco-x.timer", "x": 1}, "danaco-x.timer"):
                    with self.assertRaises(BladAkcji) as blad:
                        akcje_zadan.waliduj_cel(akcja, zly)
                    self.assertEqual(blad.exception.kod, "zle-zadanie")

    def test_przygotowanie_zwraca_opis_akcji_ze_szczegolami_w_krotkach(self) -> None:
        self.dodaj("danaco-x.timer")
        with self.kontekst_czasu():
            opis = akcje_zadan.przygotuj(self.akcje._kontekst(), self.u, "uruchom-zadanie-teraz", {"jednostka": "danaco-x.timer"})
        self.assertIsInstance(opis, OpisAkcji)
        self.assertEqual((opis.opis, opis.ryzyko, opis.odwracalne, opis.krytyczne), ("Uruchomić teraz zadanie danaco-x?", "niskie", "nie", None))
        self.assertEqual(opis.szczegoly[0], ("Zadanie", "danaco-x"))

    def test_krytyczne_wylaczenie_niesie_skutek_w_opisie_akcji(self) -> None:
        self.dodaj("danaco-kosz-czysc.timer")
        with self.kontekst_czasu():
            opis = akcje_zadan.przygotuj(self.akcje._kontekst(), self.u, "wylacz-zadanie", {"jednostka": "danaco-kosz-czysc.timer"})
        self.assertEqual((opis.ryzyko, opis.krytyczne), ("wysokie", akcje_zadan.SKUTEK_WYLACZENIA_KRYTYCZNEGO))
        self.assertTrue(opis.ostrzezenia[0].startswith("Obiekt krytyczny dla serwera. "))

    def test_nie_ma_juz_osobnej_reprezentacji_opisu_w_slowniku(self) -> None:
        self.assertFalse(hasattr(akcje_zadan, "_dane_przygotowania"))


class TestWspolnegoPoleceniaPozaPiaskownica(unittest.TestCase):
    """Trzy moduły uruchamiają polecenia poza piaskownicą (A03-19): wspólny początek ma jedno źródło, a dodatki każdego wariantu są jawne."""

    def test_warianty_maja_wspolny_poczatek_z_poza_sandbox(self) -> None:
        przedrostek = poza_sandbox.PRZEDROSTEK_URUCHOMIENIA_POZA_PIASKOWNICA
        self.assertEqual(przedrostek, ("systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--service-type=exec"))
        self.assertEqual(akcje_zadan.POLECENIE_POZA_PIASKOWNICA, przedrostek)
        self.assertEqual(kopie.POZA_SANDBOX, (*przedrostek, "-E", "LC_ALL=C"))
        self.assertEqual(aktualizacje.POZA_SANDBOX, kopie.POZA_SANDBOX)
        self.assertEqual(poza_sandbox.POLECENIE_POZA_SANDBOX[:len(przedrostek)], przedrostek)
        self.assertEqual(poza_sandbox.POLECENIE_POZA_SANDBOX[len(przedrostek):], ("--setenv=LC_ALL=C", "--description=danaco-diagnostic: zarzadzanie serwerem"))


if __name__ == "__main__":
    unittest.main()
