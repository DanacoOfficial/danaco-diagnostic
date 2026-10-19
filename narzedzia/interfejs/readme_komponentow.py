#!/usr/bin/python3
"""Części zmienne README komponentów interfejsu, generowane z kodu i z manifestu: kto importuje komponent, co eksportuje i wykaz po grupach.

Użycie (z korzenia repozytorium):
  python3 narzedzia/interfejs/readme_komponentow.py             zapisuje bloki w README komponentów i wykaz w komponenty/README.md
  python3 narzedzia/interfejs/readme_komponentow.py --sprawdz   tylko porównuje (kod wyjścia 1, gdy któryś README jest nieaktualny)
  python3 narzedzia/interfejs/readme_komponentow.py --bloki     tylko README komponentów      --wykaz   tylko komponenty/README.md
  python3 narzedzia/interfejs/readme_komponentow.py --importy   wypisuje importy interfejsu jako treść pliku testy/architektura/importy-interfejsu.json
  python3 narzedzia/interfejs/readme_komponentow.py --wprowadz  jednorazowo zamienia ręczne punkty „Moduły importujące” i „Publiczny interfejs”
                                                                w README komponentów na bloki ze znacznikami (stary tekst wypisuje do przeglądu)

Bloki leżą w sekcji „Kto korzysta” README komponentu, który ma własny moduł JavaScript:
  <!-- generowane: importujace -->   moduły, które importują komponent (z modułów wspólnych: ścieżka pliku, z komponentów: nazwa komponentu),
  <!-- koniec -->                    oraz pakiet na żądanie, jeśli komponent do niego należy (manifest › pakiety_na_zadanie);
  <!-- generowane: interfejs -->     eksporty wszystkich modułów komponentu: sygnatura i pierwsze zdanie komentarza bezpośrednio nad eksportem.
  <!-- koniec -->
W `komponenty/README.md` blok <!-- generowane: wykaz --> … <!-- koniec --> zawiera tabele komponentów po grupach z pola `grupa` manifestu; rola komponentu
to pierwsze zdanie sekcji „Cel” jego README. Resztę README (Cel, Dane, Punkty styku, Wykaz plików) pisze człowiek; test
`testy/jednostkowe/interfejs/test_readme_komponentow.py` pilnuje aktualności bloków, a graf importów służy też testowi `testy/architektura/test_importy_interfejsu.py`.

Ograniczenia czytnika ES: bierze pod uwagę instrukcje `import`/`export` zaczynające się na początku wiersza (jak w kodzie szablonu, który składa
`interfejs/skladanie.py`), bez importów dynamicznych.
"""

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

KORZEN_REPOZYTORIUM = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KORZEN_REPOZYTORIUM / "app"))

from danaco_diagnostic.interfejs import manifest as manifest_interfejsu  # noqa: E402 — pakiet programu leży w app/, poza katalogiem narzędzi

KATALOG_SZABLONU = KORZEN_REPOZYTORIUM / "app" / "szablon"
KONIEC = "<!-- koniec -->"
POCZATEK_BLOKU = {
    "importujace": "<!-- generowane: importujace -->",
    "interfejs": "<!-- generowane: interfejs -->",
    "wykaz": "<!-- generowane: wykaz -->",
}
SZEROKOSC_WIERSZA = 150
# Moduły wspólne bez wiedzy o komponentach (projekt architektury D.2: dzisiejsze `wspolne/podstawa/`); żaden z nich nie importuje komponentów.
MODULY_WSPOLNE_PODSTAWY = (
    "wspolne/drzewo-dom.js", "wspolne/formatowanie.js", "wspolne/historia-przegladarki.js", "wspolne/oceny.js", "wspolne/opisy.js", "wspolne/stale.js",
    "wspolne/trasy.js", "wspolne/uzgadnianie.js",
)
OPIS_IMPORTOW = (
    "Zamrożony stan importów interfejsu (zapadka testu testy/architektura/test_importy_interfejsu.py, projekt architektury D.2). Sekcje: wspolne_do_komponentow — "
    "moduły wspólne, które importują komponenty; podstawa_do_wspolnych — komponenty grupy podstawa, które importują moduły wspólne spoza podstawy wspólnej; "
    "szkielet_do_domen — komponenty szkieletu, które importują komponenty domenowe; miedzy_domenami — komponenty domenowe, które importują komponenty innej grupy domenowej. "
    "Lista może tylko maleć: nowy import wymaga świadomego wpisu w tym pliku, a znikający import — usunięcia wpisu. "
    "Odtworzenie: python3 narzedzia/interfejs/readme_komponentow.py --importy."
)
MAKS_ZNAKOW_ROLI = 200  # pierwsze zdanie „Cel” trafia do wykazu w komponenty/README.md, więc ma być krótkie
SKROTY = ("np.", "tzn.", "tj.", "m.in.", "itd.", "itp.", "tzw.", "ok.", "godz.", "ang.")
OPISY_GRUP = {
    "podstawa": "Elementy wielokrotnego użytku bez wiedzy o domenie programu; importują tylko moduły wspólne i inne elementy podstawy.",
    "szkielet": "Ramy strony: nagłówek, nawigacja, pulpit, strony serwera i obszaru, okna wspólne, szczegóły elementów i instalacja aplikacji na telefonie.",
    "wlasciciel": "Logowanie i profil właściciela.",
    "serwery": "Dodawanie i usuwanie serwerów Danaco.",
    "obszary": "Obszary serwera z rejestru obszarów oraz alarmy i wspólny układ formularzy zarządzania serwerem.",
    "pliki": "Eksplorator plików serwera, edytor oraz okna właściwości, uprawnień i przywracania z kopii.",
    "terminal": "Terminal w przeglądarce i samouczek poleceń.",
    "asystent": "Asystent AI: panel, pasek na wierzchu, ustawienia i pole wyboru załączników.",
    "poczta": "Ekran „Poczta”.",
    "strony": "Ekran „Strony i usługi firmy”.",
    "odwiedziny": "Ekran „Odwiedziny”.",
    "repozytorium-konfiguracji": "Repozytorium konfiguracji `/<serwer>/danaco-config`: widok, drzewo plików, karty pliku, historia, edycja i wdrożenie.",
    "konfiguracja-code-cli": "Ekran „Danaco Config”: powłoka z kartami (uruchomienia, alarmy, raport, wersje, konfiguracja, instrukcje i polityka, historia zmian, hooki) i ich okna.",
    "narzedzia": "Ekrany z tematu „Narzędzia”: wydania, koszty i limity, zlecenia, konta modelu, dostępy.",
}


class BladGenerowania(ValueError):
    """README nie da się wygenerować: brak znaczników, brak sekcji albo uszkodzony manifest; komunikat po polsku opisuje, co poprawić."""


# ---------------------------------------------------------------- zdania i sekcje README

def sekcja(tekst: str, naglowek: str) -> str | None:
    """Treść sekcji `## <naglowek>` README (bez nagłówka), albo None, gdy sekcji nie ma."""
    dopasowanie = re.search(r"^## " + re.escape(naglowek) + r"\n(.*?)(?=^## |\Z)", tekst, re.DOTALL | re.MULTILINE)
    return dopasowanie.group(1).strip("\n") if dopasowanie else None


def pierwsze_zdanie(tekst: str) -> str:
    """Pierwsze zdanie tekstu: do kropki, po której jest odstęp, poza kodem w apostrofach odwrotnych, cudzysłowem „…” i skrótami (np., tzn.)."""
    tekst = " ".join(tekst.split())
    w_kodzie, w_cudzyslowie = False, 0
    for i, znak in enumerate(tekst):
        if znak == "`":
            w_kodzie = not w_kodzie
        elif w_kodzie:
            continue
        elif znak == "„":
            w_cudzyslowie += 1
        elif znak == "”":
            w_cudzyslowie = max(0, w_cudzyslowie - 1)
        elif znak == "." and not w_cudzyslowie and (i + 1 == len(tekst) or tekst[i + 1] == " "):
            poczatek = tekst[:i + 1]
            if not poczatek.endswith(SKROTY) and not re.search(r"(?:^|\s)\d+\.$", poczatek):
                return poczatek
    return tekst


def cel_komponentu(readme: str) -> str | None:
    """Rola komponentu w wykazie: pierwsze zdanie sekcji „Cel” jego README (None, gdy sekcji nie ma albo jest pusta)."""
    cel = sekcja(readme, "Cel")
    return pierwsze_zdanie(cel) if cel and cel.strip() else None


def zawin(tekst: str, wciecie: str = "  ") -> list[str]:
    """Zawija wiersz listy na granicach przecinków i spacji (kontynuacja z wcięciem); Markdown składa to z powrotem w jeden akapit."""
    wiersze: list[str] = []
    biezacy = ""
    for slowo in tekst.split(" "):
        probny = f"{biezacy} {slowo}" if biezacy else slowo
        if len(probny) > SZEROKOSC_WIERSZA and biezacy:
            wiersze.append(biezacy)
            biezacy = wciecie + slowo
        else:
            biezacy = probny
    wiersze.append(biezacy)
    return wiersze


# ---------------------------------------------------------------- czytnik modułów ES

@dataclass(frozen=True)
class Eksport:
    nazwa: str
    sygnatura: str
    opis: str = ""


WZOR_IMPORTU = re.compile(r"""^import\s+(?:[^"';]*?\bfrom\s+)?["']([^"']+)["']""", re.MULTILINE)
WZOR_EKSPORTU = re.compile(r"^export\s+(?:(async)\s+)?(function\*?|const|let|class)\s+([A-Za-z_$][\w$]*)", re.MULTILINE)
WZOR_EKSPORTU_LISTY = re.compile(r"^export\s*\{([^}]*)\}", re.MULTILINE)


def importy_modulu(tekst: str) -> list[str]:
    """Specyfikatory z instrukcji `import … from "…"` i `import "…"` (kolejność z pliku)."""
    return WZOR_IMPORTU.findall(tekst)


def _nawias_zamykajacy(tekst: str, poczatek: int) -> int:
    """Indeks `)` zamykającego nawias otwarty w `poczatek`; napisy w apostrofach, cudzysłowach i grawisach są pomijane."""
    glebokosc, i = 0, poczatek
    while i < len(tekst):
        znak = tekst[i]
        if znak in "\"'`":
            i += 1
            while i < len(tekst) and tekst[i] != znak:
                i += 2 if tekst[i] == "\\" else 1
        elif znak == "(":
            glebokosc += 1
        elif znak == ")":
            glebokosc -= 1
            if glebokosc == 0:
                return i
        i += 1
    raise BladGenerowania("niedomknięty nawias w liście parametrów eksportu")


def _opis_nad(wiersze: list[str], numer: int) -> str:
    """Pierwsze zdanie komentarza stojącego bezpośrednio nad wierszem `numer` (bez pustego wiersza pomiędzy); pusty tekst, gdy go nie ma."""
    j = numer - 1
    if j < 0:
        return ""
    ostatni = wiersze[j].strip()
    if ostatni.endswith("*/"):
        k = j
        while k > 0 and "/*" not in wiersze[k]:
            k -= 1
        surowy = " ".join(wiersze[k:j + 1])
    elif ostatni.startswith("//"):
        k = j
        while k > 0 and wiersze[k - 1].strip().startswith("//"):
            k -= 1
        surowy = " ".join(wiersze[k:j + 1])
    else:
        return ""
    if re.search(r"-{3,}|={3,}", surowy):  # nagłówek sekcji pliku opisuje grupę funkcji, nie eksport pod nim
        return ""
    surowy = re.sub(r"/\*+|\*+/", " ", surowy)
    surowy = re.sub(r"(?:^|\s)//+", " ", surowy)
    surowy = re.sub(r"(?:^|\s)\*+(?=\s)", " ", surowy)
    surowy = " ".join(surowy.split())
    return pierwsze_zdanie(surowy) if surowy else ""


def eksporty_modulu(tekst: str) -> list[Eksport]:
    """Eksporty najwyższego poziomu modułu: funkcje (z listą parametrów), stałe (strzałkowe jako funkcje), klasy i listy `export { … }`."""
    wiersze = tekst.split("\n")
    wynik: list[Eksport] = []
    for dopasowanie in WZOR_EKSPORTU.finditer(tekst):
        asynchroniczna, rodzaj, nazwa = dopasowanie.groups()
        numer = tekst.count("\n", 0, dopasowanie.start())
        koniec = dopasowanie.end()
        sygnatura = nazwa
        if rodzaj.startswith("function"):
            nawias = tekst.find("(", koniec)
            sygnatura = nazwa + "(" + " ".join(tekst[nawias + 1:_nawias_zamykajacy(tekst, nawias)].split()) + ")"
        elif rodzaj == "class":
            sygnatura = f"class {nazwa}"
        else:
            strzalka = re.match(r"\s*=\s*(?:async\s+)?(\(|[A-Za-z_$][\w$]*\s*=>|function\b)", tekst[koniec:])
            if strzalka and strzalka.group(1) == "(":
                nawias = koniec + strzalka.end() - 1
                zamkniecie = _nawias_zamykajacy(tekst, nawias)
                if re.match(r"\s*=>", tekst[zamkniecie + 1:]):
                    sygnatura = nazwa + "(" + " ".join(tekst[nawias + 1:zamkniecie].split()) + ")"
        if asynchroniczna and sygnatura != nazwa:
            sygnatura = "async " + sygnatura
        wynik.append(Eksport(nazwa, sygnatura, _opis_nad(wiersze, numer)))
    for dopasowanie in WZOR_EKSPORTU_LISTY.finditer(tekst):
        numer = tekst.count("\n", 0, dopasowanie.start())
        for wpis in dopasowanie.group(1).split(","):
            nazwa = wpis.split(" as ")[-1].strip()
            if nazwa:
                wynik.append(Eksport(nazwa, nazwa, _opis_nad(wiersze, numer)))
    return wynik


# ---------------------------------------------------------------- graf importów szablonu

@dataclass
class Graf:
    """Moduły ES szablonu: ścieżki względem `szablon/` (z ukośnikami `/`), ich importy rozwiązane do ścieżek i eksporty."""

    importy: dict[str, list[str]] = field(default_factory=dict)
    eksporty: dict[str, list[Eksport]] = field(default_factory=dict)


def zbuduj_graf(korzen: Path) -> Graf:
    """Czyta moduły komponentów (`komponenty/**/*.js`) i wspólne (`wspolne/*.js`); import spoza tych katalogów albo do nieistniejącego pliku jest pomijany."""
    graf = Graf()
    pliki = sorted([*(korzen / "komponenty").rglob("*.js"), *(korzen / "wspolne").glob("*.js")])
    znane = {p.relative_to(korzen).as_posix() for p in pliki}
    for plik in pliki:
        wzgledna = plik.relative_to(korzen).as_posix()
        tekst = plik.read_text(encoding="utf-8")
        cele = []
        for specyfikator in importy_modulu(tekst):
            if specyfikator.startswith("."):
                cel = os.path.normpath(os.path.join(os.path.dirname(wzgledna), specyfikator)).replace(os.sep, "/")
                if cel in znane:
                    cele.append(cel)
        graf.importy[wzgledna] = cele
        graf.eksporty[wzgledna] = eksporty_modulu(tekst)
    return graf


def wlasciciel_pliku(sciezka: str, katalogi: dict[str, str]) -> str:
    """Etykieta właściciela modułu: `wspolne/<plik>` dla modułów wspólnych, a dla komponentu — jego nazwa (katalog komponentu zawiera plik)."""
    if sciezka.startswith("wspolne/"):
        return sciezka
    for katalog, nazwa in katalogi.items():
        if sciezka.startswith(katalog + "/"):
            return nazwa
    raise BladGenerowania(f"Moduł {sciezka} nie należy ani do komponentu, ani do modułów wspólnych.")


def importerzy_komponentow(graf: Graf, katalogi: dict[str, str]) -> dict[str, list[str]]:
    """Komponent → kto go importuje: `wspolne/<plik>.js` albo nazwa innego komponentu (każdy raz; własne pliki komponentu pominięte)."""
    wynik: dict[str, set[str]] = {nazwa: set() for nazwa in katalogi.values()}
    for zrodlo, cele in graf.importy.items():
        importujacy = wlasciciel_pliku(zrodlo, katalogi)
        for cel in cele:
            wlasciciel = wlasciciel_pliku(cel, katalogi)
            if not wlasciciel.startswith("wspolne/") and wlasciciel != importujacy:
                wynik[wlasciciel].add(importujacy)
    return {nazwa: sorted(zbior, key=lambda w: (not w.startswith("wspolne/"), w)) for nazwa, zbior in wynik.items()}


def importy_wspolnych_do_komponentow(graf: Graf, katalogi: dict[str, str]) -> dict[str, list[str]]:
    """Moduł wspólny (`wspolne/<plik>.js`) → komponenty, które importuje (alfabetycznie); moduły bez takich importów są pominięte."""
    wynik: dict[str, set[str]] = {}
    for zrodlo, cele in sorted(graf.importy.items()):
        if zrodlo.startswith("wspolne/"):
            for cel in cele:
                wlasciciel = wlasciciel_pliku(cel, katalogi)
                if not wlasciciel.startswith("wspolne/"):
                    wynik.setdefault(zrodlo, set()).add(wlasciciel)
    return {zrodlo: sorted(zbior) for zrodlo, zbior in wynik.items()}


def importy_miedzy_komponentami(graf: Graf, katalogi: dict[str, str]) -> dict[str, list[str]]:
    """Komponent → inne komponenty, które importuje (alfabetycznie); komponenty bez takich importów są pominięte."""
    wynik: dict[str, set[str]] = {}
    for zrodlo, cele in sorted(graf.importy.items()):
        if zrodlo.startswith("wspolne/"):
            continue
        importujacy = wlasciciel_pliku(zrodlo, katalogi)
        for cel in cele:
            wlasciciel = wlasciciel_pliku(cel, katalogi)
            if not wlasciciel.startswith("wspolne/") and wlasciciel != importujacy:
                wynik.setdefault(importujacy, set()).add(wlasciciel)
    return {zrodlo: sorted(zbior) for zrodlo, zbior in sorted(wynik.items())}


def importy_komponentow_do_wspolnych(graf: Graf, katalogi: dict[str, str]) -> dict[str, list[str]]:
    """Komponent → moduły wspólne, które importuje (alfabetycznie, jako `wspolne/<plik>.js`)."""
    wynik: dict[str, set[str]] = {}
    for zrodlo, cele in sorted(graf.importy.items()):
        if zrodlo.startswith("wspolne/"):
            continue
        importujacy = wlasciciel_pliku(zrodlo, katalogi)
        for cel in cele:
            if cel.startswith("wspolne/"):
                wynik.setdefault(importujacy, set()).add(cel)
    return {zrodlo: sorted(zbior) for zrodlo, zbior in sorted(wynik.items())}


def importy_interfejsu(korzen: Path) -> dict:
    """Importy interfejsu w postaci zamrażanej w `testy/architektura/importy-interfejsu.json` (sekcje opisane w `OPIS_IMPORTOW`)."""
    rozwiazany = manifest_interfejsu.rozwiaz(korzen)
    katalogi = katalogi_komponentow(korzen, rozwiazany)
    graf = zbuduj_graf(korzen)
    grupa = rozwiazany.manifest.grupa
    domenowe = {grupa_ for grupa_ in manifest_interfejsu.GRUPY if grupa_ not in ("podstawa", "szkielet")}
    z_komponentow = importy_miedzy_komponentami(graf, katalogi)
    do_wspolnych = importy_komponentow_do_wspolnych(graf, katalogi)
    return {
        "opis": OPIS_IMPORTOW,
        "wspolne_do_komponentow": importy_wspolnych_do_komponentow(graf, katalogi),
        "podstawa_do_wspolnych": {z: lista for z, lista in ((z, [m for m in moduly if m not in MODULY_WSPOLNE_PODSTAWY]) for z, moduly in do_wspolnych.items() if grupa[z] == "podstawa") if lista},
        "szkielet_do_domen": {z: lista for z, lista in ((z, [c for c in cele if grupa[c] in domenowe]) for z, cele in z_komponentow.items() if grupa[z] == "szkielet") if lista},
        "miedzy_domenami": {z: lista for z, lista in ((z, [c for c in cele if grupa[c] in domenowe and grupa[c] != grupa[z]]) for z, cele in z_komponentow.items() if grupa[z] in domenowe) if lista},
    }


# ---------------------------------------------------------------- bloki README

def blok_importujacych(importerzy: list[str], pakiet: str | None) -> list[str]:
    """Wiersze bloku „Moduły importujące” (z punktem o pakiecie na żądanie, gdy komponent do niego należy)."""
    if importerzy:
        wiersze = zawin("- Moduły importujące: " + ", ".join(f"`{i}`" if i.startswith("wspolne/") else f"`komponenty/{i}`" for i in importerzy) + ".")
    else:
        wiersze = ["- Moduły importujące: żaden."]
    if pakiet:
        wiersze += zawin(f"- Pakiet na żądanie: `{pakiet}` (`GET /api/pakiet?nazwa={pakiet}`) — kod komponentu nie jest częścią strony głównej.")
    return wiersze


def blok_interfejsu(eksporty_wg_plikow: dict[str, list[Eksport]]) -> list[str]:
    """Wiersze bloku „Publiczny interfejs”: sygnatura każdego eksportu i pierwsze zdanie komentarza nad nim; przy kilku modułach z eksportami
    lista jest dwupoziomowa (nazwa pliku, pod nią eksporty)."""
    z_eksportami = {plik: lista for plik, lista in eksporty_wg_plikow.items() if lista}
    if not z_eksportami:
        return ["- Publiczny interfejs (eksporty): brak — moduł niczego nie eksportuje."]
    wiersze = ["- Publiczny interfejs (eksporty):"]
    kilka_plikow = len(z_eksportami) > 1
    wciecie = "    " if kilka_plikow else "  "
    for plik, lista in z_eksportami.items():
        if kilka_plikow:
            wiersze.append(f"  - `{plik}`:")
        for eksport in lista:
            wiersz = f"{wciecie}- `{eksport.sygnatura}`"
            if eksport.opis:
                wiersz += f" — {eksport.opis}"
            wiersze.append(wiersz)
    return wiersze


def wstaw_blok(tekst: str, nazwa: str, wiersze: list[str]) -> str:
    """Zastępuje treść bloku `nazwa` (między jego znacznikiem a `<!-- koniec -->`) podanymi wierszami; brak znacznika to błąd."""
    poczatek = POCZATEK_BLOKU[nazwa]
    wzor = re.compile(re.escape(poczatek) + r"\n(.*?)" + re.escape(KONIEC) + r"\n", re.DOTALL)
    dopasowania = list(wzor.finditer(tekst))
    if len(dopasowania) != 1:
        raise BladGenerowania(f"znacznik {poczatek} … {KONIEC} występuje {len(dopasowania)} razy zamiast raz")
    blok = poczatek + "\n" + "".join(w + "\n" for w in wiersze) + KONIEC + "\n"
    return tekst[:dopasowania[0].start()] + blok + tekst[dopasowania[0].end():]


def wiersze_bloku(tekst: str, nazwa: str) -> list[str] | None:
    """Obecna treść bloku `nazwa` jako wiersze albo None, gdy README nie ma tego bloku."""
    wzor = re.compile(re.escape(POCZATEK_BLOKU[nazwa]) + r"\n(.*?)" + re.escape(KONIEC) + r"\n", re.DOTALL)
    dopasowanie = wzor.search(tekst)
    return dopasowanie.group(1).split("\n")[:-1] if dopasowanie else None


def wprowadz_znaczniki(tekst: str) -> tuple[str, list[str]]:
    """Zamienia ręczne punkty „Moduły importujące” i „Publiczny interfejs (eksporty)” w sekcji „Kto korzysta” na puste bloki ze znacznikami.

    Zwraca nowy tekst i usunięty, ręcznie pisany tekst (do przeglądu: bywa w nim treść wartościowa, której generator nie odtworzy).
    Gdy punktu nie ma, blok trafia na początek sekcji."""
    dopasowanie = re.search(r"^## Kto korzysta\n(.*?)(?=^## |\Z)", tekst, re.DOTALL | re.MULTILINE)
    if not dopasowanie:
        raise BladGenerowania("README nie ma sekcji „Kto korzysta”")
    wiersze = dopasowanie.group(1).split("\n")
    usuniete: list[str] = []
    wynik: list[str] = []
    bloki_wstawione = {nazwa for nazwa in ("importujace", "interfejs") if POCZATEK_BLOKU[nazwa] in dopasowanie.group(1)}  # po wprowadzeniu znaczników nic się nie dubluje
    i = 0
    while i < len(wiersze):
        wiersz = wiersze[i]
        nazwa = "importujace" if wiersz.startswith("- Moduły importujące") else "interfejs" if wiersz.startswith("- Publiczny interfejs") else None
        if nazwa is None:
            wynik.append(wiersz)
            i += 1
            continue
        usuniete.append(wiersz)
        i += 1
        while i < len(wiersze) and wiersze[i].strip() and not wiersze[i].startswith("- ") and not wiersze[i].startswith("<!--"):
            usuniete.append(wiersze[i])
            i += 1
        if nazwa not in bloki_wstawione:
            wynik += [POCZATEK_BLOKU[nazwa], KONIEC]
            bloki_wstawione.add(nazwa)
    brakujace = [n for n in ("importujace", "interfejs") if n not in bloki_wstawione]
    if brakujace:
        wynik = [w for n in brakujace for w in (POCZATEK_BLOKU[n], KONIEC)] + wynik
    return tekst[:dopasowanie.start(1)] + "\n".join(wynik) + tekst[dopasowanie.end(1):], usuniete


# ---------------------------------------------------------------- wykaz po grupach

def wiersz_wykazu(nazwa: str, rola: str) -> str:
    return f"| `{nazwa}/` | {rola.replace('|', chr(92) + '|')} | administrator | tak |"


def wykaz_grup(grupy: dict[str, tuple[str, ...]], role: dict[str, str]) -> list[str]:
    """Wiersze bloku wykazu: tabela komponentów pod nagłówkiem każdej grupy (kolejność grup z `manifest.GRUPY`, komponenty alfabetycznie)."""
    wiersze = ["Generuje je `python3 narzedzia/interfejs/readme_komponentow.py --wykaz` z pola `grupa` manifestu i pierwszego zdania sekcji „Cel” README każdego komponentu; nie edytuj ich ręcznie.", ""]
    for grupa, nazwy in grupy.items():
        wiersze += [f"### {grupa} ({len(nazwy)})", OPISY_GRUP[grupa], "", "| Plik/katalog | Rola | Kto tworzy | Trwały |", "|---|---|---|---|"]
        wiersze += [wiersz_wykazu(nazwa, role[nazwa]) for nazwa in nazwy]
        wiersze.append("")
    return wiersze[:-1]


# ---------------------------------------------------------------- całość

@dataclass
class Plan:
    """Docelowa treść README (ścieżka → tekst) policzona z kodu i manifestu, razem z ostrzeżeniami o brakach."""

    pliki: dict[Path, str] = field(default_factory=dict)
    bledy: list[str] = field(default_factory=list)


def katalogi_komponentow(korzen: Path, rozwiazany: manifest_interfejsu.RozwiazanyManifest) -> dict[str, str]:
    """Katalog komponentu względem `korzen` (z ukośnikami) → nazwa komponentu."""
    return {k.katalog.relative_to(korzen).as_posix(): nazwa for nazwa, k in rozwiazany.komponenty.items()}


def zaplanuj(korzen: Path, bloki: bool = True, wykaz: bool = True) -> Plan:
    """Oblicza docelową treść README komponentów (bloki) i `komponenty/README.md` (wykaz) bez zapisu; braki README i znaczników trafiają do `bledy`."""
    rozwiazany = manifest_interfejsu.rozwiaz(korzen)
    katalogi = katalogi_komponentow(korzen, rozwiazany)
    graf = zbuduj_graf(korzen)
    importerzy = importerzy_komponentow(graf, katalogi)
    pakiet_komponentu = {nazwa: pakiet for pakiet, nazwy in rozwiazany.manifest.pakiety_na_zadanie.items() for nazwa in nazwy}
    plan = Plan()
    role: dict[str, str] = {}
    for nazwa, komponent in sorted(rozwiazany.komponenty.items()):
        sciezka = komponent.katalog / "README.md"
        tekst = sciezka.read_text(encoding="utf-8")
        rola = cel_komponentu(tekst)
        if rola is None:
            plan.bledy.append(f"{sciezka.relative_to(korzen)}: brak sekcji „Cel” z opisem")
            rola = "(brak opisu)"
        elif len(rola) > MAKS_ZNAKOW_ROLI:
            plan.bledy.append(f"{sciezka.relative_to(korzen)}: pierwsze zdanie sekcji „Cel” ma {len(rola)} znaków (najwyżej {MAKS_ZNAKOW_ROLI}); skróć je, resztę zostaw w kolejnych zdaniach")
        role[nazwa] = rola
        moduly = sorted(p.relative_to(korzen).as_posix() for p in komponent.katalog.glob("*.js"))
        if not bloki or not moduly:
            plan.pliki[sciezka] = tekst
            continue
        nowy = tekst
        try:
            nowy = wstaw_blok(nowy, "importujace", blok_importujacych(importerzy[nazwa], pakiet_komponentu.get(nazwa)))
            nowy = wstaw_blok(nowy, "interfejs", blok_interfejsu({Path(m).name: graf.eksporty[m] for m in moduly}))
        except BladGenerowania as blad:
            plan.bledy.append(f"{sciezka.relative_to(korzen)}: {blad}")
        plan.pliki[sciezka] = nowy
    if wykaz:
        sciezka = korzen / "komponenty" / "README.md"
        tekst = sciezka.read_text(encoding="utf-8")
        try:
            plan.pliki[sciezka] = wstaw_blok(tekst, "wykaz", wykaz_grup(rozwiazany.komponenty_w_grupach(), role))
        except BladGenerowania as blad:
            plan.bledy.append(f"{sciezka.relative_to(korzen)}: {blad}")
    return plan


def main(argumenty: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="readme_komponentow.py", description="Bloki zmienne README komponentów interfejsu i wykaz komponentów po grupach.")
    parser.add_argument("--sprawdz", action="store_true", help="tylko porównaj README z wynikiem generatora (kod wyjścia 1 przy różnicy)")
    parser.add_argument("--bloki", action="store_true", help="tylko bloki w README komponentów")
    parser.add_argument("--wykaz", action="store_true", help="tylko wykaz w komponenty/README.md")
    parser.add_argument("--wprowadz", action="store_true", help="jednorazowo zamień ręczne punkty o importerach i eksportach na bloki ze znacznikami")
    parser.add_argument("--importy", action="store_true", help="wypisz importy interfejsu w postaci pliku testy/architektura/importy-interfejsu.json")
    parser.add_argument("--katalog", type=Path, default=KATALOG_SZABLONU, help="katalog szablonu (domyślnie app/szablon)")
    opcje = parser.parse_args(argumenty)
    korzen = opcje.katalog.resolve()
    try:
        if opcje.wprowadz:
            return wprowadz_we_wszystkich(korzen)
        if opcje.importy:
            print(json.dumps(importy_interfejsu(korzen), ensure_ascii=False, indent=2))
            return 0
        wybrano_bloki = opcje.bloki or not opcje.wykaz
        wybrano_wykaz = opcje.wykaz or not opcje.bloki
        plan = zaplanuj(korzen, bloki=wybrano_bloki, wykaz=wybrano_wykaz)
    except (BladGenerowania, manifest_interfejsu.BladManifestu) as blad:
        print(f"Błąd: {blad}", file=sys.stderr)
        return 1
    for blad in plan.bledy:
        print(f"Błąd: {blad}", file=sys.stderr)
    roznice = [sciezka for sciezka, tekst in plan.pliki.items() if sciezka.read_text(encoding="utf-8") != tekst]
    if opcje.sprawdz:
        for sciezka in roznice:
            print(f"{sciezka.relative_to(korzen)} różni się od wyniku generatora: uruchom python3 narzedzia/interfejs/readme_komponentow.py.", file=sys.stderr)
        if not roznice and not plan.bledy:
            print(f"README komponentów zgodne z kodem i manifestem ({len(plan.pliki)} plików).", file=sys.stderr)
        return 1 if roznice or plan.bledy else 0
    for sciezka in roznice:
        sciezka.write_text(plan.pliki[sciezka], encoding="utf-8")
    print(f"Zapisano {len(roznice)} z {len(plan.pliki)} README." if roznice else "README bez zmian.", file=sys.stderr)
    return 1 if plan.bledy else 0


def wprowadz_we_wszystkich(korzen: Path) -> int:
    rozwiazany = manifest_interfejsu.rozwiaz(korzen)
    for nazwa, komponent in sorted(rozwiazany.komponenty.items()):
        if not list(komponent.katalog.glob("*.js")):
            continue
        sciezka = komponent.katalog / "README.md"
        tekst = sciezka.read_text(encoding="utf-8")
        if POCZATEK_BLOKU["importujace"] in tekst and POCZATEK_BLOKU["interfejs"] in tekst:
            continue
        nowy, usuniete = wprowadz_znaczniki(tekst)
        sciezka.write_text(nowy, encoding="utf-8")
        print(f"## {nazwa}: usunięto ręczne punkty")
        for wiersz in usuniete:
            print("   " + wiersz)
    wiersz = "<!-- generowane: wykaz -->\n"
    plik = korzen / "komponenty" / "README.md"
    if wiersz not in plik.read_text(encoding="utf-8"):
        print("Uwaga: komponenty/README.md nie ma znacznika <!-- generowane: wykaz --> … <!-- koniec --> w sekcji „Wykaz” (dodaj ręcznie).", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
