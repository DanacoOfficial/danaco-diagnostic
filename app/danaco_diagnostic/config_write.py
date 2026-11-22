# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Odczyt miejsca do edycji i bezpieczny zapis konfiguracji miejsca z panelu: propozycja, kontrola, zatwierdzenie w git, złożenie, publikacja.

Kolejność zapisu (każdy krok może zakończyć się odmową bez śladu w repozytorium):
1. propozycja (`przygotuj_propozycje`): zmiany pól sprawdzone wobec katalogu opcji, pliki kandydata złożone programem
   `danaco-code-cli` w nakładce (`config_nakladka`), całość zapisana w pliku propozycji (ważnym 30 minut) razem ze znacznikiem
   wersji miejsca; treść propozycji nie trafia do tokenów akcji ani do dziennika napraw;
2. zapis (`zapisz`): blokada zapisu, kontrola stanu repozytorium (gałąź, brak trwającej operacji git, brak ręcznych zmian w katalogu
   miejsca), zgodność znacznika wersji, ponowne złożenie kandydata na bieżących plikach, zapis plików, zatwierdzenie z autorem
   (właściciel albo agent) w stopce, złożenie konfiguracji z próbą Code CLI; gdy próba się nie powiedzie, zmiana jest cofnięta
   zatwierdzeniem odwracającym, a poprzednia działająca konfiguracja złożona zostaje (przywraca ją `danaco-code-cli render`);
3. publikacja (`opublikuj`): wypchnięcie zatwierdzenia do repozytorium zdalnego, z którego drugi serwer pobiera konfigurację
   (`wdroz`); niepowodzenie publikacji nie cofa zmiany, tylko jest zgłoszone w wyniku.
"""

import contextlib
import copy
import hashlib
import json
import os
import re
import secrets
import stat
import time
from pathlib import Path
from typing import Any

from . import config_account_files, config_account_write, config_git, config_history as config_historia, config_directory as config_katalog, config_overlay as config_nakladka, config_registry as config_rejestr, config_changes as config_zmiany, explorer as eksplorator
from .config_git import (
    PLIKI_NOWEGO_UKLADU, PLIKI_USUWANE_PRZY_COFNIECIU, PREFIKS_TEMATU, STOPKA_COFNIETO, STOPKA_ZATWIERDZIL, STOPKA_ZMIENIL, UKLAD_DAWNY, UKLAD_NOWY,
    WZOR_COMMITU, blokada_zapisu,
    git, git_lub_blad, katalog_miejsca_wzgledny, ostatnie_wiersze, plik_dozwolony, rozbierz_plik_miejsca, sprawdz_stan_repozytorium,
    uruchom_polaczone, usuwalny_przy_cofnieciu, wersja_sciezki,
)
from .context import BladZrodla, Kontekst, iso
from .explorer import BladPliku
from .files import zapisz_atomowo, zapisz_atomowo_w_katalogu
from .outside_sandbox import uruchom as uruchom_poza_sandbox
from .settings import Ustawienia
from .authentication import BladAkcji

AUTORZY = ("danaco_official", "agent")
ETYKIETY_AUTOROW = {"danaco_official": "Danaco Official", "agent": "agent"}
WAZNOSC_PROPOZYCJI_S = 1800
MAKS_PROPOZYCJI = 20
LIMIT_ZLOZENIA_S = 240.0
WZOR_IDENTYFIKATORA_PROPOZYCJI = re.compile(r"^[0-9a-f]{32}\Z")
WZOR_MIEJSCA = re.compile(r"^([a-z0-9]+(?:-[a-z0-9]+)*)/([a-z0-9]+(?:-[a-z0-9]+)*)\Z")
POLA_BEZPIECZENSTWA = ("uprawnienia.tryb", "terytorium.zakres", "terytorium.komputer", "terytorium.zapis", "terytorium.odczyt", "terytorium.ukryte", "terytorium.siec", "izolacja.bwrap", "izolacja.ukryj_polityke_anthropic", "konto", "polityka", "rodzaj")
# Pozycje Code CLI w tych plikach zmieniają uprawnienia, hooki, narzędzia, flagi procesu albo politykę zarządzaną miejsca (`polityka.json`, także
# przeniesienie pozycji do niej i z niej), więc zmiana ma ryzyko średnie.
PLIKI_BEZPIECZENSTWA_CODE_CLI = ("ustawienia.json", "hooki.json", "narzedzia.json", "flagi.json", "polityka.json")
POLA_MIEJSCA_BEZPIECZENSTWA = ("uprawnienia", "terytorium", "konto", "polityka", "rodzaj", "szablon", "izolacja", "wyjatek")
PRZEDROSTEK_CODE_CLI = "code-cli:"
POWOD_DAWNEGO_UKLADU = "miejsce czeka na przeniesienie do nowego układu"
# Pola najwyższego poziomu `profile.json` w układzie nowym (schemat konfiguracji miejsca); pozostałe pola dawnego pliku miejsca mają tam
# swoje miejsce w innych plikach i ustawia się je jako pozycje Code CLI.
POLA_MIEJSCA_NOWEGO_UKLADU = (
    "nazwa", "opis", "serwery", "konto", "wersja", "model", "wysilek", "limity", "terytorium", "izolacja", "zrodla_ustawien",
    "konta_modelu", "pamiec", "jednostka", "szablon", "tozsamosc",
)
# Dokładna lista pól zagnieżdżonych `profile.json` według walidatora składania (`SCHEMAT_MIEJSCA`): pole spoza listy jest odrzucane już przy podglądzie,
# a nie dopiero przez składanie (np. dawne `limity.kroki` i `agenci.rownolegle` ze starego edytora).
PODPOLA_MIEJSCA_NOWEGO_UKLADU = {
    "limity": ("czas_s", "tury", "podagenci_rownolegle"),
    "terytorium": ("zakres", "zapis", "odczyt", "ukryte", "siec", "komputer", "maszyny"),
    "izolacja": ("bwrap", "ukryj_polityke_anthropic"),
    "pamiec": ("dni", "automatyczna"),
    "jednostka": ("nazwy", "zainstaluj"),
}


def pole_poza_schematem_miejsca(pole: str) -> bool:
    """Czy nazwa pola (z kropkami) nie należy do `profile.json` w nowym układzie: pole najwyższego poziomu spoza listy albo podpole spoza listy obiektu."""
    czesci = str(pole).split(".")
    if czesci[0] not in POLA_MIEJSCA_NOWEGO_UKLADU:
        return True
    dozwolone = PODPOLA_MIEJSCA_NOWEGO_UKLADU.get(czesci[0])
    return dozwolone is not None and len(czesci) > 1 and czesci[1] not in dozwolone


def rozbierz_miejsce(wartosc: Any) -> tuple[str, str]:
    if not isinstance(wartosc, str) or not (dopasowanie := WZOR_MIEJSCA.match(wartosc)):
        raise BladAkcji("zle-zadanie", "Miejsce trzeba wskazać w postaci projekt/miejsce (małe litery, cyfry, myślniki).")
    return dopasowanie.group(1), dopasowanie.group(2)


def _autor(wartosc: Any) -> str:
    if wartosc is None:
        return "danaco_official"
    if wartosc not in AUTORZY:
        raise BladAkcji("zle-zadanie", "Autor zmiany to „danaco_official” albo „agent”.")
    return str(wartosc)


def _wczytaj_pola(u: Ustawienia, projekt: str, miejsce: str) -> dict[str, Any]:
    katalog = config_rejestr.katalog_miejsca(u, projekt, miejsce)
    if config_account_files.is_account_directory(katalog):
        pliki, bledy = config_rejestr.wczytaj_pliki_miejsca(katalog, UKLAD_NOWY)
        if bledy and any(b.startswith("profile.json:") for b in bledy):
            raise BladAkcji("cel-niedozwolony", f"Plik konta {projekt}/{miejsce} jest nieczytelny: {'; '.join(bledy)}")
        return pliki["profile.json"]
    plik = katalog / config_zmiany.NAZWA_PLIKU_MIEJSCA
    try:
        pola = json.loads(plik.read_text(encoding="utf-8"))
    except FileNotFoundError as blad:
        raise BladAkcji("cel-zmienil-sie", f"Miejsce {projekt}/{miejsce} nie istnieje w rejestrze. Odśwież stronę.") from blad
    except (OSError, ValueError) as blad:
        raise BladAkcji("cel-niedozwolony", f"Plik miejsca {projekt}/{miejsce} jest nieczytelny: {blad}") from blad
    if not isinstance(pola, dict):
        raise BladAkcji("cel-niedozwolony", f"Plik miejsca {projekt}/{miejsce} nie jest obiektem JSON.")
    return pola


def _tresc_sekcji(u: Ustawienia, projekt: str, miejsce: str, sekcja: str) -> str | None:
    try:
        return (config_rejestr.katalog_miejsca(u, projekt, miejsce) / "tresc" / f"{sekcja}.md").read_text(encoding="utf-8")
    except OSError:
        return None


def _obraz(u: Ustawienia, projekt: str, miejsce: str) -> tuple[str, dict[str, dict[str, Any]]]:
    """Układ miejsca i jego pliki (dziewięć obiektów, brak pliku = `{}`); nieczytelny plik nowego układu to odmowa zmiany."""
    uklad = config_rejestr.uklad_miejsca(u, projekt, miejsce)
    if uklad == UKLAD_DAWNY:
        return uklad, {**{n: {} for n in PLIKI_NOWEGO_UKLADU}, "profile.json": _wczytaj_pola(u, projekt, miejsce)}
    pliki, bledy = config_rejestr.wczytaj_pliki_miejsca(config_rejestr.katalog_miejsca_w_ukladzie(u, projekt, miejsce, uklad), uklad)
    if bledy:
        raise BladAkcji("cel-niedozwolony", f"Pliki miejsca {projekt}/{miejsce} są nieczytelne: {'; '.join(bledy)}")
    return uklad, pliki


def wersja_miejsca(u: Ustawienia, projekt: str, miejsce: str) -> str:
    """Znacznik wersji miejsca do kontroli równoczesnej zmiany. Dawny układ: pełny skrót ostatniego zatwierdzenia katalogu miejsca. Nowy układ:
    ten skrót i skrót treści wszystkich dziewięciu plików (z brakiem pliku i dowiązaniem włącznie), więc zmiana dowolnego pliku miejsca, także
    niezatwierdzona, zmienia znacznik."""
    uklad = config_rejestr.uklad_miejsca(u, projekt, miejsce)
    zatwierdzenie = wersja_sciezki(u, katalog_miejsca_wzgledny(projekt, miejsce, uklad)) or "brak"
    if uklad == UKLAD_DAWNY:
        return zatwierdzenie
    katalog = config_rejestr.katalog_miejsca_w_ukladzie(u, projekt, miejsce, uklad)
    suma = hashlib.sha256()
    for nazwa in PLIKI_NOWEGO_UKLADU:
        plik = katalog / (config_account_files.actual_name(nazwa) if config_account_files.is_account_directory(katalog) else nazwa)
        try:
            tresc = b"dowiazanie" if plik.is_symlink() else plik.read_bytes()
        except FileNotFoundError:
            tresc = b"brak"
        except OSError:
            tresc = b"nieczytelny"
        suma.update(nazwa.encode("utf-8") + b"\0" + hashlib.sha256(tresc).digest())
    # Wejścia składania spoza katalogu miejsca (instrukcja i bloki, polityka serwera, rejestr MCP): zmiana któregokolwiek zmienia znacznik wersji.
    pliki, _ = config_rejestr.wczytaj_pliki_miejsca(katalog, uklad)
    for sciezka in config_rejestr.wejscia_skladania(u, pliki):
        try:
            tresc = (u.danaco_config.korzen / sciezka).read_bytes()
        except OSError:
            tresc = b"brak"
        suma.update(sciezka.encode("utf-8") + b"\0" + hashlib.sha256(tresc).digest())
    return f"{zatwierdzenie}:{suma.hexdigest()[:16]}"


def serializuj_plik(dane: dict[str, Any]) -> str:
    """Plik nowego układu miejsca w formacie repozytorium."""
    return json.dumps(dane, ensure_ascii=False, indent=2) + "\n"


# --- odczyt miejsca do edycji ---------------------------------------------------------------------------------------


def szczegoly_miejsca(u: Ustawienia, identyfikator: Any) -> dict[str, Any]:
    """Pola, pliki miejsca z układem, pełna treść sekcji (tylko układ dawny), znacznik wersji, konfiguracja złożona na tym serwerze i ostatnie
    zmiany jednego miejsca. `pliki` to dziewięć plików nowego układu (w dawnym tylko `profile.json`, reszta pusta), `bledy_plikow` — pliki
    nowego układu, których nie da się odczytać (zapis jest wtedy wstrzymany)."""
    projekt, miejsce = rozbierz_miejsce(identyfikator)
    wersja = wersja_miejsca(u, projekt, miejsce)
    pola = _wczytaj_pola(u, projekt, miejsce)
    uklad = config_rejestr.uklad_miejsca(u, projekt, miejsce)
    pliki, bledy = config_rejestr.wczytaj_pliki_miejsca(config_rejestr.katalog_miejsca_w_ukladzie(u, projekt, miejsce, uklad), uklad)
    pliki["profile.json"] = pola
    sekcje = []
    for opis in config_katalog.sekcje_opis() if uklad == UKLAD_DAWNY else ():
        surowa = _tresc_sekcji(u, projekt, miejsce, opis["sekcja"])
        tresc = config_rejestr.tresc_sekcji(surowa) if surowa is not None else ""
        sekcje.append({**opis, "istnieje": surowa is not None, "tresc": tresc, "wypelniona": bool(tresc), "znaki": len(tresc)})
    zlozone = config_rejestr.stan_zlozony(u, projekt, miejsce)
    return {
        "id": f"{projekt}/{miejsce}", "projekt": projekt, "miejsce": miejsce, "uklad": uklad, "pola": pola, "pliki": pliki, "bledy_plikow": bledy,
        "powod_tylko_odczytu": POWOD_DAWNEGO_UKLADU if uklad == UKLAD_DAWNY else None, "sekcje": sekcje,
        "wersja": wersja,
        "zlozone": None if zlozone is None else {
            "rewizja": zlozone["rewizja"], "wersja_claude": zlozone["wersja_claude"], "elementy": zlozone["elementy"],
            "do_uzupelnienia": zlozone["do_uzupelnienia"], "zmienione_pliki": zlozone["zmienione_pliki"],
        },
        "nieaktualne": config_rejestr.nieaktualne_zlozenie(u, {"projekt": projekt, "miejsce": miejsce, "uklad": uklad, "pola": pola}, zlozone),
        "historia": config_historia.historia(u, {"miejsce": f"{projekt}/{miejsce}", "limit": 10})["zmiany"],
    }


# --- propozycja zmiany ------------------------------------------------------------------------------------------------


def _katalog_propozycji(u: Ustawienia) -> Path:
    return u.katalog_danych_config / "propozycje"


def _sprzatnij_propozycje(u: Ustawienia, teraz: float) -> None:
    katalog = _katalog_propozycji(u)
    if not katalog.is_dir():
        return
    pliki = sorted(katalog.glob("*.json"), key=lambda p: p.stat().st_mtime)
    for numer, plik in enumerate(pliki):
        with contextlib.suppress(OSError):
            if teraz - plik.stat().st_mtime > WAZNOSC_PROPOZYCJI_S or len(pliki) - numer > MAKS_PROPOZYCJI:
                plik.unlink()


def sprawdz_identyfikator_propozycji(identyfikator: Any) -> str:
    if not isinstance(identyfikator, str) or not WZOR_IDENTYFIKATORA_PROPOZYCJI.match(identyfikator):
        raise BladAkcji("zle-zadanie", "Identyfikator propozycji zmiany jest niepoprawny.")
    return identyfikator


def wczytaj_propozycje(u: Ustawienia, identyfikator: Any, teraz: float | None = None) -> dict[str, Any]:
    identyfikator = sprawdz_identyfikator_propozycji(identyfikator)
    plik = _katalog_propozycji(u) / f"{identyfikator}.json"
    try:
        propozycja = json.loads(plik.read_text(encoding="utf-8"))
    except (OSError, ValueError) as blad:
        raise BladAkcji("cel-zmienil-sie", "Propozycja zmiany wygasła albo nie istnieje. Przygotuj podgląd ponownie.") from blad
    if (teraz if teraz is not None else time.time()) > propozycja.get("wygasa", 0):
        raise BladAkcji("cel-zmienil-sie", "Propozycja zmiany wygasła. Przygotuj podgląd ponownie.")
    return propozycja


def usun_propozycje(u: Ustawienia, identyfikator: str) -> None:
    with contextlib.suppress(OSError):
        (_katalog_propozycji(u) / f"{identyfikator}.json").unlink()


def _zastosuj_code_cli(pliki: dict[str, dict[str, Any]], zmiany: dict[str, Any], code_cli: dict[str, Any] | None,
                       poziomy: dict[str, Any] | None = None) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Zmiany pozycji Code CLI (`code-cli:<id>`) nałożone przez `config_zmiany.zastosuj_code_cli` według sekcji `code_cli` katalogu
    (`config_katalog.zbuduj`: blokady, wartości zakazane, typy, poziom pliku podstawowego albo polityki); wynik musi zawierać wyłącznie pliki
    nowego układu będące obiektami."""
    zastosuj = getattr(config_zmiany, "zastosuj_code_cli", None)
    if zastosuj is None:
        raise BladAkcji("blad-wykonania", "Ta wersja usługi nie ma jeszcze zapisu pozycji Code CLI.")
    nowe, roznice = zastosuj(copy.deepcopy(pliki), zmiany, code_cli, UKLAD_NOWY, **({"poziomy": poziomy} if poziomy else {}))
    if not isinstance(nowe, dict) or set(nowe) - set(PLIKI_NOWEGO_UKLADU) or not all(isinstance(d, dict) for d in nowe.values()):
        raise BladAkcji("blad-wykonania", "Zmiana pozycji Code CLI dała pliki spoza układu miejsca.")
    wynik = []
    for roznica in roznice:
        pole = roznica.get("pole") or roznica.get("id")
        wynik.append({**roznica, "pole": pole, "etykieta": roznica.get("etykieta") or roznica.get("nazwa") or pole, "bylo": roznica.get("bylo"), "jest": roznica.get("jest")})
    return {**pliki, **nowe}, wynik


def _pliki_zmian(u: Ustawienia, projekt: str, miejsce: str, uklad: str, obraz: dict[str, dict[str, Any]], zmiany_pol: Any, zmiany_tresci: Any,
                 katalog: dict[str, Any], poziomy: Any = None) -> tuple[dict[str, str], list[dict[str, Any]], list[dict[str, Any]]]:
    """Nowe pełne pliki miejsca (tylko zmienione, ścieżki względem katalogu miejsca), różnice pól (z pozycjami Code CLI) i różnice treści.
    Układ nowy: zmienione pliki spośród dziewięciu w formacie `json.dumps(…, indent=2)`; układ dawny: plik miejsca jednym polem w wierszu i sekcje
    treści, a pozycje Code CLI są tylko do odczytu. `poziomy` wskazuje dla pozycji Code CLI plik podstawowy albo `polityka.json`."""
    if zmiany_pol is not None and not isinstance(zmiany_pol, dict):
        raise BladAkcji("zle-zadanie", "Zmiany pól muszą być obiektem {pole: wartość}.")
    if poziomy is not None and not (isinstance(poziomy, dict) and all(isinstance(k, str) and k.startswith(PRZEDROSTEK_CODE_CLI) for k in poziomy)):
        raise BladAkcji("zle-zadanie", "Poziomy muszą być obiektem {\"code-cli:<id>\": \"miejsce\" albo \"polityka\"}.")
    if zmiany_tresci is not None and not isinstance(zmiany_tresci, dict):
        raise BladAkcji("zle-zadanie", "Zmiany treści muszą być obiektem {sekcja: tekst}.")
    zwykle = {p: w for p, w in (zmiany_pol or {}).items() if not str(p).startswith(PRZEDROSTEK_CODE_CLI)}
    zmiany_code_cli = {p: w for p, w in (zmiany_pol or {}).items() if str(p).startswith(PRZEDROSTEK_CODE_CLI)}
    pliki: dict[str, str] = {}
    if uklad == UKLAD_NOWY:
        obce = sorted(p for p in zwykle if pole_poza_schematem_miejsca(p))
        if obce:
            raise BladAkcji("zle-zadanie", f"Pola {', '.join(obce[:5])} nie należą do ustawień tego miejsca. Ustaw je w sekcji „Code CLI” albo w oknie instrukcji.")
        if zmiany_tresci:
            raise BladAkcji("zle-zadanie", "Treść instrukcji tego miejsca zmienia się w oknie „Instrukcja”, nie w sekcjach treści.")
        nowe_pola, roznice_pol = config_zmiany.zastosuj_pola(obraz["profile.json"], zwykle, katalog["pola"], katalog["opcje"]["modele"], UKLAD_NOWY)
        nowe = {**obraz, "profile.json": nowe_pola}
        nowe, roznice_uzgodnione = config_zmiany.uzgodnij_pliki_z_polami(nowe, roznice_pol)
        roznice_pol = roznice_pol + roznice_uzgodnione
        if zmiany_code_cli or poziomy:
            nowe, roznice_code_cli = _zastosuj_code_cli(nowe, zmiany_code_cli, katalog.get("code_cli"), poziomy)
            roznice_pol = roznice_pol + roznice_code_cli
        for nazwa in PLIKI_NOWEGO_UKLADU:
            if nowe.get(nazwa, {}) != obraz.get(nazwa, {}):
                pliki[nazwa] = serializuj_plik(nowe[nazwa])
        if config_account_write.account_directory(u, projekt, miejsce):
            pliki = config_account_write.candidate_files(pliki)
        return pliki, roznice_pol, []
    if zmiany_code_cli or poziomy:
        raise BladAkcji("cel-niedozwolony", f"Pozycje Code CLI są w tym miejscu tylko do odczytu: {POWOD_DAWNEGO_UKLADU}.")
    nowe_pola, roznice_pol = config_zmiany.zastosuj_pola(obraz["profile.json"], zwykle, katalog["pola"], katalog["opcje"]["modele"], UKLAD_DAWNY)
    if roznice_pol:
        pliki[config_zmiany.NAZWA_PLIKU_MIEJSCA] = config_zmiany.serializuj_miejsce(nowe_pola)
    roznice_tresci = []
    for sekcja, surowa in (zmiany_tresci or {}).items():
        tresc = config_zmiany.sprawdz_tresc_sekcji(sekcja, surowa)
        istniejacy = _tresc_sekcji(u, projekt, miejsce, sekcja)
        obecna = config_rejestr.tresc_sekcji(istniejacy) if istniejacy is not None else ""
        if obecna == tresc:
            continue
        pliki[f"tresc/{sekcja}.md"] = config_zmiany.zloz_plik_sekcji(sekcja, istniejacy, tresc)
        roznice_tresci.append({"sekcja": sekcja, "etykieta": config_katalog.OPISY_SEKCJI[sekcja][0], "znaki_bylo": len(obecna), "znaki_jest": len(tresc)})
    return pliki, roznice_pol, roznice_tresci


def przygotuj_propozycje(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any], teraz: float | None = None) -> dict[str, Any]:
    """Podgląd zmiany: sprawdza ją, składa konfigurację kandydata i zapisuje propozycję do zatwierdzenia akcją `zapisz-konfiguracje-miejsca`."""
    teraz = teraz if teraz is not None else time.time()
    projekt, miejsce = rozbierz_miejsce(zadanie.get("miejsce"))
    autor = _autor(zadanie.get("autor"))
    # Znacznik przed odczytem plików: zmiana pliku w trakcie podglądu da inny znacznik przy zapisie, więc nie przejdzie niezauważona.
    baza = wersja_miejsca(u, projekt, miejsce)
    uklad, obraz = _obraz(u, projekt, miejsce)
    katalog = config_katalog.zbuduj(u)
    pliki, roznice_pol, roznice_tresci = _pliki_zmian(u, projekt, miejsce, uklad, obraz, zadanie.get("pola"), zadanie.get("tresc"), katalog, zadanie.get("poziomy"))
    if not pliki:
        raise BladAkcji("zle-zadanie", "Zmiana niczego nie zmienia: wartości są takie same jak obecne.")
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != baza:
        raise BladAkcji("cel-zmienil-sie", "Konfiguracja miejsca zmieniła się od chwili odczytu (zmienił ją ktoś inny). Odśwież stronę i powtórz zmianę.")
    account = config_account_write.account_directory(u, projekt, miejsce)
    changes: dict[str, str] = {}
    changed_paths = sorted(pliki)
    if account:
        # Propozycja przechowuje tylko zmiany zmiennych; pliki towarzyszące (wykaz, postać maszynowa) są liczone od nowa przy zapisie.
        changes = config_account_write.variable_changes(u, account, pliki)
        companions = config_account_write.companion_files(u, account, changes)
        zlozone = config_account_write.check_candidate(k, u, account, pliki, companions)
        obecne = config_account_write.current_files(u, account, sorted(zlozone))
        if companions:
            before, after = config_account_write.companion_summary(u, companions, set(changes))
            obecne.update(before)
            zlozone.update(after)
            changed_paths += sorted(companions)
    else:
        zlozone = config_nakladka.zloz_kandydata(k, u, projekt, miejsce, pliki, uklad=uklad)
        obecne = config_nakladka.aktualne_zlozone(u, projekt, miejsce)
    identyfikator = secrets.token_hex(16)
    propozycja = {
        "id": identyfikator, "miejsce": f"{projekt}/{miejsce}", "uklad": uklad, "baza": baza, "autor": autor, "utworzono": iso(teraz), "wygasa": teraz + WAZNOSC_PROPOZYCJI_S,
        "roznice_pol": roznice_pol, "roznice_tresci": roznice_tresci, "pliki": pliki, "variable_changes": changes,
    }
    _sprzatnij_propozycje(u, teraz)
    zapisz_atomowo(_katalog_propozycji(u) / f"{identyfikator}.json", json.dumps(propozycja, ensure_ascii=False), 0o600)
    odcisk = _odcisk(zlozone)
    return {
        "propozycja": identyfikator, "miejsce": f"{projekt}/{miejsce}", "uklad": uklad, "pliki_zmienione": changed_paths, "baza": baza, "autor": autor, "wygasa_s": WAZNOSC_PROPOZYCJI_S,
        "roznice_pol": roznice_pol, "roznice_tresci": roznice_tresci, "ryzyko": ryzyko_zmiany(roznice_pol),
        "elementy": odcisk.get("elementy", {}), "do_uzupelnienia": odcisk.get("do_uzupelnienia", []),
        "zlozone": zlozone, "roznice_zlozone": config_nakladka.roznice_plikow(obecne, zlozone),
        "obecnie_zlozone": bool(obecne),
    }


def _odcisk(zlozone: dict[str, str]) -> dict[str, Any]:
    try:
        dane = json.loads(zlozone.get("odcisk.json", "{}"))
    except ValueError:
        return {}
    return dane if isinstance(dane, dict) else {}


def _pole_miejsca_bezpieczenstwa(roznica: dict[str, Any]) -> bool:
    """Pozycja Code CLI zapisana w `profile.json` pod polem bezpieczeństwa (konto, terytorium, izolacja, szablon, wyjątek): ten sam skutek co zmiana
    tego pola zwykłą drogą, więc ta sama ocena ryzyka."""
    return roznica.get("plik") == "profile.json" and str(roznica.get("sciezka") or "").split(".")[0] in POLA_MIEJSCA_BEZPIECZENSTWA


def ryzyko_zmiany(roznice_pol: list[dict[str, Any]]) -> dict[str, str]:
    dotkniete = [r["etykieta"] for r in roznice_pol if r["pole"] in POLA_BEZPIECZENSTWA]
    z_code_cli = [r["etykieta"] for r in roznice_pol
                  if r.get("plik") in PLIKI_BEZPIECZENSTWA_CODE_CLI or r.get("plik_bylo") in PLIKI_BEZPIECZENSTWA_CODE_CLI or _pole_miejsca_bezpieczenstwa(r)]
    if z_code_cli:
        return {"poziom": "srednie", "powod": "zmiana dotyczy uprawnień, hooków, narzędzi albo flag Code CLI: " + ", ".join((dotkniete + z_code_cli)[:8]) + "."}
    if dotkniete:
        return {"poziom": "srednie", "powod": "zmiana dotyczy uprawnień, terytorium albo konta miejsca: " + ", ".join(dotkniete) + "."}
    return {"poziom": "niskie", "powod": "zmiana nie dotyka uprawnień ani terytorium miejsca."}


# --- zatwierdzenie zmiany ---------------------------------------------------------------------------------------------


def _tozsamosc(u: Ustawienia, autor: str) -> tuple[str, str]:
    return f"Danaco Config ({ETYKIETY_AUTOROW[autor]})", u.email_wlasciciela or "noreply@danaco-group.pl"


def _zapisz_pliki(u: Ustawienia, projekt: str, miejsce: str, pliki: dict[str, str]) -> list[str]:
    """Zapis plików miejsca w układzie, w którym miejsce obowiązuje; ścieżki zapisanych plików w repozytorium."""
    zapisane: list[str] = []
    _zapisz_pliki_w_ukladzie(u, projekt, miejsce, config_rejestr.uklad_miejsca(u, projekt, miejsce), pliki, zapisane, [])
    return zapisane


def _zapisz_pliki_w_ukladzie(u: Ustawienia, projekt: str, miejsce: str, uklad: str, pliki: dict[str, str | None], zapisane: list[str], utworzone: list[str]) -> None:
    """Zapis plików miejsca w katalogu otwartym raz, bez dowiązań: dowiązanie w drodze do pliku albo w miejscu pliku to odmowa,
    więc zapis nie trafi do pliku poza repozytorium. Każdy plik jest zapisywany atomowo; `zapisane` i `utworzone` (ścieżki w repozytorium)
    rosną w trakcie, więc przy błędzie w połowie wiadomo, co wycofać. Wartość `None` usuwa plik (w układzie nowym każdy poza `profile.json`, przy cofnięciu
    zmiany, która go utworzyła): usunięcie przez ten sam otwarty katalog co zapis, a ścieżka trafia do `zapisane`, więc zatwierdzenie obejmuje usunięcie,
    a błąd w połowie przywraca plik z ostatniego zatwierdzenia."""
    katalog = config_rejestr.katalog_miejsca_w_ukladzie(u, projekt, miejsce, uklad)
    wzgledny = katalog_miejsca_wzgledny(projekt, miejsce, uklad)
    for sciezka, tresc in pliki.items():
        if not plik_dozwolony(uklad, sciezka):
            raise BladAkcji("cel-niedozwolony", f"Panel nie zmienia pliku {sciezka}.")
        if tresc is None and not usuwalny_przy_cofnieciu(uklad, sciezka):
            raise BladAkcji("cel-niedozwolony", f"Panel nie usuwa pliku {sciezka}: w nowym układzie usuwa tylko pliki ustawień miejsca (nie profile.json), i to przy cofnięciu zmiany, która je utworzyła.")
    with contextlib.ExitStack() as stos:
        try:
            korzen = eksplorator.otworz_katalog(stos, str(katalog), rozwin_dowiazania=False)
        except BladPliku as blad:
            raise BladAkcji("cel-niedozwolony", f"Katalog miejsca {projekt}/{miejsce} nie nadaje się do zapisu: {blad.komunikat}") from blad
        for sciezka, tresc in pliki.items():
            podkatalog, _, nazwa = sciezka.rpartition("/")
            fd = _otworz_podkatalog(stos, korzen.fd, podkatalog, sciezka) if podkatalog else korzen.fd
            try:
                st = os.stat(nazwa, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                st = None
            if st is not None and not stat.S_ISREG(st.st_mode):
                raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} jest dowiązaniem, a nie zwykłym plikiem, więc panel go nie zmieni. Zmienia się plik, na który wskazuje.")
            if tresc is None:
                if st is None:
                    raise BladAkcji("cel-zmienil-sie", f"Plik {sciezka} już nie istnieje, więc nie ma czego usunąć. Odśwież widok i sprawdź historię zmian.")
                os.unlink(nazwa, dir_fd=fd)
                zapisane.append(f"{wzgledny}/{sciezka}")
                continue
            zapisz_atomowo_w_katalogu(fd, nazwa, tresc, stat.S_IMODE(st.st_mode) if st is not None else 0o644)
            zapisane.append(f"{wzgledny}/{sciezka}")
            if st is None:
                utworzone.append(f"{wzgledny}/{sciezka}")


def _write_companions(u: Ustawienia, companions: dict[str, str | None], written: list[str]) -> None:
    """Zapis plików towarzyszących (ścieżki względem `danaco-config`): katalogi otwierane od korzenia repozytorium bez dowiązań (`O_NOFOLLOW`),
    plik musi być zwykłym istniejącym plikiem. Zapisane ścieżki trafiają do `written` w trakcie, więc błąd w połowie da się wycofać."""
    for path, text in companions.items():
        if not config_account_write.is_companion(path) or text is None:
            raise BladAkcji("cel-niedozwolony", f"Panel nie zmienia pliku {path} w tej zmianie.")
    if not companions:
        return
    with contextlib.ExitStack() as stack:
        try:
            root = eksplorator.otworz_katalog(stack, str(u.danaco_config.korzen), rozwin_dowiazania=False)
        except BladPliku as error:
            raise BladAkcji("cel-niedozwolony", f"Repozytorium konfiguracji nie nadaje się do zapisu: {error.komunikat}") from error
        for path, text in companions.items():
            directory, _, name = path.rpartition("/")
            fd = _otworz_podkatalog(stack, root.fd, directory, path, create=False)
            try:
                st = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                st = None
            if st is None or not stat.S_ISREG(st.st_mode):
                raise BladAkcji("cel-niedozwolony", f"Plik {path} nie jest zwykłym plikiem repozytorium.")
            zapisz_atomowo_w_katalogu(fd, name, text, stat.S_IMODE(st.st_mode))
            written.append(path)


def _wycofaj_zapis(u: Ustawienia, zapisane: list[str], utworzone: list[str]) -> None:
    """Przywraca pliki sprzed nieudanego zapisu albo zatwierdzenia: zmienione z ostatniego zatwierdzenia, nowo utworzone są usuwane."""
    istniejace = [p for p in zapisane if p not in utworzone]
    with contextlib.suppress(BladAkcji, BladZrodla):
        if zapisane:
            git(u, "reset", "--quiet", "HEAD", "--", *zapisane)
        if istniejace:
            git(u, "checkout", "--", *istniejace)
    for sciezka in utworzone:
        with contextlib.suppress(OSError):
            (u.danaco_config.korzen / sciezka).unlink()


def _otworz_podkatalog(stos: contextlib.ExitStack, rodzic_fd: int, nazwa: str, sciezka: str, create: bool = True) -> int:
    """Podkatalog (bez dowiązań w żadnym członie ścieżki `nazwa`) otwarty względem katalogu `rodzic_fd`, człon po członie z `O_NOFOLLOW`;
    brakujący jest tworzony, o ile `create`."""
    flagi = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = rodzic_fd
    for part in nazwa.split("/"):
        try:
            try:
                fd = os.open(part, flagi, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                os.mkdir(part, 0o755, dir_fd=fd)
                fd = os.open(part, flagi, dir_fd=fd)
        except OSError as blad:
            raise BladAkcji("cel-niedozwolony", f"Katalog pliku {sciezka} nie nadaje się do zapisu (dowiązanie, brak katalogu albo brak dostępu).") from blad
        stos.callback(os.close, fd)
    return fd


def _temat(identyfikator: str, roznice_pol: list[dict[str, Any]], roznice_tresci: list[dict[str, Any]]) -> str:
    czesci = []
    if roznice_pol:
        czesci.append(", ".join(r["pole"] for r in roznice_pol[:4]) + (" i inne" if len(roznice_pol) > 4 else ""))
    if roznice_tresci:
        czesci.append("treść: " + ", ".join(r["sekcja"] for r in roznice_tresci))
    return f"{PREFIKS_TEMATU}{identyfikator} — " + "; ".join(czesci)


def _komunikat_zatwierdzenia(temat: str, autor: str, stopki: dict[str, str]) -> str:
    wiersze = [temat, "", f"{STOPKA_ZMIENIL}: {autor}", f"{STOPKA_ZATWIERDZIL}: danaco_official", *(f"{n}: {w}" for n, w in stopki.items())]
    return "\n".join(wiersze) + "\n"


def _zatwierdz_i_zloz(k: Kontekst, u: Ustawienia, projekt: str, miejsce: str, uklad: str, pliki: dict[str, str | None], temat: str, autor: str,
                      stopki: dict[str, str], companions: dict[str, str | None] | None = None) -> dict[str, Any]:
    """Zapis plików, zatwierdzenie i złożenie z próbą; błąd przed zatwierdzeniem przywraca pliki, a niepowodzenie próby cofa zmianę
    zatwierdzeniem odwracającym. `companions`: pliki towarzyszące zmianie zmiennej konta głównego (wykaz, postać maszynowa) w tym samym zatwierdzeniu."""
    identyfikator = f"{projekt}/{miejsce}"
    tozsamosc = _tozsamosc(u, autor)
    zapisane: list[str] = []
    utworzone: list[str] = []
    account = config_account_write.account_directory(u, projekt, miejsce)
    try:
        _zapisz_pliki_w_ukladzie(u, projekt, miejsce, uklad, pliki, zapisane, utworzone)
        _write_companions(u, companions or {}, zapisane)
        git_lub_blad(u, "add", "--", *zapisane)
        git_lub_blad(u, "commit", "-m", _komunikat_zatwierdzenia(temat, autor, stopki), "--", *zapisane, tozsamosc=tozsamosc)
    except BaseException:
        _wycofaj_zapis(u, zapisane, utworzone)
        raise
    pelny = git_lub_blad(u, "rev-parse", "HEAD").strip()
    skrot = pelny[:7]
    if not _miejsce_na_tym_serwerze(u, projekt, miejsce, uklad):
        # Miejsce działa tylko na drugim serwerze: tu nie ma czego składać, kontrolą jest wdrożenie na tamtym serwerze (`wdroz-konfiguracje-miejsca`).
        return {"commit": skrot, "zlozono": False, "komunikat_skladania": "miejsce działa na innym serwerze: złożenie i próba nastąpią przy wdrożeniu tam"}
    if account:
        kod, wyjscie = config_account_write.render_profile(k, u, identyfikator)
    else:
        try:
            kod, wyjscie = uruchom_poza_sandbox(k, [str(u.danaco_config.program), "--server", u.serwer, "render", identyfikator], LIMIT_ZLOZENIA_S)
        except BladZrodla as blad:
            kod, wyjscie = 1, str(blad)
    if kod != 0:
        # Cofa się własne zatwierdzenie z jego skrótu, a nie „HEAD”: między zatwierdzeniem a próbą ktoś mógł dopisać kolejne.
        try:
            udane, opis = odwroc_zatwierdzenie(u, pelny, f"w {identyfikator}", tozsamosc)
        except (BladAkcji, BladZrodla) as blad:
            # Git, który nie odpowiada (limit czasu) albo odmawia, nie może zastąpić komunikatu o nieudanej próbie wyjątkiem bez opisu.
            udane, opis = False, str(blad)
        cofniete = ("Zmiana została cofnięta, a poprzednia działająca konfiguracja zostaje." if udane
                    else f"Nie udało się automatycznie cofnąć zmiany ({opis}). Cofnij ją w historii zmian.")
        raise BladAkcji("blad-wykonania", f"Zmiana nie przeszła próby uruchomienia Code CLI. Powód: {ostatnie_wiersze(wyjscie)}. {cofniete}")
    wynik = {"commit": skrot, "zlozono": True, "komunikat_skladania": ostatnie_wiersze(wyjscie, 1)}
    if account:
        wynik["kontrola_bramy"] = config_account_write.gate_check(k, u)
    return wynik


def _miejsce_na_tym_serwerze(u: Ustawienia, projekt: str, miejsce: str, uklad: str) -> bool:
    """Czy miejsce jest przeznaczone dla tego serwera (pole `serwery` pliku miejsca; brak pola = każdy serwer)."""
    try:
        serwery = _wczytaj_pola(u, projekt, miejsce).get("serwery")
    except BladAkcji:
        return True
    return not isinstance(serwery, list) or not serwery or u.serwer in serwery


def odwroc_zatwierdzenie(u: Ustawienia, pelny: str, gdzie: str, tozsamosc: tuple[str, str]) -> tuple[bool, str]:
    """Cofnięcie zatwierdzenia `pelny` nowym zatwierdzeniem z komunikatem panelu: prefiks panelu, polskie zdanie i stopka `Cofnieto: <pełny skrót>`,
    dzięki czemu historia widzi cofnięcie jako zmianę panelu, a cofniętej zmiany nie oferuje do ponownego cofnięcia. Wynik: (udane, opis błędu)."""
    kod, wyjscie = git(u, "revert", "--no-commit", pelny, tozsamosc=tozsamosc)
    if kod != 0:
        with contextlib.suppress(BladAkcji, BladZrodla):
            git(u, "revert", "--abort")
        return False, ostatnie_wiersze(wyjscie)
    temat = f"{PREFIKS_TEMATU}cofnięcie zmiany {pelny[:7]} {gdzie} (próba Code CLI nie przeszła)"
    kod, wyjscie = git(u, "commit", "-m", _komunikat_zatwierdzenia(temat, "danaco_official", {STOPKA_COFNIETO: pelny}), tozsamosc=tozsamosc)
    if kod != 0:
        with contextlib.suppress(BladAkcji, BladZrodla):
            git(u, "revert", "--abort")
        return False, ostatnie_wiersze(wyjscie)
    return True, ""


def publikuj(u: Ustawienia) -> dict[str, Any]:
    """Wypycha gałąź konfiguracji do repozytorium zdalnego; wynik opisuje, czy się udało (bez zgłaszania wyjątku, bo zmiana jest już zatwierdzona)."""
    publikacja = u.danaco_config.publikacja
    if not publikacja.wlaczona:
        return {"opublikowano": False, "powod": "Publikacja jest wyłączona w ustawieniach usługi, więc drugi serwer nie dostanie tej zmiany, dopóki jej nie włączy administrator."}
    cudze = _cudze_niewyslane(u)
    if cudze:
        return {"opublikowano": False, "powod": f"Wśród niewysłanych zmian są zatwierdzenia spoza panelu ({len(cudze)}), których panel nie wysyła. Wyśle je administrator przy wydaniu."}
    try:
        kod, wyjscie = git(u, "push", publikacja.zdalne, f"HEAD:refs/heads/{publikacja.galaz}", siec=True)
    except BladZrodla as blad:
        return {"opublikowano": False, "powod": str(blad)}
    if kod != 0:
        tekst = wyjscie.lower()
        if "rejected" in tekst or "non-fast-forward" in tekst or "fetch first" in tekst:
            return {"opublikowano": False, "powod": "Repozytorium zdalne ma nowsze zmiany niż ten serwer, więc wysłanie zostało odrzucone. Klony konfiguracji trzeba najpierw uzgodnić (robi to administrator)."}
        return {"opublikowano": False, "powod": ostatnie_wiersze(wyjscie)}
    return {"opublikowano": True, "powod": None}


def _cudze_niewyslane(u: Ustawienia) -> list[str]:
    """Tematy niewysłanych zatwierdzeń, które nie pochodzą z panelu (brak prefiksu panelu): panel nie wysyła cudzych zmian. Pusta lista, gdy nie ma
    lokalnej kopii gałęzi zdalnej (nie ma z czym porównać) albo nie ma niewysłanych zatwierdzeń."""
    publikacja = u.danaco_config.publikacja
    try:
        kod, wyjscie = git(u, "log", f"{publikacja.zdalne}/{publikacja.galaz}..HEAD", "--format=%s")
    except BladZrodla:
        return []
    if kod != 0:
        return []
    return [t for t in wyjscie.splitlines() if t.strip() and not t.startswith(PREFIKS_TEMATU)]


def _inne_serwery(u: Ustawienia, pola: dict[str, Any]) -> list[str]:
    return [s for s in pola.get("serwery", []) if s != u.serwer and u.sasiad(s) is not None]


def _wynik_zapisu(u: Ustawienia, projekt: str, miejsce: str, zatwierdzenie: dict[str, Any], roznice_pol: list[dict[str, Any]], roznice_tresci: list[dict[str, Any]]) -> dict[str, Any]:
    publikacja = publikuj(u)
    pola = _wczytaj_pola(u, projekt, miejsce)
    nastepne = [{"akcja": "wdroz-konfiguracje-miejsca", "serwer": s, "cel": {"miejsce": f"{projekt}/{miejsce}"}} for s in _inne_serwery(u, pola)] if publikacja["opublikowano"] else []
    komunikat = f"Zapisano zmianę konfiguracji miejsca {projekt}/{miejsce} (zatwierdzenie {zatwierdzenie['commit']})" + (
        " i sprawdzono ją próbą uruchomienia Code CLI." if zatwierdzenie.get("zlozono", True) else ". Miejsce działa na innym serwerze, więc próba nastąpi przy wdrożeniu tam.")
    if not publikacja["opublikowano"]:
        komunikat += f" Nie wysłano jej do repozytorium zdalnego, więc drugi serwer jej nie dostał: {publikacja['powod']}"
    return {
        "komunikat": komunikat,
        "szczegoly": {**zatwierdzenie, **publikacja, "roznice_pol": roznice_pol, "roznice_tresci": roznice_tresci, "nastepne": nastepne},
    }


def zapisz(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    """Zatwierdza propozycję `cel['propozycja']` w repozytorium i składa konfigurację miejsca."""
    propozycja = wczytaj_propozycje(u, cel["propozycja"])
    projekt, miejsce = rozbierz_miejsce(propozycja["miejsce"])
    if f"{projekt}/{miejsce}" != cel["miejsce"]:
        raise BladAkcji("zle-zadanie", "Propozycja dotyczy innego miejsca niż w żądaniu.")
    with blokada_zapisu(u):
        uklad = config_rejestr.uklad_miejsca(u, projekt, miejsce)
        sprawdz_stan_repozytorium(u, katalog_miejsca_wzgledny(projekt, miejsce, uklad))
        if uklad != propozycja.get("uklad", UKLAD_DAWNY) or wersja_miejsca(u, projekt, miejsce) != propozycja["baza"]:
            raise BladAkcji("cel-zmienil-sie", "Konfiguracja miejsca zmieniła się od przygotowania podglądu. Przygotuj podgląd ponownie.")
        account = config_account_write.account_directory(u, projekt, miejsce)
        companions: dict[str, str] = {}
        if account:
            changes = propozycja.get("variable_changes") or {}
            if not isinstance(changes, dict) or not all(isinstance(n, str) and isinstance(v, str) for n, v in changes.items()):
                raise BladAkcji("zle-zadanie", "Propozycja zmiany ma niepoprawne zmiany zmiennych. Przygotuj podgląd ponownie.")
            # Pliki towarzyszące na bieżącej treści wykazu, pod blokadą: zmiana wykazu po podglądzie nie zostaje nadpisana.
            companions = config_account_write.companion_files(u, account, changes)
            config_account_write.check_candidate(k, u, account, propozycja["pliki"], companions)
        else:
            config_nakladka.zloz_kandydata(k, u, projekt, miejsce, propozycja["pliki"], uklad=uklad)
        zatwierdzenie = _zatwierdz_i_zloz(
            k, u, projekt, miejsce, uklad, propozycja["pliki"], _temat(f"{projekt}/{miejsce}", propozycja["roznice_pol"], propozycja["roznice_tresci"]),
            propozycja["autor"], {}, companions,
        )
        usun_propozycje(u, propozycja["id"])
        return _wynik_zapisu(u, projekt, miejsce, zatwierdzenie, propozycja["roznice_pol"], propozycja["roznice_tresci"])


# --- cofnięcie zmiany -------------------------------------------------------------------------------------------------


def utworzone_pliki(u: Ustawienia, pelny: str) -> list[str]:
    """Ścieżki (w repozytorium) plików, które zatwierdzenie `pelny` utworzyło, a nie tylko zmieniło."""
    return [p for p in git_lub_blad(u, "diff-tree", "--no-commit-id", "--name-only", "-r", "--diff-filter=A", pelny).splitlines() if p]


def _sprawdz_cofalnosc(u: Ustawienia, commit: str) -> tuple[str, str, str, str, list[str], str]:
    """Pełny skrót, projekt, miejsce, układ, pliki i temat zatwierdzenia, które można cofnąć; inaczej odmowa z powodem."""
    if not isinstance(commit, str) or not WZOR_COMMITU.match(commit):
        raise BladAkcji("zle-zadanie", "Zatwierdzenie trzeba wskazać skrótem (7–40 znaków szesnastkowych).")
    pelny = git_lub_blad(u, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}").strip()
    if git(u, "merge-base", "--is-ancestor", pelny, "HEAD")[0] != 0:
        raise BladAkcji("cel-niedozwolony", "To zatwierdzenie nie należy do bieżącej gałęzi konfiguracji.")
    rodzice = git_lub_blad(u, "rev-list", "--parents", "-n", "1", pelny).split()
    if len(rodzice) != 2:
        raise BladAkcji("cel-niedozwolony", "Cofnąć można tylko zwykłe zatwierdzenie (nie scalenie i nie pierwsze w historii).")
    pliki = [p for p in git_lub_blad(u, "diff-tree", "--no-commit-id", "--name-only", "-r", pelny).splitlines() if p]
    rozebrane = [rozbierz_plik_miejsca(p) for p in pliki if not config_account_write.is_companion(p)]
    miejsca = {r[:3] for r in rozebrane if r is not None}
    if not pliki or len(miejsca) != 1 or any(r is None for r in rozebrane):
        raise BladAkcji("cel-niedozwolony", "Z panelu można cofnąć tylko zmianę plików jednego miejsca. Pozostałe zmiany cofa się w repozytorium.")
    projekt, miejsce, uklad = next(iter(miejsca))
    if any(r is not None and not plik_dozwolony(uklad, r[3]) for r in rozebrane):
        raise BladAkcji("cel-niedozwolony", "To zatwierdzenie zmienia pliki, których panel nie cofa (poza plikami konfiguracji miejsca i treścią sekcji).")
    if uklad != config_rejestr.uklad_miejsca(u, projekt, miejsce):
        raise BladAkcji("cel-niedozwolony", "Ta zmiana dotyczy dawnego układu miejsca, które przeniesiono do nowego układu. Ustaw wartości ponownie w panelu.")
    nieusuwalne = [p for p in utworzone_pliki(u, pelny)
                   if not usuwalny_przy_cofnieciu(uklad, p.removeprefix(katalog_miejsca_wzgledny(projekt, miejsce, uklad) + "/"))]
    if nieusuwalne:
        raise BladAkcji("cel-niedozwolony", f"Ta zmiana utworzyła plik {', '.join(p.rpartition('/')[2] for p in nieusuwalne)}, którego panel nie usuwa "
                        "(profile.json określa istnienie miejsca, a w dawnym układzie panel nie usuwa żadnych plików). Takiej zmiany panel nie cofa.")
    temat = git_lub_blad(u, "log", "-1", "--format=%s", pelny).strip()
    if temat.startswith(f"{PREFIKS_TEMATU}cofnięcie"):
        raise BladAkcji("cel-niedozwolony", "To zatwierdzenie samo cofa inną zmianę. Aby ją przywrócić, zapisz konfigurację ponownie.")
    cofniete = git_lub_blad(u, "log", "--format=%H", f"--grep=^{STOPKA_COFNIETO}: {pelny}", "HEAD").split()
    if cofniete:
        raise BladAkcji("cel-niedozwolony", "Ta zmiana została już cofnięta.")
    return pelny, projekt, miejsce, uklad, pliki, temat


def _pliki_po_cofnieciu(k: Kontekst, u: Ustawienia, pelny: str, projekt: str, miejsce: str, uklad: str, pliki: list[str]) -> dict[str, str | None]:
    """Nowa treść plików po odwróceniu zmiany `pelny` na bieżących plikach; plik, który ta zmiana utworzyła (np. `polityka.json`), ma wartość `None`,
    czyli zostanie usunięty. Konflikt z późniejszymi zmianami (także zmiana treści pliku po jego utworzeniu) kończy się odmową."""
    lista = git_lub_blad(u, "diff", "--no-ext-diff", "--no-textconv", "--binary", f"{pelny}^", pelny, "--", *pliki)
    with config_nakladka.nakladka(u, projekt, miejsce, {}) as (kopia, _):
        lata = kopia.parent / "cofniecie.patch"
        lata.write_text(lista, encoding="utf-8")
        kod, wyjscie = uruchom_polaczone(k, ["git", "-C", str(kopia.parent), "apply", "-R", "--whitespace=nowarn", str(lata)], 30.0)
        if kod != 0:
            raise BladAkcji("cel-niedozwolony", f"Zmiany nie da się cofnąć, bo późniejsze zmiany zmieniły te same wiersze: {ostatnie_wiersze(wyjscie)}")
        wynik = {}
        katalog_kopii = kopia.parent / katalog_miejsca_wzgledny(projekt, miejsce, uklad)
        for sciezka in pliki:
            wzgledna = sciezka.removeprefix(katalog_miejsca_wzgledny(projekt, miejsce, uklad) + "/")
            plik = katalog_kopii / wzgledna
            if not plik.is_file():
                if usuwalny_przy_cofnieciu(uklad, wzgledna):
                    wynik[wzgledna] = None
                    continue
                raise BladAkcji("cel-niedozwolony", f"Cofnięcie usunęłoby plik {wzgledna} (zmiana go utworzyła). Takiej zmiany panel nie cofa.")
            wynik[wzgledna] = plik.read_text(encoding="utf-8")
        return wynik


def opis_cofniecia(u: Ustawienia, commit: Any) -> dict[str, Any]:
    pelny, projekt, miejsce, _, pliki, temat = _sprawdz_cofalnosc(u, commit)
    # `usunie_pliki`: pliki, które cofnięcie usunie, bo cofana zmiana je utworzyła (po kontroli cofalności to pliki ustawień nowego układu, nie `profile.json`).
    usunie = [p.rpartition("/")[2] for p in utworzone_pliki(u, pelny)]
    return {"commit": pelny[:7], "pelny": pelny, "miejsce": f"{projekt}/{miejsce}", "pliki": pliki, "temat": temat, "usunie_pliki": usunie}


def cofnij(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    with blokada_zapisu(u):
        pelny, projekt, miejsce, uklad, pliki, temat = _sprawdz_cofalnosc(u, cel["commit"])
        sprawdz_stan_repozytorium(u, katalog_miejsca_wzgledny(projekt, miejsce, uklad))
        account = config_account_write.account_directory(u, projekt, miejsce)
        companions: dict[str, str | None] = {}
        if account:
            reverted = config_account_write.reverse_patch(k, u, pelny, pliki)
            prefix = katalog_miejsca_wzgledny(projekt, miejsce, uklad) + "/"
            companions = {p: t for p, t in reverted.items() if config_account_write.is_companion(p)}
            nowe = {p.removeprefix(prefix): t for p, t in reverted.items() if not config_account_write.is_companion(p)}
            for relative, content in nowe.items():
                if content is None and not usuwalny_przy_cofnieciu(uklad, relative):
                    raise BladAkcji("cel-niedozwolony", f"Cofnięcie usunęłoby plik {relative} (zmiana go utworzyła). Takiej zmiany panel nie cofa.")
            config_account_write.check_candidate(k, u, account, nowe, {p: t for p, t in companions.items() if t is not None})
        else:
            nowe = _pliki_po_cofnieciu(k, u, pelny, projekt, miejsce, uklad, pliki)
            config_nakladka.zloz_kandydata(k, u, projekt, miejsce, nowe, uklad=uklad)
        tytul = f"{PREFIKS_TEMATU}cofnięcie zmiany {pelny[:7]} w {projekt}/{miejsce}"
        zatwierdzenie = _zatwierdz_i_zloz(k, u, projekt, miejsce, uklad, nowe, tytul, "danaco_official", {STOPKA_COFNIETO: pelny}, companions)
        wynik = _wynik_zapisu(u, projekt, miejsce, zatwierdzenie, [], [])
        usuniete = sorted(p for p, tresc in nowe.items() if tresc is None)
        wynik["szczegoly"]["usuniete_pliki"] = usuniete
        wynik["komunikat"] = f"Cofnięto zmianę {pelny[:7]} w miejscu {projekt}/{miejsce} (zatwierdzenie {zatwierdzenie['commit']})" + (
            f", usunięto plik {', '.join(usuniete)} (zmiana go utworzyła; jego treść zostaje w historii zmian)" if usuniete else "") + " i złożono konfigurację z próbą Code CLI." + (
            "" if wynik["szczegoly"]["opublikowano"] else f" Nie wypchnięto jej do repozytorium zdalnego: {wynik['szczegoly']['powod']}")
        return wynik


# --- wdrożenie na drugim serwerze --------------------------------------------------------------------------------------


def pobierz_konfiguracje(u: Ustawienia) -> None:
    """`git pull --ff-only` z repozytorium zdalnego publikacji (wołający trzyma blokadę zapisu); rozjechane klony to odmowa bez scalania."""
    publikacja = u.danaco_config.publikacja
    try:
        kod, wyjscie = git(u, "pull", "--ff-only", publikacja.zdalne, publikacja.galaz, siec=True)
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", f"Pobranie konfiguracji: {blad}") from blad
    if kod != 0:
        tekst = wyjscie.lower()
        if "fast-forward" in tekst or "diverg" in tekst:
            raise BladAkcji("blad-wykonania", "Ten serwer ma własne zatwierdzenia konfiguracji, których nie ma w repozytorium zdalnym, więc nie da się pobrać zmian bez scalania. Klony trzeba najpierw uzgodnić (robi to administrator).")
        raise BladAkcji("blad-wykonania", f"Nie udało się pobrać konfiguracji z repozytorium zdalnego: {ostatnie_wiersze(wyjscie)}")


def wdroz(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    """Pobiera zmiany konfiguracji (`git pull --ff-only`) i składa miejsce na tym serwerze; błąd składania zostawia poprzednią konfigurację złożoną."""
    projekt, miejsce = rozbierz_miejsce(cel["miejsce"])
    with blokada_zapisu(u):
        # Oba istniejące układy: pobranie może przenieść miejsce z dawnego do nowego. Brakującego katalogu git nie umie sprawdzić
        # (ostrzeżenie zamiast pustego wyniku), a nie ma w nim czego sprawdzać.
        sciezki = [s for s in (katalog_miejsca_wzgledny(projekt, miejsce, uklad) for uklad in (UKLAD_DAWNY, UKLAD_NOWY)) if (u.danaco_config.korzen / s).is_dir()]
        for sciezka in sciezki or [katalog_miejsca_wzgledny(projekt, miejsce)]:
            sprawdz_stan_repozytorium(u, sciezka)
        pobierz_konfiguracje(u)
        try:
            if config_account_write.account_directory(u, projekt, miejsce):
                kod, wyjscie = config_account_write.render_profile(k, u, f"{projekt}/{miejsce}")
            else:
                kod, wyjscie = uruchom_poza_sandbox(k, [str(u.danaco_config.program), "--server", u.serwer, "render", f"{projekt}/{miejsce}"], LIMIT_ZLOZENIA_S)
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", f"Nie udało się złożyć konfiguracji: {blad}") from blad
        if kod != 0:
            raise BladAkcji("blad-wykonania", f"Konfiguracja została pobrana, ale nie przeszła próby uruchomienia Code CLI; poprzednia działająca konfiguracja zostaje. Powód: {ostatnie_wiersze(wyjscie)}")
        return {"komunikat": f"Pobrano konfigurację i złożono miejsce {projekt}/{miejsce} na serwerze {u.serwer}.", "szczegoly": {"skladanie": ostatnie_wiersze(wyjscie, 1)}}


def opublikuj_akcja(u: Ustawienia) -> dict[str, Any]:
    wynik = publikuj(u)
    if not wynik["opublikowano"]:
        raise BladAkcji("blad-wykonania", f"Nie wypchnięto konfiguracji: {wynik['powod']}")
    return {"komunikat": "Wypchnięto konfigurację do repozytorium zdalnego.", "szczegoly": wynik}

