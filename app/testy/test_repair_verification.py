import unittest

from danaco_diagnostic import repair_verification as wn


class TestKontraktuSkutku(unittest.TestCase):
    def test_skutek_z_wyniku_przyjmuje_tylko_znane_wartosci(self) -> None:
        self.assertEqual([wn.skutek_z_wyniku({"skutek": s}) for s in wn.SKUTKI], ["ok", "czesciowo", "brak"])
        self.assertEqual([wn.skutek_z_wyniku(x) for x in ({}, None, {"skutek": "udalo-sie"}, {"skutek": None}, {"skutek": True})], [None] * 5)

    def test_wynik_zapisu_nie_udaje_sukcesu(self) -> None:
        self.assertEqual(wn.wynik_zapisu({"skutek": "brak"}), "blad:brak-skutku")
        self.assertEqual(wn.wynik_zapisu({"skutek": "czesciowo"}), "czesciowo")
        self.assertEqual(wn.wynik_zapisu({"skutek": "ok"}), "ok")
        self.assertEqual(wn.wynik_zapisu({"komunikat": "x"}), "ok")

    def test_wynik_odmowy(self) -> None:
        self.assertEqual(wn.wynik_odmowy("blad-wykonania"), "blad:blad-wykonania")
        self.assertEqual(wn.wynik_odmowy("cel-zmienil-sie"), "odmowa:cel-zmienil-sie")

    def test_skutek_z_liczb(self) -> None:
        self.assertEqual([wn.skutek_z_liczb(3, n) for n in (3, 4, 2, 1, 0)], ["ok", "ok", "czesciowo", "czesciowo", "brak"])
        self.assertEqual(wn.skutek_z_liczb(0, 0), "ok")

    def test_kontrola_i_wynik_weryfikacji_do_slownika(self) -> None:
        kontrola = wn.Kontrola("usługa", "active", "failed", False)
        self.assertEqual(kontrola.jako_slownik(), {"nazwa": "usługa", "oczekiwane": "active", "zaobserwowane": "failed", "ok": False})
        wynik = wn.WynikWeryfikacji(False, [kontrola], trwa=True)
        self.assertEqual(wynik.jako_slownik(), {"passed": False, "trwa": True, "checks": [kontrola.jako_slownik()]})


if __name__ == "__main__":
    unittest.main()
