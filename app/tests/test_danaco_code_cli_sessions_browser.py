# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Sesje Claude w prawdziwej przeglądarce: pełna lista z filtrami, katalog w eksploratorze, usunięcie przez kosz z potwierdzeniem,
zakończenie sesji w użyciu, opis i przebieg rozmowy, przejęcie, 400 px i axe-core. Odpowiedzi odczytów i przygotowania usunięcia
pochodzą z prawdziwego kodu usługi uruchomionego na drzewie sesji próbnych."""

import json
import os
import shutil
import socket
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import actions, explorer, danaco_code_cli_sessions
from danaco_diagnostic.context import Kontekst
from danaco_diagnostic.page import wygeneruj

from .base import ustawienia_probne
from .sample_state import stan_zbiorczy, szczegoly_stron
from .test_danaco_code_cli_sessions import postarz, rekord, zapisz_jsonl
from .test_page_browser import KOD_BRAK_PRZEGLADARKI, MODULY_NODE, PRZEGLADARKI, SZABLON, ZMIENNA_WLACZAJACA, _uruchom_scenariusze

SCENARIUSZE_SESJI = Path(__file__).resolve().parent / "browser" / "code-cli-sessions.cjs"
W_UZYCIU = "6d66cf5f-fcac-4c65-9af2-1215149d8b26"
DLUGA = "77777777-1111-4222-8333-777777777777"
NEXUS = "88888888-1111-4222-8333-888888888888"
AGENT = "99999999-1111-4222-8333-999999999999"
LIMIT = "aaaaaaaa-1111-4222-8333-aaaaaaaaaaaa"
SEKRET = "ghp_" + "B" * 36
README_Z_CELEM = "# Sesja\n\n## Cel\nRozbudowa asystenta w Nexusie\n\n## Stan\nW toku: panel asystenta.\n"
README_SZABLON = "# Sesja\n\n## Cel\n<!-- szablon: uzupełnij -->\n(cel sesji - uzupełnia agent)\n\n## Stan\n(co zrobione, co w toku)\n"
PROCESY = {
    "7100": {"w_uzyciu": True, "ostrzezenia": ["Sesja jest w użyciu: w ostatnich minutach trwała w niej praca.", "Rozmowa zostaje zapisana na dysku."]},
    "7101": {"w_uzyciu": False, "ostrzezenia": ["Proces sesji dostanie prośbę o zakończenie.", "Rozmowa zostaje zapisana na dysku."]},
    "7102": {"w_uzyciu": False, "ostrzezenia": ["To podagent innej sesji: sesja główna dostanie błąd zamiast jego wyniku."]},
}


def _sesja_z_katalogiem(katalog_sesji: Path, transkrypt: Path, identyfikator: str, readme: str, **pola: Any) -> None:
    katalog_sesji.mkdir(parents=True)
    (katalog_sesji / "sesja.json").write_text(json.dumps({"session_id": identyfikator, **pola}), encoding="utf-8")
    (katalog_sesji / "README.md").write_text(readme, encoding="utf-8")
    (katalog_sesji / "robocze").mkdir()
    os.link(transkrypt, katalog_sesji / "transkrypt.jsonl")


def _rozmowa() -> list[dict[str, Any]]:
    rekordy = [{"type": "system", "subtype": "informational", "content": "start", "cwd": "/danaco-nexus/danaco-projects/danaco-diagnostic/repozytorium", "entrypoint": "claude-desktop"}]
    for numer in range(1, 7):
        rekordy += [
            rekord("user", f"Pytanie numer {numer} o porządek sesji" + (f" (token {SEKRET})" if numer == 2 else "")),
            rekord("assistant", [{"type": "text", "text": f"Odpowiedź numer {numer}: sprawdzam katalogi."}]),
            rekord("assistant", [{"type": "tool_use", "name": "Bash", "input": {"command": "ls /danaco-nexus", "description": f"Przegląd katalogu {numer}"}}]),
            rekord("user", [{"type": "tool_result", "content": f"wynik polecenia {numer}\n" + "x" * 50, "is_error": numer == 3}]),
        ]
    return rekordy


def _strony_przebiegu(k: Kontekst, klucz: str) -> dict[str, Any]:
    """Wszystkie strony przebiegu osiągalne przyciskami strony („Najnowsze”, „Od początku”, „Wcześniejsze”, „Dalsze”)."""
    strony: dict[str, Any] = {}
    do_odczytu = [("wstecz", None), ("dalej", None)]
    while do_odczytu and len(strony) < 80:
        kierunek, od = do_odczytu.pop()
        nazwa = f"{kierunek}|{'' if od is None else od}"
        if nazwa in strony:
            continue
        strona = danaco_code_cli_sessions.odczytaj_przebieg(k, {"sesja": klucz, "kierunek": kierunek, **({} if od is None else {"od": od})})
        strony[nazwa] = strona
        if strona["jest_wczesniej"]:
            do_odczytu.append(("wstecz", strona["poczatek"]))
        if strona["jest_dalej"]:
            do_odczytu.append(("dalej", strona["koniec"]))
    return strony


def dane_sesji(katalog: Path) -> dict[str, Any]:
    """Odczyty listy, opisu, przebiegu i przygotowania usunięcia z kodu usługi na próbnych katalogach sesji dwóch serwerów."""
    wyniki: dict[str, Any] = {"listy": {}, "opisy": {}, "przebiegi": {}, "przygotowania": {}, "procesy": PROCESY}
    for serwer in ("danaco-nexus", "danaco-server"):
        baza = katalog / serwer
        dom = baza / "dom-admin" if serwer == "danaco-nexus" else baza / "dom-agent"
        u = ustawienia_probne(baza, serwer=serwer, konfiguracje_claude=[str(baza / "projekty" / "*" / "environments" / "*" / "*" / "data" / "claude-profil")])
        konto = "admin" if serwer == "danaco-nexus" else "agent"
        projekty = dom / ".claude" / "projects"
        if serwer == "danaco-nexus":
            uzywana = zapisz_jsonl(projekty / "-nexus-ai" / f"{W_UZYCIU}.jsonl", [rekord("user", "Rozbuduj asystenta", cwd="/danaco-nexus/danaco-projects/nexus-ai", entrypoint="claude-desktop"),
                                                                                    {"type": "custom-title", "customTitle": "Rozbudowa asystenta"}])
            _sesja_z_katalogiem(baza / "sesje" / "admin" / "2026-10-07-6d66cf5f", uzywana, W_UZYCIU, README_Z_CELEM, cwd="/danaco-nexus/danaco-projects/nexus-ai")
            dluga = zapisz_jsonl(projekty / "-diagnostic" / f"{DLUGA}.jsonl", _rozmowa())
            _sesja_z_katalogiem(baza / "sesje" / "admin" / "2026-10-09-77777777", dluga, DLUGA, README_SZABLON, cwd="/danaco-nexus/danaco-projects/danaco-diagnostic/repozytorium")
            zapisz_jsonl(baza / "projekty" / "danaco-nexus-1.0" / "environments" / "production" / "nexus" / "data" / "claude-profil" / "projects" / "-nexus" / f"{NEXUS}.jsonl",
                         [rekord("user", "Pytanie klienta Nexusa o fakturę", entrypoint="sdk-cli")])
        else:
            zapisz_jsonl(projekty / "-srv" / f"{AGENT}.jsonl", [rekord("user", "Porządek w katalogach agenta", cwd="/danaco-server/danaco-projects/mapa", entrypoint="cli")])
            # Sesja przerwana limitem konta modelu (ostatnia odpowiedź to błąd 429): stan „Przerwana limitem” z „Przejmij” na liście.
            limit = zapisz_jsonl(projekty / "-limit" / f"{LIMIT}.jsonl", [rekord("user", "Praca przerwana na limicie konta", cwd="/danaco-server/danaco-projects/mapa", entrypoint="cli"),
                                                                       {"type": "assistant", "isApiErrorMessage": True, "apiErrorStatus": 429, "message": {"content": [{"type": "text", "text": "Usage limit reached"}]},
                                                                        "timestamp": "2026-10-12T10:00:00Z"}])
            _sesja_z_katalogiem(baza / "sesje" / "admin" / "2026-10-12-aaaaaaaa", limit, LIMIT, README_SZABLON, cwd="/danaco-server/danaco-projects/mapa")
        postarz(baza)
        with mock.patch.object(danaco_code_cli_sessions, "_konta_systemu", return_value=[(konto, str(dom))]), mock.patch.object(danaco_code_cli_sessions, "_procesy_claude", return_value=[]), \
                mock.patch.object(danaco_code_cli_sessions, "zasady_kosza", return_value=explorer.ZasadyKosza(Path(sys.executable))), \
                mock.patch.object(danaco_code_cli_sessions, "powod_aktywnosci", return_value=None), mock.patch.object(danaco_code_cli_sessions, "WPISY_NA_STRONE", 6):
            k = Kontekst(u)
            lista = danaco_code_cli_sessions.odczytaj_liste(k, None)
            wyniki["listy"][serwer] = lista
            for sesja in lista["sesje"]:
                klucz = sesja["klucz"]
                wyniki["opisy"][klucz] = danaco_code_cli_sessions.odczytaj_opis(k, {"sesja": klucz})
                wyniki["przebiegi"][klucz] = _strony_przebiegu(k, klucz)
                if klucz != W_UZYCIU:
                    wyniki["przygotowania"][klucz] = actions._opis_przygotowania(*danaco_code_cli_sessions.przygotuj(k, u, danaco_code_cli_sessions.USUN, {"sesja": klucz}))
    return wyniki


class TestSesjiClaudeWPrzegladarce(unittest.TestCase):
    def test_scenariusze_sesji_w_chromium(self) -> None:
        if os.environ.get(ZMIENNA_WLACZAJACA) != "1":
            self.skipTest(f"Test przeglądarkowy jest wolny; uruchom z {ZMIENNA_WLACZAJACA}=1.")
        wezel = shutil.which("node")
        moduly = os.environ.get("NODE_PATH") or MODULY_NODE
        if wezel is None or not (Path(moduly) / "playwright").is_dir():
            self.skipTest("Brak programu node albo modułu playwright.")
        srodowisko = dict(os.environ, NODE_PATH=moduly)
        srodowisko.setdefault("PLAYWRIGHT_BROWSERS_PATH", PRZEGLADARKI)
        if "AXE_CORE" not in srodowisko:
            for kandydat in (Path(moduly) / "axe-core" / "axe.min.js", Path(moduly) / "@axe-core" / "cli" / "node_modules" / "axe-core" / "axe.min.js"):
                if kandydat.is_file():
                    srodowisko["AXE_CORE"] = str(kandydat)
                    break
        with socket.create_server(("127.0.0.1", 0)) as gniazdo, tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or None) as tmp:
            port = gniazdo.getsockname()[1]
            katalog = Path(tmp)
            stan = stan_zbiorczy([f"http://127.0.0.1:{port}"])
            (katalog / "stan.json").write_text(json.dumps(stan, ensure_ascii=False), encoding="utf-8")
            (katalog / "szczegoly-stron.json").write_text(json.dumps(szczegoly_stron(datetime.now(timezone.utc)), ensure_ascii=False), encoding="utf-8")
            (katalog / "zywa.html").write_text(wygeneruj(stan, SZABLON), encoding="utf-8")
            poczatek = time.monotonic()
            (katalog / "sesje-claude.json").write_text(json.dumps(dane_sesji(katalog / "drzewa"), ensure_ascii=False), encoding="utf-8")
            self.assertLess(time.monotonic() - poczatek, 30)
            kod, wyjscie = _uruchom_scenariusze([wezel, str(SCENARIUSZE_SESJI), str(katalog), str(port)], srodowisko, katalog, gniazdo)
        if kod == KOD_BRAK_PRZEGLADARKI:
            self.skipTest("Brak przeglądarki Chromium dla Playwright (sprawdź PLAYWRIGHT_BROWSERS_PATH).")
        if os.environ.get("DANACO_POKAZ_WYJSCIE") == "1":
            print(wyjscie)
        self.assertEqual(kod, 0, wyjscie)


if __name__ == "__main__":
    unittest.main()
