"""Katalog opcji i opis pól miejsca dla ekranu Danaco Config: co można zaznaczyć, z jakiej listy i w jakich granicach.

Katalog opcji (`danaco-code-cli-config/opcje/`) zniesiono 11.10.2026: wartości pól technicznych pochodzą z listy rodzajów
(`profile/`), z narzędzi MCP wpisanych w profilach, z modeli i narzędzi wbudowanych wymienionych w tym module, z kont systemu
i z kont płatnika; ekran niczego nie wpisuje swobodnym tekstem (poza nazwą i częścią zmienną instrukcji). Hooki i skille są
w profilu rodzaju, nie w pliku miejsca, więc nie są polami do wyboru. Moduł nie zapisuje niczego na dysk.
"""

import json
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
    _pole("uruchomienie", "Sposób uruchomienia", "Kto uruchamia Code CLI: aplikacja, jednostka systemd albo sesja właściciela.", "wybor", wartosci=URUCHOMIENIA),
    _pole("wersja", "Wersja Code CLI", "Przypięcie, z którego miejsce bierze Code CLI: produkcja albo przedsionek.", "wybor", wartosci=ETAPY_WERSJI),
    _pole("model", "Model", "Model używany w miejscu; lista zależy od wersji Code CLI.", "wybor", zrodlo="modele"),
    _pole("wysilek", "Wysiłek", "Poziom wysiłku modelu; puste oznacza ustawienie z profilu wzorcowego.", "wybor", zrodlo="wysilki", pusty_dozwolony=True),
    _pole("limity.czas_s", "Limit czasu (s)", "Najdłuższy czas jednej pracy.", "liczba", min=10, max=86400),
    _pole("limity.kroki", "Limit kroków", "Największa liczba kroków modelu w jednej pracy.", "liczba", min=1, max=1000),
    _pole("uprawnienia.tryb", "Tryb uprawnień", "Jak Code CLI pyta o zgodę na działania.", "wybor", wartosci=TRYBY_UPRAWNIEN, etykiety=ETYKIETY_TRYBOW),
    _pole("narzedzia", "Narzędzia", "Narzędzia wbudowane dostępne modelowi.", "wielokrotny", zrodlo="narzedzia"),
    _pole("narzedzia_mcp", "Narzędzia MCP", "Narzędzia serwerów MCP dostępne w miejscu (mcp__serwer__narzędzie); serwery dochodzą z rejestru.", "wielokrotny", zrodlo="narzedzia_mcp"),
    _pole("agenci.wbudowani", "Wbudowani podagenci", "Czy Code CLI może używać wbudowanych typów podagentów.", "logiczny"),
    _pole("agenci.rownolegle", "Podagenci równolegle", "Najwięcej podagentów pracujących naraz.", "liczba", min=1, max=1000),
    _pole("terytorium.zakres", "Zakres terytorium", "Projekt (własne granice) albo cały serwer.", "wybor", wartosci=ZAKRESY),
    _pole("terytorium.komputer", "Tunel do komputera", "Czy miejsce może łączyć się z komputerem właściciela.", "logiczny"),
    _pole("terytorium.zapis", "Katalogi do zapisu", "Katalogi, w których proces może zapisywać.", "wielokrotny", zrodlo="terytorium_zapis"),
    _pole("terytorium.odczyt", "Katalogi do odczytu", "Dodatkowe katalogi widoczne dla procesu.", "wielokrotny", zrodlo="terytorium_odczyt"),
    _pole("terytorium.ukryte", "Katalogi ukryte", "Katalogi niewidoczne dla procesu.", "wielokrotny", zrodlo="terytorium_ukryte"),
    _pole("terytorium.siec", "Adresy sieciowe", "Adresy i porty dozwolone dla procesu.", "wielokrotny", zrodlo="terytorium_siec"),
    _pole("izolacja.bwrap", "Piaskownica bwrap", "Czy Code CLI w tym miejscu działa w piaskownicy bwrap.", "logiczny"),
    _pole("izolacja.ukryj_polityke_anthropic", "Ukryj politykę Anthropic", "Czy Code CLI w tym miejscu widzi pusty katalog /etc/claude-code zamiast polityki Anthropic (wtedy polityka zarządzana pochodzi z miejsca).", "logiczny"),
    _pole("programy.wszystkie", "Wszystkie programy", "Cały katalog programów Danaco zamiast wybranych dziedzin.", "logiczny"),
    _pole("programy.dziedziny", "Dziedziny programów", "Dziedziny katalogu programów widoczne dla miejsca.", "wielokrotny", zrodlo="dziedziny_programow"),
    _pole("konta", "Konta płatnika", "Konta Claude właściciela w kolejności użycia; po limicie uruchomienie przechodzi na następne.", "wielokrotny", zrodlo="konta_claude", kolejnosc=True),
    _pole("pamiec.dni", "Pamięć sesji (dni)", "Jak długo Code CLI zachowuje sesje.", "liczba", min=1, max=365),
    _pole("pamiec.automatyczna", "Pamięć automatyczna", "Czy Code CLI zapisuje własne notatki między sesjami.", "logiczny"),
    _pole("polityka", "Polityka zarządzana", "Własna polityka miejsca albo polityka serwera.", "wybor", wartosci=POLITYKI),
    _pole("tresc.zrodlo", "Źródło instrukcji", "Instrukcja z plików miejsca albo zarządzana przez aplikację.", "wybor", wartosci=ZRODLA_TRESCI),
    _pole("tresc.dynamiczne", "Część zmienna instrukcji", "Tekst po znaczniku granicy instrukcji; pola {konto}, {serwer}, {data} wypełnia aplikacja.", "tekst", maks=MAKS_DYNAMICZNE, wielowierszowy=True),
)
POLA_NIEEDYTOWALNE = {
    "programy.programy": "Pojedyncze programy wpisuje się w profilu rodzaju albo w pliku miejsca (pole programy).",
    "hooki": "Hooki wynikają z profilu rodzaju (klucz z_polityki_serwera), nie z pliku miejsca.",
    "skille": "Skille wiedzy i polecenia właściciela wynikają z profilu rodzaju, nie z pliku miejsca.",
    "ustawienia": "Surowe ustawienia Code CLI nie są polem wyboru: zmienia je profil wzorcowy.",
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


# ---------------------------------------------------------------- katalog pozycji konfiguracji Code CLI (`opcje/code-cli.json`)

# Plik katalogu: `opcje/code-cli.json`; dopóki repozytorium konfiguracji ma dawną nazwę, czytany jest `opcje/silnik.json` (okres przejściowy).
PLIKI_KATALOGU_CODE_CLI = (Path("opcje") / "code-cli.json", Path("opcje") / "silnik.json")
FORMAT_KATALOGU_CODE_CLI = 1
MAKS_KATALOGU_CODE_CLI_B = 16 << 20
PRZEDROSTEK_CODE_CLI = "code-cli:"
PLIKI_MIEJSCA = ("miejsce.json", "zmienne.json", "ustawienia.json", "flagi.json", "narzedzia.json", "hooki.json", "skille.json", "instrukcja.json", "polityka.json")
PLIK_POLITYKI = "polityka.json"
POZIOM_MIEJSCA = "miejsce"
POZIOM_POLITYKI = "polityka"
POZIOM_OBU = "oba"
# Rodzaje pozycji, które mają odpowiednik w polityce zarządzanej miejsca: klucz ustawienia (`ustawienie`) albo zmienna w `env` (`zmienna`, `zmienna_ogolna`).
RODZAJE_ZMIENNYCH = ("zmienna", "zmienna_ogolna")
RODZAJE_Z_POLITYKA = ("ustawienie", *RODZAJE_ZMIENNYCH)
BEZ_PLIKU = "-"
SCIEZKA_CALEGO_PLIKU = "(cały plik)"
TYPY_CODE_CLI = ("logiczny", "wybor", "liczba", "tekst", "json")
DECYZJE_UKRYTE = ("nie_dotyczy", "ustawia_silnik")
PROJEKT_WLASCICIELA = "wlasciciel"
UKLAD_NOWY = "nowy"
POWOD_DAWNEGO_UKLADU = "Miejsce czeka na przeniesienie do nowego układu."
POWOD_USTAWIA_CODE_CLI = "Wartość ustawia sam Code CLI; nie podaje się jej w konfiguracji miejsca."
POWOD_BEZ_PLIKU = "Pozycja dotyczy szablonu rodzaju, nie plików miejsca; w nowym układzie nie jest ustawiana."
POWOD_NIEEDYTOWALNA = "Pozycja oznaczona w katalogu Code CLI jako nieedytowalna."
# Pola katalogu przenoszone do opisu bez zmian (prosty opis dla właściciela i pomocnicze dane kontrolek); nazwy pól pozycji katalogu się nie zmieniają.
POLA_OPISU_CODE_CLI = ("co_robi", "polecam", "dlaczego", "grupa", "decyzja", "domyslna_silnika", "opis_wartosci", "znaczenie", "istnieje_w_wersji")


def adres_pola_code_cli(identyfikator: str) -> str:
    return PRZEDROSTEK_CODE_CLI + identyfikator


def rodzaj_miejsca(projekt: str | None) -> str:
    """Klucz wartości startowej katalogu: `wlasciciel` dla projektu właściciela, `aplikacje` dla pozostałych."""
    return "wlasciciel" if projekt == PROJEKT_WLASCICIELA else "aplikacje"


def czesci_sciezki(plik: str, sciezka: str) -> list[str]:
    """Ścieżka pozycji w pliku jako lista kluczy; w plikach zmiennych, flag i hooków nazwa po pierwszej kropce jest jednym kluczem."""
    if plik in ("zmienne.json", "flagi.json", "hooki.json"):
        return sciezka.split(".", 1)
    return sciezka.split(".")


def sciezka_polityki_pozycji(rodzaj: Any, nazwa: Any) -> str | None:
    """Ścieżka pozycji w `polityka.json`: klucz ustawienia albo `env.<NAZWA>` dla zmiennej; `None` dla rodzajów bez odpowiednika w polityce."""
    if not isinstance(nazwa, str) or not nazwa:
        return None
    if rodzaj == "ustawienie":
        return nazwa
    return f"env.{nazwa}" if rodzaj in RODZAJE_ZMIENNYCH else None


def czesci_sciezki_polityki(sciezka_polityki: str) -> list[str]:
    """Ścieżka w `polityka.json` jako lista kluczy: `env.<NAZWA>` to klucz `env` i nazwa zmiennej (kropka w nazwie nie dzieli), klucz ustawienia dzieli się po kropkach."""
    if sciezka_polityki.startswith("env."):
        return ["env", sciezka_polityki[4:]]
    return sciezka_polityki.split(".")


def plik_katalogu_code_cli(repozytorium: Path) -> Path:
    """Plik katalogu Code CLI w repozytorium: `opcje/code-cli.json`, a gdy go brak — dawny `opcje/silnik.json`; gdy nie ma żadnego, ścieżka nowego."""
    return next((p for p in (repozytorium / w for w in PLIKI_KATALOGU_CODE_CLI) if p.is_file()), repozytorium / PLIKI_KATALOGU_CODE_CLI[0])


def czytaj_katalog_code_cli(repozytorium: Path) -> tuple[list[dict[str, Any]], dict[str, Any], str | None]:
    """Pozycje katalogu Code CLI, metryka katalogu i powód, gdy katalogu nie da się użyć (wtedy lista jest pusta)."""
    plik = plik_katalogu_code_cli(repozytorium)
    try:
        if plik.stat().st_size > MAKS_KATALOGU_CODE_CLI_B:
            return [], {}, f"Katalog Code CLI {plik} jest za duży."
        dane = json.loads(plik.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], {}, f"Brak katalogu Code CLI: {plik}."
    except (OSError, ValueError) as blad:
        return [], {}, f"Katalog Code CLI {plik} jest nieczytelny: {blad}."
    if not isinstance(dane, dict) or dane.get("format") != FORMAT_KATALOGU_CODE_CLI or not isinstance(dane.get("pozycje"), list):
        return [], {}, f"Katalog Code CLI {plik} ma nieznany format (oczekiwany format {FORMAT_KATALOGU_CODE_CLI} z listą pozycji)."
    metryka = {k: dane.get(k) for k in ("wersja_silnika", "opis", "miejsca_wlasciciela")}
    # Tytuły grup: obiekt {identyfikator grupy: polski tytuł}; wpisy innego kształtu są pomijane.
    grupy = dane.get("grupy")
    metryka["grupy"] = {g: t.strip() for g, t in grupy.items() if isinstance(g, str) and isinstance(t, str) and t.strip()} if isinstance(grupy, dict) else {}
    return [p for p in dane["pozycje"] if isinstance(p, dict)], metryka, None


def _powod_blokady(pozycja: dict[str, Any]) -> str | None:
    """Powód, dla którego pozycji nie ustawia się w panelu, albo `None`, gdy jest edytowalna."""
    powod = pozycja.get("powod") if isinstance(pozycja.get("powod"), str) and pozycja.get("powod") else None
    if pozycja.get("zabronione"):
        return powod or "Pozycja zabroniona w katalogu Code CLI."
    if pozycja.get("wyliczana"):
        return powod or f"Wartość wylicza składanie z „{pozycja.get('plik')}: {pozycja.get('sciezka')}”; ustawia się ją przy tamtej pozycji."
    if pozycja.get("plik") == BEZ_PLIKU:
        return powod or POWOD_BEZ_PLIKU
    if pozycja.get("plik") not in PLIKI_MIEJSCA:
        return f"Pozycja wskazuje plik spoza układu miejsca: {pozycja.get('plik')}."
    if pozycja.get("typ") not in TYPY_CODE_CLI:
        return f"Pozycja ma nieobsługiwany typ: {pozycja.get('typ')}."
    if pozycja.get("decyzja") == "ustawia_silnik" and not pozycja.get("edytowalna"):
        return powod or POWOD_USTAWIA_CODE_CLI
    if pozycja.get("edytowalna") is not True:
        return powod or POWOD_NIEEDYTOWALNA
    return None


def _zakazane_wartosci(pozycja: dict[str, Any]) -> list[dict[str, Any]]:
    wynik = []
    for wpis in pozycja.get("zakazane_wartosci") or []:
        if isinstance(wpis, dict) and (isinstance(wpis.get("rowna"), str) or isinstance(wpis.get("wzorzec_json_klucz"), str)):
            wynik.append(wpis)
    return wynik


def opis_pozycji_code_cli(pozycja: dict[str, Any]) -> dict[str, Any] | None:
    """Opis pola `code-cli:<id>` bez wartości miejsca albo `None` dla pozycji bez identyfikatora, pliku albo ścieżki."""
    identyfikator, plik, sciezka = pozycja.get("id"), pozycja.get("plik"), pozycja.get("sciezka")
    if not all(isinstance(w, str) and w for w in (identyfikator, plik, sciezka)):
        return None
    typ = pozycja.get("typ")
    powod = _powod_blokady(pozycja)
    opis: dict[str, Any] = {
        "pole": adres_pola_code_cli(identyfikator), "id": identyfikator, "rodzaj": pozycja.get("rodzaj"),
        "nazwa": pozycja.get("nazwa") or identyfikator, "etykieta": pozycja.get("nazwa") or identyfikator,
        "plik": plik, "sciezka": sciezka, "typ": typ, "edytowalne": powod is None, "powod": powod,
        "zabronione": bool(pozycja.get("zabronione")), "wyliczana": bool(pozycja.get("wyliczana")),
        "zakazane_wartosci": _zakazane_wartosci(pozycja),
        "ukryta_domyslnie": pozycja.get("decyzja") in DECYZJE_UKRYTE,
        "starty": {r: (pozycja.get("start") or {}).get(r) for r in ("wlasciciel", "aplikacje")} if isinstance(pozycja.get("start"), dict) else {"wlasciciel": None, "aplikacje": None},
    }
    for klucz in POLA_OPISU_CODE_CLI:
        if klucz in pozycja:
            opis[klucz] = pozycja[klucz]
    # Poziom polityki (`polityka.json`) ma tylko pozycja, której `plik_polityki` i `sciezka_polityki` zgadzają się z jej rodzajem i nazwą (ustawienie albo zmienna).
    sciezka_polityki = sciezka_polityki_pozycji(pozycja.get("rodzaj"), pozycja.get("nazwa"))
    if sciezka_polityki and pozycja.get("plik_polityki") == PLIK_POLITYKI and pozycja.get("sciezka_polityki") == sciezka_polityki and plik in ("ustawienia.json", "zmienne.json"):
        opis["plik_polityki"], opis["sciezka_polityki"] = PLIK_POLITYKI, sciezka_polityki
    if typ == "wybor":
        znaczenie = pozycja.get("znaczenie") if isinstance(pozycja.get("znaczenie"), dict) else {}
        opis["opcje"] = [{"wartosc": str(w), "etykieta": str(znaczenie.get(str(w), w))} for w in pozycja.get("wartosci") or [] if isinstance(w, (str, int, float))]
        if not opis["opcje"] and opis["edytowalne"]:
            opis["edytowalne"], opis["powod"] = False, "Lista wyboru tej pozycji jest pusta."
    if typ == "liczba":
        for granica in ("min", "max"):
            if isinstance(pozycja.get(granica), (int, float)) and not isinstance(pozycja.get(granica), bool):
                opis[granica] = pozycja[granica]
    return opis


def opis_code_cli(repozytorium: Path) -> dict[str, Any]:
    """Sekcja Code CLI katalogu: opisy pól `code-cli:<id>`, grupy w kolejności katalogu (z polskim `tytul` z pola `grupy` katalogu, gdy jest)
    i powód, gdy katalogu brak."""
    pozycje, metryka, blad = czytaj_katalog_code_cli(repozytorium)
    tytuly = metryka.get("grupy") or {}
    pola, grupy, pominiete = [], {}, 0
    for pozycja in pozycje:
        opis = opis_pozycji_code_cli(pozycja)
        if opis is None:
            pominiete += 1
            continue
        pola.append(opis)
        identyfikator_grupy = str(opis.get("grupa") or "inne")
        grupa = grupy.setdefault(identyfikator_grupy, {"grupa": identyfikator_grupy, "liczba": 0, "edytowalne": 0})
        if identyfikator_grupy in tytuly:
            grupa["tytul"] = tytuly[identyfikator_grupy]
        grupa["liczba"] += 1
        grupa["edytowalne"] += int(opis["edytowalne"])
    if blad is None and not pola:
        blad = "Katalog Code CLI nie ma żadnej poprawnej pozycji."
    return {
        "dostepny": blad is None, "powod": blad, "plik": str(plik_katalogu_code_cli(repozytorium)),
        "wersja_code_cli": metryka.get("wersja_silnika"), "grupy": list(grupy.values()), "pola": pola, "pominiete": pominiete,
    }


def _wartosc_w_pliku(dane: Any, czesci: list[str]) -> Any:
    biezacy = dane
    for czesc in czesci:
        if not isinstance(biezacy, dict) or czesc not in biezacy:
            return None
        biezacy = biezacy[czesc]
    return biezacy


def _na_typ_pola(opis: dict[str, Any], surowa: Any) -> Any:
    """Wartość z pliku w postaci kontrolki pola: zmienne (zawsze tekst) jako liczba lub tak/nie, `true`/`false` z JSON jako opcja wyboru."""
    if surowa is None:
        return None
    typ = opis["typ"]
    if typ == "liczba" and isinstance(surowa, str):
        for zamiana in (int, float):
            try:
                return zamiana(surowa)
            except ValueError:
                continue
        return surowa
    if typ == "logiczny" and isinstance(surowa, str):
        return {"1": True, "true": True, "0": False, "false": False}.get(surowa.strip().lower(), surowa)
    if typ == "wybor" and isinstance(surowa, bool):
        return "true" if surowa else "false"
    if typ == "wybor" and isinstance(surowa, (int, float)):
        return str(surowa)
    return surowa


def wartosc_polityki_code_cli(opis: dict[str, Any], pliki: dict[str, Any] | None) -> Any:
    """Wartość pozycji w `polityka.json` (klucz ustawienia albo zmienna w `env`) w postaci kontrolki; `None`, gdy pozycja nie ma poziomu polityki albo nie jest w polityce."""
    sciezka_polityki = opis.get("sciezka_polityki")
    dane = (pliki or {}).get(PLIK_POLITYKI)
    if not sciezka_polityki or not isinstance(dane, dict):
        return None
    return _na_typ_pola(opis, _wartosc_w_pliku(dane, czesci_sciezki_polityki(sciezka_polityki)))


def poziom_pola_code_cli(opis: dict[str, Any], pliki: dict[str, Any] | None) -> str:
    """Poziom, na którym pozycja jest ustawiona: `polityka` (tylko w `polityka.json`), `oba` (błąd walidacji składania: ta sama pozycja w obu plikach)
    albo `miejsce` (w pliku podstawowym albo nieustawiona)."""
    w_polityce = wartosc_polityki_code_cli(opis, pliki) is not None
    if not w_polityce:
        return POZIOM_MIEJSCA
    return POZIOM_OBU if wartosc_podstawowa_code_cli(opis, pliki) is not None else POZIOM_POLITYKI


def wartosc_pola_code_cli(opis: dict[str, Any], pliki: dict[str, Any] | None) -> Any:
    """Bieżąca wartość pozycji Code CLI odczytana z obrazu plików miejsca (`pliki`): z pliku podstawowego, a gdy tam jej nie ma — z `polityka.json`
    (poziom polityki); `None` = pozycja nieustawiona (domyślna Code CLI)."""
    wartosc = wartosc_podstawowa_code_cli(opis, pliki)
    return wartosc if wartosc is not None else wartosc_polityki_code_cli(opis, pliki)


def wartosc_podstawowa_code_cli(opis: dict[str, Any], pliki: dict[str, Any] | None) -> Any:
    """Wartość pozycji w jej pliku podstawowym (poziom miejsca), bez polityki.

    Narzędzie wbudowane to obecność nazwy na liście `wbudowane` (`None`, gdy listy nie ma), flaga logiczna to obecność klucza w `ustaw`,
    a ścieżka „(cały plik)” to cały plik (`None`, gdy pusty)."""
    plik, sciezka = opis["plik"], opis["sciezka"]
    if plik not in PLIKI_MIEJSCA:
        return None
    dane = (pliki or {}).get(plik)
    if not isinstance(dane, dict):
        return None
    if opis.get("rodzaj") == "narzedzie" and plik == "narzedzia.json":
        lista = dane.get(sciezka)
        return opis["nazwa"] in lista if isinstance(lista, list) else None
    if sciezka == SCIEZKA_CALEGO_PLIKU:
        return dane or None
    if sciezka.startswith("("):
        return None
    wartosc = _wartosc_w_pliku(dane, czesci_sciezki(plik, sciezka))
    if plik == "flagi.json" and opis["typ"] == "logiczny" and wartosc is True:
        return True
    return _na_typ_pola(opis, wartosc)


def pola_code_cli_miejsca(code_cli: dict[str, Any], miejsce: dict[str, Any]) -> list[dict[str, Any]]:
    """Opisy pól Code CLI dla jednego miejsca: `wartosc` bieżąca z `pliki`, `start` dla rodzaju miejsca (sprawdzony jak zmiana; wartość
    startowa niepasująca do pliku daje `start: None` i `start_uwaga`) oraz blokada wszystkich pozycji w miejscu dawnego układu."""
    from . import config_zmiany  # config_zmiany importuje ten moduł, więc odwołanie zwrotne dopiero w czasie wywołania.

    rodzaj = rodzaj_miejsca(miejsce.get("projekt"))
    dawny = miejsce.get("uklad") != UKLAD_NOWY
    pliki = miejsce.get("pliki") or {}
    wynik = []
    for opis in code_cli.get("pola", []):
        wpis = {k: v for k, v in opis.items() if k != "starty"}
        wpis["rodzaj_miejsca"] = rodzaj
        wpis["wartosc"] = wartosc_pola_code_cli(opis, pliki)
        if opis.get("sciezka_polityki"):
            wpis["poziom"] = poziom_pola_code_cli(opis, pliki)
        wpis["start"], uwaga = config_zmiany.wartosc_startowa(opis, (opis.get("starty") or {}).get(rodzaj))
        if wpis["start"] is not None and opis["edytowalne"]:
            # Start sprawdzony pełną drogą zmiany (reguły plików i blokady), żeby przycisk „Wartość startowa” nie kończył się odmową.
            try:
                config_zmiany.zastosuj_code_cli(pliki, {opis["pole"]: wpis["start"]}, code_cli)
            except config_zmiany.BladAkcji as blad:
                wpis["start"], uwaga = None, f"Wartość startowa z katalogu nie pasuje do plików miejsca: {blad.komunikat}"
        if uwaga:
            wpis["start_uwaga"] = uwaga
        if dawny and wpis["edytowalne"]:
            wpis["edytowalne"], wpis["powod"] = False, POWOD_DAWNEGO_UKLADU
        wynik.append(wpis)
    return wynik


def zbuduj(u: Ustawienia) -> dict[str, Any]:
    """Katalog opcji i opis pól dla ekranu (odczyt); pozycje Code CLI osobno w kluczu `code_cli`."""
    opcje = opcje_katalogu(u)
    return {
        "opcje": opcje, "pola": opis_pol(opcje, u.danaco_config.repozytorium), "sekcje": sekcje_opis(), "limity": {"sekcja_znakow": MAKS_SEKCJI_ZNAKOW},
        "code_cli": opis_code_cli(u.danaco_config.repozytorium),
    }
