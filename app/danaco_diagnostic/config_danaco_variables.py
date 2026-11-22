# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Edytor zmiennych Danaco Code CLI: rejestr `danaco-code-cli-variables.json` (zmienne `DANACO_CODE_CLI_*` i `DANACO_CODE_SESSIONS_*`) i zasady wydań
(`release-rules.json`: `DANACO_CODE_CLI_STAGING_GRACE_MINUTES`, `DANACO_CODE_CLI_PRODUCTION_AFTER_PASSED_TEST`, `DANACO_CODE_CLI_ROLLBACK_POINT`,
`DANACO_CODE_CLI_VERSION_FREEZE`).

Rejestr jest jedynym źródłem wartości, które programy Code CLI (`danaco-code-cli`, uruchamiacze, przestrzeń sesji, proxy kont modelu) czytały dotąd jako stałe w kodzie.
Schemat plików jest angielski (od 27.10.2026, decyzja Danaco Official; bez okresu współistnienia ze schematem polskim): korzeń rejestru `description`, `format`, `variables`;
każda zmienna ma w rejestrze `value` (`null` = wartość domyślna programu), `default`, `type` (`liczba`, `tekst`, `lista`, `przelacznik`; wartości pól bez zmian), `program`,
`description`, `effect` (skutek zmiany) oraz pola maszynowe: `execution` (`brak`, `restart:<jednostka>`, `apply`), `tab` (grupa w oknie), opcjonalnie `range` [min, max],
`allowed_values` (lista dozwolonych) i `validation` (`systemd-analyze calendar`). Zasady wydań mają wartości jako klucze najwyższego poziomu `release-rules.json`, a opis
dla panelu w `variable_descriptions` tego pliku. Wewnętrzne API panelu (odpowiedź `odczytaj`, pola okna: `nazwa`, `typ`, `opis`, `skutek`, `domyslna`, `wartosc`,
`wykonanie`, `zakladka`, `zakres`, `wartosci`, `sprawdzenie`) nie zmienia się: mapowanie schematu plików na te pola odbywa się wyłącznie w `_wpis`, `_zakladka`
i `_zasady`. Pole `grupa` wpisu (kolejność w oknie) nie należy do słownika zmiany i zostaje bez zmian.
Panel zmienia wyłącznie wartości istniejących zmiennych (nowych nie zakłada, bo bez obsługi w programie nic by nie zmieniły) i sprawdza typ, zakres i wartości dozwolone.
Zapis idzie wspólnym potokiem `zapisz-zasob-konfiguracji` (rodzaj `zmienne-danaco`): podgląd „było → będzie”, okno skutków, commit, publikacja, a zaraz potem —
bez osobnego kliknięcia (decyzja Danaco Official 17.10.2026) — krok `zastosuj-zmienne-danaco` na obu serwerach: pobranie zmiany i `danaco-code-cli apply-variables`,
które wykonuje skutki (`apply`) i ponownie uruchamia jednostki z pola `wykonanie` (`restart:`). Wynik każdego serwera jest w oknie, a błąd — alarmem.
"""

import json
import re
import time
from typing import Any

from . import config_scope as z
from .config_git import blokada_zapisu
from .config_scope import Zmiana
from .context import BladZrodla, Kontekst
from .files import zapisz_atomowo
from .outside_sandbox import ostatni_wiersz, uruchom as uruchom_poza_sandbox
from .settings import Ustawienia
from .authentication import BladAkcji

RODZAJ = "zmienne-danaco"
IDENTYFIKATOR = "code-cli"
AKCJA_ZASTOSOWANIA = "zastosuj-zmienne-danaco"
PLIK_ZMIENNYCH = z.PLIK_ZMIENNYCH_DANACO
PLIK_ZASAD = z.PLIK_ZASAD_WYDAN
ZAMROZENIE = "DANACO_CODE_CLI_VERSION_FREEZE"
#: Pełna nazwa (DANACO_CODE_CLI_…, DANACO_CODE_SESSIONS_…) albo nazwa skrócona zmiennej należącej do grupy: przedrostek `DANACO_CODE_CLI_`
#: (DANACO_CODE_CLI) i pole `grupa` z pełną nazwą zmiennej-głowy (decyzja Danaco Official 19.10.2026).
WZOR_NAZWY = re.compile(r"^(?:DANACO_CODE_(?:CLI|SESSIONS)|DCC)_[A-Z0-9_]+\Z")
WZOR_WERSJI = re.compile(r"^\d{1,4}\.\d{1,4}\.\d{1,6}\Z")
WZOR_WYKONANIA = re.compile(r"^(?:brak|apply|restart:[A-Za-z0-9][A-Za-z0-9:_.@-]*\.(?:service|timer|path|socket))\Z")
TYPY = ("liczba", "tekst", "lista", "przelacznik")
MAKS_TEKSTU = 2048
MAKS_LISTY = 200
LIMIT_POLECENIA_S = 60.0
# `apply-variables` na tym serwerze (bez składania miejsc kilka sekund) i na drugim przez kanał panelu; razem z zapisem mieszczą się w limicie okna (170 s).
LIMIT_ZASTOSOWANIA_S = 50.0
LIMIT_ZASTOSOWANIA_ZDALNEGO_S = 80.0
PLIK_STANU_CODE_CLI = "apply-variables.json"
PLIK_WYNIKU_PANELU = "zastosowanie-zmiennych-danaco.json"
SPRAWDZENIE_KALENDARZA = "systemd-analyze calendar"
# Kolejność zakładek okna; zakładki spoza listy idą za nimi alfabetycznie.
ZAKLADKI = ("Code CLI / Wersje", "Code CLI / Proxy kont modelu", "Code CLI / Sesje", "Code CLI / Usługi", "Code CLI / Miejsca", "Code CLI / Limity czasu",
            "Code CLI / Inne")
# Dawne klucze zasad wydań (do 17.10.2026): czytane, gdy pliku nie przepisano jeszcze na nowe klucze; zapis panelu je usuwa.
DAWNE_KLUCZE_ZASAD = {"karencja_przedsionka_min": "DANACO_CODE_CLI_STAGING_GRACE_MINUTES", "produkcja_po_zaliczonym_tescie": "DANACO_CODE_CLI_PRODUCTION_AFTER_PASSED_TEST",
                      "punkt_przywracania": "DANACO_CODE_CLI_ROLLBACK_POINT"}
# Opisy zasad wydań na wypadek pliku bez `variable_descriptions` (danaco-config sprzed 17.10.2026); źródłem jest plik zasad. Klucze jak w schemacie plików (angielskie).
OPISY_ZASAD = {
    "DANACO_CODE_CLI_STAGING_GRACE_MINUTES": {"default": 0, "type": "liczba", "program": "danaco-code-cli", "range": [0, 10080],
                                              "description": "Ile minut wersja musi być przypięta do przedsionka (staging), zanim wolno ją przypiąć do produkcji.",
                                              "effect": "Od następnego wywołania danaco-code-cli (automat wydań, przypięcie produkcji)."},
    "DANACO_CODE_CLI_PRODUCTION_AFTER_PASSED_TEST": {"default": True, "type": "przelacznik", "program": "danaco-code-cli",
                                                     "description": "Automat przypina produkcję sam po zaliczonym teście wersji na przedsionku.",
                                                     "effect": "Od następnego przebiegu automatu i następnego kandydata z aplikacji."},
    "DANACO_CODE_CLI_ROLLBACK_POINT": {"default": "poprzednia-produkcja", "type": "tekst", "program": "danaco-code-cli", "allowed_values": ["poprzednia-produkcja", "brak"],
                                       "description": "Punkt przywracania: poprzednia produkcja zostaje w magazynie albo brak.", "effect": "Od następnego sprzątania wersji (cleanup)."},
    ZAMROZENIE: {"default": None, "type": "wersja", "program": "danaco-code-cli",
                 "description": "Jedyna dopuszczona wersja Code CLI. Automat, kandydaci z aplikacji, pobieranie i przypinanie innych wersji są odrzucane (poza cofnięciem "
                                "awaryjnym produkcji). Puste pole = bez zamrożenia.",
                 "effect": "Od następnego wywołania danaco-code-cli (automat wydań, panel wersji); trwających sesji nie dotyka."},
}


def _rejestr(u: Ustawienia) -> dict[str, Any]:
    dane = z.czytaj_obiekt_json(u, PLIK_ZMIENNYCH)
    if not isinstance(dane.get("variables"), dict):
        raise BladAkcji("cel-niedozwolony", f"Rejestr zmiennych Danaco ({PLIK_ZMIENNYCH}) nie ma obiektu „variables”.")
    return dane


def _zakladka(nazwa: str, opis: dict[str, Any]) -> str:
    """Zakładka z rejestru (pole `tab`), a dla zmiennych bez niej (dopisanych przez inne zmiany) — z nazwy i programu."""
    if isinstance(opis.get("tab"), str) and opis["tab"].strip():
        return opis["tab"].strip()
    program = str(opis.get("program") or "")
    if "TIMEOUT" in nazwa:
        return "Code CLI / Limity czasu"
    if "danaco-code-cli-gateway" in program:
        return "Code CLI / Proxy kont modelu"
    if nazwa.startswith("DANACO_CODE_SESSIONS_") or ("launcher" in program and "official" not in program) or "session" in program:
        return "Code CLI / Sesje"
    if "danaco-official-launcher" in program:
        return "Code CLI / Usługi"
    return "Code CLI / Inne" if program != "danaco-code-cli" else "Code CLI / Wersje"


def _liczby(wartosc: Any) -> list[float] | None:
    if isinstance(wartosc, list) and len(wartosc) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in wartosc) and wartosc[0] <= wartosc[1]:
        return list(wartosc)
    return None


def _wpis(nazwa: str, opis: dict[str, Any], plik: str, wartosc: Any, jawna: bool) -> dict[str, Any]:
    wykonanie = opis.get("execution") if isinstance(opis.get("execution"), str) and WZOR_WYKONANIA.match(opis.get("execution")) else "brak"
    typ = opis.get("type") if opis.get("type") in (*TYPY, "wersja") else "tekst"
    wartosci = opis.get("allowed_values") if isinstance(opis.get("allowed_values"), list) and opis.get("allowed_values") else None
    return {"nazwa": nazwa, "plik": plik, "typ": typ, "program": str(opis.get("program") or ""), "opis": str(opis.get("description") or ""),
            "skutek": str(opis.get("effect") or ""), "domyslna": opis.get("default"), "wartosc": wartosc, "jawna": jawna,
            "efektywna": opis.get("default") if not jawna else wartosc, "wykonanie": wykonanie,
            "restart": wykonanie.removeprefix("restart:") if wykonanie.startswith("restart:") else None, "zakladka": _zakladka(nazwa, opis),
            "zakres": _liczby(opis.get("range")) if typ == "liczba" else None, "wartosci": wartosci,
            "sprawdzenie": opis.get("validation") if opis.get("validation") == SPRAWDZENIE_KALENDARZA else None,
            "grupa": opis.get("grupa") if isinstance(opis.get("grupa"), str) and WZOR_NAZWY.match(opis.get("grupa")) else None}


def _klucz_grupy(para: tuple[str, Any]) -> tuple[str, int, str]:
    """Kolejność w oknie: zmienne bez grupy alfabetycznie, a grupa razem — najpierw głowa (pełna nazwa), potem członkowie."""
    nazwa, opis = para
    grupa = opis.get("grupa") if isinstance(opis, dict) and isinstance(opis.get("grupa"), str) else None
    return (grupa or nazwa, 0 if not grupa or grupa == nazwa else 1, nazwa)


def _zasady(u: Ustawienia) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Zasady wydań i opisy ich zmiennych (z pliku, a bez `variable_descriptions` — wbudowane); dawne klucze wartości dają wartość, gdy brak nowego."""
    zasady = z.czytaj_obiekt_json(u, PLIK_ZASAD)
    opisy = zasady.get("variable_descriptions") if isinstance(zasady.get("variable_descriptions"), dict) else {}
    opisy = {n: o for n, o in {**OPISY_ZASAD, **opisy}.items() if isinstance(o, dict) and WZOR_NAZWY.match(n)}
    for dawny, nowy in DAWNE_KLUCZE_ZASAD.items():
        if nowy not in zasady and dawny in zasady:
            zasady[nowy] = zasady[dawny]
    return zasady, opisy


def odczytaj(u: Ustawienia) -> dict[str, Any]:
    """Stan dla okna: zasady wydań i zmienne rejestru (z wartością jawną albo domyślną), zakładki, znacznik wersji obu plików (`baza`) i ostatnie
    zastosowanie na serwerach."""
    rejestr = _rejestr(u)
    zasady, opisy = _zasady(u)
    zmienne = []
    for nazwa, opis in opisy.items():
        wartosc = zasady.get(nazwa)
        zmienne.append(_wpis(nazwa, opis, PLIK_ZASAD, wartosc, wartosc is not None))
    zmienne += [_wpis(n, o, PLIK_ZMIENNYCH, o.get("value"), o.get("value") is not None)
                for n, o in sorted(rejestr["variables"].items(), key=_klucz_grupy) if isinstance(o, dict) and WZOR_NAZWY.match(n)]
    obecne = {w["zakladka"] for w in zmienne}
    zakladki = [t for t in ZAKLADKI if t in obecne] + sorted(obecne - set(ZAKLADKI))
    return {"pliki": [PLIK_ZMIENNYCH, PLIK_ZASAD], "opis": str(rejestr.get("description") or ""), "baza": z.wersja_plikow(u, [PLIK_ZMIENNYCH, PLIK_ZASAD]), "zmienne": zmienne,
            "zakladki": zakladki, "zastosowanie": ostatnie_zastosowanie(u)}


def sprawdz_wartosc(nazwa: str, typ: str, domyslna: Any, wartosc: Any, zakres: list[float] | None = None, wartosci: list[Any] | None = None) -> Any:
    """Wartość zgodna z typem zmiennej (`None` = powrót do domyślnej); liczby nieujemne i całkowite, gdy domyślna jest całkowita, w `zakres`; lista o elementach
    typu elementów domyślnej; tekst w jednym wierszu (z `wartosci`, gdy podane); przełącznik true/false. Zamrożenie wersji to numer wersji `x.y.z` albo `None`."""
    if wartosc is None:
        return None
    if typ == "wersja":
        if not isinstance(wartosc, str) or not WZOR_WERSJI.match(wartosc.strip()):
            raise BladAkcji("zle-zadanie", f"{nazwa} to numer wersji w postaci 2.1.301 albo puste pole (bez zamrożenia).")
        return wartosc.strip()
    if typ == "przelacznik":
        if not isinstance(wartosc, bool):
            raise BladAkcji("zle-zadanie", f"{nazwa} to przełącznik: włączony albo wyłączony.")
        return wartosc
    if typ == "liczba":
        if isinstance(wartosc, bool) or not isinstance(wartosc, (int, float)):
            raise BladAkcji("zle-zadanie", f"{nazwa} to liczba.")
        if isinstance(domyslna, int) and not isinstance(domyslna, bool) and not float(wartosc).is_integer():
            raise BladAkcji("zle-zadanie", f"{nazwa} to liczba całkowita.")
        if wartosc < 0:
            raise BladAkcji("zle-zadanie", f"{nazwa} nie może być ujemna.")
        if nazwa.endswith("_PORT") and not 1 <= wartosc <= 65535:
            raise BladAkcji("zle-zadanie", f"{nazwa} to numer portu od 1 do 65535.")
        if zakres is not None and not zakres[0] <= wartosc <= zakres[1]:
            raise BladAkcji("zle-zadanie", f"{nazwa} to liczba od {_pokaz(zakres[0])} do {_pokaz(zakres[1])}.")
        return int(wartosc) if isinstance(domyslna, int) and not isinstance(domyslna, bool) else wartosc
    if typ == "lista":
        if not isinstance(wartosc, list) or len(wartosc) > MAKS_LISTY:
            raise BladAkcji("zle-zadanie", f"{nazwa} to lista (najwyżej {MAKS_LISTY} pozycji).")
        wzor = domyslna[0] if isinstance(domyslna, list) and domyslna else None
        for e in wartosc:
            if isinstance(wzor, int) and not isinstance(wzor, bool):
                if isinstance(e, bool) or not isinstance(e, int):
                    raise BladAkcji("zle-zadanie", f"{nazwa}: każda pozycja listy to liczba całkowita.")
            elif not isinstance(e, str) or not e.strip() or "\n" in e or len(e) > MAKS_TEKSTU:
                raise BladAkcji("zle-zadanie", f"{nazwa}: każda pozycja listy to niepusty tekst w jednym wierszu.")
        return [e.strip() if isinstance(e, str) else e for e in wartosc]
    if not isinstance(wartosc, str) or not wartosc.strip() or len(wartosc) > MAKS_TEKSTU or any(ord(c) < 32 for c in wartosc):
        raise BladAkcji("zle-zadanie", f"{nazwa} to niepusty tekst w jednym wierszu (najwyżej {MAKS_TEKSTU} znaków).")
    if wartosci is not None and wartosc.strip() not in wartosci:
        raise BladAkcji("zle-zadanie", f"{nazwa} przyjmuje jedną z wartości: {', '.join(map(str, wartosci))}.")
    return wartosc.strip()


def sprawdz_kalendarz(k: Kontekst | None, nazwa: str, wartosc: str) -> None:
    """Wyrażenie kalendarza systemd sprawdzone przez `systemd-analyze calendar` (to samo sprawdzenie robi potem `apply-variables`)."""
    if k is None:
        raise BladAkcji("blad-wykonania", f"{nazwa}: nie można sprawdzić kalendarza bez dostępu do systemu.")
    try:
        kod, wyjscie = k.uruchom(["systemd-analyze", "calendar", wartosc], 15.0)
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", f"{nazwa}: nie udało się sprawdzić kalendarza ({blad}).") from blad
    if kod != 0:
        raise BladAkcji("zle-zadanie", f"{nazwa}: „{wartosc}” nie jest poprawnym kalendarzem systemd ({ostatni_wiersz(wyjscie)}). Przykład: *-*-* 03:30:00 UTC.")


def zbuduj_zmiane(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any]) -> Zmiana:
    """Zadanie okna: `zmienne` = {NAZWA: wartość albo `null` (wartość domyślna)}; pozostałe zmienne zostają bez zmian."""
    biezace = odczytaj(u)
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != biezace["baza"]:
        raise BladAkcji("cel-zmienil-sie", "Zmienne Danaco zmieniły się od chwili odczytu. Odśwież widok i powtórz zmianę.")
    obce = [p for p in zadanie if p not in ("rodzaj", "baza", "autor", "zmienne")]
    zmienne = zadanie.get("zmienne")
    if obce or not isinstance(zmienne, dict):
        raise BladAkcji("zle-zadanie", "Zmianę zmiennych Danaco opisuje obiekt „zmienne” (nazwa → wartość albo null).")
    znane = {w["nazwa"]: w for w in biezace["zmienne"]}
    nieznane = [n for n in zmienne if n not in znane]
    if nieznane:
        raise BladAkcji("cel-niedozwolony", f"Panel nie zakłada nowych zmiennych: {nieznane[0]} nie ma w rejestrze (zmienną dodaje się razem z jej obsługą w programie).")
    rejestr = _rejestr(u)
    zasady, _ = _zasady(u)
    roznice: list[dict[str, Any]] = []
    zmienione: set[str] = set()
    restarty: set[str] = set()
    wykonywane: list[str] = []
    for nazwa in sorted(zmienne):
        wpis = znane[nazwa]
        wartosc = sprawdz_wartosc(nazwa, wpis["typ"], wpis["domyslna"], zmienne[nazwa], wpis["zakres"], wpis["wartosci"])
        if wpis["plik"] == PLIK_ZASAD and wartosc is None:
            # Zasady wydań nie mają `null` (poza zamrożeniem): „domyślna” to zapis wartości domyślnej.
            wartosc = wpis["domyslna"]
        if wartosc == wpis["wartosc"]:
            continue
        if wartosc is not None and wpis["sprawdzenie"] == SPRAWDZENIE_KALENDARZA:
            sprawdz_kalendarz(k, nazwa, wartosc)
        if wpis["plik"] == PLIK_ZASAD:
            zasady[nazwa] = wartosc
        else:
            rejestr["variables"][nazwa]["value"] = wartosc
        if wpis["restart"]:
            restarty.add(wpis["restart"])
        if wpis["wykonanie"] == "apply":
            wykonywane.append(nazwa)
        zmienione.add(wpis["plik"])
        roznice.append({"etykieta": nazwa, "bylo": wpis["efektywna"] if wpis["jawna"] else f"domyślna ({_pokaz(wpis['domyslna'])})",
                        "jest": wartosc if wartosc is not None else f"domyślna ({_pokaz(wpis['domyslna'])})"})
    if not roznice:
        return Zmiana(RODZAJ, IDENTYFIKATOR, {}, [], [], serwery=list(z.SERWERY))
    if PLIK_ZASAD in zmienione:
        for dawny in DAWNE_KLUCZE_ZASAD:
            zasady.pop(dawny, None)
    pliki = {s: z.serializuj(rejestr if s == PLIK_ZMIENNYCH else zasady) for s in sorted(zmienione)}
    for sciezka in pliki:
        z.sprawdz_sciezke(RODZAJ, sciezka)
    if restarty:
        ryzyko = {"poziom": "srednie", "powod": f"po zapisie zostaną uruchomione ponownie na obu serwerach: {', '.join(sorted(restarty))}; zapytania w toku mogą zostać przerwane."}
    elif wykonywane:
        ryzyko = {"poziom": "srednie", "powod": "zmiana od razu po zapisie przełącza jednostki systemd na obu serwerach (danaco-code-cli apply-variables)."}
    else:
        ryzyko = {"poziom": "srednie", "powod": "zmiana działa w każdym następnym uruchomieniu programów Code CLI na obu serwerach."}
    uwagi = ["Zaraz po zapisie i publikacji panel sam stosuje zmianę na obu serwerach: pobranie zmiany i danaco-code-cli apply-variables. Wynik każdego serwera "
             "pokaże okno, a błąd — alarm.",
             *([f"Ponowne uruchomienie (pole „wykonanie”): {', '.join(sorted(restarty))}."] if restarty else []),
             *([f"Skutek w systemie wykonuje apply-variables: {', '.join(wykonywane)}."] if wykonywane else []),
             "Pozostałe zmienne programy Code CLI czytają przy każdym uruchomieniu: zmiana działa od następnego wywołania, trwających sesji nie zmienia."]
    return Zmiana(RODZAJ, IDENTYFIKATOR, pliki, [], roznice, ryzyko, serwery=list(z.SERWERY), uwagi=uwagi)


def _pokaz(w: Any) -> str:
    if w is None:
        return "brak"
    if isinstance(w, bool):
        return "włączony" if w else "wyłączony"
    return ", ".join(map(str, w)) if isinstance(w, list) else str(w)


# --- zastosowanie na serwerach ------------------------------------------------------------------------------------------------


def _wynik_polecenia(wyjscie: str) -> dict[str, Any] | None:
    """Obiekt JSON z wyjścia `apply-variables --json` (wyjście łączy stdout i stderr, więc JSON szuka się od pierwszej klamry)."""
    poczatek = wyjscie.find("{")
    if poczatek < 0:
        return None
    try:
        dane, _ = json.JSONDecoder().raw_decode(wyjscie[poczatek:])
    except ValueError:
        return None
    return dane if isinstance(dane, dict) else None


def _zastosuj_tutaj(k: Kontekst, u: Ustawienia) -> dict[str, Any]:
    from . import config_write as config_zapis  # config_zapis importuje moduły edytorów

    with blokada_zapisu(u):
        if not u.serwer_wydaje_polecenia:
            config_zapis.pobierz_konfiguracje(u)
    try:
        kod, wyjscie = uruchom_poza_sandbox(k, [str(u.danaco_config.program), "--server", u.serwer, "apply-variables", "--json"], LIMIT_ZASTOSOWANIA_S)
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", f"Nie udało się uruchomić danaco-code-cli apply-variables na serwerze {u.serwer}: {blad}") from blad
    dane = _wynik_polecenia(wyjscie)
    if dane is None:
        raise BladAkcji("blad-wykonania", f"danaco-code-cli apply-variables na serwerze {u.serwer} zakończyło się kodem {kod} bez wyniku: {ostatni_wiersz(wyjscie)}")
    zmiany = [str(x) for x in dane.get("zmiany") or []]
    bledy = [str(x) for x in dane.get("bledy") or []]
    wiersze = [f"{u.serwer}: {x}" for x in zmiany] + [f"{u.serwer}: BŁĄD: {x}" for x in bledy]
    if kod != 0 or bledy:
        raise BladAkcji("blad-wykonania", f"Zastosowanie zmiennych Danaco na serwerze {u.serwer} nie powiodło się: {'; '.join(bledy) or ostatni_wiersz(wyjscie)}",
                        wiersze=wiersze)
    opis = f"zmiany: {len(zmiany)}" if zmiany else "stan serwera był już zgodny z rejestrem"
    return {"komunikat": f"Zastosowano zmienne Danaco na serwerze {u.serwer} ({opis}; commit {str(dane.get('commit') or '?')[:9]}).", "wiersze": wiersze,
            "szczegoly": {"serwer": u.serwer, "zmian": len(zmiany)}}


def zastosuj(k: Kontekst, u: Ustawienia) -> dict[str, Any]:
    """Pobiera zmiany konfiguracji (`git pull --ff-only`; serwer zapisu ma je u siebie) i uruchamia `danaco-code-cli apply-variables`, które wykonuje skutki
    zmiennych w systemie i ponownie uruchamia jednostki z pola `wykonanie`. Błąd to odmowa z opisem (wiersze zmian i błędów w `wiersze`); wynik trafia do
    pliku panelu tego serwera (z niego alarm)."""
    try:
        wynik = _zastosuj_tutaj(k, u)
    except BladAkcji as blad:
        _zapisz_wynik_panelu(u, {"serwer": u.serwer, "stan": "blad", "zrodlo": "lokalnie", "komunikat": blad.komunikat, "wiersze": list(blad.dodatkowe.get("wiersze") or [])})
        raise
    _zapisz_wynik_panelu(u, {"serwer": u.serwer, "stan": "ok", "zrodlo": "lokalnie", "komunikat": wynik["komunikat"], "wiersze": wynik["wiersze"]})
    return wynik


def zastosuj_na_serwerze(k: Kontekst, u: Ustawienia, serwer: str, opublikowano: bool = True) -> dict[str, Any]:
    """Krok `zastosuj-zmienne-danaco` dla serwera: ten serwer — od razu; drugi — przez kanał panelu (podpisane polecenie, SSH), po publikacji zmiany
    (drugi serwer pobiera ją z repozytorium zdalnego). Zwraca wpis wyniku (`serwer`, `stan`: ok, blad, pominiety, `komunikat`, `wiersze`)."""
    if serwer == u.serwer:
        try:
            wynik = zastosuj(k, u)
            return {"serwer": serwer, "stan": "ok", "komunikat": wynik["komunikat"], "wiersze": wynik.get("wiersze", [])}
        except BladAkcji as blad:
            return {"serwer": serwer, "stan": "blad", "komunikat": blad.komunikat, "wiersze": list(blad.dodatkowe.get("wiersze") or [])}
    polecenie = getattr(k, "polecenie_sasiada", None)
    sasiad = getattr(u, "sasiad", None)
    if polecenie is None or sasiad is None or sasiad(serwer) is None:
        wpis = {"serwer": serwer, "stan": "blad", "zrodlo": "polaczenie",
                "komunikat": f"Panel nie ma połączenia z serwerem {serwer}; zmienne zastosuje tam jednostka danaco-code-cli-apply-variables.path po pobraniu zmiany."}
    elif not opublikowano:
        wpis = {"serwer": serwer, "stan": "pominiety", "zrodlo": "polaczenie",
                "komunikat": f"Zmiana nie trafiła do repozytorium zdalnego, więc serwer {serwer} nie może jej pobrać; najpierw publikacja."}
    else:
        try:
            odpowiedz = polecenie(serwer, {"akcja": "zastosuj-zmienne-danaco", "cel": {"serwer": serwer}, "tryb": "wykonaj"}, LIMIT_ZASTOSOWANIA_ZDALNEGO_S)
            zrodlo = "zdalnie"
        except BladAkcji as blad:
            odpowiedz, zrodlo = {"ok": False, "komunikat": blad.komunikat}, "polaczenie"
        if not isinstance(odpowiedz, dict):
            odpowiedz, zrodlo = {"ok": False, "komunikat": f"Serwer {serwer} nie odpowiedział."}, "polaczenie"
        wiersze = [str(x) for x in odpowiedz.get("wiersze") or [] if isinstance(x, str)][:50]
        # Odmowę wykonania zapisuje u siebie drugi serwer (jego alarm); tu alarm daje tylko brak połączenia.
        wpis = {"serwer": serwer, "stan": "ok" if odpowiedz.get("ok") else "blad", "zrodlo": zrodlo, "komunikat": str(odpowiedz.get("komunikat") or "brak opisu"),
                "wiersze": wiersze}
    _zapisz_wynik_panelu(u, wpis)
    return {klucz: wartosc for klucz, wartosc in wpis.items() if klucz != "zrodlo"}


def zastosuj_na_serwerach(k: Kontekst, u: Ustawienia, opublikowano: bool) -> list[dict[str, Any]]:
    """Krok `zastosuj-zmienne-danaco` uruchomiony sam po zapisie: najpierw ten serwer, potem drugi."""
    return [zastosuj_na_serwerze(k, u, s, opublikowano) for s in [u.serwer, *[x for x in z.SERWERY if x != u.serwer]]]


def _zapisz_wynik_panelu(u: Ustawienia, wpis: dict[str, Any]) -> None:
    """Wynik kroku dla serwera w pliku panelu tego serwera (wpisy innych serwerów zostają); błąd zapisu nie psuje kroku."""
    try:
        katalog = u.katalog_danych_config
        dane = _czytaj_json(katalog / PLIK_WYNIKU_PANELU)
        serwery = {w["serwer"]: w for w in dane.get("serwery") or [] if isinstance(w, dict) and isinstance(w.get("serwer"), str)}
        serwery[wpis["serwer"]] = {**wpis, "czas": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        katalog.mkdir(parents=True, exist_ok=True, mode=0o700)
        zapisz_atomowo(katalog / PLIK_WYNIKU_PANELU, json.dumps({"format": 1, "serwery": list(serwery.values())}, ensure_ascii=False, indent=2) + "\n")
    except (OSError, AttributeError, TypeError):
        pass


def _czytaj_json(sciezka: Any) -> dict[str, Any]:
    try:
        dane = json.loads(sciezka.read_text(encoding="utf-8"))
    except (OSError, ValueError, AttributeError):
        return {}
    return dane if isinstance(dane, dict) else {}


def ostatnie_zastosowanie(u: Ustawienia) -> dict[str, Any]:
    """Ostatnie zastosowanie zmiennych: wynik `apply-variables` tego serwera (plik w magazynie, także z przebiegów po zmianie gałęzi danaco-config) i wyniki kroku
    panelu zapisane na tym serwerze."""
    magazyn = getattr(getattr(u, "danaco_config", None), "magazyn", None)
    code_cli = _czytaj_json(magazyn / PLIK_STANU_CODE_CLI) if magazyn is not None else {}
    panel = _czytaj_json(u.katalog_danych_config / PLIK_WYNIKU_PANELU) if hasattr(u, "katalog_danych_config") else {}
    return {"serwer": getattr(u, "serwer", None),
            "code_cli": {klucz: code_cli.get(klucz) for klucz in ("zastosowano", "wynik", "commit", "zmiany", "bledy")} if code_cli else None,
            "panel": [w for w in panel.get("serwery") or [] if isinstance(w, dict)]}


def naruszenia(u: Ustawienia) -> list[dict[str, Any]]:
    """Alarmy zastosowania zmiennych (znikają po udanym ponowieniu): błąd ostatniego `apply-variables` na tym serwerze (także z jednostki po zmianie gałęzi),
    nieudany krok panelu na tym serwerze (np. pobranie zmiany) i brak połączenia z drugim serwerem przy kroku wysłanym stąd."""
    stan = ostatnie_zastosowanie(u)
    wynik: list[dict[str, Any]] = []
    code_cli = stan["code_cli"] or {}
    if code_cli.get("wynik") == "blad":
        bledy = [str(b) for b in code_cli.get("bledy") or []]
        wynik.append({"klucz": "zmienne:apply-variables", "poziom": "krytyczny", "od": code_cli.get("zastosowano"), "rodzaj": "zmienne", "liczba": 1,
                      "tekst": f"Zastosowanie zmiennych Danaco na serwerze {stan['serwer']} nie powiodło się: {'; '.join(bledy[:3]) or 'brak opisu'}.",
                      "rada": "Szczegóły: Danaco Config › Zmienne Danaco. Po usunięciu przyczyny uruchom „Zastosuj zmienne” (danaco-code-cli apply-variables)."})
    for wpis in stan["panel"]:
        if wpis.get("stan") != "blad" or wpis.get("zrodlo") not in ("lokalnie", "polaczenie"):
            continue
        if wpis.get("zrodlo") == "lokalnie" and (code_cli.get("wynik") == "blad" or str(code_cli.get("zastosowano") or "") > str(wpis.get("czas") or "")):
            continue  # ten sam błąd ma już alarm z apply-variables albo późniejsze zastosowanie go zastąpiło
        wynik.append({"klucz": f"zmienne:zastosowanie:{wpis.get('serwer')}", "poziom": "krytyczny", "od": wpis.get("czas"), "rodzaj": "zmienne", "liczba": 1,
                      "tekst": f"Zmienne Danaco nie zostały zastosowane na serwerze {wpis.get('serwer')}: {wpis.get('komunikat')}",
                      "rada": "Uruchom „Zastosuj zmienne” dla tego serwera w Danaco Config › Zmienne Danaco, gdy przyczyna zostanie usunięta."})
    return wynik
