# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Kubełki godzinowe agregatów odwiedzin w dni zmiany czasu: godzina to zegar czasu polskiego, a nie liczba godzin od północy."""

import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from danaco_diagnostic import visits_database as baza_modul

from .visits_help import CHROME
from .base import PrzypadekZKatalogiem

WARSZAWA = ZoneInfo("Europe/Warsaw")


def unix(rok: int, miesiac: int, dzien: int, godzina: int, minuta: int = 0, fold: int = 0) -> int:
    return int(datetime(rok, miesiac, dzien, godzina, minuta, tzinfo=WARSZAWA, fold=fold).timestamp())


class TestGodzinWDniZmianyCzasu(PrzypadekZKatalogiem):
    def godziny(self, dzien: str, wizyty: list[int]) -> dict[str, int]:
        baza = baza_modul.Baza(self.katalog / "baza")
        self.addCleanup(baza.zamknij)
        agent = baza.polaczenie.execute("INSERT INTO agenci (tekst, urzadzenie, system, przegladarka) VALUES (?, 'komputer', 'Windows', 'Chrome')", (CHROME,)).lastrowid
        for numer, t in enumerate(wizyty):
            baza.polaczenie.execute(
                "INSERT INTO wizyty (witryna, poczatek, koniec, ip, agent_id, odslon, zasoby, pierwsza_odslona, ostatnia_odslona) VALUES ('example.pl', ?, ?, ?, ?, 1, 1, ?, ?)",
                (t, t, f"203.0.113.{numer + 1}", agent, t, t),
            )
        baza_modul.przelicz_dzien(baza.polaczenie, dzien, "example.pl")
        wiersze = baza.polaczenie.execute("SELECT wartosc, wizyty FROM agregaty WHERE dzien = ? AND wymiar = 'godzina' AND ludzie = 1", (dzien,)).fetchall()
        return {w["wartosc"]: w["wizyty"] for w in wiersze}

    def test_zwykly_dzien_ma_godziny_zegara(self) -> None:
        self.assertEqual(self.godziny("2026-06-10", [unix(2026, 6, 10, 0, 5), unix(2026, 6, 10, 14, 30), unix(2026, 6, 10, 23, 59)]), {"00": 1, "14": 1, "23": 1})

    def test_przejscie_na_czas_letni_pomija_godzine_druga(self) -> None:
        # 29.03.2026: o 02:00 zegar skacze na 03:00, więc wizyta tuż po przejściu to godzina 03, a nie 02.
        po_przejsciu = unix(2026, 3, 29, 3, 10)
        przed = unix(2026, 3, 29, 1, 50)
        self.assertEqual(po_przejsciu - przed, 20 * 60)
        self.assertEqual(self.godziny("2026-03-29", [przed, po_przejsciu, unix(2026, 3, 29, 23, 40)]), {"01": 1, "03": 1, "23": 1})

    def test_powrot_na_czas_zimowy_liczy_obie_godziny_drugie_pod_jednym_kubelkiem(self) -> None:
        # 25.10.2026: godzina 02:00 przechodzi dwa razy; ostatnia godzina dnia to nadal 23, nie 24.
        pierwsza = unix(2026, 10, 25, 2, 30, fold=0)
        druga = unix(2026, 10, 25, 2, 30, fold=1)
        self.assertEqual(druga - pierwsza, 3600)
        self.assertEqual(self.godziny("2026-10-25", [pierwsza, druga, unix(2026, 10, 25, 23, 50)]), {"02": 2, "23": 1})


if __name__ == "__main__":
    unittest.main()
