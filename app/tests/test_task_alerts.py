# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
from datetime import timedelta
from email.message import EmailMessage
from typing import Any

from danaco_diagnostic import alerts as alarmy, tasks
from danaco_diagnostic.mail import Poczta
from danaco_diagnostic.alert_notifications import PowiadomieniaAlarmow
from danaco_diagnostic.settings import Poczta as UstawieniaPoczty

from .base import FalszywyZegar
from .test_alerts import stan_zdrowy
from .test_tasks import TERAZ, PodstawaZadan, timer, usluga, usluga_sprzed, znacznik


def zadanie(nazwa: str = "danaco-x.timer", **pola: Any) -> dict[str, Any]:
    wartosci: dict[str, Any] = {
        "zadanie": nazwa, "usluga": nazwa.replace(".timer", ".service"), "opis": "Opis", "grupa": "danaco", "harmonogram": "codziennie o 21:45 UTC (23:45 w Polsce)",
        "okres_s": 86400, "wlaczone": True, "timer_awaria": False, "autostart": True, "zmiana_mozliwa": True, "krytyczne": False, "uruchomienie_grozne": False, "uruchom_mozliwe": True,
        "dziala_teraz": False, "ostatnie": "2026-10-07T10:00:00Z", "nastepne": "2026-10-07T21:45:00Z", "wynik": "sukces", "wynik_systemd": "success",
        "kod_wyjscia": None, "sygnal": None, "komunikat": None, "uruchomiono": "2026-10-07T10:00:00Z", "zakonczono": "2026-10-07T10:00:10Z",
        "czas_trwania_s": 10, "zalegle": False, "zalegle_od": None, "kopia": "kopia" in nazwa or "backup" in nazwa, "przejsciowe": False,
    }
    wartosci.update(pola)
    return wartosci


def blad(nazwa: str, **pola: Any) -> dict[str, Any]:
    return zadanie(nazwa, wynik="blad", wynik_systemd="exit-code", kod_wyjscia=1, komunikat="program zadania zakończył pracę z błędem (kod wyjścia 1)", **pola)


class TestAlarmowZadan(PodstawaZadan):
    def alarmy(self, *lista: dict[str, Any], **sekcja: Any) -> list[dict[str, Any]]:
        stan = stan_zdrowy()
        stan["zadania"] = {"dostepne": True, "lista": list(lista), **sekcja}
        return alarmy.zbierz(self.kontekst(wykonawca=lambda argv, czas_s: (0, ""), teraz=TERAZ), stan)

    def test_zdrowe_zadania_nie_daja_alarmow(self) -> None:
        self.assertEqual(self.alarmy(zadanie("danaco-a.timer"), zadanie("danaco-b.timer", wynik="brak"), zadanie("danaco-c.timer", wynik="trwa", dziala_teraz=True)), [])

    def test_blad_zwyklego_zadania_to_ostrzezenie(self) -> None:
        wynik = self.alarmy(blad("danaco-nexus-seo-agregaty.timer"))
        self.assertEqual(len(wynik), 1)
        a = wynik[0]
        self.assertEqual((a["poziom"], a["obszar"], a["cel"]), ("ostrzezenie", "zadanie", "danaco-nexus-seo-agregaty.timer"))
        self.assertEqual(a["id"], "zadanie:danaco-nexus-seo-agregaty.timer:blad:ostrzezenie")
        self.assertEqual(a["tekst"], "Zadanie danaco-nexus-seo-agregaty zakończyło się błędem 1 godz. 59 min temu: program zadania zakończył pracę z błędem (kod wyjścia 1).")
        self.assertEqual(a["od"], "2026-10-07T10:00:10Z")
        self.assertIn("Uruchom teraz", a["rada"])

    def test_blad_zadania_kopii_to_alarm_krytyczny(self) -> None:
        for nazwa in ("danaco-aio-kopia.timer", "danaco-kopia-zrzuty.timer", "nocny-backup.timer"):
            with self.subTest(nazwa=nazwa):
                wynik = self.alarmy(blad(nazwa))
                self.assertEqual([(a["poziom"], a["obszar"]) for a in wynik], [("krytyczny", "zadanie")])
                self.assertTrue(wynik[0]["tekst"].startswith("Kopia zapasowa nie została wykonana. Zadanie "))
                self.assertIn("Kopia zapasowa nie powstała", wynik[0]["rada"])

    def test_zadanie_spozniony_to_ostrzezenie(self) -> None:
        wynik = self.alarmy(zadanie("danaco-x.timer", zalegle=True, zalegle_od="2026-10-04T12:00:00Z"))
        self.assertEqual(len(wynik), 1)
        self.assertEqual((wynik[0]["poziom"], wynik[0]["id"]), ("ostrzezenie", "zadanie:danaco-x.timer:zaleglosc:ostrzezenie"))
        self.assertEqual(wynik[0]["tekst"], "Zadanie danaco-x nie uruchomiło się od 3 dni, choć powinno działać codziennie o 21:45 UTC (23:45 w Polsce).")
        self.assertEqual(wynik[0]["od"], "2026-10-04T12:00:00Z")

    def test_spozniona_kopia_to_tylko_ostrzezenie(self) -> None:
        wynik = self.alarmy(zadanie("danaco-aio-kopia.timer", zalegle=True, zalegle_od="2026-10-04T12:00:00Z"))
        self.assertEqual([a["poziom"] for a in wynik], ["ostrzezenie"])

    def test_blad_i_zaleglosc_tego_samego_zadania_to_dwa_alarmy_o_roznych_id(self) -> None:
        wynik = self.alarmy(blad("danaco-x.timer", zalegle=True, zalegle_od="2026-10-04T12:00:00Z"))
        self.assertEqual(sorted(a["id"] for a in wynik), ["zadanie:danaco-x.timer:blad:ostrzezenie", "zadanie:danaco-x.timer:zaleglosc:ostrzezenie"])

    def test_wylaczone_zadanie_nie_daje_alarmu(self) -> None:
        self.assertEqual(self.alarmy(blad("danaco-x.timer", wlaczone=False), zadanie("danaco-y.timer", wlaczone=False, zalegle=True)), [])

    def test_timer_z_awaria_to_ostrzezenie(self) -> None:
        wynik = self.alarmy(zadanie("danaco-x.timer", wlaczone=False, timer_awaria=True))
        self.assertEqual([(a["poziom"], a["id"]) for a in wynik], [("ostrzezenie", "zadanie:danaco-x.timer:timer:ostrzezenie")])
        self.assertIn("przestał działać", wynik[0]["tekst"])

    def test_sekcja_niedostepna_albo_brakujaca_nie_daje_alarmow(self) -> None:
        stan = stan_zdrowy()
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, ""), teraz=TERAZ)
        self.assertEqual(alarmy.zbierz(k, stan), [])
        stan["zadania"] = {"dostepne": False, "powod": "x", "lista": []}
        self.assertEqual(alarmy.zbierz(k, stan), [])

    def test_alarm_uslugi_timera_nie_dubluje_alarmu_zadania(self) -> None:
        stan = stan_zdrowy()
        stan["uslugi"] = [
            {"jednostka": "danaco-x.service", "stan": "awaria", "uwaga": "Przyczyna.", "wyzwalacze": ["danaco-x.timer"], "typ": "oneshot", "od": "2026-10-07T10:00:10Z"},
            {"jednostka": "danaco-inna.service", "stan": "awaria", "uwaga": "Przyczyna.", "wyzwalacze": [], "typ": "simple", "od": "2026-10-07T10:00:10Z"},
        ]
        stan["zadania"] = {"dostepne": True, "lista": [blad("danaco-x.timer")]}
        wynik = alarmy.zbierz(self.kontekst(wykonawca=lambda argv, czas_s: (0, ""), teraz=TERAZ), stan)
        self.assertEqual(sorted((a["obszar"], a["cel"]) for a in wynik), [("usluga", "danaco-inna.service"), ("zadanie", "danaco-x.timer")])

    def test_bez_sekcji_zadan_alarm_uslugi_dziala_jak_dawniej(self) -> None:
        stan = stan_zdrowy()
        stan["uslugi"] = [{"jednostka": "danaco-x.service", "stan": "awaria", "uwaga": "Przyczyna.", "wyzwalacze": ["danaco-x.timer"], "typ": "oneshot", "od": None}]
        wynik = alarmy.zbierz(self.kontekst(wykonawca=lambda argv, czas_s: (0, ""), teraz=TERAZ), stan)
        self.assertEqual([(a["obszar"], a["cel"]) for a in wynik], [("usluga", "danaco-x.service")])


class TestAlarmowZeStanuSystemu(PodstawaZadan):
    """Cały tor: polecenia systemctl → stan zadań → alarmy; po udanym przebiegu alarm znika sam."""

    def alarmy(self) -> list[dict[str, Any]]:
        k = self.kontekst(wykonawca=self.wykonawca, teraz=TERAZ)
        stan = stan_zdrowy()
        stan["zadania"] = tasks.zbierz(k, strefa_serwera="Etc/UTC")
        return alarmy.zbierz(k, stan)

    def test_alarm_pojawia_sie_przy_bledzie_i_znika_po_udanym_przebiegu(self) -> None:
        self.timery = [timer("danaco-aio-kopia.timer")]
        self.uslugi = [usluga("danaco-aio-kopia.service", ActiveState="failed", SubState="failed", Result="exit-code", ExecMainStatus="3")]
        wynik = self.alarmy()
        self.assertEqual([(a["poziom"], a["obszar"], a["cel"]) for a in wynik], [("krytyczny", "zadanie", "danaco-aio-kopia.timer")])
        self.assertIn("(kod wyjścia 3)", wynik[0]["tekst"])
        self.uslugi = [usluga("danaco-aio-kopia.service", InactiveExitTimestamp=znacznik(60), InactiveEnterTimestamp=znacznik(30))]
        self.assertEqual(self.alarmy(), [])

    def test_alarm_zaleglosci_znika_po_uruchomieniu(self) -> None:
        self.timery = [timer("danaco-x.timer", LastTriggerUSec=znacznik(86400 * 4))]
        self.uslugi = [usluga_sprzed("danaco-x.service", 86400 * 4)]
        self.assertEqual([a["id"] for a in self.alarmy()], ["zadanie:danaco-x.timer:zaleglosc:ostrzezenie"])
        self.timery = [timer("danaco-x.timer", LastTriggerUSec=znacznik(60))]
        self.assertEqual(self.alarmy(), [])


class TestPocztyAlarmuZadania(PodstawaZadan):
    def test_blad_kopii_daje_jedna_wiadomosc_choc_tekst_alarmu_sie_zmienia(self) -> None:
        wyslane: list[EmailMessage] = []
        poczta = Poczta(UstawieniaPoczty("poczta.example.pl", 587, "noreply@example.pl", self.katalog / "h"), wyslij_smtp=wyslane.append)
        zegar = FalszywyZegar(TERAZ.timestamp())
        powiadomienia = PowiadomieniaAlarmow(self.katalog / "powiadomienia-alarmow.json", poczta, lambda: "wlasciciel@example.pl", zegar=zegar)
        teksty = set()
        for minuta in range(0, 120, 5):
            stan = stan_zdrowy()
            stan["zadania"] = {"dostepne": True, "lista": [blad("danaco-aio-kopia.timer")]}
            lista = alarmy.zbierz(self.kontekst(wykonawca=lambda argv, czas_s: (0, ""), teraz=TERAZ + timedelta(minutes=minuta)), stan)
            teksty.update(a["tekst"] for a in lista if a["obszar"] == "zadanie")
            powiadomienia.sprawdz({"serwery": {"danaco-server": {"osiagalny": True, "alarmy": lista}}})
            zegar.przesun(300)
        self.assertGreater(len(teksty), 1)
        self.assertEqual(len(wyslane), 1)
        self.assertIn("Kopia zapasowa nie została wykonana", wyslane[0].get_body(("plain",)).get_content())

    def test_blad_kopii_bazy_pakietow_nie_wysyla_poczty(self) -> None:
        stan = stan_zdrowy()
        stan["zadania"] = {"dostepne": True, "lista": [blad("dpkg-db-backup.timer", kopia=tasks.zadanie_kopii("dpkg-db-backup.timer"))]}
        lista = alarmy.zbierz(self.kontekst(wykonawca=lambda argv, czas_s: (0, ""), teraz=TERAZ), stan)
        self.assertEqual([(a["poziom"], a["obszar"]) for a in lista], [("ostrzezenie", "zadanie")])
