# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Pełny wykaz sesji Claude: zbieranie sesji z katalogów kont i konfiguracji Claude, odrzucanie znaczników szablonu, opis i przebieg,
rodzaj procesu sesji, usuwanie do kosza i kończenie procesu sesji (moduł i akcje usługi)."""

import contextlib
import dataclasses
import json
import os
import shlex
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import explorer, directory_check, processes, session_processes, danaco_code_cli_sessions
from danaco_diagnostic import management_reads as oz
from danaco_diagnostic.authentication import BladAkcji

from .base import FalszywyProc, PrzypadekZKatalogiem, ustawienia_probne
from .test_actions import PodstawaAkcji
from .test_server import PodstawaSerwera
from .test_task_details import FalszywyProces

U1 = "11111111-1111-4111-8111-111111111111"
U2 = "22222222-2222-4222-8222-222222222222"
U3 = "33333333-3333-4333-8333-333333333333"
U4 = "44444444-4444-4444-8444-444444444444"
U5 = "55555555-5555-4555-8555-555555555555"
SZABLON_README = """# Sesja

## Cel
<!-- szablon: uzupełnij -->
(cel sesji - uzupełnia agent)

## Projekt i wyniki
(katalog projektu i ścieżki wyników)

## Stan
Zrobione: lista sesji. W toku: testy.
<!-- ukryty
komentarz -->
"""
SEKRET = "ghp_" + "A" * 36


def rekord(typ: str, tresc: Any, **pola: Any) -> dict[str, Any]:
    return {"type": typ, "message": {"role": typ, "content": tresc}, "timestamp": "2026-10-10T08:00:00.000Z", **pola}


def zapisz_jsonl(sciezka: Path, rekordy: list[dict[str, Any]]) -> Path:
    sciezka.parent.mkdir(parents=True, exist_ok=True)
    sciezka.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rekordy), encoding="utf-8")
    return sciezka


def postarz(*sciezki: Path, sekundy: float = 3600) -> None:
    """Czas zmiany sprzed `sekundy` dla plików i katalogów (świeży zapis oznacza sesję, która może jeszcze pracować)."""
    czas = time.time() - sekundy
    for sciezka in sciezki:
        wpisy = [sciezka]
        for katalog, podkatalogi, pliki in os.walk(sciezka):
            wpisy += [Path(katalog, nazwa) for nazwa in (*podkatalogi, *pliki)]
        for wpis in wpisy:
            os.utime(wpis, (czas, czas), follow_symlinks=False)


class PodstawaSesjiClaude(PrzypadekZKatalogiem):
    def setUp(self) -> None:
        super().setUp()
        self.proc = FalszywyProc(self.katalog)
        self.dom_wlasciciela = self.katalog / "dom-wlasciciela"
        self.profil = self.katalog / "projekty" / "danaco-nexus-1.0" / "environments" / "production" / "nexus" / "data" / "claude-profil"
        self.u = ustawienia_probne(self.katalog, asystent={"uzytkownik": "danaco-official"}, konfiguracje_claude=[str(self.katalog / "projekty" / "*" / "environments" / "*" / "*" / "data" / "claude-profil")])
        zalozenie = mock.patch.object(danaco_code_cli_sessions, "_konta_systemu", return_value=[("danaco-official", str(self.dom_wlasciciela)), ("bez-domu", "/"), ("brak", str(self.katalog / "nie-ma"))])
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        self.zbuduj()

    def zbuduj(self) -> None:
        projekty = self.dom_wlasciciela / ".claude" / "projects" / "-srv-projekt"
        self.t1 = zapisz_jsonl(projekty / f"{U1}.jsonl", [
            {"type": "system", "subtype": "informational", "content": "start", "cwd": "/srv/projekt", "entrypoint": "cli", "version": "2.1.290", "timestamp": "2026-10-10T07:00:00.000Z"},
            rekord("user", "<command-name>/clear</command-name>"),
            rekord("user", f"Napraw listę sesji, token {SEKRET}", cwd="/srv/projekt"),
            rekord("assistant", [{"type": "thinking", "thinking": "ukryte"}, {"type": "text", "text": "Zaczynam od odczytu."}]),
            rekord("assistant", [{"type": "tool_use", "name": "Bash", "input": {"command": f"export GITHUB_TOKEN={SEKRET}", "description": "Odczyt katalogu"}}]),
            rekord("user", [{"type": "tool_result", "content": "x" * 900, "is_error": False}]),
            rekord("user", [{"type": "tool_result", "content": [{"type": "text", "text": "błąd"}], "is_error": True}]),
            rekord("assistant", [{"type": "text", "text": "Gotowe."}], isSidechain=True),
        ])
        self.katalog_sesji = self.katalog / "sesje" / "danaco-official" / "2026-10-10-11111111"
        self.katalog_sesji.mkdir(parents=True)
        (self.katalog_sesji / "sesja.json").write_text(json.dumps({"session_id": U1, "cwd": "/srv/projekt", "nazwa": None, "utworzono": "2026-10-10 07:00:00 UTC", "stan": "zakończona"}), encoding="utf-8")
        (self.katalog_sesji / "README.md").write_text(SZABLON_README.replace("## Stan", f"Hasło: password={SEKRET}\n\n## Stan"), encoding="utf-8")
        (self.katalog_sesji / "robocze").mkdir()
        (self.katalog_sesji / "robocze" / "notatka.txt").write_text("notatka", encoding="utf-8")
        os.link(self.t1, self.katalog_sesji / "transkrypt.jsonl")
        self.t2 = zapisz_jsonl(projekty / f"{U2}.jsonl", [
            {"type": "user", "message": {"role": "user", "content": "Pierwsze pytanie"}, "entrypoint": "claude-desktop", "cwd": "/srv/inny"},
            {"type": "custom-title", "customTitle": "Stary tytuł", "sessionId": U2},
            {"type": "custom-title", "customTitle": "Nowy tytuł", "sessionId": U2},
        ])
        zapisz_jsonl(projekty / U2 / "subagents" / "agent-a.jsonl", [rekord("user", "podagent")])
        zapisz_jsonl(self.profil / "projects" / "-nexus" / f"{U3}.jsonl", [{"type": "user", "message": {"content": "Pytanie klienta Nexusa"}, "entrypoint": "sdk-cli"}])
        zapisz_jsonl(self.u.katalog_danych_asystenta / "konfiguracja" / "projects" / "-asystent" / f"{U4}.jsonl", [rekord("user", "Pytanie do asystenta")])
        (self.dom_wlasciciela / ".claude" / "projects" / "-srv-projekt" / "nie-sesja.jsonl").write_text("{}", encoding="utf-8")
        agent = self.katalog / "sesje" / "agent" / "2026-10-01-deadbeef"
        agent.mkdir(parents=True)
        (agent / "README.md").write_text("## Cel\nPorządek w katalogach agenta\n\n## Stan\n(co zrobione)\n", encoding="utf-8")
        postarz(self.katalog / "sesje", self.dom_wlasciciela, self.profil, self.u.katalog_danych_asystenta)

    def kontekst_sesji(self):
        return self.kontekst(self.u, self.proc)

    def lista(self) -> dict[str, Any]:
        return danaco_code_cli_sessions.odczytaj_liste(self.kontekst_sesji(), None)

    def po_kluczu(self) -> dict[str, dict[str, Any]]:
        return {s["klucz"]: s for s in self.lista()["sesje"]}


class TestZbieraniaSesji(PodstawaSesjiClaude):
    def test_wszystkie_sesje_wszystkich_korzeni_i_kont(self) -> None:
        wynik = self.lista()
        sesje_ = {s["klucz"]: s for s in wynik["sesje"]}
        self.assertEqual(set(sesje_), {U1, U2, U3, U4, "agent/2026-10-01-deadbeef"})
        self.assertEqual({r["rodzaj"] for r in wynik["korzenie"]}, {"dom", "aplikacja", "asystent"})
        # Konto sesji to nazwa z danych: dom konta (U1, U2), asystent z ustawień (U4), katalog sesji (agent), a dla profilu aplikacji (U3)
        # właściciel katalogu — konto, które uruchamia testy, więc liczba sesji konta zależy od niego, a nie od stałej nazwy konta.
        oczekiwane = {"danaco-official": 3, "agent": 1}
        oczekiwane[Path(self.profil).owner()] = oczekiwane.get(Path(self.profil).owner(), 0) + 1
        self.assertEqual({w["konto"]: w["sesje"] for w in wynik["konta"]}, oczekiwane)
        self.assertEqual(sesje_[U1]["kategoria"], "wlasciciel-terminal")
        self.assertEqual(sesje_[U2]["kategoria"], "wlasciciel-aplikacja")
        self.assertEqual((sesje_[U3]["kategoria"], sesje_[U3]["konto"]), ("aplikacja", Path(self.profil).owner()))
        self.assertEqual(sesje_[U4]["kategoria"], "asystent")
        self.assertFalse(wynik["przyciete"])

    def test_tytul_cel_i_stan_bez_znacznikow_szablonu(self) -> None:
        sesje_ = self.po_kluczu()
        s1 = sesje_[U1]
        self.assertIsNone(s1["cel"])
        self.assertEqual(s1["tytul_zrodlo"], "pytanie")
        self.assertNotIn(SEKRET, s1["tytul"])
        self.assertTrue(s1["tytul"].startswith("Napraw listę sesji"))
        self.assertEqual(s1["stan_opis"], "Zrobione: lista sesji. W toku: testy.")
        self.assertEqual((sesje_[U2]["tytul"], sesje_[U2]["tytul_zrodlo"]), ("Nowy tytuł", "tytul"))
        agent = sesje_["agent/2026-10-01-deadbeef"]
        self.assertEqual((agent["tytul"], agent["cel"], agent["stan_opis"]), ("Porządek w katalogach agenta", "Porządek w katalogach agenta", None))
        tekst = json.dumps(self.lista(), ensure_ascii=False)
        self.assertNotIn("<!--", tekst)
        self.assertNotIn("uzupełnia agent", tekst)
        self.assertNotIn(SEKRET, tekst)

    def test_projekt_sciezki_czasy_i_rozmiar_z_twardym_dowiazaniem_raz(self) -> None:
        s1 = self.po_kluczu()[U1]
        self.assertEqual(s1["katalog_projektu"], "/srv/projekt")
        self.assertEqual(s1["katalog_sesji"], str(self.katalog_sesji))
        self.assertEqual(s1["transkrypty"], [str(self.t1)])
        self.assertEqual(s1["utworzono"], "2026-10-10T07:00:00Z")
        oczekiwany = sum(p.stat().st_size for p in (self.t1, self.katalog_sesji / "sesja.json", self.katalog_sesji / "README.md", self.katalog_sesji / "robocze" / "notatka.txt"))
        self.assertEqual((s1["rozmiar_b"], s1["rozmiar_pelny"]), (oczekiwany, True))
        s2 = self.po_kluczu()[U2]
        self.assertEqual(s2["katalogi_transkryptow"], [str(self.t2)[:-6]])
        self.assertEqual(s2["katalog_projektu"], "/srv/inny")

    def test_katalog_konfiguracji_dzialajacego_procesu_i_bez_dowiazan(self) -> None:
        inny = self.katalog / "inny-profil"
        zapisz_jsonl(inny / "projects" / "-x" / f"{U5}.jsonl", [rekord("user", "Sesja z procesu")])
        self.proc.dodaj(40, "claude", argv=["/opt/code-cli/bin/danaco-official-engine-production"], uid=os.getuid(), srodowisko={"CLAUDE_CONFIG_DIR": str(inny)})
        dowiazany = self.dom_wlasciciela / ".claude" / "projects" / "-dowiazanie"
        dowiazany.symlink_to(inny / "projects" / "-x")
        sesje_ = self.po_kluczu()
        self.assertIn(U5, sesje_)
        self.assertEqual(sesje_[U5]["konfiguracja"], str(inny))
        self.assertEqual(sesje_[U5]["transkrypty"], [str(inny / "projects" / "-x" / f"{U5}.jsonl")])

    def test_tekst_sekcji_i_cel_w_porzadku_procesow(self) -> None:
        self.assertIsNone(session_processes.tekst_sekcji(SZABLON_README, "Cel"))
        self.assertEqual(session_processes.tekst_sekcji(SZABLON_README, "stan"), "Zrobione: lista sesji. W toku: testy.")
        self.assertIsNone(session_processes.tekst_sekcji("bez sekcji", "Cel"))
        self.assertEqual(session_processes.tekst_sekcji("## Cel\n<!-- x -->Prawdziwy cel\n", "Cel"), "Prawdziwy cel")
        self.assertIsNone(directory_check._cel_sesji(self.kontekst_sesji(), str(self.katalog_sesji)))

    def test_klucz_sesji(self) -> None:
        self.assertEqual(danaco_code_cli_sessions.klucz_sesji(U1), U1)
        self.assertEqual(danaco_code_cli_sessions.klucz_sesji("agent/2026-10-01-deadbeef"), "agent/2026-10-01-deadbeef")
        for zly in (None, 5, "", "../x", "danaco-official/..", "danaco-official/.", "a/b/c", "Danaco-Official/x", "danaco-official/-x", "A" * 8 + U1[8:], "danaco-official/" + "x" * 120):
            with self.subTest(klucz=zly), self.assertRaises(BladAkcji) as kontekst:
                danaco_code_cli_sessions.klucz_sesji(zly)
            self.assertEqual(kontekst.exception.kod, "zle-zadanie")
        with self.assertRaises(BladAkcji) as kontekst:
            danaco_code_cli_sessions.znajdz(self.kontekst_sesji(), U5)
        self.assertEqual(kontekst.exception.kod, "cel-zmienil-sie")

    def test_katalogi_kont_nie_sa_sesjami_takze_gdy_ustawienie_wskazuje_danaco_user(self) -> None:
        """Odtworzenie 15.10.2026: `sesje` wskazywało `danaco-user`, więc domy kont, katalogi grup tożsamości i `<konto>/klucze` szły
        do kosza jako sesje. Teraz wykaz bierze tylko katalogi `<data>-<id>`, a domy i katalogi grup są chronione."""
        uzytkownicy = self.katalog / "danaco-user"
        dom_agenta = uzytkownicy / "danaco-official" / "danaco-nexus-agent"
        dom_huba = uzytkownicy / "danaco-code-cli" / "danaco-hub"
        asystenci_lexa = uzytkownicy / "danaco-code-cli" / "danaco-lex"
        dom_diagnostic = uzytkownicy / "danaco-diagnostic"
        for katalog in (dom_agenta / ".claude", dom_huba, asystenci_lexa, dom_diagnostic / "klucze", dom_diagnostic / "node_modules", uzytkownicy / "danaco-vm-remote" / "wymiana"):
            katalog.mkdir(parents=True, exist_ok=True)
        for dom in (dom_agenta, dom_huba, asystenci_lexa, uzytkownicy / "danaco-official"):
            (dom / "README.md").write_text("## Cel\nKatalog domowy konta\n", encoding="utf-8")
        sesja_w3 = dom_agenta / "sessions" / "danaco-server" / "2026-10-15-abcdef12"
        sesja_asystenta = asystenci_lexa / "sessions" / "danaco-lex" / "klient" / "2026-10-15-0badc0de"
        for katalog in (sesja_w3, sesja_asystenta, dom_diagnostic / "sessions" / "danaco-x"):
            katalog.mkdir(parents=True)
        (sesja_w3 / "README.md").write_text("## Cel\nSesja agenta\n", encoding="utf-8")
        (sesja_asystenta / "sesja.json").write_text(json.dumps({"session_id": U5}), encoding="utf-8")
        postarz(uzytkownicy)
        konta = [("danaco-diagnostic", str(dom_diagnostic)), ("danaco-nexus-agent", str(dom_agenta)), ("danaco-hub", str(dom_huba)), ("danaco-vm-remote", str(uzytkownicy / "danaco-vm-remote"))]
        self.u = dataclasses.replace(self.u, sesje=uzytkownicy)
        nakladka = self.katalog / "rm-probny"
        nakladka.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        nakladka.chmod(0o755)
        with mock.patch.object(danaco_code_cli_sessions, "_konta_systemu", return_value=konta), \
                mock.patch.object(danaco_code_cli_sessions, "zasady_kosza", return_value=explorer.ZasadyKosza(nakladka)):
            klucze = set(self.po_kluczu())
            proba = danaco_code_cli_sessions.proba_usuniecia(self.kontekst_sesji())
        self.assertEqual(klucze & {"danaco-official/danaco-nexus-agent", "danaco-official/danaco-official", "danaco-code-cli/danaco-hub", "danaco-diagnostic/klucze",
                                   "danaco-diagnostic/sessions", "danaco-diagnostic/node_modules", "danaco-vm-remote/wymiana"}, set())
        self.assertIn("danaco-nexus-agent/2026-10-15-abcdef12", klucze)
        self.assertIn(U5, klucze)
        odrzucone = {w["sciezka"] for w in proba["odrzucone"]}
        self.assertIn(str(dom_agenta), odrzucone)
        self.assertIn(str(dom_diagnostic / "klucze"), odrzucone)
        usuwane = {s for w in proba["do_usuniecia"] for s in w["sciezki"]}
        self.assertIn(str(sesja_w3), usuwane)
        chronione = [str(p) for p in (uzytkownicy, uzytkownicy / "danaco-official", dom_agenta, dom_huba, asystenci_lexa, dom_diagnostic / "klucze", dom_diagnostic / "sessions",
                                      dom_agenta / "sessions", sesja_w3.parent, sesja_asystenta.parent, sesja_asystenta.parent.parent)]
        self.assertEqual({s for s in usuwane if s in chronione or any(c.startswith(s + "/") for c in chronione)}, set())
        for sciezka in chronione:
            with self.subTest(sciezka=sciezka):
                self.assertIsNotNone(danaco_code_cli_sessions.powod_ochrony(sciezka, danaco_code_cli_sessions.domy_kont(konta)))
        for zly in ("danaco-official/danaco-nexus-agent", "danaco-diagnostic/klucze", "danaco-code-cli/danaco-hub", "danaco-diagnostic/sessions"):
            with self.subTest(klucz=zly), self.assertRaises(BladAkcji):
                danaco_code_cli_sessions.klucz_sesji(zly)

    def test_lista_przez_rejestr_odczytow_i_bez_parametrow(self) -> None:
        k = self.kontekst_sesji()
        self.assertEqual(len(oz.odczytaj(k, "sesje-claude", {})["sesje"]), 5)
        with self.assertRaises(BladAkcji) as kontekst:
            oz.odczytaj(k, "sesje-claude", {"sciezka": "/etc"})
        self.assertEqual(kontekst.exception.kod, "zle-zadanie")


class TestOpisuIPrzebiegu(PodstawaSesjiClaude):
    def test_opis_bez_komentarzy_z_maskowaniem(self) -> None:
        opis = danaco_code_cli_sessions.odczytaj_opis(self.kontekst_sesji(), {"sesja": U1})
        self.assertEqual(opis["sciezka"], str(self.katalog_sesji / "README.md"))
        self.assertNotIn("<!--", opis["tekst"])
        self.assertNotIn("komentarz", opis["tekst"])
        self.assertNotIn("uzupełnia agent", opis["tekst"])
        self.assertNotIn(SEKRET, opis["tekst"])
        self.assertIn("## Stan", opis["tekst"])
        bez = danaco_code_cli_sessions.odczytaj_opis(self.kontekst_sesji(), {"sesja": U2})
        self.assertEqual((bez["sciezka"], bez["tekst"]), (None, None))

    def test_przebieg_role_skroty_i_maskowanie(self) -> None:
        wynik = danaco_code_cli_sessions.odczytaj_przebieg(self.kontekst_sesji(), {"sesja": U1})
        role = [w["rola"] for w in wynik["wpisy"]]
        self.assertEqual(role, ["zdarzenie", "pytanie", "odpowiedz", "narzedzie", "wynik", "wynik", "odpowiedz"])
        wpisy = wynik["wpisy"]
        self.assertNotIn(SEKRET, json.dumps(wynik))
        self.assertEqual((wpisy[3]["nazwa"], wpisy[3]["tekst"]), ("Bash", "Odczyt katalogu"))
        self.assertTrue(wpisy[4]["skrocono"])
        self.assertLessEqual(len(wpisy[4]["tekst"]), danaco_code_cli_sessions.MAKS_WYNIK_NARZEDZIA + 1)
        self.assertTrue(wpisy[5]["blad"])
        self.assertTrue(wpisy[6]["podagent"])
        self.assertEqual((wynik["poczatek"], wynik["koniec"], wynik["jest_wczesniej"], wynik["jest_dalej"]), (0, self.t1.stat().st_size, False, False))

    def test_stronicowanie_dalej_i_wstecz(self) -> None:
        k = self.kontekst_sesji()
        with mock.patch.object(danaco_code_cli_sessions, "WPISY_NA_STRONE", 2):
            pierwsza = danaco_code_cli_sessions.odczytaj_przebieg(k, {"sesja": U1})
            self.assertTrue(pierwsza["jest_dalej"])
            druga = danaco_code_cli_sessions.odczytaj_przebieg(k, {"sesja": U1, "od": pierwsza["koniec"]})
            self.assertEqual(druga["poczatek"], pierwsza["koniec"])
            self.assertEqual(druga["wpisy"][0]["rola"], "odpowiedz")
            najnowsze = danaco_code_cli_sessions.odczytaj_przebieg(k, {"sesja": U1, "kierunek": "wstecz"})
            self.assertEqual([w["rola"] for w in najnowsze["wpisy"]], ["wynik", "odpowiedz"])
            self.assertEqual(najnowsze["koniec"], self.t1.stat().st_size)
            wczesniej = danaco_code_cli_sessions.odczytaj_przebieg(k, {"sesja": U1, "kierunek": "wstecz", "od": najnowsze["poczatek"]})
            self.assertEqual(wczesniej["koniec"], najnowsze["poczatek"])
            self.assertEqual([w["rola"] for w in wczesniej["wpisy"]], ["narzedzie", "wynik"])
        for zle in ({"sesja": U1, "od": -1}, {"sesja": U1, "od": True}, {"sesja": U1, "kierunek": "w-bok"}, {"sesja": U1, "transkrypt": 3}, {"sesja": "/etc/passwd"}):
            with self.subTest(parametry=zle), self.assertRaises(BladAkcji):
                danaco_code_cli_sessions.odczytaj_przebieg(k, zle)

    def test_pozycja_w_srodku_wiersza_i_bardzo_dlugi_wpis(self) -> None:
        k = self.kontekst_sesji()
        srodek = danaco_code_cli_sessions.odczytaj_przebieg(k, {"sesja": U1, "od": 5})
        self.assertEqual(srodek["wpisy"][0]["rola"], "zdarzenie")
        self.assertGreater(srodek["poczatek"], 5)
        dlugi = zapisz_jsonl(self.dom_wlasciciela / ".claude" / "projects" / "-srv-projekt" / f"{U5}.jsonl", [rekord("user", "a" * 5000), rekord("assistant", [{"type": "text", "text": "po długim"}])])
        postarz(dlugi)
        with mock.patch.object(danaco_code_cli_sessions, "MAKS_OKNO_B", 1024):
            wynik = danaco_code_cli_sessions.odczytaj_przebieg(k, {"sesja": U5})
            self.assertEqual([w["rola"] for w in wynik["wpisy"]], ["zdarzenie"])
            self.assertIn("Pominięto bardzo duży wpis", wynik["wpisy"][0]["tekst"])
            dalej = danaco_code_cli_sessions.odczytaj_przebieg(k, {"sesja": U5, "od": wynik["koniec"]})
            self.assertEqual(dalej["wpisy"][0]["tekst"], "po długim")
            wstecz = danaco_code_cli_sessions.odczytaj_przebieg(k, {"sesja": U5, "kierunek": "wstecz"})
            self.assertEqual(wstecz["wpisy"][-1]["tekst"], "po długim")

    def test_sekret_na_granicy_skrotu_zasloniety(self) -> None:
        tekst = "x" * (danaco_code_cli_sessions.MAKS_WYNIK_NARZEDZIA - 10) + SEKRET
        wynik, skrocono = danaco_code_cli_sessions._dlugi_tekst(tekst, danaco_code_cli_sessions.MAKS_WYNIK_NARZEDZIA)
        self.assertTrue(skrocono)
        self.assertNotIn(SEKRET[:10], wynik)

    def test_sesja_bez_transkryptu(self) -> None:
        with self.assertRaises(BladAkcji) as kontekst:
            danaco_code_cli_sessions.odczytaj_przebieg(self.kontekst_sesji(), {"sesja": "agent/2026-10-01-deadbeef"})
        self.assertEqual(kontekst.exception.kod, "nie-ma")


class TestRodzajuProcesuSesji(PrzypadekZKatalogiem):
    def test_rodzaje_i_miejsce(self) -> None:
        proc = FalszywyProc(self.katalog)
        u = ustawienia_probne(self.katalog)
        uid_konta = os.getuid()
        asystent = str(u.katalog_danych_asystenta / "konfiguracja")
        profil_staging = "/danaco-nexus/danaco-projects/danaco-nexus-1.0/environments/staging/nexus/data/claude-profil"
        proc.dodaj(10, "claude", argv=["/home/x/.claude/remote/ccd-cli/2.1.293", "--output-format", "stream-json"], uid=uid_konta)
        proc.dodaj(11, "claude", ppid=10, argv=["/home/x/.claude/remote/ccd-cli/2.1.293"], uid=uid_konta)
        proc.dodaj(12, "claude", argv=["/danaco-nexus/danaco-services/code-cli/bin/danaco-official-engine-production", "-p"], uid=uid_konta, srodowisko={"CLAUDE_CONFIG_DIR": asystent})
        proc.dodaj(13, "claude", argv=["/danaco-nexus/danaco-services/code-cli/wersje/2.1.289/claude"], uid=uid_konta, srodowisko={"CLAUDE_CONFIG_DIR": profil_staging})
        proc.dodaj(14, "claude", argv=["/usr/bin/claude"], uid=999999)
        k = self.kontekst(u, proc)
        tabela = processes.odczytaj_tabele(k, z_pamiecia=False)
        po_pid = {p.pid: p for p in tabela}
        self.assertTrue(all(po_pid[pid].claude for pid in (10, 11, 12, 13, 14)))
        with mock.patch.object(session_processes, "konto_z_logowaniem", side_effect=lambda konto: konto != "999999"):
            rodzaje = {pid: session_processes.kategoria_procesu(k, po_pid[pid], po_pid) for pid in (10, 11, 12, 13, 14)}
        self.assertEqual(rodzaje, {
            10: ("wlasciciel-aplikacja", None), 11: ("podagent", None), 12: ("asystent", None),
            13: ("aplikacja", "Nexus 1.0 (staging)"), 14: ("inne", None),
        })
        with mock.patch.object(session_processes, "konto_z_logowaniem", return_value=True):
            self.assertEqual(session_processes.kategoria_procesu(k, po_pid[14], po_pid), ("wlasciciel-terminal", None))

    def test_miejsce_aplikacji_nazywa_etap_z_katalogu_etapow_nexusa(self) -> None:
        katalog = "/danaco-nexus/danaco-projects/danaco-nexus-1.0/environments/{}/nexus/data/claude-profil"
        self.assertEqual(session_processes.miejsce_aplikacji(katalog.format("production")), "Nexus 1.0 (produkcja)")
        self.assertEqual(session_processes.miejsce_aplikacji(katalog.format("staging")), "Nexus 1.0 (staging)")
        self.assertEqual(session_processes.miejsce_aplikacji("/danaco-nexus/danaco-projects/danaco-nexus-1.0/repositories/nexus"), "Nexus 1.0")

    def test_stan_sesji_ma_rodzaj_i_akcje_zakonczenia_takze_w_uzyciu(self) -> None:
        proc = FalszywyProc(self.katalog)
        proc.dodaj(10, "claude", argv=["/home/x/.claude/remote/ccd-cli/2.1.293"], uid=os.getuid())
        k = self.kontekst(ustawienia_probne(self.katalog), proc)
        k.tabela_procesow = processes.odczytaj_tabele(k, z_pamiecia=False)
        session_processes.podlacz(k)
        wpis = session_processes.zbierz(k)["claude"][0]
        self.assertEqual((wpis["kategoria"], wpis["w_uzyciu"], wpis["krytyczny_rodzaj"], wpis["niemozliwe"]), ("wlasciciel-aplikacja", True, "sesja-aktywna", None))
        self.assertEqual(wpis["akcje"], ["zakoncz-proces", session_processes.AKCJA_ZAKONCZENIA])

    def test_sesja_aplikacji_z_sandboxem_to_jeden_wiersz_rodzaju_aplikacja(self) -> None:
        # Aplikacja Claude: interpreter z programem w pierwszym argumencie → bwrap → Code CLI. Sandbox i Code CLI pod nim nie są podagentami.
        proc = FalszywyProc(self.katalog)
        uid_konta = os.getuid()
        claude = "/danaco-server/danaco-services/code-cli/wersje/2.1.296/claude"
        proc.dodaj(10, "python3", argv=["/usr/bin/python3", "/home/x/.claude/remote/ccd-cli/2.1.295-8b2928c330c4", "--output-format", "stream-json"], uid=uid_konta)
        proc.dodaj(11, "bwrap", ppid=10, argv=["/usr/bin/bwrap", "--dev-bind", "/", "/", "--", claude, "--strict-mcp-config"], uid=uid_konta)
        proc.dodaj(12, "claude", ppid=11, argv=[claude, "--strict-mcp-config"], uid=uid_konta)
        k = self.kontekst(ustawienia_probne(self.katalog), proc)
        k.tabela_procesow = processes.odczytaj_tabele(k, z_pamiecia=False)
        session_processes.podlacz(k)
        wpisy = session_processes.zbierz(k)["claude"]
        self.assertEqual([(w["pid"], w["kategoria"]) for w in wpisy], [(10, "wlasciciel-aplikacja")])
        self.assertEqual(session_processes.liczba_sesji(k), 1)


SKRYPT_CLAUDE = "import time\ntime.sleep(120)\n"


class PodstawaAkcjiSesji(PodstawaAkcji):
    def setUp(self) -> None:
        super().setUp()
        self.dom_wlasciciela = self.katalog / "dom-wlasciciela"
        for nazwa, wartosc in (("_konta_systemu", [("danaco-official", str(self.dom_wlasciciela))]), ("_procesy_claude", [])):
            zalozenie = mock.patch.object(danaco_code_cli_sessions, nazwa, return_value=wartosc)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        self.kosz = self.katalog / "kosz-probny"
        self.kosz.mkdir()
        nakladka = self.katalog / "rm-probny"
        nakladka.write_text(f'#!/bin/sh\nmv -- "$3" "{self.kosz}/$(basename "$3").$$"\n', encoding="utf-8")
        nakladka.chmod(0o755)
        zalozenie = mock.patch.object(danaco_code_cli_sessions, "zasady_kosza", return_value=explorer.ZasadyKosza(nakladka))
        zalozenie.start()
        self.addCleanup(zalozenie.stop)
        # Każdy test ma własny identyfikator sesji: procesy próbne testów działających równolegle nie mogą do niej pasować.
        self.sesja = str(uuid.uuid4())
        projekty = self.dom_wlasciciela / ".claude" / "projects" / "-srv-projekt"
        self.transkrypt = zapisz_jsonl(projekty / f"{self.sesja}.jsonl", [rekord("user", "Sesja do usunięcia")])
        zapisz_jsonl(projekty / self.sesja / "subagents" / "a.jsonl", [rekord("user", "podagent")])
        self.katalog_sesji = self.katalog / "sesje" / "danaco-official" / "2026-10-10-11111111"
        self.katalog_sesji.mkdir(parents=True)
        (self.katalog_sesji / "sesja.json").write_text(json.dumps({"session_id": self.sesja}), encoding="utf-8")
        os.link(self.transkrypt, self.katalog_sesji / "transkrypt.jsonl")
        postarz(self.katalog / "sesje", self.dom_wlasciciela)

    def proces_claude(self, *argumenty: str) -> int:
        """Proces „claude” odłączony od testu (powłoka pośrednia kończy się od razu): potomka usługi strona nie pozwala kończyć."""
        program = self.katalog / "bin" / "claude"
        program.parent.mkdir(exist_ok=True)
        program.write_text(SKRYPT_CLAUDE, encoding="utf-8")
        polecenie = " ".join(shlex.quote(a) for a in (sys.executable, str(program), *argumenty))
        pid = int(subprocess.run(["sh", "-c", f"{polecenie} >/dev/null 2>&1 & echo $!"], capture_output=True, text=True, check=True).stdout)
        self.addCleanup(zakoncz_proces, pid)
        for _ in range(100):
            if b"claude" in Path(f"/proc/{pid}/cmdline").read_bytes():
                break
            time.sleep(0.02)
        return pid

    def zniknal(self, pid: int) -> bool:
        for _ in range(250):
            try:
                stan = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").split(") ")[1]
            except (FileNotFoundError, ProcessLookupError):  # proces zniknął między odczytami albo w trakcie odczytu — oczekiwany wynik
                return True
            if stan.startswith("Z"):
                return True
            time.sleep(0.02)
        return False


class TestUsuwaniaSesji(PodstawaAkcjiSesji):
    def test_walidacja_celu(self) -> None:
        self.assertEqual(danaco_code_cli_sessions.waliduj_cel(danaco_code_cli_sessions.USUN, {"sesja": self.sesja}), {"sesja": self.sesja})
        for cel in (None, {}, {"sesja": "/etc"}, {"sesja": U1, "sciezka": "/etc"}, {"sciezka": "/etc"}):
            with self.subTest(cel=cel), self.assertRaises(BladAkcji):
                danaco_code_cli_sessions.waliduj_cel(danaco_code_cli_sessions.USUN, cel)
        for cel in ({"pid": 1, "start": "x"}, {"pid": True, "start": "1"}, {"pid": 0, "start": "1"}, {"pid": 5}, {"pid": 5, "start": "1", "inne": 1}):
            with self.subTest(cel=cel), self.assertRaises(BladAkcji):
                danaco_code_cli_sessions.waliduj_cel(danaco_code_cli_sessions.ZAKONCZ, cel)

    def test_usuniecie_do_kosza_z_potwierdzeniem_i_wpisem_w_dzienniku(self) -> None:
        opis = self.przygotuj(danaco_code_cli_sessions.USUN, {"sesja": self.sesja})
        self.assertIn("do kosza", opis["opis"])
        self.assertEqual(opis["ryzyko"], "niskie")
        etykiety = {s["etykieta"]: s["wartosc"] for s in opis["szczegoly"]}
        self.assertEqual(etykiety["Katalog sesji"], str(self.katalog_sesji))
        self.assertEqual(etykiety["Transkrypt"], str(self.transkrypt))
        self.assertEqual(etykiety["Pliki transkryptu"], str(self.transkrypt)[:-6])
        wynik = self.wykonaj(opis["token"])
        self.assertIn("trafiła do kosza", wynik["komunikat"])
        self.assertFalse(self.katalog_sesji.exists())
        self.assertFalse(self.transkrypt.exists())
        self.assertFalse(Path(str(self.transkrypt)[:-6]).exists())
        self.assertEqual(len(list(self.kosz.iterdir())), 3)
        wpisy = [json.loads(w) for w in next((self.katalog / "logi").glob("akcje-*.jsonl")).read_text(encoding="utf-8").splitlines()]
        self.assertTrue(any(w.get("akcja") == danaco_code_cli_sessions.USUN and w.get("zdarzenie") == "wykonanie" and w.get("wynik") == "ok" for w in wpisy))

    def test_odmowa_dla_dzialajacej_sesji(self) -> None:
        pid = self.proces_claude(f"--resume={self.sesja}")
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj(danaco_code_cli_sessions.USUN, {"sesja": self.sesja})
        self.assertEqual(kontekst.exception.kod, "cel-niedozwolony")
        self.assertIn(f"PID {pid}", kontekst.exception.komunikat)
        self.assertTrue(self.katalog_sesji.exists())

    def test_odmowa_dla_swiezego_zapisu_i_bez_kosza(self) -> None:
        os.utime(self.transkrypt)
        with self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj(danaco_code_cli_sessions.USUN, {"sesja": self.sesja})
        self.assertIn("przed chwilą", kontekst.exception.komunikat)
        postarz(self.transkrypt)
        with mock.patch.object(danaco_code_cli_sessions, "zasady_kosza", return_value=explorer.ZasadyKosza(None)), self.assertRaises(BladAkcji) as kontekst:
            self.przygotuj(danaco_code_cli_sessions.USUN, {"sesja": self.sesja})
        self.assertIn("tylko do kosza", kontekst.exception.komunikat)
        self.assertTrue(self.transkrypt.exists())

    def test_sciezki_tylko_z_katalogow_sesji_i_konfiguracji(self) -> None:
        sesja = danaco_code_cli_sessions.znajdz(self.akcje._kontekst(), self.sesja)
        self.assertTrue(all(danaco_code_cli_sessions._w_korzeniach(s, sesja, self.u) for s in sesja.sciezki))
        for obca in ("/etc/passwd", str(self.dom_wlasciciela / ".claude" / "projects"), str(self.dom_wlasciciela / ".claude" / "settings.json"), str(self.katalog / "sesje" / "danaco-official")):
            with self.subTest(sciezka=obca):
                self.assertFalse(danaco_code_cli_sessions._w_korzeniach(obca, sesja, self.u))

    def test_sesja_przejeta_z_transkryptem_w_dwoch_katalogach_konfiguracji(self) -> None:
        dom_agenta = self.katalog / "dom-agent"
        kopia = zapisz_jsonl(dom_agenta / ".claude" / "projects" / "-srv-projekt" / f"{self.sesja}.jsonl", [rekord("user", "Sesja do usunięcia")])
        postarz(dom_agenta)
        with mock.patch.object(danaco_code_cli_sessions, "_konta_systemu", return_value=[("danaco-official", str(self.dom_wlasciciela)), ("agent", str(dom_agenta))]):
            sesja = danaco_code_cli_sessions.znajdz(self.akcje._kontekst(), self.sesja)
            self.assertEqual(sorted(sesja.transkrypty), sorted([str(self.transkrypt), str(kopia)]))
            self.assertTrue(all(danaco_code_cli_sessions._w_korzeniach(s, sesja, self.u) for s in sesja.sciezki))
            self.wykonaj(self.przygotuj(danaco_code_cli_sessions.USUN, {"sesja": self.sesja})["token"])
        self.assertFalse(self.transkrypt.exists())
        self.assertFalse(kopia.exists())

    def podmien_po_planie(self, katalog: Path, obcy: Path):
        """`_plan_usuniecia`, po którym (jak inne konto z zapisem do katalogu nadrzędnego) zamieniamy `katalog` na dowiązanie do `obcy`."""
        oryginal = danaco_code_cli_sessions._plan_usuniecia
        podmieniono = []

        def plan(*argumenty, **nazwane):
            wynik = oryginal(*argumenty, **nazwane)
            if not podmieniono:
                podmieniono.append(True)
                os.rename(katalog, katalog.with_name(katalog.name + ".stary"))
                os.symlink(obcy, katalog)
            return wynik

        return mock.patch.object(danaco_code_cli_sessions, "_plan_usuniecia", plan)

    def test_transkrypt_za_katalogiem_projektu_podmienionym_po_sprawdzeniu_nie_trafia_do_kosza(self) -> None:
        obcy = self.katalog / "cudzy-projekt"
        zapisz_jsonl(obcy / f"{self.sesja}.jsonl", [rekord("user", "Cudza sesja o tym samym identyfikatorze")])
        postarz(obcy)
        opis = self.przygotuj(danaco_code_cli_sessions.USUN, {"sesja": self.sesja})
        with self.podmien_po_planie(self.transkrypt.parent, obcy):
            self.kod_bledu(self.wykonaj, opis["token"])
        self.assertTrue((obcy / f"{self.sesja}.jsonl").exists())
        self.assertEqual(list(self.kosz.glob(f"{self.sesja}.jsonl*")), [])

    def test_katalog_sesji_za_podmienionym_katalogiem_konta_nie_trafia_do_kosza(self) -> None:
        obcy = self.katalog / "cudze-sesje"
        (obcy / self.katalog_sesji.name).mkdir(parents=True)
        (obcy / self.katalog_sesji.name / "sesja.json").write_text("{}", encoding="utf-8")
        postarz(obcy)
        opis = self.przygotuj(danaco_code_cli_sessions.USUN, {"sesja": self.sesja})
        with self.podmien_po_planie(self.katalog_sesji.parent, obcy):
            self.kod_bledu(self.wykonaj, opis["token"])
        self.assertTrue((obcy / self.katalog_sesji.name / "sesja.json").exists())
        self.assertEqual(list(self.kosz.glob(f"{self.katalog_sesji.name}*")), [])

    def test_sesja_zniknela_miedzy_przygotowaniem_a_wykonaniem(self) -> None:
        opis = self.przygotuj(danaco_code_cli_sessions.USUN, {"sesja": self.sesja})
        for sciezka in (self.transkrypt, self.katalog_sesji / "transkrypt.jsonl", self.katalog_sesji / "sesja.json"):
            sciezka.unlink()
        for katalog in (Path(str(self.transkrypt)[:-6]) / "subagents", Path(str(self.transkrypt)[:-6]), self.katalog_sesji):
            for plik in katalog.iterdir():
                plik.unlink()
            katalog.rmdir()
        self.assertEqual(self.kod_bledu(self.wykonaj, opis["token"]), "cel-zmienil-sie")


class TestKonczeniaSesji(PodstawaAkcjiSesji):
    def test_zakonczenie_sesji_w_uzyciu_ma_wysokie_ryzyko_i_nie_wymaga_wpisywania(self) -> None:
        pid = self.proces_claude(f"--resume={self.sesja}")
        cel = {"pid": pid, "start": porzadek_start(pid)}
        opis = self.przygotuj(danaco_code_cli_sessions.ZAKONCZ, cel)
        self.assertEqual(opis["ryzyko"], "wysokie")
        self.assertIn("w użyciu", opis["skutek"])
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        wynik = self.wykonaj(opis["token"])
        self.assertIn("została zakończona", wynik["komunikat"])
        self.assertTrue(self.zniknal(pid))

    def test_bezczynna_bez_wpisywania_i_odmowa_dla_innych_procesow(self) -> None:
        pid = self.proces_claude()
        cel = {"pid": pid, "start": porzadek_start(pid)}
        with mock.patch.object(session_processes, "czy_aktywna", return_value=False):
            opis = self.przygotuj(danaco_code_cli_sessions.ZAKONCZ, cel)
        self.assertNotIn("potwierdzenie_dodatkowe", opis)
        self.assertEqual(opis["ryzyko"], "srednie")
        self.assertEqual(self.kod_bledu(self.przygotuj, danaco_code_cli_sessions.ZAKONCZ, {"pid": os.getpid(), "start": porzadek_start(os.getpid())}), "cel-niedozwolony")
        self.assertEqual(self.kod_bledu(self.przygotuj, danaco_code_cli_sessions.ZAKONCZ, {"pid": pid, "start": "1"}), "numer-przejety")
        inny = subprocess.Popen(["sleep", "60"])
        self.addCleanup(lambda: (inny.kill(), inny.wait()))
        self.assertEqual(self.kod_bledu(self.przygotuj, danaco_code_cli_sessions.ZAKONCZ, {"pid": inny.pid, "start": porzadek_start(inny.pid)}), "cel-niedozwolony")


def zakoncz_proces(pid: int) -> None:
    with contextlib.suppress(ProcessLookupError):
        os.kill(pid, signal.SIGKILL)


def porzadek_start(pid: int) -> str:
    stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    return stat[stat.rindex(")") + 2:].split()[19]


class TestApiSesji(PodstawaSerwera):
    def setUp(self) -> None:
        super().setUp()
        self.dom_wlasciciela = self.katalog / "dom-wlasciciela"
        for nazwa, wartosc in (("_konta_systemu", [("danaco-official", str(self.dom_wlasciciela))]), ("_procesy_claude", [])):
            zalozenie = mock.patch.object(danaco_code_cli_sessions, nazwa, return_value=wartosc)
            zalozenie.start()
            self.addCleanup(zalozenie.stop)
        self.transkrypt = zapisz_jsonl(self.dom_wlasciciela / ".claude" / "projects" / "-srv" / f"{U1}.jsonl", [rekord("user", "Pytanie przez API"), rekord("assistant", [{"type": "text", "text": "Odpowiedź"}])])
        self.katalog_sesji = self.katalog / "sesje" / "danaco-official" / "2026-10-10-11111111"
        self.katalog_sesji.mkdir(parents=True)
        (self.katalog_sesji / "sesja.json").write_text(json.dumps({"session_id": U1}), encoding="utf-8")
        (self.katalog_sesji / "README.md").write_text(SZABLON_README, encoding="utf-8")
        postarz(self.katalog / "sesje", self.dom_wlasciciela)
        self.usluga.odczyty = oz.OdczytySerwerow(lambda: self.u)
        self.naglowki = {"Origin": "null", "Authorization": "Bearer " + self.zaloguj()}

    def odczyt(self, odczyt: str, parametry: dict[str, Any]) -> tuple[int, Any]:
        status, _, dane = self.json("POST", "/api/zarzadzanie/odczyt", {"serwer": "danaco-nexus", "odczyt": odczyt, "parametry": parametry}, self.naglowki)
        return status, dane

    def test_lista_opis_i_przebieg_przez_api(self) -> None:
        status, dane = self.odczyt("sesje-claude", {})
        self.assertEqual((status, [s["klucz"] for s in dane["sesje"]]), (200, [U1]))
        self.assertEqual(dane["sesje"][0]["tytul"], "Pytanie przez API")
        self.assertNotIn("<!--", json.dumps(dane, ensure_ascii=False))
        status, dane = self.odczyt("sesja-opis", {"sesja": U1})
        self.assertEqual(status, 200)
        self.assertNotIn("szablon", dane["tekst"])
        status, dane = self.odczyt("sesja-przebieg", {"sesja": U1, "kierunek": "wstecz"})
        self.assertEqual((status, [w["rola"] for w in dane["wpisy"]]), (200, ["pytanie", "odpowiedz"]))

    def test_odmowy_odczytu(self) -> None:
        for odczyt, parametry, kod, status_oczekiwany in (
            ("sesja-opis", {"sesja": "../../etc"}, "zle-zadanie", 400), ("sesja-przebieg", {"sesja": U2}, "cel-zmienil-sie", 409),
            ("sesja-przebieg", {"sesja": U1, "od": "x"}, "zle-zadanie", 400), ("sesje-claude", {"konto": "danaco-official"}, "zle-zadanie", 400),
        ):
            with self.subTest(odczyt=odczyt, parametry=parametry):
                status, dane = self.odczyt(odczyt, parametry)
                self.assertEqual((status, dane["kod"]), (status_oczekiwany, kod))

    def test_usuniecie_przez_api_akcji(self) -> None:
        kosz = self.katalog / "kosz-api"
        kosz.mkdir()
        nakladka = self.katalog / "rm-api"
        nakladka.write_text(f'#!/bin/sh\nmv -- "$3" "{kosz}/$(basename "$3").$$"\n', encoding="utf-8")
        nakladka.chmod(0o755)
        with mock.patch.object(danaco_code_cli_sessions, "zasady_kosza", return_value=explorer.ZasadyKosza(nakladka)):
            status, _, opis = self.json("POST", "/api/akcje/przygotuj", {"serwer": "danaco-nexus", "akcja": danaco_code_cli_sessions.USUN, "cel": {"sesja": U1}}, self.naglowki)
            self.assertEqual(status, 200, opis)
            status, _, wynik = self.json("POST", "/api/akcje/wykonaj", {"token": opis["token"]}, self.naglowki)
        self.assertEqual((status, wynik["ok"]), (200, True))
        self.assertFalse(self.katalog_sesji.exists())
        self.assertFalse(self.transkrypt.exists())
        status, _, odmowa = self.json("POST", "/api/akcje/przygotuj", {"serwer": "danaco-nexus", "akcja": danaco_code_cli_sessions.USUN, "cel": {"sesja": "/etc/passwd"}}, self.naglowki)
        self.assertEqual((status, odmowa["kod"]), (400, "zle-zadanie"))
        self.assertTrue(any(f"akcja={danaco_code_cli_sessions.USUN}" in tekst and "wynik=ok" in tekst for _, tekst in self.wpisy))


class TestOdczytuSesjiNaInnymSerwerze(PrzypadekZKatalogiem):
    def test_klucz_i_pozycja_ida_na_standardowe_wejscie(self) -> None:
        wywolania: list[Any] = []

        def uruchom(polecenie: list[str], **nazwane: Any) -> Any:
            wywolania.append((polecenie, nazwane))
            return FalszywyProces(0, json.dumps({"wpisy": []}).encode())

        ustawienia = ustawienia_probne(self.katalog, sasiedzi=[{"serwer": "danaco-server", "adresy": ["http://10.77.0.1:8960"], "ssh": "danaco-official@danaco-server", "ssh_konto": "danaco-official"}])
        odczyty = oz.OdczytySerwerow(lambda: ustawienia, uruchom)
        self.assertEqual(odczyty.odczytaj("danaco-server", "sesja-przebieg", {"sesja": U1, "od": 10}), {"wpisy": []})
        polecenie, nazwane = wywolania[0]
        self.assertNotIn(U1, " ".join(polecenie))
        self.assertEqual(json.loads(nazwane["input"]), {"odczyt": "sesja-przebieg", "parametry": {"sesja": U1, "od": 10}})
