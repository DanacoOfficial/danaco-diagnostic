# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Akcja `przywroc-z-kopii`: przywracanie plików i katalogów z kopii w oknie potwierdzenia (`akcje/przygotuj` → `akcje/wykonaj`).

Wzór jak `printer_actions` i `dyski_szczegoly`: `waliduj_cel` sprawdza kształt celu, `przygotuj` opisuje skutki na podstawie planu z operacji
`kopie-przywroc-plan` (nic nie zmienia), `wykonaj` zleca operację `kopie-przywroc` (jako root, poza sandboxem usługi: tylko tam widać punkt kopii
zamontowany przez agenta Veeam i działa kosz serwera). Przygotowanie i wykonanie zapisuje dziennik akcji (`actions.py`); strona „Przywracanie”
pokazuje z niego historię. Przywrócenie na miejsce nad plikiem albo katalogiem krytycznym dla serwera wymaga ponownego hasła.
Kopiowanie i liczenie sum kontrolnych trwa do ok. 45 minut, więc na drugim serwerze akcja dostaje dłuższy limit niż inne (`LIMIT_ZDALNEGO_WYKONANIA_S`).
"""

from collections.abc import Callable
from typing import Any

from . import backup_restore, critical as krytyczne, copying as kopiowanie
from .context import Kontekst, bajty_tekst, liczba_z_nazwa
from .action_description import OpisAkcji
from .server_files import PlikiSerwerow
from .settings import Ustawienia
from .authentication import BladAkcji

PRZYWROC = "przywroc-z-kopii"
AKCJE = (PRZYWROC,)
LOKALNE: tuple[str, ...] = ()
LIMIT_PLANU_S = 130.0
LIMIT_WYKONANIA_S = float(kopiowanie.LIMIT_KOPIOWANIA_S + backup_restore.VERIFY_TIME_LIMIT_S + 120)
LIMIT_ZDALNEGO_WYKONANIA_S = LIMIT_WYKONANIA_S + 60.0
MAKS_POZYCJI_W_OKNIE = 6
MAKS_POZYCJI_W_KOMUNIKACIE = 4
POLA_CELU = {"point", "paths", "mode", "directory", "targets"}
POLA_WYMAGANE = {"point", "paths", "mode"}
SKUTEK_PLIKU_KRYTYCZNEGO = (
    "Przywracany jest plik krytyczny dla serwera (konfiguracja systemu albo usługi). Błędna wersja może uniemożliwić zalogowanie albo uruchomienie usługi."
)


def _bad(message: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", message)


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or not POLA_WYMAGANE <= set(cel) <= POLA_CELU:
        raise _bad("Przywracanie wymaga punktu kopii (point), listy ścieżek w kopii (paths) i trybu (mode).")
    point, paths, mode = cel["point"], cel["paths"], cel["mode"]
    if not isinstance(point, str) or not 3 <= len(point) <= 320:
        raise _bad("Punkt kopii wskazuje identyfikator w postaci źródło:klucz.")
    if not isinstance(paths, list) or not 1 <= len(paths) <= backup_restore.MAX_ITEMS or not all(isinstance(p, str) and p.startswith("/") and len(p) <= 4096 for p in paths):
        raise _bad(f"Ścieżki w kopii to lista od 1 do {backup_restore.MAX_ITEMS} ścieżek bezwzględnych.")
    if mode not in backup_restore.MODES:
        raise _bad("Tryb przywracania to „obok” albo „na-miejsce”.")
    wynik: dict[str, Any] = {"point": point, "paths": list(dict.fromkeys(paths)), "mode": mode}
    directory = cel.get("directory")
    if directory is not None:
        if not isinstance(directory, str) or not directory.startswith("/") or len(directory) > 4096:
            raise _bad("Katalog docelowy musi być ścieżką bezwzględną.")
        wynik["directory"] = directory
    targets = cel.get("targets")
    if targets is not None:
        if not isinstance(targets, dict) or len(targets) > backup_restore.MAX_ITEMS or not all(isinstance(k, str) and isinstance(v, str) and v.startswith("/") for k, v in targets.items()):
            raise _bad("Odpowiedniki plików to obiekt: ścieżka w kopii → ścieżka bezwzględna na serwerze.")
        wynik["targets"] = dict(targets)
    return wynik


def _uruchom_pomocnika(ustawienia: Ustawienia, operacja: str, parametry: dict[str, Any], limit_s: float) -> dict[str, Any]:
    """Operacja eksploratora na tym serwerze jako root (jak `PlikiSerwerow`); odmowy wracają jako `BladAkcji` z kodem operacji."""
    return PlikiSerwerow(lambda: ustawienia, None).json(ustawienia.serwer, operacja, parametry, czas_s=limit_s)  # type: ignore[arg-type]


# Wywołanie pomocnika jest zmienną modułu, żeby testy mogły podstawić operacje bez uruchamiania procesu poza sandboxem.
pomocnik: Callable[..., dict[str, Any]] = _uruchom_pomocnika


def wymaga_hasla(ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> bool:
    try:
        return bool(pomocnik(ustawienia, "kopie-przywroc-plan", cel, LIMIT_PLANU_S).get("needs_password"))
    except BladAkcji:
        return False


def _data(point: dict[str, Any]) -> str:
    return str(point.get("date") or "")[:10]


def _kopia(point: dict[str, Any]) -> str:
    """Data kopii zapisana po polsku (RRRR-MM-DD → DD.MM.RRRR)."""
    data = _data(point)
    return f"{data[8:10]}.{data[5:7]}.{data[:4]}" if len(data) == 10 else "nieznanej daty"


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    plan = pomocnik(ustawienia, "kopie-przywroc-plan", cel, LIMIT_PLANU_S)
    items, mode, point = plan["items"], plan["mode"], plan["point"]
    na_miejsce = mode == "na-miejsce"
    krytyczny_plik = [i for i in items if i["critical"]]
    krytyczny_wpis = [i for i in items if i["critical_entry"]]
    zastapi = [i for i in items if i["existing"] is not None and i["replace"]]
    ostrzezenia = []
    if na_miejsce:
        ostrzezenia.append(
            f"Obecna wersja ({liczba_z_nazwa(len(zastapi), 'wpis', 'wpisy', 'wpisów')}) trafi do kosza serwera, a na jej miejsce wróci wersja z kopii z {_kopia(point)}."
            if zastapi else f"W miejscach docelowych nic teraz nie ma: wpisy zostaną utworzone z wersji z kopii z {_kopia(point)}.")
    else:
        ostrzezenia.append(f"Wersja z kopii z {_kopia(point)} trafi obok dawnego miejsca pod nazwą z dopiskiem „{backup_restore.RESTORE_SUFFIX}{_data(point)}”. Nic nie jest nadpisywane.")
    ostrzezenia.append("Po skopiowaniu liczona jest suma kontrolna SHA-256 źródła i kopii; niezgodność kończy się błędem.")
    for item in items[:MAKS_POZYCJI_W_OKNIE]:
        ostrzezenia.extend(item["notes"])
    if any(i["creates_directory"] for i in items):
        ostrzezenia.append("Zostanie utworzony katalog na przywrócone pliki: " + next(i["target_directory"] for i in items if i["creates_directory"]) + ".")
    skutek = None
    if krytyczny_wpis:
        skutek = krytyczne.SKUTEK_WPISU_PLIKOW
    if krytyczny_plik:
        skutek = SKUTEK_PLIKU_KRYTYCZNEGO
    if skutek:
        ostrzezenia.insert(0, krytyczne.ostrzezenie(skutek))
    szczegoly = [("Kopia z", f"{point['date']} ({point['source']})"), ("Tryb", "na miejsce, obecna wersja do kosza" if na_miejsce else "obok, bez nadpisywania"),
                 ("Razem", f"{liczba_z_nazwa(len(items), 'wpis', 'wpisy', 'wpisów')}, {bajty_tekst(plan['total_bytes'])}")]
    szczegoly += [(f"Wpis {n}", f"{i['path']} → {i['target']}") for n, i in enumerate(items[:MAKS_POZYCJI_W_OKNIE], 1)]
    if len(items) > MAKS_POZYCJI_W_OKNIE:
        szczegoly.append(("Pozostałe", f"jeszcze {len(items) - MAKS_POZYCJI_W_OKNIE}"))
    if na_miejsce:
        ryzyko, powod = ("wysokie", skutek) if skutek else ("srednie", "obecne wersje wpisów zostaną zastąpione wersjami z kopii (trafią do kosza).")
        cofniecie = "Poprzednia wersja jest w koszu serwera i można ją stamtąd przywrócić (obszar Kosz) przed jego najbliższym czyszczeniem."
    else:
        ryzyko, powod = "niskie", "powstają tylko nowe wpisy obok dawnych; nic nie jest nadpisywane."
        cofniecie = "Przywróconą kopię można usunąć w eksploratorze plików (trafi do kosza); kopia źródłowa pozostaje nietknięta."
    return OpisAkcji(
        f"Przywrócić {liczba_z_nazwa(len(items), 'wpis', 'wpisy', 'wpisów')} z kopii z {_kopia(point)} na serwerze {ustawienia.serwer}?",
        ostrzezenia, ryzyko, powod, "tak", cofniecie, szczegoly, skutek, bool(plan.get("needs_password")),
    )


def _opis_wyniku(result: dict[str, Any]) -> str:
    if result["status"] == "przywrocono":
        sum_ = result["checksum"]["sha256_copy"][:12]
        return f"{result['path']} → {result['target']} (SHA-256 {sum_}… zgodna{', poprzednia wersja w koszu' if result['replaced'] else ''})"
    return f"{result['path']}: {result['message'] or result['status']}"


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    wynik = pomocnik(ustawienia, "kopie-przywroc", cel, LIMIT_WYKONANIA_S)
    results = wynik["results"]
    linie = [_opis_wyniku(r) for r in results]
    punkt = wynik["point"]
    udane = [r for r in results if r["status"] == "przywrocono"]
    if wynik["status"] != "przywrocono":
        nieudane = [r for r in results if r["status"] != "przywrocono"]
        szczegoly = "; ".join(_opis_wyniku(r) for r in nieudane[:MAKS_POZYCJI_W_KOMUNIKACIE]) + ("…" if len(nieudane) > MAKS_POZYCJI_W_KOMUNIKACIE else "")
        raise BladAkcji("blad-wykonania", f"Przywrócono {len(udane)} z {len(results)} wpisów z kopii z {_kopia(punkt)}. Nie udało się: {szczegoly}")
    zastapione = sum(1 for r in udane if r["replaced"])
    komunikat = f"Przywrócono {liczba_z_nazwa(len(udane), 'wpis', 'wpisy', 'wpisów')} z kopii z {_kopia(punkt)}; sumy kontrolne SHA-256 zgodne." + (
        " Poprzednie wersje są w koszu serwera." if zastapione else "")
    return {"komunikat": komunikat, "szczegoly": {"punkt": punkt["id"], "tryb": wynik["mode"], "wpisy": len(udane), "w_koszu": zastapione}, "wiersze": linie}
