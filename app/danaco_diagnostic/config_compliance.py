# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Porównanie stanu faktycznego uruchomienia Claude z konfiguracją miejsca: piętnaście elementów profilu, binarka i wyjątki.

Stan faktyczny pochodzi z procesu (flagi, zmienne, plik polityki widziany przez proces), a oczekiwanie z konfiguracji złożonej
miejsca (`polecenie.json`, `odcisk.json`) i z pliku miejsca. Wynik elementu: `zgodny`, `niezgodny`, `nie_dotyczy` albo
`nieweryfikowalny` (z procesu nie da się tego ustalić — wtedy powód mówi, czym element sprawdza `danaco-code-cli`).

Miejsce leży w dawnym układzie (`profile.json` z polami profilu i `tresc/`) albo w nowym (dziewięć plików: `profile.json`, `zmienne.json`,
`ustawienia.json`, `flagi.json`, `narzedzia.json`, `hooki.json`, `skille.json`, `instrukcja.json` i opcjonalny `polityka.json`). `pola_oceny`
sprowadza oba do jednego zestawu pól, tak jak robi to składanie (`pola_zgodne` w `danaco-code-cli`): politykę własną miejsca daje
`izolacja.ukryj_polityke_anthropic` albo niepusty `polityka.json`, konta to `konta_modelu`, a źródło instrukcji wynika z `instrukcja.json`.
"""

import fnmatch
from pathlib import PurePosixPath
from typing import Any

from . import code_cli_stages as etapy_code_cli
from .config_git import UKLAD_NOWY
from .config_recognition import parsuj_flagi, wartosc_zmiennej_w_rekordzie, zmienna_widoczna

TRYB_NAKLADKI = "nakladka"
USTAWIENIA_Z_TRESCI = "(treść JSON)"
# Do 11.10.2026 asystent programu diagnostycznego uruchamiał Code CLI z kopią ustawień miejsca (z okresem pamięci modelu właściciela) zapisaną w katalogu roboczym;
# dziś używa pliku miejsca bez zmian, a dawne uruchomienia z kopią zostają w dzienniku przez czas jego retencji, więc nadal są rozpoznawane.
PLIK_USTAWIEN_ASYSTENTA = "ustawienia-cli.json"
# Asystent programu został przeniesiony do projektu danaco-official; dawny identyfikator zostaje rozpoznawany dla uruchomień w dzienniku.
MIEJSCA_ASYSTENTA = ("danaco-official/asystent",)
ELEMENTY = (
    "instrukcja systemowa", "ustawienia i ich źródła", "tryb uprawnień", "sandbox", "narzędzia", "serwery MCP", "hooki", "model",
    "wysiłek", "zmienne środowiska", "katalog konfiguracji i pamięć", "polityka zarządzana", "skille i pluginy", "podagenci i orkiestracja",
    "konta i tokeny",
)
ZMIENNE_PODAGENTOW = (
    "CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS", "CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS", "CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH", "CLAUDE_CODE_DISABLE_WORKFLOWS",
    "CLAUDE_CODE_SUBAGENT_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL_FORCE",
)
PLIK_USTAWIEN = "ustawienia.json"
PLIK_POLITYKI = "polityka/managed-settings.json"
# Skróty SHA-256 pustej polityki miejsca (`{}` z końcem wiersza i bez): sesja z ukrytą polityką serwera (pusty tmpfs w miejscu katalogu
# polityki) nie widzi wtedy żadnego pliku, co jest zgodne z pustą polityką miejsca.
SKROTY_PUSTEJ_POLITYKI = frozenset({
    "ca3d163bab055381827226140568f3bef7eaac187cebd76878e0b63e9e442356",
    "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a",
})
ZNACZNIK_USTALA_APLIKACJA = "nie dotyczy: ustala aplikacja"
ZNACZNIK_KATALOG_KONTA = "katalog konta bez zmiany"
STATUSY_ALARMOWE = ("niezgodne", "poza-rejestrem")


def _el(element: str, wynik: str, powod: str) -> dict[str, str]:
    return {"element": element, "wynik": wynik, "powod": powod}


def _zgodny(element: str, powod: str) -> dict[str, str]:
    return _el(element, "zgodny", powod)


def _niezgodny(element: str, powod: str) -> dict[str, str]:
    return _el(element, "niezgodny", powod)


def _nieweryfikowalny(element: str, powod: str) -> dict[str, str]:
    return _el(element, "nieweryfikowalny", powod)


def _nie_dotyczy(element: str, powod: str) -> dict[str, str]:
    return _el(element, "nie_dotyczy", powod)


def _flagi_nakladki(polecenie: dict[str, Any], istniejace: list[str]) -> list[str]:
    """Flagi, które nakładka (`claude-nakladka`) dokłada do wywołania aplikacji: `flagi_wymuszone` (w głównym obiekcie albo w sekcji `aplikacja`)
    i jedno `--settings` z ustawieniami miejsca (o ile `argumenty` go jeszcze nie mają). Samo `argumenty` ich nie zawiera, więc bez nich oczekiwanie byłoby puste."""
    sekcja = polecenie.get("aplikacja") if isinstance(polecenie.get("aplikacja"), dict) else {}
    wymuszone = polecenie["flagi_wymuszone"] if "flagi_wymuszone" in polecenie else sekcja.get("flagi_wymuszone")
    argumenty: list[str] = []
    for flaga, wartosc in (wymuszone if isinstance(wymuszone, dict) else {}).items():
        if wartosc is True:
            argumenty.append(str(flaga))
        elif wartosc is not False and wartosc is not None:
            argumenty += [str(flaga), str(wartosc)]
    if isinstance(polecenie.get("ustawienia"), str) and polecenie["ustawienia"] and "--settings" not in istniejace:
        argumenty += ["--settings", polecenie["ustawienia"]]
    return argumenty


def oczekiwane_flagi(polecenie: dict[str, Any]) -> dict[str, Any]:
    """Flagi oczekiwane od procesu: argumenty z `polecenie.json`, a dla nakładki na wywołanie aplikacji także flagi wymuszone i plik ustawień miejsca."""
    argumenty = [str(a) for a in polecenie.get("argumenty", [])]
    if polecenie.get("tryb") == TRYB_NAKLADKI:
        argumenty += _flagi_nakladki(polecenie, argumenty)
    return parsuj_flagi([str(polecenie.get("program") or "claude"), *argumenty])


def pola_oceny(miejsce: dict[str, Any]) -> dict[str, Any]:
    """Pola miejsca w jednej postaci dla obu układów. Układ nowy dostaje pola dawnego profilu wyliczone z jego plików (jak przy składaniu):
    `konta` (z `konta_modelu`), `polityka` (`wlasna`, gdy jest `izolacja.ukryj_polityke_anthropic` albo niepusty
    `polityka.json`, inaczej `serwera`) i `tresc.zrodlo` (`aplikacja`, gdy `instrukcja.json` niczego nie podaje). Pole `izolacja` zostaje nietknięte."""
    pola = dict(miejsce.get("pola") or {})
    if miejsce.get("uklad") != UKLAD_NOWY:
        return pola
    pliki = miejsce.get("pliki") or {}
    instrukcja = pliki.get("instrukcja.json") or {}
    wlasna = bool((pola.get("izolacja") or {}).get("ukryj_polityke_anthropic")) or bool(pliki.get("polityka.json"))
    ma_instrukcje = bool(instrukcja.get("podstawa") or instrukcja.get("bloki") or str(instrukcja.get("dopisek_wlasciciela") or "").strip())
    pola.update({
        "konta": list(pola.get("konta_modelu") or []), "polityka": "wlasna" if wlasna else "serwera",
        "tresc": {"zrodlo": "repozytorium" if ma_instrukcje else "aplikacja"},
    })
    return pola


def _porownaj(element: str, nazwa: str, oczekiwana: Any, faktyczna: Any, brak: str) -> dict[str, str]:
    if faktyczna is None:
        return _niezgodny(element, brak)
    if oczekiwana != faktyczna:
        return _niezgodny(element, f"{nazwa}: {faktyczna!r} zamiast {oczekiwana!r}")
    return _zgodny(element, f"{nazwa}: {faktyczna}")


def _zmienne_oczekiwane(polecenie: dict[str, Any]) -> dict[str, str]:
    """Zmienne profilu możliwe do zobaczenia w rekordzie uruchomienia, w takiej postaci jak w rekordzie (ucięte i zamaskowane)."""
    return {k: wartosc_zmiennej_w_rekordzie(str(v)) for k, v in (polecenie.get("zmienne") or {}).items() if not str(v).startswith("<") and zmienna_widoczna(k)}


def _ustawienia_nietkniete(zlozone: dict[str, Any]) -> bool | None:
    if not zlozone.get("skroty"):
        return None
    return PLIK_USTAWIEN not in zlozone.get("zmienione_pliki", [])


def elementy_zgodnosci(miejsce: dict[str, Any], zlozone: dict[str, Any] | None, u: dict[str, Any]) -> list[dict[str, str]]:
    """Piętnaście elementów profilu: oczekiwanie z konfiguracji złożonej i pliku miejsca wobec uruchomienia `u`."""
    pola = pola_oceny(miejsce)
    nowy = miejsce.get("uklad") == UKLAD_NOWY
    plik_instrukcji = (miejsce.get("pliki") or {}).get("instrukcja.json") or {}
    polecenie = (zlozone or {}).get("polecenie")
    if zlozone is None or polecenie is None:
        return [_nieweryfikowalny(e, "miejsce nie ma konfiguracji złożonej na tym serwerze") for e in ELEMENTY]
    oczekiwane = oczekiwane_flagi(polecenie)
    flagi = u["flagi"]
    zmienne = u.get("zmienne") or {}
    oczekiwane_zmienne = _zmienne_oczekiwane(polecenie)
    wynik: dict[str, dict[str, str]] = {}

    zrodlo_tresci = (pola.get("tresc") or {}).get("zrodlo", "repozytorium")
    instrukcja = flagi.get("instrukcja")
    oczekiwana_instrukcja = oczekiwane.get("instrukcja") or {}
    nazwa = "instrukcja systemowa"
    if nowy and zrodlo_tresci == "aplikacja":
        wynik[nazwa] = _nie_dotyczy(nazwa, "miejsce nie ustawia instrukcji (instrukcja.json jest pusty): ustala ją aplikacja")
    elif zrodlo_tresci == "aplikacja" and instrukcja is None:
        # Dawny układ z `tresc.zrodlo: aplikacja` (np. e-kancelaria/account-checks): konfiguracja złożona nie ma instrukcji, a aplikacja
        # wysyła samo pytanie kontrolne; to ten sam przypadek co pusty instrukcja.json w nowym układzie, a nie odstępstwo od miejsca.
        wynik[nazwa] = _nie_dotyczy(nazwa, "instrukcją zarządza aplikacja (tresc.zrodlo: aplikacja), a konfiguracja złożona nie ma własnej instrukcji")
    elif nowy and plik_instrukcji.get("przez") == "hook":
        wynik[nazwa] = _nieweryfikowalny(nazwa, "instrukcję dostarcza hook początku sesji, więc nie ma jej w wierszu polecenia; sprawdza ją próba miejsca w danaco-code-cli")
    elif instrukcja is None:
        wynik[nazwa] = _niezgodny(nazwa, "brak własnej instrukcji systemowej: działa standardowa instrukcja Claude Code")
    elif instrukcja["rodzaj"] == "dopisana" and oczekiwana_instrukcja.get("rodzaj") != "dopisana":
        wynik[nazwa] = _niezgodny(nazwa, "instrukcja tylko dopisana do standardowej, a miejsce zastępuje standardową")
    elif zrodlo_tresci == "aplikacja":
        wynik[nazwa] = _zgodny(nazwa, "instrukcją zarządza aplikacja miejsca")
    elif instrukcja["rodzaj"] == "tekst":
        wynik[nazwa] = _niezgodny(nazwa, "instrukcja przekazana jako tekst w wierszu polecenia, a nie z pliku miejsca")
    elif oczekiwana_instrukcja.get("rodzaj") == "dopisana" and instrukcja["rodzaj"] != "dopisana":
        wynik[nazwa] = _niezgodny(nazwa, "instrukcja zastępuje standardową, a miejsce tylko dopisuje do standardowej")
    else:
        wynik[nazwa] = _porownaj(nazwa, "plik instrukcji", oczekiwana_instrukcja.get("sciezka"), instrukcja["sciezka"], "")

    nazwa = "ustawienia i ich źródła"
    nakladka = polecenie.get("tryb") == TRYB_NAKLADKI
    # Nowy układ: źródła ustawień ustala `zrodla_ustawien` miejsca; bez tego pola decyduje aplikacja i flaga nie jest oceniana.
    zrodla_oczekiwane = oczekiwane.get("setting_sources") if nowy else ""
    if zrodla_oczekiwane is not None and flagi.get("setting_sources") != zrodla_oczekiwane:
        if zrodla_oczekiwane == "":
            wynik[nazwa] = _niezgodny(nazwa, 'brak --setting-sources "": Code CLI czyta ustawienia kont, projektu i polityki serwera')
        else:
            wynik[nazwa] = _niezgodny(nazwa, f"źródła ustawień: {flagi.get('setting_sources')!r} zamiast {zrodla_oczekiwane!r} (zrodla_ustawien miejsca)")
    elif nakladka and flagi.get("ustawienia") == USTAWIENIA_Z_TRESCI:
        # Nakładka scala ustawienia miejsca z ustawieniami aplikacji w jedno `--settings` z treścią JSON; treści (mogą mieć tokeny) rekord nie zapisuje.
        wynik[nazwa] = _zgodny(nazwa, "ustawienia miejsca scalone z ustawieniami aplikacji (jedno --settings z treścią)")
    elif miejsce.get("id") in MIEJSCA_ASYSTENTA and PurePosixPath(str(flagi.get("ustawienia") or "")).name == PLIK_USTAWIEN_ASYSTENTA:
        wynik[nazwa] = _zgodny(nazwa, "kopia ustawień miejsca z okresem pamięci modelu, zapisana przez asystenta w jego katalogu roboczym")
    else:
        wynik[nazwa] = _porownaj(nazwa, "plik ustawień", oczekiwane.get("ustawienia"), flagi.get("ustawienia"), "brak --settings")

    nazwa = "tryb uprawnień"
    wynik[nazwa] = _porownaj(nazwa, "tryb", oczekiwane.get("tryb_uprawnien"), flagi.get("tryb_uprawnien"), "brak --permission-mode: tryb domyślny z pytaniami o zgodę")

    nazwa = "sandbox"
    konto = pola.get("konto")
    if konto and u["konto"] != konto:
        wynik[nazwa] = _niezgodny(nazwa, f"proces działa na koncie {u['konto']} zamiast {konto}")
    elif (pola.get("terytorium") or {}).get("zakres") == "projekt" and not u.get("jednostka"):
        wynik[nazwa] = _niezgodny(nazwa, "terytorium projektu wymaga jednostki systemd, a proces działa poza jednostką")
    else:
        wynik[nazwa] = _zgodny(nazwa, f"konto {u['konto']}" + (f", jednostka {u['jednostka']}" if u.get("jednostka") else "") + "; właściwości jednostki sprawdza test wersji")

    nazwa = "narzędzia"
    wynik[nazwa] = _porownaj(nazwa, "narzędzia", oczekiwane.get("narzedzia"), flagi.get("narzedzia"), "brak --tools: pełny zestaw narzędzi wbudowanych")

    nazwa = "serwery MCP"
    mcp_aplikacji = [s for s in (((miejsce.get("pliki") or {}).get("narzedzia.json") or {}).get("mcp_aplikacji") or []) if isinstance(s, str)]
    # Nowy układ: `--strict-mcp-config` wynika z `narzedzia.mcp_tylko_z_miejsca`, więc jego brak to niezgodność tylko wtedy, gdy miejsce flagi wymaga.
    if not flagi.get("strict_mcp") and (oczekiwane.get("strict_mcp") or not nowy):
        wynik[nazwa] = _niezgodny(nazwa, "brak --strict-mcp-config: Code CLI czyta serwery MCP spoza miejsca")
    elif (
        mcp_aplikacji
        and set(oczekiwane.get("mcp_config", [])) <= set(flagi.get("mcp_config", []))
        and set(flagi.get("mcp_config", [])) - set(oczekiwane.get("mcp_config", []))
    ):
        # Serwery hostowane przez aplikację (`narzedzia.json` › `mcp_aplikacji`) dostarcza aplikacja własnym plikiem konfiguracji MCP
        # (e-kancelaria/lexaipro: lex-baza-prawa); miejsce je dopuszcza, więc dodatkowy plik obok plików miejsca nie jest odstępstwem.
        wynik[nazwa] = _zgodny(nazwa, "serwery miejsca i serwery hostowane przez aplikację: " + ", ".join(mcp_aplikacji))
    elif sorted(flagi.get("mcp_config", [])) != sorted(oczekiwane.get("mcp_config", [])):
        wynik[nazwa] = _niezgodny(nazwa, f"plik MCP: {flagi.get('mcp_config')!r} zamiast {oczekiwane.get('mcp_config')!r}")
    elif not flagi.get("strict_mcp"):
        wynik[nazwa] = _zgodny(nazwa, "serwery miejsca; miejsce nie wymaga --strict-mcp-config (mcp_tylko_z_miejsca wyłączone)")
    else:
        wynik[nazwa] = _zgodny(nazwa, "tylko serwery miejsca (--strict-mcp-config)")

    nietkniete = _ustawienia_nietkniete(zlozone)
    for nazwa, opis in (("hooki", "hooki"), ("skille i pluginy", "skille i pluginy")):
        if nietkniete is None:
            wynik[nazwa] = _nieweryfikowalny(nazwa, "brak skrótów plików złożonych w odcisku")
        elif nietkniete:
            wynik[nazwa] = _zgodny(nazwa, f"{opis} wynikają z pliku ustawień zgodnego z odciskiem")
        else:
            wynik[nazwa] = _niezgodny(nazwa, "plik ustawień zmieniony poza składaniem")

    nazwa = "model"
    wynik[nazwa] = _porownaj(nazwa, "model", oczekiwane.get("model"), u.get("model"), "brak --model: model domyślny konta")

    nazwa = "wysiłek"
    if not pola.get("wysilek"):
        wynik[nazwa] = _nie_dotyczy(nazwa, "miejsce nie ustawia wysiłku: domyślny Code CLI albo wybór aplikacji" if nowy else "wysiłek z profilu wzorcowego")
    else:
        wynik[nazwa] = _porownaj(nazwa, "wysiłek", oczekiwane.get("wysilek"), u.get("wysilek"), "brak --effort: wysiłek domyślny")

    nazwa = "zmienne środowiska"
    ogolne = {k: v for k, v in oczekiwane_zmienne.items() if k not in ZMIENNE_PODAGENTOW and k != "CLAUDE_CONFIG_DIR"}
    roznice = [k for k, v in ogolne.items() if zmienne.get(k) != v]
    # Zmienne, które miejsce ma wyczyścić przed startem (`zmienne.json` › `usun`), nie mogą być w środowisku procesu.
    nieusuniete = sorted(k for k in polecenie.get("zmienne_usun") or [] if k in zmienne)
    if zmienne.get("DANACO_PROFILE") is None:
        wynik[nazwa] = _niezgodny(nazwa, "brak zmiennej DANACO_PROFILE: uruchomienie nie przyznaje się do miejsca")
    elif u["miejsce"]["sprzeczne"]:
        wynik[nazwa] = _niezgodny(nazwa, f"zmienna DANACO_PROFILE ({u['miejsce']['ze_zmiennej']}) sprzeczna z plikami konfiguracji ({u['miejsce']['z_plikow']})")
    elif roznice:
        wynik[nazwa] = _niezgodny(nazwa, "inne wartości zmiennych: " + ", ".join(sorted(roznice)[:6]))
    elif nieusuniete:
        wynik[nazwa] = _niezgodny(nazwa, "zmienne, które miejsce ma usunąć, są w środowisku procesu: " + ", ".join(nieusuniete[:6]))
    else:
        wynik[nazwa] = _zgodny(nazwa, f"{len(ogolne)} zmiennych profilu zgodnych")

    nazwa = "katalog konfiguracji i pamięć"
    katalog = zmienne.get("CLAUDE_CONFIG_DIR")
    if str((zlozone.get("elementy") or {}).get(nazwa, "")).startswith(ZNACZNIK_KATALOG_KONTA):
        wynik[nazwa] = _zgodny(nazwa, "katalog konta bez zmiany, jak w profilu miejsca" + (f" ({katalog})" if katalog else ""))
    elif not katalog:
        wynik[nazwa] = _niezgodny(nazwa, "brak CLAUDE_CONFIG_DIR: Code CLI używa katalogu ~/.claude konta")
    elif PurePosixPath(katalog).name == ".claude" and oczekiwane_zmienne.get("CLAUDE_CONFIG_DIR") is None:
        wynik[nazwa] = _niezgodny(nazwa, f"katalog konfiguracji konta ({katalog}) zamiast własnego katalogu miejsca")
    else:
        wynik[nazwa] = _zgodny(nazwa, f"własny katalog {katalog}")

    nazwa = "polityka zarządzana"
    if pola.get("polityka") == "wlasna":
        oczekiwany_skrot = (zlozone.get("skroty") or {}).get(PLIK_POLITYKI)
        # Zgodność wsteczna dziennika: nowe rekordy mają `managed_settings_digest`, starsze (przez okres retencji) `polityka_skrot`.
        digest = u["managed_settings_digest"] if "managed_settings_digest" in u else u.get("polityka_skrot")
        if digest is None and oczekiwany_skrot not in SKROTY_PUSTEJ_POLITYKI:
            wynik[nazwa] = _niezgodny(nazwa, "proces nie widzi przesłoniętej polityki miejsca w /etc/claude-code")
        elif digest is None:
            wynik[nazwa] = _zgodny(nazwa, "polityka miejsca jest pusta, a polityka serwera ukryta: proces nie widzi żadnej polityki")
        elif oczekiwany_skrot and digest != oczekiwany_skrot:
            wynik[nazwa] = _niezgodny(nazwa, "polityka widziana przez proces różni się od polityki miejsca")
        else:
            wynik[nazwa] = _zgodny(nazwa, "proces widzi politykę miejsca")
    else:
        wynik[nazwa] = _nieweryfikowalny(nazwa, "obowiązuje polityka serwera; jej stan sprawdza kontrola konfiguracji serwera")

    nazwa = "podagenci i orkiestracja"
    oczekiwani_agenci = {k: v for k, v in oczekiwane_zmienne.items() if k in ZMIENNE_PODAGENTOW}
    roznice_agentow = [k for k, v in oczekiwani_agenci.items() if zmienne.get(k) != v]
    if not oczekiwani_agenci:
        wynik[nazwa] = _nie_dotyczy(nazwa, "profil wzorcowy bez własnych limitów")
    elif roznice_agentow:
        wynik[nazwa] = _niezgodny(nazwa, "inne wartości: " + ", ".join(sorted(roznice_agentow)))
    else:
        wynik[nazwa] = _zgodny(nazwa, "limity podagentów zgodne")

    nazwa = "konta i tokeny"
    if not pola.get("konta"):
        wynik[nazwa] = _nie_dotyczy(nazwa, "miejsce nie używa kont płatnika")
    elif u.get("uwierzytelnienie") == "klucz-api":
        wynik[nazwa] = _niezgodny(nazwa, "uruchomienie z kluczem API zamiast tokenu konta właściciela")
    elif u.get("uwierzytelnienie") == "token-oauth":
        wynik[nazwa] = _zgodny(nazwa, "token konta przekazany procesowi")
    else:
        wynik[nazwa] = _nieweryfikowalny(nazwa, "sposób uwierzytelnienia niewidoczny w środowisku procesu")

    # Element, który wybiera aplikacja (Hub, Console: tryb uprawnień, narzędzia, model, wysiłek), odcisk oznacza „nie dotyczy: ustala aplikacja”;
    # profil miejsca nie ma wtedy oczekiwania, więc porównanie z pustym oczekiwaniem dawałoby fałszywe „inaczej”.
    elementy_odcisku = zlozone.get("elementy") or {}
    for nazwa in ELEMENTY:
        if str(elementy_odcisku.get(nazwa, "")).startswith(ZNACZNIK_USTALA_APLIKACJA):
            wynik[nazwa] = _nie_dotyczy(nazwa, "wybiera aplikacja, a nie profil miejsca")

    return [wynik[e] for e in ELEMENTY]


def sprawdz_binarke(u: dict[str, Any], magazyn: str, stan: dict[str, Any] | None, polecenie: dict[str, Any] | None) -> dict[str, Any]:
    """Czy uruchamiany plik Code CLI pochodzi z magazynu Code CLI i czy ma wersję przypiętą etapowi miejsca (starszy proces to uwaga, nie niezgodność)."""
    binarka = u["binarka"]
    wynik: dict[str, Any] = {"zgodna": binarka["rodzaj"] == "code-cli", "rodzaj": binarka["rodzaj"], "sciezka": binarka["sciezka"], "wersja": binarka["wersja"], "uwaga": None}
    if not wynik["zgodna"]:
        wynik["powod"] = f"uruchamiany plik spoza magazynu Code CLI ({magazyn}): {binarka['sciezka']}"
        return wynik
    wynik["powod"] = f"uruchamiany plik z magazynu Code CLI, wersja {binarka['wersja'] or 'nieznana'}"
    przedrostek = etapy_code_cli.PRZEDROSTEK_PROGRAMU
    program = str(polecenie.get("program")) if polecenie else ""
    etap = binarka.get("etap") or (program.rsplit(przedrostek, 1)[-1] if przedrostek in program else None)
    # `etap` bywa nazwą kanoniczną (staging, production z programu `<przedrostek><etap>`) albo dotychczasową z danych automatu;
    # stan automatu czytamy pod obiema.
    przypieta = (etapy_code_cli.odczyt(stan, etapy_code_cli.kanoniczny(etap) or etap) or {}).get("wersja") if etap else None
    if przypieta and binarka["wersja"] and przypieta != binarka["wersja"]:
        wynik["uwaga"] = f"proces działa na wersji {binarka['wersja']}, a przypięta do etapu {etap} jest {przypieta} (proces sprzed zmiany przypięcia)"
    return wynik


def wyjatek_dla(u: dict[str, Any], wyjatki: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Zatwierdzony wyjątek, który obejmuje uruchomienie: miejsce z wyjątkiem albo ścieżka (katalog roboczy, program, katalog konfiguracji) z wzorca."""
    identyfikator = u["miejsce"]["id"]
    sciezki = [s for s in (u.get("katalog_roboczy"), u["binarka"].get("sciezka"), (u.get("zmienne") or {}).get("CLAUDE_CONFIG_DIR")) if s]
    for wyjatek in wyjatki:
        if wyjatek.get("miejsce") and wyjatek["miejsce"] == identyfikator:
            return wyjatek
        # Wzorzec „/katalog/*” obejmuje też sam katalog, np. katalog roboczy równy korzeniowi projektu.
        if any(fnmatch.fnmatchcase(s, wzorzec) or fnmatch.fnmatchcase(s.rstrip("/") + "/", wzorzec) for wzorzec in wyjatek.get("sciezki", []) for s in sciezki):
            return wyjatek
    return None


def ocen_uruchomienie(
    u: dict[str, Any], miejsca: dict[str, dict[str, Any]], wyjatki: list[dict[str, Any]], zlozone: dict[str, Any] | None,
    magazyn: str, stan: dict[str, Any] | None, serwer: str,
) -> dict[str, Any]:
    """Ocena jednego uruchomienia: `status` (`zgodne`, `niezgodne`, `wyjatek`, `poza-rejestrem`, `nieoceniane`), powody, elementy i binarka."""
    wynik: dict[str, Any] = {"status": "nieoceniane", "powody": [], "elementy": [], "binarka": None, "wyjatek": None, "miejsce": u["miejsce"]["id"]}
    if u["kategoria"] in ("proba", "informacyjne", "podagent"):
        wynik["powody"] = {
            "proba": ["próba uruchamiana przez danaco-code-cli (test wersji albo miejsca)"],
            "informacyjne": ["wywołanie bez modelu (wersja, pomoc, polecenie pomocnicze)"],
            "podagent": ["proces podagenta: oceniany razem z uruchomieniem nadrzędnym"],
        }[u["kategoria"]]
        return wynik
    wynik["binarka"] = sprawdz_binarke(u, magazyn, stan, (zlozone or {}).get("polecenie"))
    wyjatek = wyjatek_dla(u, wyjatki)
    if wyjatek is not None:
        wynik.update(status="wyjatek", wyjatek=wyjatek, powody=[f"zatwierdzony wyjątek: {wyjatek['powod']} ({wyjatek['zatwierdzono']})"])
        return wynik
    identyfikator = u["miejsce"]["id"]
    miejsce = miejsca.get(identyfikator) if identyfikator else None
    if miejsce is None or miejsce.get("pola") is None:
        powod = f"miejsce {identyfikator} nie istnieje w rejestrze" if identyfikator else "uruchomienie nie przyznaje się do żadnego miejsca z rejestru"
        wynik.update(status="poza-rejestrem", powody=[powod])
        if not wynik["binarka"]["zgodna"]:
            wynik["powody"].append(wynik["binarka"]["powod"])
        return wynik
    pola = miejsce["pola"]
    powody = []
    if serwer not in pola.get("serwery", []):
        powody.append(f"miejsce nie jest przypisane do serwera {serwer}")
    if not wynik["binarka"]["zgodna"]:
        powody.append(wynik["binarka"]["powod"])
    elementy = elementy_zgodnosci(miejsce, zlozone, u)
    wynik["elementy"] = elementy
    powody += [f"{e['element']}: {e['powod']}" for e in elementy if e["wynik"] == "niezgodny"]
    wynik["status"] = "niezgodne" if powody else "zgodne"
    wynik["powody"] = powody
    return wynik
