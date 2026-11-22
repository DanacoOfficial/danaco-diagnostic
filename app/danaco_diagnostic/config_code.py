# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Okresowe przeszukiwanie kodu projektów: wywołania Claude przez CLI, Agent SDK i bezpośrednie API oraz treść zaszyta w kodzie.

Przeszukanie chodzi po katalogach z ustawienia `danaco_config.katalogi_kodu` (pierwszy poziom pod nimi to projekt), czyta pliki
tekstowe znanych rozszerzeń, nie wchodzi w dowiązania i w katalogi zależności, kopii, gałęzi roboczych i dokumentacji, a wynik
zapisuje atomowo w `data/danaco-config/code.json`. Znaleziska są zliczane na projekt i dla każdego przechowują najwyżej kilka
przykładów (zamaskowana linia), więc wynik jest mały mimo wielu kopii kodu. Wywołanie CLI w pliku, który odwołuje się do
`danaco-code-cli`, jest zgodne z zasadą; niezgodne są wywołania bez niego oraz instrukcja i model zapisane w kodzie.
"""

import fnmatch
import json
import os
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .config_registry import czytaj_json
from .log import dziennik
from .context import iso, unix_z_iso
from .cleanup import maskuj_tekst
from .files import zapisz_atomowo
from .settings import Ustawienia

PLIK_WYNIKU = "code.json"
ROZSZERZENIA = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".sh", ".bash", ".java", ".rb", ".php", ".cs", ".service", ".timer"}
POMIJANE_KATALOGI = {
    ".git", "node_modules", "__pycache__", "venv", ".venv", "site-packages", "dist", "build", ".next", "target", "vendor", "coverage",
    "testy", "tests", "test", "__tests__", "fixtures", "dokumentacja", "docs", "materialy", "materials", "klony", "galezie", "wersje",
    "releases", "backup", "kopie", "worktrees",
}
# Testy leżące obok kodu, rozpoznawane po nazwie pliku (`*.test.ts`, `*.spec.js`, `test_*.py`, `*_test.go`): katalogi testów są pomijane
# wyżej, ale 14.10.2026 dziesięć z jedenastu „wywołań API” danaco-aio pochodziło z `ai.test.ts` i `audit.service.test.ts`.
WZOR_PLIKU_TESTU = re.compile(r"^(?:test_.+\.py|.+_test\.(?:py|go)|.+\.(?:test|spec)\.(?:[cm]?js|jsx|ts|tsx))$")
# Dane środowisk projektu (`environments/<środowisko>/data/…`) to treści aplikacji i użytkowników, nie kod projektu (np. skille
# zsynchronizowane z kont w profilach Console, prototypy portalu z opisem flag w HTML).
KATALOG_SRODOWISK = "environments"
KATALOG_DANYCH_SRODOWISKA = "data"
# Moduły samego programu diagnostycznego, które definiują wzorce detektora i listy flag Code CLI (nazwy flag, bez treści instrukcji
# i bez wywołań): bez pominięcia detektor zgłaszał własny kod jako wywołania SDK i API oraz treść zaszytą w kodzie.
PLIKI_DETEKTORA = (
    "/app/danaco_diagnostic/config_code.py", "/app/danaco_diagnostic/config_recognition.py", "/app/danaco_diagnostic/assistant_profile.py",
)
MAKS_ROZMIAR_PLIKU_B = 1 << 20
MAKS_PLIKOW = 400_000
LIMIT_CZASU_S = 900.0
MAKS_PRZYKLADOW = 8
MAKS_DLUGOSC_PRZYKLADU = 160
CO_ILE_PLIKOW_PRZERWA = 200
PRZERWA_S = 0.02
WZOR_KOMENTARZA = re.compile(r"^\s*(?:#|//|\*|/\*)")
# Wzorzec polecenia `claude -p …` pisanego wprost dotyczy skryptów powłoki; w kodzie programów tak wyglądają głównie opisy w komentarzach i napisach.
ROZSZERZENIA_POWLOKI = {".sh", ".bash", ".service", ".timer"}
WZORCE = (
    ("cli", re.compile(r"""(?:^|[\s;&|(`"'=/])(?:exec\s+)?claude(?:-code)?\s+(?:-p\b|--print\b|--[a-z][a-z-]*)"""), ROZSZERZENIA_POWLOKI),
    ("cli", re.compile(
        r"""\b(?:spawn|spawnSync|exec|execSync|execFile|execFileSync|Popen|run|call|check_output|check_call|create_subprocess_exec|Command)\s*\(\s*"""
        r"""\[?\s*[rf]?["'`][^"'`\n]*\bclaude(?:-code|-[a-z]+)?["'`]"""), None),
    ("cli", re.compile(r"\b(?:NEXUS_CLAUDE_BIN|CLAUDE_BIN|CLAUDE_CLI_PATH|CLAUDE_CODE_PATH)\b"), None),
    ("sdk", re.compile(r"(?:claude[_-]agent[_-]sdk|@anthropic-ai/claude-code|claude[_-]code[_-]sdk)"), None),
    ("api", re.compile(r"(?:api\.anthropic\.com|^\s*from\s+anthropic\s+import|^\s*import\s+anthropic\b|@anthropic-ai/sdk|\bnew\s+Anthropic\(|\banthropic\.Anthropic\(|ANTHROPIC_API_KEY)"), None),
    # Sama nazwa flagi to nie treść: liczy się flaga z dosłowną wartością (co najmniej 20 znaków) w tym samym wierszu. Listy nazw flag,
    # przekazanie zmiennej z treścią składaną z konfiguracji (Console: warstwy nakładki) i opis flagi w HTML nie są treścią w kodzie.
    ("prompt", re.compile(r"""--(?:append-)?system-prompt(?![-\w])["'`]?(?:\s*,\s*|\s*=\s*|\s+)[rbf]{0,2}["'`](?!-)[^"'`\n]{20,}"""), None),
    # Stała z treścią instrukcji (także `SYSTEM = (` z napisem w następnych wierszach, jak w asystencie LEX).
    ("prompt", re.compile(r"""\b(?:system_prompt|systemPrompt|SYSTEM_PROMPT|SYSTEM_INSTRUCTION|SYSTEM)\s*[:=]\s*(?:[rbf]{0,2}\"\"\"|[rbf]{0,2}["'`]|\(\s*$)"""), None),
    ("model", re.compile(r"""(?:--model["'\s,=]+|\bmodel["']?\s*[:=]\s*["'`])claude-[a-z0-9.-]+"""), None),
)
PRZEDFILTR = ("claude", "anthropic", "system_prompt", "systemprompt")
ODWOLANIE_DO_CODE_CLI = "danaco-code-cli"
KATEGORIE_TRESCI = ("prompt", "model")


def _bez_komentarza(linia: str) -> bool:
    return WZOR_KOMENTARZA.match(linia) is None


def przejrzyj_plik(sciezka: Path) -> list[tuple[int, str, str]]:
    """Znaleziska w pliku: (numer wiersza, kategoria, linia). Plik binarny, za duży albo bez znaków tekstu daje pustą listę."""
    try:
        with open(sciezka, "rb") as plik:
            surowe = plik.read(MAKS_ROZMIAR_PLIKU_B + 1)
    except OSError:
        return []
    if len(surowe) > MAKS_ROZMIAR_PLIKU_B or b"\0" in surowe[:4096]:
        return []
    tekst = surowe.decode("utf-8", errors="replace")
    male = tekst.lower()
    # Plik z samą instrukcją (bez słowa „claude”) też liczy się, jeśli nazywa ją „system prompt”: instrukcję zaszytą w kodzie wskazuje jej nazwa, nie dostawca.
    if not any(slowo in male for slowo in PRZEDFILTR):
        return []
    przez_code_cli = ODWOLANIE_DO_CODE_CLI in tekst
    rozszerzenie = sciezka.suffix
    wynik = []
    for numer, linia in enumerate(tekst.splitlines(), 1):
        if not _bez_komentarza(linia):
            continue
        for kategoria, wzor, rozszerzenia in WZORCE:
            if (rozszerzenia is None or rozszerzenie in rozszerzenia) and wzor.search(linia):
                if kategoria == "cli" and przez_code_cli:
                    continue
                wynik.append((numer, kategoria, linia.strip()))
                break
    return wynik


def katalog_pominiety(sciezka: Path) -> bool:
    """Katalog, w który przeszukanie nie wchodzi: zależności, kopie, testy, dokumentacja oraz dane środowisk projektu."""
    if sciezka.name in POMIJANE_KATALOGI:
        return True
    return sciezka.name == KATALOG_DANYCH_SRODOWISKA and len(sciezka.parts) >= 3 and sciezka.parts[-3] == KATALOG_SRODOWISK


def plik_pominiety(sciezka: Path) -> bool:
    """Plik pomijany mimo znanego rozszerzenia: test obok kodu albo moduł detektora programu diagnostycznego."""
    return WZOR_PLIKU_TESTU.match(sciezka.name) is not None or str(sciezka).endswith(PLIKI_DETEKTORA)


def projekt_z_sciezki(korzen: Path, sciezka: Path) -> str:
    return sciezka.relative_to(korzen).parts[0]


def _wyjatek(sciezka: str, wyjatki: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next((w for w in wyjatki if any(fnmatch.fnmatchcase(sciezka, wzorzec) for wzorzec in w.get("sciezki", []))), None)


class SkanerKodu:
    def __init__(self, ustawienia: Callable[[], Ustawienia], wyjatki: Callable[[], list[dict[str, Any]]], zegar: Callable[[], float] = time.time) -> None:
        self._ustawienia = ustawienia
        self._wyjatki = wyjatki
        self._zegar = zegar
        self._zatrzymaj = threading.Event()
        self._watek: threading.Thread | None = None

    def plik_wyniku(self) -> Path:
        return self._ustawienia().katalog_danych_config / PLIK_WYNIKU

    def skanuj(self) -> dict[str, Any]:
        """Jedno przeszukanie wszystkich katalogów kodu; wynik zapisany w pliku i zwrócony."""
        konfiguracja = self._ustawienia().danaco_config
        poczatek = time.monotonic()
        wyjatki = self._wyjatki()
        projekty: dict[str, dict[str, Any]] = {}
        przejrzane = 0
        ograniczony = False
        for korzen in konfiguracja.katalogi_kodu:
            if not korzen.is_dir():
                continue
            stos = [korzen]
            while stos and not self._zatrzymaj.is_set():
                katalog = stos.pop()
                try:
                    wpisy = list(os.scandir(katalog))
                except OSError:
                    continue
                for wpis in wpisy:
                    try:
                        if wpis.is_symlink():
                            continue
                        if wpis.is_dir():
                            if not katalog_pominiety(Path(wpis.path)):
                                stos.append(Path(wpis.path))
                            continue
                        if not wpis.is_file() or Path(wpis.name).suffix not in ROZSZERZENIA or plik_pominiety(Path(wpis.path)):
                            continue
                    except OSError:
                        continue
                    przejrzane += 1
                    if przejrzane % CO_ILE_PLIKOW_PRZERWA == 0:
                        time.sleep(PRZERWA_S)
                    if przejrzane > MAKS_PLIKOW or time.monotonic() - poczatek > LIMIT_CZASU_S:
                        ograniczony = True
                        stos.clear()
                        break
                    sciezka = Path(wpis.path)
                    znaleziska = przejrzyj_plik(sciezka)
                    if not znaleziska:
                        continue
                    nazwa = projekt_z_sciezki(korzen, sciezka)
                    wpis_projektu = projekty.setdefault(nazwa, {
                        "projekt": nazwa, "katalog": str(korzen / nazwa), "cli": 0, "sdk": 0, "api": 0, "prompt": 0, "model": 0,
                        "pliki": 0, "przyklady": [], "wyjatek": None,
                    })
                    wpis_projektu["pliki"] += 1
                    wyjatek = _wyjatek(str(sciezka), wyjatki)
                    if wyjatek is not None:
                        wpis_projektu["wyjatek"] = {k: wyjatek[k] for k in ("nazwa", "rodzaj", "powod", "zatwierdzono")}
                    for numer, kategoria, linia in znaleziska:
                        wpis_projektu[kategoria] += 1
                        if len(wpis_projektu["przyklady"]) < MAKS_PRZYKLADOW and (kategoria in KATEGORIE_TRESCI or len(wpis_projektu["przyklady"]) < MAKS_PRZYKLADOW // 2):
                            wpis_projektu["przyklady"].append({
                                "plik": str(sciezka.relative_to(korzen)), "wiersz": numer, "kategoria": kategoria,
                                "tekst": maskuj_tekst(linia)[:MAKS_DLUGOSC_PRZYKLADU],
                            })
        wynik = {
            "format": 1, "zakonczono": iso(self._zegar()), "czas_s": round(time.monotonic() - poczatek, 1), "katalogi": [str(k) for k in konfiguracja.katalogi_kodu],
            "przejrzane_pliki": przejrzane, "ograniczony": ograniczony, "projekty": sorted(projekty.values(), key=lambda p: p["projekt"]),
        }
        zapisz_atomowo(self.plik_wyniku(), json.dumps(wynik, ensure_ascii=False, indent=1), 0o600)
        return wynik

    def odczytaj(self) -> dict[str, Any] | None:
        dane = czytaj_json(self.plik_wyniku())
        return dane if isinstance(dane, dict) and dane.get("format") == 1 else None

    def _petla(self) -> None:
        while not self._zatrzymaj.is_set():
            ostatni = self.odczytaj()
            od_ostatniego = self._zegar() - ((unix_z_iso(ostatni.get("zakonczono")) or 0.0) if ostatni else 0)
            czekaj = max(60.0, self._ustawienia().danaco_config.co_ile_skanu_kodu_s - od_ostatniego) if ostatni else 120.0
            if self._zatrzymaj.wait(czekaj):
                return
            try:
                self.skanuj()
            except Exception as blad:  # noqa: BLE001 — błąd przeszukania nie może zatrzymać usługi
                dziennik.blad_zrodla("config-kod", blad)

    def uruchom(self) -> None:
        if self._watek is None:
            self._watek = threading.Thread(target=self._petla, name="config-kod", daemon=True)
            self._watek.start()

    def zatrzymaj(self) -> None:
        self._zatrzymaj.set()
        if self._watek is not None:
            self._watek.join(5.0)


def naruszenia_kodu(wynik: dict[str, Any] | None, projekty_rejestru: set[str]) -> dict[str, Any]:
    """Z wyniku przeszukania: projekty z treścią zaszytą w kodzie i z wywołaniami Claude bez `danaco-code-cli` (bez objętych wyjątkiem)."""
    if wynik is None:
        return {"dostepne": False, "tresc": [], "wywolania": []}
    tresc, wywolania = [], []
    for projekt in wynik.get("projekty", []):
        if projekt.get("wyjatek"):
            continue
        liczba_tresci = projekt["prompt"] + projekt["model"]
        liczba_wywolan = projekt["cli"] + projekt["sdk"] + projekt["api"]
        zarejestrowany = any(projekt["projekt"] in (p, f"danaco-{p}") or projekt["projekt"].startswith(f"danaco-{p}-") for p in projekty_rejestru)
        if liczba_tresci:
            tresc.append({"projekt": projekt["projekt"], "liczba": liczba_tresci, "prompt": projekt["prompt"], "model": projekt["model"], "przyklady": projekt["przyklady"][:3]})
        if liczba_wywolan:
            wywolania.append({"projekt": projekt["projekt"], "liczba": liczba_wywolan, "cli": projekt["cli"], "sdk": projekt["sdk"], "api": projekt["api"],
                              "w_rejestrze": zarejestrowany, "przyklady": projekt["przyklady"][:3]})
    return {"dostepne": True, "zakonczono": wynik.get("zakonczono"), "ograniczony": wynik.get("ograniczony", False), "tresc": tresc, "wywolania": wywolania}
