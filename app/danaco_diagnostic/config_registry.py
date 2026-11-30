# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Rejestr miejsc Code CLI jako dane: pliki miejsc z repozytorium `danaco-config`, konfiguracja złożona na tym serwerze, wyjątki i stan wersji.

Miejsce leży w jednym z dwóch układów: nowym `danaco-<projekt>-config/<miejsce>/` (osiem plików JSON: `profile.json`, `zmienne.json`,
`ustawienia.json`, `flagi.json`, `narzedzia.json`, `hooki.json`, `skille.json`, `instrukcja.json` i dziewiąty, opcjonalny `polityka.json` z polityką
zarządzaną miejsca; schemat w `dokumentacja/danaco-code-cli-config/schemat-konfiguracji-miejsca.md`) albo dawnym `danaco-<projekt>/<miejsce>/`
(`profile.json` i `tresc/*.md`). Obraz miejsca niesie `uklad`, `pliki` (wszystkie dziewięć plików, brak pliku = `{}`) i `pola` (= `profile.json`). Gdy to samo
miejsce jest w obu układach (okres przenoszenia), obowiązuje nowy.

Źródła są te same, które wypisują `danaco-code-cli command` (pliki `profile.json`, `tresc/*.md`,
`odcisk.json`, `polecenie.json` w magazynie serwera); moduł czyta je wprost, bez uruchamiania polecenia, bo format jest umową
opisaną w dokumentacji `danaco-code-cli-config/docs`, a odczyt nie wymaga ścieżek wykonywalnych.
Nic tu nie zapisuje do repozytorium ani do magazynu.
"""

import contextlib
import hashlib
import json
import os
import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import config_account_files, config_git, git_repository as git_repozytorium
from .config_git import PLIKI_NOWEGO_UKLADU, UKLAD_DAWNY, UKLAD_NOWY, czlon_katalogu, katalog_miejsca_wzgledny, projekt_z_katalogu
from .explorer import BladPliku
from .settings import KATALOG_SERWERA, Ustawienia

SEKCJE_TRESCI = ("tozsamosc", "instrukcja", "zasady", "styl", "produkt")
NAZWA = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# Plik stanu automatu aktualizacji w magazynie Code CLI: nowa nazwa z planu zmiany nazw pierwsza, dotychczasowa druga (czytane obie do zmiany w danaco-code-cli).
PLIKI_STANU_AUTOMATU = ("autoupdate-state.json", "stan-automatu.json")
PLIK_STANU_AUTOMATU = PLIKI_STANU_AUTOMATU[1]
PLIK_WYJATKOW = "exceptions.json"
MAKS_ROZMIAR_JSON_B = 1 << 20
LIMIT_GIT_S = 15.0
AUTOR_ODCZYTU = git_repozytorium.Autor("Danaco Config", "noreply@danaco-group.pl")


@dataclass
class Rejestr:
    miejsca: dict[str, dict[str, Any]] = field(default_factory=dict)
    wyjatki: list[dict[str, Any]] = field(default_factory=list)
    blad: str | None = None
    # Konta pominięte w indeksie (duplikat identyfikatora miejsca, katalog będący dowiązaniem): render zgłasza duplikat jako błąd, panel go pomija.
    skipped_accounts: list[str] = field(default_factory=list)


def tresc_sekcji(tekst: str) -> str:
    """Treść sekcji bez szkieletu (tak samo jak `miejsca.tresc_sekcji`): nagłówek pierwszego stopnia i cytat z opisem pola nie są treścią."""
    return "\n".join(w for w in tekst.splitlines() if not w.startswith("# ") and not w.startswith(">")).strip()


def czytaj_json(plik: Path) -> Any:
    """Zawartość pliku JSON albo `None`, gdy pliku nie ma, jest za duży lub nie jest poprawnym JSON."""
    try:
        if plik.stat().st_size > MAKS_ROZMIAR_JSON_B:
            return None
        return json.loads(plik.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def skrot_pliku(plik: Path) -> str | None:
    try:
        return hashlib.sha256(plik.read_bytes()).hexdigest()
    except OSError:
        return None


def git(korzen: Path, *argumenty: str) -> str | None:
    """Wynik polecenia git w repozytorium konfiguracji (tylko odczyt, przez wspólny moduł `git_repozytorium`) albo `None` przy błędzie."""
    try:
        with contextlib.ExitStack() as stos:
            repo = git_repozytorium.otworz_repozytorium(stos, str(korzen), AUTOR_ODCZYTU)
            wynik = git_repozytorium.uruchom(repo, list(argumenty), limit_s=LIMIT_GIT_S)
    except (BladPliku, OSError):
        return None
    return wynik.stdout.decode("utf-8", errors="replace")


def katalog_miejsca_w_ukladzie(u: Ustawienia, projekt: str, miejsce: str, uklad: str) -> Path:
    if uklad == UKLAD_NOWY:
        config_git.odswiez_konta(u.danaco_config.korzen)
        konto = config_git.katalog_konta(projekt, miejsce)
        if konto:
            return u.danaco_config.korzen / config_git.KATALOG_KONT / konto
    czlon = czlon_katalogu(projekt)
    return u.danaco_config.repozytorium / (f"danaco-{czlon}-config" if uklad == UKLAD_NOWY else f"danaco-{czlon}") / miejsce


def uklad_miejsca(u: Ustawienia, projekt: str, miejsce: str) -> str:
    """Układ, w którym miejsce obowiązuje: nowy, gdy katalog `danaco-<projekt>-config/<miejsce>/` ma plik miejsca, inaczej dawny."""
    katalog = katalog_miejsca_w_ukladzie(u, projekt, miejsce, UKLAD_NOWY)
    if config_account_files.is_account_directory(katalog):
        return UKLAD_NOWY
    plik = katalog / "profile.json"
    return UKLAD_NOWY if plik.is_file() and not plik.is_symlink() else UKLAD_DAWNY


def katalog_miejsca(u: Ustawienia, projekt: str, miejsce: str) -> Path:
    return katalog_miejsca_w_ukladzie(u, projekt, miejsce, uklad_miejsca(u, projekt, miejsce))


def wczytaj_pliki_miejsca(katalog: Path, uklad: str) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Dziewięć plików miejsca jako obiekty (brak pliku = `{}`) i lista błędów odczytu. W układzie dawnym jest tylko `profile.json`, a pozostałe
    pliki są puste: ich ustawienia wynikają tam z profilu wzorcowego."""
    pliki: dict[str, dict[str, Any]] = {nazwa: {} for nazwa in PLIKI_NOWEGO_UKLADU}
    bledy = []
    account_layout = uklad == UKLAD_NOWY and config_account_files.is_account_directory(katalog)
    for nazwa in PLIKI_NOWEGO_UKLADU if uklad == UKLAD_NOWY else ("profile.json",):
        plik = katalog / (config_account_files.actual_name(nazwa) if account_layout else nazwa)
        if plik.is_symlink():
            bledy.append(f"{nazwa}: plik jest dowiązaniem")
            continue
        try:
            if plik.stat().st_size > MAKS_ROZMIAR_JSON_B:
                raise ValueError("plik jest za duży")
            dane = json.loads(plik.read_text(encoding="utf-8"))
        except FileNotFoundError:
            if nazwa == "profile.json":
                bledy.append(f"{nazwa}: brak pliku")
            continue
        except (OSError, ValueError) as blad:
            bledy.append(f"{nazwa}: {blad}")
            continue
        if not isinstance(dane, dict):
            bledy.append(f"{nazwa}: plik musi być obiektem JSON")
            continue
        pliki[nazwa] = config_account_files.to_internal(nazwa, dane) if account_layout else dane
    return pliki, bledy


def katalog_zlozony(u: Ustawienia, projekt: str, miejsce: str) -> Path:
    return u.danaco_config.magazyn / "profiles" / projekt / miejsce


def sekcje_miejsca(katalog: Path) -> dict[str, dict[str, Any]]:
    wynik = {}
    for sekcja in SEKCJE_TRESCI:
        plik = katalog / "tresc" / f"{sekcja}.md"
        try:
            tresc = tresc_sekcji(plik.read_text(encoding="utf-8"))
        except OSError:
            wynik[sekcja] = {"istnieje": False, "wypelniona": False, "znaki": 0}
            continue
        wynik[sekcja] = {"istnieje": True, "wypelniona": bool(tresc), "znaki": len(tresc)}
    return wynik


def wczytaj_miejsce_nowe(plik: Path, identyfikator: str | None = None) -> dict[str, Any]:
    """Miejsce w układzie nowym: `pliki` z dziewięciu plików katalogu, `pola` = `profile.json` (`None`, gdy ten plik jest nieczytelny); uszkodzony
    plik daje `blad`. W układzie kont identyfikator podaje pole `miejsce` (przekazane jako `identyfikator`)."""
    if identyfikator:
        projekt, _, nazwa = identyfikator.partition("/")
    else:
        projekt = projekt_z_katalogu(plik.parent.parent.name)
        nazwa = plik.parent.name
    pliki, bledy = wczytaj_pliki_miejsca(plik.parent, UKLAD_NOWY)
    pola = None if any(b.startswith("profile.json:") for b in bledy) else pliki["profile.json"]
    return {
        "id": f"{projekt}/{nazwa}", "projekt": projekt, "miejsce": nazwa, "uklad": UKLAD_NOWY, "pola": pola, "pliki": pliki, "sekcje": {},
        "blad": ("pliki miejsca nieczytelne: " + "; ".join(bledy)) if bledy else None,
    }


def wczytaj_miejsce(u: Ustawienia, plik: Path) -> dict[str, Any]:
    projekt = projekt_z_katalogu(plik.parent.parent.name)
    nazwa = plik.parent.name
    wpis: dict[str, Any] = {"id": f"{projekt}/{nazwa}", "projekt": projekt, "miejsce": nazwa, "uklad": UKLAD_DAWNY, "pola": None, "blad": None,
                            "pliki": {n: {} for n in PLIKI_NOWEGO_UKLADU}}
    try:
        pola = json.loads(plik.read_text(encoding="utf-8"))
        if not isinstance(pola, dict):
            raise ValueError("plik miejsca musi być obiektem JSON")
    except (OSError, ValueError) as blad:
        wpis["blad"] = f"plik miejsca nieczytelny: {blad}"
        wpis["sekcje"] = sekcje_miejsca(plik.parent)
        return wpis
    wpis["pola"] = pola
    wpis["pliki"]["profile.json"] = pola
    wpis["sekcje"] = sekcje_miejsca(plik.parent)
    return wpis


def wczytaj_wyjatki(u: Ustawienia) -> list[dict[str, Any]]:
    """Wyjątki od zasady Code CLI zatwierdzone przez właściciela: plik `exceptions.json` repozytorium (wyjątki całych projektów; klucze `name`, `kind`,
    `reason`, `approved`, `paths`) i pola `wyjatek` plików miejsc (wyjątki miejsc, sekcja „Wyjątki zatwierdzone” dokumentacji konfiguracji). Wynik ma klucze odpowiedzi API panelu."""
    dane = czytaj_json(u.danaco_config.repozytorium / PLIK_WYJATKOW)
    wynik = []
    for wpis in dane if isinstance(dane, list) else []:
        if isinstance(wpis, dict) and all(isinstance(wpis.get(p), str) and wpis[p] for p in ("name", "kind", "reason", "approved")):
            wzorce = wpis.get("paths")
            wynik.append({
                "nazwa": wpis["name"], "rodzaj": wpis["kind"], "powod": wpis["reason"], "zatwierdzono": wpis["approved"],
                "sciezki": [w for w in wzorce if isinstance(w, str) and w.startswith("/")] if isinstance(wzorce, list) else [],
                "miejsce": None,
            })
    return wynik


def wczytaj_rejestr(u: Ustawienia) -> Rejestr:
    """Wszystkie pliki miejsc repozytorium i wyjątki; brak repozytorium daje pusty rejestr z opisem błędu."""
    repozytorium = u.danaco_config.repozytorium
    if not repozytorium.is_dir():
        return Rejestr(blad=f"Brak repozytorium konfiguracji Code CLI: {repozytorium}.")
    rejestr = Rejestr(wyjatki=wczytaj_wyjatki(u))
    nowe: dict[str, dict[str, Any]] = {}
    for identyfikator, katalog in config_git.odswiez_konta(u.danaco_config.korzen).items():
        plik = u.danaco_config.korzen / config_git.KATALOG_KONT / katalog / config_account_files.ACCOUNT_FILE
        if not plik.is_symlink():
            wpis = wczytaj_miejsce_nowe(plik, identyfikator)
            wpis["konto_katalog"] = f"{config_git.KATALOG_KONT}/{katalog}"
            nowe[wpis["id"]] = wpis
    rejestr.skipped_accounts = config_git.skipped_accounts()
    for plik in sorted(repozytorium.glob("danaco-*-config/*/profile.json")):
        projekt = projekt_z_katalogu(plik.parent.parent.name)
        if NAZWA.match(plik.parent.name) and NAZWA.match(projekt) and not plik.is_symlink():
            wpis = wczytaj_miejsce_nowe(plik)
            nowe.setdefault(wpis["id"], wpis)
    miejsca: dict[str, dict[str, Any]] = {}
    for plik in sorted(repozytorium.glob("danaco-*/*/profile.json")):
        projekt_dir = plik.parent.parent.name
        if projekt_dir.endswith("-config") or not (NAZWA.match(plik.parent.name) and NAZWA.match(projekt_dir.removeprefix("danaco-"))):
            continue
        wpis = wczytaj_miejsce(u, plik)
        miejsca[wpis["id"]] = wpis
    # Miejsce przeniesione do nowego układu, którego dawny katalog jeszcze istnieje: obowiązuje nowy.
    miejsca.update(nowe)
    for identyfikator in sorted(miejsca):
        wpis = miejsca[identyfikator]
        rejestr.miejsca[identyfikator] = wpis
        wyjatek = (wpis["pola"] or {}).get("wyjatek")
        if isinstance(wyjatek, dict) and all(isinstance(wyjatek.get(p), str) for p in ("rodzaj", "powod", "zatwierdzono")):
            rejestr.wyjatki.append({
                "nazwa": (wpis["pola"] or {}).get("nazwa") or wpis["id"], "rodzaj": wyjatek["rodzaj"], "powod": wyjatek["powod"],
                "zatwierdzono": wyjatek["zatwierdzono"], "sciezki": [], "miejsce": wpis["id"],
            })
    return rejestr


def stan_zlozony(u: Ustawienia, projekt: str, miejsce: str) -> dict[str, Any] | None:
    """Konfiguracja złożona miejsca w magazynie tego serwera: odcisk, wiersz polecenia i rozbieżności plików względem odcisku."""
    katalog = katalog_zlozony(u, projekt, miejsce)
    odcisk = czytaj_json(katalog / "odcisk.json")
    if not isinstance(odcisk, dict):
        return None
    polecenie = czytaj_json(katalog / "polecenie.json")
    zmienione = []
    for nazwa, skrot in (odcisk.get("pliki") or {}).items():
        if skrot_pliku(katalog / nazwa) != skrot:
            zmienione.append(nazwa)
    return {
        "katalog": str(katalog), "rewizja": odcisk.get("rewizja") or None, "wersja_claude": odcisk.get("wersja_claude"),
        "elementy": odcisk.get("elementy") or {}, "do_uzupelnienia": odcisk.get("do_uzupelnienia") or [],
        "skroty": odcisk.get("pliki") or {}, "zmienione_pliki": zmienione,
        "polecenie": polecenie if isinstance(polecenie, dict) else None,
    }


def stan_automatu(u: Ustawienia) -> dict[str, Any] | None:
    for nazwa in PLIKI_STANU_AUTOMATU:
        dane = czytaj_json(u.danaco_config.magazyn / nazwa)
        if isinstance(dane, dict):
            return dane
    return None


SERWERY_MIEJSC = ("danaco-server", "danaco-nexus")
PROMPT_DIRECTORY = "danaco-system-prompt-config"
# Rejestr serwerów MCP w katalogu serwerów MCP (`<katalog serwerów MCP>/servers.tsv`).
PLIK_REJESTRU_MCP = "servers.tsv"
# Zmienna środowiska wskazująca katalog serwerów MCP oraz dawne nazwy tego katalogu w korzeniu repozytorium `danaco-config` (zapas do czasu ich usunięcia).
MCP_DIRECTORY_VARIABLE = "DANACO_MCP_DIRECTORY"
LEGACY_MCP_DIRECTORY_NAMES = ("danaco-mcp-programs-config", "danaco-mcp-config")


def katalog_mcp(u: Ustawienia) -> Path:
    """Katalog serwerów MCP: `$DANACO_MCP_DIRECTORY` albo `/<serwer>/danaco-programs/agents/danaco-mcp` (`<serwer>` to nazwa tego serwera, jak w `KATALOG_SERWERA`).
    Tylko gdy ten katalog nie istnieje, zwracany jest dawny katalog w korzeniu `danaco-config` (`danaco-mcp-programs-config`, `danaco-mcp-config`), o ile istnieje;
    inaczej wynikiem jest katalog docelowy. Nazwa nie jest wpisana na stałe w kodzie panelu."""
    target = Path(os.environ.get(MCP_DIRECTORY_VARIABLE) or KATALOG_SERWERA / "danaco-programs" / "agents" / "danaco-mcp")
    if target.is_dir():
        return target
    for nazwa in LEGACY_MCP_DIRECTORY_NAMES:
        if (u.danaco_config.korzen / nazwa).is_dir():
            return u.danaco_config.korzen / nazwa
    return target


def wejscia_skladania(u: Ustawienia, pliki: dict[str, dict[str, Any]]) -> list[str]:
    """Ścieżki (względem korzenia `danaco-config`) plików spoza katalogu miejsca, z których składanie czyta konfigurację miejsca: podstawa i bloki
    instrukcji (z `<serwer>` rozwiniętym dla obu serwerów oraz z celem dowiązania), polityka zarządzana serwera przy `hooki.z_polityki_serwera`
    i rejestr serwerów MCP przy narzędziach MCP. Dzięki nim zmiana instrukcji albo polityki unieważnia znacznik wersji i oznacza złożenie jako nieaktualne."""
    korzen = u.danaco_config.korzen
    wynik: list[str] = []

    def dodaj(sciezka: str) -> None:
        czysta = posixpath.normpath(sciezka)
        if sciezka.startswith("/") or czysta.startswith("..") or czysta in wynik:
            return
        wynik.append(czysta)
        plik = korzen / czysta
        with contextlib.suppress(OSError, ValueError):
            if plik.is_symlink():
                cel = plik.resolve().relative_to(korzen.resolve()).as_posix()
                if cel not in wynik:
                    wynik.append(cel)

    # Zmienne wspólne wszystkich miejsc składanie dokłada do każdego miejsca, więc ich zmiana też wymaga ponownego złożenia.
    dodaj("danaco-code-cli-config/managed/common-variables.json")
    instrukcja = pliki.get("instrukcja.json") or {}
    wskazane = ([instrukcja["podstawa"]] if isinstance(instrukcja.get("podstawa"), str) and instrukcja["podstawa"] else []) + [
        b for b in (instrukcja.get("bloki") or []) if isinstance(b, str)]
    # Konto w obecnym układzie: `zrodlo` to ścieżki plików instrukcji względem katalogu `danaco-system-prompt-config`.
    wskazane += [f"{PROMPT_DIRECTORY}/{s}" for s in instrukcja.get("zrodlo") or [] if isinstance(s, str)]
    serwery = [s for s in ((pliki.get("profile.json") or {}).get("serwery") or SERWERY_MIEJSC) if isinstance(s, str) and s in SERWERY_MIEJSC]
    for sciezka in wskazane:
        for serwer in (serwery if "<serwer>" in sciezka else [""]):
            dodaj(sciezka.replace("<serwer>", serwer))
    if (pliki.get("hooki.json") or {}).get("z_polityki_serwera") is True:
        for serwer in serwery:
            dodaj(f"danaco-code-cli-config/managed/{serwer}/managed-settings.json")
    if (pliki.get("narzedzia.json") or {}).get("mcp"):
        # Rejestr jest wejściem składania tylko wtedy, gdy leży w repozytorium `danaco-config`; katalog serwerów MCP poza nim (domyślnie) nie ma ścieżki względnej.
        with contextlib.suppress(ValueError):
            dodaj(f"{katalog_mcp(u).relative_to(korzen).as_posix()}/{PLIK_REJESTRU_MCP}")
    return wynik


def nieaktualne_zlozenie(u: Ustawienia, miejsce: dict[str, Any], zlozone: dict[str, Any] | None) -> str | None:
    """Powód, dla którego konfiguracja złożona jest starsza niż pliki miejsca w repozytorium (zmiana niezłożona), albo `None`."""
    if zlozone is None or not zlozone.get("rewizja"):
        return None
    uklad = miejsce.get("uklad") or UKLAD_DAWNY
    sciezki = [katalog_miejsca_wzgledny(miejsce["projekt"], miejsce["miejsce"], uklad)]
    pola = miejsce.get("pola") or {}
    if uklad == UKLAD_NOWY:
        pliki, _ = wczytaj_pliki_miejsca(katalog_miejsca_w_ukladzie(u, miejsce["projekt"], miejsce["miejsce"], uklad), uklad)
        sciezki += wejscia_skladania(u, {**pliki, "profile.json": pola or pliki["profile.json"]})
    # W układzie nowym miejsce nie dziedziczy z profilu wzorcowego, więc zmiana profilu nie unieważnia złożenia.
    if pola.get("rodzaj") and uklad == UKLAD_DAWNY:
        sciezki.append(f"danaco-code-cli-config/profile/{pola['rodzaj']}")
    korzen = u.danaco_config.korzen
    # Zmiana plików wejściowych złożenia po rewizji, z której złożono konfigurację.
    zmiany = git(korzen, "rev-list", "--count", f"{zlozone['rewizja']}..HEAD", "--", *sciezki)
    if zmiany is None:
        return None
    return f"po złożeniu konfiguracji zmieniono pliki miejsca ({zmiany.strip()} zatwierdzeń): złóż ją ponownie" if zmiany.strip() not in ("", "0") else None
