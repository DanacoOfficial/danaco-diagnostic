"""Wspólne części odczytu historii zmian z gita: format rekordu zatwierdzenia, stopki, autor zmiany, lista cofniętych zmian, pliki dodane przez
zatwierdzenia i różnice jednego zatwierdzenia.

Korzystają z nich `miejsca/historia` (zmiany plików miejsc) i `zasoby/potok` (zmiany zakresów spoza miejsc); każdy z nich dokłada do wspólnego rekordu
własne pola (`miejsca` albo `zakres`). Moduł tylko czyta repozytorium konfiguracji.
"""

import re
from collections.abc import Iterator
from typing import Any

from .git_zapis import PREFIKS_TEMATU, STOPKA_COFNIETO, STOPKA_ZMIENIL, git_lub_blad
from ...ustawienia import Ustawienia

MAKS_ROZMIAR_ROZNIC_B = 64 * 1024
ROZDZIELNIK_REKORDU = "\x1e"
ROZDZIELNIK_POLA = "\x1f"
FORMAT = ROZDZIELNIK_REKORDU + ROZDZIELNIK_POLA.join(("%H", "%aI", "%an", "%s", "%B")) + ROZDZIELNIK_POLA
WZOR_STOPKI = re.compile(r"^([A-Za-z-]+): (.+)$", re.MULTILINE)
WZOR_COFNIECIA_GIT = re.compile(r"^This reverts commit ([0-9a-f]{40})", re.MULTILINE)
WZOR_AUTORA_AGENTA = re.compile(r"^Co-Authored-By: (?:Claude|Danaco Code CLI)", re.MULTILINE | re.IGNORECASE)


def stopki(tresc: str) -> dict[str, str]:
    """Stopki `Nazwa: wartość` z treści zatwierdzenia (ostatnia o tej samej nazwie wygrywa)."""
    return dict(WZOR_STOPKI.findall(tresc))


def autor_zmiany(tresc: str) -> str:
    """`wlasciciel` albo `agent` ze stopki `Zmienil:` zatwierdzenia panelu; zatwierdzenie spoza panelu z podpisem agenta (`Co-Authored-By: Danaco Code CLI`,
    dawniej `Claude`) to `agent`, a bez niego `poza-panelem` (zmiana wykonana ręcznie w repozytorium)."""
    zmienil = stopki(tresc).get(STOPKA_ZMIENIL)
    if zmienil in ("wlasciciel", "agent"):
        return zmienil
    if WZOR_AUTORA_AGENTA.search(tresc):
        return "agent"
    return "poza-panelem"


def bloki_rekordow(wyjscie: str) -> Iterator[str]:
    """Niepuste bloki jednego zatwierdzenia z wyjścia `git log --format=FORMAT --name-only`."""
    for blok in wyjscie.split(ROZDZIELNIK_REKORDU):
        if blok.strip():
            yield blok


def rekord_zatwierdzenia(blok: str) -> tuple[dict[str, Any], dict[str, str]] | None:
    """Wspólne pola rekordu jednego zatwierdzenia i jego stopki; `None`, gdy blok nie ma wszystkich pól formatu. `cofnieto_commit` to zmiana cofnięta przez
    to zatwierdzenie: ze stopki panelu `Cofnieto:` albo z wiersza „This reverts commit …” zwykłego `git revert`."""
    czesci = blok.split(ROZDZIELNIK_POLA)
    if len(czesci) < 6:
        return None
    pelny, czas, nazwa, temat, tresc, pliki = czesci[0].strip(), czesci[1], czesci[2], czesci[3], czesci[4], czesci[5]
    stopki_zatwierdzenia = stopki(tresc)
    cofniecie_gita = WZOR_COFNIECIA_GIT.search(tresc)
    wspolne = {
        "commit": pelny[:7], "pelny": pelny, "czas": czas, "temat": temat, "nazwa_autora": nazwa, "autor": autor_zmiany(tresc),
        "pliki": [p for p in pliki.splitlines() if p.strip()], "z_panelu": temat.startswith(PREFIKS_TEMATU),
        "cofnieto_commit": stopki_zatwierdzenia.get(STOPKA_COFNIETO) or (cofniecie_gita.group(1) if cofniecie_gita else None),
    }
    return wspolne, stopki_zatwierdzenia


def blok_zatwierdzenia(u: Ustawienia, commit: str, sciezki: tuple[str, ...] = ()) -> str:
    """Blok formatu rekordu jednego zatwierdzenia (`git show`), opcjonalnie z listą plików zawężoną do `sciezki`."""
    argumenty = ["show", "--no-color", "--no-ext-diff", "--no-textconv", f"--format={FORMAT}", "--name-only", commit]
    if sciezki:
        argumenty += ["--", *sciezki]
    return git_lub_blad(u, *argumenty, wzorce_literalne=False).split(ROZDZIELNIK_REKORDU)[-1]


def cofniete(u: Ustawienia) -> set[str]:
    """Pełne skróty zmian cofniętych przez panel (stopka `Cofnieto:`) albo zwykłym `git revert` (500 ostatnich zatwierdzeń)."""
    wyjscie = git_lub_blad(u, "log", "--max-count=500", f"--grep=^{STOPKA_COFNIETO}: ", "--grep=^This reverts commit ", "--format=%B", "HEAD")
    return {m.group(1) for m in re.finditer(rf"^(?:{STOPKA_COFNIETO}: |This reverts commit )([0-9a-f]{{40}})\.?$", wyjscie, re.MULTILINE)}


def utworzone_pliki(u: Ustawienia, *argumenty_logu: str, wzorce_literalne: bool) -> dict[str, list[str]]:
    """Pliki, które zatwierdzenia wskazane argumentami `git log` (wersja, limit, filtr, ścieżki) dodały, a nie tylko zmieniły: `{pełny skrót: [ścieżki]}`.
    Cofnięcie zmiany, która utworzyła plik, musiałoby go usunąć, a panel usuwa tylko wybrane pliki ustawień miejsca."""
    wyjscie = git_lub_blad(u, "log", "--diff-filter=A", f"--format={ROZDZIELNIK_REKORDU}%H", "--name-only", *argumenty_logu, wzorce_literalne=wzorce_literalne)
    wynik: dict[str, list[str]] = {}
    for blok in wyjscie.split(ROZDZIELNIK_REKORDU):
        wiersze = [w.strip() for w in blok.splitlines() if w.strip()]
        if wiersze:
            wynik[wiersze[0]] = wiersze[1:]
    return wynik


def roznice_zatwierdzenia(u: Ustawienia, pelny: str, pliki: list[str]) -> dict[str, Any]:
    """Różnice plików jednego zatwierdzenia (unified diff) przycięte do `MAKS_ROZMIAR_ROZNIC_B` bajtów; `przyciete` mówi, czy coś odcięto."""
    roznice = git_lub_blad(u, "show", "--no-color", "--no-ext-diff", "--no-textconv", "--format=", "--patch", pelny, "--", *pliki)
    bajty = roznice.encode("utf-8")
    return {"roznice": bajty[:MAKS_ROZMIAR_ROZNIC_B].decode("utf-8", errors="ignore"), "przyciete": len(bajty) > MAKS_ROZMIAR_ROZNIC_B}
