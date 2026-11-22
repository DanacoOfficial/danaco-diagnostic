# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Edytor plików w trybie porcjowym po stronie usługi: sesja zapisu, porcje wysyłania, limity, hasło, sprzątanie plików tymczasowych, trasy API."""

import hashlib
import io
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

from danaco_diagnostic import file_editor_chunked as c
from danaco_diagnostic import file_editor_chunked_service as cs
from danaco_diagnostic import file_editor_service as fs
from danaco_diagnostic import verifier_policy
from danaco_diagnostic.log import Dziennik
from danaco_diagnostic.explorer import BladPliku
from danaco_diagnostic.authentication import BladAkcji

from .base import ustawienia_probne
from .test_file_editor import CZAS, PodstawaEdytora
from .test_file_editor_chunked import SUMA, zastosuj
from .test_server import PodstawaSerwera
from .test_verifier_token import SerwerZTokenem, naglowek

ZRODLO = "10.0.0.5"
SERWER = "danaco-nexus"


class LokalnePliki:
    """Zamiennik `PlikiSerwerow`: operacje `edytor-duzy-*` wykonuje w tym procesie na plikach katalogu próbnego tymi samymi funkcjami, co serwer docelowy."""

    def __init__(self, zasady: Any, kosz: Path) -> None:
        self.wykonaj = c.wykonawca(mock.Mock(side_effect=AssertionError("operacja spoza trybu porcjowego")), kosz)
        self.zasady = zasady
        self.wywolania: list[str] = []
        self.strumienie: list[tuple[str, int]] = []

    def _uruchom(self, operacja: str, parametry: dict[str, Any], wejscie: bytes) -> dict[str, Any]:
        parametry = json.loads(json.dumps(parametry))
        try:
            wynik = self.wykonaj(operacja, parametry, self.zasady, io.BytesIO(wejscie), io.BytesIO())
        except BladPliku as blad:
            raise BladAkcji(blad.kod, blad.komunikat) from blad
        return json.loads(json.dumps(wynik))

    def json(self, serwer: str, operacja: str, parametry: dict[str, Any], wejscie: bytes | None = None, czas_s: float = 0) -> dict[str, Any]:
        self.wywolania.append(operacja)
        return self._uruchom(operacja, parametry, wejscie or b"")

    def strumien(self, serwer: str, operacja: str, parametry: dict[str, Any], rozmiar: int, zrodlo: Any, czas_s: float) -> dict[str, Any]:
        self.wywolania.append(operacja)
        self.strumienie.append((operacja, rozmiar))
        return self._uruchom(operacja, parametry, zrodlo.read(rozmiar))


def porcje(tekst: bytes, rozmiar: int) -> list[bytes]:
    """Podział nowej treści na porcje po najwyżej `rozmiar` znaków (granica na znaku, nigdy w jego środku)."""
    napis = tekst.decode("utf-8")
    return [napis[i:i + rozmiar].encode("utf-8") for i in range(0, len(napis), rozmiar)]


class PodstawaUslugiPorcjowej(PodstawaEdytora):
    def setUp(self) -> None:
        super().setUp()
        self.wiersze = [f"wiersz {i:05d} zażółć gęślą jaźń\n".encode() for i in range(600)]
        self.dane = b"".join(self.wiersze)
        self.duzy = self.praca / "duzy.log"
        self.duzy.write_bytes(self.dane)
        os.chmod(self.duzy, 0o640)
        self.wpisy: list[tuple[int, str]] = []
        dziennik = Dziennik(wyslij=lambda p, t: self.wpisy.append((p, t)))
        for modul in (fs, cs):
            zalozenie = mock.patch.object(modul, "dziennik", dziennik)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        self.czas = 1000.0
        self.uw = mock.Mock()
        self.pliki = LokalnePliki(self.z_koszem, self.kosz)
        self.ustaw_usluge()

    def ustaw_usluge(self, **ustawienia: Any) -> None:
        self.ustawienia = ustawienia_probne(self.katalog, **ustawienia)
        self.usluga = cs.ChunkedEditorService(lambda: self.ustawienia, self.pliki, self.uw, clock=lambda: self.czas)
        self.spool = self.ustawienia.katalog_edytora_duzego

    def poczatek_wiersza(self, numer: int) -> int:
        return sum(len(w) for w in self.wiersze[:numer])

    def lata_json(self, lata: list[tuple[int, int, bytes]]) -> list[dict[str, int]]:
        return [{"przesuniecie": p, "dlugosc_starego": d, "dlugosc_nowego": len(n)} for p, d, n in lata]

    def zacznij(self, lata: list[tuple[int, int, bytes]], plik: Path | None = None, zrodlo: str = ZRODLO, **reszta: Any) -> dict[str, Any]:
        plik = plik or self.duzy
        return self.usluga.begin(SERWER, {"sciezka": str(plik), "zmieniono_ns": self.wersja(plik), "lata": self.lata_json(lata), **reszta}, zrodlo)

    def wyslij(self, sesja: str, lata: list[tuple[int, int, bytes]], rozmiar_porcji: int = 100000, zrodlo: str = ZRODLO, od_numeru: int = 0) -> int:
        numer = od_numeru
        for indeks, (_, _, nowe) in enumerate(lata):
            for kawalek in porcje(nowe, rozmiar_porcji):
                self.usluga.chunk(sesja, numer, indeks, kawalek, zrodlo)
                numer += 1
        return numer

    def przygotuj(self, lata: list[tuple[int, int, bytes]], plik: Path | None = None, **reszta: Any) -> dict[str, Any]:
        sesja = self.zacznij(lata, plik, **reszta)["sesja"]
        self.wyslij(sesja, lata)
        return self.usluga.prepare(sesja, ZRODLO)

    def zapisz(self, podglad: dict[str, Any], **reszta: Any) -> dict[str, Any]:
        return self.usluga.save(SERWER, {"token": podglad["token"], **reszta}, ZRODLO)

    def kod(self, funkcja, *argumenty, **nazwane) -> str:
        with self.assertRaises(BladAkcji) as kontekst:
            funkcja(*argumenty, **nazwane)
        return kontekst.exception.kod

    def katalogi_sesji(self) -> list[str]:
        return sorted(p.name for p in self.spool.iterdir()) if self.spool.exists() else []

    def nazwy_w_katalogu(self) -> list[str]:
        return sorted(p.name for p in self.praca.iterdir())


LATY = [(0, 6, "WIERSZ".encode()), (3000, 40, "zmiana ąęł 😀\n".encode())]


class TestOdczytu(PodstawaUslugiPorcjowej):
    def test_otwarcie_dodaje_limity_hasla_i_odstep_sprawdzania(self) -> None:
        wynik = self.usluga.open(SERWER, {"sciezka": str(self.duzy)})
        self.assertEqual((wynik["rozmiar"], wynik["rodzaj"], wynik["wymaga_hasla"]), (len(self.dane), "text", False))
        self.assertEqual((wynik["porcja_maks_b"], wynik["lat_maks"], wynik["sprawdzanie_s"]), (8 * 1024 * 1024, 200, 15))

    def test_plik_chroniony_wymaga_hasla(self) -> None:
        self.ustaw_usluge(edytor_plikow={"chronione": [str(self.praca) + "/*"]})
        self.assertTrue(self.usluga.open(SERWER, {"sciezka": str(self.duzy)})["wymaga_hasla"])

    def test_odczyt_szukanie_i_wiersz_przekazuja_tylko_znane_pola(self) -> None:
        wynik = self.usluga.read(SERWER, {"sciezka": str(self.duzy), "przesuniecie": 0, "dlugosc": 4096, "obce": "pole", "serwer": "x"})
        self.assertEqual((wynik["przesuniecie"], wynik["rodzaj"]), (0, "text"))
        szukanie = self.usluga.search(SERWER, {"sciezka": str(self.duzy), "wzor": "wiersz 00042", "od": 0})
        self.assertEqual(szukanie["przesuniecie"], self.poczatek_wiersza(42))
        self.assertEqual(self.usluga.line(SERWER, {"sciezka": str(self.duzy), "numer": 43})["przesuniecie"], self.poczatek_wiersza(42))
        self.assertEqual(self.kod(self.usluga.read, SERWER, {"sciezka": "bez-ukosnika", "przesuniecie": 0}), "sciezka-niepoprawna")
        self.assertEqual(self.kod(self.usluga.read, SERWER, {"sciezka": str(self.duzy), "przesuniecie": -1}), "dane-niepoprawne")


class TestRozpoczeciaSesji(PodstawaUslugiPorcjowej):
    def test_sesja_ma_katalog_0700_plik_tymczasowy_i_opis_limitow(self) -> None:
        wynik = self.zacznij(LATY)
        self.assertEqual((wynik["lat"], wynik["bajty_nowe"], wynik["porcja_maks_b"], wynik["wygasa_s"]), (2, sum(len(n) for _, _, n in LATY), 8 * 1024 * 1024, 600))
        katalog = self.spool / wynik["sesja"]
        self.assertEqual(oct(katalog.stat().st_mode & 0o777), "0o700")
        self.assertTrue((katalog / "lata.bin").is_file())
        self.assertEqual(self.pliki.wywolania, ["edytor-duzy-stan"])
        self.assertEqual(self.duzy.read_bytes(), self.dane)

    def test_plik_zmieniony_od_otwarcia_nie_zaklada_sesji(self) -> None:
        parametry = {"sciezka": str(self.duzy), "zmieniono_ns": self.wersja(self.duzy), "lata": self.lata_json(LATY)}
        with self.duzy.open("ab") as plik:
            plik.write(b"inny proces\n")
        self.assertEqual(self.kod(self.usluga.begin, SERWER, parametry, ZRODLO), "plik-zmieniony")
        self.assertEqual(self.katalogi_sesji(), [])

    def test_plik_tylko_do_odczytu_krytyczny_i_dowiazany_nie_zaklada_sesji(self) -> None:
        os.chmod(self.duzy, 0o444)
        self.assertEqual(self.kod(self.zacznij, LATY), "brak-dostepu")
        os.chmod(self.duzy, 0o640)
        os.link(self.duzy, self.praca / "drugie")
        self.assertEqual(self.kod(self.zacznij, LATY), "brak-dostepu")
        self.assertEqual(self.katalogi_sesji(), [])

    def test_powyzej_1_gib_odmowa_z_komunikatem_po_polsku_i_bez_wysylania_danych(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            self.usluga.begin(SERWER, {"sciezka": str(self.duzy), "zmieniono_ns": self.wersja(self.duzy), "lata": [
                {"przesuniecie": 0, "dlugosc_starego": 0, "dlugosc_nowego": 1024 ** 3 + 1}]}, ZRODLO)
        self.assertEqual(kontekst.exception.kod, "za-duzy")
        self.assertIn("1 GiB", kontekst.exception.komunikat)
        with mock.patch.object(c, "MAX_FILE_B", 100):
            with self.assertRaises(BladAkcji) as kontekst:
                self.zacznij(LATY)
        self.assertEqual((kontekst.exception.kod, "1 GiB" in kontekst.exception.komunikat), ("za-duzy", True))
        self.assertEqual(self.katalogi_sesji(), [])

    def test_zle_lata(self) -> None:
        for lata in (None, [], [{"przesuniecie": 0}], [{"przesuniecie": 10 ** 9, "dlugosc_starego": 1, "dlugosc_nowego": 1}]):
            with self.subTest(lata=lata):
                self.assertEqual(self.kod(self.usluga.begin, SERWER, {"sciezka": str(self.duzy), "zmieniono_ns": self.wersja(self.duzy), "lata": lata}, ZRODLO), "dane-niepoprawne")
        self.assertEqual(self.kod(self.usluga.begin, SERWER, {"sciezka": str(self.duzy), "lata": self.lata_json(LATY)}, ZRODLO), "dane-niepoprawne")

    def test_limit_sesji_i_zastapienie_sesji_tego_samego_pliku(self) -> None:
        pierwsza = self.zacznij(LATY)["sesja"]
        druga = self.zacznij(LATY)["sesja"]
        self.assertEqual(self.katalogi_sesji(), [druga])
        self.assertNotEqual(pierwsza, druga)
        self.assertEqual(self.kod(self.usluga.chunk, pierwsza, 0, 0, b"WIERSZ", ZRODLO), "token-niewazny")
        pliki = []
        for i in range(cs.MAX_SESSIONS - 1):
            plik = self.praca / f"inny-{i}.log"
            plik.write_bytes(self.dane)
            pliki.append(plik)
            self.zacznij(LATY, plik)
        self.assertEqual(self.usluga.active_sessions(), cs.MAX_SESSIONS)
        ostatni = self.praca / "ostatni.log"
        ostatni.write_bytes(self.dane)
        self.assertEqual(self.kod(self.zacznij, LATY, ostatni), "session-limit")

    def test_za_malo_miejsca_w_katalogu_sesji_przed_rozpoczeciem(self) -> None:
        with mock.patch.object(cs.shutil, "disk_usage", return_value=SimpleNamespace(total=10 ** 12, used=0, free=1024)):
            self.assertEqual(self.kod(self.zacznij, LATY), "brak-miejsca")
        self.assertEqual(self.katalogi_sesji(), [])
        wolne = 10 * 1024 * 1024
        self.enterContext(mock.patch.object(cs, "SPARE_DISK_B", 1024))
        with mock.patch.object(cs.shutil, "disk_usage", return_value=SimpleNamespace(total=10 ** 12, used=0, free=wolne)):
            duza = [(0, 0, b"x" * (wolne * 6 // 10))]
            self.zacznij(duza)
            kolejny = self.praca / "kolejny.log"
            kolejny.write_bytes(self.dane)
            # Miejsce zarezerwowane przez pierwszą sesję (jeszcze nic nie przyjęła) liczy się do zajętego, więc druga się nie mieści.
            self.assertEqual(self.kod(self.zacznij, duza, kolejny), "brak-miejsca")
            self.assertEqual(self.usluga.active_sessions(), 1)


class TestPorcji(PodstawaUslugiPorcjowej):
    def test_porcje_po_kolei_zapisuja_sie_w_pliku_sesji_w_kolejnosci_lat(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        numer = self.wyslij(sesja, LATY, rozmiar_porcji=4)
        self.assertGreater(numer, 3)
        self.assertEqual((self.spool / sesja / "lata.bin").read_bytes(), b"".join(n for _, _, n in LATY))

    def test_odpowiedz_podaje_przyjete_i_pozostale_bajty(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        wynik = self.usluga.chunk(sesja, 0, 0, b"WIER", ZRODLO)
        self.assertEqual((wynik["numer"], wynik["przyjeto_b"], wynik["kompletne"]), (0, 4, False))
        self.assertEqual(wynik["pozostalo_b"], sum(len(n) for _, _, n in LATY) - 4)

    def test_porcja_poza_kolejnoscia_albo_do_innej_zmiany_jest_odrzucana(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        self.assertEqual(self.kod(self.usluga.chunk, sesja, 1, 0, b"WIER", ZRODLO), "chunk-out-of-order")
        self.assertEqual(self.kod(self.usluga.chunk, sesja, 0, 1, b"WIER", ZRODLO), "chunk-out-of-order")
        self.usluga.chunk(sesja, 0, 0, b"WIER", ZRODLO)
        self.assertEqual(self.kod(self.usluga.chunk, sesja, 2, 0, b"SZ", ZRODLO), "chunk-out-of-order")
        self.assertEqual((self.spool / sesja / "lata.bin").read_bytes(), b"WIER")

    def test_powtorzenie_ostatniej_porcji_jest_bezpieczne_ale_inna_tresc_pod_tym_samym_numerem_nie(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        self.usluga.chunk(sesja, 0, 0, b"WIER", ZRODLO)
        powtorzona = self.usluga.chunk(sesja, 0, 0, b"WIER", ZRODLO)
        self.assertEqual(powtorzona["przyjeto_b"], 4)
        self.assertEqual((self.spool / sesja / "lata.bin").read_bytes(), b"WIER")
        self.assertEqual(self.kod(self.usluga.chunk, sesja, 0, 0, b"XXXX", ZRODLO), "chunk-out-of-order")

    def test_porcje_nie_moga_przekroczyc_zadeklarowanej_dlugosci_zmiany(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        self.assertEqual(self.kod(self.usluga.chunk, sesja, 0, 0, b"WIERSZ-i-wiecej", ZRODLO), "chunk-too-large")

    def test_zla_tresc_porcji_i_limit_8_mib(self) -> None:
        sesja = self.zacznij([(0, 6, b"x" * 100)])["sesja"]
        for dane, kod in ((b"", "zle-zadanie"), (b"a\x00b", "dane-niepoprawne"), (b"\xff\xfe", "dane-niepoprawne"), ("ą".encode()[:1], "dane-niepoprawne"),
                          (b"x" * (cs.MAX_CHUNK_B + 1), "za-duzy")):
            with self.subTest(dane=dane[:6]):
                self.assertEqual(self.kod(self.usluga.chunk, sesja, 0, 0, dane, ZRODLO), kod)
        self.assertEqual((self.spool / sesja / "lata.bin").read_bytes(), b"")
        self.usluga.chunk(sesja, 0, 0, b"x" * 100, ZRODLO)

    def test_porcja_dokladnie_8_mib_jest_przyjmowana(self) -> None:
        nowe = b"a" * cs.MAX_CHUNK_B
        sesja = self.zacznij([(0, 6, nowe)])["sesja"]
        wynik = self.usluga.chunk(sesja, 0, 0, nowe, ZRODLO)
        self.assertEqual((wynik["przyjeto_b"], wynik["kompletne"]), (cs.MAX_CHUNK_B, True))

    def test_nowa_tresc_wieksza_niz_porcja_idzie_wieloma_porcjami(self) -> None:
        nowe = ("zażółć gęślą 😀\n" * 3000).encode()
        lata = [(0, 6, nowe)]
        with mock.patch.object(cs, "MAX_CHUNK_B", 10000):
            sesja = self.zacznij(lata)["sesja"]
            ostatni = self.wyslij(sesja, lata, rozmiar_porcji=2500)
            self.assertGreater(ostatni, 5)
            self.assertEqual(self.kod(self.usluga.chunk, sesja, ostatni, 0, b"x", ZRODLO), "chunk-out-of-order")
        podglad = self.usluga.prepare(sesja, ZRODLO)
        self.assertEqual(podglad["suma_po"], SUMA(zastosuj(self.dane, lata)))

    def test_inne_zrodlo_i_nieznana_sesja(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        self.assertEqual(self.kod(self.usluga.chunk, sesja, 0, 0, b"WIERSZ", "10.9.9.9"), "token-niewazny")
        self.assertEqual(self.kod(self.usluga.chunk, "a" * 32, 0, 0, b"WIERSZ", ZRODLO), "token-niewazny")
        self.assertEqual(self.kod(self.usluga.chunk, "../../etc", 0, 0, b"WIERSZ", ZRODLO), "token-niewazny")
        self.assertEqual(self.kod(self.usluga.chunk, None, 0, 0, b"WIERSZ", ZRODLO), "token-niewazny")

    def test_lata_bez_nowej_tresci_wymagaja_zero_porcji(self) -> None:
        lata = [(self.poczatek_wiersza(5), len(self.wiersze[5]), b""), (self.poczatek_wiersza(8), len(self.wiersze[8]), b"")]
        sesja = self.zacznij(lata)["sesja"]
        podglad = self.usluga.prepare(sesja, ZRODLO)
        self.assertEqual(podglad["suma_po"], SUMA(zastosuj(self.dane, lata)))
        self.assertTrue(podglad["token"])


class TestPodgladu(PodstawaUslugiPorcjowej):
    def test_podglad_ma_sumy_roznice_token_i_nie_zmienia_pliku(self) -> None:
        wynik = self.przygotuj(LATY)
        self.assertEqual((wynik["suma_przed"], wynik["suma_po"]), (SUMA(self.dane), SUMA(zastosuj(self.dane, LATY))))
        self.assertTrue(wynik["token"])
        self.assertEqual((wynik["ryzyko"], wynik["wymaga_hasla"], wynik["konflikt"]), ("niskie", False, False))
        self.assertEqual(wynik["wygasa_s"], 600)
        self.assertIn("+WIERSZ", wynik["lata"][0]["roznice"]["tekst"])
        self.assertEqual(self.duzy.read_bytes(), self.dane)
        self.assertEqual(self.pliki.strumienie[-1], ("edytor-duzy-przygotuj", sum(len(n) for _, _, n in LATY)))

    def test_niekompletne_wysylanie_nie_daje_podgladu_a_sesja_trwa(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        self.usluga.chunk(sesja, 0, 0, b"WIER", ZRODLO)
        self.assertEqual(self.kod(self.usluga.prepare, sesja, ZRODLO), "upload-incomplete")
        self.assertEqual(self.katalogi_sesji(), [sesja])
        self.usluga.chunk(sesja, 1, 0, b"SZ", ZRODLO)
        self.assertEqual(self.kod(self.usluga.prepare, sesja, ZRODLO), "upload-incomplete")
        self.usluga.chunk(sesja, 2, 1, LATY[1][2], ZRODLO)
        self.assertTrue(self.usluga.prepare(sesja, ZRODLO)["token"])

    def test_konflikt_po_zalozeniu_sesji_konczy_sesje_i_sprzata(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        self.wyslij(sesja, LATY)
        with self.duzy.open("ab") as plik:
            plik.write(b"ktos inny\n")
        wynik = self.usluga.prepare(sesja, ZRODLO)
        self.assertTrue(wynik["konflikt"])
        self.assertIsNone(wynik["token"])
        self.assertEqual(self.katalogi_sesji(), [])

    def test_brak_zmian_nie_daje_tokenu(self) -> None:
        wynik = self.przygotuj([(0, len(self.wiersze[0]), self.wiersze[0])])
        self.assertTrue(wynik["bez_zmian"])
        self.assertIsNone(wynik["token"])
        self.assertEqual(self.katalogi_sesji(), [])

    def test_plik_chroniony_oznacza_wymaganie_hasla_i_ryzyko(self) -> None:
        self.ustaw_usluge(edytor_plikow={"chronione": [str(self.praca) + "/*"]})
        wynik = self.przygotuj(LATY)
        self.assertTrue(wynik["wymaga_hasla"])
        self.assertEqual(wynik["ryzyko"], "wysokie")
        self.assertTrue(any("hasła" in o for o in wynik["ostrzezenia"]))

    def test_ostrzezenie_o_braku_kosza(self) -> None:
        self.pliki.zasady = self.bez_kosza
        wynik = self.przygotuj(LATY)
        self.assertIn("do kosza", " ".join(wynik["ostrzezenia"]))

    def test_nieznana_albo_obca_sesja(self) -> None:
        self.assertEqual(self.kod(self.usluga.prepare, "a" * 32, ZRODLO), "token-niewazny")
        sesja = self.zacznij(LATY)["sesja"]
        self.assertEqual(self.kod(self.usluga.prepare, sesja, "10.9.9.9"), "token-niewazny")


class TestZapisu(PodstawaUslugiPorcjowej):
    def test_zapis_zatwierdzonego_podgladu_z_kopia_w_koszu_i_wpisem_w_historii_bez_tresci(self) -> None:
        podglad = self.przygotuj(LATY)
        wynik = self.zapisz(podglad)
        oczekiwany = zastosuj(self.dane, LATY)
        self.assertEqual(self.duzy.read_bytes(), oczekiwany)
        self.assertTrue(wynik["suma_zgodna"])
        self.assertEqual((wynik["suma"], wynik["suma_przed"], wynik["lata"]), (SUMA(oczekiwany), SUMA(self.dane), 2))
        self.assertEqual(self.w_koszu()[0].read_bytes(), self.dane)
        self.assertEqual(self.katalogi_sesji(), [])
        tekst = "\n".join(t for _, t in self.wpisy)
        self.assertIn("akcja=pliki-zapisz", tekst)
        self.assertIn("wynik=ok", tekst)
        self.assertNotIn("zmiana ąęł", tekst)
        self.assertNotIn("WIERSZ", tekst)
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])

    def test_token_jest_jednorazowy(self) -> None:
        podglad = self.przygotuj(LATY)
        self.zapisz(podglad)
        self.assertEqual(self.kod(self.zapisz, podglad), "token-niewazny")

    def test_zapis_bez_podgladu_albo_przed_prepare_jest_odrzucany(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        self.wyslij(sesja, LATY)
        self.assertEqual(self.kod(self.usluga.save, SERWER, {"token": sesja}, ZRODLO), "session-busy")
        self.assertEqual(self.kod(self.usluga.save, SERWER, {"token": None}, ZRODLO), "token-niewazny")
        self.assertEqual(self.kod(self.usluga.save, SERWER, {"token": sesja}, "10.9.9.9"), "token-niewazny")
        self.assertEqual(self.duzy.read_bytes(), self.dane)

    def test_plik_chroniony_wymaga_hasla_sprawdzanego_wspolna_funkcja(self) -> None:
        self.ustaw_usluge(edytor_plikow={"chronione": [str(self.praca) + "/*"]})
        podglad = self.przygotuj(LATY)
        self.assertEqual(self.kod(self.zapisz, podglad), "haslo-wymagane")
        self.uw.sprawdz_haslo.side_effect = BladAkcji("zle-haslo", "Hasło jest niepoprawne.")
        self.assertEqual(self.kod(self.zapisz, podglad, haslo="zle"), "zle-haslo")
        self.assertEqual(self.duzy.read_bytes(), self.dane)
        self.assertEqual(self.katalogi_sesji(), [podglad["token"]])
        self.assertTrue(any("zdarzenie=haslo" in t and "wynik=odmowa:zle-haslo" in t for _, t in self.wpisy))
        self.uw.sprawdz_haslo.side_effect = None
        wynik = self.zapisz(podglad, haslo="dobre")
        self.uw.sprawdz_haslo.assert_called_with("dobre", ZRODLO)
        self.assertTrue(wynik["suma_zgodna"])
        tekst = "\n".join(t for _, t in self.wpisy)
        self.assertNotIn("dobre", tekst)
        self.assertNotIn("zle", tekst.replace("zle-haslo", ""))

    def test_plik_zmieniony_miedzy_podgladem_a_zapisem_to_plik_zmieniony_a_sesja_konczy_sie(self) -> None:
        podglad = self.przygotuj(LATY)
        self.duzy.write_bytes(self.dane[:-10] + b"zmiana poza\n")
        wynik = self.kod(self.zapisz, podglad)
        self.assertEqual(wynik, "plik-zmieniony")
        self.assertEqual(self.katalogi_sesji(), [])
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])
        self.assertEqual(self.w_koszu(), [])
        self.assertTrue(any("wynik=blad:plik-zmieniony" in t for _, t in self.wpisy))

    def test_bez_kosza_zapis_jest_wstrzymany_a_na_jawne_zadanie_idzie_bez_kopii(self) -> None:
        self.pliki.zasady = self.bez_kosza
        podglad = self.przygotuj(LATY)
        self.assertEqual(self.kod(self.zapisz, podglad), "bez-kosza")
        self.assertEqual(self.duzy.read_bytes(), self.dane)
        podglad = self.przygotuj(LATY)
        wynik = self.zapisz(podglad, bez_kopii=True)
        self.assertTrue(wynik["kopia_pominieta"])
        self.assertEqual(self.duzy.read_bytes(), zastosuj(self.dane, LATY))

    def test_bez_kopii_jest_ignorowane_gdy_kopia_jest_mozliwa(self) -> None:
        podglad = self.przygotuj(LATY)
        wynik = self.zapisz(podglad, bez_kopii=True)
        self.assertTrue(wynik["kopia"]["w_koszu"])

    def test_zapis_na_rozne_zakresy_z_wieloma_porcjami(self) -> None:
        lata = [(self.poczatek_wiersza(i * 50), len(self.wiersze[i * 50]), f"nowy wiersz {i} ąęśćżź\n".encode() * 40) for i in range(10)]
        sesja = self.zacznij(lata)["sesja"]
        self.wyslij(sesja, lata, rozmiar_porcji=700)
        podglad = self.usluga.prepare(sesja, ZRODLO)
        self.zapisz(podglad)
        self.assertEqual(self.duzy.read_bytes(), zastosuj(self.dane, lata))


class TestSprzatania(PodstawaUslugiPorcjowej):
    def test_anulowanie_usuwa_katalog_sesji_i_jest_idempotentne(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        self.wyslij(sesja, LATY)
        self.assertEqual(self.usluga.cancel(sesja, ZRODLO), {"anulowano": True})
        self.assertEqual(self.katalogi_sesji(), [])
        self.assertEqual(self.usluga.cancel(sesja, ZRODLO), {"anulowano": False})
        self.assertEqual(self.usluga.cancel(None, ZRODLO), {"anulowano": False})
        obca = self.zacznij(LATY)["sesja"]
        self.usluga.cancel(obca, "10.9.9.9")
        self.assertEqual(self.katalogi_sesji(), [obca])

    def test_wygasla_sesja_jest_usuwana_przy_nastepnym_wywolaniu_a_porcja_odnawia_waznosc(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        self.czas += 500
        self.usluga.chunk(sesja, 0, 0, b"WIER", ZRODLO)
        self.czas += 500
        self.usluga.chunk(sesja, 1, 0, b"SZ", ZRODLO)
        self.czas += 601
        self.assertEqual(self.kod(self.usluga.prepare, sesja, ZRODLO), "token-niewazny")
        self.assertEqual(self.katalogi_sesji(), [])

    def test_wygasniecie_podgladu_po_czasie_waznosci(self) -> None:
        podglad = self.przygotuj(LATY)
        self.czas += 601
        self.assertEqual(self.kod(self.zapisz, podglad), "token-niewazny")
        self.assertEqual(self.katalogi_sesji(), [])
        self.assertEqual(self.duzy.read_bytes(), self.dane)

    def test_start_uslugi_usuwa_osierocone_katalogi_sesji(self) -> None:
        for nazwa in ("stara-sesja-1", "stara-sesja-2"):
            katalog = self.spool / nazwa
            katalog.mkdir(parents=True)
            (katalog / "lata.bin").write_bytes(b"x" * 1000)
        (self.spool / "luzny-plik").write_bytes(b"x")
        self.assertEqual(len(self.katalogi_sesji()), 3)
        self.ustaw_usluge()
        self.assertEqual(self.katalogi_sesji(), [])
        self.assertEqual(self.usluga.active_sessions(), 0)

    def test_blad_zapisu_porcji_na_dysku_konczy_sesje(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        with mock.patch.object(cs.Path, "open", side_effect=OSError(28, "brak miejsca")):
            self.assertEqual(self.kod(self.usluga.chunk, sesja, 0, 0, b"WIER", ZRODLO), "blad-systemu")
        self.assertEqual(self.katalogi_sesji(), [])

    def test_blad_przygotowania_na_serwerze_docelowym_konczy_sesje(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        self.wyslij(sesja, LATY)
        with mock.patch.object(self.pliki, "strumien", side_effect=BladAkcji("serwer-niedostepny", "Brak połączenia SSH z serwerem.")):
            self.assertEqual(self.kod(self.usluga.prepare, sesja, ZRODLO), "serwer-niedostepny")
        self.assertEqual(self.katalogi_sesji(), [])

    def test_po_udanym_zapisie_nie_zostaje_nic_w_katalogu_sesji_ani_obok_pliku(self) -> None:
        self.zapisz(self.przygotuj(LATY))
        self.assertEqual(self.katalogi_sesji(), [])
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])


class TestTrasAPI(PodstawaSerwera):
    """Trasy `/api/file-editor/chunked/*` przez prawdziwy serwer HTTP: sesja, typy treści, limit porcji, cały obieg zapisu."""

    def setUp(self) -> None:
        super().setUp()
        self.praca = self.katalog / "praca"
        self.praca.mkdir()
        self.kosz = self.katalog / "kosz"
        self.kosz.mkdir()
        nakladka = self.katalog / "rm-kosz"
        nakladka.write_text(f'#!/bin/sh\n[ "$1" = -r ] && [ "$2" = -- ] || exit 9\nexec mv -- "$3" "{self.kosz}/2026-10-21T00-00-00-$$-1_$(basename "$3")"\n', encoding="utf-8")
        nakladka.chmod(0o755)
        from danaco_diagnostic.explorer import ZasadyKosza
        self.wiersze = [f"wiersz {i:05d} zażółć gęślą jaźń\n".encode() for i in range(600)]
        self.dane = b"".join(self.wiersze)
        self.duzy = self.praca / "duzy.log"
        self.duzy.write_bytes(self.dane)
        zalozenie = mock.patch.object(cs, "dziennik", Dziennik(wyslij=lambda p, t: self.wpisy.append((p, t))))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        zalozenie = mock.patch.object(fs, "dziennik", Dziennik(wyslij=lambda p, t: self.wpisy.append((p, t))))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.pliki = LokalnePliki(ZasadyKosza(nakladka), self.kosz)
        self.usluga.pliki = self.pliki
        self.usluga.edytor_porcjowy = cs.ChunkedEditorService(lambda: self.usluga.ustawienia, self.pliki, self.uw)
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def wersja(self) -> str:
        from danaco_diagnostic import explorer
        return explorer.wersja_pliku(os.stat(self.duzy))

    def surowe(self, sciezka: str, dane: bytes, naglowki: dict[str, str] | None = None) -> tuple[int, Any]:
        wszystkie = {"Content-Type": "application/octet-stream", **(self.naglowki if naglowki is None else naglowki)}
        status, _, tresc = self.zapytanie("POST", sciezka, naglowki=wszystkie, surowe=dane)
        return status, json.loads(tresc)

    def test_wszystkie_trasy_wymagaja_sesji(self) -> None:
        for trasa in ("open", "read", "search", "line", "begin", "prepare", "save", "cancel"):
            for naglowki in ({}, {"Origin": "null"}):
                with self.subTest(trasa=trasa, naglowki=naglowki):
                    status, _, dane = self.json("POST", "/api/file-editor/chunked/" + trasa, {"serwer": SERWER, "sciezka": str(self.duzy)}, naglowki)
                    self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        status, dane = self.surowe("/api/file-editor/chunked/chunk?sesja=" + "a" * 32 + "&numer=0&lata=0", b"x", {"Origin": "null"})
        self.assertEqual((status, dane["kod"]), (401, "sesja-wygasla"))
        self.assertEqual(self.pliki.wywolania, [])

    def test_otwarcie_odczyt_szukanie_i_wiersz(self) -> None:
        zadanie = {"serwer": SERWER, "sciezka": str(self.duzy)}
        status, _, otwarcie = self.json("POST", "/api/file-editor/chunked/open", zadanie, self.naglowki)
        self.assertEqual((status, otwarcie["rozmiar"], otwarcie["zapis"]["mozliwy"]), (200, len(self.dane), True))
        status, _, fragment = self.json("POST", "/api/file-editor/chunked/read", {**zadanie, "przesuniecie": 0, "dlugosc": 4096}, self.naglowki)
        self.assertEqual((status, fragment["przesuniecie"], fragment["rodzaj"]), (200, 0, "text"))
        status, _, trafienie = self.json("POST", "/api/file-editor/chunked/search", {**zadanie, "wzor": "wiersz 00300", "od": 0}, self.naglowki)
        self.assertEqual((status, trafienie["przesuniecie"]), (200, sum(len(w) for w in self.wiersze[:300])))
        status, _, wiersz = self.json("POST", "/api/file-editor/chunked/line", {**zadanie, "numer": 10}, self.naglowki)
        self.assertEqual((status, wiersz["przesuniecie"]), (200, sum(len(w) for w in self.wiersze[:9])))
        status, _, dane = self.json("POST", "/api/file-editor/chunked/read", {"sciezka": str(self.duzy), "przesuniecie": 0}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (404, "serwer-nieznany"))
        status, _, dane = self.json("POST", "/api/file-editor/chunked/read", {**zadanie, "przesuniecie": 0}, {"Origin": "https://obca.example"})
        self.assertEqual(status, 403)

    def test_caly_obieg_zapisu_porcjami_surowych_bajtow(self) -> None:
        lata = [(0, 6, "WIERSZ".encode()), (3000, 40, ("nowa treść ąę\n" * 500).encode())]
        opis = [{"przesuniecie": p, "dlugosc_starego": d, "dlugosc_nowego": len(n)} for p, d, n in lata]
        status, _, sesja = self.json("POST", "/api/file-editor/chunked/begin", {"serwer": SERWER, "sciezka": str(self.duzy), "zmieniono_ns": self.wersja(), "lata": opis}, self.naglowki)
        self.assertEqual((status, sesja["porcja_maks_b"]), (200, 8 * 1024 * 1024))
        adres = f"/api/file-editor/chunked/chunk?sesja={sesja['sesja']}"
        numer = 0
        for indeks, (_, _, nowe) in enumerate(lata):
            for kawalek in porcje(nowe, 2000):
                status, dane = self.surowe(f"{adres}&numer={numer}&lata={indeks}", kawalek)
                self.assertEqual(status, 200, dane)
                numer += 1
        self.assertTrue(dane["kompletne"])
        status, _, podglad = self.json("POST", "/api/file-editor/chunked/prepare", {"sesja": sesja["sesja"]}, self.naglowki)
        self.assertEqual((status, podglad["konflikt"], bool(podglad["token"])), (200, False, True))
        status, _, zapis = self.json("POST", "/api/file-editor/chunked/save", {"serwer": SERWER, "token": podglad["token"]}, self.naglowki)
        self.assertEqual((status, zapis["suma_zgodna"]), (200, True))
        self.assertEqual(self.duzy.read_bytes(), zastosuj(self.dane, lata))
        self.assertEqual(self.usluga.zmiany_kosza, [(SERWER, False)])
        self.assertTrue(any("akcja=pliki-zapisz" in t and "wynik=ok" in t for _, t in self.wpisy))
        status, _, dane = self.json("POST", "/api/file-editor/chunked/save", {"serwer": SERWER, "token": podglad["token"]}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (403, "token-niewazny"))
        self.assertEqual(self.usluga.edytor_porcjowy.active_sessions(), 0)

    def test_porcja_musi_byc_surowymi_bajtami_w_limicie_z_poprawnym_adresem(self) -> None:
        opis = [{"przesuniecie": 0, "dlugosc_starego": 6, "dlugosc_nowego": 6}]
        _, _, sesja = self.json("POST", "/api/file-editor/chunked/begin", {"serwer": SERWER, "sciezka": str(self.duzy), "zmieniono_ns": self.wersja(), "lata": opis}, self.naglowki)
        adres = f"/api/file-editor/chunked/chunk?sesja={sesja['sesja']}&numer=0&lata=0"
        status, _, dane = self.json("POST", adres, {"tresc": "WIERSZ"}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        status, dane = self.surowe(adres, b"")
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))
        for zly_adres in ("/api/file-editor/chunked/chunk", "/api/file-editor/chunked/chunk?sesja=x&numer=0&lata=0",
                          f"/api/file-editor/chunked/chunk?sesja={sesja['sesja']}&numer=a&lata=0", f"/api/file-editor/chunked/chunk?sesja={sesja['sesja']}&numer=0"):
            with self.subTest(adres=zly_adres):
                self.assertEqual(self.surowe(zly_adres, b"WIERSZ")[0], 400)
        # Nagłówek zapowiada porcję większą niż 8 MiB, ale treści nie wysyłamy: usługa odmawia na podstawie nagłówka, zanim cokolwiek przeczyta.
        status, _, tresc = self.zapytanie("POST", adres, naglowki={"Content-Type": "application/octet-stream", "Content-Length": str(8 * 1024 * 1024 + 1), **self.naglowki})
        dane = json.loads(tresc)
        self.assertEqual((status, dane["kod"]), (413, "za-duzy"))
        self.assertIn("8 MiB", dane["komunikat"])
        status, dane = self.surowe(adres, b"WIERSZ")
        self.assertEqual((status, dane["przyjeto_b"]), (200, 6))
        status, dane = self.surowe(adres.replace("numer=0", "numer=5"), b"WIERSZ")
        self.assertEqual((status, dane["kod"]), (409, "chunk-out-of-order"))
        status, dane = self.surowe(adres, b"WIERSZ", {"Origin": "https://obca.example", "Authorization": self.naglowki["Authorization"]})
        self.assertEqual(status, 403)

    def test_zle_zadania_i_kody_bledow_trybu_porcjowego(self) -> None:
        zadanie = {"serwer": SERWER, "sciezka": str(self.duzy), "zmieniono_ns": self.wersja()}
        status, _, dane = self.json("POST", "/api/file-editor/chunked/begin", {**zadanie, "lata": [{"przesuniecie": 0, "dlugosc_starego": 0, "dlugosc_nowego": 1024 ** 3 + 1}]}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (413, "za-duzy"))
        status, _, dane = self.json("POST", "/api/file-editor/chunked/prepare", {"sesja": "a" * 32}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (403, "token-niewazny"))
        status, _, dane = self.json("POST", "/api/file-editor/chunked/cancel", {"sesja": "a" * 32}, self.naglowki)
        self.assertEqual((status, dane["anulowano"]), (200, False))
        status, _, dane = self.json("POST", "/api/file-editor/chunked/begin", {"serwer": SERWER, "sciezka": str(self.duzy)}, self.naglowki)
        self.assertEqual(status, 400)
        status, _, dane = self.json("POST", "/api/file-editor/chunked/open", {"serwer": SERWER, "sciezka": str(self.duzy), "wypelnienie": "x" * 50000}, self.naglowki)
        self.assertEqual((status, dane["kod"]), (400, "zle-zadanie"))

    def test_trasy_porcjowe_sa_zamkniete_dla_konta_probnego(self) -> None:
        from danaco_diagnostic import server as modul
        for trasa in ("open", "read", "search", "line", "begin", "chunk", "prepare", "save", "cancel"):
            self.assertFalse(modul.trasa_dla_dowodow("POST", "/api/file-editor/chunked/" + trasa), trasa)

    def tearDown(self) -> None:
        shutil.rmtree(self.usluga.ustawienia.katalog_edytora_duzego, ignore_errors=True)
        super().tearDown()


POMOCNIK_PROCESU = Path(__file__).resolve().parent / "large_file_editor" / "file_editor_chunked_process.py"


class TestPrzezProces(PodstawaUslugiPorcjowej):
    """Cały obieg przez prawdziwe procesy operacji (`PlikiSerwerow` uruchamia osobny proces, parametry w pierwszym wierszu wejścia, dane w dalszych bajtach)."""

    def setUp(self) -> None:
        super().setUp()
        import subprocess
        import sys

        from danaco_diagnostic.server_files import PlikiSerwerow

        self.plik_pamieci = self.katalog / "pamiec.jsonl"
        srodowisko = dict(os.environ, DANACO_PROBA_KOSZ=str(self.kosz), DANACO_PROBA_NAKLADKA=str(self.katalog / "rm-kosz"), DANACO_PROBA_PAMIEC=str(self.plik_pamieci),
                          PYTHONDONTWRITEBYTECODE="1")

        def uruchom(polecenie: list[str], **nazwane: Any) -> Any:
            nazwane["env"] = srodowisko
            return subprocess.Popen([sys.executable, "-I", str(POMOCNIK_PROCESU), polecenie[-2]], **nazwane)

        self.pliki = PlikiSerwerow(lambda: self.ustawienia, mock.Mock(), uruchom=uruchom)
        self.ustaw_usluge()

    def test_odczyt_szukanie_i_zapis_przez_procesy_z_kopia_w_koszu(self) -> None:
        self.assertEqual(self.usluga.read(SERWER, {"sciezka": str(self.duzy), "przesuniecie": 0, "dlugosc": 4096})["rodzaj"], "text")
        self.assertEqual(self.usluga.search(SERWER, {"sciezka": str(self.duzy), "wzor": "wiersz 00042", "od": 0})["przesuniecie"], self.poczatek_wiersza(42))
        podglad = self.przygotuj(LATY)
        self.assertEqual(podglad["suma_po"], SUMA(zastosuj(self.dane, LATY)))
        wynik = self.zapisz(podglad)
        self.assertTrue(wynik["suma_zgodna"])
        self.assertEqual(self.duzy.read_bytes(), zastosuj(self.dane, LATY))
        self.assertEqual(self.w_koszu()[0].read_bytes(), self.dane)
        self.assertEqual(self.katalogi_sesji(), [])
        wpisy = [json.loads(w) for w in self.plik_pamieci.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([w["operacja"] for w in wpisy][-2:], ["edytor-duzy-przygotuj", "edytor-duzy-zapisz"])
        self.assertTrue(all(w["kod"] == 0 for w in wpisy))

    def test_odmowa_procesu_trafia_do_uzytkownika_z_kodem_a_nie_zostawia_sesji(self) -> None:
        podglad = self.przygotuj(LATY)
        self.duzy.write_bytes(self.dane + b"x")
        self.assertEqual(self.kod(self.zapisz, podglad), "plik-zmieniony")
        self.assertEqual(self.katalogi_sesji(), [])
        self.assertEqual(self.nazwy_w_katalogu(), ["duzy.log", "ustawienia.conf"])

    def test_strumien_nie_przekazuje_wiecej_niz_zadeklarowano_i_zglasza_przerwanie(self) -> None:
        sesja = self.zacznij(LATY)["sesja"]
        self.wyslij(sesja, LATY)
        plik = self.spool / sesja / "lata.bin"
        with plik.open("rb") as zrodlo:
            from danaco_diagnostic.authentication import BladAkcji as Blad
            with self.assertRaises(Blad) as kontekst:
                self.pliki.strumien(SERWER, "edytor-duzy-przygotuj", {"sciezka": str(self.duzy), "zmieniono_ns": self.wersja(self.duzy), "lata": self.lata_json(LATY)},
                                    sum(len(n) for _, _, n in LATY) + 50, zrodlo, 60)
        self.assertEqual(kontekst.exception.kod, "przerwane")


class TestTokenuWeryfikatora(SerwerZTokenem):
    """Token weryfikatora tylko odczytuje, a treść plików jest dla niego zamknięta: żadna trasa trybu porcjowego (odczyt fragmentów, szukanie, sesja zapisu, porcje)
    nie jest dostępna ani jako odczyt POST, ani jako zapis, i żadna nie dociera do usługi edytora."""

    TRASY = tuple("/api/file-editor/chunked/" + trasa for trasa in ("open", "read", "search", "line", "begin", "chunk", "prepare", "save", "cancel"))

    def setUp(self) -> None:
        super().setUp()
        self.edytor = mock.MagicMock()
        self.usluga.edytor_porcjowy = self.edytor

    def test_wszystkie_trasy_porcjowe_daja_403_z_tokenem_i_nie_docieraja_do_uslugi(self) -> None:
        for sciezka in self.TRASY:
            with self.subTest(sciezka=sciezka):
                status, _, dane = self.z_tokenem("POST", sciezka, {"serwer": "danaco-nexus", "sciezka": "/srv/data/duzy.log", "sesja": "a" * 32})
                self.assertEqual((status, dane["kod"], dane["ok"]), (403, "verifier-read-only", False))
        status, _, dane = self.z_tokenem("POST", "/api/file-editor/chunked/chunk?sesja=" + "a" * 32 + "&numer=0&lata=0", None,
                                         {"Content-Type": "application/octet-stream", "Content-Length": "1"})
        self.assertEqual((status, dane["kod"]), (403, "verifier-read-only"))
        self.assertEqual(self.edytor.mock_calls, [])

    def test_tras_porcjowych_nie_ma_na_listach_odczytu_tokenu(self) -> None:
        for sciezka in self.TRASY:
            self.assertNotIn(sciezka, verifier_policy.POST_READ_ROUTES, sciezka)
            self.assertFalse(verifier_policy.post_read_route(sciezka), sciezka)
            self.assertFalse(verifier_policy.route_allowed(sciezka), sciezka)
            self.assertNotIn(sciezka, verifier_policy.EXACT_ROUTES, sciezka)
            self.assertFalse(sciezka.startswith(verifier_policy.PREFIX_ROUTES), sciezka)
        self.assertFalse([s for s in verifier_policy.POST_READ_ROUTES if s.startswith("/api/file-editor/")])

    def test_metody_get_head_na_trasach_porcjowych_tez_sa_zamkniete(self) -> None:
        for metoda in ("GET", "HEAD"):
            for sciezka in self.TRASY:
                with self.subTest(metoda=metoda, sciezka=sciezka):
                    self.assertEqual(self.zapytanie(metoda, sciezka, naglowki=naglowek(self.token))[0], 403)
        self.assertEqual(self.edytor.mock_calls, [])
