"""Katalog opcji i opis pól miejsca dla ekranu Danaco Config: co można zaznaczyć, z jakiej listy i w jakich granicach.

Dwie części. (1) Pola pliku miejsca (`SCHEMAT`) z listami wyboru: modele (lista w module i modele użyte w miejscach), narzędzia wbudowane, konta
systemu i konta płatnika, dziedziny programów; pole ma w opisie `uklady` (`nowy`, `dawny`), bo miejsce w nowym układzie ma inne pola niż w dawnym
(rodzaje i narzędzia MCP dawnego układu pochodzą z katalogu `profile/`). (2) Pozycje konfiguracji Code CLI z katalogu
`danaco-code-cli-config/opcje/code-cli.json` (`opis_code_cli`), wartości bieżące i startowe dla miejsca (`pola_code_cli_miejsca`). Moduł nie zapisuje
niczego na dysk.
"""

import json
import pwd
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from . import etapy_code_cli
from .config_rejestr import NAZWA, czytaj_json, wczytaj_rejestr
from .tokeny_kont import nazwy_kont
from .ustawienia import KATALOG_PROGRAMOW, WYSILKI_ASYSTENTA, Ustawienia

TRYBY_UPRAWNIEN = ("default", "acceptEdits", "plan", "dontAsk", "bypassPermissions")
ETYKIETY_TRYBOW = {
    "default": "pytania o zgodę", "acceptEdits": "edycje bez pytań", "plan": "tylko plan", "dontAsk": "bez pytań, tylko dozwolone narzędzia",
    "bypassPermissions": "bez pytań o zgodę",
}
UKLAD_NOWY_POLA = ("nowy",)
UKLAD_DAWNY_POLA = ("dawny",)
# Wartości pola `wersja` miejsca to nazwy etapów przyjmowane dziś przez składanie (`etapy_code_cli.NAZWA_ZAPISU`); lista pokazuje etap staging jego nazwą.
ETAPY_WERSJI = (etapy_code_cli.NAZWA_ZAPISU[etapy_code_cli.PRODUKCJA], etapy_code_cli.NAZWA_ZAPISU[etapy_code_cli.STAGING])
ETYKIETY_ETAPOW = {etapy_code_cli.NAZWA_ZAPISU[etapy_code_cli.STAGING]: "staging"}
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
# Wpisy terytorium (ścieżki do zapisu, odczytu i ukrycia oraz adresy sieciowe) wpisuje właściciel: gotowego katalogu wartości nie ma. Reguły wpisu są w
# `config_zmiany` i odpowiadają walidatorowi składania (`code-cli/profiles.py`: `_sciezka_poprawna`, `_siec_poprawna`).
TYP_SCIEZKI = "sciezki"
TYP_ADRESY = "adresy"
ADRESY_SYMBOLICZNE = ("localhost", "link-local", "multicast")
MAKS_WPISOW = 200
MAKS_DLUGOSCI_WPISU = 4096
MAKS_NAZWY = 80
MAKS_DYNAMICZNE = 4000
MAKS_OPISU = 1000
MAKS_SEKCJI_ZNAKOW = 40_000
POZIOMY_WYSILKU = ("low", "medium", "high", "xhigh", "max")
# Listy modeli i narzędzi wbudowanych Code CLI leżą w katalogu opcji repozytorium (`danaco-code-cli-config/opcje/`): `modele.json` to lista wpisów
# `{"nazwa", "od_wersji", "wysilki"}` (albo samych nazw), `narzedzia.json` — lista nazw. Nowy model Code CLI dopisuje się w repozytorium, nie w programie;
# listy w kodzie są zapasem wyłącznie na brak albo nieczytelność pliku.
PLIK_MODELI = Path("opcje") / "modele.json"
PLIK_NARZEDZI = Path("opcje") / "narzedzia.json"
MODELE_ZAPASOWE = ("claude-opus-5-5", "claude-opus-4-8", "claude-sonnet-5-5", "claude-haiku-5-5")
NARZEDZIA_ZAPASOWE = (
    "Agent", "AskUserQuestion", "Bash", "Edit", "Glob", "Grep", "LSP", "Monitor", "NotebookEdit", "Read", "Skill", "TaskCreate",
    "TaskGet", "TaskList", "TaskOutput", "TaskStop", "TaskUpdate", "TodoWrite", "ToolSearch", "WebFetch", "WebSearch", "Write",
)


def _pole(pole: str, etykieta: str, opis: str, typ: str, **reszta: Any) -> dict[str, Any]:
    return {"pole": pole, "etykieta": etykieta, "opis": opis, "typ": typ, **reszta}


# Opis pól pliku miejsca (docs/konfiguracja-code-cli.md, rozdz. 7). `zrodlo` wskazuje listę z `opcje` katalogu zwracanego przez `zbuduj`.
SCHEMAT: tuple[dict[str, Any], ...] = (
    _pole("nazwa", "Nazwa", "Nazwa miejsca wyświetlana na ekranie.", "tekst", maks=MAKS_NAZWY),
    _pole("opis", "Opis", "Do czego służy miejsce; widzi go tylko właściciel.", "tekst", maks=MAKS_OPISU, wielowierszowy=True, uklady=UKLAD_NOWY_POLA),
    _pole("tozsamosc", "Tożsamość modelu", "Tekst, który Code CLI wstawia zamiast fabrycznego zdania o modelu i producencie "
          "(„You are powered by the model named …”). Puste: zdanie fabryczne bez zmian.", "tekst", maks=MAKS_OPISU,
          wielowierszowy=True, uklady=UKLAD_NOWY_POLA),
    _pole("rodzaj", "Rodzaj miejsca", "Profil wzorcowy, z którego miejsce dziedziczy ustawienia.", "wybor", zrodlo="rodzaje", uklady=UKLAD_DAWNY_POLA),
    _pole("serwery", "Serwery", "Serwery, na których miejsce działa.", "wielokrotny", zrodlo="serwery", wymagane=True),
    _pole("konto", "Konto systemowe", "Konto systemu, na którym działa proces miejsca.", "wybor", zrodlo="konta_systemowe"),
    _pole("wersja", "Wersja Code CLI", "Przypięcie, z którego miejsce bierze Code CLI: produkcja albo staging.", "wybor", wartosci=ETAPY_WERSJI, etykiety=ETYKIETY_ETAPOW),
    _pole("model", "Model", "Model używany w miejscu; lista zależy od wersji Code CLI.", "wybor", zrodlo="modele"),
    _pole("wysilek", "Wysiłek", "Poziom wysiłku modelu; puste oznacza, że ustala go aplikacja albo domyślne ustawienie Code CLI.", "wybor", zrodlo="wysilki", pusty_dozwolony=True),
    _pole("limity.czas_s", "Limit czasu (s)", "Najdłuższy czas jednej pracy.", "liczba", min=10, max=86400),
    _pole("limity.kroki", "Limit kroków", "Największa liczba kroków modelu w jednej pracy.", "liczba", min=1, max=1000, uklady=UKLAD_DAWNY_POLA),
    _pole("limity.tury", "Limit tur", "Największa liczba tur (kroków) modelu w jednej pracy.", "liczba", min=1, max=100000, uklady=UKLAD_NOWY_POLA),
    _pole("limity.podagenci_rownolegle", "Podagenci równolegle", "Najwięcej podagentów pracujących naraz; puste: bez limitu z miejsca.", "liczba", min=1, max=1000, uklady=UKLAD_NOWY_POLA),
    _pole("uprawnienia.tryb", "Tryb uprawnień", "Jak Code CLI pyta o zgodę na działania.", "wybor", wartosci=TRYBY_UPRAWNIEN, etykiety=ETYKIETY_TRYBOW, uklady=UKLAD_DAWNY_POLA),
    _pole("narzedzia", "Narzędzia", "Narzędzia wbudowane dostępne modelowi.", "wielokrotny", zrodlo="narzedzia", uklady=UKLAD_DAWNY_POLA),
    _pole("narzedzia_mcp", "Narzędzia MCP", "Narzędzia serwerów MCP dostępne w miejscu (mcp__serwer__narzędzie); serwery dochodzą z rejestru.", "wielokrotny", zrodlo="narzedzia_mcp", uklady=UKLAD_DAWNY_POLA),
    _pole("agenci.wbudowani", "Wbudowani podagenci", "Czy Code CLI może używać wbudowanych typów podagentów.", "logiczny", uklady=UKLAD_DAWNY_POLA),
    _pole("agenci.rownolegle", "Podagenci równolegle", "Najwięcej podagentów pracujących naraz.", "liczba", min=1, max=1000, uklady=UKLAD_DAWNY_POLA),
    _pole("terytorium.zakres", "Zakres terytorium", "Projekt (własne granice) albo cały serwer.", "wybor", wartosci=ZAKRESY),
    _pole("terytorium.komputer", "Tunel do komputera", "Czy miejsce może łączyć się z komputerem właściciela.", "logiczny"),
    _pole("terytorium.zapis", "Katalogi do zapisu", "Katalogi, w których proces może zapisywać. Wpisz pełną ścieżkę i dodaj ją do listy.", TYP_SCIEZKI, pusty_dozwolony=True),
    _pole("terytorium.odczyt", "Katalogi do odczytu", "Dodatkowe katalogi widoczne dla procesu. Wpisz pełną ścieżkę i dodaj ją do listy.", TYP_SCIEZKI, pusty_dozwolony=True),
    _pole("terytorium.ukryte", "Katalogi ukryte", "Katalogi niewidoczne dla procesu. Wpisz pełną ścieżkę i dodaj ją do listy.", TYP_SCIEZKI, pusty_dozwolony=True),
    _pole("terytorium.siec", "Adresy sieciowe", "Adresy sieci dozwolone dla procesu: adres IP, sieć w zapisie CIDR (np. 10.0.0.0/8) albo localhost, link-local, multicast. Brak pola nie ogranicza ruchu, a pusta lista (po usunięciu ostatniego wpisu) odcina całą sieć.", TYP_ADRESY, pusty_dozwolony=True),
    _pole("izolacja.bwrap", "Sandbox (bwrap)", "Czy Code CLI w tym miejscu działa w pełnym sandboxie. „Nie” nie wyłącza osłony, którą daje ukrycie zasad zarządzanych poniżej: ona też korzysta z sandboxu.", "logiczny"),
    _pole("izolacja.ukryj_polityke_anthropic", "Ukryj zasady zarządzane dostawcy modelu", "Czy Code CLI w tym miejscu widzi pusty katalog /etc/claude-code zamiast zasad zarządzanych dostawcy modelu (wtedy zasady zarządzane pochodzą z samego miejsca). Wyłączenie przywraca zasady dostawcy w tym miejscu.", "logiczny"),
    _pole("programy.wszystkie", "Wszystkie programy", "Cały katalog programów Danaco zamiast wybranych dziedzin.", "logiczny", uklady=UKLAD_DAWNY_POLA),
    _pole("programy.dziedziny", "Dziedziny programów", "Dziedziny katalogu programów widoczne dla miejsca.", "wielokrotny", zrodlo="dziedziny_programow", uklady=UKLAD_DAWNY_POLA),
    _pole("konta", "Konta płatnika", "Konta Claude właściciela w kolejności użycia; po limicie uruchomienie przechodzi na następne.", "wielokrotny", zrodlo="konta_claude", kolejnosc=True, uklady=UKLAD_DAWNY_POLA),
    _pole("konta_modelu", "Konta płatnika", "Konta Claude właściciela w kolejności użycia; po limicie uruchomienie przechodzi na następne.", "wielokrotny", zrodlo="konta_claude", kolejnosc=True, uklady=UKLAD_NOWY_POLA),
    _pole("pamiec.dni", "Pamięć sesji (dni)", "Jak długo Code CLI zachowuje sesje.", "liczba", min=1, max=365),
    _pole("pamiec.automatyczna", "Pamięć automatyczna", "Czy Code CLI zapisuje własne notatki między sesjami.", "logiczny"),
    _pole("polityka", "Polityka zarządzana", "Własna polityka miejsca albo polityka serwera.", "wybor", wartosci=POLITYKI, uklady=UKLAD_DAWNY_POLA),
    _pole("tresc.zrodlo", "Źródło instrukcji", "Instrukcja z plików miejsca albo zarządzana przez aplikację.", "wybor", wartosci=ZRODLA_TRESCI, uklady=UKLAD_DAWNY_POLA),
    _pole("tresc.dynamiczne", "Część zmienna instrukcji", "Tekst po znaczniku granicy instrukcji; pola {konto}, {serwer}, {data} wypełnia aplikacja.", "tekst", maks=MAKS_DYNAMICZNE, wielowierszowy=True, uklady=UKLAD_DAWNY_POLA),
)


def pola_ukladu(uklad: str) -> tuple[str, ...]:
    """Identyfikatory pól opisu, które dotyczą miejsca w podanym układzie (`nowy` albo `dawny`)."""
    return tuple(p["pole"] for p in SCHEMAT if uklad in p.get("uklady", ("nowy", "dawny")))

POLA_NIEEDYTOWALNE = {
    "programy.programy": "Pojedyncze programy wpisuje się w profilu rodzaju albo w pliku miejsca (pole programy).",
    "hooki": "Hooki wynikają z profilu rodzaju (klucz z_polityki_serwera), nie z pliku miejsca.",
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


def _czytaj_liste(repozytorium: Path, plik: Path) -> list[Any] | None:
    """Lista z pliku katalogu opcji; `None`, gdy pliku nie ma albo nie jest listą JSON (wtedy obowiązuje zapas w kodzie)."""
    try:
        dane = json.loads((repozytorium / plik).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dane if isinstance(dane, list) else None


def _wpis_modelu(nazwa: str, od_wersji: Any = None, wysilki: Any = None) -> dict[str, Any]:
    poziomy = [w for w in wysilki if isinstance(w, str) and w in POZIOMY_WYSILKU] if isinstance(wysilki, list) else list(POZIOMY_WYSILKU)
    return {"wartosc": nazwa, "od_wersji": od_wersji if isinstance(od_wersji, str) and od_wersji else None, "wysilki": poziomy}


def _modele(repozytorium: Path, uzyte: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """Modele do wyboru z `opcje/modele.json` (nazwa, wersja Code CLI, od której model działa, poziomy wysiłku) — zapas w kodzie tylko na brak pliku —
    oraz modele, które miejsca mają już wpisane (żeby wartość z pliku nie była „spoza listy”)."""
    wpisy = _czytaj_liste(repozytorium, PLIK_MODELI)
    wynik: dict[str, dict[str, Any]] = {}
    for wpis in wpisy if wpisy is not None else MODELE_ZAPASOWE:
        if isinstance(wpis, str) and wpis:
            wynik.setdefault(wpis, _wpis_modelu(wpis))
        elif isinstance(wpis, dict) and isinstance(wpis.get("nazwa"), str) and wpis["nazwa"]:
            wynik.setdefault(wpis["nazwa"], _wpis_modelu(wpis["nazwa"], wpis.get("od_wersji"), wpis.get("wysilki")))
    for nazwa in uzyte:
        wynik.setdefault(nazwa, _wpis_modelu(nazwa))
    return list(wynik.values())


def _narzedzia(repozytorium: Path) -> list[dict[str, Any]]:
    """Narzędzia wbudowane Code CLI z `opcje/narzedzia.json`; zapas w kodzie tylko na brak pliku."""
    wpisy = _czytaj_liste(repozytorium, PLIK_NARZEDZI)
    return _lista_nazw(wpisy) if wpisy is not None else [{"wartosc": n} for n in NARZEDZIA_ZAPASOWE]


def _modele_miejsc(u: Ustawienia) -> tuple[str, ...]:
    """Modele wpisane w `profile.json` miejsc z rejestru (puste, gdy rejestru nie da się odczytać)."""
    try:
        miejsca = wczytaj_rejestr(u).miejsca.values()
    except OSError:
        return ()
    return tuple(sorted({m for w in miejsca for m in [(w.get("pola") or {}).get("model")] if isinstance(m, str) and m}))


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
        "modele": _modele(repozytorium, _modele_miejsc(u)),
        "narzedzia": _narzedzia(repozytorium),
        "narzedzia_mcp": _narzedzia_mcp(repozytorium),
        "rodzaje": _rodzaje(repozytorium),
        "serwery": [{"wartosc": s} for s in sorted({u.serwer, *(s.serwer for s in u.sasiedzi)})],
        "konta_systemowe": _konta_systemowe(),
        "konta_claude": [{"wartosc": n} for n in nazwy_kont(u.asystent.tokeny)],
        "dziedziny_programow": _dziedziny_programow(),
    }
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
    wynik += [_pole(nazwa, nazwa, powod, "tekst", edytowalne=False, powod=powod, uklady=UKLAD_DAWNY_POLA) for nazwa, powod in POLA_NIEEDYTOWALNE.items()]
    return wynik


def sekcje_opis() -> list[dict[str, str]]:
    return [{"sekcja": s, "etykieta": OPISY_SEKCJI[s][0], "opis": OPISY_SEKCJI[s][1]} for s in SEKCJE_TRESCI]


# ---------------------------------------------------------------- katalog pozycji konfiguracji Code CLI (`opcje/code-cli.json`)

# Plik katalogu: `opcje/code-cli.json` (jedyne źródło; dawny plik zapasowy sprzed zmiany nazw nie jest już czytany).
PLIKI_KATALOGU_CODE_CLI = (Path("opcje") / "code-cli.json",)
FORMAT_KATALOGU_CODE_CLI = 1
MAKS_KATALOGU_CODE_CLI_B = 16 << 20
PRZEDROSTEK_CODE_CLI = "code-cli:"
PLIKI_MIEJSCA = ("profile.json", "zmienne.json", "ustawienia.json", "flagi.json", "narzedzia.json", "hooki.json", "skille.json", "instrukcja.json", "polityka.json")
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
# Wartość `ustawia_silnik` pola `decyzja` (i pola `domyslna_silnika` pozycji) to klucze danych katalogu `opcje/code-cli.json` w repozytorium konfiguracji;
# ich nazwy zmienia etap konfiguracji Code CLI planu zmiany nazw, więc program czyta je w dotychczasowym brzmieniu.
DECYZJE_UKRYTE = ("nie_dotyczy", "ustawia_silnik")
# Pozycje katalogu Code CLI, które w panelu są listą wyboru skilli z katalogu `skills/` (pole `lista_wyboru`: `skille` albo `polecenia`).
KATALOG_SKILLI = "skills"
LISTY_SKILLI_CODE_CLI = {"pole_profilu:skille": "skille", "pole_profilu:polecenia": "polecenia"}
MAKS_NAGLOWKA_SKILLA_B = 8192
MAKS_OPISU_SKILLA = 200
# Projekt sesji Danaco Official (dawniej „wlasciciel”). Po zmianie nazw F8.1 projekt nazywa się `danaco-official` (jedyny z przedrostkiem
# `danaco-` w nazwie), katalog configu to `danaco-official-config`, a katalog magazynu `profiles/danaco-official`.
PROJEKT_WLASCICIELA = "danaco-official"
UKLAD_NOWY = "nowy"
POWOD_DAWNEGO_UKLADU = "To miejsce czeka na przeniesienie do nowego układu, więc na razie można je tylko oglądać."
POWOD_USTAWIA_CODE_CLI = "Wartość ustawia sam Code CLI; nie podaje się jej w konfiguracji miejsca."
POWOD_BEZ_PLIKU = "Ta pozycja dotyczy dawnych szablonów miejsc; w obecnym układzie miejsc się jej nie ustawia."
POWOD_NIEEDYTOWALNA = "Tej pozycji nie ustawia się w panelu."
POWOD_WYLICZANA = "Tę wartość Code CLI tworzy z innego pola tego miejsca, więc ustawia się ją tam."
# Pola katalogu przenoszone do opisu bez zmian (prosty opis dla właściciela i pomocnicze dane kontrolek); nazwy pól pozycji katalogu się nie zmieniają.
# `dla_nas` (co pozycja znaczy na naszych serwerach) i `skutki` (skutek każdej wartości: true/false, wartości wyboru, wiecej/mniej, ustawione/puste) to objaśnienia dla właściciela;
# `temat` (identyfikator z listy `tematy` katalogu) wyznacza pozycję menu panelu.
POLA_OPISU_CODE_CLI = ("co_robi", "polecam", "dlaczego", "grupa", "decyzja", "domyslna_silnika", "opis_wartosci", "znaczenie", "istnieje_w_wersji", "wielowierszowy",
                       "dla_nas", "skutki", "temat")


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
    """Plik katalogu Code CLI w repozytorium: `opcje/code-cli.json` (ścieżka jest zwracana także wtedy, gdy pliku nie ma, żeby komunikat ją wskazał)."""
    return repozytorium / PLIKI_KATALOGU_CODE_CLI[0]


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
    # Wersja Code CLI katalogu: klucz `cli_version` (nazwa z planu zmiany nazw) albo dotychczasowy `wersja_silnika`.
    metryka = {k: dane.get(k) for k in ("opis", "miejsca_wlasciciela")}
    metryka["wersja_cli"] = dane.get("cli_version") or dane.get("wersja_silnika")
    # Tytuły grup: obiekt {identyfikator grupy: polski tytuł}; wpisy innego kształtu są pomijane.
    grupy = dane.get("grupy")
    metryka["grupy"] = {g: t.strip() for g, t in grupy.items() if isinstance(g, str) and isinstance(t, str) and t.strip()} if isinstance(grupy, dict) else {}
    # Tematy: uporządkowana lista [{id, tytul}] — kolejność, w jakiej panel pokazuje menu (z góry na dół); wpisy innego kształtu są pomijane.
    tematy = dane.get("tematy")
    metryka["tematy"] = [{"id": t["id"], "tytul": t["tytul"].strip()} for t in tematy if isinstance(t, dict) and isinstance(t.get("id"), str)
                         and isinstance(t.get("tytul"), str) and t["tytul"].strip()] if isinstance(tematy, list) else []
    return [p for p in dane["pozycje"] if isinstance(p, dict)], metryka, None


def _powod_blokady(pozycja: dict[str, Any]) -> str | None:
    """Powód, dla którego pozycji nie ustawia się w panelu, albo `None`, gdy jest edytowalna."""
    powod = pozycja.get("powod") if isinstance(pozycja.get("powod"), str) and pozycja.get("powod") else None
    if pozycja.get("zabronione"):
        return powod or "Pozycja zabroniona w katalogu Code CLI."
    if pozycja.get("wyliczana"):
        return powod or POWOD_WYLICZANA
    if pozycja.get("plik") == BEZ_PLIKU:
        return powod or POWOD_BEZ_PLIKU
    if pozycja.get("plik") not in PLIKI_MIEJSCA:
        return "Tej pozycji nie da się zapisać w plikach miejsca."
    if pozycja.get("typ") not in TYPY_CODE_CLI:
        return "Panel nie umie jeszcze ustawiać pozycji tego rodzaju."
    # Pozycja z decyzją `ustawia_silnik` jest ustawialna jak każda inna: Code CLI zapisuje własną wartość w czasie pracy, ale wpis w pliku miejsca jest
    # technicznie możliwy, a jego przyjęcie rozstrzyga składanie z próbą (podgląd). Pozycje, których składanie nie przyjmuje, dostają konkretny powód niżej.
    if pozycja.get("edytowalna") is not True and pozycja.get("decyzja") != "ustawia_silnik":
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


def _dodaj_zrodla_wyliczanych(pola: list[dict[str, Any]]) -> None:
    """Pozycji wyliczanej przez składanie dopisuje pole, przy którym się ją ustawia (`zrodlo_id`, `zrodlo_nazwa`): edytowalna pozycja z tym samym plikiem
    i ścieżką albo z ich nadrzędną ścieżką (np. `limity` dla `limity.tury`), a jej powód dostaje nazwę pola, jeśli katalog nie podał własnego."""
    edytowalne = [o for o in pola if o["edytowalne"] and not o["wyliczana"] and o["plik"] in PLIKI_MIEJSCA and o["rodzaj"] != "narzedzie"]
    for opis in pola:
        if not opis["wyliczana"] or opis["plik"] not in PLIKI_MIEJSCA:
            continue
        sciezka = opis["sciezka"]
        kandydaci = [o for o in edytowalne if o["plik"] == opis["plik"] and (o["sciezka"] == sciezka or sciezka.startswith(o["sciezka"] + "."))]
        if not kandydaci:
            continue
        zrodlo = max(kandydaci, key=lambda o: len(o["sciezka"]))
        opis["zrodlo_id"], opis["zrodlo_nazwa"] = zrodlo["id"], zrodlo["nazwa"]
        if opis["powod"] == POWOD_WYLICZANA:
            opis["powod"] = f"Tę wartość Code CLI tworzy z pola „{zrodlo['nazwa']}”, więc ustawia się ją tam."


def _naglowek_skilla(plik: Path) -> dict[str, str]:
    """Pola `description` i `disable-model-invocation` z nagłówka (między wierszami „---”) pliku `SKILL.md`; pusty obiekt, gdy nagłówka brak lub plik jest nieczytelny."""
    try:
        with plik.open(encoding="utf-8") as otwarty:
            wiersze = otwarty.read(MAKS_NAGLOWKA_SKILLA_B).splitlines()
    except (OSError, UnicodeDecodeError):
        return {}
    if not wiersze or wiersze[0].strip() != "---":
        return {}
    wynik: dict[str, str] = {}
    for wiersz in wiersze[1:]:
        if wiersz.strip() == "---":
            break
        klucz, dwukropek, wartosc = wiersz.partition(":")
        if dwukropek and klucz.strip() in ("description", "disable-model-invocation"):
            wynik[klucz.strip()] = wartosc.strip().strip('"')
    return wynik


def skille_katalogu(repozytorium: Path, polecenia_miejsc: Iterable[str] = ()) -> dict[str, list[dict[str, Any]]]:
    """Listy wyboru pól `skille` i `polecenia` z katalogu `skills/` repozytorium konfiguracji: polecenie właściciela (menu po ukośniku) to skill z nagłówkiem
    `disable-model-invocation: true` (tak go tworzy `code-cli/generuj-skille-polecen.py`) albo skill wpisany na liście `polecenia` któregoś miejsca, reszta to
    skille wiedzy. Pozycja: `{wartosc, etykieta, opis}`; katalog bez `SKILL.md` i dowiązania symboliczne są pomijane."""
    korzen = repozytorium / KATALOG_SKILLI
    wpisane = {n for n in polecenia_miejsc if isinstance(n, str)}
    wynik: dict[str, list[dict[str, Any]]] = {"skille": [], "polecenia": []}
    for katalog in sorted(korzen.iterdir()) if korzen.is_dir() else []:
        plik = katalog / "SKILL.md"
        if katalog.is_symlink() or not katalog.is_dir() or not NAZWA.match(katalog.name) or not plik.is_file():
            continue
        naglowek = _naglowek_skilla(plik)
        opis = naglowek.get("description", "")
        pozycja = {"wartosc": katalog.name, "etykieta": katalog.name, "opis": opis.split(". ")[0][:MAKS_OPISU_SKILLA]}
        polecenie = naglowek.get("disable-model-invocation") == "true" or katalog.name in wpisane
        wynik["polecenia" if polecenie else "skille"].append(pozycja)
    return wynik


def _dodaj_listy_skilli(pola: list[dict[str, Any]], repozytorium: Path, polecenia_miejsc: Iterable[str]) -> None:
    """Pozycjom `skille` i `polecenia` (plik `skille.json`) dopisuje listę wyboru (`lista_wyboru`, `opcje`) z katalogu skilli; pusta lista wyboru blokuje pozycję."""
    skille = skille_katalogu(repozytorium, polecenia_miejsc)
    for opis in pola:
        rodzaj = LISTY_SKILLI_CODE_CLI.get(opis["id"])
        if rodzaj is None or not opis["edytowalne"]:
            continue
        if not skille[rodzaj]:
            opis["edytowalne"], opis["powod"] = False, "Lista wyboru tej pozycji jest pusta: w katalogu skilli nie ma pasujących pozycji."
            continue
        opis["lista_wyboru"], opis["opcje"] = rodzaj, skille[rodzaj]


PLIK_ZMIENNYCH_WSPOLNYCH = Path("profile") / "zmienne-wspolne.json"


def zmienne_wspolne(repozytorium: Path) -> dict[str, str]:
    """Zmienne środowiska wspólne wszystkich miejsc (`profile/zmienne-wspolne.json`, pole `ustaw`); składanie dokłada je do `zmienne.json` każdego miejsca,
    więc panel pokazuje je jako ustawione. Brak albo błąd pliku to brak zmiennych wspólnych (składanie samo zgłosi błąd pliku)."""
    try:
        dane = json.loads((repozytorium / PLIK_ZMIENNYCH_WSPOLNYCH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    ustaw = dane.get("ustaw") if isinstance(dane, dict) else None
    return {k: v for k, v in ustaw.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(ustaw, dict) else {}


def opis_code_cli(repozytorium: Path, polecenia_miejsc: Iterable[str] = ()) -> dict[str, Any]:
    """Sekcja Code CLI katalogu: opisy pól `code-cli:<id>`, grupy w kolejności katalogu (z polskim `tytul` z pola `grupy` katalogu, gdy jest)
    i powód, gdy katalogu brak. `polecenia_miejsc` to nazwy z list `polecenia` w `skille.json` miejsc (źródło listy wyboru poleceń obok katalogu skilli)."""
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
    _dodaj_zrodla_wyliczanych(pola)
    _dodaj_listy_skilli(pola, repozytorium, polecenia_miejsc)
    if blad is None and not pola:
        blad = "Katalog Code CLI nie ma żadnej poprawnej pozycji."
    return {
        "dostepny": blad is None, "powod": blad, "plik": str(plik_katalogu_code_cli(repozytorium)),
        "wersja_code_cli": metryka.get("wersja_cli"), "grupy": list(grupy.values()), "tematy": metryka.get("tematy") or [], "pola": pola, "pominiete": pominiete,
        "zmienne_wspolne": zmienne_wspolne(repozytorium),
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
        wspolna = (code_cli.get("zmienne_wspolne") or {}).get(opis["nazwa"]) if opis.get("rodzaj") in ("zmienna", "zmienna_ogolna") else None
        if wspolna is not None:
            # Zmienna wspólna wszystkich miejsc działa w tym miejscu, choć nie ma jej w plikach miejsca: panel pokazuje ją jako ustawioną.
            wpis["wspolna"] = wspolna
            if wpis["wartosc"] is None:
                wpis["wartosc"] = _na_typ_pola(opis, wspolna)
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
        "code_cli": opis_code_cli(u.danaco_config.repozytorium, _polecenia_miejsc(u)),
    }


def _polecenia_miejsc(u: Ustawienia) -> list[str]:
    """Nazwy z list `polecenia` w plikach `skille.json` wszystkich miejsc rejestru (bez powtórzeń); pusta lista, gdy rejestru nie da się odczytać."""
    try:
        miejsca = wczytaj_rejestr(u).miejsca.values()
    except OSError:
        return []
    nazwy: dict[str, None] = {}
    for miejsce in miejsca:
        lista = ((miejsce.get("pliki") or {}).get("skille.json") or {}).get("polecenia")
        for nazwa in lista if isinstance(lista, list) else []:
            if isinstance(nazwa, str):
                nazwy[nazwa] = None
    return list(nazwy)
