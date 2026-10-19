"""Sesje Claude w prawdziwej przeglądarce: pełna lista z filtrami, katalog w eksploratorze, usunięcie przez kosz z potwierdzeniem,
zakończenie sesji w użyciu, opis i przebieg rozmowy, przejęcie, 400 px i axe-core. Odpowiedzi odczytów i przygotowania usunięcia
pochodzą z prawdziwego kodu usługi uruchomionego na drzewie sesji próbnych."""

import json
import os
import sys
import time
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import akcje, eksplorator, danaco_code_cli_sessions
from danaco_diagnostic.kontekst import Kontekst

from .pomoce import przegladarka
from .pomoce.podstawa import ustawienia_probne
from .test_danaco_code_cli_sessions import postarz, rekord, zapisz_jsonl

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
        dom = baza / "dom-danaco-diagnostic-agent" if serwer == "danaco-nexus" else baza / "dom-agent"
        u = ustawienia_probne(baza, serwer=serwer, konfiguracje_claude=[str(baza / "projekty" / "*" / "environments" / "*" / "*" / "data" / "claude-profil")])
        konto = "danaco-diagnostic-agent" if serwer == "danaco-nexus" else "agent"
        projekty = dom / ".claude" / "projects"
        if serwer == "danaco-nexus":
            uzywana = zapisz_jsonl(projekty / "-nexus-ai" / f"{W_UZYCIU}.jsonl", [rekord("user", "Rozbuduj asystenta", cwd="/danaco-nexus/danaco-projects/nexus-ai", entrypoint="claude-desktop"),
                                                                                    {"type": "custom-title", "customTitle": "Rozbudowa asystenta"}])
            _sesja_z_katalogiem(baza / "sesje" / "danaco-diagnostic-agent" / "2026-10-07-6d66cf5f", uzywana, W_UZYCIU, README_Z_CELEM, cwd="/danaco-nexus/danaco-projects/nexus-ai")
            dluga = zapisz_jsonl(projekty / "-diagnostic" / f"{DLUGA}.jsonl", _rozmowa())
            _sesja_z_katalogiem(baza / "sesje" / "danaco-diagnostic-agent" / "2026-10-09-77777777", dluga, DLUGA, README_SZABLON, cwd="/danaco-nexus/danaco-projects/danaco-diagnostic/repozytorium")
            zapisz_jsonl(baza / "projekty" / "danaco-nexus-1.0" / "environments" / "production" / "nexus" / "data" / "claude-profil" / "projects" / "-nexus" / f"{NEXUS}.jsonl",
                         [rekord("user", "Pytanie klienta Nexusa o fakturę", entrypoint="sdk-cli")])
        else:
            zapisz_jsonl(projekty / "-srv" / f"{AGENT}.jsonl", [rekord("user", "Porządek w katalogach agenta", cwd="/danaco-server/danaco-projects/mapa", entrypoint="cli")])
            # Sesja przerwana limitem konta modelu (ostatnia odpowiedź to błąd 429): stan „Przerwana limitem” z „Przejmij” na liście.
            limit = zapisz_jsonl(projekty / "-limit" / f"{LIMIT}.jsonl", [rekord("user", "Praca przerwana na limicie konta", cwd="/danaco-server/danaco-projects/mapa", entrypoint="cli"),
                                                                       {"type": "assistant", "isApiErrorMessage": True, "apiErrorStatus": 429, "message": {"content": [{"type": "text", "text": "Usage limit reached"}]},
                                                                        "timestamp": "2026-10-12T10:00:00Z"}])
            _sesja_z_katalogiem(baza / "sesje" / "danaco-diagnostic-agent" / "2026-10-12-aaaaaaaa", limit, LIMIT, README_SZABLON, cwd="/danaco-server/danaco-projects/mapa")
        postarz(baza)
        with mock.patch.object(danaco_code_cli_sessions, "_konta_systemu", return_value=[(konto, str(dom))]), mock.patch.object(danaco_code_cli_sessions, "_procesy_claude", return_value=[]), \
                mock.patch.object(danaco_code_cli_sessions, "zasady_kosza", return_value=eksplorator.ZasadyKosza(Path(sys.executable))), \
                mock.patch.object(danaco_code_cli_sessions, "powod_aktywnosci", return_value=None), mock.patch.object(danaco_code_cli_sessions.przebieg, "WPISY_NA_STRONE", 6):
            k = Kontekst(u)
            lista = danaco_code_cli_sessions.odczytaj_liste(k, None)
            wyniki["listy"][serwer] = lista
            for sesja in lista["sesje"]:
                klucz = sesja["klucz"]
                wyniki["opisy"][klucz] = danaco_code_cli_sessions.odczytaj_opis(k, {"sesja": klucz})
                wyniki["przebiegi"][klucz] = _strony_przebiegu(k, klucz)
                if klucz != W_UZYCIU:
                    wyniki["przygotowania"][klucz] = akcje._opis_przygotowania(*danaco_code_cli_sessions.przygotuj(k, u, danaco_code_cli_sessions.USUN, {"sesja": klucz}))
    return wyniki


class TestSesjiClaudeWPrzegladarce(przegladarka.PrzypadekPrzegladarkowy):
    scenariusz = "sesje-claude.cjs"

    def przygotuj_katalog(self, katalog: Path, port: int) -> dict[str, Any]:
        """Obok stanu: odczyty `sesje-claude.json` z prawdziwego kodu usługi na próbnych drzewach sesji (budowa nie może trwać dłużej niż 30 s)."""
        stan = super().przygotuj_katalog(katalog, port)
        poczatek = time.monotonic()
        przegladarka.zapisz_json(katalog / "sesje-claude.json", dane_sesji(katalog / "drzewa"))
        self.assertLess(time.monotonic() - poczatek, 30)
        return stan
