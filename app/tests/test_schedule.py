# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import unittest
from datetime import datetime, timezone

from danaco_diagnostic import schedule

# 7 października 2026: w Polsce obowiązuje czas letni (UTC+2), a po 25 października zimowy (UTC+1).
LATO = datetime(2026, 10, 7, 12, 0, tzinfo=timezone.utc).timestamp()
ZIMA = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc).timestamp()


def opis(wyrazenie: str, odniesienie: float = LATO, strefa: str = "Etc/UTC") -> str:
    return schedule.opisz([wyrazenie], [], strefa, odniesienie)


class TestOpisuKalendarza(unittest.TestCase):
    def test_codziennie_o_godzinie_z_czasem_polskim(self) -> None:
        self.assertEqual(opis("*-*-* 21:45:00"), "codziennie o 21:45 UTC (23:45 w Polsce)")
        self.assertEqual(opis("*-*-* 00:00:00"), "codziennie o 00:00 UTC (02:00 w Polsce)")

    def test_czas_polski_zalezy_od_pory_roku(self) -> None:
        self.assertEqual(opis("*-*-* 21:45:00", ZIMA), "codziennie o 21:45 UTC (22:45 w Polsce)")

    def test_godzina_po_przesunieciu_na_nastepny_dzien(self) -> None:
        self.assertEqual(opis("*-*-* 23:30:00"), "codziennie o 23:30 UTC (01:30 następnego dnia w Polsce)")

    def test_wyrazenie_ze_strefa_utc_i_polska(self) -> None:
        self.assertEqual(opis("*-*-* 04:30:00 UTC"), "codziennie o 04:30 UTC (06:30 w Polsce)")
        self.assertEqual(opis("*-*-* 00:15:00 Europe/Warsaw"), "codziennie o 00:15 w Polsce")

    def test_strefa_serwera_polska(self) -> None:
        self.assertEqual(opis("*-*-* 06:00:00", strefa="Europe/Warsaw"), "codziennie o 06:00 w Polsce")

    def test_inna_strefa_ma_przeliczenie_na_polski(self) -> None:
        self.assertEqual(opis("*-*-* 06:00:00 America/New_York"), "codziennie o 06:00 America/New_York (12:00 w Polsce)")

    def test_kilka_godzin_w_dobie(self) -> None:
        self.assertEqual(opis("*-*-* 06,18:00:00"), "codziennie o 06:00 i 18:00 UTC (08:00 i 20:00 w Polsce)")
        self.assertEqual(opis("*-*-* 06,18:00:00 Europe/Warsaw"), "codziennie o 06:00 i 18:00 w Polsce")
        self.assertEqual(
            opis("*-*-* 05,11,17,23:00:00"), "codziennie o 05:00, 11:00, 17:00 i 23:00 UTC (07:00, 13:00, 19:00 i 01:00 następnego dnia w Polsce)",
        )

    def test_co_godzine_i_co_kilka_minut(self) -> None:
        self.assertEqual(opis("*-*-* *:00:00"), "co godzinę")
        self.assertEqual(opis("*-*-* *:00/10:00"), "co 10 minut")
        self.assertEqual(opis("*-*-* *:00/15:00"), "co 15 minut")
        self.assertEqual(opis("*-*-* *:00,30:00"), "co 30 minut")
        self.assertEqual(opis("*-*-* *:*:00"), "co minutę")

    def test_nieregularne_minuty_w_godzinie(self) -> None:
        self.assertEqual(opis("*-*-* *:09,39:00"), "co godzinę, w 9. i 39. minucie")
        self.assertEqual(opis("*-*-* *:05:00"), "co godzinę, w 5. minucie")

    def test_co_kilka_sekund(self) -> None:
        self.assertEqual(opis("*-*-* *:*:00/30"), "co 30 sekund")

    def test_co_kilka_godzin(self) -> None:
        self.assertEqual(opis("*-*-* 00/6:00:00"), "co 6 godzin")
        self.assertEqual(opis("*-*-* 00/4:00:00"), "co 4 godziny")

    def test_dwa_razy_na_dobe_to_godziny_a_nie_czestotliwosc(self) -> None:
        self.assertEqual(opis("*-*-* 00,12:00:00"), "codziennie o 00:00 i 12:00 UTC (02:00 i 14:00 w Polsce)")

    def test_dni_tygodnia(self) -> None:
        self.assertEqual(opis("Sun *-*-* 03:10:00"), "w każdą niedzielę o 03:10 UTC (05:10 w Polsce)")
        self.assertEqual(opis("Mon *-*-* 07:00:00 Europe/Warsaw"), "w każdy poniedziałek o 07:00 w Polsce")
        self.assertEqual(opis("Wed *-*-* 10:00:00"), "w każdą środę o 10:00 UTC (12:00 w Polsce)")
        self.assertEqual(opis("Mon..Fri *-*-* 08:00:00"), "w dni robocze o 08:00 UTC (10:00 w Polsce)")
        self.assertEqual(opis("Sat,Sun *-*-* 10:00:00"), "w weekendy o 10:00 UTC (12:00 w Polsce)")
        self.assertEqual(opis("Mon,Wed *-*-* 10:00:00"), "w poniedziałki i środy o 10:00 UTC (12:00 w Polsce)")
        self.assertEqual(opis("Mon,Wed,Fri *-*-* 10:00:00"), "w poniedziałki, środy i piątki o 10:00 UTC (12:00 w Polsce)")

    def test_dni_tygodnia_z_czestotliwoscia(self) -> None:
        self.assertEqual(opis("Mon..Fri *-*-* *:00/30:00"), "co 30 minut, w dni robocze")

    def test_pierwsza_i_ostatnia_niedziela(self) -> None:
        self.assertEqual(opis("Sun *-*-01..07 00:45:00"), "w pierwszą niedzielę miesiąca o 00:45 UTC (02:45 w Polsce)")
        self.assertEqual(opis("Mon *-*-01..07 00:45:00"), "w pierwszy poniedziałek miesiąca o 00:45 UTC (02:45 w Polsce)")
        self.assertEqual(opis("Sat *-*-08..14 04:00:00"), "w drugą sobotę miesiąca o 04:00 UTC (06:00 w Polsce)")
        self.assertEqual(opis("Sun *-*-25..31 04:00:00"), "w ostatnią niedzielę miesiąca o 04:00 UTC (06:00 w Polsce)")

    def test_ostatnia_niedziela_wybranych_miesiecy_i_roku(self) -> None:
        self.assertEqual(
            opis("Sun *-03,06,09,12-25..31 06:00:00"),
            "w ostatnią niedzielę marca, czerwca, września i grudnia o 06:00 UTC (08:00 w Polsce)",
        )
        self.assertEqual(opis("Sun 2026-12-25..31 04:00:00"), "w ostatnią niedzielę grudnia 2026 o 04:00 UTC (06:00 w Polsce)")
        self.assertEqual(
            opis("Sun 2027..2199-03,06,09,12-25..31 04:00:00"),
            "w ostatnią niedzielę marca, czerwca, września i grudnia (lata 2027–2199) o 04:00 UTC (06:00 w Polsce)",
        )

    def test_dni_miesiaca(self) -> None:
        self.assertEqual(opis("*-*-01 00:00:00"), "pierwszego dnia miesiąca o 00:00 UTC (02:00 w Polsce)")
        self.assertEqual(opis("*-*-15 00:00:00"), "15. dnia miesiąca o 00:00 UTC (02:00 w Polsce)")
        self.assertEqual(opis("*-*-01,15 00:00:00"), "w dniach 1 i 15 miesiąca o 00:00 UTC (02:00 w Polsce)")
        self.assertEqual(opis("*-01,07-01 00:00:00"), "w dniu 1 stycznia i lipca o 00:00 UTC (02:00 w Polsce)")

    def test_wyrazenie_spoza_obslugi_wraca_w_oryginale(self) -> None:
        self.assertEqual(opis("*-*-~01 00:00:00"), "według harmonogramu: *-*-~01 00:00:00")
        self.assertEqual(opis("coś dziwnego"), "według harmonogramu: coś dziwnego")
        self.assertEqual(opis("*-*-* 99:00:00"), "według harmonogramu: *-*-* 99:00:00")
        self.assertEqual(opis("Xyz *-*-* 10:00:00"), "według harmonogramu: Xyz *-*-* 10:00:00")


class TestOpisuMonotonicznego(unittest.TestCase):
    def opis(self, rodzaj: str, czas: str) -> str:
        return schedule.opisz([], [(rodzaj, czas)], "UTC", LATO)

    def test_co_okres(self) -> None:
        self.assertEqual(self.opis("OnUnitActiveUSec", "10min"), "co 10 minut")
        self.assertEqual(self.opis("OnUnitActiveUSec", "5min"), "co 5 minut")
        self.assertEqual(self.opis("OnUnitActiveUSec", "1min"), "co minutę")
        self.assertEqual(self.opis("OnUnitActiveUSec", "1h"), "co godzinę")
        self.assertEqual(self.opis("OnUnitActiveUSec", "3h"), "co 3 godziny")
        self.assertEqual(self.opis("OnUnitActiveUSec", "6h"), "co 6 godzin")
        self.assertEqual(self.opis("OnUnitActiveUSec", "1d"), "co dobę")
        self.assertEqual(self.opis("OnUnitActiveUSec", "1w"), "co tydzień")
        self.assertEqual(self.opis("OnUnitActiveUSec", "1h 30min"), "co 90 minut")
        self.assertEqual(self.opis("OnUnitActiveUSec", "30s"), "co 30 sekund")

    def test_po_starcie_i_zakonczeniu(self) -> None:
        self.assertEqual(self.opis("OnBootUSec", "2min"), "2 minuty po uruchomieniu serwera")
        self.assertEqual(self.opis("OnBootUSec", "15min"), "15 minut po uruchomieniu serwera")
        self.assertEqual(self.opis("OnStartupUSec", "1h"), "1 godzinę po uruchomieniu serwera")
        self.assertEqual(self.opis("OnStartupUSec", "1min"), "1 minutę po uruchomieniu serwera")
        self.assertEqual(self.opis("OnBootUSec", "1d"), "1 dobę po uruchomieniu serwera")
        self.assertEqual(self.opis("OnUnitInactiveUSec", "1s"), "1 sekundę po zakończeniu poprzedniego przebiegu")
        self.assertEqual(self.opis("OnUnitInactiveUSec", "30min"), "30 minut po zakończeniu poprzedniego przebiegu")
        self.assertEqual(self.opis("OnActiveUSec", "30s"), "jednorazowo, 30 sekund po włączeniu timera")

    def test_okres_razem_z_pierwszym_uruchomieniem(self) -> None:
        wynik = schedule.opisz([], [("OnUnitActiveUSec", "10min"), ("OnBootUSec", "5min")], "UTC", LATO)
        self.assertEqual(wynik, "co 10 minut; pierwszy raz 5 minut po uruchomieniu serwera")

    def test_kalendarz_razem_z_czasem_po_starcie(self) -> None:
        wynik = schedule.opisz(["*-*-* 21:45:00"], [("OnBootUSec", "5min")], "UTC", LATO)
        self.assertEqual(wynik, "codziennie o 21:45 UTC (23:45 w Polsce); pierwszy raz 5 minut po uruchomieniu serwera")

    def test_niezrozumialy_czas(self) -> None:
        self.assertEqual(self.opis("OnUnitActiveUSec", "wkrótce"), "według harmonogramu: OnUnitActiveUSec=wkrótce")
        self.assertEqual(self.opis("OnInnyUSec", "5min"), "według harmonogramu: OnInnyUSec=5min")

    def test_brak_harmonogramu(self) -> None:
        self.assertEqual(schedule.opisz([], [], "UTC", LATO), "bez harmonogramu")

    def test_kilka_wyrazen_kalendarza(self) -> None:
        wynik = schedule.opisz(["*-*-* 03:00:00", "Sun *-*-* 05:00:00"], [], "UTC", LATO)
        self.assertEqual(wynik, "codziennie o 03:00 UTC (05:00 w Polsce); w każdą niedzielę o 05:00 UTC (07:00 w Polsce)")


class TestOkresu(unittest.TestCase):
    def test_okresy_kalendarza(self) -> None:
        przypadki = {
            "*-*-* 21:45:00": 86400, "*-*-* *:00:00": 3600, "*-*-* *:00/10:00": 600, "*-*-* 06,18:00:00": 43200,
            "*-*-* 05,11,17,23:00:00": 21600, "Sun *-*-* 03:10:00": 7 * 86400, "Mon..Fri *-*-* 08:00:00": 3 * 86400,
            "Sat,Sun *-*-* 10:00:00": 6 * 86400, "Sun *-*-01..07 00:45:00": 35 * 86400, "*-*-01 00:00:00": 31 * 86400,
            "*-*-* *:*:00/30": 30, "*-*-* *:*:00": 60,
        }
        for wyrazenie, oczekiwany in przypadki.items():
            with self.subTest(wyrazenie=wyrazenie):
                self.assertEqual(schedule.okres_kalendarza_s(wyrazenie), oczekiwany)

    def test_okres_dla_miesiecy_kwartalnych(self) -> None:
        self.assertEqual(schedule.okres_kalendarza_s("Sun *-03,06,09,12-25..31 06:00:00"), 3 * 31 * 86400)

    def test_wyrazenia_z_rokiem_i_niezrozumiale_nie_maja_okresu(self) -> None:
        self.assertIsNone(schedule.okres_kalendarza_s("Sun 2026-12-25..31 04:00:00"))
        self.assertIsNone(schedule.okres_kalendarza_s("*-*-~01 00:00:00"))
        self.assertIsNone(schedule.okres_kalendarza_s("bzdura"))

    def test_okres_timera_to_najkrotszy_ze_zrodel(self) -> None:
        self.assertEqual(schedule.okres_s(["*-*-* 21:45:00"], [("OnUnitActiveUSec", "1h")]), 3600)
        self.assertEqual(schedule.okres_s([], [("OnUnitActiveUSec", "10min"), ("OnBootUSec", "5min")]), 600)

    def test_timer_tylko_po_starcie_nie_ma_okresu(self) -> None:
        self.assertIsNone(schedule.okres_s([], [("OnBootUSec", "5min")]))
        self.assertIsNone(schedule.okres_s([], []))
        self.assertIsNone(schedule.okres_s(["*-*-~01 00:00:00"], []))


class TestRozbioruWyjsciaSystemd(unittest.TestCase):
    def test_wyrazenia_z_show(self) -> None:
        tekst = (
            "TimersCalendar={ OnCalendar=*-*-* 21:45:00 ; next_elapse=@1791409500 }\n"
            "TimersCalendar={ OnCalendar=Sun *-*-* 03:10:00 UTC ; next_elapse=@1791500000 }\n"
            "TimersCalendar={ OnCalendar=*-*-* 06,18:00:00 Europe/Warsaw ; next_elapse=@1 }\n"
        )
        self.assertEqual(schedule.kalendarze_z_show(tekst), ["*-*-* 21:45:00", "Sun *-*-* 03:10:00 UTC", "*-*-* 06,18:00:00 Europe/Warsaw"])

    def test_czasy_monotoniczne_z_show(self) -> None:
        tekst = "TimersMonotonic={ OnUnitActiveUSec=10min ; next_elapse=1w 2d 5h }\nTimersMonotonic={ OnBootUSec=5min ; next_elapse=5min }\nTimersMonotonic={ OnStartupUSec=1h ;  }\n"
        self.assertEqual(schedule.monotoniczne_z_show(tekst), [("OnUnitActiveUSec", "10min"), ("OnBootUSec", "5min"), ("OnStartupUSec", "1h")])

    def test_puste_wyjscie(self) -> None:
        self.assertEqual(schedule.kalendarze_z_show(""), [])
        self.assertEqual(schedule.monotoniczne_z_show(""), [])

    def test_czas_trwania_w_sekundach(self) -> None:
        self.assertEqual(schedule.sekundy_z_tekstu("10min"), 600)
        self.assertEqual(schedule.sekundy_z_tekstu("1d 2h"), 93600)
        self.assertEqual(schedule.sekundy_z_tekstu("1.5s"), 1.5)
        self.assertEqual(schedule.sekundy_z_tekstu("250ms"), 0.25)
        for zly in ("", "abc", "10 lat", "5min dużo"):
            with self.subTest(zly=zly), self.assertRaises(ValueError):
                schedule.sekundy_z_tekstu(zly)

    def test_strefa_serwera_z_dowiazania(self) -> None:
        self.assertEqual(schedule.strefa_serwera_z_plikow("/nie/ma/takiego/pliku"), "UTC")


if __name__ == "__main__":
    unittest.main()
