"""Zainstalowane hooki Code CLI według serwera i miejsca oraz ich wywołania z ostatnich 24 godzin.

Źródła (tylko odczyt):
1. Polityka zarządzana serwera `danaco-code-cli-config/managed/<serwer>/managed-settings.json` — hooki każdej sesji każdego konta na serwerze; limity czasu
   wynikają z `managed/hook-limits.json` (generator wpisuje je do polityki, więc pokazywana wartość jest tą, która działa).
2. Plik `hooki.json` miejsca nowego układu: `z_polityki_serwera` (miejsce przejmuje hooki polityki), `pomijane` (programy, które w tym miejscu same się
   wyłączają przez `DANACO_SKIPPED_HOOKS`) i `dodatkowe` (hooki tylko tego miejsca).
3. Transkrypty sesji z ostatnich 24 godzin (`projects/*/*.jsonl` w katalogach konfiguracji kont): wpisy `attachment` typu `hook_*` z poleceniem, kodem wyjścia
   i czasem trwania. Klient zapisuje wpis tylko wtedy, gdy hook coś zwrócił albo zablokował, więc liczby to dolna granica wywołań.

Zmiany: hooki polityki zmienia karta „Polityka serwera”, hooki miejsca — edytor miejsca; ta część karty niczego nie zapisuje.
"""

import json
import os
import threading
import time
from datetime import datetime
from typing import Any

from .... import config_polityka, danaco_code_cli_sessions, config_zakres as z
from ....config_zakres import SERWERY
from ....kontekst import Kontekst, iso
from ....ustawienia import Ustawienia

OKNO_S = 24 * 3600
LIMIT_CZASU_S = 8.0
MAKS_PLIKOW = 3000
MAKS_BAJTOW_PLIKU = 64 * 1024 * 1024
PAMIEC_S = 300.0
ZNACZNIK = b'"hook_'

# Nazwy programów hooków w `/usr/local/sbin`: planowana (plan zmiany nazw hooków) i dotychczasowa, która działa dziś na serwerach (`danaco-praca-hook`,
# `danaco-straze-hook`, …). Program czyta oba brzmienia (decyzja D-25), tak jak `etapy_code_cli` czyta obie nazwy etapu; słownik znika po zmianie nazw na serwerach.
NAZWY_PROGRAMOW_HOOKOW = {
    "danaco-work-hook": ("danaco-work-hook", "danaco-praca-hook"),
    "danaco-guard-hook": ("danaco-guard-hook", "danaco-straze-hook"),
    "danaco-session-hook": ("danaco-session-hook", "danaco-sesja-hook"),
    "danaco-language-hook": ("danaco-language-hook", "danaco-jezyk-hook"),
    "danaco-post-write-hook": ("danaco-post-write-hook", "danaco-po-zapisie-hook"),
    "danaco-single-test-hook": ("danaco-single-test-hook", "danaco-jednokrotne-testy-hook"),
    "danaco-required-review-hook": ("danaco-required-review-hook", "danaco-obowiazek-przegladu-hook"),
    "danaco-required-studio-hook": ("danaco-required-studio-hook", "danaco-obowiazek-studia-hook"),
}
_NAZWY_KANONICZNE = {nazwa: planowana for planowana, nazwy in NAZWY_PROGRAMOW_HOOKOW.items() for nazwa in nazwy}


def kanoniczna_nazwa_programu(nazwa: Any) -> str:
    """Planowana nazwa programu hooka dla nazwy z danych (dawnej albo planowanej); nazwa spoza słownika wraca bez zmian."""
    return _NAZWY_KANONICZNE.get(str(nazwa or ""), str(nazwa or ""))


def ten_sam_program(nazwa: Any, inna: Any) -> bool:
    """Czy dwie nazwy programów hooków (w dowolnym brzmieniu) wskazują ten sam program."""
    return kanoniczna_nazwa_programu(nazwa) == kanoniczna_nazwa_programu(inna)


OPISY_PROGRAMOW = {
    "danaco-guard-hook": "Straż serwera: odrzuca polecenia i polecenia dla modelu niezgodne z zasadami (kasowanie poza koszem, sekrety, konfiguracja bez hasła).",
    "danaco-work-hook": "Tryb pracy: pilnuje zleceń, zgłoszeń do sesji głównej i czuwania; ocenia użycie narzędzi i polecenie dla modelu według trybu pracy.",
    "danaco-programs-hook": "Programy Danaco: wymaga opisu programu przed pierwszym użyciem i kieruje uruchomienia na danaco-nexus.",
    "danaco-single-test-hook": "Jednokrotne testy: nie pozwala powtórzyć tego samego testu na niezmienionym kodzie.",
    "danaco-language-hook": "Język: przypomina o pracy po polsku i sprawdza język odpowiedzi.",
    "danaco-session-hook": "Sesja: zapisuje katalog, przebieg i stan sesji (start, polecenie dla modelu, zatrzymanie, kompaktowanie, koniec).",
    "danaco-secrets-hook": "Sekrety: na start sesji podaje wykaz miejsc z sekretami i pilnuje, żeby wartości nie trafiały na ekran.",
    "danaco-post-write-hook": "Po zapisie: sprawdza zapisany plik walidatorami stylu, nazw i standardu interfejsu.",
    "danaco-approval-hook": "Zatwierdzenia: odpowiada na prośby o zgodę na narzędzie według zasad miejsca.",
    "danaco-directory-hook": "Katalog roboczy: pilnuje zmiany katalogu sesji.",
    "danaco-profile-rules-hook": "Reguły profilu: stosuje reguły z pliku hook-rules.json.",
    "danaco-zasady-miejsca-hook": "Zasady miejsca: na starcie sesji i podagenta dokłada do kontekstu zasady serwera z pliku zasad miejsca.",
    "danaco-required-review-hook": "Przegląd wzorców: pierwszy zapis pliku wizualnego w sesji wymaga obejrzenia arkuszy z galerii wzorców.",
    "danaco-required-studio-hook": "Studio projektowe: praca wizualna (pliki projektowe, strony, generatory obrazu) tylko w otwartym sandboxie studia.",
}
NAZWY_ZDARZEN = {
    "PreToolUse": "Przed narzędziem", "PostToolUse": "Po narzędziu", "PostToolUseFailure": "Po błędzie narzędzia", "SessionStart": "Start sesji",
    "SessionEnd": "Koniec sesji", "SubagentStart": "Start podagenta", "SubagentStop": "Koniec podagenta", "UserPromptSubmit": "Wysłanie polecenia dla modelu",
    "Stop": "Zatrzymanie", "StopFailure": "Błąd zatrzymania", "PreCompact": "Przed kompaktowaniem", "PermissionRequest": "Prośba o zgodę",
    "CwdChanged": "Zmiana katalogu", "Notification": "Powiadomienie",
}
TYPY_WPISOW = {
    "hook_success": "ok", "hook_additional_context": "ok", "hook_system_message": "ok", "hook_permission_decision": "ok",
    "hook_blocking_error": "blokada", "hook_non_blocking_error": "blad", "hook_error_during_execution": "blad", "hook_cancelled": "blad",
}

_pamiec: dict[str, Any] = {"czas": 0.0, "wynik": None}
_blokada = threading.Lock()


def program(polecenie: Any) -> str:
    return str(polecenie or "").split(" ", 1)[0].rsplit("/", 1)[-1]


def _hook(zdarzenie: str, matcher: Any, polecenie: str, limit: Any, zrodlo: str) -> dict[str, Any]:
    nazwa = program(polecenie)
    return {"zdarzenie": zdarzenie, "zdarzenie_opis": NAZWY_ZDARZEN.get(zdarzenie, zdarzenie), "matcher": matcher if isinstance(matcher, str) else "",
            "polecenie": polecenie, "program": nazwa, "limit_s": limit if isinstance(limit, (int, float)) else None, "zrodlo": zrodlo,
            "opis": OPISY_PROGRAMOW.get(kanoniczna_nazwa_programu(nazwa), "Hook bez opisu: nie ma go na liście znanych programów.")}


def _dodatkowe(hooki: dict[str, Any]) -> list[dict[str, Any]]:
    wynik = []
    for zdarzenie, lista in (hooki.get("dodatkowe") or {}).items() if isinstance(hooki.get("dodatkowe"), dict) else []:
        for wpis in lista if isinstance(lista, list) else []:
            if isinstance(wpis, dict) and isinstance(wpis.get("polecenie"), str):
                wynik.append(_hook(zdarzenie, wpis.get("matcher"), wpis["polecenie"], wpis.get("limit_s"), "miejsce"))
    return wynik


def _pomijany(hook: dict[str, Any], pomijane: list[str]) -> str | None:
    """`pelny`, gdy program jest pominięty w całości, `czesciowy` przy wpisie `program:zasada`, inaczej `None`; nazwa programu w dowolnym brzmieniu."""
    for wpis in pomijane:
        nazwa, _, zasada = wpis.partition(":")
        if ten_sam_program(nazwa, hook["program"]):
            return "czesciowy" if zasada else "pelny"
    return None


def zainstalowane(u: Ustawienia) -> dict[str, Any]:
    """Hooki polityki zarządzanej i miejsc dla każdego serwera (z repozytorium `danaco-config`)."""
    miejsca = z.miejsca_nowego_ukladu(u)
    serwery: dict[str, Any] = {}
    for serwer in SERWERY:
        try:
            dane = z.czytaj_obiekt_json(u, config_polityka.sciezka_polityki(serwer))
            polityka = [_hook(h["zdarzenie"], h["matcher"], h["polecenie"], h["limit"], "polityka") for h in config_polityka._hooki_plaskie(dane.get("hooks"))]
            blad = None
        except Exception as wyjatek:  # noqa: BLE001 - brak albo uszkodzony plik polityki to stan do pokazania, nie błąd odczytu karty
            polityka, blad = [], str(wyjatek)[:300]
        lista = []
        for identyfikator, pliki in miejsca.items():
            if serwer not in ((pliki.get("profile.json") or {}).get("serwery") or SERWERY):
                continue
            hooki = pliki.get("hooki.json") or {}
            z_polityki = hooki.get("z_polityki_serwera") is True
            pomijane = [p for p in hooki.get("pomijane") or [] if isinstance(p, str)]
            wpisy = [{**h, "pominiety": _pomijany(h, pomijane)} for h in polityka] if z_polityki else []
            wpisy += [{**h, "pominiety": None} for h in _dodatkowe(hooki)]
            lista.append({"id": identyfikator, "z_polityki": z_polityki, "pomijane": pomijane, "hooki": wpisy})
        serwery[serwer] = {"polityka": polityka, "blad_polityki": blad, "miejsca": lista}
    return {"serwery": serwery, "zdarzenia": NAZWY_ZDARZEN}


def _wpisy_pliku(sciezka: str, od: float, koniec: float) -> tuple[list[dict[str, Any]], bool]:
    wynik: list[dict[str, Any]] = []
    try:
        deskryptor = os.open(sciezka, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return wynik, False
    with os.fdopen(deskryptor, "rb") as plik:
        przeczytane = 0
        for wiersz in plik:
            przeczytane += len(wiersz)
            if przeczytane > MAKS_BAJTOW_PLIKU or time.monotonic() > koniec:
                return wynik, True
            if ZNACZNIK not in wiersz:
                continue
            try:
                rekord = json.loads(wiersz)
            except ValueError:
                continue
            zal = rekord.get("attachment") if isinstance(rekord, dict) else None
            if not isinstance(zal, dict) or zal.get("type") not in TYPY_WPISOW:
                continue
            czas = _czas(rekord.get("timestamp"))
            if czas is None or czas < od:
                continue
            polecenie = _polecenie(zal)
            if not polecenie:
                continue
            wynik.append({"typ": zal["type"], "zdarzenie": zal.get("hookEvent") or str(zal.get("hookName") or "").split(":", 1)[0],
                          "polecenie": polecenie, "kod": zal.get("exitCode"),
                          "czas_ms": zal.get("durationMs") if isinstance(zal.get("durationMs"), (int, float)) else None})
    return wynik, False


def _polecenie(zalacznik: dict[str, Any]) -> str:
    """Polecenie hooka z wpisu; blokada niesie je tylko w treści (`[/usr/local/sbin/program]: …`). Wpisy zbiorcze (kontekst, komunikat) bez polecenia
    powtarzają wywołania zapisane osobno, więc się ich nie liczy."""
    if isinstance(zalacznik.get("command"), str) and zalacznik["command"]:
        return zalacznik["command"]
    blokada = zalacznik.get("blockingError")
    tekst = blokada.get("blockingError") if isinstance(blokada, dict) else blokada
    if isinstance(tekst, str) and tekst.startswith("[/"):
        return tekst[1:tekst.find("]")] if "]" in tekst[:300] else ""
    return ""


def _czas(tekst: Any) -> float | None:
    if not isinstance(tekst, str):
        return None
    try:
        return datetime.fromisoformat(tekst.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def statystyki(k: Kontekst, _parametry: Any = None, teraz: float | None = None) -> dict[str, Any]:
    """Wywołania hooków z transkryptów ostatnich 24 godzin na tym serwerze, zebrane według (program, zdarzenie). Wynik pamiętany 5 minut."""
    teraz = time.time() if teraz is None else teraz
    with _blokada:
        if _pamiec["wynik"] is not None and teraz - _pamiec["czas"] < PAMIEC_S:
            return _pamiec["wynik"]
    od = teraz - OKNO_S
    koniec = time.monotonic() + LIMIT_CZASU_S
    grupy: dict[tuple[str, str], dict[str, Any]] = {}
    pliki = przyciete = 0
    czesciowe = False
    for korzen in danaco_code_cli_sessions.korzenie_konfiguracji(k):
        for _identyfikator, sciezka in danaco_code_cli_sessions._transkrypty(korzen):
            try:
                if os.stat(sciezka, follow_symlinks=False).st_mtime < od:
                    continue
            except OSError:
                continue
            if pliki >= MAKS_PLIKOW or time.monotonic() > koniec:
                czesciowe = True
                break
            pliki += 1
            wpisy, uciete = _wpisy_pliku(sciezka, od, koniec)
            przyciete += int(uciete)
            for w in wpisy:
                klucz = (program(w["polecenie"]) or "?", w["zdarzenie"] or "?")
                g = grupy.setdefault(klucz, {"program": klucz[0], "zdarzenie": klucz[1], "wywolania": 0, "ok": 0, "blokady": 0, "bledy": 0, "czas_ms_suma": 0, "czas_ms_maks": 0, "z_czasem": 0})
                g["wywolania"] += 1
                g[{"ok": "ok", "blokada": "blokady", "blad": "bledy"}[TYPY_WPISOW[w["typ"]]]] += 1
                if w["czas_ms"] is not None:
                    g["czas_ms_suma"] += w["czas_ms"]
                    g["czas_ms_maks"] = max(g["czas_ms_maks"], w["czas_ms"])
                    g["z_czasem"] += 1
    lista = []
    for g in sorted(grupy.values(), key=lambda x: (-x["wywolania"], x["program"], x["zdarzenie"])):
        sredni = round(g["czas_ms_suma"] / g["z_czasem"]) if g["z_czasem"] else None
        lista.append({k2: v for k2, v in g.items() if k2 not in ("czas_ms_suma", "z_czasem")} | {"czas_ms_sredni": sredni})
    wynik = {"serwer": k.ustawienia.serwer, "od": iso(od), "wygenerowano": iso(teraz), "pliki": pliki, "czesciowe": czesciowe or przyciete > 0, "grupy": lista}
    with _blokada:
        _pamiec.update(czas=teraz, wynik=wynik)
    return wynik


def wyczysc_pamiec() -> None:
    with _blokada:
        _pamiec.update(czas=0.0, wynik=None)
