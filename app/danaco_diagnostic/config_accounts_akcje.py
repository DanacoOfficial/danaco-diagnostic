"""Akcje widoku „Konta modelu”: odsłonięcie tokenu, zapis nowego tokenu i pomiar kont na żądanie.

* `model-account-reveal` — pełny token konta dla strony (podgląd i kopiowanie). Zawsze po ponownym podaniu hasła Danaco Official
  (ten sam pomocnik z limitem prób co przy edytorze hooków); dziennik akcji zapisuje przygotowanie, hasło i wykonanie z nazwą konta,
  bez wartości. Token wraca wyłącznie w polu `token` odpowiedzi tej akcji (nie w `komunikat` ani `szczegoly`, które trafiają do dziennika).
* `model-account-token-set` — nowy token przychodzi jako sekret żądania (poza `cel`, więc nie trafia do dziennika), idzie na stdin
  pomocnika `danaco-model-accounts-admin set N --verify` (kontrola jednym zapytaniem API, zapis atomowy root:admin 0640). Też po haśle.
* `model-account-check` — pomiar wszystkich kont jednostką `danaco-model-accounts.service` (bez hasła, nic nie zmienia w tokenach).

Akcje działają na serwerze strony (pomocnik jest na obu serwerach); drugi serwer dostaje token ręcznym krokiem opisanym w wyniku.
"""

from __future__ import annotations

import json
from typing import Any

from . import config_accounts
from .kontekst import Kontekst
from .opis_akcji import OpisAkcji
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

REVEAL = "model-account-reveal"
SET = "model-account-token-set"
CHECK = "model-account-check"
AKCJE = (REVEAL, SET, CHECK)
WYMAGAJA_HASLA = (REVEAL, SET)


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == CHECK:
        if cel not in (None, {}):
            raise BladAkcji("zle-zadanie", "Pomiar kont nie przyjmuje celu.")
        return {}
    if not isinstance(cel, dict) or set(cel) != {"konto"}:
        raise BladAkcji("zle-zadanie", "Żądanie musi wskazać konto modelu (account-N).")
    config_accounts.numer_konta(cel["konto"])
    return {"konto": cel["konto"]}


def wymaga_hasla(ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> bool:
    del ustawienia, cel
    return akcja in WYMAGAJA_HASLA


def waliduj_sekret(cel: dict[str, Any], sekret: Any) -> str:
    return config_accounts.validate_token_secret(cel, sekret)


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    del k
    serwer = ustawienia.serwer
    if akcja == CHECK:
        return OpisAkcji(
            f"Zmierzyć teraz wszystkie konta modelu na serwerze {serwer}?",
            ["Program pomiaru wyśle po jednym minimalnym zapytaniu na każde konto i zapisze nowy stan (zużycie 5 h i tygodnia, odnowienia, organizacje)."],
            "niskie", "pomiar zużywa ułamek limitu każdego konta i niczego nie zmienia w tokenach ani regułach.", "tak", "Nie wymaga cofania.",
            [("Serwer", serwer), ("Jednostka", "danaco-model-accounts.service")])
    konto = cel["konto"]
    if akcja == REVEAL:
        return OpisAkcji(
            f"Pokazać pełny token konta {konto}?",
            ["Token pojawi się w oknie strony z przyciskiem kopiowania i zniknie po zamknięciu okna albo po minucie.",
             "Kto zna token, korzysta z limitów tego konta bez logowania; nie wklejaj go do rozmów ani plików.",
             "Odsłonięcie trafia do dziennika akcji panelu i dziennika systemowego (bez wartości tokenu)."],
            "wysokie", "pełny token daje dostęp do konta modelu.", "nie", "Gdy token wyciekł, wymień go: „Nowy token” w tym widoku.",
            [("Konto", konto), ("Serwer", serwer)], wymaga_hasla=True)
    return OpisAkcji(
        f"Zapisać nowy token konta {konto} na serwerze {serwer}?",
        ["Przed zapisem pomocnik sprawdzi token jednym zapytaniem do API: token odrzucony (401/403) nie zostanie zapisany.",
         "Poprzedni token zostanie zastąpiony; brama Code CLI i program pomiaru czytają plik przy każdym użyciu, więc nowy token działa od następnego zapytania bez restartu.",
         "Drugi serwer nie dostaje tokenu sam: po zapisie okno poda polecenie do wykonania tam ręcznie."],
        "wysokie", "błędny albo cudzy token odetnie to konto od pracy do czasu wymiany.", "czesciowo",
        "Poprzedniego tokenu panel nie przechowuje: przywraca się go, zapisując go ponownie tym samym przyciskiem.",
        [("Konto", konto), ("Serwer", serwer), ("Plik", f"/etc/danaco/secrets/api/model-accounts/{konto} (root:admin 0640)")], wymaga_hasla=True)


def _blad_pomocnika(kod: int, komunikat: str, co: str) -> BladAkcji:
    if kod == 1 and "sudo" in komunikat.lower():
        return BladAkcji("blad-wykonania", f"{co}: konto usługi panelu nie ma reguły sudo dla pomocnika kont modelu (wdrożenie danaco-config).")
    return BladAkcji("blad-wykonania", f"{co}: {komunikat or f'pomocnik zakończył się kodem {kod}'}.")


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    serwer = ustawienia.serwer
    if akcja == CHECK:
        kod, _, komunikat = config_accounts.helper(["check"])
        if kod != 0:
            raise _blad_pomocnika(kod, komunikat, "Pomiar kont się nie udał")
        return {"komunikat": f"Konta modelu na serwerze {serwer} zostały zmierzone.", "szczegoly": {"serwer": serwer}}
    konto = cel["konto"]
    numer = config_accounts.numer_konta(konto)
    if akcja == REVEAL:
        kod, wyjscie, komunikat = config_accounts.helper(["reveal", numer])
        token = wyjscie.decode("ascii", "replace").strip()
        if kod != 0 or not token:
            raise _blad_pomocnika(kod, komunikat, f"Nie udało się odczytać tokenu konta {konto}")
        opis = config_accounts.mask(token)
        return {"komunikat": f"Token konta {konto} odsłonięty ({config_accounts.mask_text(opis)}).", "szczegoly": {"konto": konto, "serwer": serwer},
                "token": token}
    sekret = k.sekret_zadania
    if sekret is None:
        raise BladAkcji("zle-zadanie", "Brakuje nowego tokenu konta.")
    kod, wyjscie, komunikat = config_accounts.helper(["set", numer, "--verify"], (sekret + "\n").encode("ascii"))
    if kod != 0:
        raise _blad_pomocnika(kod, komunikat.replace(sekret, "…"), f"Nowy token konta {konto} nie został zapisany")
    try:
        dane = json.loads(wyjscie)
    except ValueError:
        dane = {}
    kontrola = dane.get("verified") or {}
    lustro = (dane.get("mirror") or {}).get("message") or "Drugi serwer wymaga osobnego zapisu tokenu."
    opis = config_accounts.mask(sekret)
    return {
        "komunikat": f"Nowy token konta {konto} zapisany na serwerze {serwer} ({config_accounts.mask_text(opis)}; kontrola API: HTTP {kontrola.get('http', '—')}). {lustro}",
        "szczegoly": {"konto": konto, "serwer": serwer, "organizacja": kontrola.get("org"), "lustro": lustro},
    }
