"""Katalog opcji i opis pól miejsca dla ekranu Danaco Config: co można zaznaczyć, z jakiej listy i w jakich granicach.

Katalog opcji (`danaco-code-cli-config/opcje/`) zniesiono 11.10.2026: wartości pól technicznych pochodzą z listy rodzajów
(`profile/`), z narzędzi MCP wpisanych w profilach, z modeli i narzędzi wbudowanych wymienionych w tym module, z kont systemu
i z kont płatnika; ekran niczego nie wpisuje swobodnym tekstem (poza nazwą i częścią zmienną instrukcji). Hooki i skille są
w profilu rodzaju, nie w pliku miejsca, więc nie są polami do wyboru. Moduł nie zapisuje niczego na dysk.
"""

import pwd
from pathlib import Path
from typing import Any

from .config_rejestr import czytaj_json
from .tokeny_kont import nazwy_kont
from .ustawienia import KATALOG_PROGRAMOW, WYSILKI_ASYSTENTA, Ustawienia

TRYBY_UPRAWNIEN = ("default", "acceptEdits", "plan", "dontAsk", "bypassPermissions")
ETYKIETY_TRYBOW = {
    "default": "pytania o zgodę", "acceptEdits": "edycje bez pytań", "plan": "tylko plan", "dontAsk": "bez pytań, tylko dozwolone narzędzia",
    "bypassPermissions": "bez pytań o zgodę",
}
URUCHOMIENIA = ("aplikacja-cli", "jednostka", "sesja-wlasciciela")
ETAPY_WERSJI = ("produkcja", "przedsionek")
POLITYKI = ("wlasna", "serwera")
ZRODLA_TRESCI = ("repozytorium", "aplikacja")
ZAKRESY = ("projekt", "serwer")
SEKCJE_TRESCI = ("tozsamosc", "instrukcja", "zasady", "styl", "produkt")
OPISY_SEKCJI = {
    "tozsamosc": ("Tożsamość", "Kim jest model w tym miejscu i dla kogo pracuje."),
    "instrukcja": ("Instrukcja", "Jak ma pracować: zakres, sposób odpowiedzi, operacje wymagające potwierdzenia."),
    "zasady": ("Zasady", "Zasady obowiązujące bez wyjątku: bezpieczeństwo, poufność, język."),
    "styl": ("Styl", "Długość, ton i forma wypowiedzi."),
    "produkt": ("Produkt", "Opis produktu i kontekst, który model ma znać."),
}
MAKS_NAZWY = 80
MAKS_DYNAMICZNE = 4000
MAKS_SEKCJI_ZNAKOW = 40_000
POZIOMY_WYSILKU = ("low", "medium", "high", "xhigh", "max")
MODELE = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5")
NARZEDZIA_WBUDOWANE = (
    "Agent", "AskUserQuestion", "Bash", "Edit", "Glob", "Grep", "LSP", "Monitor", "NotebookEdit", "Read", "Skill", "TaskCreate",
    "TaskGet", "TaskList", "TaskOutput", "TaskStop", "TaskUpdate", "TodoWrite", "ToolSearch", "WebFetch", "WebSearch", "Write",
)


def _pole(pole: str, etykieta: str, opis: str, typ: str, **reszta: Any) -> dict[str, Any]:
    return {"pole": pole, "etykieta": etykieta, "opis": opis, "typ": typ, **reszta}


# Opis pól pliku miejsca (docs/konfiguracja-code-cli.md, rozdz. 7). `zrodlo` wskazuje listę z `opcje` katalogu zwracanego przez `zbuduj`.
SCHEMAT: tuple[dict[str, Any], ...] = (
    _pole("nazwa", "Nazwa", "Nazwa miejsca wyświetlana na ekranie.", "tekst", maks=MAKS_NAZWY),
    _pole("rodzaj", "Rodzaj miejsca", "Profil wzorcowy, z którego miejsce dziedziczy ustawienia.", "wybor", zrodlo="rodzaje"),
    _pole("serwery", "Serwery", "Serwery, na których miejsce działa.", "wielokrotny", zrodlo="serwery", wymagane=True),
    _pole("konto", "Konto systemowe", "Konto systemu, na którym działa proces miejsca.", "wybor", zrodlo="konta_systemowe"),
    _pole("uruchomienie", "Sposób uruchomienia", "Kto uruchamia silnik: aplikacja, jednostka systemd albo sesja właściciela.", "wybor", wartosci=URUCHOMIENIA),
    _pole("wersja", "Wersja silnika", "Przypięcie, z którego miejsce bierze silnik: produkcja albo przedsionek.", "wybor", wartosci=ETAPY_WERSJI),
    _pole("model", "Model", "Model używany w miejscu; lista zależy od wersji silnika.", "wybor", zrodlo="modele"),
    _pole("wysilek", "Wysiłek", "Poziom wysiłku modelu; puste oznacza ustawienie z profilu wzorcowego.", "wybor", zrodlo="wysilki", pusty_dozwolony=True),
    _pole("limity.czas_s", "Limit czasu (s)", "Najdłuższy czas jednej pracy.", "liczba", min=10, max=86400),
    _pole("limity.kroki", "Limit kroków", "Największa liczba kroków modelu w jednej pracy.", "liczba", min=1, max=1000),
    _pole("uprawnienia.tryb", "Tryb uprawnień", "Jak silnik pyta o zgodę na działania.", "wybor", wartosci=TRYBY_UPRAWNIEN, etykiety=ETYKIETY_TRYBOW),
    _pole("narzedzia", "Narzędzia", "Narzędzia wbudowane dostępne modelowi.", "wielokrotny", zrodlo="narzedzia"),
    _pole("narzedzia_mcp", "Narzędzia MCP", "Narzędzia serwerów MCP dostępne w miejscu (mcp__serwer__narzędzie); serwery dochodzą z rejestru.", "wielokrotny", zrodlo="narzedzia_mcp"),
    _pole("agenci.wbudowani", "Wbudowani podagenci", "Czy silnik może używać wbudowanych typów podagentów.", "logiczny"),
    _pole("agenci.rownolegle", "Podagenci równolegle", "Najwięcej podagentów pracujących naraz.", "liczba", min=1, max=1000),
    _pole("terytorium.zakres", "Zakres terytorium", "Projekt (własne granice) albo cały serwer.", "wybor", wartosci=ZAKRESY),
    _pole("terytorium.komputer", "Tunel do komputera", "Czy miejsce może łączyć się z komputerem właściciela.", "logiczny"),
    _pole("terytorium.zapis", "Katalogi do zapisu", "Katalogi, w których proces może zapisywać.", "wielokrotny", zrodlo="terytorium_zapis"),
    _pole("terytorium.odczyt", "Katalogi do odczytu", "Dodatkowe katalogi widoczne dla procesu.", "wielokrotny", zrodlo="terytorium_odczyt"),
    _pole("terytorium.ukryte", "Katalogi ukryte", "Katalogi niewidoczne dla procesu.", "wielokrotny", zrodlo="terytorium_ukryte"),
    _pole("terytorium.siec", "Adresy sieciowe", "Adresy i porty dozwolone dla procesu.", "wielokrotny", zrodlo="terytorium_siec"),
    _pole("programy.wszystkie", "Wszystkie programy", "Cały katalog programów Danaco zamiast wybranych dziedzin.", "logiczny"),
    _pole("programy.dziedziny", "Dziedziny programów", "Dziedziny katalogu programów widoczne dla miejsca.", "wielokrotny", zrodlo="dziedziny_programow"),
    _pole("konta", "Konta płatnika", "Konta Claude właściciela w kolejności użycia; po limicie uruchomienie przechodzi na następne.", "wielokrotny", zrodlo="konta_claude", kolejnosc=True),
    _pole("pamiec.dni", "Pamięć sesji (dni)", "Jak długo silnik zachowuje sesje.", "liczba", min=1, max=365),
    _pole("pamiec.automatyczna", "Pamięć automatyczna", "Czy silnik zapisuje własne notatki między sesjami.", "logiczny"),
    _pole("polityka", "Polityka zarządzana", "Własna polityka miejsca albo polityka serwera.", "wybor", wartosci=POLITYKI),
    _pole("tresc.zrodlo", "Źródło instrukcji", "Instrukcja z plików miejsca albo zarządzana przez aplikację.", "wybor", wartosci=ZRODLA_TRESCI),
    _pole("tresc.dynamiczne", "Część zmienna instrukcji", "Tekst po znaczniku granicy instrukcji; pola {konto}, {serwer}, {data} wypełnia aplikacja.", "tekst", maks=MAKS_DYNAMICZNE, wielowierszowy=True),
)
POLA_NIEEDYTOWALNE = {
    "programy.programy": "Pojedyncze programy wpisuje się w profilu rodzaju albo w pliku miejsca (pole programy).",
    "hooki": "Hooki wynikają z profilu rodzaju (klucz z_polityki_serwera), nie z pliku miejsca.",
    "skille": "Skille wiedzy i polecenia właściciela wynikają z profilu rodzaju, nie z pliku miejsca.",
    "ustawienia": "Surowe ustawienia silnika nie są polem wyboru: zmienia je profil wzorcowy.",
    "zmienne": "Zmienne środowiska wynikają z profilu wzorcowego.",
    "wyjatek": "Wyjątek od zasady Code CLI zatwierdza właściciel w pliku miejsca.",
    "uprawnienia.potwierdzenia": "Sposób potwierdzania wynika z rodzaju miejsca.",
}


def _lista_nazw(dane: Any) -> list[dict[str, Any]]:
    """Plik katalogu opcji jako lista pozycji `{wartosc, opis?}`; przyjmuje listę tekstów albo obiektów z polem `nazwa`."""
    wynik = []
    for wpis in dane if isinstance(dane, list) else []:
        if isinstance(wpis, str) and wpis:
            wynik.append({"wartosc": wpis})
        elif isinstance(wpis, dict) and isinstance(wpis.get("nazwa"), str) and wpis["nazwa"]:
            wynik.append({"wartosc": wpis["nazwa"], **({"opis": wpis["opis"]} if isinstance(wpis.get("opis"), str) else {})})
    return wynik


def _modele() -> list[dict[str, Any]]:
    return [{"wartosc": m, "od_wersji": None, "wysilki": list(POZIOMY_WYSILKU)} for m in MODELE]


def _narzedzia_mcp(repozytorium: Path) -> list[dict[str, Any]]:
    """Narzędzia MCP wpisane w profilach rodzajów (`narzedzia_mcp`), bez powtórzeń."""
    nazwy: list[str] = []
    for plik in sorted((repozytorium / "profile").glob("*/profil.json")):
        profil = czytaj_json(plik)
        for nazwa in profil.get("narzedzia_mcp", []) if isinstance(profil, dict) else []:
            if isinstance(nazwa, str) and nazwa not in nazwy:
                nazwy.append(nazwa)
    return [{"wartosc": n} for n in nazwy]


def _rodzaje(repozytorium: Path) -> list[dict[str, Any]]:
    wynik = []
    for plik in sorted((repozytorium / "profile").glob("*/profil.json")):
        profil = czytaj_json(plik)
        wynik.append({"wartosc": plik.parent.name, **({"opis": profil["opis"]} if isinstance(profil, dict) and isinstance(profil.get("opis"), str) else {})})
    return wynik


def _konta_systemowe() -> list[dict[str, Any]]:
    """Konta, na których może działać proces miejsca: konta z numerem od 1000 i konta usług Danaco (bez `nobody`)."""
    return [{"wartosc": w.pw_name} for w in sorted(pwd.getpwall(), key=lambda w: w.pw_uid) if 1000 <= w.pw_uid < 65534 or w.pw_name.startswith("danaco-")]


def _dziedziny_programow() -> list[dict[str, Any]]:
    dane = czytaj_json(KATALOG_PROGRAMOW / "katalog" / "dzialy.json")
    if not isinstance(dane, dict):
        return []
    return [{"wartosc": nazwa, "opis": (opis.split(". ")[0] + ".") if isinstance(opis, str) else ""} for nazwa, opis in sorted(dane.items())]


def opcje_katalogu(u: Ustawienia) -> dict[str, list[dict[str, Any]]]:
    """Wszystkie listy wyboru; każda ma klucz z `zrodlo` pola."""
    repozytorium = u.danaco_config.repozytorium
    opcje: dict[str, list[dict[str, Any]]] = {
        "modele": _modele(),
        "narzedzia": [{"wartosc": n} for n in NARZEDZIA_WBUDOWANE],
        "narzedzia_mcp": _narzedzia_mcp(repozytorium),
        "rodzaje": _rodzaje(repozytorium),
        "serwery": [{"wartosc": s} for s in sorted({u.serwer, *(s.serwer for s in u.sasiedzi)})],
        "konta_systemowe": _konta_systemowe(),
        "konta_claude": [{"wartosc": n} for n in nazwy_kont(u.asystent.tokeny)],
        "dziedziny_programow": _dziedziny_programow(),
    }
    for klucz in ("zapis", "odczyt", "ukryte", "siec"):
        opcje[f"terytorium_{klucz}"] = []
    opcje["wysilki"] = [{"wartosc": w} for w in WYSILKI_ASYSTENTA if any(w in m["wysilki"] for m in opcje["modele"])]
    return opcje


def opis_pol(opcje: dict[str, list[dict[str, Any]]], repozytorium: Path) -> list[dict[str, Any]]:
    """Pola miejsca z rozwiązanymi listami wyboru; `edytowalne` fałszywe z powodem, gdy lista wyboru pola jest pusta."""
    wynik = []
    for pole in SCHEMAT:
        wpis = {k: v for k, v in pole.items() if k not in ("zrodlo", "wartosci")}
        if "wartosci" in pole:
            etykiety = pole.get("etykiety", {})
            wpis["opcje"] = [{"wartosc": w, "etykieta": etykiety.get(w, w)} for w in pole["wartosci"]]
        elif "zrodlo" in pole:
            wpis["opcje"] = opcje.get(pole["zrodlo"], [])
        wpis["edytowalne"], wpis["powod"] = True, None
        if wpis["typ"] in ("wybor", "wielokrotny") and not wpis["opcje"] and not wpis.get("pusty_dozwolony"):
            wpis["edytowalne"], wpis["powod"] = False, "Lista wyboru tego pola jest pusta."
        wynik.append(wpis)
    wynik += [_pole(nazwa, nazwa, powod, "tekst", edytowalne=False, powod=powod) for nazwa, powod in POLA_NIEEDYTOWALNE.items()]
    return wynik


def sekcje_opis() -> list[dict[str, str]]:
    return [{"sekcja": s, "etykieta": OPISY_SEKCJI[s][0], "opis": OPISY_SEKCJI[s][1]} for s in SEKCJE_TRESCI]


def zbuduj(u: Ustawienia) -> dict[str, Any]:
    """Katalog opcji i opis pól dla ekranu (odczyt)."""
    opcje = opcje_katalogu(u)
    return {"opcje": opcje, "pola": opis_pol(opcje, u.danaco_config.repozytorium), "sekcje": sekcje_opis(), "limity": {"sekcja_znakow": MAKS_SEKCJI_ZNAKOW}}
