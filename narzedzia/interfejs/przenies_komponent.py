#!/usr/bin/python3
"""Zmiana nazwy komponentu interfejsu: katalog, pliki, przedrostek klas i identyfikatorów, wpisy manifestu, importy, selektory testów.

Użycie (z korzenia repozytorium):
  python3 narzedzia/interfejs/przenies_komponent.py --z config-liczniki --na liczniki [--przedrostek-klas liczniki]
      [--plik-dodatkowy wspolne/config-widok-dane.js=wspolne/widok-dane.js] [--zakres app/szablon --zakres app/testy/przegladarka/danaco-config.cjs]
      [--sucho] [--bez-git]

Co robi (jeden komponent na jedno uruchomienie, jeden commit na uruchomienie):
1. `git mv komponenty/<z>/ komponenty/<na>/` i `git mv` każdego pliku katalogu, którego nazwa zaczyna się od `<z>` (`<z>.css` → `<na>.css`,
   `<z>-ladowanie.js` → `<na>-ladowanie.js`); komponent musi leżeć w układzie płaskim, a nowa nazwa nie może być zajęta.
2. W plikach tekstowych z zakresu (domyślnie `app/szablon`, `app/testy`, `narzedzia`, `dokumentacja`; `--zakres` zastępuje domyślne ścieżki) zamienia
   nazwę `<z>` na `<na>` (ścieżki plików i katalogów, wpisy `komponent:<z>` w `manifest.json` i `kaskada.json`, importy, README) oraz przedrostek
   `<z>-` klas CSS i identyfikatorów na `<przedrostek-klas>-` (domyślnie `<na>-`: klasy komponentu zaczynają się od jego nazwy). Zamiana dotyczy
   całych nazw: poprzedzonych znakiem innym niż litera, cyfra, `_` i `-`, a następujący po niej znak nie może być literą, cyfrą ani `_`.
3. `--plik-dodatkowy STARA=NOWA` przenosi plik spoza katalogu komponentu (ścieżka względem `app/szablon`) i zamienia jego nazwę bez rozszerzenia
   w zakresie; zamiana ta poprzedza zamianę nazwy komponentu, więc `config-widok-dane` staje się `widok-dane`, a nie `widok-data`.
4. Ostrzega o tym, czego nie przepisuje sama: pozostałościach nazwy w zapisie `camelCase`, `PascalCase`, `snake_case` i `UPPER_CASE`
   (nazwy funkcji, stałych i modułów Pythona — decyzja człowieka) oraz o zbiegu nowego identyfikatora z już istniejącym (np. `id`
   o tej samej treści co nowa klasa).

`--sucho` pokazuje zmiany bez zapisu, `--bez-git` zamiast `git mv` przenosi pliki zwykłą operacją na plikach (testy, kopie bez repozytorium).
Kod wyjścia: 0 wykonano (także z ostrzeżeniami), 1 błąd użycia albo stanu drzewa.
"""

import argparse
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

KORZEN_REPOZYTORIUM = Path(__file__).resolve().parents[2]
KATALOG_SZABLONU = Path("app") / "szablon"
DOMYSLNY_ZAKRES = ("app/szablon", "app/testy", "narzedzia", "dokumentacja")
ROZSZERZENIA_TEKSTOWE = frozenset({".js", ".mjs", ".cjs", ".css", ".html", ".json", ".py", ".md", ".tsv", ".txt", ".sh"})
# Katalogi i pliki, których zamiana nie dotyczy: zależności, cache, cudze źródła (edytor, terminal) i zamrożona historia prac.
POMIJANE_CZESCI = frozenset({"__pycache__", "node_modules", ".git", "zrodlo"})
POMIJANE_PLIKI = frozenset({"dziennik-rozbudowy.md"})
WZOR_NAZWY = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")


class BladPrzenoszenia(ValueError):
    """Zmiana nazwy nie może się odbyć: zły stan drzewa albo zły argument; komunikat po polsku opisuje, co poprawić."""


@dataclass
class Wynik:
    przeniesione: list[tuple[str, str]] = field(default_factory=list)
    zamiany: dict[str, int] = field(default_factory=dict)
    ostrzezenia: list[str] = field(default_factory=list)


def granica_nazwy(nazwa: str) -> re.Pattern[str]:
    """Wzorzec całej nazwy `nazwa` (z ewentualnym ciągiem `-…` po niej): bez liter, cyfr, `_` i `-` z lewej, bez liter, cyfr i `_` z prawej."""
    return re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(nazwa) + r"(?![A-Za-z0-9_])")


def warianty_zapisu(nazwa: str) -> list[str]:
    """Zapisy nazwy w identyfikatorach: `config-liczniki` → `configLiczniki`, `ConfigLiczniki`, `config_liczniki`, `CONFIG_LICZNIKI`."""
    czesci = nazwa.split("-")
    pascal = "".join(c.capitalize() for c in czesci)
    return [czesci[0] + "".join(c.capitalize() for c in czesci[1:]), pascal, "_".join(czesci), "_".join(czesci).upper()]


def zamien_nazwe(tekst: str, stara: str, nowa: str) -> tuple[str, int]:
    """Zamienia całe wystąpienia nazwy (patrz `granica_nazwy`); zwraca nowy tekst i liczbę zamian."""
    return granica_nazwy(stara).subn(nowa, tekst)


def pliki_zakresu(korzen: Path, zakres: list[str], pomijaj_brakujace: bool = False) -> list[Path]:
    """Pliki tekstowe z podanych ścieżek (plik albo katalog względem korzenia), bez katalogów i plików z listy pomijanych; porządek stały.
    Brakująca ścieżka jest błędem, chyba że to domyślny zakres (`pomijaj_brakujace`): nie każde repozytorium ma wszystkie jego katalogi."""
    wynik: list[Path] = []
    for wpis in zakres:
        sciezka = korzen / wpis
        if sciezka.is_file():
            kandydaci = [sciezka]
        elif sciezka.is_dir():
            kandydaci = sorted(p for p in sciezka.rglob("*") if p.is_file())
        elif pomijaj_brakujace:
            continue
        else:
            raise BladPrzenoszenia(f"Zakres „{wpis}” nie istnieje w {korzen}.")
        for plik in kandydaci:
            wzgledna = plik.relative_to(korzen)
            if plik.suffix in ROZSZERZENIA_TEKSTOWE and not (POMIJANE_CZESCI & set(wzgledna.parts)) and plik.name not in POMIJANE_PLIKI:
                wynik.append(plik)
    return list(dict.fromkeys(wynik))


def git_mv(korzen: Path, zrodlo: Path, cel: Path, uzyj_gita: bool) -> None:
    if uzyj_gita:
        try:
            subprocess.run(["git", "-C", str(korzen), "mv", str(zrodlo.relative_to(korzen)), str(cel.relative_to(korzen))], check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as blad:
            raise BladPrzenoszenia(f"git mv {zrodlo.relative_to(korzen)} → {cel.relative_to(korzen)} nie powiodło się: {blad.stderr.strip()}") from None
    else:
        cel.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(zrodlo), str(cel))


def sprawdz_argumenty(korzen: Path, stara: str, nowa: str, przedrostek: str) -> Path:
    for etykieta, wartosc in (("--z", stara), ("--na", nowa), ("--przedrostek-klas", przedrostek)):
        if not WZOR_NAZWY.fullmatch(wartosc):
            raise BladPrzenoszenia(f"{etykieta} „{wartosc}” nie jest nazwą komponentu (małe litery, cyfry i myślniki, np. konta-modelu).")
    if stara == nowa:
        raise BladPrzenoszenia("Stara i nowa nazwa komponentu są takie same.")
    katalog = korzen / KATALOG_SZABLONU / "komponenty"
    if not (katalog / stara).is_dir():
        raise BladPrzenoszenia(f"Nie ma komponentu „{stara}” w układzie płaskim ({katalog / stara}); przegrupowane katalogi obsłuży osobne narzędzie.")
    if (katalog / nowa).exists():
        raise BladPrzenoszenia(f"Nazwa „{nowa}” jest już zajęta: {katalog / nowa}.")
    return katalog


def nazwy_z_przedrostkiem(tekst: str, przedrostek: str) -> set[str]:
    """Nazwy zaczynające się od `przedrostek-` (klasy, identyfikatory, klucze) znalezione w tekście."""
    return set(re.findall(r"(?<![A-Za-z0-9_-])" + re.escape(przedrostek) + r"-[A-Za-z0-9_-]*[A-Za-z0-9_]", tekst))


def przenies_komponent(korzen: Path, stara: str, nowa: str, przedrostek: str | None = None, zakres: list[str] | None = None,
                       pliki_dodatkowe: dict[str, str] | None = None, sucho: bool = False, uzyj_gita: bool = True) -> Wynik:
    """Wykonuje zmianę nazwy komponentu `stara` → `nowa` (opis kroków w docstringu modułu); `sucho` nic nie zapisuje."""
    przedrostek = przedrostek or nowa
    katalog = sprawdz_argumenty(korzen, stara, nowa, przedrostek)
    pliki_dodatkowe = pliki_dodatkowe or {}
    wynik = Wynik()
    szablon = korzen / KATALOG_SZABLONU
    for z_pliku, na_plik in pliki_dodatkowe.items():
        if not (szablon / z_pliku).is_file():
            raise BladPrzenoszenia(f"Plik dodatkowy {szablon / z_pliku} nie istnieje.")
        if (szablon / na_plik).exists():
            raise BladPrzenoszenia(f"Plik docelowy {szablon / na_plik} już istnieje.")

    pliki_katalogu = sorted(p for p in (katalog / stara).iterdir() if p.is_file())
    ruchy: list[tuple[Path, Path]] = [(katalog / stara, katalog / nowa)]
    for plik in pliki_katalogu:
        if plik.name == stara or plik.name.startswith(stara + ".") or plik.name.startswith(stara + "-"):
            ruchy.append((katalog / nowa / plik.name, katalog / nowa / (nowa + plik.name[len(stara):])))
    ruchy += [(szablon / z_pliku, szablon / na_plik) for z_pliku, na_plik in pliki_dodatkowe.items()]
    wynik.przeniesione = [(str(z.relative_to(korzen)), str(na.relative_to(korzen))) for z, na in ruchy]

    wpisy_zakresu = list(zakres) if zakres else list(DOMYSLNY_ZAKRES)
    pliki_zakresu(korzen, wpisy_zakresu, pomijaj_brakujace=not zakres)  # zły zakres to błąd przed pierwszym przeniesieniem
    if not sucho:
        for zrodlo, cel in ruchy:
            git_mv(korzen, zrodlo, cel, uzyj_gita)
    pliki = pliki_zakresu(korzen, wpisy_zakresu, pomijaj_brakujace=not zakres)

    teksty = {plik: plik.read_text(encoding="utf-8") for plik in pliki}
    istniejace = set().union(*(nazwy_z_przedrostkiem(tekst, przedrostek) for tekst in teksty.values()))
    pochodne = {przedrostek + nazwa[len(stara):] for tekst in teksty.values() for nazwa in nazwy_z_przedrostkiem(tekst, stara)}
    zamienniki = [(Path(z).stem, Path(na).stem) for z, na in pliki_dodatkowe.items()]
    for plik, tekst in teksty.items():
        licznik = 0
        nowy = tekst
        for stary_trzon, nowy_trzon in zamienniki:
            nowy, n = zamien_nazwe(nowy, stary_trzon, nowy_trzon)
            licznik += n
        nowy, n = zamien_nazwe_komponentu(nowy, stara, nowa, przedrostek)
        licznik += n
        if nowy != tekst:
            wynik.zamiany[str(plik.relative_to(korzen))] = licznik
            if not sucho:
                plik.write_text(nowy, encoding="utf-8")

    wynik.ostrzezenia += pozostalosci(pliki, stara)
    zbiegi = sorted(pochodne & istniejace)
    if zbiegi:
        wynik.ostrzezenia.append("Nowe identyfikatory zbiegają się z istniejącymi (sprawdź, czy to różne rodzaje, np. klasa i id): " + ", ".join(zbiegi))
    poza_zakresem = {str(p.relative_to(korzen)): len(granica_nazwy(stara).findall(p.read_text(encoding="utf-8")))
                     for p in pliki_zakresu(korzen, list(DOMYSLNY_ZAKRES), pomijaj_brakujace=True) if p not in teksty}
    for plik, ile in sorted(poza_zakresem.items()):
        if ile:
            wynik.ostrzezenia.append(f"{plik}: {ile} × „{stara}” poza zakresem zamiany — do przepisania przez właściciela pliku.")
    return wynik


def zamien_nazwe_komponentu(tekst: str, stara: str, nowa: str, przedrostek: str) -> tuple[str, int]:
    """Nazwa komponentu → `nowa` w ścieżkach i nazwach plików (`…/stara/…`, `stara.js`, `stara-ladowanie.css`), a w pozostałych miejscach
    (klasy, identyfikatory, wpisy manifestu, prosa) → `przedrostek`; gdy oba są takie same, to jedna zamiana."""
    if nowa == przedrostek:
        return zamien_nazwe(tekst, stara, nowa)
    laczna = 0
    wzor_sciezki = re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(stara) + r"(?=/|(?:-[a-z0-9-]+)?\.(?:css|js|html|md)\b)")
    tekst, n = wzor_sciezki.subn(nowa, tekst)
    laczna += n
    tekst, n = zamien_nazwe(tekst, stara, przedrostek)
    return tekst, laczna + n


def pozostalosci(pliki: list[Path], stara: str) -> list[str]:
    """Wystąpienia nazwy w zapisie innym niż z myślnikami (kod funkcji i modułów); pliki są czytane ponownie, po zamianie."""
    wzory = [re.compile(r"(?<![A-Za-z0-9])" + re.escape(w) + r"(?![a-z0-9])") for w in warianty_zapisu(stara)]
    wiadomosci: list[str] = []
    for plik in pliki:
        if not plik.is_file():
            continue
        tekst = plik.read_text(encoding="utf-8")
        trafienia = sorted({m.group(0) for wzor in wzory for m in wzor.finditer(tekst)})
        if trafienia:
            wiadomosci.append(f"{plik.name}: zapis „{', '.join(trafienia)}” zostaje bez zmian, do ręcznej decyzji (nazwy funkcji, stałych albo modułów).")
    return wiadomosci


def parsuj_pliki_dodatkowe(wpisy: list[str]) -> dict[str, str]:
    wynik: dict[str, str] = {}
    for wpis in wpisy:
        if wpis.count("=") != 1:
            raise BladPrzenoszenia(f"--plik-dodatkowy „{wpis}” ma mieć postać STARA=NOWA (ścieżki względem app/szablon).")
        stara, nowa = (c.strip() for c in wpis.split("="))
        wynik[stara] = nowa
    return wynik


def main(argumenty: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="przenies_komponent.py", description="Zmiana nazwy komponentu interfejsu wraz z klasami, importami i selektorami.")
    parser.add_argument("--z", required=True, dest="stara", help="dotychczasowa nazwa komponentu (katalog komponenty/<nazwa>/)")
    parser.add_argument("--na", required=True, dest="nowa", help="nowa nazwa komponentu")
    parser.add_argument("--przedrostek-klas", help="przedrostek klas CSS i identyfikatorów (domyślnie nowa nazwa komponentu)")
    parser.add_argument("--plik-dodatkowy", action="append", default=[], metavar="STARA=NOWA", help="plik spoza katalogu komponentu do przeniesienia (względem app/szablon)")
    parser.add_argument("--zakres", action="append", default=[], help="plik albo katalog (względem korzenia repozytorium) objęty zamianą; można powtarzać")
    parser.add_argument("--korzen", type=Path, default=KORZEN_REPOZYTORIUM, help="korzeń repozytorium (domyślnie to, w którym leży narzędzie)")
    parser.add_argument("--sucho", action="store_true", help="tylko pokaż, co by się zmieniło")
    parser.add_argument("--bez-git", action="store_true", help="przenoś zwykłą operacją na plikach zamiast git mv")
    opcje = parser.parse_args(argumenty)
    try:
        wynik = przenies_komponent(opcje.korzen, opcje.stara, opcje.nowa, opcje.przedrostek_klas, opcje.zakres or None,
                                   parsuj_pliki_dodatkowe(opcje.plik_dodatkowy), opcje.sucho, not opcje.bez_git)
    except BladPrzenoszenia as blad:
        print(f"Błąd: {blad}", file=sys.stderr)
        return 1
    tryb = "Próba (nic nie zapisano)" if opcje.sucho else "Wykonano"
    print(f"{tryb}: komponent {opcje.stara} → {opcje.nowa}.")
    for stara, nowa in wynik.przeniesione:
        print(f"  przeniesiono {stara} → {nowa}")
    for plik, ile in sorted(wynik.zamiany.items()):
        print(f"  zamieniono {ile:4d} × w {plik}")
    for ostrzezenie in wynik.ostrzezenia:
        print(f"  UWAGA: {ostrzezenie}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
