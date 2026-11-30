# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import threading
import unittest
from datetime import datetime, timezone
from typing import Any
from unittest import mock

from danaco_diagnostic import repair_preparers as rp
from danaco_diagnostic import repair_preparers_new_actions as nowe_akcje
from danaco_diagnostic import repair_queue as rq
from danaco_diagnostic import repair_verification as rv
from danaco_diagnostic import alert_mutes
from danaco_diagnostic.context import Kontekst, iso
from danaco_diagnostic.authentication import BladAkcji

from .base import LIMIT_AWARYJNY_S, PrzypadekZKatalogiem, ustawienia_probne
from .test_repair_queue import T0, plan, propozycja


class TestKontraktuSkutku(unittest.TestCase):
    def test_skutek_z_wyniku_przyjmuje_tylko_znane_wartosci(self) -> None:
        self.assertEqual([rv.skutek_z_wyniku({"skutek": s}) for s in rv.SKUTKI], ["ok", "czesciowo", "brak"])
        self.assertEqual([rv.skutek_z_wyniku(x) for x in ({}, None, {"skutek": "udalo-sie"}, {"skutek": None}, {"skutek": True})], [None] * 5)

    def test_wynik_zapisu_nie_udaje_sukcesu(self) -> None:
        self.assertEqual(rv.wynik_zapisu({"skutek": "brak"}), "blad:brak-skutku")
        self.assertEqual(rv.wynik_zapisu({"skutek": "czesciowo"}), "czesciowo")
        self.assertEqual(rv.wynik_zapisu({"skutek": "ok"}), "ok")
        self.assertEqual(rv.wynik_zapisu({"komunikat": "x"}), "ok")

    def test_wynik_odmowy(self) -> None:
        self.assertEqual(rv.wynik_odmowy("blad-wykonania"), "blad:blad-wykonania")
        self.assertEqual(rv.wynik_odmowy("cel-zmienil-sie"), "odmowa:cel-zmienil-sie")

    def test_skutek_z_liczb(self) -> None:
        self.assertEqual([rv.skutek_z_liczb(3, n) for n in (3, 4, 2, 1, 0)], ["ok", "ok", "czesciowo", "czesciowo", "brak"])
        self.assertEqual(rv.skutek_z_liczb(0, 0), "ok")

    def test_kontrola_i_wynik_weryfikacji_do_slownika(self) -> None:
        kontrola = rv.Kontrola("usługa", "active", "failed", False)
        self.assertEqual(kontrola.jako_slownik(), {"nazwa": "usługa", "oczekiwane": "active", "zaobserwowane": "failed", "ok": False})
        wynik = rv.WynikWeryfikacji(False, [kontrola], trwa=True)
        self.assertEqual(wynik.jako_slownik(), {"passed": False, "trwa": True, "checks": [kontrola.jako_slownik()]})


class TestRejestruWeryfikatorow(unittest.TestCase):
    def test_lista_akcji_kolejki_jest_rowna_liscie_weryfikatorow(self) -> None:
        self.assertEqual(set(rv.REJESTR_WERYFIKATOROW), set(rp.AKCJE_KOLEJKI) | set(nowe_akcje.AKCJE_KOLEJKI))

    def test_kazda_akcja_i_cofniecie_przygotowawcow_ma_weryfikator_a_okno(self) -> None:
        for akcja in set(rp.AKCJE_KOLEJKI) | set(nowe_akcje.AKCJE_KOLEJKI):
            with self.subTest(akcja=akcja):
                self.assertIn(akcja, rv.REJESTR_WERYFIKATOROW)
                self.assertIn(akcja, rv.OKNA_WERYFIKACJI)
                okno = rv.OKNA_WERYFIKACJI[akcja]
                self.assertLessEqual(okno.settle_s, okno.deadline_s)

    def test_okno_pozycji_z_planu_albo_okno_akcji_albo_domyslne(self) -> None:
        domyslne = rv.Okno(60.0, 180.0)
        self.assertEqual(rv.okno_pozycji("uruchom-usluge", {"verify": [{"settle_s": 60, "deadline_s": 180}, {"settle_s": 5, "deadline_s": 900}]}, domyslne), rv.Okno(60.0, 900.0))
        self.assertEqual(rv.okno_pozycji("restart-serwera", {}, domyslne), rv.OKNA_WERYFIKACJI["restart-serwera"])
        self.assertEqual(rv.okno_pozycji("nieznana", {}, domyslne), domyslne)
        self.assertEqual(rv.okno_pozycji("x", {"verify": [{"settle_s": 100, "deadline_s": 50}]}, domyslne), rv.Okno(100.0, 100.0))


class PodstawaWeryfikacji(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.u = ustawienia_probne(self.katalog, repair_queue={"enabled": True})
        self.polecenia: list[list[str]] = []
        self.odpowiedzi: dict[tuple[str, ...], tuple[int, str]] = {}
        self.teraz = T0

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        self.polecenia.append(argv)
        for prefiks, wynik in self.odpowiedzi.items():
            if tuple(argv[: len(prefiks)]) == prefiks:
                return wynik
        return 0, ""

    def kontekst(self) -> Kontekst:
        return Kontekst(self.u, {}, teraz=datetime.fromtimestamp(self.teraz, timezone.utc), wykonawca=self.wykonawca, proc=self.katalog / "proc")

    def przebieg(self, akcja: str, cel: dict[str, Any], **pola: Any) -> rv.Przebieg:
        return rv.Przebieg(akcja, "danaco-nexus", cel, T0, {}, "rep-1", rozpoczeto_unix=T0 - 3, **pola)

    def ocena(self, akcja: str, cel: dict[str, Any], uplynelo_s: float = 1000.0, **pola: Any) -> rv.WynikWeryfikacji:
        self.teraz = T0 + uplynelo_s
        return rv.uruchom(self.kontekst(), self.przebieg(akcja, cel, **pola), rv.Okno(0.0, 0.0))

    def alarmy(self, *identyfikatory: str, zebrano: bool = True) -> None:
        pamiec = alert_mutes.OstatnieAlarmy(zebrano=zebrano, alarmy={i: {"id": i} for i in identyfikatory})
        self.kontekst_poprzednia = {alert_mutes.KLUCZ_PAMIECI: pamiec}

    def kontrole(self, wynik: rv.WynikWeryfikacji) -> dict[str, tuple[str, bool]]:
        return {c.nazwa: (c.zaobserwowane, c.ok) for c in wynik.checks}


class TestCzasuWeryfikacji(PodstawaWeryfikacji):
    def rejestr(self, ok: bool = True) -> Any:
        return mock.patch.dict(rv.REJESTR_WERYFIKATOROW, {"akcja-probna": lambda k, p: rv.WynikWeryfikacji(ok, [rv.Kontrola("kontrola", "tak", "tak" if ok else "nie", ok)])})

    def uruchom(self, uplynelo_s: float, okno: rv.Okno) -> rv.WynikWeryfikacji:
        self.teraz = T0 + uplynelo_s
        return rv.uruchom(self.kontekst(), self.przebieg("akcja-probna", {}), okno)

    def test_passed_dopiero_po_czasie_ustalenia_wczesniej_trwa(self) -> None:
        with self.rejestr(True):
            wynik = self.uruchom(30, rv.Okno(60, 180))
            self.assertEqual((wynik.passed, wynik.trwa), (False, True))
            wynik = self.uruchom(60, rv.Okno(60, 180))
            self.assertEqual((wynik.passed, wynik.trwa), (True, False))

    def test_kontrola_ktora_nie_przechodzi_trwa_do_terminu_a_potem_jest_porazka(self) -> None:
        with self.rejestr(False):
            self.assertEqual([(w.passed, w.trwa) for w in (self.uruchom(10, rv.Okno(60, 180)), self.uruchom(179, rv.Okno(60, 180)), self.uruchom(180, rv.Okno(60, 180)))],
                             [(False, True), (False, True), (False, False)])

    def test_porazka_rozstrzygnieta_przez_weryfikator_konczy_weryfikacje_od_razu_a_zwykla_czeka_do_terminu(self) -> None:
        kontrola = rv.Kontrola("sesja kopii", "Success", "failed", False)
        finalna = {"akcja-probna": lambda k, p: rv.WynikWeryfikacji(False, [kontrola], finalny=True)}
        zwykla = {"akcja-probna": lambda k, p: rv.WynikWeryfikacji(False, [kontrola])}
        with mock.patch.dict(rv.REJESTR_WERYFIKATOROW, finalna):
            wynik = self.uruchom(10, rv.Okno(0, 7200))
            self.assertEqual((wynik.passed, wynik.trwa, [c.nazwa for c in wynik.checks]), (False, False, ["sesja kopii"]))
        with mock.patch.dict(rv.REJESTR_WERYFIKATOROW, zwykla):
            self.assertEqual((self.uruchom(10, rv.Okno(0, 7200)).trwa), True)

    def test_finalna_porazka_z_kontrola_dodatkowa_zostaje_finalna_a_finalny_sukces_nie_jest_porazka(self) -> None:
        kontrola = rv.Kontrola("sesja kopii", "Success", "failed", False)
        with mock.patch.dict(rv.REJESTR_WERYFIKATOROW, {"akcja-probna": lambda k, p: rv.WynikWeryfikacji(False, [kontrola], finalny=True)}), \
                mock.patch.dict(rv.DODATKOWE_KONTROLE, {"x": lambda k, p, par: [rv.Kontrola("dodatkowa", "ok", "ok", True)]}):
            self.teraz = T0 + 5
            wynik = rv.uruchom(self.kontekst(), self.przebieg("akcja-probna", {}, baza={"verify_extra": [{"id": "x"}]}), rv.Okno(0, 7200))
            self.assertEqual((wynik.passed, wynik.trwa, len(wynik.checks)), (False, False, 2))
        dobra = rv.Kontrola("sesja kopii", "Success", "Success", True)
        with mock.patch.dict(rv.REJESTR_WERYFIKATOROW, {"akcja-probna": lambda k, p: rv.WynikWeryfikacji(True, [dobra], finalny=True)}):
            self.assertTrue(self.uruchom(10, rv.Okno(0, 7200)).passed)

    def test_brak_weryfikatora_i_blad_odczytu_to_porazka_a_nie_sukces(self) -> None:
        wynik = rv.uruchom(self.kontekst(), self.przebieg("nie-ma-takiej", {}), rv.Okno(0, 0))
        self.assertEqual((wynik.passed, wynik.checks[0].nazwa), (False, "weryfikator"))
        for wyjatek in (OSError("brak"), BladAkcji("blad-wykonania", "Docker nie odpowiada"), ValueError("zły JSON")):
            with self.subTest(wyjatek=type(wyjatek).__name__), mock.patch.dict(rv.REJESTR_WERYFIKATOROW, {"akcja-probna": mock.Mock(side_effect=wyjatek)}):
                wynik = self.uruchom(500, rv.Okno(0, 100))
                self.assertEqual((wynik.passed, wynik.trwa, wynik.checks[0].nazwa), (False, False, "odczyt stanu"))

    def test_pusta_lista_kontroli_nie_jest_sukcesem(self) -> None:
        with mock.patch.dict(rv.REJESTR_WERYFIKATOROW, {"akcja-probna": lambda k, p: rv.WynikWeryfikacji(True, [])}):
            self.assertFalse(self.uruchom(500, rv.Okno(0, 100)).passed)


class TestWeryfikatorowUslug(PodstawaWeryfikacji):
    def show(self, **pola: str) -> None:
        wartosci = {"ActiveState": "active", "SubState": "running", "NRestarts": "2", "Result": "success", **pola}
        self.odpowiedzi[("systemctl", "show")] = (0, "\n".join(f"{k}={v}" for k, v in wartosci.items()) + "\n")

    def cel(self) -> dict[str, Any]:
        return {"jednostka": "danaco-x.service"}

    def test_start_i_restart_usluga_dziala_bez_wzrostu_restartow_i_alarm_zniknal(self) -> None:
        self.show()
        for akcja in ("uruchom-usluge", "restart-uslugi"):
            with self.subTest(akcja=akcja):
                self.teraz = T0 + 500
                przebieg = self.przebieg(akcja, self.cel(), baza={"NRestarts": 2, "alarm_id": "usluga:danaco-x.service:ostrzezenie"})
                k = self.kontekst()
                k.poprzednia[alert_mutes.KLUCZ_PAMIECI] = alert_mutes.OstatnieAlarmy(zebrano=True, alarmy={})
                wynik = rv.uruchom(k, przebieg, rv.Okno(60, 180))
                self.assertTrue(wynik.passed, wynik.checks)
                self.assertEqual(self.kontrole(wynik), {"ActiveState": ("active/running", True), "NRestarts": ("2", True), "Alarm": ("zniknął", True)})

    def test_porazki_start_nie_wstal_restarty_rosna_alarm_trwa(self) -> None:
        przebieg = self.przebieg("uruchom-usluge", self.cel(), baza={"NRestarts": 2, "alarm_id": "usluga:danaco-x.service:ostrzezenie"})
        self.teraz = T0 + 500
        self.show(ActiveState="failed", SubState="failed")
        self.assertEqual(self.kontrole(rv.uruchom(self.kontekst(), przebieg, rv.Okno(0, 1)))["ActiveState"], ("failed/failed", False))
        self.show(NRestarts="7")
        self.assertEqual(self.kontrole(rv.uruchom(self.kontekst(), przebieg, rv.Okno(0, 1)))["NRestarts"], ("7", False))
        k = self.kontekst()
        k.poprzednia[alert_mutes.KLUCZ_PAMIECI] = alert_mutes.OstatnieAlarmy(zebrano=True, alarmy={"usluga:danaco-x.service:ostrzezenie": {}})
        self.show()
        self.assertEqual(self.kontrole(rv.uruchom(k, przebieg, rv.Okno(0, 1)))["Alarm"], ("nadal jest na liście", False))
        self.assertEqual(self.kontrole(rv.uruchom(self.kontekst(), przebieg, rv.Okno(0, 1)))["Alarm"], ("brak próbki alarmów po naprawie", False))

    def test_bez_bazy_i_bez_alarmu_sprawdza_tylko_stan(self) -> None:
        self.show(NRestarts="9")
        wynik = self.ocena("uruchom-usluge", self.cel())
        self.assertEqual(set(self.kontrole(wynik)), {"ActiveState"})
        self.assertTrue(wynik.passed)

    def test_zatrzymanie_inactive_albo_failed_ok_active_to_porazka(self) -> None:
        self.show(ActiveState="inactive", SubState="dead")
        self.assertTrue(self.ocena("zatrzymaj-usluge", self.cel()).passed)
        self.show(ActiveState="failed", SubState="failed")
        self.assertTrue(self.ocena("zatrzymaj-usluge", self.cel()).passed)
        self.show()
        self.assertFalse(self.ocena("zatrzymaj-usluge", self.cel()).passed)
        self.show(ActiveState="inactive", NRestarts="5")
        wynik = self.ocena("zatrzymaj-usluge", self.cel(), baza={"NRestarts": 2})
        self.assertEqual(self.kontrole(wynik)["NRestarts"], ("5", False))

    def test_baza_restartow_uslugi(self) -> None:
        self.show(NRestarts="4")
        self.assertEqual(rv.zbierz_baze(self.kontekst(), "uruchom-usluge", self.cel()), {"NRestarts": 4})
        self.show(NRestarts="")
        self.assertEqual(rv.zbierz_baze(self.kontekst(), "restart-uslugi", self.cel()), {"NRestarts": None})
        self.assertEqual(rv.zbierz_baze(self.kontekst(), "akcja-bez-bazy", self.cel()), {})
        self.odpowiedzi[("systemctl", "show")] = (1, "")
        self.assertEqual(rv.zbierz_baze(self.kontekst(), "uruchom-usluge", self.cel()), {}, "błąd odczytu bazy nie przerywa naprawy")


class TestWeryfikatorowZadan(PodstawaWeryfikacji):
    CEL = {"jednostka": "danaco-x.timer"}

    def zadanie(self, **pola: Any) -> Any:
        z = {"zadanie": "danaco-x.timer", "dziala_teraz": False, "wynik": "sukces", "zakonczono": iso(T0 + 10), "wlaczone": True, "autostart": True, "nastepne": iso(T0 + 3600), **pola}
        return mock.patch("danaco_diagnostic.tasks.jedno", return_value=z)

    def test_zadanie_zakonczone_sukcesem_po_zatwierdzeniu_naprawy(self) -> None:
        with self.zadanie():
            wynik = self.ocena("uruchom-zadanie-teraz", self.CEL, baza={"alarm_id": None})
        self.assertTrue(wynik.passed)
        self.assertEqual(self.kontrole(wynik)["Wynik zadania"], ("sukces", True))

    def test_zadanie_trwa_albo_zakonczylo_sie_przed_naprawa_albo_bledem(self) -> None:
        with self.zadanie(dziala_teraz=True):
            wynik = self.ocena("uruchom-zadanie-teraz", self.CEL)
            self.assertEqual((wynik.passed, self.kontrole(wynik)["Zadanie"][0]), (False, "trwa"))
        with self.zadanie(zakonczono=iso(T0 - 3600)):
            self.assertFalse(self.ocena("uruchom-zadanie-teraz", self.CEL).passed)
        with self.zadanie(wynik="blad"):
            self.assertEqual(self.kontrole(self.ocena("uruchom-zadanie-teraz", self.CEL))["Wynik zadania"], ("blad", False))
        with mock.patch("danaco_diagnostic.tasks.jedno", return_value=None):
            self.assertFalse(self.ocena("uruchom-zadanie-teraz", self.CEL).passed)

    def test_zadanie_skonczone_w_trakcie_wykonania_akcji_nadal_liczy_sie(self) -> None:
        # Koniec zadania wypada przed „końcem akcji” (żądanie czekało do 6 s), ale po zatwierdzeniu.
        with self.zadanie(zakonczono=iso(T0 - 2)):
            self.assertTrue(self.ocena("uruchom-zadanie-teraz", self.CEL).passed)

    def test_wlaczenie_i_wylaczenie_zadania(self) -> None:
        with self.zadanie():
            self.assertTrue(self.ocena("wlacz-zadanie", self.CEL).passed)
            self.assertFalse(self.ocena("wylacz-zadanie", self.CEL).passed)
        with self.zadanie(wlaczone=False, autostart=False, nastepne=None):
            self.assertTrue(self.ocena("wylacz-zadanie", self.CEL).passed)
            self.assertEqual(self.kontrole(self.ocena("wlacz-zadanie", self.CEL))["Następne uruchomienie"], ("brak", False))


class TestWeryfikatorowKontenerow(PodstawaWeryfikacji):
    CEL = {"kontener": "app-1"}

    def kontener(self, dziala: bool = True, zdrowie: str | None = None, restarty: int = 0, status: str | None = None) -> Any:
        stan: dict[str, Any] = {"Running": dziala, "Status": status or ("running" if dziala else "exited")}
        if zdrowie:
            stan["Health"] = {"Status": zdrowie}
        return mock.patch("danaco_diagnostic.containers_actions._inspekcja", return_value={"State": stan, "RestartCount": restarty})

    def test_start_z_kontrola_zdrowia_wymaga_healthy(self) -> None:
        with self.kontener(zdrowie="healthy"):
            self.assertTrue(self.ocena("uruchom-kontener", self.CEL).passed)
        for zdrowie in ("unhealthy", "starting"):
            with self.subTest(zdrowie=zdrowie), self.kontener(zdrowie=zdrowie):
                wynik = self.ocena("restartuj-kontener", self.CEL)
                self.assertEqual((wynik.passed, self.kontrole(wynik)["Zdrowie kontenera"]), (False, (zdrowie, False)))

    def test_start_bez_kontroli_zdrowia_wymaga_braku_wzrostu_restartow(self) -> None:
        with self.kontener(restarty=3):
            self.assertTrue(self.ocena("uruchom-kontener", self.CEL, baza={"RestartCount": 3}).passed)
            wynik = self.ocena("uruchom-kontener", self.CEL, baza={"RestartCount": 1})
            self.assertEqual(self.kontrole(wynik)["Restarty kontenera"], ("3", False))
        with self.kontener(dziala=False):
            self.assertEqual(self.kontrole(self.ocena("restartuj-kontener", self.CEL))["Stan kontenera"], ("exited", False))

    def test_zatrzymanie_kontenera(self) -> None:
        with self.kontener(dziala=False, restarty=2):
            self.assertTrue(self.ocena("zatrzymaj-kontener", self.CEL, baza={"RestartCount": 2}).passed)
            self.assertFalse(self.ocena("zatrzymaj-kontener", self.CEL, baza={"RestartCount": 0}).passed)
        with self.kontener(dziala=True, status="restarting"):
            self.assertEqual(self.kontrole(self.ocena("zatrzymaj-kontener", self.CEL))["Stan kontenera"], ("restarting", False))

    def test_baza_licznika_restartow_kontenera(self) -> None:
        with self.kontener(restarty=7):
            self.assertEqual(rv.zbierz_baze(self.kontekst(), "uruchom-kontener", self.CEL), {"RestartCount": 7})
        with mock.patch("danaco_diagnostic.containers_actions._inspekcja", side_effect=BladAkcji("blad-wykonania", "Docker")):
            self.assertEqual(rv.zbierz_baze(self.kontekst(), "uruchom-kontener", self.CEL), {})


class TestWeryfikatorowSystemowych(PodstawaWeryfikacji):
    def test_pozostalosci_zakonczone_gdy_nie_ma_grup_do_zakonczenia(self) -> None:
        with mock.patch("danaco_diagnostic.directory_check.szczegoly", return_value={"grupy": [{"pozostalosc": True, "mozna_zakonczyc": False}, {"pozostalosc": False, "mozna_zakonczyc": True}]}):
            self.assertTrue(self.ocena("zakoncz-pozostalosci", {"wszystkie": True}).passed)
        with mock.patch("danaco_diagnostic.directory_check.szczegoly", return_value={"grupy": [{"pozostalosc": True, "mozna_zakonczyc": True}]}):
            wynik = self.ocena("zakoncz-pozostalosci", {"wszystkie": True})
            self.assertEqual((wynik.passed, self.kontrole(wynik)["Pozostałości po sesjach"][0]), (False, "1 grup"))

    def test_polaczenia_wszystkie_wybrane_dzialaja(self) -> None:
        ok = {"nazwa": "Tunel danaco-vrack", "stan": "ok", "wynik": "działa"}
        zle = {"nazwa": "Tunel danaco-vrack", "stan": "krytyczne", "wynik": "brak uzgodnienia"}
        with mock.patch("danaco_diagnostic.connections.testuj", return_value=[ok]) as testuj, mock.patch.object(rv, "FABRYKA_SOND", lambda k: "sondy"):
            self.assertTrue(self.ocena("napraw-polaczenia", {"polaczenie": "tunel"}).passed)
            self.assertEqual(testuj.call_args.args[1:], ("sondy", "tunel"))
        with mock.patch("danaco_diagnostic.connections.testuj", return_value=[zle]), mock.patch.object(rv, "FABRYKA_SOND", lambda k: "sondy"):
            wynik = self.ocena("napraw-polaczenia", {"polaczenie": "tunel"})
            self.assertEqual(self.kontrole(wynik), {"Tunel danaco-vrack": ("brak uzgodnienia", False)})
        with mock.patch("danaco_diagnostic.connections.testuj", return_value=[]), mock.patch.object(rv, "FABRYKA_SOND", lambda k: "sondy"):
            self.assertFalse(self.ocena("napraw-polaczenia", {"polaczenie": "tunel"}).passed)

    def test_aktualizacje_zadanie_trwa_albo_bledne_albo_pakiety_nadal_czekaja(self) -> None:
        zadanie = {"stan": "gotowe", "rodzaj": "bezpieczenstwa", "start": iso(T0 + 1), "przyczyna": None}
        self.odpowiedzi[("systemctl", "list-units")] = (0, "ssh.service loaded active running SSH\ndanaco-x.service loaded active running X\n")
        self.odpowiedzi[("dpkg",)] = (0, "")
        baza = {"aktywne_uslugi": ["ssh.service", "danaco-x.service"]}
        with mock.patch("danaco_diagnostic.updates.zadanie", return_value=zadanie), \
                mock.patch("danaco_diagnostic.updates.zmierz_pakiety", return_value={"liczby": {"bezpieczenstwa": 0}}):
            wynik = self.ocena("aktualizuj-bezpieczenstwa", {}, baza=baza)
            self.assertTrue(wynik.passed, wynik.checks)
            self.assertEqual(set(self.kontrole(wynik)), {"Zadanie instalacji", "Poprawki bezpieczeństwa", "dpkg --audit", "Usługi aktywne przed instalacją"})
        with mock.patch("danaco_diagnostic.updates.zadanie", return_value={**zadanie, "stan": "trwa"}):
            self.assertEqual(self.kontrole(self.ocena("aktualizuj-bezpieczenstwa", {}))["Zadanie instalacji"], ("trwa", False))
        with mock.patch("danaco_diagnostic.updates.zadanie", return_value={**zadanie, "stan": "blad", "przyczyna": "Instalacja zakończyła się błędem (kod 100)."}):
            wynik = self.ocena("aktualizuj-bezpieczenstwa", {})
            self.assertEqual(set(self.kontrole(wynik)), {"Zadanie instalacji"})
            self.assertIn("kod 100", self.kontrole(wynik)["Zadanie instalacji"][0])
        with mock.patch("danaco_diagnostic.updates.zadanie", return_value={**zadanie, "start": iso(T0 - 7200)}):
            self.assertFalse(self.ocena("aktualizuj-bezpieczenstwa", {}).passed, "zadanie sprzed naprawy nie jest jej wynikiem")
        with mock.patch("danaco_diagnostic.updates.zadanie", return_value=zadanie), mock.patch("danaco_diagnostic.updates.zmierz_pakiety", return_value={"liczby": {"bezpieczenstwa": 2}}):
            self.assertEqual(self.kontrole(self.ocena("aktualizuj-bezpieczenstwa", {}, baza=baza))["Poprawki bezpieczeństwa"], ("2", False))

    def test_aktualizacje_dpkg_audit_i_zatrzymana_usluga_to_porazka(self) -> None:
        zadanie = {"stan": "gotowe", "rodzaj": "bezpieczenstwa", "start": iso(T0 + 1), "przyczyna": None}
        self.odpowiedzi[("systemctl", "list-units")] = (0, "ssh.service loaded active running SSH\n")
        self.odpowiedzi[("dpkg",)] = (0, "The following packages are only half configured: x\n")
        with mock.patch("danaco_diagnostic.updates.zadanie", return_value=zadanie), mock.patch("danaco_diagnostic.updates.zmierz_pakiety", return_value={"liczby": {"bezpieczenstwa": 0}}):
            wynik = self.ocena("aktualizuj-bezpieczenstwa", {}, baza={"aktywne_uslugi": ["ssh.service", "danaco-x.service"]})
        kontrole = self.kontrole(wynik)
        self.assertEqual((kontrole["dpkg --audit"][1], kontrole["Usługi aktywne przed instalacją"]), (False, ("nie działają: danaco-x.service", False)))

    def test_baza_aktualnych_uslug_przed_instalacja(self) -> None:
        self.odpowiedzi[("systemctl", "list-units")] = (0, "b.service loaded active running B\na.service loaded active running A\n")
        self.assertEqual(rv.zbierz_baze(self.kontekst(), "aktualizuj-bezpieczenstwa", {}), {"aktywne_uslugi": ["a.service", "b.service"]})

    def stat(self, btime: int) -> None:
        (self.katalog / "proc").mkdir(exist_ok=True)
        (self.katalog / "proc" / "stat").write_text(f"cpu  1 2 3\nbtime {btime}\nprocesses 5\n", encoding="ascii")

    def test_restart_serwera_wymaga_rozruchu_po_naprawie_koniec_potrzeby_restartu_i_braku_alarmow(self) -> None:
        self.stat(int(T0) + 120)
        self.teraz = T0 + 700
        k = self.kontekst()
        k.poprzednia[alert_mutes.KLUCZ_PAMIECI] = alert_mutes.OstatnieAlarmy(zebrano=True, alarmy={})
        with mock.patch("danaco_diagnostic.updates.restart", return_value={"potrzebny": False}):
            wynik = rv.uruchom(k, self.przebieg("restart-serwera", {}), rv.Okno(600, 1800))
        self.assertTrue(wynik.passed, wynik.checks)
        self.assertEqual(self.kontrole(wynik)["Usługi krytyczne"], ("brak", True))

    def test_restart_serwera_porazki(self) -> None:
        self.stat(int(T0) - 5000)
        self.teraz = T0 + 700
        wynik = rv.uruchom(self.kontekst(), self.przebieg("restart-serwera", {}), rv.Okno(0, 0))
        self.assertEqual((wynik.passed, set(self.kontrole(wynik))), (False, {"Restart wykonany"}))
        self.stat(int(T0) + 60)
        k = self.kontekst()
        k.poprzednia[alert_mutes.KLUCZ_PAMIECI] = alert_mutes.OstatnieAlarmy(zebrano=True, alarmy={"usluga:db.service:krytyczny": {}, "usluga:x.service:ostrzezenie": {}})
        with mock.patch("danaco_diagnostic.updates.restart", return_value={"potrzebny": True}):
            wynik = rv.uruchom(k, self.przebieg("restart-serwera", {}), rv.Okno(0, 0))
        self.assertEqual(self.kontrole(wynik), {"Restart wykonany": (iso(T0 + 60), True), "Restart po aktualizacji": ("nadal potrzebny", False), "Usługi krytyczne": ("1 alarmów", False)})
        k.poprzednia[alert_mutes.KLUCZ_PAMIECI] = alert_mutes.OstatnieAlarmy(zebrano=False)
        with mock.patch("danaco_diagnostic.updates.restart", return_value={"potrzebny": False}):
            wynik = rv.uruchom(k, self.przebieg("restart-serwera", {}), rv.Okno(0, 0))
        self.assertEqual(self.kontrole(wynik)["Usługi krytyczne"][1], False)
        (self.katalog / "proc" / "stat").write_text("brak btime\n", encoding="ascii")
        self.assertIsNone(rv._czas_rozruchu(self.kontekst()))

    def maszyny(self, *maszyny: dict[str, Any]) -> Any:
        return mock.patch("danaco_diagnostic.vms.zbierz", return_value={"dostepne": True, "strefy": [{"strefa": "linux", "maszyny": list(maszyny)}]})

    def test_zatrzymanie_maszyny_gniazdo_wolne_bez_sesji(self) -> None:
        cel = {"strefa": "linux", "gniazdo": 1}
        with self.maszyny({"gniazdo": 1, "stan": "zatrzymana", "sesja": None}):
            self.assertTrue(self.ocena("zatrzymaj-maszyne", cel).passed)
        with self.maszyny({"gniazdo": 1, "stan": "dziala", "sesja": "zadanie-1"}):
            self.assertEqual(self.kontrole(self.ocena("zatrzymaj-maszyne", cel))["Gniazdo maszyny"], ("dziala, sesja zadanie-1", False))
        with self.maszyny({"gniazdo": 2, "stan": "zatrzymana", "sesja": None}):
            self.assertFalse(self.ocena("zatrzymaj-maszyne", cel).passed)
        with mock.patch("danaco_diagnostic.vms.zbierz", return_value={"dostepne": False, "strefy": []}):
            self.assertFalse(self.ocena("zatrzymaj-maszyne", cel).passed)

    def test_uruchomienie_maszyny_wymaga_dzialajacej_maszyny_ze_strefy_uruchomionej_stad(self) -> None:
        with self.maszyny({"gniazdo": 1, "stan": "dziala", "uruchomiona_stad": True}):
            self.assertTrue(self.ocena("uruchom-maszyne", {"strefa": "linux"}).passed)
        with self.maszyny({"gniazdo": 1, "stan": "dziala", "uruchomiona_stad": False}, {"gniazdo": 2, "stan": "zatrzymana", "uruchomiona_stad": True}):
            self.assertFalse(self.ocena("uruchom-maszyne", {"strefa": "linux"}).passed)


class PodstawaPozycjiWeryfikacji(PodstawaWeryfikacji):
    def pozycja_w_toku(self, **pola: Any) -> dict[str, Any]:
        domyslne = {"plan": plan(verify=[{"name": "ActiveState", "expected": "active", "settle_s": 60, "deadline_s": 180}]), "alarm_id": None}
        (p,) = rq.uzgodnij(self.u, [propozycja(**{**domyslne, **pola})], {"service_start"}, T0).nowe
        rq.zatwierdz(self.u, p["id"], p["server"], p["action"], p["target"], "t", "single", T0 + 1, "z")
        return rq.uruchomiona(self.u, p["id"], "Usługa uruchomiona.", "ok", T0 + 2, {"NRestarts": 2})

    def show(self, **pola: str) -> None:
        wartosci = {"ActiveState": "active", "SubState": "running", "NRestarts": "2", "Result": "success", **pola}
        self.odpowiedzi[("systemctl", "show")] = (0, "\n".join(f"{k}={v}" for k, v in wartosci.items()) + "\n")


class TestSprawdzaniaPozycji(PodstawaPozycjiWeryfikacji):
    def test_przebieg_z_pozycji_ma_baze_alarm_i_chwile_zatwierdzenia(self) -> None:
        p = self.pozycja_w_toku(alarm_id="usluga:danaco-x.service:ostrzezenie")
        przebieg = rv.przebieg_z_pozycji(p)
        self.assertEqual((przebieg.akcja, przebieg.cel, przebieg.kolejka, przebieg.start_unix, przebieg.rozpoczeto_unix), ("uruchom-usluge", {"jednostka": "danaco-x.service"}, p["id"], T0 + 2, T0 + 1))
        self.assertEqual(przebieg.baza, {"NRestarts": 2, "alarm_id": "usluga:danaco-x.service:ostrzezenie"})
        self.assertEqual(przebieg.wynik, {"komunikat": "Usługa uruchomiona.", "skutek": "ok"})

    def test_pozycja_przechodzi_trwa_potem_verified_po_czasie_ustalenia(self) -> None:
        p = self.pozycja_w_toku()
        self.show()
        self.teraz = T0 + 30
        self.assertEqual(rv.sprawdz_pozycje(self.u, self.kontekst(), p), "trwa")
        w_toku = rq.pozycja(self.u, p["id"])
        self.assertEqual((w_toku["state"], w_toku["run"]["checks"][0]["nazwa"]), ("running", "ActiveState"))
        self.assertEqual(w_toku["run"]["last_check_at"], iso(T0 + 30))
        self.teraz = T0 + 70
        self.assertEqual(rv.sprawdz_pozycje(self.u, self.kontekst(), w_toku), "verified")
        self.assertEqual(rq.pozycja(self.u, p["id"])["state"], "verified")

    def test_pozycja_konczy_sie_failed_z_przyczyna_po_terminie(self) -> None:
        p = self.pozycja_w_toku()
        self.show(ActiveState="failed", SubState="failed")
        self.teraz = T0 + 100
        self.assertEqual(rv.sprawdz_pozycje(self.u, self.kontekst(), p), "trwa")
        self.teraz = T0 + 2 + 180
        self.assertEqual(rv.sprawdz_pozycje(self.u, self.kontekst(), p), "failed")
        po = rq.pozycja(self.u, p["id"])
        self.assertEqual(po["state"], "failed")
        self.assertIn("ActiveState: oczekiwano „active”, jest „failed/failed”", po["run"]["failure"])

    def test_komunikat_porazki_wymienia_niezgodne_kontrole(self) -> None:
        kontrole = [rv.Kontrola("a", "1", "1", True), rv.Kontrola("b", "2", "3", False), rv.Kontrola("c", "x", "y", False)]
        self.assertEqual(rv.komunikat_porazki(kontrole), "b: oczekiwano „2”, jest „3”; c: oczekiwano „x”, jest „y”")
        self.assertEqual(rv.komunikat_porazki([rv.Kontrola("a", "1", "1", True)]), "Kontrole skutku nie zostały ocenione.")


class TestWatkaWeryfikacji(PodstawaPozycjiWeryfikacji):
    def watek(self, **ustawienia: Any) -> rv.WatekWeryfikacji:
        return rv.WatekWeryfikacji(lambda: self.u, self.kontekst, threading.Event(), co_ile_s=0.01)

    def test_krok_ocenia_tylko_pozycje_running_i_wznawia_po_restarcie_uslugi(self) -> None:
        p = self.pozycja_w_toku()
        self.show()
        self.teraz = T0 + 100
        po_restarcie = self.watek()  # nowy obiekt, bez pamięci poprzedniego wykonania: stan jest w pliku kolejki
        self.assertEqual(po_restarcie.krok(), 1)
        self.assertEqual(rq.pozycja(self.u, p["id"])["state"], "verified")
        self.assertEqual(po_restarcie.krok(), 0)

    def test_wylaczona_kolejka_nie_ocenia_pozycji(self) -> None:
        self.pozycja_w_toku()
        self.u = ustawienia_probne(self.katalog, repair_queue={"enabled": False})
        self.assertEqual(self.watek().krok(), 0)

    def test_blad_oceny_jednej_pozycji_nie_wstrzymuje_pozostalych(self) -> None:
        self.pozycja_w_toku()
        self.show()
        self.teraz = T0 + 100
        with mock.patch.object(rv, "sprawdz_pozycje", side_effect=[RuntimeError("zepsuty odczyt"), "verified"]) as ocena:
            watek = self.watek()
            self.assertEqual(watek.krok(), 0)
            self.assertEqual(watek.krok(), 1)
        self.assertEqual(ocena.call_count, 2)

    def test_petla_konczy_sie_po_zatrzymaniu(self) -> None:
        zatrzymanie = threading.Event()
        watek = rv.WatekWeryfikacji(lambda: self.u, self.kontekst, zatrzymanie, co_ile_s=0.01)
        watki = threading.Thread(target=watek.petla, daemon=True)
        watki.start()
        zatrzymanie.set()
        watki.join(LIMIT_AWARYJNY_S)
        self.assertFalse(watki.is_alive())


if __name__ == "__main__":
    unittest.main()
