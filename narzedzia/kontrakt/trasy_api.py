"""Odpis kontraktu tras API z rejestru tras programu (`danaco_diagnostic.http.rejestr_tras.TRASY`, wypełnianego przez moduły `http/trasy/`).

Każda trasa deklaruje swoje wymagania w dekoratorze `@trasa(...)` (`Trasa`), więc kontrakt powstaje z deklaracji, a nie z analizy treści metod:

| Klucz | Znaczenie |
|---|---|
| `metoda`, `sciezka` | para z rejestru (kontrakt zewnętrzny) |
| `obsluga` | nazwa funkcji trasy (informacyjnie; dla tras Danaco Too z przedrostkiem `danaco_too.`, jak w poprzedniej postaci kontraktu) |
| `sesja` | `BRAK` (bez sprawdzenia sesji), `WYMAGANA` (przedłuża sesję), `WYMAGANA_BEZ_PRZEDLUZENIA` (sam odczyt), `ZALOGOWANY_OPCJONALNIE` (ważna sesja albo narzędzie lokalne z 127.0.0.1 bez Origin i sesji; przedłuża), `ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA` |
| `zrodlo_strony` | trasa sprawdza nagłówek `Origin` |
| `tresc` | `json` (treść czytana i parsowana przed wywołaniem trasy), `surowa` (bajty czyta trasa z limitem), `strumien` (treść przekazywana dalej bez limitu w usłudze), `brak` (treść nieczytana) |
| `maks_tresci_b` | limit długości treści w bajtach (dla `json` i `surowa`) albo `null` |
| `dowody` | konto próbne (rola „dowody”) może wywołać trasę |
| `tylko_z_sasiada` | trasa przyjmuje żądania wyłącznie z adresów sąsiadów (innych serwerów Danaco), nigdy przez Caddy |

Użycie (z korzenia repozytorium): `python3 narzedzia/kontrakt/trasy_api.py [--zapisz | --sprawdz]`; bez opcji wypisuje JSON na standardowe wyjście.
Narzędzie importuje pakiet `danaco_diagnostic` z katalogu `app/` repozytorium (biblioteka standardowa, bez uruchamiania usługi).
"""

import json
import sys
from functools import partial
from pathlib import Path
from typing import Any

KORZEN_REPOZYTORIUM = Path(__file__).resolve().parents[2]
KATALOG_APLIKACJI = KORZEN_REPOZYTORIUM / "app"
PLIK_KONTRAKTU = KATALOG_APLIKACJI / "testy" / "kontraktowe" / "kontrakt" / "trasy-api.json"
PRZEDROSTEK_TOO = "danaco_too."


def wczytaj_rejestr() -> list[Any]:
    """Pełna tablica tras programu: import pakietu `http.trasy` wypełnia rejestr (katalog `app/` trafia na ścieżkę importu tylko na czas narzędzia)."""
    if str(KATALOG_APLIKACJI) not in sys.path:
        sys.path.insert(0, str(KATALOG_APLIKACJI))
    from danaco_diagnostic.http import trasy  # import dopiero po ustawieniu ścieżki: narzędzie leży poza pakietem

    return list(trasy.TRASY)


def nazwa_obslugi(trasa: Any) -> str:
    """Nazwa funkcji trasy; trasy Danaco Too mają przedrostek `danaco_too.` (tak zapisano je w kontrakcie, gdy leżały w module domeny)."""
    funkcja = trasa.obsluga.func if isinstance(trasa.obsluga, partial) else trasa.obsluga
    return (PRZEDROSTEK_TOO if funkcja.__module__.endswith(".trasy.danaco_too") else "") + trasa.nazwa_obslugi


def wpis_kontraktu(trasa: Any) -> dict[str, Any]:
    return {
        "metoda": trasa.metoda, "sciezka": trasa.sciezka, "obsluga": nazwa_obslugi(trasa), "sesja": str(trasa.sesja), "zrodlo_strony": trasa.zrodlo_strony,
        "tresc": str(trasa.tresc), "maks_tresci_b": trasa.maks_tresci_b, "dowody": trasa.dowody, "tylko_z_sasiada": trasa.tylko_z_sasiada,
    }


def trasy_z_rejestru() -> list[dict[str, Any]]:
    """Lista tras (słowniki o kluczach z docstringu modułu) posortowana po ścieżce i metodzie."""
    return sorted((wpis_kontraktu(t) for t in wczytaj_rejestr()), key=lambda w: (w["sciezka"], w["metoda"]))


def tekst_kontraktu(trasy: list[dict[str, Any]]) -> str:
    return json.dumps(trasy, indent=2, ensure_ascii=False) + "\n"


def main(argumenty: list[str]) -> int:
    trasy = trasy_z_rejestru()
    tekst = tekst_kontraktu(trasy)
    if "--zapisz" in argumenty:
        PLIK_KONTRAKTU.write_text(tekst, encoding="utf-8")
        print(f"Zapisano {len(trasy)} tras do {PLIK_KONTRAKTU.relative_to(KORZEN_REPOZYTORIUM)}.", file=sys.stderr)
    elif "--sprawdz" in argumenty:
        zapisany = PLIK_KONTRAKTU.read_text(encoding="utf-8") if PLIK_KONTRAKTU.is_file() else ""
        if zapisany != tekst:
            print(f"Rejestr tras różni się od {PLIK_KONTRAKTU.relative_to(KORZEN_REPOZYTORIUM)}.", file=sys.stderr)
            return 1
        print(f"Kontrakt tras zgodny ({len(trasy)} tras).", file=sys.stderr)
    else:
        sys.stdout.write(tekst)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
