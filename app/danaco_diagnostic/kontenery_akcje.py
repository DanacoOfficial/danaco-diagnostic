"""Kontenery Docker: uruchomienie, zatrzymanie, restart i podgląd dziennika kontenera.

Rozmowa z Dockerem idzie przez jego gniazdo, tak jak odczyt listy w module `kontenery`. Podman nie jest tu obsługiwany:
na serwerach nie działa jako usługa systemowa, a kontenery użytkowników nie są widoczne dla tej usługi.
"""

import json
import re
import struct
import time
from typing import Any
from urllib.parse import quote

from . import kontenery
from .kontekst import Kontekst, iso
from .opis_akcji import OpisAkcji, potwierdzenie_wpisem
from .oczyszczanie import oczysc_tekst
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

URUCHOM = "uruchom-kontener"
ZATRZYMAJ = "zatrzymaj-kontener"
RESTART = "restartuj-kontener"
AKCJE = (URUCHOM, ZATRZYMAJ, RESTART)
GNIAZDO_DOCKERA = kontenery.GNIAZDO_DOCKERA
WZOR_NAZWY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
CZAS_NA_ZAMKNIECIE_S = 10
LIMIT_ZAPYTANIA_S = 5.0
LIMIT_ZMIANY_S = 40.0
LIMIT_STANU_S = 20.0
ODSTEP_STANU_S = 0.5
DOMYSLNA_LICZBA_WIERSZY = 200
MAKS_WIERSZY = 1000
MAKS_WIERSZY_DO_SZUKANIA = 3000
MAKS_ODPOWIEDZ_B = 6 * 1024 * 1024
MAKS_DLUGOSC_WIERSZA = 600
MAKS_DLUGOSC_SZUKANIA = 100


def _zapytanie(metoda: str, sciezka: str, czas_s: float) -> tuple[int, bytes]:
    try:
        polaczenie = kontenery._PolaczenieUnixowe(GNIAZDO_DOCKERA, czas_s)
        try:
            polaczenie.request(metoda, sciezka)
            odpowiedz = polaczenie.getresponse()
            return odpowiedz.status, odpowiedz.read(MAKS_ODPOWIEDZ_B)
        finally:
            polaczenie.close()
    except OSError as blad:
        raise BladAkcji("blad-wykonania", "Docker nie odpowiada albo brak dostępu do jego gniazda.") from blad


def _inspekcja(nazwa: str) -> dict[str, Any]:
    status, tresc = _zapytanie("GET", f"/containers/{quote(nazwa, safe='')}/json", LIMIT_ZAPYTANIA_S)
    if status == 404:
        raise BladAkcji("cel-zmienil-sie", f"Kontenera {nazwa} już nie ma na tym serwerze. Odśwież stronę.")
    if status != 200:
        raise BladAkcji("blad-wykonania", f"Docker odpowiedział kodem {status} na pytanie o kontener {nazwa}.")
    return json.loads(tresc)


def _dziala(szczegoly: dict[str, Any]) -> bool:
    return bool((szczegoly.get("State") or {}).get("Running"))


def _rozbierz_strumien(tresc: bytes, z_tty: bool) -> list[tuple[str, str]]:
    if z_tty:
        return [("stdout", w) for w in tresc.decode("utf-8", errors="replace").splitlines()]
    wiersze: list[tuple[str, str]] = []
    pozycja = 0
    while pozycja + 8 <= len(tresc):
        rodzaj, rozmiar = tresc[pozycja], struct.unpack(">I", tresc[pozycja + 4:pozycja + 8])[0]
        pozycja += 8
        kawalek = tresc[pozycja:pozycja + rozmiar]
        pozycja += rozmiar
        strumien = "stderr" if rodzaj == 2 else "stdout"
        wiersze += [(strumien, w) for w in kawalek.decode("utf-8", errors="replace").splitlines()]
    return wiersze


def _wiersz_dziennika(strumien: str, surowy: str) -> dict[str, Any]:
    czas, _, tekst = surowy.partition(" ")
    if not re.match(r"^\d{4}-\d{2}-\d{2}T", czas):
        czas, tekst = "", surowy
    return {"czas": czas[:19] + "Z" if czas else None, "strumien": strumien, "tekst": oczysc_tekst(tekst, MAKS_DLUGOSC_WIERSZA)}


def odczytaj_dziennik(_: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    p = parametry or {}
    nazwa, ile, szukaj = p.get("kontener"), p.get("wiersze", DOMYSLNA_LICZBA_WIERSZY), p.get("szukaj") or ""
    if not isinstance(nazwa, str) or not WZOR_NAZWY.fullmatch(nazwa):
        raise BladAkcji("zle-zadanie", "Nazwa kontenera jest niepoprawna.")
    if isinstance(ile, bool) or not isinstance(ile, int) or not 1 <= ile <= MAKS_WIERSZY:
        raise BladAkcji("zle-zadanie", f"Liczba wierszy musi być od 1 do {MAKS_WIERSZY}.")
    if not isinstance(szukaj, str) or len(szukaj) > MAKS_DLUGOSC_SZUKANIA:
        raise BladAkcji("zle-zadanie", "Szukany tekst jest niepoprawny albo za długi.")
    szczegoly = _inspekcja(nazwa)
    pobierane = MAKS_WIERSZY_DO_SZUKANIA if szukaj else ile
    status, tresc = _zapytanie("GET", f"/containers/{quote(nazwa, safe='')}/logs?stdout=1&stderr=1&timestamps=1&tail={pobierane}", LIMIT_ZMIANY_S)
    if status != 200:
        raise BladAkcji("blad-wykonania", f"Docker nie wydał dziennika kontenera {nazwa} (kod {status}).")
    wiersze = [_wiersz_dziennika(s, w) for s, w in _rozbierz_strumien(tresc, bool((szczegoly.get("Config") or {}).get("Tty")))]
    if szukaj:
        wiersze = [w for w in wiersze if szukaj.lower() in w["tekst"].lower()]
    return {"kontener": nazwa, "wiersze": wiersze[-ile:], "pobrano": iso(time.time())}


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"kontener"}:
        raise BladAkcji("zle-zadanie", "Kontener trzeba wskazać nazwą (kontener).")
    if not isinstance(cel["kontener"], str) or not WZOR_NAZWY.fullmatch(cel["kontener"]):
        raise BladAkcji("zle-zadanie", "Nazwa kontenera jest niepoprawna.")
    return {"kontener": cel["kontener"]}


def _nazwa_kanoniczna(szczegoly: dict[str, Any]) -> str:
    return str(szczegoly.get("Name") or "").lstrip("/")


def _chroniony(ustawienia: Ustawienia, nazwa: str, szczegoly: dict[str, Any]) -> bool:
    """Ochrona po nazwie z inspekcji i po celu z żądania: Docker rozwiązuje też pełny i krótki identyfikator oraz prefiks."""
    kanoniczna = _nazwa_kanoniczna(szczegoly)
    return kontenery.chroniony(ustawienia, nazwa) or (bool(kanoniczna) and kontenery.chroniony(ustawienia, kanoniczna))


def _sprawdz_ochrone(ustawienia: Ustawienia, akcja: str, nazwa: str, szczegoly: dict[str, Any] | None = None) -> None:
    if akcja != ZATRZYMAJ:
        return
    if szczegoly is not None and not _nazwa_kanoniczna(szczegoly):
        raise BladAkcji("cel-niedozwolony", f"Docker nie podał nazwy kontenera {nazwa}, więc nie da się sprawdzić, czy jest chroniony. Zatrzymanie jest wstrzymane.")
    if kontenery.chroniony(ustawienia, nazwa) or (szczegoly is not None and _chroniony(ustawienia, nazwa, szczegoly)):
        raise BladAkcji("cel-niedozwolony", f"Kontener {nazwa} jest chroniony (baza danych, poczta albo brama), więc z tej strony można go tylko uruchomić ponownie. Zatrzymanie odcięłoby od niego inne usługi.")


def _sprawdz_stan(akcja: str, nazwa: str, szczegoly: dict[str, Any]) -> None:
    dziala = _dziala(szczegoly)
    if akcja == URUCHOM and dziala:
        raise BladAkcji("cel-niedozwolony", f"Kontener {nazwa} już działa.")
    if akcja in (ZATRZYMAJ, RESTART) and not dziala:
        raise BladAkcji("cel-niedozwolony", f"Kontener {nazwa} nie działa, więc nie ma czego {'zatrzymywać' if akcja == ZATRZYMAJ else 'uruchamiać ponownie'}.")


def _porty_wystawione(szczegoly: dict[str, Any]) -> list[str]:
    wynik = []
    for port, powiazania in ((szczegoly.get("NetworkSettings") or {}).get("Ports") or {}).items():
        for powiazanie in powiazania or []:
            wynik.append(f"{powiazanie.get('HostIp') or '0.0.0.0'}:{powiazanie.get('HostPort')}→{port}")
    return wynik


def _towarzysze(nazwa: str, szczegoly: dict[str, Any]) -> list[str]:
    projekt = ((szczegoly.get("Config") or {}).get("Labels") or {}).get("com.docker.compose.project")
    if not projekt:
        return []
    filtry = quote(json.dumps({"label": [f"com.docker.compose.project={projekt}"], "status": ["running"]}))
    status, tresc = _zapytanie("GET", f"/containers/json?filters={filtry}", LIMIT_ZAPYTANIA_S)
    if status != 200:
        return []
    nazwy = {(w.get("Names") or [""])[0].lstrip("/") for w in json.loads(tresc)}
    return sorted(n for n in nazwy if n and n != nazwa)


def przygotuj(_: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    nazwa = cel["kontener"]
    _sprawdz_ochrone(ustawienia, akcja, nazwa)
    szczegoly = _inspekcja(nazwa)
    _sprawdz_ochrone(ustawienia, akcja, nazwa, szczegoly)
    _sprawdz_stan(akcja, nazwa, szczegoly)
    polityka = ((szczegoly.get("HostConfig") or {}).get("RestartPolicy") or {}).get("Name") or "brak"
    porty = _porty_wystawione(szczegoly)
    projekt = ((szczegoly.get("Config") or {}).get("Labels") or {}).get("com.docker.compose.project")
    fakty = [("Kontener", nazwa), ("Obraz", (szczegoly.get("Config") or {}).get("Image") or "nieznany"), ("Polityka restartu", polityka)]
    if porty:
        fakty.append(("Porty", ", ".join(porty)))
    if projekt:
        fakty.append(("Projekt", projekt))
    serwer = ustawienia.serwer
    if akcja == URUCHOM:
        return OpisAkcji(f"Uruchomić kontener {nazwa} na serwerze {serwer}?", ["Kontener ruszy z tą samą konfiguracją, z jaką został utworzony."],
                         "niskie", "uruchamia kontener zatrzymany wcześniej.", "tak", "Przycisk „Zatrzymaj” kończy jego pracę.", fakty)
    towarzysze = _towarzysze(nazwa, szczegoly)
    chroniony = _chroniony(ustawienia, nazwa, szczegoly)
    ostrzezenia = ["Połączenia z kontenerem zostaną przerwane, a procesy w nim dostaną prośbę o zakończenie."]
    if chroniony:
        ostrzezenia.append("To kontener chroniony (baza danych, poczta albo brama): korzystają z niego inne usługi, które na czas restartu stracą połączenie.")
    if porty:
        ostrzezenia.append("Usługi korzystające z wystawionych portów przestaną odpowiadać na czas przerwy.")
    if projekt:
        ostrzezenia.append(
            f"Kontener należy do projektu Docker Compose „{projekt}”. Ręczna zmiana jego stanu nie zmienia konfiguracji projektu: kolejne wdrożenie albo `docker compose up` może go uruchomić ponownie lub odtworzyć."
        )
    if towarzysze:
        ostrzezenia.append(f"W tym samym projekcie działają: {', '.join(towarzysze[:6])}{' i inne' if len(towarzysze) > 6 else ''}. Mogą zależeć od tego kontenera.")
    if akcja == ZATRZYMAJ:
        return OpisAkcji(f"Zatrzymać kontener {nazwa} na serwerze {serwer}?", ostrzezenia + ["Po zatrzymaniu kontener nie wstanie sam, dopóki go nie uruchomisz."],
                         "wysokie" if towarzysze else "srednie", "zatrzymanie przerywa pracę usługi w kontenerze.", "tak", "Przycisk „Uruchom” startuje kontener ponownie; dane w wolumenach zostają.", fakty,
                         potwierdzenie_wpisem(nazwa, "Aby potwierdzić zatrzymanie kontenera, wpisz jego nazwę"))
    return OpisAkcji(f"Uruchomić ponownie kontener {nazwa} na serwerze {serwer}?", ostrzezenia,
                     "wysokie" if towarzysze or chroniony else "srednie", "restart chronionego kontenera przerywa pracę usług, które z niego korzystają." if chroniony else "restart na chwilę przerywa pracę usługi w kontenerze.", "czesciowo",
                     "Kontener wraca do pracy sam po restarcie; przepada tylko to, co trzymał w pamięci.", fakty,
                     potwierdzenie_wpisem(nazwa, "Aby potwierdzić restart chronionego kontenera, wpisz jego nazwę") if chroniony else None)


def _poczekaj(nazwa: str, gotowy: Any) -> dict[str, Any]:
    koniec = time.monotonic() + LIMIT_STANU_S
    szczegoly = _inspekcja(nazwa)
    while not gotowy(szczegoly) and time.monotonic() < koniec:
        time.sleep(ODSTEP_STANU_S)
        szczegoly = _inspekcja(nazwa)
    return szczegoly


def wykonaj(_: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    nazwa = cel["kontener"]
    _sprawdz_ochrone(ustawienia, akcja, nazwa)
    przed = _inspekcja(nazwa)
    _sprawdz_ochrone(ustawienia, akcja, nazwa, przed)
    _sprawdz_stan(akcja, nazwa, przed)
    polecenie = {URUCHOM: "start", ZATRZYMAJ: f"stop?t={CZAS_NA_ZAMKNIECIE_S}", RESTART: f"restart?t={CZAS_NA_ZAMKNIECIE_S}"}[akcja]
    status, tresc = _zapytanie("POST", f"/containers/{quote(nazwa, safe='')}/{polecenie}", LIMIT_ZMIANY_S)
    if status not in (204, 304):
        przyczyna = oczysc_tekst(tresc.decode("utf-8", errors="replace"), 200)
        raise BladAkcji("blad-wykonania", f"Docker odmówił wykonania polecenia dla kontenera {nazwa}. Odpowiedź: {przyczyna or 'brak opisu'}")
    start_przed = (przed.get("State") or {}).get("StartedAt")
    if akcja == ZATRZYMAJ:
        po = _poczekaj(nazwa, lambda s: not _dziala(s))
        if _dziala(po):
            raise BladAkcji("blad-wykonania", f"Kontener {nazwa} nadal działa mimo polecenia zatrzymania.")
        return {"komunikat": f"Kontener {nazwa} został zatrzymany.", "szczegoly": {"kontener": nazwa, "stan": "inactive"}}
    po = _poczekaj(nazwa, lambda s: _dziala(s) and (akcja == URUCHOM or (s.get("State") or {}).get("StartedAt") != start_przed))
    if not _dziala(po) or (akcja == RESTART and (po.get("State") or {}).get("StartedAt") == start_przed):
        raise BladAkcji("blad-wykonania", f"Kontener {nazwa} nie wstał po poleceniu. Sprawdź jego dziennik.")
    slowo = "uruchomiony" if akcja == URUCHOM else "uruchomiony ponownie"
    return {"komunikat": f"Kontener {nazwa} został {slowo} i działa.", "szczegoly": {"kontener": nazwa, "stan": "active"}}
