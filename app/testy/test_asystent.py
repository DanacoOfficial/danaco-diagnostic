"""Asystent AI: maskowanie, zapytania, propozycje napraw, strumień Claude Code, konta, uruchamianie bez treści w argumentach i mowa."""

import dataclasses
import io
import json
import re
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import asystent, asystent_proces
from danaco_diagnostic.asystent import Asystent, Tlumacz, nazwy_kont, przygotuj_zapytanie, skrot_stanu, wyciagnij_propozycje, zamaskuj
from danaco_diagnostic.dziennik import Dziennik
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import ustawienia_probne

TAJNE_PYTANIE = "pytanie-z-unikalna-trescia-8841"
TOKEN_PROBNY_1 = "sk-ant-oat01-" + "A" * 70
TOKEN_PROBNY_2 = "sk-ant-oat01-" + "B" * 70


def wiersz(**pola: Any) -> str:
    return json.dumps(pola, ensure_ascii=False) + "\n"


def tekst_delta(tekst: str) -> str:
    return wiersz(type="stream_event", event={"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": tekst}})


def wynik_ok(tekst: str) -> str:
    return wiersz(type="result", subtype="success", is_error=False, result=tekst, session_id="s")


def strumien_prosty(tekst: str = "Wszystko działa.") -> list[str]:
    return [wiersz(danaco="konto", nazwa="x"), wiersz(type="system", subtype="init", session_id="s"), tekst_delta(tekst), wynik_ok(tekst)]


BLOK_AKCJI = '```akcja\n{"serwer": "danaco-nexus", "akcja": "restart-uslugi", "cel": {"jednostka": "danaco-caddy.service"}, "powod": "Usługa się zawiesza."}\n```'


class Wejscie(io.BytesIO):
    """Standardowe wejście procesu próbnego: po zamknięciu zachowuje to, co zapisano."""

    def close(self) -> None:
        self.zamkniete = True


class ProcesProbny:
    def __init__(self, wiersze: list[str], kod: int = 0, blokuj: threading.Event | None = None) -> None:
        self.stdin = Wejscie()
        self._wiersze = wiersze
        self.returncode = kod
        self._blokuj = blokuj
        self.zabity = False
        self.stdout = self._wyjscie()

    def _wyjscie(self):
        for linia in self._wiersze:
            yield linia
        if self._blokuj is not None:
            self._blokuj.wait(5)

    def poll(self) -> int | None:
        return None if not self.zabity and self._blokuj is not None and not self._blokuj.is_set() else self.returncode

    def kill(self) -> None:
        self.zabity = True
        if self._blokuj is not None:
            self._blokuj.set()

    def wait(self, timeout: float | None = None) -> int:
        return self.returncode

    def communicate(self, wejscie: bytes | None = None, timeout: float | None = None) -> tuple[bytes, bytes]:
        self.stdin.write(wejscie or b"")
        return self.wyjscie_binarne, b""

    wyjscie_binarne = b""


class Uruchamiacz:
    """Podstawia procesy próbne jeden po drugim i zapamiętuje polecenia, środowisko oraz to, co trafiło na wejście."""

    def __init__(self, *procesy: ProcesProbny) -> None:
        self.procesy = list(procesy)
        self.polecenia: list[list[str]] = []
        self.srodowiska: list[dict[str, str]] = []
        self.uzyte: list[ProcesProbny] = []

    def __call__(self, polecenie: list[str], **opcje: Any) -> ProcesProbny:
        self.polecenia.append(polecenie)
        self.srodowiska.append(opcje.get("env") or {})
        proces = self.procesy.pop(0) if self.procesy else ProcesProbny(strumien_prosty())
        self.uzyte.append(proces)
        return proces


class PodstawaAsystenta(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.katalog = Path(tmp.name)
        self.tokeny = self.katalog / "tokeny"
        self.tokeny.mkdir()
        (self.tokeny / "konto-1").write_text(TOKEN_PROBNY_1 + "\n", encoding="utf-8")
        (self.tokeny / "konto-2").write_text(TOKEN_PROBNY_2 + "\n", encoding="utf-8")
        (self.tokeny / "konto-10").write_text(TOKEN_PROBNY_2 + "\n", encoding="utf-8")
        self.claude = self.katalog / "claude"
        self.claude.write_text("#!/bin/sh\n", encoding="utf-8")
        self.piper = self.katalog / "piper"
        self.piper.write_text("#!/bin/sh\n", encoding="utf-8")
        self.python_mowy = self.katalog / "python-mowy"
        self.python_mowy.write_text("#!/bin/sh\n", encoding="utf-8")
        self.wpisy: list[tuple[int, str]] = []
        zalozenie = mock.patch.object(asystent, "dziennik", Dziennik(wyslij=lambda p, t: self.wpisy.append((p, t))))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.u = self.ustawienia()
        self.stan = {"serwery": {"danaco-nexus": {"osiagalny": True, "zebrano": "2026-10-08T00:00:00Z", "procesor": {"uzycie_proc": 12.5, "obciazenie": [1, 2, 3], "watki": 8},
                     "pamiec": {"dostepne_b": 8 * 1024 ** 3, "razem_b": 16 * 1024 ** 3, "swap_uzyte_b": 0, "swap_razem_b": 1024 ** 3},
                     "dyski": [{"punkt": "/", "uzycie_proc": 53.5}],
                     "uslugi": [{"jednostka": "a.service", "stan": "awaria"}, {"jednostka": "b.service", "stan": "dziala"}],
                     "alarmy": [{"poziom": "krytyczny", "obszar": "kopie", "tekst": "Brak kopii. password=TAJNEHASLO123"}],
                     "polecenie": "x --token=sekretnytokenxyz"},
                     "danaco-server": {"osiagalny": False, "zebrano": "2026-10-08T00:00:00Z"}}}
        self.uruchamiacz = Uruchamiacz()
        self.polecenia_systemowe: list[list[str]] = []
        self.zegar = [1000.0]
        self.asystent = self.nowy_asystent()

    def ustawienia(self, **zmiany: Any):
        asystent_dane = {"wlaczony": True, "claude": str(self.claude), "tokeny": str(self.tokeny), "katalog_roboczy": str(self.katalog / "asystent"),
                         "ukryte": [str(self.katalog / "ukryte")], "program": ["/opt/program"],
                         "mowa": {"piper": str(self.piper), "python_rozpoznawania": str(self.python_mowy), "glos": str(self.katalog / "glos.onnx"), "model_rozpoznawania": str(self.katalog / "model")}}
        asystent_dane.update(zmiany)
        return ustawienia_probne(self.katalog, asystent=asystent_dane)

    def nowy_asystent(self) -> Asystent:
        return Asystent(lambda: self.u, lambda: json.dumps(self.stan).encode("utf-8"), zegar=lambda: self.zegar[0], uruchom=self.uruchamiacz,
                        polecenie=lambda argv, czas: (self.polecenia_systemowe.append(argv) or (0, "")))

    def zdarzenia(self, pytanie: str = TAJNE_PYTANIE, **pola: Any) -> list[dict[str, Any]]:
        zapytanie = przygotuj_zapytanie({"pytanie": pytanie, **pola})
        przebieg = self.asystent.rozpocznij(zapytanie)
        try:
            return list(przebieg.zdarzenia())
        finally:
            przebieg.zakoncz()


class TestMaskowania(unittest.TestCase):
    def test_zasloniete_sekrety(self) -> None:
        przyklady = {
            "jwt": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dBjftJeZ4CVPmB92K27uhbUJU1p1r",
            "token": TOKEN_PROBNY_1,
            "bearer": "Authorization: Bearer abcdefghijklmnop123",
            "haslo": "password=tajne123 i hasło: inne456",
            "hex": "a" * 64,
            "klucz": "-----BEGIN OPENSSH PRIVATE KEY-----\nAAAA\n-----END OPENSSH PRIVATE KEY-----",
        }
        for nazwa, tekst in przyklady.items():
            wynik = zamaskuj(tekst)
            for niebezpieczne in ("eyJhbGci", "AAAAAAAAAA", "abcdefghijklmnop123", "tajne123", "inne456", "a" * 48, "OPENSSH"):
                self.assertNotIn(niebezpieczne, wynik, nazwa)

    def test_podzial_na_wiersze_zostaje_a_klucz_znika_w_calosci(self) -> None:
        tekst = "pierwszy wiersz\ntoken: tajnytokenabc\n-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\n-----END PRIVATE KEY-----\nostatni wiersz"
        wynik = zamaskuj(tekst)
        self.assertEqual(wynik.split("\n"), ["pierwszy wiersz", "token: •••", "•••", "ostatni wiersz"])

    def test_zwykly_tekst_zostaje(self) -> None:
        tekst = "Usługa danaco-caddy.service działa od 3 dni, pamięć 12%."
        self.assertEqual(zamaskuj(tekst), tekst)


class TestZapytania(unittest.TestCase):
    def test_odrzuca_puste_za_dlugie_i_zly_identyfikator(self) -> None:
        for dane in ({}, {"pytanie": "  "}, {"pytanie": 5}, {"pytanie": "x" * 4001}, {"pytanie": "ok", "rozmowa": "../../etc"}, {"pytanie": "ok", "rozmowa": 12}):
            with self.assertRaises(BladAkcji) as blad:
                przygotuj_zapytanie(dane)
            self.assertEqual(blad.exception.kod, "zle-zadanie", dane)

    def test_kontekst_ekranu_jest_skracany_i_maskowany(self) -> None:
        zapytanie = przygotuj_zapytanie({"pytanie": "Co to? token=abc123secret", "glos": True, "rozmowa": "0123456789abcdef", "ekran": {
            "trasa": "#/serwer/danaco-nexus", "tytul": "Serwer", "tekst": "a" * 20000 + " password=tajne123", "zaznaczenie": "Bearer xxxxxxxxxxxxxxxxxxxx", "okno": "x" * 5000,
            "obce": "pole", "nieznane": 5,
        }})
        self.assertNotIn("abc123secret", zapytanie.pytanie)
        self.assertEqual(set(zapytanie.ekran), {"trasa", "tytul", "tekst", "zaznaczenie", "okno"})
        self.assertLessEqual(len(zapytanie.ekran["tekst"]), 14000)
        self.assertLessEqual(len(zapytanie.ekran["okno"]), 3000)
        self.assertNotIn("xxxxxxxxxxxxxxxxxxxx", zapytanie.ekran["zaznaczenie"])
        self.assertTrue(zapytanie.glos)
        self.assertEqual(zapytanie.rozmowa, "0123456789abcdef")

    def test_ekran_inny_niz_slownik_jest_pomijany(self) -> None:
        self.assertEqual(przygotuj_zapytanie({"pytanie": "ok", "ekran": "tekst"}).ekran, {})


class TestPropozycji(PodstawaAsystenta):
    def propozycje(self, tekst: str) -> tuple[str, list[dict[str, Any]]]:
        return wyciagnij_propozycje(tekst, self.u)

    def test_poprawna_propozycja_ma_ustalony_format_i_znika_z_tekstu(self) -> None:
        czysty, lista = self.propozycje("Zrestartuj usługę.\n\n" + BLOK_AKCJI)
        self.assertEqual(czysty, "Zrestartuj usługę.")
        self.assertEqual(lista, [{"serwer": "danaco-nexus", "akcja": "restart-uslugi", "cel": {"jednostka": "danaco-caddy.service"}, "powod": "Usługa się zawiesza."}])

    def test_odrzuca_akcje_nieznane_odczytu_i_dostepu(self) -> None:
        for akcja in ("usun-wszystko", "sprawdz-dostep", "przywroc-klucze-ssh", "usun-obcy-klucz", "zapamietaj-wzorzec-dostepu", "utworz-konto", "zablokuj-konto",
                      "dodaj-regule-zapory", "porzadek-procesow", "zakoncz-pozostalosci"):
            blok = f'```akcja\n{{"serwer": "danaco-nexus", "akcja": "{akcja}", "cel": {{}}}}\n```'
            self.assertEqual(self.propozycje(blok)[1], [], akcja)

    def test_odrzuca_nieznany_serwer_i_zly_cel(self) -> None:
        zly_serwer = BLOK_AKCJI.replace("danaco-nexus", "obcy-serwer")
        zla_jednostka = BLOK_AKCJI.replace("danaco-caddy.service", "../../etc/passwd")
        dodatkowy_klucz = BLOK_AKCJI.replace('"jednostka": "danaco-caddy.service"', '"jednostka": "a.service", "x": 1')
        for blok in (zly_serwer, zla_jednostka, dodatkowy_klucz):
            self.assertEqual(self.propozycje(blok)[1], [])

    def test_blok_nie_json_i_niedokonczony_sa_usuwane(self) -> None:
        czysty, lista = self.propozycje("Tekst.\n```akcja\nto nie jest json\n```\nKoniec.")
        self.assertEqual((czysty, lista), ("Tekst.\n\nKoniec.", []))
        czysty, lista = self.propozycje("Tekst.\n```akcja\n{\"serwer\": \"danaco-nex")
        self.assertEqual((czysty, lista), ("Tekst.", []))

    def test_najwyzej_trzy_rozne_propozycje(self) -> None:
        bloki = "\n".join(BLOK_AKCJI.replace("danaco-caddy.service", f"u{i}.service") for i in range(5))
        self.assertEqual(len(self.propozycje(bloki)[1]), 3)
        self.assertEqual(len(self.propozycje(BLOK_AKCJI + "\n" + BLOK_AKCJI)[1]), 1)

    def test_propozycje_bez_celu_dla_akcji_bez_parametrow(self) -> None:
        blok = '```akcja\n{"serwer": "danaco-nexus", "akcja": "zwolnij-pamiec-podreczna", "cel": {}, "powod": "Mało pamięci."}\n```'
        self.assertEqual(self.propozycje(blok)[1][0]["cel"], {})

    def test_lista_napraw_w_instrukcji_zawiera_tylko_proponowane_akcje(self) -> None:
        tresc = asystent.instrukcja(False, Path("/x/stan.json"))
        for akcja in asystent.PROPONOWANE:
            self.assertIn(akcja, tresc)
        for akcja in asystent.NIEPROPONOWANE:
            self.assertNotIn(akcja, tresc)
        self.assertIn("/x/stan.json", tresc)
        self.assertIn("jq '.serwery[\"danaco-nexus\"].procesy.liczba'", tresc)
        self.assertIn('{"serwer": "danaco-nexus", "akcja": "restart-uslugi", "cel": {"jednostka": "nazwa.service"}', tresc)
        self.assertNotIn("{plik_stanu}", tresc)
        self.assertNotIn("{lista_napraw}", tresc)
        self.assertNotIn("Rozmowa głosowa.", tresc)
        self.assertIn("Rozmowa głosowa.", asystent.instrukcja(True, Path("/x/stan.json")))


class TestTlumacza(unittest.TestCase):
    def przetworz(self, *wiersze: str) -> tuple[Tlumacz, list[dict[str, Any]]]:
        tlumacz = Tlumacz()
        return tlumacz, [z for w in wiersze for z in tlumacz.przetworz(w)]

    def test_tekst_i_narzedzia(self) -> None:
        tlumacz, zdarzenia = self.przetworz(
            wiersz(type="system", subtype="init", session_id="s"), tekst_delta("Spr"), tekst_delta("awdzam"),
            wiersz(type="assistant", message={"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "systemctl status caddy password=abcdef"}}]}),
            wynik_ok("Gotowe."),
        )
        self.assertEqual([z["typ"] for z in zdarzenia], ["tekst", "tekst", "narzedzie"])
        self.assertEqual("".join(z["t"] for z in zdarzenia[:2]), "Sprawdzam")
        self.assertIn("systemctl status caddy", zdarzenia[2]["opis"])
        self.assertNotIn("abcdef", zdarzenia[2]["opis"])
        self.assertTrue(tlumacz.sesja_utworzona and tlumacz.tekst_wypisany)
        self.assertEqual(tlumacz.tekst_odpowiedzi(), "Gotowe.")

    def test_limit_z_wiadomosci_o_zuzyciu(self) -> None:
        tlumacz, zdarzenia = self.przetworz(wiersz(type="rate_limit_event", rate_limit_info={"status": "allowed_warning", "rateLimitType": "seven_day", "utilization": 0.97, "resetsAt": 1791658800}))
        self.assertEqual(zdarzenia, [{"typ": "limit", "rodzaj": "seven_day", "status": "allowed_warning", "uzycie_proc": 97, "reset": 1791658800}])
        self.assertEqual(tlumacz.limit["uzycie_proc"], 97)

    def test_blad_limitu_i_logowania_konta(self) -> None:
        tlumacz, _ = self.przetworz(wiersz(type="result", subtype="error", is_error=True, result="You've hit your weekly limit"))
        self.assertEqual(tlumacz.blad_konta, "limit")
        tlumacz, _ = self.przetworz(wiersz(type="assistant", message={"content": []}, error="authentication_failed"))
        self.assertEqual(tlumacz.blad_konta, "logowanie")
        tlumacz, _ = self.przetworz(wiersz(danaco="stderr", tekst="Please run /login"))
        self.assertEqual(tlumacz.blad_konta, "logowanie")

    def test_brak_sesji_przy_wznowieniu(self) -> None:
        tlumacz, _ = self.przetworz(wiersz(type="result", subtype="error_during_execution", is_error=True, result="No conversation found with session ID: x"))
        self.assertTrue(tlumacz.brak_sesji)
        self.assertIsNone(tlumacz.blad_konta)

    def test_smieci_i_nieznane_zdarzenia_sa_pomijane(self) -> None:
        _, zdarzenia = self.przetworz("to nie json\n", "[1,2]\n", wiersz(type="system", subtype="hook_started"), wiersz(type="stream_event", event="x"))
        self.assertEqual(zdarzenia, [])


class TestKontaIPrzebiegu(PodstawaAsystenta):
    def test_kolejnosc_kont_jest_naturalna(self) -> None:
        self.assertEqual(nazwy_kont(self.tokeny), ["konto-1", "konto-2", "konto-10"])
        (self.tokeny / ".ukryte").write_text("x", encoding="utf-8")
        (self.tokeny / "puste").write_text("", encoding="utf-8")
        self.assertEqual(nazwy_kont(self.tokeny), ["konto-1", "konto-2", "konto-10"])

    def test_zwykla_odpowiedz_ma_koniec_z_propozycja(self) -> None:
        tekst = "Zalecam restart.\n\n" + BLOK_AKCJI
        self.uruchamiacz.procesy = [ProcesProbny([wiersz(danaco="konto", nazwa="konto-1"), wiersz(type="system", subtype="init", session_id="s"), tekst_delta("Zalecam restart."), wynik_ok(tekst)])]
        zdarzenia = self.zdarzenia(ekran={"trasa": "#/serwer/danaco-nexus", "tekst": "widok"})
        self.assertEqual([z["typ"] for z in zdarzenia if z["typ"] != "limit"], ["start", "konto", "tekst", "koniec"])
        koniec = zdarzenia[-1]
        self.assertEqual(koniec["tekst"], "Zalecam restart.")
        self.assertEqual(koniec["propozycje"][0]["akcja"], "restart-uslugi")
        self.assertEqual(koniec["konto"], "konto-1")
        self.assertRegex(zdarzenia[0]["rozmowa"], r"^[0-9a-f]{16}$")

    def test_polecenie_nie_zawiera_tresci_rozmowy_ani_tokenu(self) -> None:
        self.zdarzenia(ekran={"trasa": "#/serwer/danaco-nexus", "tytul": "Tytuł", "tekst": "Tekst widoku z unikalnym ciągiem 7731"}, glos=True)
        polecenie = self.uruchamiacz.polecenia[0]
        calosc = " ".join(polecenie)
        for ukryte in (TAJNE_PYTANIE, "unikalnym ciągiem 7731", TOKEN_PROBNY_1, "AAAAAAAAAA", "Tytuł"):
            self.assertNotIn(ukryte, calosc)
        for ukryte in self.uruchamiacz.srodowiska[0].values():
            self.assertNotIn("sk-ant", ukryte)
        self.assertEqual(polecenie[:3], ["systemd-run", "--quiet", "--pipe"])
        self.assertEqual(polecenie[-3:], ["/opt/program", "asystent", "-"])

    def test_tresc_i_token_ida_standardowym_wejsciem(self) -> None:
        self.zdarzenia(ekran={"trasa": "#/serwer/danaco-nexus", "tekst": "Tekst widoku z unikalnym ciągiem 7731"})
        wejscie = self.uruchamiacz.uzyte[0].stdin.getvalue().decode("utf-8").split("\n")
        parametry = json.loads(wejscie[0])
        self.assertEqual(wejscie[1], TOKEN_PROBNY_1)
        self.assertIn(TAJNE_PYTANIE, parametry["prompt"])
        self.assertIn("unikalnym ciągiem 7731", parametry["prompt"])
        self.assertIn("Serwer danaco-nexus", parametry["prompt"])
        self.assertNotIn(TOKEN_PROBNY_1, json.dumps(parametry))
        self.assertFalse(parametry["wznow"])

    def test_izolacja_jednostki(self) -> None:
        self.zdarzenia()
        polecenie = self.uruchamiacz.polecenia[0]
        pary = {polecenie[i + 1] for i, s in enumerate(polecenie) if s == "-p"}
        self.assertTrue({"NoNewPrivileges=yes", "ProtectSystem=strict", "PrivateTmp=yes", "CapabilityBoundingSet="} <= pary)
        self.assertIn(f"ReadWritePaths={self.katalog / 'asystent'}", pary)
        self.assertIn("SupplementaryGroups=systemd-journal", pary)
        ukryte = next(p for p in pary if p.startswith("InaccessiblePaths="))
        self.assertIn(str(self.tokeny), ukryte)
        self.assertIn(str(self.katalog / "ukryte"), ukryte)
        self.assertIn("--uid=danaco-nexus", polecenie)
        self.assertIn("--unit=danaco-diagnostic-asystent", polecenie)
        self.assertTrue(any(p.startswith("RuntimeMaxSec=") for p in pary))

    def test_pliki_robocze_instrukcja_stan_i_ustawienia(self) -> None:
        self.zdarzenia(glos=True)
        katalog = self.katalog / "asystent"
        stan = (katalog / "stan.json").read_text(encoding="utf-8")
        self.assertNotIn("TAJNEHASLO123", stan)
        self.assertNotIn("sekretnytokenxyz", stan)
        self.assertIn("restart-uslugi", (katalog / "instrukcja.txt").read_text(encoding="utf-8"))
        self.assertIn("Rozmowa głosowa", (katalog / "instrukcja.txt").read_text(encoding="utf-8"))
        ustawienia = json.loads((katalog / "ustawienia.json").read_text(encoding="utf-8"))
        self.assertEqual(ustawienia["permissions"]["defaultMode"], "dontAsk")
        self.assertEqual(oct((katalog / "stan.json").stat().st_mode & 0o777), "0o640")

    def test_skrot_stanu_wedlug_trasy(self) -> None:
        skrot = skrot_stanu(self.stan, "#/serwer/danaco-nexus/uslugi")
        self.assertIn("alarm [krytyczny] kopie", skrot)
        self.assertIn("a.service", skrot)
        self.assertNotIn("TAJNEHASLO123", skrot)
        ogolny = skrot_stanu(self.stan, "#/")
        self.assertIn("danaco-server: brak łączności", ogolny)
        self.assertIn("Stan serwerów nie jest jeszcze dostępny", skrot_stanu({}, "#/"))

    def test_kolejne_pytanie_wznawia_sesje_claude(self) -> None:
        pierwsze = self.zdarzenia()
        rozmowa = pierwsze[0]["rozmowa"]
        self.zdarzenia("drugie pytanie", rozmowa=rozmowa)
        pierwsze_parametry = json.loads(self.uruchamiacz.uzyte[0].stdin.getvalue().split(b"\n")[0])
        drugie_parametry = json.loads(self.uruchamiacz.uzyte[1].stdin.getvalue().split(b"\n")[0])
        self.assertFalse(pierwsze_parametry["wznow"])
        self.assertTrue(drugie_parametry["wznow"])
        self.assertEqual(pierwsze_parametry["sesja"], drugie_parametry["sesja"])
        nowa = self.zdarzenia("trzecie", rozmowa="ffffffffffffffff")
        self.assertNotEqual(nowa[0]["rozmowa"], "ffffffffffffffff")

    def test_brak_sesji_przy_wznowieniu_zaczyna_nowa(self) -> None:
        rozmowa = self.zdarzenia()[0]["rozmowa"]
        self.uruchamiacz.procesy = [ProcesProbny([wiersz(type="result", subtype="error_during_execution", is_error=True, result="No conversation found with session ID: x")]), ProcesProbny(strumien_prosty())]
        zdarzenia = self.zdarzenia("jeszcze raz", rozmowa=rozmowa)
        self.assertIn("nowa-sesja", [z["typ"] for z in zdarzenia])
        self.assertEqual(zdarzenia[-1]["typ"], "koniec")

    def test_limit_konta_przelacza_na_nastepne_i_zapisuje_odpoczynek(self) -> None:
        limit = ProcesProbny([wiersz(danaco="konto", nazwa="konto-1"), wiersz(type="result", subtype="error", is_error=True, result="Claude AI usage limit reached")])
        self.uruchamiacz.procesy = [limit, ProcesProbny(strumien_prosty("Dzięki drugiemu kontu."))]
        zdarzenia = self.zdarzenia()
        self.assertEqual([z["nazwa"] for z in zdarzenia if z["typ"] == "konto"], ["konto-1", "konto-2"])
        self.assertEqual(zdarzenia[-1]["typ"], "koniec")
        self.assertEqual(self.uruchamiacz.uzyte[1].stdin.getvalue().decode().split("\n")[1], TOKEN_PROBNY_2)
        widok = self.asystent.widok_stanu()
        odpoczynek = {k["nazwa"]: k["odpoczywa_do"] for k in widok["konta"]}
        self.assertEqual(odpoczynek["konto-1"], 1000.0 + 30 * 60)
        self.assertIsNone(odpoczynek["konto-2"])
        self.zdarzenia()
        self.assertIn(TOKEN_PROBNY_2, self.uruchamiacz.uzyte[2].stdin.getvalue().decode())

    def test_odpoczynek_konca_sie_o_godzinie_odnowienia_limitu(self) -> None:
        self.asystent.odsun_konto("konto-1", "limit", {"reset": 1000.0 + 7200})
        self.assertEqual(self.asystent.widok_stanu()["konta"][0]["odpoczywa_do"], 8200.0)
        self.zegar[0] = 9000.0
        self.assertIsNone(self.asystent.widok_stanu()["konta"][0]["odpoczywa_do"])

    def test_gdy_wszystkie_konta_odpoczywaja_dostaje_to_ktore_wroci_najwczesniej(self) -> None:
        self.asystent.odsun_konto("konto-1", "limit", None)
        self.asystent.odsun_konto("konto-2", "limit", {"reset": 1000.0 + 600})
        self.asystent.odsun_konto("konto-10", "limit", {"reset": 1000.0 + 3600})
        self.assertEqual(self.asystent.wybierz_konto([])[0], "konto-2")

    def test_wszystkie_konta_wyprobowane_daje_czytelny_blad(self) -> None:
        wynik_limitu = [wiersz(type="result", subtype="error", is_error=True, result="usage limit reached")]
        self.uruchamiacz.procesy = [ProcesProbny(list(wynik_limitu)) for _ in range(3)]
        zdarzenia = self.zdarzenia()
        self.assertEqual(zdarzenia[-1]["typ"], "blad")
        self.assertEqual(zdarzenia[-1]["kod"], "brak-kont")
        self.assertIn("limit", zdarzenia[-1]["komunikat"])

    def test_blad_asystenta_bez_wyniku(self) -> None:
        self.uruchamiacz.procesy = [ProcesProbny([wiersz(danaco="stderr", tekst="coś poszło nie tak")], kod=1)]
        zdarzenia = self.zdarzenia()
        self.assertEqual((zdarzenia[-1]["typ"], zdarzenia[-1]["kod"]), ("blad", "blad-asystenta"))

    def test_druga_odpowiedz_naraz_jest_odrzucona_a_zakonczenie_zwalnia(self) -> None:
        blokada = threading.Event()
        self.uruchamiacz.procesy = [ProcesProbny([wiersz(type="system", subtype="init", session_id="s")], blokuj=blokada)]
        pierwszy = self.asystent.rozpocznij(przygotuj_zapytanie({"pytanie": "a"}))
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.rozpocznij(przygotuj_zapytanie({"pytanie": "b"}))
        self.assertEqual(blad.exception.kod, "asystent-zajety")
        self.assertTrue(self.asystent.widok_stanu()["aktywny"])
        pierwszy.zakoncz()
        pierwszy.zakoncz()
        self.assertFalse(self.asystent.widok_stanu()["aktywny"])
        self.asystent.rozpocznij(przygotuj_zapytanie({"pytanie": "c"})).zakoncz()

    def test_zatrzymanie_konczy_strumien_i_zatrzymuje_jednostke(self) -> None:
        blokada = threading.Event()
        proces = ProcesProbny([wiersz(type="system", subtype="init", session_id="s"), tekst_delta("Zaczynam")], blokuj=blokada)
        self.uruchamiacz.procesy = [proces]
        przebieg = self.asystent.rozpocznij(przygotuj_zapytanie({"pytanie": "długie"}))
        zdarzenia = przebieg.zdarzenia()
        wynik: list[dict[str, Any]] = []
        for zdarzenie in zdarzenia:
            wynik.append(zdarzenie)
            if zdarzenie["typ"] == "tekst":
                self.assertTrue(self.asystent.zatrzymaj())
        self.assertTrue(proces.zabity)
        self.assertNotIn("koniec", [z["typ"] for z in wynik])
        self.assertIn(["systemctl", "stop", "danaco-diagnostic-asystent.service"], self.polecenia_systemowe)
        self.assertFalse(self.asystent.zatrzymaj())

    def test_limit_czasu_przerywa_odpowiedz(self) -> None:
        self.u = dataclasses.replace(self.u, asystent=dataclasses.replace(self.u.asystent, limit_czasu_s=0))
        blokada = threading.Event()
        self.uruchamiacz.procesy = [ProcesProbny([wiersz(type="system", subtype="init", session_id="s")], blokuj=blokada)]
        with mock.patch.object(asystent, "PULS_S", 0.02):
            zdarzenia = self.zdarzenia()
        self.assertEqual((zdarzenia[-1]["typ"], zdarzenia[-1]["kod"]), ("blad", "limit-czasu"))
        self.assertTrue(blokada.is_set())

    def test_brak_systemd_run_daje_blad_a_nie_wyjatek(self) -> None:
        def zepsuty(*_: Any, **__: Any) -> None:
            raise FileNotFoundError(2, "Nie ma takiego pliku")
        self.asystent._uruchom = zepsuty
        zdarzenia = self.zdarzenia()
        self.assertEqual((zdarzenia[-1]["typ"], zdarzenia[-1]["kod"]), ("blad", "blad-asystenta"))
        self.assertFalse(self.asystent.widok_stanu()["aktywny"])

    def test_puls_przy_ciszy(self) -> None:
        blokada = threading.Event()
        self.uruchamiacz.procesy = [ProcesProbny([wiersz(type="system", subtype="init", session_id="s")], blokuj=blokada)]
        przebieg = self.asystent.rozpocznij(przygotuj_zapytanie({"pytanie": "a"}))
        with mock.patch.object(asystent, "PULS_S", 0.02):
            typy = []
            for zdarzenie in przebieg.zdarzenia():
                typy.append(zdarzenie["typ"])
                if zdarzenie["typ"] == "puls":
                    przebieg.przerwany = True
                    blokada.set()
        self.assertIn("puls", typy)

    def test_tresc_rozmowy_nie_trafia_do_dziennika(self) -> None:
        self.zdarzenia(ekran={"tekst": "unikalny tekst ekranu 5512"})
        wpisy = "\n".join(t for _, t in self.wpisy)
        self.assertIn("asystent: pytanie", wpisy)
        self.assertNotIn(TAJNE_PYTANIE, wpisy)
        self.assertNotIn("unikalny tekst ekranu 5512", wpisy)
        self.assertNotIn("Wszystko działa.", wpisy)

    def test_dostepnosc(self) -> None:
        self.assertEqual(self.asystent.dostepnosc(), (True, None))
        for zmiana, fragment in ((dict(wlaczony=False), "nie jest włączony"), (dict(claude=str(self.katalog / "brak")), "Claude Code"), (dict(tokeny=str(self.katalog / "pusty")), "konta Claude")):
            self.u = self.ustawienia(**zmiana)
            dostepny, powod = self.asystent.dostepnosc()
            self.assertFalse(dostepny)
            self.assertIn(fragment, powod or "")
            with self.assertRaises(BladAkcji) as blad:
                self.asystent.rozpocznij(przygotuj_zapytanie({"pytanie": "a"}))
            self.assertEqual(blad.exception.kod, "asystent-niedostepny")
        self.u = dataclasses.replace(self.ustawienia(), serwer_akcji="danaco-server")
        self.assertIn("danaco-server", self.asystent.dostepnosc()[1] or "")

    def test_widok_stanu(self) -> None:
        widok = self.asystent.widok_stanu()
        self.assertTrue(widok["dostepny"])
        self.assertEqual([k["nazwa"] for k in widok["konta"]], ["konto-1", "konto-2", "konto-10"])
        self.assertEqual(widok["mowa"], {"rozpoznawanie": True, "synteza": True})
        self.assertEqual(widok["limity"]["pytanie"], 4000)
        self.u = self.ustawienia(wlaczony=False)
        self.assertEqual(self.asystent.widok_stanu()["konta"], [])


class TestMowy(PodstawaAsystenta):
    def test_rozpoznawanie_ma_audio_na_wejsciu_i_nie_ma_go_w_argumentach(self) -> None:
        proces = ProcesProbny([])
        proces.wyjscie_binarne = json.dumps({"tekst": "Jak się ma serwer? password=tajne1234", "czas_nagrania_s": 2.0}).encode()
        self.uruchamiacz.procesy = [proces]
        nagranie = b"RIFFnagranie-probne-" + bytes(range(50))
        tekst = self.asystent.rozpoznaj(nagranie)
        self.assertEqual(tekst, "Jak się ma serwer? password=•••")
        polecenie = self.uruchamiacz.polecenia[0]
        self.assertEqual(polecenie[polecenie.index(str(self.python_mowy)):][:2], [str(self.python_mowy), "-I"])
        self.assertTrue(any(p.endswith("mowa_rozpoznawanie.py") for p in polecenie))
        self.assertIn("--unit=danaco-diagnostic-mowa-rozpoznawanie", polecenie)
        self.assertNotIn(b"nagranie-probne", " ".join(polecenie).encode())
        wejscie = proces.stdin.getvalue()
        self.assertEqual(json.loads(wejscie.split(b"\n")[0])["jezyk"], "pl")
        self.assertTrue(wejscie.endswith(nagranie))

    def test_rozpoznawanie_odrzuca_puste_za_duze_i_bledy(self) -> None:
        for nagranie in (b"", b"x" * (asystent.MAKS_NAGRANIA_B + 1)):
            with self.assertRaises(BladAkcji) as blad:
                self.asystent.rozpoznaj(nagranie)
            self.assertEqual(blad.exception.kod, "zle-zadanie")
        zepsuty = ProcesProbny([], kod=1)
        zepsuty.wyjscie_binarne = b"nie json"
        self.uruchamiacz.procesy = [zepsuty]
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.rozpoznaj(b"RIFFx")
        self.assertEqual(blad.exception.kod, "mowa-blad")

    def test_rozpoznawanie_jedno_naraz(self) -> None:
        self.assertTrue(self.asystent._rozpoznawanie.acquire(blocking=False))
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.rozpoznaj(b"RIFFx")
        self.assertEqual(blad.exception.kod, "mowa-zajeta")

    def test_wylaczona_mowa(self) -> None:
        self.u = self.ustawienia(mowa={"wlaczona": False})
        for dzialanie in (lambda: self.asystent.rozpoznaj(b"RIFFx"), lambda: self.asystent.syntezuj("Dzień dobry.")):
            with self.assertRaises(BladAkcji) as blad:
                dzialanie()
            self.assertEqual(blad.exception.kod, "mowa-wylaczona")

    def test_synteza_czyta_oczyszczony_tekst_przez_standardowe_wejscie(self) -> None:
        proces = ProcesProbny([])
        proces.wyjscie_binarne = b"RIFF....WAVEdane"
        self.uruchamiacz.procesy = [proces]
        dzwiek = self.asystent.syntezuj("**Usługa** działa. Zobacz [raport](https://x.pl/a) `kod` ```akcja\n{}\n```")
        self.assertTrue(dzwiek.startswith(b"RIFF"))
        czytane = proces.stdin.getvalue().decode()
        self.assertEqual(czytane.strip(), "Usługa działa. Zobacz raport kod")
        polecenie = self.uruchamiacz.polecenia[0]
        self.assertEqual(polecenie[polecenie.index(str(self.piper)):][:2], [str(self.piper), "-q"])
        self.assertNotIn("Usługa", " ".join(polecenie))

    def test_synteza_bledy(self) -> None:
        zly = ProcesProbny([], kod=134)
        zly.wyjscie_binarne = b"nie wav"
        self.uruchamiacz.procesy = [zly]
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.syntezuj("Dzień dobry.")
        self.assertEqual(blad.exception.kod, "mowa-blad")
        with self.assertRaises(BladAkcji) as blad:
            self.asystent.syntezuj("```kod```")
        self.assertEqual(blad.exception.kod, "zle-zadanie")

    def test_tekst_do_czytania(self) -> None:
        self.assertEqual(asystent.tekst_do_czytania("# Tytuł\n- punkt **pierwszy**\n- punkt drugi\nhttps://x.pl/abc"), "Tytuł punkt pierwszy punkt drugi link")


class TestProcesuAsystenta(unittest.TestCase):
    def parametry(self, katalog: Path, **zmiany: Any) -> dict[str, Any]:
        dane = {"katalog_roboczy": str(katalog), "claude": "/opt/claude", "model": "claude-sonnet-5", "wysilek": "low", "maks_krokow": 12,
                "instrukcja": str(katalog / "i.txt"), "ustawienia": str(katalog / "u.json"), "sesja": "11111111-2222-3333-4444-555555555555", "wznow": False, "prompt": TAJNE_PYTANIE}
        dane.update(zmiany)
        return dane

    def test_polecenie_jest_tylko_do_odczytu_i_bez_tresci(self) -> None:
        polecenie = asystent_proces.polecenie_claude(self.parametry(Path("/x")))
        self.assertNotIn(TAJNE_PYTANIE, " ".join(polecenie))
        self.assertEqual(polecenie[polecenie.index("--tools") + 1], "Read,Grep,Glob,Bash")
        self.assertEqual(polecenie[polecenie.index("--permission-mode") + 1], "dontAsk")
        zezwolone = polecenie[polecenie.index("--allowed-tools") + 1:polecenie.index("--disallowed-tools")]
        self.assertIn("Bash(journalctl:*)", zezwolone)
        for zapis in ("Write", "Edit", "Bash(rm:*)", "Bash(sudo:*)", "Bash(systemctl restart:*)", "Bash(curl:*)", "Bash(tee:*)", "Bash(sed:*)"):
            self.assertNotIn(zapis, zezwolone)
        zakazane = polecenie[polecenie.index("--disallowed-tools") + 1:polecenie.index("--permission-mode")]
        for narzedzie in ("Write", "Edit", "NotebookEdit", "WebFetch", "Agent"):
            self.assertIn(narzedzie, zakazane)
        self.assertEqual(polecenie[polecenie.index("--session-id") + 1], "11111111-2222-3333-4444-555555555555")
        self.assertNotIn("--resume", polecenie)

    def test_wznowienie_i_wysilek(self) -> None:
        polecenie = asystent_proces.polecenie_claude(self.parametry(Path("/x"), wznow=True, wysilek=""))
        self.assertIn("--resume", polecenie)
        self.assertNotIn("--session-id", polecenie)
        self.assertNotIn("--effort", polecenie)

    def test_srodowisko_nie_ma_tokenu_i_wyłącza_pliki_instrukcji(self) -> None:
        srodowisko = asystent_proces.srodowisko_claude({"konfiguracja": Path("/c"), "dom": Path("/d"), "tmp": Path("/t")}, 7)
        self.assertEqual(srodowisko["CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR"], "7")
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", srodowisko)
        self.assertEqual(srodowisko["CLAUDE_CODE_DISABLE_CLAUDE_MDS"], "1")
        self.assertEqual(srodowisko["HOME"], "/d")
        self.assertFalse([k for k in srodowisko if k.startswith("ANTHROPIC")])

    def test_uruchomienie_przekazuje_token_potokiem_a_pytanie_wejsciem(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            katalog = Path(tmp)
            odczytane: dict[str, Any] = {}

            def uruchamiacz(polecenie: list[str], **opcje: Any) -> Any:
                import os
                deskryptor = int(opcje["env"]["CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR"])
                odczytane["token"] = os.read(deskryptor, 1000).decode().strip()
                odczytane["polecenie"] = polecenie
                odczytane["fd_przekazany"] = opcje["pass_fds"]
                odczytane["srodowisko"] = opcje["env"]
                proces = mock.MagicMock()
                proces.stdin = io.StringIO()
                proces.stdin.close = lambda: None
                proces.stdout = iter(['{"type":"result"}\n', "bez nowej linii"])
                proces.stderr = io.StringIO("uwaga stderr")
                proces.wait.return_value = 0
                odczytane["stdin"] = proces.stdin
                return proces

            wyjscie = io.StringIO()
            kod = asystent_proces.uruchom(self.parametry(katalog), TOKEN_PROBNY_1, wyjscie, uruchamiacz)
        self.assertEqual(kod, 0)
        self.assertEqual(odczytane["token"], TOKEN_PROBNY_1)
        self.assertEqual(odczytane["stdin"].getvalue(), TAJNE_PYTANIE)
        self.assertNotIn(TOKEN_PROBNY_1, " ".join(odczytane["polecenie"]) + json.dumps(odczytane["srodowisko"]))
        wiersze = wyjscie.getvalue().splitlines()
        self.assertEqual(wiersze[0], '{"type":"result"}')
        self.assertEqual(wiersze[1], "bez nowej linii")
        self.assertEqual(json.loads(wiersze[2]), {"danaco": "stderr", "tekst": "uwaga stderr"})

    def test_brak_programu_claude_daje_zdarzenie_i_kod_bledu(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            def uruchamiacz(*_: Any, **__: Any) -> Any:
                raise FileNotFoundError(2, "Nie ma takiego pliku")
            wyjscie = io.StringIO()
            kod = asystent_proces.uruchom(self.parametry(Path(tmp)), TOKEN_PROBNY_1, wyjscie, uruchamiacz)
        self.assertEqual(kod, asystent_proces.KOD_BLAD_PARAMETROW)
        self.assertEqual(json.loads(wyjscie.getvalue())["danaco"], "nie-uruchomiono")

    def test_parametry_z_wejscia(self) -> None:
        for wejscie in (b"", b"nie json\ntoken\n", b"[1]\ntoken\n", b'{"claude": "x"}\ntoken\n', json.dumps(self.parametry(Path("/x"))).encode() + b"\n"):
            wyjscie = io.StringIO()
            self.assertEqual(asystent_proces.main(io.BytesIO(wejscie), wyjscie), asystent_proces.KOD_BLAD_PARAMETROW, wejscie[:20])
            self.assertEqual(json.loads(wyjscie.getvalue()), {"danaco": "parametry-niepoprawne"})


class TestUstawienDlaAsystenta(unittest.TestCase):
    def ustawienia(self, **asystent_dane: Any):
        with tempfile.TemporaryDirectory() as tmp:
            return ustawienia_probne(Path(tmp), asystent=asystent_dane) if asystent_dane else ustawienia_probne(Path(tmp))

    def test_domyslnie_wylaczony(self) -> None:
        u = self.ustawienia()
        self.assertFalse(u.asystent.wlaczony)
        self.assertEqual(u.asystent.uzytkownik, "danaco-nexus")
        self.assertTrue(u.asystent.mowa.wlaczona)

    def test_odrzuca_konto_roota_i_zle_wartosci(self) -> None:
        from danaco_diagnostic.ustawienia import BladUstawien
        for dane in (dict(uzytkownik="root"), dict(uzytkownik="Zły Użytkownik"), dict(model="zły model"), dict(wysilek="ogromny"), dict(nieznane=1), dict(limit_czasu_s=1), dict(claude="względna"), dict(mowa={"x": 1}), dict(wlaczony="tak")):
            with self.assertRaises(BladUstawien, msg=str(dane)):
                self.ustawienia(**dane)

    def test_wartosci_z_pliku(self) -> None:
        u = self.ustawienia(wlaczony=True, model="claude-opus-5-5", wysilek="high", limit_czasu_s=120, maks_krokow=5, mowa={"limit_czasu_s": 30})
        self.assertEqual((u.asystent.wlaczony, u.asystent.model, u.asystent.wysilek, u.asystent.limit_czasu_s, u.asystent.maks_krokow, u.asystent.mowa.limit_czasu_s), (True, "claude-opus-5-5", "high", 120, 5, 30))


class TestSzablonuStrony(unittest.TestCase):
    TRESC = (Path(__file__).resolve().parents[1] / "szablon" / "index.html").read_text(encoding="utf-8")

    def kod_asystenta(self) -> str:
        poczatek = self.TRESC.index("/* ---------- Asystent AI: panel boczny")
        return self.TRESC[poczatek:self.TRESC.index("function uruchom() {", poczatek)]

    def test_kod_asystenta_nie_wstawia_html_z_modelu(self) -> None:
        kod = self.kod_asystenta()
        for niebezpieczne in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "DOMParser", "srcdoc"):
            self.assertNotIn(niebezpieczne, kod)
        self.assertNotIn("href:", re.sub(r"href: \"#i-", "", kod), "odpowiedź modelu nie może tworzyć odnośników")

    def test_etykiety_przyciskow_obejmuja_wszystkie_proponowane_naprawy(self) -> None:
        blok = re.search(r"const ASYST_ETYKIETY_NAPRAW = \{(.*?)\n\};", self.TRESC, re.DOTALL).group(1)
        etykiety = set(re.findall(r'"([a-z-]+)":', blok))
        self.assertEqual(etykiety, set(asystent.PROPONOWANE))
        self.assertEqual(set(asystent.OPISY_NAPRAW), set(asystent.PROPONOWANE))

    def test_polityka_tresci_dopuszcza_tylko_odtwarzanie_mowy_z_adresu_blob(self) -> None:
        from danaco_diagnostic.strona import zbuduj_polityke
        polityka = zbuduj_polityke(["http://127.0.0.1:9180"], "'sha256-a'", "'sha256-b'")
        self.assertIn("media-src blob:", polityka)
        self.assertIn("default-src 'none'", polityka)
        self.assertNotIn("media-src *", polityka)
        self.assertIn("media-src blob:", re.search(r'id="polityka-tresci" content="([^"]*)"', self.TRESC).group(1))


if __name__ == "__main__":
    unittest.main()
