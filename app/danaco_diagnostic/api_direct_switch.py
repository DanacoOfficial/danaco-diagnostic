# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Przełącznik połączenia bezpośredniego z silnikiem (bez bramy API): jedyne miejsce, w którym można go zmienić.

Domyślnie każdy proces na serwerze łączy się z modelem wyłącznie przez bramę API (zapora odrzuca połączenia z API dostawcy każdemu
kontu poza kontem bramy, ustawienia sesji wymuszają bramę). Danaco Official może to świadomie zmienić tylko tutaj: akcja `api-direct-on`
zdejmuje zaporę i wymóg bramy w ustawieniach sesji, `api-direct-off` je przywraca. Żaden agent ani zwykłe polecenie serwera nie ma do
tego dostępu; stan zapisuje i pilnuje (timer co minutę) program roota `danaco-api-direct-switch`, uruchamiany poza sandboxem usługi.

Obie akcje wymagają ponownego hasła Danaco Official także w zalogowanej sesji i działają tylko na serwerze, którego strona jest otwarta
(hasło sprawdza ten serwer; akcja nie przechodzi kanałem do drugiego serwera).

Zmiana stanu idzie podpisanym żądaniem: po weryfikacji hasła panel (konto usługi panelu) woła `danaco-api-direct-switch request-create on|off
--password-verified-at <epoka>` i dostaje identyfikator jednorazowego żądania (plik w `/run/danaco-api-direct-switch/requests`, ważny do 120 s,
podpis kluczem panelu); dopiero potem program roota uruchomiony poza sandboxem (`systemd-run`) stosuje je poleceniem `on|off --request <id>`.
Sam root bez podpisanego żądania stanu nie zmieni (odmowa i alarm). Klucz podpisu zakłada jednorazowo `danaco-api-direct-switch init-key` przy wdrożeniu.
"""

import json
import re
from pathlib import Path
from typing import Any

from . import password_verified, outside_sandbox as poza_sandbox
from .context import Kontekst
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

ON = "api-direct-on"
OFF = "api-direct-off"
AKCJE = (ON, OFF)
LOKALNE = AKCJE
HELPER = ("/usr/local/sbin/danaco-api-direct-switch",)
LIMIT_S = 60.0
REQUEST_ID = re.compile(r"^[0-9a-f]{32}\Z")
#: Kopia stanu publikowana przez program roota co minutę i przy każdej zmianie (konto usługi nie czyta /danaco-nexus/danaco-services/danaco-api-gateway/config).
STATUS_COPY = Path("/run/danaco-api-direct-switch/status.json")
MAX_STATUS_AGE_S = 180.0


def widok(teraz_unix: float, plik: Path | None = None) -> dict[str, Any]:
    """Stan przełącznika na tym serwerze dla karty Danaco Config: `dostepne`, `direct_requested`, `firewall_active`, `consistent`, `nieswiezy`."""
    try:
        dane = json.loads((plik or STATUS_COPY).read_text(encoding="utf-8"))
        wynik = {"dostepne": True, "direct_requested": bool(dane["direct_requested"]), "firewall_active": bool(dane["firewall_active"]),
                 "consistent": bool(dane["consistent"]), "checked_at": int(dane["checked_at"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {"dostepne": False, "powod": "Program przełącznika nie opublikował jeszcze stanu (timer danaco-api-direct-enforce.timer)."}
    wynik["nieswiezy"] = teraz_unix - wynik["checked_at"] > MAX_STATUS_AGE_S
    return wynik


def naruszenia(teraz_unix: float, plik: Path | None = None) -> list[dict[str, Any]]:
    """Alarmy karty: włączone połączenie bezpośrednie (krytyczny), rozbieżność zapory od stanu żądanego, brak odświeżania stanu."""
    dane = widok(teraz_unix, plik)
    if not dane["dostepne"]:
        return [{"klucz": "brama-przelacznik-brak-stanu", "poziom": "ostrzezenie", "od": None, "tekst": dane["powod"],
                 "rada": "Sprawdź systemctl status danaco-api-direct-enforce.timer."}]
    wynik: list[dict[str, Any]] = []
    if dane["direct_requested"]:
        wynik.append({"klucz": "brama-bezposrednie", "poziom": "krytyczny", "od": dane["checked_at"],
                      "tekst": "Połączenie bezpośrednie z silnikiem jest włączone: procesy mogą omijać bramę API.",
                      "rada": "Wyłącz je w zakładce Danaco Config › Wersje Code CLI (przycisk „Wyłącz połączenie bezpośrednie”)."})
    if not dane["consistent"]:
        wynik.append({"klucz": "brama-przelacznik-rozbiezny", "poziom": "ostrzezenie", "od": dane["checked_at"],
                      "tekst": "Zapora albo ustawienia sesji nie zgadzają się ze stanem przełącznika połączenia bezpośredniego.",
                      "rada": "Timer danaco-api-direct-enforce naprawia to co minutę; jeśli rozbieżność trwa, sprawdź dziennik danaco-api-direct-switch."})
    if dane["nieswiezy"]:
        wynik.append({"klucz": "brama-przelacznik-nieswiezy", "poziom": "ostrzezenie", "od": dane["checked_at"],
                      "tekst": "Stan przełącznika połączenia bezpośredniego nie był odświeżany od ponad trzech minut.",
                      "rada": "Sprawdź systemctl status danaco-api-direct-enforce.timer."})
    return wynik


def waliduj_cel(_: str, cel: Any) -> dict[str, Any]:
    if cel not in ({}, None):
        raise BladAkcji("zle-zadanie", "Ta czynność nie przyjmuje celu.")
    return {}


def wymaga_hasla(ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> bool:
    del ustawienia, akcja, cel
    return True


def stan(k: Kontekst) -> dict[str, Any]:
    """Stan przełącznika na tym serwerze według programu roota: `direct_requested`, `firewall_active`, `consistent`; błąd odczytu to wyjątek."""
    kod, tekst = poza_sandbox.uruchom(k, [*HELPER, "status"], LIMIT_S)
    try:
        wynik = json.loads(tekst.strip().splitlines()[-1])
        return {"direct_requested": bool(wynik["direct_requested"]), "firewall_active": bool(wynik["firewall_active"]), "consistent": bool(wynik["consistent"])}
    except (ValueError, KeyError, IndexError, TypeError):
        raise BladAkcji("blad-wykonania", f"Nie udało się odczytać stanu przełącznika. System odpowiedział: {poza_sandbox.ostatni_wiersz(tekst)}") from None


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    del cel
    biezacy = stan(k)
    serwer = ustawienia.serwer
    if akcja == ON and biezacy["direct_requested"]:
        raise BladAkcji("cel-niedozwolony", f"Połączenie bezpośrednie jest już włączone na serwerze {serwer}.")
    if akcja == OFF and not biezacy["direct_requested"]:
        raise BladAkcji("cel-niedozwolony", f"Połączenie bezpośrednie jest już wyłączone na serwerze {serwer}: wszystko idzie przez bramę API.")
    fakty = [("Serwer", serwer), ("Stan teraz", "bezpośrednie włączone" if biezacy["direct_requested"] else "tylko przez bramę API"),
             ("Zapora bramy", "aktywna" if biezacy["firewall_active"] else "zdjęta")]
    if akcja == ON:
        return OpisAkcji(
            f"Włączyć połączenie bezpośrednie z silnikiem na serwerze {serwer}?",
            ["Zapora przestanie odrzucać połączenia z API dostawcy: każdy proces na serwerze będzie mógł łączyć się z modelem z pominięciem bramy.",
             "Nowe sesje przestaną być kierowane przez bramę API (ustawienia sesji zostaną przestawione).",
             "Rotacja kont i pomiar limitów w bramie nie obejmą sesji, które pójdą bezpośrednio.",
             "Stan pilnuje timer co minutę: zmiana zapory albo ustawień poza tym przyciskiem zostanie cofnięta."],
            "wysokie", "omija bramę API i zaporę, czyli jedyną drogę do modelu pod kontrolą Danaco Official.", "tak",
            "Przycisk „Wyłącz połączenie bezpośrednie” przywraca zaporę i wymóg bramy.", fakty, krytyczne="Czy na pewno chcesz wyłączyć ochronę bramy API na tym serwerze?",
            wymaga_hasla=True,
        )
    return OpisAkcji(
        f"Wyłączyć połączenie bezpośrednie i przywrócić tylko bramę API na serwerze {serwer}?",
        ["Zapora znów będzie odrzucać połączenia z API dostawcy każdemu kontu poza kontem bramy.",
         "Nowe sesje zostaną skierowane przez bramę API; trwające sesje bezpośrednie zakończą się błędem połączenia przy następnym żądaniu."],
        "srednie", "trwające sesje, które łączą się bezpośrednio, stracą połączenie z modelem.", "tak",
        "Przycisk „Włącz połączenie bezpośrednie” przywraca stan sprzed zmiany.", fakty, wymaga_hasla=True,
    )


def create_request(k: Kontekst, direction: str) -> str:
    """Podpisane żądanie zmiany stanu: identyfikator z `request-create`, wywołanego na koncie usługi panelu zaraz po weryfikacji hasła."""
    verified_at = password_verified.current()
    if verified_at is None:
        raise BladAkcji("haslo-wymagane", "Zmiana połączenia bezpośredniego wymaga ponownego podania hasła Danaco Official.")
    kod, tekst = k.uruchom([*HELPER, "request-create", direction, "--password-verified-at", str(verified_at)], LIMIT_S)
    lines = [w.strip() for w in tekst.splitlines() if w.strip()]
    if kod != 0 or not lines or not REQUEST_ID.match(lines[-1]):
        raise BladAkcji("blad-wykonania", f"Nie udało się podpisać żądania zmiany przełącznika. System odpowiedział: {poza_sandbox.ostatni_wiersz(tekst)}")
    return lines[-1]


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    del ustawienia, cel
    direction = "on" if akcja == ON else "off"
    request_id = create_request(k, direction)
    kod, tekst = poza_sandbox.uruchom(k, [*HELPER, direction, "--request", request_id], LIMIT_S)
    if kod != 0:
        raise BladAkcji("blad-wykonania", f"Nie udało się zmienić przełącznika. System odpowiedział: {poza_sandbox.ostatni_wiersz(tekst)}")
    po = stan(k)
    if po["direct_requested"] != (akcja == ON) or po["firewall_active"] == (akcja == ON) or not po["consistent"]:
        raise BladAkcji("blad-wykonania", "Program przyjął polecenie, ale zapora albo ustawienia sesji nie zgadzają się z żądanym stanem.")
    if akcja == ON:
        return {"komunikat": "Połączenie bezpośrednie z silnikiem jest włączone: zapora zdjęta, nowe sesje nie muszą przechodzić przez bramę API.", "szczegoly": po}
    return {"komunikat": "Połączenie bezpośrednie jest wyłączone: wszystko znów idzie wyłącznie przez bramę API, zapora aktywna.", "szczegoly": po}
