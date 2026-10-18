"""Składanie interfejsu z komponentów w jedną stronę.

Punkt montowania `szablon/index.html` zawiera wyłącznie wpisy montujące: arkusze (`<link rel="stylesheet">`), moduły ES
(`<script type="module" src>`) i kontenery komponentów (`data-komponent`). Kolejność arkuszy i modułów oraz skład pakietów na żądanie
wyznacza `szablon/manifest.json` (`interfejs/manifest.py`); wpisy `<link>` i `<script>` w `index.html` są z niego generowane
(`narzedzia/interfejs/generuj_index.py`) i leżą między znacznikami, które składanie zastępuje jednym `<style>` i jednym skryptem.
Strona musi działać jako pojedynczy plik (otwarty z dysku, z osadzonym stanem i skrótami w polityce treści), a przeglądarka nie wczytuje
modułów ES z adresów `file://`, więc moduły składa się tu w jeden skrypt w kolejności wczytywania, jaką wyznacza specyfikacja ES: przejście
w głąb po importach, wpisy w kolejności z manifestu. Pliki modułów są zwykłymi modułami ES (importy i eksporty), więc działają też wczytane
wprost przez przeglądarkę.
"""

import re
import threading
import time
from pathlib import Path

from . import manifest as manifest_interfejsu

WZORZEC_ARKUSZA = re.compile(r'[ \t]*<link rel="stylesheet" href="([^"]+)">[ \t]*\n?')
WZORZEC_MODULU = re.compile(r'[ \t]*<script type="module" src="([^"]+)"></script>[ \t]*\n?')
# Bloki wpisów generowanych z manifestu (`narzedzia/interfejs/generuj_index.py`); składanie zastępuje cały blok jednym elementem.
WZORZEC_BLOKU_ARKUSZY = re.compile(r"<!-- arkusze: generowane z manifest.json -->\n(.*?)<!-- /arkusze -->\n", re.DOTALL)
WZORZEC_BLOKU_MODULOW = re.compile(r"<!-- moduly: generowane z manifest.json -->\n(.*?)<!-- /moduly -->\n", re.DOTALL)
WZORZEC_KONTENERA = re.compile(r'<(?P<znacznik>[a-z][a-z0-9]*)(?P<atrybuty>(?:\s[^<>]*?)?\sdata-komponent="(?P<nazwa>[a-z0-9-]+)"[^<>]*)></(?P=znacznik)>')
WZORZEC_IMPORTU = re.compile(r'^import\s+(?:\{[^}]*\}\s+from\s+)?"([^"]+)";[ \t]*\n?', re.MULTILINE)
WZORZEC_EKSPORTU = re.compile(r"^export\s+(?=(?:async\s+)?(?:function|const|let|class)\b)", re.MULTILINE)
WZORZEC_POZOSTALOSCI = re.compile(r"^(?:import|export)\b", re.MULTILINE)
WZORZEC_TEKSTU_LUB_KOMENTARZA_CSS = re.compile(r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')|/\*.*?\*/', re.DOTALL)
WZORZEC_WCIECIA_CSS = re.compile(r"^[ \t]+|[ \t]+$", re.MULTILINE)
WZORZEC_PUSTYCH_WIERSZY = re.compile(r"\n{2,}")
WZORZEC_STANU = re.compile(r'<script id="stan-poczatkowy" type="application/json">')
ZNACZNIK_STANU = '<script id="stan-poczatkowy" type="application/json">null</script>\n'
KATALOG_KOMPONENTOW = "komponenty"
PLIKI_INTERFEJSU = {".html", ".css", ".js"}
KATALOGI_POZA_INTERFEJSEM = {"edytor", "terminal", "aplikacja", "zasoby"}
# Katalog szablonu tego programu (`app/szablon/`): źródło widoku `PAKIETY_NA_ZADANIE` dla kodu, który nie wskazuje szablonu wprost (trasa `/api/pakiet`, testy).
KATALOG_SZABLONU = Path(__file__).resolve().parents[2] / "szablon"
# Odciski plików interfejsu są liczone najwyżej co tyle sekund: każde `GET /` po upływie pamięci strony i każde `GET /api/pakiet` nie przechodzi drzewa 270 plików.
ODSTEP_ODCISKOW_S = 5.0
WZORZEC_IMPORTU_NAZWANEGO = re.compile(r'^import\s+\{([^}]*)\}\s+from\s+"([^"]+)";', re.MULTILINE)
WZORZEC_NAZWY_EKSPORTU = re.compile(r"^export\s+(?:async\s+)?(?:function\*?|const|let|class)\s+([A-Za-z_$][\w$]*)", re.MULTILINE)

Pakiety = dict[str, tuple[str, ...]]
Odciski = tuple[tuple[str, int, int], ...]


def pakiety_na_zadanie(korzen: Path) -> Pakiety:
    """Pakiety na żądanie z manifestu szablonu `korzen`: nazwa pakietu → ścieżki modułów komponentów (względem szablonu).

    Pakiet to widoki, które strona pobiera dopiero po wejściu na ich trasę (`GET /api/pakiet`): trzymają stronę główną poniżej budżetu bajtów."""
    return manifest_interfejsu.rozwiaz(korzen).pakiety


# Widok pakietów szablonu programu (zgodność: `serwer._pakiet_na_zadanie`, testy); źródłem jest `szablon/manifest.json`.
PAKIETY_NA_ZADANIE: Pakiety = pakiety_na_zadanie(KATALOG_SZABLONU)

# Pamięci składania (strona i pakiety) pod jedną blokadą: wątek strony i wątki HTTP nie składają tego samego naraz.
_blokada = threading.Lock()
_pamiec: dict[Path, tuple[Odciski, float, str]] = {}
_pamiec_pakietow: dict[tuple[Path, str], tuple[Odciski, float, str]] = {}
_zegar = time.monotonic


def _wewnatrz(korzen: Path, sciezka: Path) -> Path:
    rozwiazana = sciezka.resolve()
    if not rozwiazana.is_relative_to(korzen):
        raise ValueError(f"Szablon strony jest uszkodzony: ścieżka {sciezka} wychodzi poza katalog szablonu.")
    return rozwiazana


def _czytaj(korzen: Path, sciezka: Path) -> str:
    rozwiazana = _wewnatrz(korzen, sciezka)
    try:
        return rozwiazana.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ValueError(f"Szablon strony jest uszkodzony: brak pliku {rozwiazana.relative_to(korzen)}.") from None


def zwez_css(css: str) -> str:
    """Arkusz bez komentarzy, wcięć i pustych wierszy: strona jest jednym plikiem, więc każdy bajt arkuszy komponentów liczy się do jej rozmiaru.

    Teksty w cudzysłowach (np. `content: "/*"`) zostają bez zmian."""
    bez_komentarzy = WZORZEC_TEKSTU_LUB_KOMENTARZA_CSS.sub(lambda m: m.group(1) or "", css)
    return WZORZEC_PUSTYCH_WIERSZY.sub("\n", WZORZEC_WCIECIA_CSS.sub("", bez_komentarzy)).strip("\n")


def zloz_modul_es(korzen: Path, wejscia: list[Path], pominiete: frozenset[Path] = frozenset(), wypisane: list[Path] | None = None) -> str:
    """Treść modułów ES złożona w jeden skrypt: moduły w kolejności wczytywania, bez importów i słów `export`.

    `pominiete` to moduły, które są już w innym skrypcie (nie trafiają do wyniku i nie są przeglądane w głąb); `wypisane` dostaje moduły wpisane do wyniku w kolejności."""
    zlozone: list[str] = []
    stan: dict[Path, str] = {}

    def odwiedz(plik: Path) -> None:
        plik = _wewnatrz(korzen, plik)
        if plik in stan:
            return
        stan[plik] = "w toku"
        if plik in pominiete:
            stan[plik] = "gotowy"
            return
        tekst = _czytaj(korzen, plik)
        for import_ in WZORZEC_IMPORTU.finditer(tekst):
            odwiedz(plik.parent / import_.group(1))
        tekst = WZORZEC_EKSPORTU.sub("", WZORZEC_IMPORTU.sub("", tekst))
        reszta = WZORZEC_POZOSTALOSCI.search(tekst)
        if reszta:
            wiersz = tekst.count("\n", 0, reszta.start()) + 1
            raise ValueError(f"Szablon strony jest uszkodzony: nieobsługiwany import lub eksport w {plik.relative_to(korzen)}, wiersz {wiersz}.")
        stan[plik] = "gotowy"
        zlozone.append(tekst.strip("\n"))
        if wypisane is not None:
            wypisane.append(plik)

    for wejscie in wejscia:
        odwiedz(wejscie)
    return "\n\n".join(zlozone)


def _zloz_glowny_program(korzen: Path, moduly: tuple[str, ...], pakiety: Pakiety) -> tuple[str, list[Path]]:
    """Program główny: moduły z manifestu oraz moduły wspólne pakietów (każdy moduł ma dokładnie jedną kopię, więc jego stan jest jeden).

    Moduł, który weszłoby do dwóch pakietów na żądanie, zostaje w programie głównym: pakiety zbudowane osobno powielałyby jego dane i stan."""
    wejscia = [korzen / m for m in moduly]
    while True:
        wypisane: list[Path] = []
        program = zloz_modul_es(korzen, wejscia, wypisane=wypisane)
        liczniki: dict[Path, int] = {}
        for nazwa in pakiety:
            zloz_modul_es(korzen, _wejscia_pakietu(korzen, nazwa, pakiety), pominiete=frozenset(wypisane), wypisane=(w := []))
            for plik in w:
                liczniki[plik] = liczniki.get(plik, 0) + 1
        wspolne = [plik for plik, ile in liczniki.items() if ile > 1]
        if not wspolne:
            return program, wypisane
        wejscia = wejscia + wspolne


def _importy_nazwane(korzen: Path, plik: Path) -> list[tuple[list[str], Path]]:
    """Importy nazwane modułu: (nazwy, moduł źródłowy); `as` w importach pakietów nie jest obsługiwane."""
    wynik = []
    for trafienie in WZORZEC_IMPORTU_NAZWANEGO.finditer(_czytaj(korzen, plik)):
        nazwy = [n.strip() for n in trafienie.group(1).split(",") if n.strip()]
        if any(" as " in n for n in nazwy):
            raise ValueError(f"Szablon strony jest uszkodzony: import z aliasem w pakiecie na żądanie ({plik.relative_to(korzen)}).")
        wynik.append((nazwy, _wewnatrz(korzen, plik.parent / trafienie.group(2))))
    return wynik


def _wejscia_pakietu(korzen: Path, nazwa: str, pakiety: Pakiety) -> list[Path]:
    return [korzen / sciezka for sciezka in pakiety[nazwa] if (korzen / sciezka).is_file()]


def _symbole_pakietu(korzen: Path, nazwa: str, glowne: set[Path], pakiety: Pakiety) -> tuple[list[str], list[Path]]:
    """Nazwy z programu głównego, których potrzebuje pakiet (importy jego modułów z modułów programu), i moduły wchodzące do pakietu."""
    wypisane: list[Path] = []
    zloz_modul_es(korzen, _wejscia_pakietu(korzen, nazwa, pakiety), pominiete=frozenset(glowne), wypisane=wypisane)
    symbole: list[str] = []
    for plik in wypisane:
        for nazwy, zrodlo in _importy_nazwane(korzen, plik):
            if zrodlo in glowne:
                symbole += [n for n in nazwy if n not in symbole]
    return symbole, wypisane


def _tekst_pakietu(korzen: Path, nazwa: str, glowne: set[Path], pakiety: Pakiety) -> str:
    symbole, wypisane = _symbole_pakietu(korzen, nazwa, glowne, pakiety)
    kod = zloz_modul_es(korzen, _wejscia_pakietu(korzen, nazwa, pakiety), pominiete=frozenset(glowne))
    wejscia = set(_wejscia_pakietu(korzen, nazwa, pakiety))
    wyeksportowane = [n for plik in wypisane if plik in wejscia for n in WZORZEC_NAZWY_EKSPORTU.findall(_czytaj(korzen, plik))]
    przypisanie = "const { " + ", ".join(symbole) + " } = S;\n\n" if symbole else ""
    return (f'(globalThis.DanacoPakiety = globalThis.DanacoPakiety || {{}})["{nazwa}"] = function (S) {{\n"use strict";\n\n{przypisanie}{kod}\n\n'
            f'return {{ {", ".join(wyeksportowane)} }};\n}};\n')


def _fragment_komponentu(korzen: Path, nazwa: str) -> str | None:
    plik = korzen / KATALOG_KOMPONENTOW / nazwa / f"{nazwa}.html"
    return _czytaj(korzen, plik).rstrip("\n") if plik.is_file() else None


def _wypelnij_kontenery(tekst: str, korzen: Path) -> str:
    """Wstawia do każdego kontenera `data-komponent` stałe znaczniki komponentu z `komponenty/<nazwa>/<nazwa>.html`."""
    def zamien(m: re.Match) -> str:
        fragment = _fragment_komponentu(korzen, m.group("nazwa"))
        if fragment is None:
            return m.group(0)
        return f"<{m.group('znacznik')}{m.group('atrybuty')}>{fragment}</{m.group('znacznik')}>"
    return WZORZEC_KONTENERA.sub(zamien, tekst)


def _manifest(korzen: Path) -> manifest_interfejsu.RozwiazanyManifest:
    try:
        return manifest_interfejsu.rozwiaz(korzen)
    except manifest_interfejsu.BladManifestu as blad:
        raise ValueError(str(blad)) from None


def _zastap_blok(tekst: str, blok: re.Pattern[str], wpis: re.Pattern[str], zamiennik: str) -> str:
    """Wstawia `zamiennik` w miejsce bloku generowanego z manifestu; szablon bez znaczników (np. ręczny) dostaje go w miejsce pierwszego wpisu,
    a pozostałe wpisy znikają."""
    if blok.search(tekst):
        return blok.sub(lambda m: zamiennik, tekst, count=1)
    pierwszy = True

    def zamien(m: re.Match) -> str:
        nonlocal pierwszy
        if not pierwszy:
            return ""
        pierwszy = False
        return zamiennik
    return wpis.sub(zamien, tekst)


def _zloz(index: Path) -> str:
    korzen = index.parent.resolve()
    tekst = index.read_text(encoding="utf-8")
    montuje = bool(WZORZEC_ARKUSZA.search(tekst) or WZORZEC_MODULU.search(tekst) or WZORZEC_BLOKU_ARKUSZY.search(tekst) or WZORZEC_BLOKU_MODULOW.search(tekst))
    if not montuje and "data-komponent=" not in tekst:
        return tekst
    if not montuje:
        return _wypelnij_kontenery(tekst, korzen)
    rozwiazany = _manifest(korzen)
    if rozwiazany.arkusze:
        css = zwez_css("\n".join(_czytaj(korzen, korzen / a).strip("\n") for a in rozwiazany.arkusze))
        tekst = _zastap_blok(tekst, WZORZEC_BLOKU_ARKUSZY, WZORZEC_ARKUSZA, f"<style>\n{css}\n</style>\n")
    if rozwiazany.moduly:
        program, wypisane = _zloz_glowny_program(korzen, rozwiazany.moduly, rozwiazany.pakiety)
        if "SYMBOLE_PAKIETOW" in program:
            # Pakiety na żądanie dostają z programu głównego tylko nazwy, których potrzebują (rejestr wypełniany po załadowaniu wszystkich modułów).
            symbole = sorted({n for nazwa in rozwiazany.pakiety for n in _symbole_pakietu(korzen, nazwa, set(wypisane), rozwiazany.pakiety)[0]})
            if symbole:
                program += "\n\nObject.assign(SYMBOLE_PAKIETOW, { " + ", ".join(symbole) + " });"
        skrypt = f'<script id="program">\n(function () {{\n"use strict";\n\n{program}\n}})();\n</script>\n'
        if not WZORZEC_STANU.search(tekst):
            skrypt = ZNACZNIK_STANU + skrypt
        tekst = _zastap_blok(tekst, WZORZEC_BLOKU_MODULOW, WZORZEC_MODULU, skrypt)
    return _wypelnij_kontenery(tekst, korzen)


def _odciski(korzen: Path) -> tuple[tuple[str, int, int], ...]:
    """Rozmiar i czas zmiany każdego pliku interfejsu (poza dołączanymi gotowymi pakietami i zasobami)."""
    wynik = []
    for plik in korzen.rglob("*"):
        if plik.suffix in PLIKI_INTERFEJSU and plik.relative_to(korzen).parts[0] not in KATALOGI_POZA_INTERFEJSEM:
            try:
                opis = plik.stat()
            except OSError:
                # Plik zniknął między wyliczeniem a odczytem (wymiana wydania): odcisk liczy się bez niego, a brak pliku zgłosi składanie.
                continue
            wynik.append((str(plik), opis.st_size, opis.st_mtime_ns))
    return tuple(sorted(wynik))


def _z_pamieci(pamiec: dict, klucz, korzen: Path, zloz) -> str:
    """Wynik składania z pamięci: wpis młodszy niż `ODSTEP_ODCISKOW_S` wraca bez sprawdzania plików, starszy — po porównaniu odcisków
    (zmiana któregoś pliku interfejsu składa od nowa). Składanie i pamięć są pod jedną blokadą."""
    with _blokada:
        teraz = _zegar()
        wpis = pamiec.get(klucz)
        if wpis is not None and teraz - wpis[1] < ODSTEP_ODCISKOW_S:
            return wpis[2]
        odciski = _odciski(korzen)
        if wpis is not None and wpis[0] == odciski:
            pamiec[klucz] = (odciski, teraz, wpis[2])
            return wpis[2]
        wynik = zloz()
        pamiec[klucz] = (odciski, teraz, wynik)
        return wynik


def zloz_pakiet(index: Path | str, nazwa: str) -> str:
    """Pakiet na żądanie z manifestu szablonu: moduły spoza programu głównego jako funkcja `S => ({…})`, która dostaje z programu głównego potrzebne nazwy
    (`SYMBOLE_PAKIETOW`). Strona pobiera go dopiero po wejściu na widok pakietu i uruchamia jako skrypt z adresu blob:; ciężar widoków, których nie otwarto,
    nie wchodzi do strony głównej. Wynik jest pamiętany do zmiany któregoś z plików interfejsu; nieznana nazwa pakietu to `KeyError`."""
    index = Path(index)
    korzen = index.parent.resolve()

    def zloz() -> str:
        rozwiazany = _manifest(korzen)
        if nazwa not in rozwiazany.pakiety:
            raise KeyError(nazwa)
        _, wypisane = _zloz_glowny_program(korzen, rozwiazany.moduly, rozwiazany.pakiety)
        return _tekst_pakietu(korzen, nazwa, set(wypisane), rozwiazany.pakiety)
    return _z_pamieci(_pamiec_pakietow, (index, nazwa), korzen, zloz)


def zloz_szablon(index: Path | str) -> str:
    """Treść szablonu strony po złożeniu komponentów; szablon bez wpisów montujących wraca bez zmian.

    Wynik zależy od wszystkich plików interfejsu, więc jest pamiętany do zmiany któregoś z nich (odciski sprawdzane co `ODSTEP_ODCISKOW_S`)."""
    index = Path(index)
    return _z_pamieci(_pamiec, index, index.parent.resolve(), lambda: _zloz(index))
