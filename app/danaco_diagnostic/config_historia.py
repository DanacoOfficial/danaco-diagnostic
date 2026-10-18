"""Historia zmian konfiguracji miejsc z gita: kto zmienił (właściciel czy agent), co, kiedy, czy zmianę cofnięto i czy panel może ją cofnąć.

Autor wynika ze stopki `Zmienil:` zatwierdzenia utworzonego przez panel. Zatwierdzenia spoza panelu dostają autora „agent”, jeśli mają
stopkę `Co-Authored-By` agenta (`Danaco Code CLI`, dawniej `Claude`), a inaczej „poza-panelem” (zmiana wykonana ręcznie w repozytorium). Zatwierdzenie
utworzone przez `git revert` (cofnięcie nieudanej próby zapisu) wskazuje cofniętą zmianę wierszem „This reverts commit …”, więc jest rozpoznawane jak
cofnięcie. Moduł tylko czyta repozytorium.
"""

import re
from typing import Any

from . import config_rejestr
from .config_git import (
    KATALOG_KONFIGURACJI, PLIKI_USUWANE_PRZY_COFNIECIU, PREFIKS_TEMATU, STOPKA_COFNIETO, STOPKA_ZMIENIL, UKLAD_DAWNY, UKLAD_NOWY, WZOR_COMMITU, WZORZEC_HISTORII_KONT,
    git_lub_blad, indeks_kont, katalog_miejsca_wzgledny, plik_dozwolony, rozbierz_plik_miejsca,
)
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

DOMYSLNY_LIMIT = 30
MAKS_LIMIT = 200
MAKS_ROZMIAR_ROZNIC_B = 64 * 1024
ROZDZIELNIK_REKORDU = "\x1e"
ROZDZIELNIK_POLA = "\x1f"
FORMAT = ROZDZIELNIK_REKORDU + ROZDZIELNIK_POLA.join(("%H", "%aI", "%an", "%s", "%B")) + ROZDZIELNIK_POLA
WZOR_STOPKI = re.compile(r"^([A-Za-z-]+): (.+)$", re.MULTILINE)
WZOR_COFNIECIA_GIT = re.compile(r"^This reverts commit ([0-9a-f]{40})", re.MULTILINE)
WZOR_AUTORA_AGENTA = re.compile(r"^Co-Authored-By: (?:Claude|Danaco Code CLI)", re.MULTILINE | re.IGNORECASE)
WZOR_MIEJSCA = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*/[a-z0-9]+(?:-[a-z0-9]+)*\Z")
# Zatwierdzenia miejsc leżą w katalogu projektów (oba układy) i w katalogu kont (z podkatalogami zastosowań i źródeł).
SCIEZKI_MIEJSC = (f"{KATALOG_KONFIGURACJI}/danaco-*/*", WZORZEC_HISTORII_KONT)


def autor_zmiany(tresc: str) -> str:
    stopki = dict(WZOR_STOPKI.findall(tresc))
    zmienil = stopki.get(STOPKA_ZMIENIL)
    if zmienil in ("wlasciciel", "agent"):
        return zmienil
    if WZOR_AUTORA_AGENTA.search(tresc):
        return "agent"
    return "poza-panelem"


def _rekord(tekst: str) -> dict[str, Any] | None:
    czesci = tekst.split(ROZDZIELNIK_POLA)
    if len(czesci) < 6:
        return None
    pelny, czas, nazwa, temat, tresc, pliki = czesci[0].strip(), czesci[1], czesci[2], czesci[3], czesci[4], czesci[5]
    lista = [p for p in pliki.splitlines() if p.strip()]
    # Miejsca z plików obu układów katalogu projektów i układu kont (`rozbierz_plik_miejsca` zna indeks kont).
    miejsca = sorted({f"{r[0]}/{r[1]}" for r in (rozbierz_plik_miejsca(p) for p in lista) if r is not None})
    stopki = dict(WZOR_STOPKI.findall(tresc))
    cofniecie_gita = WZOR_COFNIECIA_GIT.search(tresc)
    return {
        "commit": pelny[:7], "pelny": pelny, "czas": czas, "temat": temat, "nazwa_autora": nazwa, "autor": autor_zmiany(tresc),
        "miejsca": miejsca, "pliki": lista, "z_panelu": temat.startswith(PREFIKS_TEMATU),
        "cofnieto_commit": stopki.get(STOPKA_COFNIETO) or (cofniecie_gita.group(1) if cofniecie_gita else None),
    }


def historia(u: Ustawienia, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Zmiany plików miejsc (najnowsze pierwsze); `miejsce` zawęża do jednego miejsca, `po` (skrót) wznawia listę za podanym zatwierdzeniem."""
    parametry = parametry or {}
    limit = parametry.get("limit", DOMYSLNY_LIMIT)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAKS_LIMIT:
        raise BladAkcji("zle-zadanie", f"Limit musi być liczbą od 1 do {MAKS_LIMIT}.")
    miejsce = parametry.get("miejsce")
    indeks_kont(u.danaco_config.korzen)
    sciezki = list(SCIEZKI_MIEJSC)
    if miejsce is not None:
        if not isinstance(miejsce, str) or not WZOR_MIEJSCA.match(miejsce):
            raise BladAkcji("zle-zadanie", "Miejsce trzeba wskazać w postaci projekt/miejsce.")
        projekt, nazwa = miejsce.split("/")
        # Historia miejsca obejmuje oba układy, więc zmiany sprzed przeniesienia do nowego układu zostają widoczne.
        sciezki = [katalog_miejsca_wzgledny(projekt, nazwa, UKLAD_DAWNY), katalog_miejsca_wzgledny(projekt, nazwa, UKLAD_NOWY)]
    po = parametry.get("po")
    wersja = "HEAD"
    if po is not None:
        if not isinstance(po, str) or not WZOR_COMMITU.match(po):
            raise BladAkcji("zle-zadanie", "Punkt wznowienia listy musi być skrótem zatwierdzenia.")
        wersja = f"{po}^"
    if not _repozytorium_istnieje(u):
        return {"zmiany": [], "dalej": None}
    wyjscie = git_lub_blad(u, "log", wersja, f"--max-count={limit + 1}", f"--format={FORMAT}", "--name-only", "--", *sciezki, wzorce_literalne=miejsce is not None)
    rekordy = [r for r in (_rekord(blok) for blok in wyjscie.split(ROZDZIELNIK_REKORDU) if blok.strip()) if r is not None]
    dalej = rekordy[limit - 1]["commit"] if len(rekordy) > limit else None
    rekordy = rekordy[:limit]
    cofniete = _cofniete(u)
    utworzone = _utworzone(u, wersja, limit, sciezki, miejsce is not None)
    for r in rekordy:
        r["cofniete"] = r["pelny"] in cofniete
        r["utworzone"] = utworzone.get(r["pelny"], [])
        r["mozna_cofnac"], r["powod_blokady"] = _mozna_cofnac(r, u)
    return {"zmiany": rekordy, "dalej": dalej}


def _utworzone(u: Ustawienia, wersja: str, limit: int, sciezki: list[str], literalne: bool) -> dict[str, list[str]]:
    """Pliki, które zatwierdzenia z tego samego zakresu utworzyły (nie tylko zmieniły): `{pełny skrót: [ścieżki]}`. Cofnięcie zmiany, która utworzyła
    plik, usuwa go, a panel robi to tylko dla plików ustawień nowego układu (nie `profile.json`), więc lista decyduje o możliwości cofnięcia."""
    wyjscie = git_lub_blad(u, "log", wersja, f"--max-count={limit + 1}", "--diff-filter=A", f"--format={ROZDZIELNIK_REKORDU}%H", "--name-only", "--", *sciezki, wzorce_literalne=literalne)
    wynik: dict[str, list[str]] = {}
    for blok in wyjscie.split(ROZDZIELNIK_REKORDU):
        wiersze = [w.strip() for w in blok.splitlines() if w.strip()]
        if wiersze:
            wynik[wiersze[0]] = wiersze[1:]
    return wynik


def _repozytorium_istnieje(u: Ustawienia) -> bool:
    return (u.danaco_config.korzen / ".git").exists()


def _cofniete(u: Ustawienia) -> set[str]:
    wyjscie = git_lub_blad(u, "log", "--max-count=500", f"--grep=^{STOPKA_COFNIETO}: ", "--grep=^This reverts commit ", "--format=%B", "HEAD")
    return {m.group(1) for m in re.finditer(rf"^(?:{STOPKA_COFNIETO}: |This reverts commit )([0-9a-f]{{40}})\.?$", wyjscie, re.MULTILINE)}


def _mozna_cofnac(rekord: dict[str, Any], u: Ustawienia | None = None) -> tuple[bool, str | None]:
    """Czy panel może cofnąć zatwierdzenie; z ustawieniami sprawdza też, czy zmiana dotyczy układu, w którym miejsce dziś obowiązuje."""
    if rekord["cofniete"]:
        return False, "zmiana została już cofnięta"
    if rekord["cofnieto_commit"]:
        return False, "ta zmiana sama cofa inną zmianę; żeby ją przywrócić, zapisz konfigurację ponownie"
    rozebrane = [rozbierz_plik_miejsca(p) for p in rekord["pliki"]]
    if len(rekord["miejsca"]) != 1 or any(r is None for r in rozebrane) or len({r[2] for r in rozebrane if r is not None}) != 1:
        return False, "zmiana dotyczy więcej niż jednego miejsca albo plików spoza miejsc"
    if any(r is not None and not plik_dozwolony(r[2], r[3]) for r in rozebrane):
        return False, "zmiana obejmuje pliki, których panel nie cofa"
    projekt, miejsce, uklad, _ = rozebrane[0]
    if u is not None and uklad != config_rejestr.uklad_miejsca(u, projekt, miejsce):
        return False, "zmiana dotyczy dawnego układu miejsca, które przeniesiono do nowego układu"
    nieusuwalne = [p.rpartition("/")[2] for p in rekord.get("utworzone", []) if uklad != UKLAD_NOWY or p.rpartition("/")[2] not in PLIKI_USUWANE_PRZY_COFNIECIU]
    if nieusuwalne:
        return False, f"zmiana utworzyła plik {', '.join(nieusuwalne)}, którego panel nie usuwa (plik profile.json, od którego zależy istnienie miejsca, albo plik dawnego układu)"
    return True, None


def zmiana(u: Ustawienia, commit: Any) -> dict[str, Any]:
    """Jedno zatwierdzenie z różnicami plików miejsc (tekst unified diff, przycięty do 64 KB)."""
    if not isinstance(commit, str) or not WZOR_COMMITU.match(commit):
        raise BladAkcji("zle-zadanie", "Zatwierdzenie trzeba wskazać skrótem (7–40 znaków szesnastkowych).")
    indeks_kont(u.danaco_config.korzen)
    wyjscie = git_lub_blad(u, "show", "--no-color", "--no-ext-diff", "--no-textconv", f"--format={FORMAT}", "--name-only", commit, "--", *SCIEZKI_MIEJSC, wzorce_literalne=False)
    rekord = _rekord(wyjscie.split(ROZDZIELNIK_REKORDU)[-1])
    if rekord is None or not rekord["pliki"]:
        raise BladAkcji("cel-zmienil-sie", "Ta zmiana nie dotyczy plików miejsc (może dotyczyć instrukcji, serwerów MCP albo zasad serwera — zajrzyj do historii tych zasobów) albo już jej nie ma.")
    roznice = git_lub_blad(u, "show", "--no-color", "--no-ext-diff", "--no-textconv", "--format=", "--patch", rekord["pelny"], "--", *rekord["pliki"])
    przyciete = len(roznice.encode("utf-8")) > MAKS_ROZMIAR_ROZNIC_B
    return {**rekord, "roznice": roznice.encode("utf-8")[:MAKS_ROZMIAR_ROZNIC_B].decode("utf-8", errors="ignore"), "przyciete": przyciete}
