"""Tabele kontraktu w dokumentach (projekt architektury, rozdz. E.2): trasy, kody błędów, podpolecenia, akcje, pola ustawień, jednostki systemd
i narzędzia leżą w dokumentach między znacznikami `<!-- generowane: … -->` i `<!-- koniec -->` i są wynikiem generatora
`narzedzia/dokumentacja/tabela_tras.py` z plików `testy/kontraktowe/kontrakt/*.json`. Test porównuje dokument z generatorem, więc nowa trasa,
akcja, kod błędu albo pole ustawień nie przejdzie bez odświeżenia dokumentów (`python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`).

Poza tabelami generowanymi dokumenty mają ręczne opisy; sprawdzane jest to, co da się sprawdzić maszynowo: trasy opisane ręcznie istnieją
w kontrakcie, a pola ustawień i kody błędów wymienione w opisach też."""

import json
import re
import unittest

from . import KORZEN_REPOZYTORIUM, wczytaj_narzedzie

narzedzie = wczytaj_narzedzie("tabela_tras")
KONTRAKT = narzedzie.wczytaj_kontrakt()
OPISY = narzedzie.wczytaj_opisy()


def czytaj(dokument: str) -> str:
    return (KORZEN_REPOZYTORIUM / dokument).read_text(encoding="utf-8")


def poza_blokami(tekst: str) -> str:
    """Tekst dokumentu bez bloków generowanych (zostaje to, co napisał człowiek)."""
    return narzedzie.WZOR_BLOKU.sub("", tekst)


def sekcja(tekst: str, naglowek: str) -> str:
    """Tekst od nagłówka do następnego nagłówka tego samego albo wyższego poziomu."""
    poziom = len(naglowek) - len(naglowek.lstrip("#"))
    wzor = re.compile(rf"^{re.escape(naglowek)}\s*$(.*?)(?=^#{{1,{poziom}}} |\Z)", re.DOTALL | re.MULTILINE)
    trafienie = wzor.search(tekst)
    assert trafienie, f"brak sekcji {naglowek!r}"
    return trafienie.group(1)


class TestGeneratora(unittest.TestCase):
    def test_tabele_w_dokumentach_rowne_wynikowi_generatora(self) -> None:
        self.assertEqual(narzedzie.przetworz(zapisz=False), [], "Odśwież dokumenty: python3 narzedzia/dokumentacja/tabela_tras.py --zapisz")

    def test_opisy_obejmuja_cala_zawartosc_kontraktu_i_nic_ponad_nia(self) -> None:
        self.assertEqual(narzedzie.brakujace_opisy(KONTRAKT, OPISY), [])

    def test_kazdy_blok_generowany_wystepuje_w_dokumencie_dokladnie_raz(self) -> None:
        for dokument, nazwy in narzedzie.bloki_dokumentow().items():
            znalezione = [m.group("nazwa") for m in narzedzie.WZOR_BLOKU.finditer(czytaj(dokument))]
            with self.subTest(dokument=dokument):
                self.assertEqual(sorted(znalezione), sorted(nazwy))

    def test_generator_jest_deterministyczny_i_idempotentny(self) -> None:
        for nazwa in narzedzie.GENERATORY:
            with self.subTest(blok=nazwa):
                self.assertEqual(narzedzie.blok(nazwa, KONTRAKT, OPISY), narzedzie.blok(nazwa, KONTRAKT, OPISY))
        for dokument, nazwy in narzedzie.bloki_dokumentow().items():
            tekst = czytaj(dokument)
            self.assertEqual(narzedzie.zastap_bloki(tekst, nazwy, KONTRAKT, OPISY, dokument), tekst)

    def test_tabela_tras_ma_wiersz_dla_kazdej_trasy_kontraktu(self) -> None:
        blok = narzedzie.blok("trasy", KONTRAKT, OPISY)
        for trasa in KONTRAKT["trasy-api"]:
            with self.subTest(trasa=(trasa["metoda"], trasa["sciezka"])):
                self.assertIn(f"| {trasa['metoda']} | `{trasa['sciezka']}` |", blok)

    def test_tabela_kodow_ma_wszystkie_kody_ze_statusem_liczbowym(self) -> None:
        blok = narzedzie.blok("kody-bledow", KONTRAKT, OPISY)
        for kod in KONTRAKT["kody-bledow"]:
            self.assertIn(f"| `{kod}` | ", blok)
        self.assertIn("| `haslo-zablokowane` | 423 Locked |", blok)

    def test_tabela_akcji_ma_wszystkie_akcje_i_ich_cechy(self) -> None:
        blok = narzedzie.blok("akcje", KONTRAKT, OPISY)
        for akcja in KONTRAKT["akcje"]["AKCJE"]:
            self.assertEqual(blok.count(f"| `{akcja}` |"), 1, akcja)
        self.assertRegex(blok, r"\| `model-account-reveal` \| tylko na serwerze strony \|")
        self.assertRegex(blok, r"\| `ustaw-haslo-konta` \| z sekretem \|")

    def test_tabela_podpolecen_ma_wszystkie_podpolecenia_programu(self) -> None:
        blok = narzedzie.blok("podpolecenia", KONTRAKT, OPISY)
        podpolecenia = KONTRAKT["podpolecenia"]["podpolecenia"]
        self.assertEqual(len(podpolecenia), 15)
        for nazwa in podpolecenia:
            self.assertIn(f"| `{nazwa}` |", blok)

    def test_tabela_pol_ustawien_ma_wszystkie_pola_najwyzszego_poziomu(self) -> None:
        blok = narzedzie.blok("ustawienia-pola", KONTRAKT, OPISY)
        for pole in KONTRAKT["ustawienia-pola"]["najwyzszy_poziom"]:
            self.assertIn(f"| `{pole}` | ", blok)


class TestFormatowania(unittest.TestCase):
    def test_rozmiary_w_binarnych_jednostkach(self) -> None:
        self.assertEqual(narzedzie.rozmiar(16384), "16 KiB")
        self.assertEqual(narzedzie.rozmiar(2 * 1024 * 1024), "2 MiB")
        self.assertEqual(narzedzie.rozmiar(7_000_000), "7 000 000 B")

    def test_liczebniki_polskie(self) -> None:
        formy = ("trasę", "trasy", "tras")
        wyniki = {n: narzedzie.liczba_slownie(n, formy) for n in (1, 2, 5, 12, 22, 25, 144, 194, 212)}
        self.assertEqual(wyniki, {1: "1 trasę", 2: "2 trasy", 5: "5 tras", 12: "12 tras", 22: "22 trasy", 25: "25 tras", 144: "144 trasy", 194: "194 trasy", 212: "212 tras"})

    def test_komorka_tabeli_nie_zawiera_kresek_pionowych_ani_nowych_wierszy(self) -> None:
        self.assertEqual(narzedzie.komorka("a|b\nc"), "a\\|b c")

    def test_brak_znacznika_albo_jego_powtorzenie_to_blad(self) -> None:
        with self.assertRaises(narzedzie.BladDokumentacji):
            narzedzie.zastap_bloki("bez znaczników", ["akcje"], KONTRAKT, OPISY, "x.md")
        podwojny = "<!-- generowane: akcje -->\n<!-- koniec -->\n<!-- generowane: akcje -->\n<!-- koniec -->\n"
        with self.assertRaises(narzedzie.BladDokumentacji):
            narzedzie.zastap_bloki(podwojny, ["akcje"], KONTRAKT, OPISY, "x.md")

    def test_brak_opisu_akcji_i_opis_bez_akcji_sa_wykrywane(self) -> None:
        kontrakt = json.loads(json.dumps(KONTRAKT))
        kontrakt["akcje"]["AKCJE"].append("nowa-akcja")
        problemy = narzedzie.brakujace_opisy(kontrakt, OPISY)
        self.assertEqual(problemy, ["akcje: brak opisu dla nowa-akcja"])
        opisy = json.loads(json.dumps(OPISY))
        opisy["akcje"]["stara-akcja"] = {"domena": "zarzadzanie", "opis": "x"}
        self.assertEqual(narzedzie.brakujace_opisy(KONTRAKT, opisy), ["akcje: opis bez pozycji w kontrakcie: stara-akcja"])


class TestRecznychOpisow(unittest.TestCase):
    def test_trasy_opisane_recznie_istnieja_w_kontrakcie(self) -> None:
        istniejace = {(t["metoda"], t["sciezka"]) for t in KONTRAKT["trasy-api"]}
        tekst = sekcja(czytaj("dokumentacja/kontrakt-api.md"), "### Opis odpowiedzi")
        opisane = set()
        for wiersz in tekst.splitlines():
            if wiersz.startswith("| `"):
                opisane.update((m.group(1), m.group(2)) for m in re.finditer(r"(GET|POST) (/[A-Za-z0-9_./-]*)(?![A-Za-z0-9_./<-])", wiersz.split("|")[1]))
        self.assertGreater(len(opisane), 40)
        self.assertEqual(sorted(opisane - istniejace), [], "Trasa opisana w dokumencie, której nie ma w kontrakcie")

    def test_kazde_pole_ustawien_najwyzszego_poziomu_ma_opis_recznie(self) -> None:
        tekst = poza_blokami(czytaj("dokumentacja/ustawienia.md"))
        brak = [pole for pole in KONTRAKT["ustawienia-pola"]["najwyzszy_poziom"] if f"`{pole}`" not in tekst]
        self.assertEqual(brak, [], "Pole ustawień bez opisu w dokumentacja/ustawienia.md (poza tabelą generowaną)")

    def test_kody_bledow_opisane_recznie_istnieja_w_kontrakcie(self) -> None:
        tekst = sekcja(czytaj("dokumentacja/kontrakt-api.md"), "### Kody według obszarów")
        wymienione = set(re.findall(r"`([a-z]+(?:-[a-z0-9]+)+|[a-z]{4,})`", tekst))
        self.assertGreater(len(wymienione), 50)
        self.assertEqual(sorted(k for k in wymienione if k not in KONTRAKT["kody-bledow"]), [], "Kod błędu opisany w dokumencie, którego nie ma w kontrakcie")

    def test_akcje_wymienione_w_opisie_regul_istnieja_w_kontrakcie(self) -> None:
        tekst = sekcja(czytaj("dokumentacja/akcje.md"), "## Reguły i wykonanie najważniejszych akcji")
        pierwsze_komorki = [w.split("|")[1] for w in tekst.splitlines() if w.startswith("| `")]
        wymienione = {a for komorka in pierwsze_komorki for a in re.findall(r"`([a-z][a-z-]+)`", komorka)}
        self.assertGreater(len(wymienione), 25)
        self.assertEqual(sorted(a for a in wymienione if a not in KONTRAKT["akcje"]["AKCJE"]), [], "Akcja opisana w dokumencie, której nie ma w kontrakcie")


if __name__ == "__main__":
    unittest.main()
