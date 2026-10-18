"""Odczyt konfiguracji Caddy (Caddyfile i pliki wczytywane przez `import`): witryny z ich dyrektywami i fragmenty (snippety).

Parser rozumie tylko tyle składni, ile potrzeba do ustalenia, jakie adresy obsługuje serwer i jak odpowiada na zapytanie
o stronę główną: bloki w klamrach, cudzysłowy i odwrócone apostrofy, komentarze, dokumenty wbudowane (`<<ZNACZNIK`)
oraz importy plików (z gwiazdkami) i fragmentów. Nie wykonuje konfiguracji; nieczytelny plik trafia do `bledy`.
"""

import glob
from dataclasses import dataclass, field
from pathlib import Path

MAKS_GLEBOKOSC_IMPORTU = 8
MAKS_ROZMIAR_PLIKU_B = 2 * 1024 * 1024


@dataclass
class Dyrektywa:
    nazwa: str
    argumenty: list[str]
    podrzedne: list["Dyrektywa"] | None = None


@dataclass
class Witryna:
    adresy: list[str]
    dyrektywy: list[Dyrektywa]
    plik: str


@dataclass
class Konfiguracja:
    witryny: list[Witryna] = field(default_factory=list)
    fragmenty: dict[str, list[Dyrektywa]] = field(default_factory=dict)
    bledy: list[str] = field(default_factory=list)


def _tokeny_wiersza(wiersz: str) -> list[str]:
    tokeny: list[str] = []
    i, dlugosc = 0, len(wiersz)
    while i < dlugosc:
        znak = wiersz[i]
        if znak.isspace():
            i += 1
        elif znak == "#":
            break
        elif znak in "\"`":
            koniec, tekst = znak, []
            i += 1
            while i < dlugosc and wiersz[i] != koniec:
                if koniec == '"' and wiersz[i] == "\\" and i + 1 < dlugosc:
                    i += 1
                tekst.append(wiersz[i])
                i += 1
            i += 1
            tokeny.append("".join(tekst))
        else:
            poczatek = i
            while i < dlugosc and not wiersz[i].isspace():
                i += 1
            tokeny.append(wiersz[poczatek:i])
    return tokeny


def _zamyka_dokument(wiersz: str, znacznik: str) -> bool:
    """Znacznik końca dokumentu wbudowanego stoi na początku wiersza; po nim mogą być jeszcze argumenty (`HTML 401`)."""
    tekst = wiersz.strip()
    return tekst == znacznik or tekst.startswith(znacznik + " ")


def _wiersze_tokenow(tekst: str) -> list[list[str]]:
    """Tokeny wierszy konfiguracji; treść dokumentu wbudowanego jest pomijana, bo nie zawiera dyrektyw."""
    wynik: list[list[str]] = []
    wiersze = tekst.splitlines()
    i = 0
    while i < len(wiersze):
        tokeny = _tokeny_wiersza(wiersze[i])
        i += 1
        znacznik = next((t[2:] for t in tokeny if t.startswith("<<") and len(t) > 2), None)
        if znacznik is not None:
            while i < len(wiersze) and not _zamyka_dokument(wiersze[i], znacznik):
                i += 1
            if i < len(wiersze):
                tokeny.extend(_tokeny_wiersza(wiersze[i].strip()[len(znacznik):]))
            i += 1
        if tokeny:
            wynik.append(tokeny)
    return wynik


def _blok(wiersze: list[list[str]], i: int) -> tuple[list[Dyrektywa], int]:
    """Dyrektywy do zamykającej klamry; zwraca je i numer wiersza po klamrze."""
    wynik: list[Dyrektywa] = []
    while i < len(wiersze):
        tokeny = wiersze[i]
        i += 1
        if tokeny == ["}"]:
            return wynik, i
        if tokeny[-1] == "{":
            glowa = tokeny[:-1]
            podrzedne, i = _blok(wiersze, i)
            wynik.append(Dyrektywa(glowa[0] if glowa else "", glowa[1:], podrzedne))
        else:
            wynik.append(Dyrektywa(tokeny[0], tokeny[1:]))
    return wynik, i


def _adresy_witryny(glowa: list[str]) -> list[str]:
    return [a for token in glowa for a in token.split(",") if a]


def _wczytaj_plik(sciezka: Path, wynik: Konfiguracja, glebokosc: int) -> None:
    try:
        if sciezka.stat().st_size > MAKS_ROZMIAR_PLIKU_B:
            wynik.bledy.append(f"{sciezka}: plik jest zbyt duży")
            return
        tekst = sciezka.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as blad:
        wynik.bledy.append(f"{sciezka}: {getattr(blad, 'strerror', None) or blad}")
        return
    wiersze = _wiersze_tokenow(tekst)
    i = 0
    while i < len(wiersze):
        tokeny = wiersze[i]
        i += 1
        # Lista adresów witryny w kilku wierszach (`a.example.com,` / `b.example.com {`): w Caddy każdy wiersz oprócz ostatniego kończy się
        # przecinkiem, więc tokeny kolejnych wierszy dokleja się aż do wiersza bez końcowego przecinka (zwykle ten z klamrą otwierającą).
        while tokeny[-1].endswith(",") and i < len(wiersze):
            tokeny = tokeny + wiersze[i]
            i += 1
        if tokeny[-1] == "{":
            glowa = tokeny[:-1]
            dyrektywy, i = _blok(wiersze, i)
            if not glowa:
                continue
            if glowa[0].startswith("(") and glowa[0].endswith(")"):
                wynik.fragmenty[glowa[0][1:-1]] = dyrektywy
            else:
                wynik.witryny.append(Witryna(_adresy_witryny(glowa), dyrektywy, str(sciezka)))
        elif tokeny[0] == "import" and len(tokeny) > 1 and glebokosc < MAKS_GLEBOKOSC_IMPORTU:
            wzorzec = tokeny[1] if tokeny[1].startswith("/") else str(sciezka.parent / tokeny[1])
            for plik in sorted(glob.glob(wzorzec)):
                if Path(plik).is_file():
                    _wczytaj_plik(Path(plik), wynik, glebokosc + 1)


def wczytaj(glowne: list[Path]) -> Konfiguracja:
    """Witryny i fragmenty z podanych plików głównych (i ich importów); brak pliku jest zapisany w `bledy`."""
    wynik = Konfiguracja()
    for plik in glowne:
        _wczytaj_plik(plik, wynik, 0)
    return wynik


def dyrektywy_pierwszego_poziomu(dyrektywy: list[Dyrektywa], fragmenty: dict[str, list[Dyrektywa]], glebokosc: int = 0) -> list[Dyrektywa]:
    """Dyrektywy witryny z rozwiniętymi importami fragmentów (argumenty `{args[n]}` podstawiane w nazwach i argumentach)."""
    wynik: list[Dyrektywa] = []
    for d in dyrektywy:
        if d.nazwa == "import" and d.argumenty and d.argumenty[0] in fragmenty and glebokosc < MAKS_GLEBOKOSC_IMPORTU:
            argumenty = d.argumenty[1:]
            for wewnetrzna in dyrektywy_pierwszego_poziomu(fragmenty[d.argumenty[0]], fragmenty, glebokosc + 1):
                wynik.append(Dyrektywa(wewnetrzna.nazwa, [_podstaw(a, argumenty) for a in wewnetrzna.argumenty], wewnetrzna.podrzedne))
        else:
            wynik.append(d)
    return wynik


def _podstaw(tekst: str, argumenty: list[str]) -> str:
    for numer, wartosc in enumerate(argumenty):
        tekst = tekst.replace(f"{{args[{numer}]}}", wartosc)
    return tekst
