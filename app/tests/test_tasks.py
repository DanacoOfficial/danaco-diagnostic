# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import json
import unittest
from datetime import datetime, timezone
from typing import Any

from danaco_diagnostic import units, tasks
from danaco_diagnostic.context import BladPolecenia

from .base import PrzypadekZKatalogiem

TERAZ = datetime(2026, 10, 7, 12, 0, 0, tzinfo=timezone.utc)
TERAZ_UNIX = int(TERAZ.timestamp())


def znacznik(sekundy_temu: float) -> str:
    return f"@{int(TERAZ_UNIX - sekundy_temu)}"


def timer(nazwa: str, **pola: Any) -> dict[str, Any]:
    wartosci: dict[str, Any] = {
        "Id": nazwa, "Description": f"Timer {nazwa}", "LoadState": "loaded", "ActiveState": "active", "SubState": "waiting", "UnitFileState": "enabled",
        "FragmentPath": f"/etc/systemd/system/{nazwa}", "Unit": nazwa.replace(".timer", ".service"),
        "TimersCalendar": ["{ OnCalendar=*-*-* 21:45:00 ; next_elapse=@1791409500 }"], "TimersMonotonic": [],
        "NextElapseUSecRealtime": znacznik(-3600), "LastTriggerUSec": znacznik(7200), "ActiveEnterTimestamp": znacznik(86400 * 5),
        "RandomizedDelayUSec": "0", "AccuracyUSec": "1min",
    }
    wartosci.update(pola)
    return wartosci


def usluga(nazwa: str, **pola: Any) -> dict[str, Any]:
    wartosci: dict[str, Any] = {
        "Id": nazwa, "Description": f"Zadanie {nazwa}", "LoadState": "loaded", "ActiveState": "inactive", "SubState": "dead", "Result": "success",
        "Type": "oneshot", "RemainAfterExit": "no", "ExecMainCode": "1", "ExecMainStatus": "0", "ExecMainStartTimestamp": znacznik(7200),
        "ExecMainExitTimestamp": znacznik(7190), "InactiveExitTimestamp": znacznik(7200), "InactiveEnterTimestamp": znacznik(7190),
    }
    wartosci.update(pola)
    return wartosci


def usluga_sprzed(nazwa: str, sekund: float, **pola: Any) -> dict[str, Any]:
    """Usługa, której ostatni przebieg zakończył się `sekund` temu (zgodnie z ostatnim wyzwoleniem jej timera)."""
    return usluga(nazwa, ExecMainStartTimestamp=znacznik(sekund), ExecMainExitTimestamp=znacznik(sekund - 10), InactiveExitTimestamp=znacznik(sekund),
                  InactiveEnterTimestamp=znacznik(sekund - 10), **pola)


def blok(w: dict[str, Any]) -> str:
    wiersze = []
    for klucz, wartosc in w.items():
        if isinstance(wartosc, list):
            wiersze += [f"{klucz}={x}" for x in wartosc]
        else:
            wiersze.append(f"{klucz}={wartosc}")
    return "\n".join(wiersze) + "\n"


class PodstawaZadan(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.timery: list[dict[str, Any]] = []
        self.uslugi: list[dict[str, Any]] = []
        self.pliki: list[dict[str, str]] = []
        self.list_timers: list[dict[str, Any]] | None = []
        self.bledy: set[str] = set()
        self.polecenia: list[list[str]] = []

    def wykonawca(self, argv: list[str], czas_s: float) -> tuple[int, str]:
        self.polecenia.append(argv)
        if argv[:2] == ["systemctl", "list-units"]:
            return (1, "") if "list-units" in self.bledy else (0, json.dumps([{"unit": t["Id"], "load": t["LoadState"], "active": t["ActiveState"], "sub": t["SubState"], "description": ""} for t in self.timery]))
        if argv[:2] == ["systemctl", "list-unit-files"]:
            return 0, json.dumps(self.pliki)
        if argv[:2] == ["systemctl", "list-timers"]:
            return (1, "") if self.list_timers is None else (0, json.dumps(self.list_timers))
        if argv[:2] == ["systemctl", "show"]:
            if "show" in self.bledy:
                return 1, ""
            nazwy = argv[argv.index("-p") + 2:]
            zrodlo = {j["Id"]: j for j in [*self.timery, *self.uslugi]}
            return 0, "\n".join(blok(zrodlo.get(n, {"Id": n, "LoadState": "not-found"})) for n in nazwy)
        raise AssertionError(argv)

    def zbierz(self, **pola: Any) -> dict[str, Any]:
        k = self.kontekst(wykonawca=self.wykonawca, teraz=TERAZ, **pola)
        return tasks.zbierz(k, strefa_serwera="Etc/UTC")

    def jedno(self, nazwa: str) -> dict[str, Any]:
        z = {x["zadanie"]: x for x in self.zbierz()["lista"]}
        return z[nazwa]


class TestOdczytuZadan(PodstawaZadan):
    def test_udany_przebieg(self) -> None:
        self.timery = [timer("danaco-x.timer")]
        self.uslugi = [usluga("danaco-x.service")]
        sekcja = self.zbierz()
        self.assertTrue(sekcja["dostepne"])
        self.assertEqual((sekcja["z_bledem"], sekcja["zalegle"]), (0, 0))
        z = sekcja["lista"][0]
        self.assertEqual(z["zadanie"], "danaco-x.timer")
        self.assertEqual(z["usluga"], "danaco-x.service")
        self.assertEqual(z["opis"], "Zadanie danaco-x.service")
        self.assertEqual(z["grupa"], "danaco")
        self.assertEqual(z["harmonogram"], "codziennie o 21:45 UTC (23:45 w Polsce)")
        self.assertTrue(z["wlaczone"])
        self.assertTrue(z["autostart"])
        self.assertEqual(z["wynik"], "sukces")
        self.assertEqual(z["uruchomiono"], "2026-10-07T10:00:00Z")
        self.assertEqual(z["zakonczono"], "2026-10-07T10:00:10Z")
        self.assertEqual(z["czas_trwania_s"], 10)
        self.assertEqual(z["ostatnie"], "2026-10-07T10:00:00Z")
        self.assertEqual(z["nastepne"], "2026-10-07T13:00:00Z")
        self.assertIsNone(z["kod_wyjscia"])
        self.assertFalse(z["dziala_teraz"])
        self.assertTrue(z["uruchom_mozliwe"])
        self.assertFalse(z["zalegle"])
        self.assertEqual(z["okres_s"], 86400)

    def test_sciezki_plikow_timera_i_uslugi(self) -> None:
        self.timery = [timer("danaco-x.timer"), timer("danaco-bez.timer", FragmentPath="")]
        self.uslugi = [usluga("danaco-x.service", FragmentPath="/usr/lib/systemd/system/danaco-x.service")]
        z = {x["zadanie"]: x for x in self.zbierz()["lista"]}
        self.assertEqual((z["danaco-x.timer"]["sciezka_timera"], z["danaco-x.timer"]["sciezka_uslugi"]),
                         ("/etc/systemd/system/danaco-x.timer", "/usr/lib/systemd/system/danaco-x.service"))
        self.assertEqual((z["danaco-bez.timer"]["sciezka_timera"], z["danaco-bez.timer"]["sciezka_uslugi"]), (None, None))

    def test_przebieg_z_kodem_bledu(self) -> None:
        self.timery = [timer("danaco-x.timer")]
        self.uslugi = [usluga("danaco-x.service", ActiveState="failed", SubState="failed", Result="exit-code", ExecMainStatus="2")]
        sekcja = self.zbierz()
        z = sekcja["lista"][0]
        self.assertEqual(z["wynik"], "blad")
        self.assertEqual(z["kod_wyjscia"], 2)
        self.assertEqual(z["wynik_systemd"], "exit-code")
        self.assertEqual(z["komunikat"], "program zadania zakończył pracę z błędem (kod wyjścia 2)")
        self.assertEqual(sekcja["z_bledem"], 1)

    def test_pominiecie_przez_exec_condition_nie_jest_bledem(self) -> None:
        """Usługa z `ExecCondition=` zwracającym 1 kończy się wynikiem `exec-condition` i stanem inactive: systemd ją pominął, nic się nie zepsuło."""
        self.timery = [timer("danaco-x.timer")]
        self.uslugi = [usluga("danaco-x.service", ActiveState="inactive", SubState="dead", Result="exec-condition", ExecMainStatus="1")]
        sekcja = self.zbierz()
        z = sekcja["lista"][0]
        self.assertEqual((z["wynik"], z["kod_wyjscia"], z["komunikat"]), ("sukces", None, None))
        self.assertEqual(sekcja["z_bledem"], 0)

    def test_przebieg_przerwany_sygnalem(self) -> None:
        self.timery = [timer("danaco-x.timer")]
        self.uslugi = [usluga("danaco-x.service", ActiveState="failed", SubState="failed", Result="signal", ExecMainCode="2", ExecMainStatus="9")]
        z = self.zbierz()["lista"][0]
        self.assertEqual((z["wynik"], z["sygnal"], z["kod_wyjscia"]), ("blad", 9, None))
        self.assertIn("sygnał 9, SIGKILL", z["komunikat"])

    def test_przekroczony_czas_i_nieznany_wynik(self) -> None:
        self.timery = [timer("danaco-x.timer"), timer("danaco-y.timer")]
        self.uslugi = [
            usluga("danaco-x.service", ActiveState="failed", SubState="failed", Result="timeout"),
            usluga("danaco-y.service", ActiveState="failed", SubState="failed", Result="cos-nowego"),
        ]
        po_nazwie = {z["zadanie"]: z for z in self.zbierz()["lista"]}
        self.assertIn("limit czasu", po_nazwie["danaco-x.timer"]["komunikat"])
        self.assertEqual(po_nazwie["danaco-y.timer"]["komunikat"], "program zadania zakończył pracę z błędem")

    def test_zadanie_trwa_teraz(self) -> None:
        self.timery = [timer("danaco-x.timer")]
        self.uslugi = [usluga(
            "danaco-x.service", ActiveState="activating", SubState="start", InactiveExitTimestamp=znacznik(30), InactiveEnterTimestamp=znacznik(7190),
            ExecMainStartTimestamp=znacznik(30), ExecMainExitTimestamp="@0",
        )]
        z = self.zbierz()["lista"][0]
        self.assertEqual(z["wynik"], "trwa")
        self.assertTrue(z["dziala_teraz"])
        self.assertFalse(z["uruchom_mozliwe"])
        self.assertEqual(z["uruchomiono"], "2026-10-07T11:59:30Z")
        self.assertIsNone(z["zakonczono"])
        self.assertIsNone(z["czas_trwania_s"])

    def test_usluga_dluga_w_stanie_running_to_praca(self) -> None:
        self.timery = [timer("danaco-x.timer")]
        self.uslugi = [usluga("danaco-x.service", ActiveState="active", SubState="running", Type="simple")]
        self.assertTrue(self.zbierz()["lista"][0]["dziala_teraz"])

    def test_usluga_active_exited_nie_jest_praca(self) -> None:
        self.timery = [timer("danaco-x.timer")]
        self.uslugi = [usluga("danaco-x.service", ActiveState="active", SubState="exited", RemainAfterExit="yes")]
        z = self.zbierz()["lista"][0]
        self.assertFalse(z["dziala_teraz"])
        self.assertEqual(z["wynik"], "sukces")

    def test_zadanie_jeszcze_nie_uruchamiane(self) -> None:
        self.timery = [timer("danaco-x.timer", LastTriggerUSec="@0")]
        self.uslugi = [usluga(
            "danaco-x.service", ExecMainStartTimestamp="@0", ExecMainExitTimestamp="@0", InactiveExitTimestamp="@0", InactiveEnterTimestamp="@0", ExecMainCode="0",
        )]
        z = self.zbierz()["lista"][0]
        self.assertEqual(z["wynik"], "brak")
        self.assertIsNone(z["ostatnie"])
        self.assertIsNone(z["uruchomiono"])

    def test_ostatnie_uruchomienie_z_timera_gdy_usluga_nie_ma_wpisu(self) -> None:
        self.timery = [timer("danaco-x.timer")]
        self.uslugi = [usluga(
            "danaco-x.service", ExecMainStartTimestamp="@0", ExecMainExitTimestamp="@0", InactiveExitTimestamp="@0", InactiveEnterTimestamp="@0", ExecMainCode="0",
        )]
        z = self.zbierz()["lista"][0]
        self.assertEqual((z["wynik"], z["ostatnie"]), ("brak", "2026-10-07T10:00:00Z"))

    def test_czasy_z_exec_main_gdy_brakuje_znacznikow_nieaktywnosci(self) -> None:
        self.timery = [timer("danaco-x.timer")]
        self.uslugi = [usluga("danaco-x.service", InactiveExitTimestamp="@0", InactiveEnterTimestamp="@0")]
        z = self.zbierz()["lista"][0]
        self.assertEqual((z["uruchomiono"], z["zakonczono"], z["czas_trwania_s"]), ("2026-10-07T10:00:00Z", "2026-10-07T10:00:10Z", 10))

    def test_wylaczony_timer(self) -> None:
        self.timery = [timer("danaco-x.timer", ActiveState="inactive", SubState="dead", UnitFileState="disabled", NextElapseUSecRealtime="@0")]
        self.uslugi = [usluga("danaco-x.service")]
        z = self.zbierz()["lista"][0]
        self.assertFalse(z["wlaczone"])
        self.assertFalse(z["autostart"])
        self.assertTrue(z["zmiana_mozliwa"])
        self.assertIsNone(z["nastepne"])
        self.assertFalse(z["zalegle"])

    def test_timer_z_awaria(self) -> None:
        self.timery = [timer("danaco-x.timer", ActiveState="failed", SubState="failed")]
        self.uslugi = [usluga("danaco-x.service")]
        z = self.zbierz()["lista"][0]
        self.assertTrue(z["timer_awaria"])
        self.assertFalse(z["wlaczone"])

    def test_timer_przejsciowy_nie_ma_pliku_do_zmiany(self) -> None:
        self.timery = [timer("proba.timer", UnitFileState="transient", FragmentPath="/run/systemd/transient/proba.timer", TimersCalendar=[])]
        self.uslugi = [usluga("proba.service")]
        z = self.zbierz()["lista"][0]
        self.assertTrue(z["przejsciowe"])
        self.assertFalse(z["zmiana_mozliwa"])
        self.assertEqual(z["grupa"], "danaco")

    def test_grupy(self) -> None:
        self.timery = [
            timer("apt-daily.timer", FragmentPath="/usr/lib/systemd/system/apt-daily.timer"), timer("danaco-x.timer"),
            timer("nexus-one@a.timer", FragmentPath="/etc/systemd/system/nexus-one@.timer"),
            timer("danaco-poza.timer", FragmentPath="/usr/lib/systemd/system/danaco-poza.timer"),
        ]
        grupy = {z["zadanie"]: z["grupa"] for z in self.zbierz()["lista"]}
        self.assertEqual(grupy, {"apt-daily.timer": "systemowe", "danaco-x.timer": "danaco", "nexus-one@a.timer": "danaco", "danaco-poza.timer": "danaco"})

    def test_kolejnosc_bledy_zaleglosc_danaco_nazwa(self) -> None:
        self.timery = [
            timer("a-system.timer", FragmentPath="/usr/lib/systemd/system/a-system.timer"), timer("danaco-b.timer"), timer("danaco-a.timer"),
            timer("danaco-zle.timer"), timer("danaco-spozniony.timer", LastTriggerUSec=znacznik(86400 * 4)),
        ]
        self.uslugi = [usluga(t["Unit"]) for t in self.timery]
        self.uslugi[3] = usluga("danaco-zle.service", ActiveState="failed", SubState="failed", Result="exit-code", ExecMainStatus="1")
        self.uslugi[4] = usluga_sprzed("danaco-spozniony.service", 86400 * 4)
        nazwy = [z["zadanie"] for z in self.zbierz()["lista"]]
        self.assertEqual(nazwy, ["danaco-zle.timer", "danaco-spozniony.timer", "danaco-a.timer", "danaco-b.timer", "a-system.timer"])

    def test_wlasciwosci_zwrocone_dla_wielu_wyrazen(self) -> None:
        self.timery = [timer("danaco-x.timer", TimersCalendar=["{ OnCalendar=*-*-* 03:00:00 ; next_elapse=@1 }", "{ OnCalendar=Sun *-*-* 05:00:00 ; next_elapse=@2 }"])]
        self.uslugi = [usluga("danaco-x.service")]
        z = self.zbierz()["lista"][0]
        self.assertEqual(z["harmonogram"], "codziennie o 03:00 UTC (05:00 w Polsce); w każdą niedzielę o 05:00 UTC (07:00 w Polsce)")

    def test_nastepne_uruchomienie_z_list_timers_dla_timera_monotonicznego(self) -> None:
        self.timery = [timer("danaco-x.timer", TimersCalendar=[], TimersMonotonic=["{ OnUnitActiveUSec=10min ; next_elapse=1w 2d }"], NextElapseUSecRealtime="@0")]
        self.uslugi = [usluga("danaco-x.service")]
        self.list_timers = [{"unit": "danaco-x.timer", "next": (TERAZ_UNIX + 300) * 1_000_000, "last": 0, "activates": "danaco-x.service"}]
        z = self.zbierz()["lista"][0]
        self.assertEqual(z["nastepne"], "2026-10-07T12:05:00Z")
        self.assertEqual(z["harmonogram"], "co 10 minut")

    def test_brak_list_timers_nie_psuje_odczytu(self) -> None:
        self.timery = [timer("danaco-x.timer")]
        self.uslugi = [usluga("danaco-x.service")]
        self.list_timers = None
        z = self.zbierz()["lista"][0]
        self.assertEqual(z["nastepne"], "2026-10-07T13:00:00Z")

    def test_timer_bez_uslugi(self) -> None:
        self.timery = [timer("danaco-x.timer", Unit="danaco-x.target")]
        z = self.zbierz()["lista"][0]
        self.assertIsNone(z["usluga"])
        self.assertEqual(z["wynik"], "brak")
        self.assertFalse(z["uruchom_mozliwe"])

    def test_usluga_nie_zaladowana(self) -> None:
        self.timery = [timer("danaco-x.timer")]
        self.uslugi = []
        z = self.zbierz()["lista"][0]
        self.assertEqual(z["usluga"], "danaco-x.service")
        self.assertEqual(z["wynik"], "brak")
        self.assertFalse(z["uruchom_mozliwe"])
        self.assertEqual(z["opis"], "Timer danaco-x.timer")

    def test_blad_systemctl_daje_sekcje_niedostepna(self) -> None:
        self.bledy = {"show"}
        self.timery = [timer("danaco-x.timer")]
        sekcja = self.zbierz()
        self.assertFalse(sekcja["dostepne"])
        self.assertEqual(sekcja["lista"], [])
        self.assertIn("systemctl show", sekcja["powod"])

    def test_brak_systemctl_to_sekcja_niedostepna(self) -> None:
        def wykonawca(argv: list[str], czas_s: float) -> tuple[int, str]:
            raise BladPolecenia("Polecenie systemctl nie jest zainstalowane na tym serwerze.")

        sekcja = tasks.zbierz(self.kontekst(wykonawca=wykonawca), strefa_serwera="UTC")
        self.assertFalse(sekcja["dostepne"])
        self.assertIn("nie jest zainstalowane", sekcja["powod"])


class TestNazwTimerow(PodstawaZadan):
    def test_zaladowane_i_wylaczone_bez_szablonow_i_zamaskowanych(self) -> None:
        self.timery = [timer("danaco-a.timer"), timer("zly.timer", LoadState="not-found")]
        self.pliki = [
            {"unit_file": "danaco-a.timer", "state": "enabled"}, {"unit_file": "danaco-b.timer", "state": "disabled"},
            {"unit_file": "szablon@.timer", "state": "disabled"}, {"unit_file": "x.timer", "state": "masked"},
            {"unit_file": "y.timer", "state": "static"}, {"unit_file": "zla nazwa.timer", "state": "enabled"},
        ]
        nazwy = tasks.nazwy_timerow(self.kontekst(wykonawca=self.wykonawca))
        self.assertEqual(nazwy, ["danaco-a.timer", "danaco-b.timer"])
        pliki = next(p for p in self.polecenia if p[:2] == ["systemctl", "list-unit-files"])
        self.assertEqual(pliki[-1], "*.timer")
        self.assertNotIn("--type=timer", pliki)

    def test_poprawnosc_nazwy(self) -> None:
        for nazwa in ("danaco-x.timer", "nexus-one-zagrozenia@produkcja.timer", "a.b_c-d.timer", "systemd-tmpfiles-clean.timer"):
            with self.subTest(nazwa=nazwa):
                self.assertTrue(tasks.nazwa_timera_poprawna(nazwa))
        for nazwa in ("danaco-x.service", "x.timer; reboot", "x.timer\n", "", None, 5, "../x.timer", "a b.timer", "x" * 200 + ".timer",
                      "-Hx.timer", "--now.timer", "-.timer", ".x.timer", "@x.timer"):
            with self.subTest(nazwa=nazwa):
                self.assertFalse(tasks.nazwa_timera_poprawna(nazwa))


class TestZaleglosci(PodstawaZadan):
    def zalegle(self, okres: str, ostatnio_s: float, **pola: Any) -> bool:
        pola = {"LastTriggerUSec": znacznik(ostatnio_s), **pola}
        self.timery = [timer("danaco-x.timer", TimersCalendar=[], TimersMonotonic=[f"{{ OnUnitActiveUSec={okres} ; next_elapse=1min }}"], **pola)]
        self.uslugi = [usluga("danaco-x.service")]
        return self.zbierz()["lista"][0]["zalegle"]

    def test_granica_dwoch_okresow_z_zapasem(self) -> None:
        # okres 10 min: próg to 2 × 600 s plus zapas 120 s
        self.assertFalse(self.zalegle("10min", 600))
        self.assertFalse(self.zalegle("10min", 1300))
        self.assertTrue(self.zalegle("10min", 1400))

    def test_zapas_obejmuje_losowe_opoznienie(self) -> None:
        self.assertFalse(self.zalegle("10min", 1400, RandomizedDelayUSec="5min"))
        self.assertTrue(self.zalegle("10min", 2000, RandomizedDelayUSec="5min"))

    def test_wylaczony_timer_nie_jest_spozniony(self) -> None:
        self.assertFalse(self.zalegle("10min", 86400, ActiveState="inactive", SubState="dead"))

    def test_trwajace_zadanie_nie_jest_spoznione(self) -> None:
        self.timery = [timer("danaco-x.timer", TimersCalendar=[], TimersMonotonic=["{ OnUnitActiveUSec=10min ; next_elapse=1min }"], LastTriggerUSec=znacznik(86400))]
        self.uslugi = [usluga("danaco-x.service", ActiveState="activating", SubState="start")]
        self.assertFalse(self.zbierz()["lista"][0]["zalegle"])

    def test_timer_bez_ostatniego_uruchomienia_liczy_od_aktywacji(self) -> None:
        self.assertFalse(self.zalegle("10min", 0, LastTriggerUSec="@0", ActiveEnterTimestamp=znacznik(300)))
        self.assertTrue(self.zalegle("10min", 0, LastTriggerUSec="@0", ActiveEnterTimestamp=znacznik(5000)))

    def test_swiezy_start_uslugi_z_innego_zrodla_niz_timer_nie_jest_zaleglosc(self) -> None:
        # Usługę uruchomiła jednostka `.path` (ostatni start 10 min temu), a timer nie wyzwalał jej od 5 godzin.
        self.timery = [timer("danaco-x.timer", TimersCalendar=[], TimersMonotonic=["{ OnUnitActiveUSec=1h ; next_elapse=1min }"], LastTriggerUSec=znacznik(5 * 3600))]
        self.uslugi = [usluga("danaco-x.service", InactiveExitTimestamp=znacznik(600), ExecMainStartTimestamp=znacznik(600), ExecMainExitTimestamp=znacznik(590),
                              InactiveEnterTimestamp=znacznik(590))]
        self.assertFalse(self.zbierz()["lista"][0]["zalegle"])
        self.uslugi = [usluga("danaco-x.service", InactiveExitTimestamp=znacznik(5 * 3600), ExecMainStartTimestamp=znacznik(5 * 3600),
                              ExecMainExitTimestamp=znacznik(5 * 3600 - 10), InactiveEnterTimestamp=znacznik(5 * 3600 - 10))]
        self.assertTrue(self.zbierz()["lista"][0]["zalegle"])

    def test_dzienne_zadanie_po_dwoch_dobach(self) -> None:
        self.timery = [timer("danaco-x.timer", LastTriggerUSec=znacznik(86400 * 1.5))]
        self.uslugi = [usluga("danaco-x.service")]
        self.assertFalse(self.zbierz()["lista"][0]["zalegle"])
        self.timery = [timer("danaco-x.timer", LastTriggerUSec=znacznik(86400 * 2.5))]
        self.uslugi = [usluga_sprzed("danaco-x.service", 86400 * 2.5)]
        z = self.zbierz()["lista"][0]
        self.assertTrue(z["zalegle"])
        self.assertEqual(z["zalegle_od"], "2026-10-05T00:00:00Z")

    def test_timer_tylko_po_starcie_nie_ma_zaleglosci(self) -> None:
        self.timery = [timer("danaco-x.timer", TimersCalendar=[], TimersMonotonic=["{ OnBootUSec=5min ; next_elapse=5min }"], LastTriggerUSec="@0", ActiveEnterTimestamp=znacznik(86400 * 90))]
        self.uslugi = [usluga("danaco-x.service")]
        self.assertFalse(self.zbierz()["lista"][0]["zalegle"])

    def test_zaleglosc_liczy_sie_w_podsumowaniu(self) -> None:
        self.timery = [timer("danaco-x.timer", LastTriggerUSec=znacznik(86400 * 5)), timer("danaco-y.timer")]
        self.uslugi = [usluga_sprzed("danaco-x.service", 86400 * 5), usluga("danaco-y.service")]
        self.assertEqual(self.zbierz()["zalegle"], 1)


class TestKrytycznosci(PodstawaZadan):
    def test_domyslna_lista_wskazuje_kosz_kopie_certyfikaty_i_system(self) -> None:
        krytyczne = (
            "danaco-kosz-czysc.timer", "danaco-kosze.timer", "danaco-kopia-zrzuty.timer", "danaco-aio-kopia.timer", "danaco-group-cloud-kopia.timer",
            "backup-nocny.timer", "danaco-poczta-cert.timer", "danaco-poczta-certy.timer", "logrotate.timer", "apt-daily.timer", "apt-daily-upgrade.timer",
            "systemd-tmpfiles-clean.timer", "fstrim.timer", "danaco-nexus-kontrola.timer", "danaco-porzadek-kontrola.timer", "danaco-poczta-straznik.timer",
            "danaco-claude-code-pilnuj.timer", "danaco-sesje-czysc.timer", "danaco-diagnostic-proba-zadania.timer",
        )
        for nazwa in krytyczne:
            with self.subTest(nazwa=nazwa):
                self.assertTrue(tasks.zadanie_krytyczne(nazwa))

    def test_zwykle_zadania_nie_sa_krytyczne(self) -> None:
        for nazwa in ("danaco-nexus-seo-agregaty.timer", "danaco-haslo-wyslij.timer", "ekancelaria-alarm.timer", "nexus-one-zagrozenia@produkcja.timer",
                      "danaco-sieroty-ubij.timer", "man-db.timer", "sysstat-collect.timer"):
            with self.subTest(nazwa=nazwa):
                self.assertFalse(tasks.zadanie_krytyczne(nazwa))

    def test_pole_krytyczne_w_stanie(self) -> None:
        self.timery = [timer("danaco-kosz-czysc.timer"), timer("danaco-inne.timer")]
        self.uslugi = [usluga("danaco-kosz-czysc.service"), usluga("danaco-inne.service")]
        krytyczne = {z["zadanie"]: z["krytyczne"] for z in self.zbierz()["lista"]}
        self.assertEqual(krytyczne, {"danaco-kosz-czysc.timer": True, "danaco-inne.timer": False})

    def test_zadania_zmieniajace_stan_serwera_sa_grozne_przy_uruchomieniu(self) -> None:
        for timer_nazwa, usluga_nazwa in (("danaco-diagnostic-restart.timer", "danaco-diagnostic-restart.service"), ("x.timer", "systemd-reboot.service"),
                                           ("poweroff-nocny.timer", "poweroff-nocny.service"), ("x.timer", "shutdown-x.service")):
            with self.subTest(timer=timer_nazwa, usluga=usluga_nazwa):
                self.assertTrue(tasks.uruchomienie_grozne(timer_nazwa, usluga_nazwa))
        self.assertFalse(tasks.uruchomienie_grozne("danaco-kosz-czysc.timer", "danaco-kosz-czysc.service"))

    def test_uruchomienie_groznego_zadania_nie_jest_zablokowane_a_stan_je_oznacza(self) -> None:
        self.timery = [timer("danaco-diagnostic-restart.timer", UnitFileState="transient")]
        self.uslugi = [usluga("danaco-diagnostic-restart.service")]
        wpis = self.zbierz()["lista"][0]
        self.assertTrue(wpis["uruchom_mozliwe"])
        self.assertTrue(wpis["uruchomienie_grozne"])

    def test_zadanie_kopii_po_nazwie(self) -> None:
        for nazwa in ("danaco-kopia-zrzuty.timer", "danaco-aio-kopia.timer", "backup.timer", "Nocny-BACKUP.timer", "x-kopia.timer"):
            with self.subTest(nazwa=nazwa):
                self.assertTrue(tasks.zadanie_kopii(nazwa))
        for nazwa in ("danaco-kosze.timer", "danaco-nexus-kontrola.timer", "logrotate.timer", "dpkg-db-backup.timer"):
            with self.subTest(nazwa=nazwa):
                self.assertFalse(tasks.zadanie_kopii(nazwa))


class TestPomocniczych(unittest.TestCase):
    def test_rozbior_show_laczy_powtorzone_pola(self) -> None:
        bloki = units.rozbierz_show("Id=a.timer\nTimersCalendar={ A }\nTimersCalendar={ B }\nUnit=a.service\n\nId=b.timer\nUnit=b.service\n")
        self.assertEqual(bloki[0]["TimersCalendar"], "{ A }\n{ B }")
        self.assertEqual([b["Id"] for b in bloki], ["a.timer", "b.timer"])

    def test_opis_bledu(self) -> None:
        self.assertEqual(tasks.opis_bledu("exit-code", 1, None), "program zadania zakończył pracę z błędem (kod wyjścia 1)")
        self.assertEqual(tasks.opis_bledu("signal", None, 15), "program zadania został nagle przerwany przez system albo inny program (sygnał) (sygnał 15, SIGTERM)")
        self.assertEqual(tasks.opis_bledu("oom-kill", None, None), "system zamknął program zadania, bo zabrakło pamięci RAM")
        self.assertEqual(tasks.opis_bledu(None, None, None), "program zadania zakończył pracę z błędem")

    def test_uslugi_zadan_i_zadania_ze_stanu(self) -> None:
        sekcja = {"dostepne": True, "lista": [{"zadanie": "a.timer", "usluga": "a.service"}, {"zadanie": "b.timer", "usluga": None}, "smieci", {"x": 1}]}
        self.assertEqual(tasks.uslugi_zadan(sekcja), {"a.service"})
        self.assertEqual([z["zadanie"] for z in tasks.zadania_z_stanu(sekcja)], ["a.timer", "b.timer"])
        for niedostepna in (None, [], {"dostepne": False, "lista": [], "powod": "x"}, "tekst", {"dostepne": True, "lista": "nie lista"}):
            with self.subTest(sekcja=niedostepna):
                self.assertEqual(tasks.zadania_z_stanu(niedostepna), [])
                self.assertEqual(tasks.uslugi_zadan(niedostepna), set())

    def test_nazwa_do_pokazania(self) -> None:
        self.assertEqual(tasks.nazwa_do_pokazania("danaco-x.timer"), "danaco-x")


class TestPojedynczegoZadania(PodstawaZadan):
    def test_jedno_zadanie(self) -> None:
        self.timery = [timer("danaco-x.timer")]
        self.uslugi = [usluga("danaco-x.service")]
        z = tasks.jedno(self.kontekst(wykonawca=self.wykonawca, teraz=TERAZ), "danaco-x.timer", "Etc/UTC")
        self.assertIsNotNone(z)
        self.assertEqual(z["zadanie"], "danaco-x.timer")

    def test_brak_timera_albo_zla_nazwa(self) -> None:
        k = self.kontekst(wykonawca=self.wykonawca, teraz=TERAZ)
        self.assertIsNone(tasks.jedno(k, "nie-ma.timer", "UTC"))
        self.assertIsNone(tasks.jedno(k, "danaco-x.service", "UTC"))
        self.assertIsNone(tasks.jedno(k, "x.timer; reboot", "UTC"))


if __name__ == "__main__":
    unittest.main()
