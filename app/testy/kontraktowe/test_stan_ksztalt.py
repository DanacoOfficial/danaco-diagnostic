"""Kontrakt kształtu stanu (`kontrakt/stan-ksztalt.json`): klucze stanu zbiorczego `GET /api/stan` i pola pierwszego poziomu każdej
sekcji stanu serwera. Plik powstał jednorazowo ze stanu próbnego (`python3 -m testy.kontraktowe.test_stan_ksztalt --zapisz`) i zmienia się
tylko świadomie, razem z opisem w raporcie: zmiana kształtu stanu to zmiana kontraktu zewnętrznego (strona, sąsiedzi, asystent)."""

import json
import sys
import unittest
from pathlib import Path
from typing import Any

from danaco_diagnostic import stan as modul_stanu

from testy.podstawa import FalszywyProc, PrzypadekZKatalogiem
from testy.pomoce.stan_probny import stan_zbiorczy

PLIK_KONTRAKTU = Path(__file__).with_name("kontrakt") / "stan-ksztalt.json"
# Sekcje zbierane na serwerze, których stan próbny strony nie modeluje (strona pokazuje je tylko z prawdziwego stanu).
SEKCJE_POZA_STANEM_PROBNYM = ("danaco_config", "kontrole")


def ksztalt_sekcji(wartosc: Any) -> dict[str, Any]:
    """Opis pierwszego poziomu sekcji: pola słownika, pola elementu listy albo typ wartości prostej."""
    if isinstance(wartosc, dict):
        return {"pola": sorted(wartosc)}
    if isinstance(wartosc, list):
        pierwszy = wartosc[0] if wartosc else None
        return {"lista": sorted(pierwszy) if isinstance(pierwszy, dict) else []}
    return {"typ": type(wartosc).__name__}


def ksztalt_stanu(zbiorczy: dict[str, Any]) -> dict[str, Any]:
    """Kształt kontraktu ze stanu zbiorczego: klucze pierwszego poziomu i sekcje serwera źródłowego (pełny stan próbny)."""
    serwer = zbiorczy["serwery"][zbiorczy["zrodlo"]]
    return {"stan_zbiorczy": sorted(zbiorczy), "serwer": {sekcja: ksztalt_sekcji(wartosc) for sekcja, wartosc in sorted(serwer.items())}}


def zapisz_kontrakt() -> None:
    PLIK_KONTRAKTU.parent.mkdir(parents=True, exist_ok=True)
    PLIK_KONTRAKTU.write_text(json.dumps(ksztalt_stanu(stan_zbiorczy(["http://127.0.0.1:18999"])), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


class TestKsztaltuStanu(PrzypadekZKatalogiem):
    def kontrakt(self) -> dict[str, Any]:
        return json.loads(PLIK_KONTRAKTU.read_text(encoding="utf-8"))

    def test_stan_probny_ma_ksztalt_z_kontraktu(self) -> None:
        self.assertEqual(ksztalt_stanu(stan_zbiorczy(["http://127.0.0.1:18999"])), self.kontrakt())

    def test_drugi_serwer_stanu_probnego_ma_te_same_sekcje(self) -> None:
        zbiorczy = stan_zbiorczy(["http://127.0.0.1:18999"])
        for nazwa, serwer in zbiorczy["serwery"].items():
            with self.subTest(serwer=nazwa):
                self.assertEqual(sorted(serwer), sorted(self.kontrakt()["serwer"]))

    def test_zebrany_stan_serwera_ma_sekcje_z_kontraktu(self) -> None:
        """Prawdziwe zbieranie (fałszywy /proc, polecenia bez wyników, bez Dockera i agentów) daje dokładnie sekcje z kontraktu
        oraz te, których stan próbny nie modeluje; sekcja bez źródła jest `niedostepne`, ale nigdy nie znika."""
        proc = FalszywyProc(self.katalog)
        k = self.kontekst(proc=proc, korzen=self.katalog, wykonawca=lambda argv, czas_s: (1, ""), zapisuje_historie_alarmow=False)
        wynik = modul_stanu.zbierz_serwer(k)
        self.assertEqual(sorted(wynik), sorted([*self.kontrakt()["serwer"], *SEKCJE_POZA_STANEM_PROBNYM]))
        self.assertEqual((wynik["serwer"], wynik["osiagalny"]), (k.ustawienia.serwer, True))
        self.assertIsInstance(wynik["alarmy"], list)
        self.assertEqual(sorted(wynik["trend"]), ["krok_s", "punkty"])


if __name__ == "__main__":
    if "--zapisz" in sys.argv[1:]:
        zapisz_kontrakt()
        print(f"Zapisano {PLIK_KONTRAKTU}")
    else:
        unittest.main()
