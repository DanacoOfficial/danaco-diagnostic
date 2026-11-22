# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
import os
import unittest
from pathlib import Path
from unittest import mock

from danaco_diagnostic import trash

from .base import LIMIT_AWARYJNY_S, PrzypadekZKatalogiem


def zajetosc(*sciezki: Path) -> int:
    """Miejsce zajęte na dysku przez podane pliki i katalogi (bloki, jak w `du`)."""
    return sum(os.lstat(sciezka).st_blocks * 512 for sciezka in sciezki)


class TestKosza(PrzypadekZKatalogiem):
    def przygotuj(self) -> int:
        """Kosz z trzema wpisami; zwraca miejsce, które zajmują same wpisy (bez katalogów odwzorowujących ścieżki)."""
        kosz_dir = self.katalog / "kosz"
        (kosz_dir / "etc" / "danaco").mkdir(parents=True)
        plik = kosz_dir / "etc" / "danaco" / "2026-10-02T21-07-24-1544421-55_ekran.xauth"
        plik.write_bytes(b"x" * 10)
        wpis = kosz_dir / "var" / "backups" / "2026-10-03T01-18-37-2468366-10082_katalog"
        (wpis / "podkatalog").mkdir(parents=True)
        (wpis / "a.txt").write_bytes(b"a" * 100)
        (wpis / "podkatalog" / "b.txt").write_bytes(b"b" * 200)
        (kosz_dir / "danaco").mkdir()
        bez_znacznika = kosz_dir / "danaco" / "wpis-bez-znacznika"
        bez_znacznika.write_bytes(b"z" * 5)
        return zajetosc(plik, wpis, wpis / "a.txt", wpis / "podkatalog", wpis / "podkatalog" / "b.txt", bez_znacznika)

    def test_rozmiar_wpisy_i_najstarszy(self) -> None:
        oczekiwany = self.przygotuj()
        wynik = trash.zmierz(self.katalog / "kosz")
        self.assertGreater(oczekiwany, 0)
        self.assertEqual(wynik["rozmiar_b"], oczekiwany)
        self.assertEqual(wynik["wpisy"], 3)
        self.assertEqual(wynik["najstarszy"], "2026-10-02T21:07:24Z")

    def test_plik_rzadki_liczony_wedlug_zajetego_miejsca(self) -> None:
        wpis = self.katalog / "kosz" / "srv" / "2026-10-03T02-00-00-1-1_obraz.img"
        wpis.parent.mkdir(parents=True)
        with open(wpis, "wb") as plik:
            plik.truncate(64 * 1024 * 1024)
        wynik = trash.zmierz(self.katalog / "kosz")
        self.assertEqual(wynik["rozmiar_b"], zajetosc(wpis))
        self.assertLess(wynik["rozmiar_b"], 1024 * 1024)

    def test_twarde_dowiazania_liczone_raz(self) -> None:
        wpis = self.katalog / "kosz" / "var" / "2026-10-03T01-18-37-1-1_dowiazania"
        wpis.mkdir(parents=True)
        (wpis / "a.txt").write_bytes(b"a" * 1000)
        os.link(wpis / "a.txt", wpis / "b.txt")
        os.link(wpis / "a.txt", self.katalog / "kosz" / "var" / "2026-10-03T01-18-38-1-2_c")
        wynik = trash.zmierz(self.katalog / "kosz")
        self.assertEqual((wynik["rozmiar_b"], wynik["wpisy"]), (zajetosc(wpis, wpis / "a.txt"), 2))

    def test_pusty_kosz(self) -> None:
        (self.katalog / "kosz").mkdir()
        self.assertEqual(trash.zmierz(self.katalog / "kosz"), {"rozmiar_b": 0, "wpisy": 0, "najstarszy": None})

    def test_brak_kosza(self) -> None:
        self.assertEqual(trash.zmierz(self.katalog / "nie-ma"), {"rozmiar_b": 0, "wpisy": 0, "najstarszy": None})

    def test_pomiar_w_tle_i_bufor(self) -> None:
        oczekiwany = self.przygotuj()
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, "NextElapseUSecRealtime=@1791072000\n"))
        pierwszy = trash.zbierz(k)
        self.assertIsNone(pierwszy["rozmiar_b"])
        stan = k.pamiec("kosz", trash.StanKosza)
        stan.watek.join(LIMIT_AWARYJNY_S)
        drugi = trash.zbierz(k)
        self.assertEqual((drugi["rozmiar_b"], drugi["wpisy"]), (oczekiwany, 3))
        self.assertEqual(drugi["nastepne_czyszczenie"], "2026-10-04T00:00:00Z")
        self.assertRegex(drugi["zmierzono"], r"^\d{4}-\d\d-\d\dT")

    def test_plaski_katalog_kosza_jest_mierzony_bez_listy_wszystkich_wpisow(self) -> None:
        """Na danaco-nexus katalog kosza ma ponad 570 tys. wpisów: lista obiektów DirEntry całego katalogu zajmowała ponad 150 MB."""
        import tracemalloc

        plaski = self.katalog / "kosz" / "cache"
        plaski.mkdir(parents=True)
        for numer in range(20000):
            (plaski / f"2026-10-10T10-00-00-1-{numer}_plik-o-dlugiej-nazwie-{numer:08d}").write_bytes(b"x")
        # Pierwsze wywołanie `datetime.strptime` w procesie buduje tablice nazw miesięcy i dni oraz wyrażenia regularne (kilkaset KB); każda klasa testów działa
        # w osobnym procesie (`tests.parallel`), więc rozgrzewka stoi przed pomiarem i szczyt dotyczy tylko przejścia po katalogu.
        trash.czas_z_nazwy("2026-10-10T10-00-00-1-0_rozgrzewka")
        tracemalloc.start()
        try:
            wynik = trash.zmierz(self.katalog / "kosz")
            szczyt = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertEqual(wynik["wpisy"], 20000)
        # Lista obiektów DirEntry całego katalogu zajęłaby ok. 22 MB (1,1 KB na wpis); przetwarzanie po jednym wpisie mieści się w ułamku tego.
        self.assertLess(szczyt, 8 * 1024 * 1024, f"szczyt pamięci {szczyt} B przy 20 tys. wpisów")

    def test_termin_czyszczenia_z_pamieci_i_ostatni_znany_przy_bledzie(self) -> None:
        polecenia: list[list[str]] = []
        odpowiedzi = [(0, "NextElapseUSecRealtime=@4102444800\n"), (1, "")]

        def wykonawca(argv: list[str], czas_s: float) -> tuple[int, str]:
            polecenia.append(argv)
            return odpowiedzi.pop(0) if len(odpowiedzi) > 1 else odpowiedzi[0]

        k = self.kontekst(wykonawca=wykonawca)
        stan = trash.StanKosza()
        pierwszy = trash._nastepne_czyszczenie_z_pamieci(k, stan)
        self.assertEqual(pierwszy, "2100-01-01T00:00:00Z")
        self.assertEqual(trash._nastepne_czyszczenie_z_pamieci(k, stan), pierwszy)
        self.assertEqual(len(polecenia), 1, "w okresie ważności systemd nie jest pytany ponownie")
        stan.termin = (stan.termin[0] - trash.WAZNOSC_TERMINU_S - 1, stan.termin[1])
        self.assertEqual(trash._nastepne_czyszczenie_z_pamieci(k, stan), pierwszy, "błąd odczytu zostawia ostatni znany termin")
        self.assertEqual(len(polecenia), 3, "po błędzie odczytu sprawdzane są obie nazwy czasomierza: nowa i dotychczasowa")
        self.assertEqual([p[2] for p in polecenia[1:]], list(trash.NAZWY_CZASOMIERZA))

    def test_nieudany_pomiar_zostawia_ostatni_udany_wynik(self) -> None:
        stan = trash.StanKosza()
        stan.wynik = {"dostepne": True, "rozmiar_b": 5, "wpisy": 2, "najstarszy": None, "zmierzono": "2026-10-11T10:00:00Z"}
        with mock.patch.object(trash, "zmierz", side_effect=TimeoutError("przejście po koszu trwa zbyt długo")):
            trash._odswiez(stan, self.katalog / "kosz")
        self.assertEqual(stan.wynik["rozmiar_b"], 5)
        self.assertTrue(stan.wynik["dostepne"])
        pusty = trash.StanKosza()
        with mock.patch.object(trash, "zmierz", side_effect=TimeoutError("x")):
            trash._odswiez(pusty, self.katalog / "kosz")
        self.assertFalse(pusty.wynik["dostepne"])

    def test_zmiana_kosza_jest_widoczna_od_razu_a_nie_po_okresie_pomiaru(self) -> None:
        oczekiwany = self.przygotuj()
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, "NextElapseUSecRealtime=@1791072000\n"))
        trash.zbierz(k)
        k.pamiec("kosz", trash.StanKosza).watek.join(LIMIT_AWARYJNY_S)
        self.assertEqual(trash.zbierz(k)["wpisy"], 3)
        os.unlink(self.katalog / "kosz" / "etc" / "danaco" / "2026-10-02T21-07-24-1544421-55_ekran.xauth")
        # Okres pomiaru (900 s) jeszcze nie minął, więc bez odświeżenia po zmianie stan zostaje stary.
        self.assertEqual(trash.zbierz(k)["wpisy"], 3)
        trash.odswiez_teraz(k, 5.0)
        po = trash.zbierz(k)
        self.assertEqual(po["wpisy"], 2)
        self.assertLess(po["rozmiar_b"], oczekiwany)

    def test_zmiana_bez_czekania_mierzy_kosz_dopiero_po_przerwie(self) -> None:
        self.przygotuj()
        k = self.kontekst(wykonawca=lambda argv, czas_s: (0, "NextElapseUSecRealtime=@1791072000\n"))
        trash.zbierz(k)
        stan = k.pamiec("kosz", trash.StanKosza)
        stan.watek.join(LIMIT_AWARYJNY_S)
        trash.oznacz_nieaktualny(k)
        przed = stan.watek
        trash.zbierz(k)
        self.assertIs(stan.watek, przed)
        self.assertTrue(stan.nieaktualny)
        stan.zmierzono -= trash.MIN_PRZERWA_PO_ZMIANIE_S + 1
        trash.zbierz(k)
        self.assertIsNot(stan.watek, przed)
        stan.watek.join(LIMIT_AWARYJNY_S)
        self.assertFalse(stan.nieaktualny)


if __name__ == "__main__":
    unittest.main()
