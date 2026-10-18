"""Dane próbne edytorów zasobów karty „Instrukcje i polityka” zakładki Danaco Config (instrukcje i bloki, narzędzia Danaco i programy, polityka serwera, podagenci,
zmienne Danaco, szablony nowych miejsc, publikacja, historia zasobów, reguły hooków i hooki zainstalowane) w kształcie odpowiedzi usługi, liczone prawdziwym
kodem zaplecza na repozytorium próbnego serwera zapisu.

Serwer próbny API przeglądarkowych scenariuszy (`stub-config.cjs`) podaje te odpowiedzi pod trasami `/api/danaco-config/*`. Nowe scenariusze podkart
korzystają z nich w fali 3; do tego czasu zasila je tylko kontrola kształtu danych (`test_dane_config.py`)."""

import copy
import json
from pathlib import Path
from typing import Any
from unittest import mock

from danaco_diagnostic import config_hooki_zainstalowane, config_hooks
from danaco_diagnostic.domeny.konfiguracja_code_cli.miejsca import nowe_miejsce
from danaco_diagnostic.domeny.konfiguracja_code_cli.zasoby import instrukcje, mcp as edytor_mcp, podagenci, polityka, potok, zakres, zmienne_danaco
from danaco_diagnostic.uwierzytelnianie import BladAkcji

from testy.pomoce.konfiguracja_code_cli import git
from testy.test_config_code_cli_zapis import PLIKI_NOWEGO_MIEJSCA
from testy.test_config_zasoby import PODAGENCI
from testy.test_config_zmienne_danaco import REJESTR, ZASADY

MIEJSCE = "diagnostic/tlumacz"
SERWERY = ("danaco-server", "danaco-nexus")
BLOK_WSPOLNY = "zasady-wspolne.md"
POLECENIE_STRAZY = "/usr/local/sbin/danaco-straze-hook"
POLITYKA = {
    "env": {"DANACO_JEZYK": "pl"}, "language": "polski", "claudeMdExcludes": ["**/archiwum/CLAUDE.md"],
    "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": f"{POLECENIE_STRAZY} narzedzie", "timeout": 15}]}]},
}
PROGRAMY = {"kod": "Programowanie i budowa aplikacji. Narzędzia do kodu.", "diagnostyka": "Diagnoza stanu serwerów. Narzędzia do odczytu stanu."}
ZAPIS_PODAGENTOW = {"rodzaj": "podagenci", "model_domyslny": {"ogolny": "claude-opus-5-5", "weryfikator": "claude-opus-5-5"}, "autor": "wlasciciel"}
PODGLAD_PODAGENTOW = {"rodzaj": "podagenci", "limit_jednoczesnych": 4, "autor": "wlasciciel"}


def _miejsce_zasobow() -> dict[str, dict[str, Any]]:
    """Miejsce w nowym układzie z instrukcją, blokiem wspólnym i narzędziami Danaco do pokazania w edytorach."""
    pliki = copy.deepcopy(PLIKI_NOWEGO_MIEJSCA)
    projekt, nazwa = MIEJSCE.split("/")
    pliki["profile.json"]["nazwa"] = "Tłumacz dokumentów"
    pliki["narzedzia.json"] = {"wbudowane": ["Read"], "mcp": ["mcp__danaco-lex__szukaj"], "mcp_tylko_z_miejsca": True, "mcp_aplikacji": ["klient-kancelarii"],
                               "programy": {"wszystkie": False, "dziedziny": ["kod"], "programy": []}}
    pliki["instrukcja.json"] = {"sposob": "zastap", "przez": "flaga", "podstawa": f"{zakres.KATALOG_PROMPT}/{projekt}/{nazwa}/instrukcja.md",
                                "bloki": [f"{instrukcje.KATALOG_BLOKOW}/{BLOK_WSPOLNY}"], "dopisek_wlasciciela": "Odpowiadaj po polsku.", "dla_podagentow": True}
    return pliki


def _json(dane: Any) -> str:
    return json.dumps(dane, ensure_ascii=False, indent=2) + "\n"


def _zapisz(korzen: Path, sciezka: str, tresc: str) -> None:
    plik = korzen / sciezka
    plik.parent.mkdir(parents=True, exist_ok=True)
    plik.write_text(tresc, encoding="utf-8")


def przygotuj_pliki(korzen: Path, katalog_programow: Path) -> None:
    """Pliki zasobów w repozytorium serwera zapisu (jedno zatwierdzenie) i katalog programów poza repozytorium."""
    projekt, nazwa = MIEJSCE.split("/")
    for plik, dane in _miejsce_zasobow().items():
        _zapisz(korzen, f"danaco-code-cli-config/danaco-{projekt}-config/{nazwa}/{plik}", _json(dane))
    _zapisz(korzen, instrukcje.PODSTAWA_WSPOLNA, "# Podstawa sesji\n\nPracuj po polsku i rzeczowo.\n")
    _zapisz(korzen, f"{instrukcje.KATALOG_BLOKOW}/{BLOK_WSPOLNY}", "# Zasady wspólne\n\nNie ujawniaj sekretów ani danych klientów.\n")
    _zapisz(korzen, f"{zakres.KATALOG_PROMPT}/{projekt}/{nazwa}/instrukcja.md", "# Tłumacz dokumentów\n\nTłumaczysz dokumenty kancelarii.\n")
    _zapisz(korzen, "danaco-mcp-programs-config/servers.tsv", "danaco-lex\t/usr/local/bin/danaco-lex-mcp\ndanaco-programs\t/usr/local/bin/danaco-programs-mcp\n")
    _zapisz(korzen, zakres.PLIK_PODAGENTOW, _json(PODAGENCI))
    for serwer in SERWERY:
        _zapisz(korzen, polityka.sciezka_polityki(serwer), _json(POLITYKA))
    _zapisz(korzen, polityka.MANIFEST_SERWERA, f"*\topis\t{POLECENIE_STRAZY}\n")
    _zapisz(korzen, zmienne_danaco.PLIK_ZMIENNYCH, _json(REJESTR))
    _zapisz(korzen, zmienne_danaco.PLIK_ZASAD, _json(ZASADY))
    _zapisz(korzen, f"{nowe_miejsce.KATALOG_SZABLONOW}/asystent-aplikacji/profile.json", _json({"nazwa": "Asystent aplikacji", "opis": "Rozmowa użytkownika aplikacji z modelem."}))
    _zapisz(katalog_programow, "katalog/dzialy.json", _json(PROGRAMY))
    _zapisz(katalog_programow, "katalog/rejestr/kod.json", _json({"narzedzia": [{"polecenie": "danaco-lint"}, {"polecenie": "danaco-testy"}]}))
    git(korzen, "add", "-A")
    git(korzen, "commit", "--quiet", "-m", "Zasoby próbne: miejsce w nowym układzie, instrukcje, narzędzia, polityka, podagenci, zmienne, szablon")


def _blad(wyjatek: Exception) -> dict[str, Any]:
    return {"blad": {"kod": getattr(wyjatek, "kod", "blad-wykonania"), "komunikat": getattr(wyjatek, "komunikat", str(wyjatek))}}


def _odczyt(funkcja: Any, *argumenty: Any) -> dict[str, Any]:
    """Odpowiedź odczytu albo opis błędu usługi (`{"blad": {kod, komunikat}}`), jak zwraca go serwer próbny."""
    try:
        return funkcja(*argumenty)
    except BladAkcji as wyjatek:
        return _blad(wyjatek)


def _statystyki_hookow(a: Any) -> dict[str, Any]:
    """Wywołania hooków z 24 godzin tego serwera; brak transkryptów nie blokuje wykazu hooków (jak w usłudze)."""
    try:
        return config_hooki_zainstalowane.statystyki(a.k)
    except Exception as wyjatek:  # noqa: BLE001 - brak statystyk nie może zablokować wykazu hooków
        return {"blad": str(wyjatek)[:300]}


def zbierz(a: Any, katalog_programow: Path) -> dict[str, Any]:
    """Odczyty edytorów zasobów z serwera zapisu `a` (obiekt `Serwer` z `.u`, `.k`, `.korzen`): pliki zasobów powstają w jego repozytorium, jedna zmiana
    podagentów przechodzi cały potok (podgląd i zapis), żeby historia zasobów miała wpis z różnicami."""
    przygotuj_pliki(a.korzen, katalog_programow)
    zapis = potok.przygotuj_propozycje(a.k, a.u, {**ZAPIS_PODAGENTOW, "baza": podagenci.odczytaj_podagentow(a.u)["baza"]})
    zapisano = potok.zapisz(a.k, a.u, {"zakres": potok.zakres("podagenci", podagenci.IDENTYFIKATOR), "propozycja": zapis["propozycja"]})
    zadanie_podgladu = {**PODGLAD_PODAGENTOW, "baza": podagenci.odczytaj_podagentow(a.u)["baza"]}
    podglad = potok.przygotuj_propozycje(a.k, a.u, dict(zadanie_podgladu))
    historia = potok.historia(a.u, {"limit": 60})
    with mock.patch.object(edytor_mcp, "KATALOG_PROGRAMOW", katalog_programow):
        programy = _odczyt(edytor_mcp.odczytaj_programy, a.k)
    bloki = instrukcje.lista_blokow(a.u)
    return {
        "stale": {"miejsce": MIEJSCE, "blok": BLOK_WSPOLNY, "serwery": list(SERWERY), "commit_podagentow": zapisano["szczegoly"]["commit"]},
        "instrukcja": {MIEJSCE: instrukcje.odczytaj_instrukcje(a.u, MIEJSCE)},
        "bloki": bloki,
        "blok": {b["nazwa"]: instrukcje.odczytaj_blok(a.u, b["nazwa"]) for b in bloki["bloki"]},
        "mcp": {MIEJSCE: edytor_mcp.odczytaj_mcp(a.k, a.u, MIEJSCE)},
        "programy": programy,
        "polityka-serwera": {serwer: polityka.odczytaj_polityke(a.u, serwer) for serwer in SERWERY},
        "podagenci": podagenci.odczytaj_podagentow(a.u),
        "zmienne-danaco": zmienne_danaco.odczytaj(a.u),
        "szablony": nowe_miejsce.lista_szablonow(a.u),
        "publikacja": {"serwery": {a.u.serwer: potok.stan_publikacji(a.u)}, "niedostepne": {}},
        "historia-zasobow": historia,
        "zmiana-zasobu": {z["pelny"]: potok.zmiana(a.u, z["pelny"]) for z in historia["zmiany"]},
        "hooki": config_hooks.read_hooks(a.u),
        "hooki-zainstalowane": {**config_hooki_zainstalowane.zainstalowane(a.u), "statystyki": {a.u.serwer: _statystyki_hookow(a)}, "serwer": a.u.serwer},
        "podglad-zasobu": [{"zadanie": zadanie_podgladu, "odpowiedz": podglad}],
    }
