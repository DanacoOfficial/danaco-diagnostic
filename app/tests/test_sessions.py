# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Strona „Sesje”: odczyty `sesje-dodatki` (podagenci ze zleceń, koszt i model sesji) i `sesje-kroki` (ostatnie kroki jako same metadane) oraz ich rejestracja w programie.

Najważniejsza własność to prywatność: żadna treść rozmowy ani zadania agenta nie może wyjść w odpowiedzi, nawet gdy zawiera sekret."""

import json
import os
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from danaco_diagnostic import management_reads, orders, sessions
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.authentication import BladAkcji

from .base import ustawienia_probne
from .test_danaco_code_cli_sessions import SEKRET, U1, PodstawaSesjiClaude

SESJA = "09ee9d16-b1e7-4c53-afa5-b5f003445d4c"
TERAZ = time.time()


def _zapisz(sciezka: Path, dane) -> None:
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    sciezka.write_text(json.dumps(dane) if not isinstance(dane, str) else dane, encoding="utf-8")


def _agent(cache: Path, nr: int, konto: str = "danaco-official", sesja: str = SESJA, **pola) -> Path:
    katalog = cache / "accounts" / konto / "agenci-w-tle" / sesja / f"{nr:03d}"
    dane = {"nr": nr, "typ": "wykonawca", "model": "claude-sonnet-5-5", "opis": f"zadanie {nr}", "zadanie": "Pełne zadanie z danymi prywatnymi", "stan": "pracuje",
            "start": orders.teraz_iso(TERAZ - 600), "koniec": None, "tur": 4, "koszt_usd": 2.5, "pid_runnera": os.getpid(), "konto_modelu": "konto-3",
            "ostatni_krok": "pisze: treść rozmowy", "blad": ""}
    dane.update(pola)
    _zapisz(katalog / "agent.json", dane)
    return katalog


def _koszty(dane: Path, sesje: list[dict], zaktualizowano: float | None = None) -> None:
    _zapisz(dane / "costs" / "current.json", {"wersja": 1, "zaktualizowano": orders.teraz_iso(TERAZ if zaktualizowano is None else zaktualizowano), "sesje": sesje,
                                              "cennik": {"zrodlo": "wbudowany", "podstawa": {"sonnet-5-5": "regression", "opus-5-5": "regression"}}})


class PodstawaDodatkow(unittest.TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.katalog = Path(tmp.name)
        self.cache = self.katalog / "danaco-cache"
        (self.cache / "accounts").mkdir(parents=True)
        self.dane = self.katalog / "stan" / "data"
        self.u = ustawienia_probne(self.katalog, serwer="danaco-server", wyjscie=str(self.katalog / "stan"))
        orders._pamiec_agentow.clear()
        patch = mock.patch.object(orders, "CACHE", self.cache)
        patch.start()
        self.addCleanup(patch.stop)

    def dodatki(self) -> dict:
        return sessions.odczytaj_dodatki(Kontekst(self.u), None)


class KosztyISesje(PodstawaDodatkow):
    def test_koszt_model_i_czasy_sesji_z_agregacji(self) -> None:
        _koszty(self.u.katalog_danych, [
            {"id": f"danaco-official/{SESJA}", "konto": "danaco-official", "usd": 12.3456, "sub_usd": 2.0, "tury": 40, "modele": {"sonnet-5-5": 3.0, "opus-5-5": 9.3456},
             "pierwszy": "2026-10-21T08:00:00Z", "ostatni": "2026-10-21T09:00:00Z", "projekt": "-danaco-server-danaco-projects-danaco-diagnostic"}])
        wynik = self.dodatki()["costs"]
        self.assertTrue(wynik["available"])
        self.assertFalse(wynik["stale"])
        s = wynik["sessions"][SESJA]
        self.assertEqual((s["cost_usd"], s["subagents_usd"], s["turns"], s["model"], s["account"]), (12.3456, 2.0, 40, "opus-5-5", "danaco-official"))
        self.assertEqual((s["first"], s["last"]), ("2026-10-21T08:00:00Z", "2026-10-21T09:00:00Z"))
        self.assertEqual(wynik["models"], ["opus-5-5", "sonnet-5-5"])

    def test_sesja_przejeta_na_dwoch_kontach_liczy_sie_raz_wedlug_wiekszego_kosztu(self) -> None:
        _koszty(self.u.katalog_danych, [{"id": f"danaco-diagnostic/{SESJA}", "usd": 1.0, "modele": {"haiku": 1.0}}, {"id": f"danaco-official/{SESJA}", "usd": 7.0, "modele": {"sonnet-5-5": 7.0}}])
        s = self.dodatki()["costs"]["sessions"]
        self.assertEqual(list(s), [SESJA])
        self.assertEqual((s[SESJA]["cost_usd"], s[SESJA]["account"]), (7.0, "danaco-official"))

    def test_brak_agregacji_to_dostepne_falsz_a_nie_blad(self) -> None:
        wynik = self.dodatki()
        self.assertFalse(wynik["costs"]["available"])
        self.assertEqual(wynik["costs"]["sessions"], {})
        self.assertEqual(wynik["agents"], [])

    def test_stare_koszty_sa_oznaczone_a_odczyt_niczego_nie_uruchamia(self) -> None:
        _koszty(self.u.katalog_danych, [], zaktualizowano=TERAZ - 7200)
        with mock.patch("danaco_diagnostic.costs.subprocess.run") as run:
            wynik = self.dodatki()
        self.assertTrue(wynik["costs"]["stale"])
        run.assert_not_called()

    def test_pozycje_bez_poprawnych_pol_sa_pomijane(self) -> None:
        _koszty(self.u.katalog_danych, [{"id": "bez-ukosnika", "usd": 1}, {"id": f"a/{SESJA}", "usd": "tanio"}, "nie-slownik", {"id": f"a/{SESJA}", "usd": True}])
        self.assertEqual(self.dodatki()["costs"]["sessions"], {})

    def test_uszkodzony_plik_kosztow_to_brak_danych(self) -> None:
        _zapisz(self.u.katalog_danych / "costs" / "current.json", "{nie json")
        self.assertFalse(self.dodatki()["costs"]["available"])

    def test_odczyt_nie_przyjmuje_parametrow(self) -> None:
        with self.assertRaises(BladAkcji):
            sessions.odczytaj_dodatki(Kontekst(self.u), {"x": 1})


class PodagenciZeZlecen(PodstawaDodatkow):
    def test_agent_ma_rodzica_stan_czas_koszt_i_model(self) -> None:
        _agent(self.cache, 1, budget_usd=10, max_turns=50, order_id="z1")
        wynik = self.dodatki()
        self.assertTrue(wynik["orders_available"])
        a = wynik["agents"][0]
        self.assertEqual((a["id"], a["session"], a["number"], a["account"], a["state"], a["state_label"]), (f"danaco-official:{SESJA}:1", SESJA, 1, "danaco-official", "pracuje", "Pracuje"))
        self.assertEqual((a["description"], a["model"], a["cost_usd"], a["budget_usd"], a["turns"], a["max_turns"], a["order"]), ("zadanie 1", "sonnet-5-5", 2.5, 10, 4, 50, "z1"))
        self.assertGreaterEqual(a["duration_s"], 599)

    def test_dwa_konta_i_brak_katalogu_agentow(self) -> None:
        _agent(self.cache, 1, konto="danaco-official")
        _agent(self.cache, 1, konto="danaco-diagnostic")
        self.assertEqual({a["account"] for a in self.dodatki()["agents"]}, {"danaco-official", "danaco-diagnostic"})
        with mock.patch.object(orders, "CACHE", self.katalog / "nie-ma"):
            wynik = self.dodatki()
        self.assertFalse(wynik["orders_available"])
        self.assertEqual(wynik["agents"], [])

    def test_agent_bez_zywego_procesu_ma_znacznik_bledu_bez_jego_tresci(self) -> None:
        _agent(self.cache, 1, pid_runnera=2 ** 22 + 7)
        a = self.dodatki()["agents"][0]
        self.assertEqual(a["state"], "blad")
        self.assertTrue(a["failed"])
        self.assertNotIn("bez zapisu stanu", json.dumps(a, ensure_ascii=False))

    def test_tresc_zadania_ostatni_krok_i_blad_nie_wychodza(self) -> None:
        _agent(self.cache, 1, zadanie=f"Zrób to z token={SEKRET}", ostatni_krok=f"password: {SEKRET}", blad="szczegóły z rozmowy")
        tekst = json.dumps(self.dodatki(), ensure_ascii=False)
        for fragment in ("Pełne zadanie", SEKRET, "treść rozmowy", "szczegóły z rozmowy", "zadanie\"", "ostatni_krok"):
            self.assertNotIn(fragment, tekst)

    def test_model_spoza_cennika_dostaje_etykiete_inny(self) -> None:
        _agent(self.cache, 1, model="claude-nowy-9")
        self.assertEqual(self.dodatki()["agents"][0]["model"], "inny:nowy-9")

    def test_program_zarzadzajacy_agentami_jest_zgloszony_stronie(self) -> None:
        with mock.patch.object(orders, "silnik", return_value=Path("/x/background_agents.py")):
            self.assertTrue(self.dodatki()["engine"])
        with mock.patch.object(orders, "silnik", return_value=None):
            self.assertFalse(self.dodatki()["engine"])


class KrokiSesji(PodstawaSesjiClaude):
    def kroki(self, **parametry) -> dict:
        return sessions.odczytaj_kroki(self.kontekst_sesji(), parametry)

    def test_kroki_sesji_to_sama_chronologia_bez_tresci(self) -> None:
        wynik = self.kroki(session=U1)
        self.assertEqual((wynik["kind"], wynik["key"]), ("session", U1))
        role = [k["role"] for k in wynik["steps"]]
        self.assertIn("prompt", role)
        self.assertIn("reply", role)
        self.assertIn("tool", role)
        self.assertIn("result", role)
        narzedzie = next(k for k in wynik["steps"] if k["role"] == "tool")
        self.assertEqual(narzedzie["tool"], "Bash")
        self.assertTrue(any(k["error"] for k in wynik["steps"] if k["role"] == "result"))
        self.assertTrue(any(k["subagent"] for k in wynik["steps"]))

    def test_zadna_tresc_rozmowy_ani_sekret_nie_wychodzi(self) -> None:
        tekst = json.dumps(self.kroki(session=U1), ensure_ascii=False)
        for fragment in (SEKRET, "Napraw listę sesji", "Zaczynam od odczytu", "Gotowe.", "Odczyt katalogu", "export GITHUB_TOKEN", "xxxx", '"tekst"', '"text"'):
            self.assertNotIn(fragment, tekst)
        for klucz in json.loads(tekst)["steps"]:
            self.assertEqual(set(klucz), {"time", "role", "tool", "subagent", "error"})

    def test_liczba_krokow_jest_ograniczona_do_ostatnich(self) -> None:
        with mock.patch.object(sessions, "MAKS_KROKOW", 3):
            wynik = self.kroki(session=U1)
        self.assertEqual(len(wynik["steps"]), 3)

    def test_nieznana_sesja_to_blad_a_nie_pusty_wynik(self) -> None:
        with self.assertRaises(BladAkcji):
            self.kroki(session="99999999-9999-4999-8999-999999999999")

    def test_parametry_musza_wskazac_sesje_albo_agenta(self) -> None:
        for zle in ({}, {"session": U1, "agent": "x"}, {"inne": 1}):
            with self.subTest(zle=zle), self.assertRaises(BladAkcji):
                self.kroki(**zle)


class KrokiAgenta(PodstawaDodatkow):
    def test_zdarzenia_agenta_to_role_i_nazwy_narzedzi_bez_tekstu(self) -> None:
        katalog = _agent(self.cache, 1)
        wiersze = [
            {"type": "assistant", "message": {"content": [{"type": "text", "text": f"Myślę o {SEKRET}"}, {"type": "tool_use", "name": "Edit", "input": {"file_path": "/tajny/plik.py"}}]}},
            {"type": "result", "result": "wynik z danymi prywatnymi"},
        ]
        (katalog / "przebieg.jsonl").write_text("".join(json.dumps(w) + "\n" for w in wiersze), encoding="utf-8")
        wynik = sessions.odczytaj_kroki(Kontekst(self.u), {"agent": f"danaco-official:{SESJA}:1"})
        self.assertEqual([(k["role"], k["tool"]) for k in wynik["steps"]], [("reply", None), ("tool", "Edit"), ("result", None)])
        tekst = json.dumps(wynik, ensure_ascii=False)
        for fragment in (SEKRET, "/tajny/plik.py", "prywatnymi", "Myślę"):
            self.assertNotIn(fragment, tekst)

    def test_agent_bez_przebiegu_i_zly_identyfikator(self) -> None:
        _agent(self.cache, 1)
        with self.assertRaises(BladAkcji):
            sessions.odczytaj_kroki(Kontekst(self.u), {"agent": f"danaco-official:{SESJA}:1"})
        with self.assertRaises(BladAkcji):
            sessions.odczytaj_kroki(Kontekst(self.u), {"agent": "../../etc/passwd"})


class Rejestracja(unittest.TestCase):
    def test_odczyty_sa_w_rejestrze_odczytow_zarzadzania(self) -> None:
        self.assertIs(management_reads.ODCZYTY[sessions.ODCZYT_DODATKI], sessions.odczytaj_dodatki)
        self.assertIs(management_reads.ODCZYTY[sessions.ODCZYT_KROKI], sessions.odczytaj_kroki)

    def test_odczyt_przez_rejestr_zwraca_dane_serwera(self) -> None:
        with TemporaryDirectory() as tmp:
            u = ustawienia_probne(Path(tmp), serwer="danaco-server", wyjscie=str(Path(tmp) / "stan"))
            with mock.patch.object(orders, "CACHE", Path(tmp) / "brak"):
                wynik = management_reads.odczytaj(Kontekst(u), sessions.ODCZYT_DODATKI, None)
        self.assertEqual(wynik["server"], "danaco-server")


if __name__ == "__main__":
    unittest.main()
