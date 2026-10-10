"""Historia zmian konfiguracji miejsc z gita: kto zmienił (właściciel czy agent), co, kiedy, czy zmianę cofnięto i czy panel może ją cofnąć.

Autor wynika ze stopki `Zmienil:` zatwierdzenia utworzonego przez panel. Zatwierdzenia spoza panelu dostają autora „agent”, jeśli mają
stopkę `Co-Authored-By: Claude`, a inaczej „poza-panelem” (zmiana wykonana ręcznie w repozytorium). Moduł tylko czyta repozytorium.
"""

import re
from typing import Any

from .config_git import (
    DOZWOLONE_PLIKI_ZMIANY, KATALOG_KONFIGURACJI, PREFIKS_TEMATU, STOPKA_COFNIETO, STOPKA_ZMIENIL, WZOR_COMMITU, WZOR_SCIEZKI_MIEJSCA, git_lub_blad,
)
from .kontekst import Kontekst
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

DOMYSLNY_LIMIT = 30
MAKS_LIMIT = 200
MAKS_ROZMIAR_ROZNIC_B = 64 * 1024
ROZDZIELNIK_REKORDU = "\x1e"
ROZDZIELNIK_POLA = "\x1f"
FORMAT = ROZDZIELNIK_REKORDU + ROZDZIELNIK_POLA.join(("%H", "%aI", "%an", "%s", "%B")) + ROZDZIELNIK_POLA
WZOR_STOPKI = re.compile(r"^([A-Za-z-]+): (.+)$", re.MULTILINE)
WZOR_MIEJSCA = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*/[a-z0-9]+(?:-[a-z0-9]+)*$")


def autor_zmiany(tresc: str) -> str:
    stopki = dict(WZOR_STOPKI.findall(tresc))
    zmienil = stopki.get(STOPKA_ZMIENIL)
    if zmienil in ("wlasciciel", "agent"):
        return zmienil
    if re.search(r"^Co-Authored-By: Claude", tresc, re.MULTILINE | re.IGNORECASE):
        return "agent"
    return "poza-panelem"


def _rekord(tekst: str) -> dict[str, Any] | None:
    czesci = tekst.split(ROZDZIELNIK_POLA)
    if len(czesci) < 6:
        return None
    pelny, czas, nazwa, temat, tresc, pliki = czesci[0].strip(), czesci[1], czesci[2], czesci[3], czesci[4], czesci[5]
    lista = [p for p in pliki.splitlines() if p.strip()]
    miejsca = sorted({f"{m.group(1)}/{m.group(2)}" for p in lista if (m := WZOR_SCIEZKI_MIEJSCA.match(p))})
    stopki = dict(WZOR_STOPKI.findall(tresc))
    return {
        "commit": pelny[:7], "pelny": pelny, "czas": czas, "temat": temat, "nazwa_autora": nazwa, "autor": autor_zmiany(tresc),
        "miejsca": miejsca, "pliki": lista, "z_panelu": temat.startswith(PREFIKS_TEMATU), "cofnieto_commit": stopki.get(STOPKA_COFNIETO),
    }


def historia(k: Kontekst, u: Ustawienia, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Zmiany plików miejsc (najnowsze pierwsze); `miejsce` zawęża do jednego miejsca, `po` (skrót) wznawia listę za podanym zatwierdzeniem."""
    parametry = parametry or {}
    limit = parametry.get("limit", DOMYSLNY_LIMIT)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAKS_LIMIT:
        raise BladAkcji("zle-zadanie", f"Limit musi być liczbą od 1 do {MAKS_LIMIT}.")
    miejsce = parametry.get("miejsce")
    sciezka = f"{KATALOG_KONFIGURACJI}/danaco-*/*"
    if miejsce is not None:
        if not isinstance(miejsce, str) or not WZOR_MIEJSCA.match(miejsce):
            raise BladAkcji("zle-zadanie", "Miejsce trzeba wskazać w postaci projekt/miejsce.")
        projekt, nazwa = miejsce.split("/")
        sciezka = f"{KATALOG_KONFIGURACJI}/danaco-{projekt}/{nazwa}"
    po = parametry.get("po")
    wersja = "HEAD"
    if po is not None:
        if not isinstance(po, str) or not WZOR_COMMITU.match(po):
            raise BladAkcji("zle-zadanie", "Punkt wznowienia listy musi być skrótem zatwierdzenia.")
        wersja = f"{po}^"
    if not _repozytorium_istnieje(u):
        return {"zmiany": [], "dalej": None}
    wyjscie = git_lub_blad(k, u, "log", wersja, f"--max-count={limit + 1}", f"--format={FORMAT}", "--name-only", "--", sciezka)
    rekordy = [r for r in (_rekord(blok) for blok in wyjscie.split(ROZDZIELNIK_REKORDU) if blok.strip()) if r is not None]
    dalej = rekordy[limit - 1]["commit"] if len(rekordy) > limit else None
    rekordy = rekordy[:limit]
    cofniete = _cofniete(k, u)
    for r in rekordy:
        r["cofniete"] = r["pelny"] in cofniete
        r["mozna_cofnac"], r["powod_blokady"] = _mozna_cofnac(r)
    return {"zmiany": rekordy, "dalej": dalej}


def _repozytorium_istnieje(u: Ustawienia) -> bool:
    return (u.danaco_config.korzen / ".git").exists()


def _cofniete(k: Kontekst, u: Ustawienia) -> set[str]:
    wyjscie = git_lub_blad(k, u, "log", "--max-count=500", f"--grep=^{STOPKA_COFNIETO}: ", "--format=%B", "HEAD")
    return {m.group(1) for m in re.finditer(rf"^{STOPKA_COFNIETO}: ([0-9a-f]{{40}})$", wyjscie, re.MULTILINE)}


def _mozna_cofnac(rekord: dict[str, Any]) -> tuple[bool, str | None]:
    if rekord["cofniete"]:
        return False, "zmiana została już cofnięta"
    if rekord["cofnieto_commit"]:
        return False, "to zatwierdzenie samo cofa inną zmianę"
    if len(rekord["miejsca"]) != 1 or not all(WZOR_SCIEZKI_MIEJSCA.match(p) for p in rekord["pliki"]):
        return False, "zmiana dotyczy więcej niż jednego miejsca albo plików spoza miejsc"
    prefiks = f"{KATALOG_KONFIGURACJI}/danaco-{rekord['miejsca'][0].split('/')[0]}/{rekord['miejsca'][0].split('/')[1]}/"
    if any(not DOZWOLONE_PLIKI_ZMIANY.match(p.removeprefix(prefiks)) for p in rekord["pliki"]):
        return False, "zmiana obejmuje pliki, których panel nie cofa"
    return True, None


def zmiana(k: Kontekst, u: Ustawienia, commit: Any) -> dict[str, Any]:
    """Jedno zatwierdzenie z różnicami plików miejsc (tekst unified diff, przycięty do 64 KB)."""
    if not isinstance(commit, str) or not WZOR_COMMITU.match(commit):
        raise BladAkcji("zle-zadanie", "Zatwierdzenie trzeba wskazać skrótem (7–40 znaków szesnastkowych).")
    wyjscie = git_lub_blad(k, u, "show", "--no-color", "--no-ext-diff", "--no-textconv", f"--format={FORMAT}", "--name-only", commit, "--", f"{KATALOG_KONFIGURACJI}/danaco-*/*")
    rekord = _rekord(wyjscie.split(ROZDZIELNIK_REKORDU)[-1])
    if rekord is None or not rekord["pliki"]:
        raise BladAkcji("cel-zmienil-sie", "To zatwierdzenie nie zmienia plików miejsc albo nie istnieje.")
    roznice = git_lub_blad(k, u, "show", "--no-color", "--no-ext-diff", "--no-textconv", "--format=", "--patch", rekord["pelny"], "--", *rekord["pliki"])
    przyciete = len(roznice.encode("utf-8")) > MAKS_ROZMIAR_ROZNIC_B
    return {**rekord, "roznice": roznice.encode("utf-8")[:MAKS_ROZMIAR_ROZNIC_B].decode("utf-8", errors="ignore"), "przyciete": przyciete}
