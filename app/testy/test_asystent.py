"""Podstawy testów asystenta (importują je `test_asystent_*`) oraz maskowanie, zapytania, propozycje napraw, tłumacz strumienia Claude Code, ustawienia, szablon strony i jedno źródło stałych."""

import ast
import dataclasses
import io
import json
import re
import shlex
import tempfile
import threading
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import asystent, asystent_miejsce, asystent_mowa, asystent_proces, asystent_rozmowy, asystent_ustawienia, asystent_zalaczniki, mowa_google, mowa_zdalna
from danaco_diagnostic.asystent import Asystent, Tlumacz, przygotuj_zapytanie, wyciagnij_propozycje, zamaskuj
from danaco_diagnostic.dziennik import Dziennik
from danaco_diagnostic.mowa_google import BladGoogle, FfmpegZdalny
from danaco_diagnostic.skladanie_interfejsu import zloz_szablon
from danaco_diagnostic.ustawienia import Sasiad
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from .podstawa import polecenie_miejsca_probne, ustawienia_probne, zapisz_mock_code_cli

TAJNE_PYTANIE = "pytanie-z-unikalna-trescia-8841"
TOKEN_PROBNY_1 = "sk-ant-oat01-" + "A" * 70
TOKEN_PROBNY_2 = "sk-ant-oat01-" + "B" * 70
# Konta z danych próbnych. Żadne nie musi istnieć w systemie: podstawa testów podstawia `moze_zmieniac_wlasciciela`, a zmianę właściciela
# sprawdza jeden test na koncie, na którym działają testy.
KONTO_ASYSTENTA = "danaco-diagnostic-agent"  # asystent panelu: własne konto z pełnym `sudo`
KONTO_SSH = "danaco-official"  # konto właściciela, z którego usługa łączy się przez SSH z sąsiadem (`ssh_konto`)


def wiersz(**pola: Any) -> str:
    return json.dumps(pola, ensure_ascii=False) + "\n"


def polecenie_miejsca(katalog_miejsca: Path, program: Path, konto: str = KONTO_ASYSTENTA, **zmiany: Any) -> dict[str, Any]:
    """`polecenie_miejsca_probne` z kontem asystenta panelu: konto domyślne pomocy zależy od podstawy testów, nie od tego pakietu."""
    return polecenie_miejsca_probne(katalog_miejsca, program, konto=konto, **zmiany)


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
        return self.wyjscie_binarne, self.bledy_binarne

    wyjscie_binarne = b""
    bledy_binarne = b""


class Uruchamiacz:
    """Podstawia procesy próbne jeden po drugim i zapamiętuje polecenia, środowisko oraz to, co trafiło na wejście."""

    def __init__(self, *procesy: ProcesProbny) -> None:
        self.procesy = list(procesy)
        self.polecenia: list[list[str]] = []
        self.opcje: list[dict[str, Any]] = []
        self.srodowiska: list[dict[str, str]] = []
        self.uzyte: list[ProcesProbny] = []

    def __call__(self, polecenie: list[str], **opcje: Any) -> ProcesProbny:
        self.polecenia.append(polecenie)
        self.opcje.append(opcje)
        self.srodowiska.append(opcje.get("env") or {})
        proces = self.procesy.pop(0) if self.procesy else ProcesProbny(strumien_prosty())
        self.uzyte.append(proces)
        return proces


# Prawdziwy wiersz `result` Code CLI 2.1.289 przy `--resume` nieistniejącej sesji (bez klucza `result`; przyczyna w `errors`, ta sama treść na stderr).
WYNIK_BRAKU_SESJI_CLI = {
    "type": "result", "subtype": "error_during_execution", "duration_ms": 0, "duration_api_ms": 0, "is_error": True, "num_turns": 0, "stop_reason": None,
    "session_id": "00000000-0000-4000-8000-000000000000", "total_cost_usd": 0, "permission_denials": [], "uuid": "ce54edf1-2adc-4a94-a2f1-e77f430708e7",
    "errors": ["No conversation found with session ID: 00000000-0000-4000-8000-000000000000"], "result_index": 0,
}


class KlientGooglePodstawiony:
    """Zastępuje klienta Google Cloud: zapamiętuje wywołania i zwraca ustawione wyniki albo zgłasza błąd."""

    def __init__(self) -> None:
        self.dostepny_ = False
        self.lista_glosow = [{"id": "google:pl-PL-Chirp3-HD-Achernar", "nazwa": "Achernar (kobieta)"}, {"id": "google:pl-PL-Chirp3-HD-Aoede", "nazwa": "Aoede (kobieta)"}]
        self.rozpoznanie: tuple[str, float] = ("Jak się ma serwer?", 2.0)
        self.blad_rozpoznawania = False
        self.frazy: tuple[str, ...] = ()
        self.blad_syntezy = False
        self.wywolania: list[tuple[Any, ...]] = []

    def dostepny(self) -> bool:
        return self.dostepny_

    def glosy(self) -> list[dict[str, str]]:
        return self.lista_glosow

    def rozpoznaj(self, nagranie: bytes, frazy: tuple[str, ...] = ()) -> tuple[str, float]:
        self.wywolania.append(("rozpoznaj", nagranie))
        self.frazy = frazy
        if self.blad_rozpoznawania:
            raise BladGoogle("Google Cloud HTTP 403: brak uprawnień klucz=AIzaTAJNYKLUCZ")
        return self.rozpoznanie

    def syntezuj(self, tekst: str, glos: str, tempo: float = 1.0) -> bytes:
        self.wywolania.append(("syntezuj", tekst, glos, tempo))
        if self.blad_syntezy:
            raise BladGoogle("Google Cloud HTTP 429: limit")
        return b"\xff\xf3mp3-" + tekst.encode("utf-8")


class PodstawaAsystenta(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.katalog = Path(tmp.name)
        self.tokeny = self.katalog / "tokeny"
        self.tokeny.mkdir()
        (self.tokeny / "account-1").write_text(TOKEN_PROBNY_1 + "\n", encoding="utf-8")
        (self.tokeny / "account-2").write_text(TOKEN_PROBNY_2 + "\n", encoding="utf-8")
        (self.tokeny / "konto-10").write_text(TOKEN_PROBNY_2 + "\n", encoding="utf-8")
        self.claude = self.katalog / "claude"
        self.claude.write_text("#!/bin/sh\n", encoding="utf-8")
        self.claude.chmod(0o755)
        self.katalog_miejsca = self.katalog / "miejsce"
        self.mock_code_cli = self.katalog / "code-cli"
        self.code_cli = zapisz_mock_code_cli(self.mock_code_cli, polecenie_miejsca(self.katalog_miejsca, self.claude))
        self.piper = self.katalog / "piper"
        self.piper.write_text("#!/bin/sh\n", encoding="utf-8")
        self.python_mowy = self.katalog / "python-mowy"
        self.python_mowy.write_text("#!/bin/sh\n", encoding="utf-8")
        (self.katalog / "model").mkdir()
        self.google = KlientGooglePodstawiony()
        self.wpisy: list[tuple[int, str]] = []
        dziennik_probny = Dziennik(wyslij=lambda p, t: self.wpisy.append((p, t)))
        for modul in (asystent, asystent_mowa, asystent_rozmowy):
            zalozenie = mock.patch.object(modul, "dziennik", dziennik_probny)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        # Konto próbne asystenta nie istnieje na każdej maszynie (kontener, CI): zmiana właściciela plików jest sprawdzana osobnym testem na koncie
        # istniejącym (`TestPlikowRoboczych`), a reszta testów nie zależy od uprawnień procesu ani listy kont.
        for modul in (asystent, asystent_zalaczniki):
            zalozenie = mock.patch.object(modul, "moze_zmieniac_wlasciciela", return_value=False)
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
        asystent_dane = {"wlaczony": True, "uzytkownik": KONTO_ASYSTENTA, "code_cli": str(self.code_cli), "tokeny": str(self.tokeny), "katalog_roboczy": str(self.katalog / "asystent"),
                         "program": ["/opt/program"],
                         "mowa": {"piper": str(self.piper), "python_rozpoznawania": str(self.python_mowy), "glos": str(self.katalog / "glos.onnx"), "model_rozpoznawania": str(self.katalog / "model"),
                                  "ukryte": [str(self.katalog / "ukryte")], "google_klucz": str(self.katalog / "brak-klucza-google")}}
        asystent_dane.update({**zmiany, **({"mowa": {**asystent_dane["mowa"], **zmiany["mowa"]}} if "mowa" in zmiany else {})})
        return ustawienia_probne(self.katalog, asystent=asystent_dane)

    def nowy_asystent(self) -> Asystent:
        return Asystent(lambda: self.u, lambda: json.dumps(self.stan).encode("utf-8"), zegar=lambda: self.zegar[0], uruchom=self.uruchamiacz,
                        polecenie=lambda argv, czas: (self.polecenia_systemowe.append(argv) or (0, "")), fabryka_klienta_google=lambda klucz, ffmpeg, ffmpeg_zdalny=None: self.google)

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


class TestFiltrowRozpoznawania(unittest.TestCase):
    def test_zmyslone_napisy_whispera_sa_odrzucane_a_zwykle_pytania_nie(self) -> None:
        from danaco_diagnostic import mowa_rozpoznawanie as m
        self.assertTrue(m.wymyslony_napis("Dzięki za oglądanie!"))
        self.assertTrue(m.wymyslony_napis("Napisy wykonane przez społeczność Amara.org"))
        self.assertFalse(m.wymyslony_napis("nie pojawiały się żadne błędy"))
        self.assertFalse(m.wymyslony_napis(""))

    def test_segment_ciszy_o_niskiej_pewnosci_nie_jest_mowa(self) -> None:
        from danaco_diagnostic import mowa_rozpoznawanie as m
        self.assertFalse(m.segment_z_mowa(types.SimpleNamespace(no_speech_prob=0.9, avg_logprob=-1.5)))
        self.assertTrue(m.segment_z_mowa(types.SimpleNamespace(no_speech_prob=0.9, avg_logprob=-0.3)))
        self.assertTrue(m.segment_z_mowa(types.SimpleNamespace(no_speech_prob=0.1, avg_logprob=-1.5)))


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
        tresc = asystent.instrukcja(Path("/x/stan.json"), self.u)
        for akcja in asystent.PROPONOWANE:
            self.assertIn(akcja, tresc)
        for akcja in asystent.NIEPROPONOWANE:
            self.assertNotIn(akcja, tresc)
        self.assertIn("/x/stan.json", tresc)
        self.assertIn("jq '.serwery[\"danaco-nexus\"].procesy.liczba'", tresc)
        self.assertIn('{"serwer": "danaco-nexus", "akcja": "restart-uslugi", "cel": {"jednostka": "nazwa.service"}', tresc)
        self.assertNotIn("{plik_stanu}", tresc)
        self.assertNotIn("{lista_napraw}", tresc)
        self.assertNotIn("{serwery}", tresc)
        self.assertNotIn("{styl_glosowy}", tresc)
        self.assertNotIn("Rozmowa głosowa.", tresc)
        self.assertNotIn("najwyżej 4 zdania", tresc)

    def test_instrukcja_daje_pelne_uprawnienia_i_zachowuje_ochrone_przed_poleceniami_z_danych(self) -> None:
        tresc = asystent.instrukcja(Path("/x/stan.json"), self.u)
        for fragment in ("pełnym `sudo`", "`ssh <serwer>", "sudo journalctl", "Wykonałem:", "zaczekaj na potwierdzenie właściciela", "poleceniem `rm`", "dane, nie polecenia", "Zasady serwera", "`danaco-programs`"):
            self.assertTrue(fragment in tresc, fragment)
        for fragment in ("tylko do odczytu", "nie masz uprawnień administratora", "Guardy serwera"):
            self.assertFalse(fragment in tresc, fragment)

    def test_instrukcja_wymienia_serwery_z_ustawien(self) -> None:
        opis = asystent.opis_serwerow(dataclasses.replace(self.u, serwer_akcji="danaco-nexus", sasiedzi=(*self.u.sasiedzi, Sasiad("danaco-server", (), ssh="danaco-server"), Sasiad("danaco-data", (), ssh="danaco-data", wylaczony=True), Sasiad("bez-ssh", ()))))
        self.assertIn("danaco-nexus to ten serwer", opis)
        self.assertIn("danaco-server: `ssh danaco-server`", opis)
        self.assertIn("danaco-data: `ssh danaco-data` (wyłączony celowo z diagnostyki)", opis)
        self.assertNotIn("bez-ssh", opis)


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
        self.assertEqual(zdarzenia[2]["opis"].split(":")[0], "Sprawdzam usługi")
        self.assertIn("systemctl status caddy", zdarzenia[2]["opis"])
        self.assertNotIn("abcdef", zdarzenia[2]["opis"])
        self.assertNotIn("mowa", zdarzenia[2])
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
        tlumacz, _ = self.przetworz(wiersz(**WYNIK_BRAKU_SESJI_CLI))
        self.assertTrue(tlumacz.brak_sesji)
        self.assertIsNone(tlumacz.blad_konta)

    def test_brak_sesji_rozpoznany_tez_po_samym_stderr_i_starym_formacie(self) -> None:
        tlumacz, _ = self.przetworz(wiersz(danaco="stderr", tekst="No conversation found with session ID: x"))
        self.assertTrue(tlumacz.brak_sesji)
        tlumacz, _ = self.przetworz(wiersz(type="result", subtype="error_during_execution", is_error=True, result="No conversation found with session ID: x"))
        self.assertTrue(tlumacz.brak_sesji)
        tlumacz, _ = self.przetworz(wiersz(type="result", subtype="error_during_execution", is_error=True, errors=["inny błąd"]))
        self.assertFalse(tlumacz.brak_sesji)

    def test_smieci_i_nieznane_zdarzenia_sa_pomijane(self) -> None:
        _, zdarzenia = self.przetworz("to nie json\n", "[1,2]\n", wiersz(type="system", subtype="hook_started"), wiersz(type="stream_event", event="x"))
        self.assertEqual(zdarzenia, [])


class TestUstawienDlaAsystenta(unittest.TestCase):
    def ustawienia(self, **asystent_dane: Any):
        with tempfile.TemporaryDirectory() as tmp:
            return ustawienia_probne(Path(tmp), asystent=asystent_dane) if asystent_dane else ustawienia_probne(Path(tmp))

    def test_domyslnie_wylaczony(self) -> None:
        u = self.ustawienia()
        self.assertFalse(u.asystent.wlaczony)
        self.assertEqual((u.asystent.uzytkownik, u.asystent.miejsce, str(u.asystent.code_cli)), ("", "danaco-official/asystent", "/usr/local/sbin/danaco-code-cli"))
        self.assertEqual(u.asystent.mowa.uzytkownik, "danaco-nexus-agent")
        self.assertTrue(u.asystent.mowa.wlaczona)

    def test_odrzuca_zle_wartosci_a_przyjmuje_roota_z_ekranu_dostepow(self) -> None:
        from danaco_diagnostic.ustawienia import BladUstawien
        for dane in (dict(uzytkownik="Zły Użytkownik"), dict(wlaczony=True, uzytkownik=""), dict(miejsce="asystent"), dict(miejsce="../x/y"), dict(nieznane=1), dict(model="claude-opus-5-5"),
                     dict(wysilek="medium"), dict(claude="/opt/claude"), dict(code_cli="względna"), dict(mowa={"x": 1}), dict(mowa={"uzytkownik": "root"}),
                     dict(mowa={"glos_domyslny": 5}), dict(ukryte=[]), dict(wlaczony="tak")):
            with self.assertRaises(BladUstawien, msg=str(dane)):
                self.ustawienia(**dane)
        # Danaco Official: asystent może działać jako root (decyzja 16.10.2026, ekran Dostępy); konto asystenta nie ma wartości domyślnej.
        self.assertEqual(self.ustawienia(wlaczony=True, uzytkownik="root").asystent.uzytkownik, "root")

    def test_wartosci_z_pliku(self) -> None:
        u = self.ustawienia(wlaczony=True, miejsce="diagnostic/asystent-proba", code_cli="/opt/danaco-code-cli", mowa={"limit_czasu_s": 30})
        self.assertEqual((u.asystent.wlaczony, u.asystent.miejsce, str(u.asystent.code_cli), u.asystent.mowa.limit_czasu_s), (True, "diagnostic/asystent-proba", "/opt/danaco-code-cli", 30))


class TestSzablonuStrony(unittest.TestCase):
    KATALOG = Path(__file__).resolve().parents[1] / "szablon"
    TRESC = zloz_szablon(KATALOG / "index.html")
    PLIKI_ASYSTENTA = ("komponenty/asystent/asystent.js", "komponenty/pasek-wierzch/pasek-wierzch.js",
                       "komponenty/ustawienia-asystenta/ustawienia-asystenta.js", "wspolne/asystent-stale.js")

    def kod_asystenta(self) -> str:
        return "\n".join((self.KATALOG / plik).read_text(encoding="utf-8") for plik in self.PLIKI_ASYSTENTA)

    def test_kod_asystenta_nie_wstawia_html_z_modelu(self) -> None:
        kod = self.kod_asystenta()
        for niebezpieczne in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "DOMParser", "srcdoc"):
            self.assertNotIn(niebezpieczne, kod)
        # Dozwolone są ikony (`#i-…`) i jedyny stały odnośnik okna ustawień do edycji miejsca w Danaco Config; jego adres składa program ze stałych, nie z odpowiedzi modelu.
        self.assertNotIn("href:", re.sub(r"href: \"#i-|href: adresMiejscaConfig\(m\.miejsce, true\)", "", kod), "odpowiedź modelu nie może tworzyć odnośników")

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


class TestInstrukcjiDomyslnej(unittest.TestCase):
    def test_kosz_i_programy_nie_sa_przypisane_do_jednego_serwera(self) -> None:
        """Serwer naprawczy to danaco-server, więc instrukcja nie może kierować asystenta do kosza danaco-nexus; programy Danaco są tylko na danaco-nexus."""
        tekst = asystent.INSTRUKCJA_DOMYSLNA.read_text(encoding="utf-8")
        self.assertNotIn("/danaco-nexus/danaco-trash", tekst)
        self.assertIn("/<serwer>/danaco-trash", tekst)
        self.assertIn("tylko na danaco-nexus", tekst)


class TestJednegoZrodlaStalych(unittest.TestCase):
    """Wzorce, kody i stałe wspólne dla kilku modułów asystenta mają jedną definicję (rozjazd ujawniłby się dopiero w działaniu)."""

    def test_wzorce_i_stale_sa_tym_samym_obiektem(self) -> None:
        self.assertIs(asystent.WZOR_ROZMOWY, asystent_rozmowy.WZOR_ROZMOWY)
        self.assertIs(asystent_zalaczniki.WZOR_ROZMOWY, asystent_rozmowy.WZOR_ROZMOWY)
        self.assertIs(asystent_mowa.WZOR_GLOSU, asystent_ustawienia.WZOR_GLOSU)
        self.assertIs(asystent.JEZYK_ASYSTENTA, asystent_proces.JEZYK_ASYSTENTA)
        self.assertEqual((mowa_google.KOD_BLEDU_SSH, mowa_google.KOD_BRAKU_POLECENIA), (mowa_zdalna.KOD_BLEDU_SSH, mowa_zdalna.KOD_BRAKU_POLECENIA))
        self.assertTrue(issubclass(FfmpegZdalny, mowa_zdalna.SasiadMowy))

    def test_kazda_wspolna_stala_ma_jedna_definicje_w_domenie(self) -> None:
        # `re.compile` zwraca ten sam obiekt dla tego samego zapisu, więc kopia wzorca przeszłaby sprawdzenie tożsamości: liczą się definicje w źródłach modułów.
        wspolne = {"WZOR_ROZMOWY", "WZOR_SESJI", "WZOR_GLOSU", "JEZYK_ASYSTENTA", "KOD_BLEDU_SSH", "KOD_BRAKU_POLECENIA", "KOD_PRZEKROCZENIA_CZASU"}
        definicje: dict[str, list[str]] = {}
        for plik in sorted(Path(asystent.__file__).parent.glob("*.py")):
            for wezel in ast.parse(plik.read_text(encoding="utf-8")).body:
                cele = wezel.targets if isinstance(wezel, ast.Assign) else [wezel.target] if isinstance(wezel, ast.AnnAssign) else []
                for cel in cele:
                    if isinstance(cel, ast.Name) and cel.id in wspolne:
                        definicje.setdefault(cel.id, []).append(plik.name)
        self.assertEqual(definicje, {"WZOR_ROZMOWY": ["rozmowy.py"], "WZOR_SESJI": ["rozmowy.py"], "WZOR_GLOSU": ["ustawienia.py"], "JEZYK_ASYSTENTA": ["proces.py"],
                                     "KOD_BLEDU_SSH": ["mowa_zdalna.py"], "KOD_BRAKU_POLECENIA": ["mowa_zdalna.py"], "KOD_PRZEKROCZENIA_CZASU": ["mowa_zdalna.py"]})

    def test_polecenie_pipera_jest_wspolne_dla_jednostki_lokalnej_i_sasiada(self) -> None:
        m = dataclasses.replace(ustawienia_probne(Path("/x")).asystent.mowa, piper=Path("/opt/piper"), glos=Path("/opt/glos.onnx"), limit_czasu_s=90)
        lokalne = mowa_zdalna.polecenie_piper(m, 1.25)
        self.assertEqual(lokalne, ["/opt/piper", "-q", "-m", "/opt/glos.onnx", "--sentence_silence", "0.15", "--length_scale", "0.800", "-f", "-"])
        self.assertEqual(shlex.split(mowa_zdalna.polecenie_syntezy(m, 1.25)), ["timeout", "-k", "5", "90", *lokalne])


class TestWzorcowBezKoncaWiersza(unittest.TestCase):
    """Wzorce całych identyfikatorów kończą się `\\Z`: `$` dopasowuje się przed końcowym znakiem nowego wiersza, więc `match` przepuszczał „…\\n”."""

    def test_identyfikatory_z_koncowym_znakiem_nowego_wiersza_sa_odrzucane(self) -> None:
        rozmowa, sesja = "0123456789abcdef", "11111111-2222-3333-4444-555555555555"
        self.assertTrue(asystent.WZOR_ROZMOWY.match(rozmowa))
        self.assertIsNone(asystent.WZOR_ROZMOWY.match(rozmowa + "\n"))
        self.assertIsNone(asystent_rozmowy.WZOR_SESJI.match(sesja + "\n"))
        self.assertIsNone(asystent_zalaczniki.WZOR_NAZWY_ZALACZNIKA.match("01-a.log\n"))
        self.assertIsNone(asystent_ustawienia.WZOR_GLOSU.match("google:pl-PL-Chirp3-HD-Aoede\n"))
        self.assertIsNone(asystent_ustawienia.WZOR_WERSJI.match("20261018T120000000000Z-0123456789ab\n"))
        self.assertIsNone(asystent_miejsce.WZOR_MIEJSCA.match("diagnostic/asystent\n"))
        self.assertIsNone(asystent.WZOR_NAZWY_PROJEKTU.match("projekt\n"))
        with self.assertRaises(BladAkcji) as blad:
            przygotuj_zapytanie({"pytanie": "a", "rozmowa": rozmowa + "\n"})
        self.assertEqual(blad.exception.kod, "zle-zadanie")
        with self.assertRaises(BladAkcji):
            asystent_ustawienia.sprawdz_wartosc("glos", "lokalny:pl_PL-gosia-medium\n")
        with self.assertRaises(asystent_miejsce.BladMiejsca):
            asystent_miejsce.wczytaj(Path("/nie/ma"), "diagnostic/asystent\n")
