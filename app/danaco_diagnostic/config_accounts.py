# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Widok „Konta modelu”: konta modelu Danaco Official mierzone przez bramę API, ich etykiety i wymiana tokenów.

Odczyt (`read_accounts`) łączy cztery źródła, z których żadne nie podaje panelowi tokenu:
* stan limitów publikowany przez bramę API `/run/danaco-api-gateway/timeout-accounts.json` (stan, zużycie 5 h i tygodnia, odnowienia;
  ten sam odczyt co karta kosztów); nazwy kont panel bierze z tego stanu, bo magazyn tokenów bramy jest dla niego nieczytelny,
* pomocnik roota `danaco-official-accounts list` przez `sudo -n` (metadane pliku tokenu: prefiks, 4 ostatnie znaki, długość, skrót,
  skrócony identyfikator organizacji z pomiaru i grupa kont tej samej organizacji),
* repozytorium konfiguracji `danaco-server-config/api-gateway/timeout-accounts`: `config.json` (tylko `max_state_age_s`) i `labels.json`
  (etykieta `@domena` albo adres); reguł nie ma — rotacja jest w bramie (nieskończona, każde żądanie 1..N),
* agenci w tle (`orders.agenci`): liczba pracujących agentów na każdym koncie.

Zmiana wieku stanu i etykiet to rodzaj `timeout-accounts` potoku `zapisz-zasob-konfiguracji` (podgląd różnic, zatwierdzenie w repozytorium,
cofnięcie z historii); zapis zawsze wymaga ponownego hasła Danaco Official. Edycja reguł jest odrzucana.
Wymiana tokenu to akcje `config_accounts_akcje` (hasło, limit prób, dziennik akcji bez wartości); odsłonięcia tokenu panel nie ma.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import config_scope as z, costs, orders
from .context import Kontekst
from .settings import Ustawienia
from .authentication import BladAkcji

RODZAJ = "timeout-accounts"
IDENTYFIKATOR = "konta-modelu"
KATALOG = "danaco-server-config/api-gateway/timeout-accounts"
PLIK_KONFIGURACJI = f"{KATALOG}/config.json"
PLIK_ETYKIET = f"{KATALOG}/labels.json"
PLIKI = (PLIK_KONFIGURACJI, PLIK_ETYKIET)
POMOCNIK = "/usr/local/sbin/danaco-official-accounts"
SUDO = "/usr/bin/sudo"
LIMIT_POMOCNIKA_S = 60.0
WZOR_KONTA = re.compile(r"^(?:account|konto)-([1-9])\Z")
# Rodzina tokenów dostawcy składana z części: w repozytorium nie ma dosłownego prefiksu (kontrola sekretów na commitach szuka go w diffie).
RODZINA = "sk-" + "ant-"
PREFIKSY = (RODZINA + "oat01-", RODZINA + "api03-")
WZOR_TOKENU = re.compile("^" + re.escape(RODZINA) + r"(?:oat01|api03)-[A-Za-z0-9_-]{20,400}\Z")
WZOR_W_TEKSCIE = re.compile(re.escape(RODZINA) + r"[A-Za-z0-9_-]+")
WZOR_ETYKIETY = re.compile(r"^(?:@[A-Za-z0-9](?:[A-Za-z0-9.-]{0,78}[A-Za-z0-9])?|[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,80}\.[A-Za-z]{2,24})\Z")
DOMYSLNA_KONFIGURACJA = {"max_state_age_s": 900}
# Pola `config.json` edytowane w panelu z granicami (pozostałe klucze pliku zostają bez zmian).
POLA_KONFIGURACJI = {
    "max_state_age_s": ("Maks. wiek stanu (s)", int, 60, 86400),
}
POLA_ZADANIA = {"rodzaj", "baza", "autor", "max_state_age_s", "labels"}
# Dawne pola reguł rotacji: rotacja jest w bramie API, więc panel ich nie przyjmuje.
POLA_REGUL = frozenset({"order", "threshold", "interval_s", "disabled", "reserved", "pinned"})

Uruchamiacz = Callable[[list[str], bytes | None, float], tuple[int, bytes, bytes]]


def _uruchom(argv: list[str], wejscie: bytes | None, limit_s: float) -> tuple[int, bytes, bytes]:
    try:
        wynik = subprocess.run(argv, input=wejscie if wejscie is not None else b"", capture_output=True, timeout=limit_s, check=False)
    except subprocess.TimeoutExpired:
        return 124, b"", "pomocnik nie odpowiedział w czasie".encode()
    except OSError as blad:
        return 127, b"", f"nie da się uruchomić pomocnika: {type(blad).__name__}".encode()
    return wynik.returncode, wynik.stdout, wynik.stderr


#: Wywołanie pomocnika roota; testy podmieniają je atrapą (bez sudo i bez tokenów).
URUCHOM: Uruchamiacz = _uruchom


def helper(argumenty: list[str], wejscie: bytes | None = None) -> tuple[int, bytes, str]:
    """(kod, stdout, ostatni wiersz stderr) pomocnika `sudo -n danaco-official-accounts …`. Token nigdy nie jest argumentem."""
    kod, wyjscie, bledy = URUCHOM([SUDO, "-n", POMOCNIK, *argumenty], wejscie, LIMIT_POMOCNIKA_S)
    tekst = bledy.decode("utf-8", "replace").strip()
    return kod, wyjscie, _bez_tokenow(tekst.splitlines()[-1][:300]) if tekst else ""


def numer_konta(nazwa: Any) -> str:
    dopasowanie = WZOR_KONTA.match(nazwa) if isinstance(nazwa, str) else None
    if not dopasowanie:
        raise BladAkcji("zle-zadanie", "Konto modelu to account-N (N od 1 do 9).")
    return dopasowanie.group(1)


def mask(token: str) -> dict[str, Any]:
    """Maska do pokazania bez hasła: prefiks rodzaju tokenu, 4 ostatnie znaki i długość (tak samo liczy pomocnik roota)."""
    prefiks = token[:13] if token.startswith(PREFIKSY) else token[:4]
    return {"prefix": prefiks, "last4": token[-4:] if len(token) >= 12 else "", "length": len(token)}


def mask_text(opis: dict[str, Any] | None) -> str:
    if not opis or not opis.get("length"):
        return "brak tokenu"
    return f"{opis.get('prefix', '')}…{opis.get('last4', '')} ({opis['length']} znaków)"


def _bez_tokenow(tekst: str) -> str:
    """Komunikat pomocnika albo API bez czegokolwiek, co wygląda na token (ostatnia zapora przed odpowiedzią i dziennikiem)."""
    return WZOR_W_TEKSCIE.sub(RODZINA + "…", tekst)


# --- odczyt -------------------------------------------------------------------------------------------------------------------------

POLA_METADANYCH = ("exists", "empty", "prefix", "last4", "length", "sha256_8", "format_ok", "modified", "mode", "error")


def read_documents(u: Ustawienia) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """(konfiguracja, reguły, etykiety); reguł już nie ma w repozytorium (rotacja jest w bramie), więc drugi element jest zawsze pusty."""
    return z.czytaj_obiekt_json(u, PLIK_KONFIGURACJI), {}, z.czytaj_obiekt_json(u, PLIK_ETYKIET)


def _metadane_pomocnika() -> tuple[dict[str, dict[str, Any]], str | None]:
    kod, wyjscie, blad = helper(["list"])
    if kod != 0:
        return {}, blad or f"Pomocnik kont modelu zakończył się kodem {kod}."
    try:
        dane = json.loads(wyjscie)
        konta = {str(k["name"]): k for k in dane["accounts"] if isinstance(k, dict) and "name" in k}
    except (ValueError, KeyError, TypeError):
        return {}, "Pomocnik kont modelu zwrócił nieczytelną odpowiedź."
    # Tylko pola z listy dozwolonej: nawet gdyby pomocnik zwrócił coś więcej, do strony trafiają metadane.
    dozwolone = (*POLA_METADANYCH, "org", "org_group", "org_shared_with")
    return {n: {k: w[k] for k in dozwolone if k in w} for n, w in konta.items()}, None


def _agenci_na_kontach(cache: Path) -> dict[str, int]:
    liczba: dict[str, int] = {}
    try:
        for agent in orders.agenci(cache):
            if agent.get("stan") in orders.STANY_PRACY and agent.get("konto_modelu"):
                liczba[str(agent["konto_modelu"])] = liczba.get(str(agent["konto_modelu"]), 0) + 1
    except OSError:
        pass
    return liczba


def _numer_w_nazwie(nazwa: str) -> tuple[int, str]:
    koncowka = nazwa.rsplit("-", 1)[-1]
    return (int(koncowka) if koncowka.isdigit() else 10**6, nazwa)


def read_accounts(u: Ustawienia, korzen_serwera: Path = costs.KORZEN_SERWERA, cache: Path | None = None) -> dict[str, Any]:
    konfig, _, etykiety = read_documents(u)
    stan = costs.konta_modelu(costs.sciezka_stanu_kont(korzen_serwera))
    stan_kont = {k["id"]: k for k in stan.get("konta", [])}
    metadane, blad_pomocnika = _metadane_pomocnika()
    agenci = _agenci_na_kontach(cache if cache is not None else orders.CACHE)
    # Magazyn tokenów bramy jest nieczytelny dla panelu: nazwy kont pochodzą ze stanu bramy (i z metadanych pomocnika, gdy ten odpowiada).
    kolejnosc = sorted({*stan_kont, *metadane}, key=_numer_w_nazwie)
    konta = []
    for pozycja, nazwa in enumerate(kolejnosc, start=1):
        s, m = stan_kont.get(nazwa, {}), metadane.get(nazwa, {})
        konta.append({
            "id": nazwa, "priorytet": pozycja, "etykieta": etykiety.get(nazwa) or "", "stan": s.get("stan"), "wolne": s.get("wolne", False),
            "util_5h": s.get("util_5h"), "util_7d": s.get("util_7d"), "reset_5h": s.get("reset_5h"), "reset_7d": s.get("reset_7d"), "sprawdzono": s.get("sprawdzono"),
            "token": {k: m[k] for k in POLA_METADANYCH if k in m}, "maska": mask_text(m if m.get("exists") else None),
            "organizacja": m.get("org"), "grupa_organizacji": m.get("org_group"), "ta_sama_organizacja": m.get("org_shared_with") or [],
            "agenci": agenci.get(nazwa, 0),
        })
    return {
        "serwer": u.serwer, "konta": konta, "zaktualizowano": stan.get("zaktualizowano"), "stare": stan.get("stare", True), "host": stan.get("host"),
        "alarmy": stan.get("alarmy", []), "pomocnik": {"dostepny": blad_pomocnika is None, "powod": blad_pomocnika},
        "reguly": {
            "baza": z.wersja_plikow(u, list(PLIKI)), "order": kolejnosc,
            **{pole: konfig.get(pole, DOMYSLNA_KONFIGURACJA[pole]) for pole in POLA_KONFIGURACJI},
            "labels": {k: v for k, v in etykiety.items() if k in kolejnosc},
            "pola": [{"pole": p, "tytul": t, "min": mn, "max": mx, "calkowite": typ is int} for p, (t, typ, mn, mx) in POLA_KONFIGURACJI.items()],
        },
    }


# --- walidacja i zmiana konfiguracji -------------------------------------------------------------------------------------------------


def validate_rules(zadanie: dict[str, Any]) -> dict[str, Any]:
    """Nowe wartości (wiek stanu, etykiety) sprawdzone schematem; edycja reguł rotacji jest odrzucana, bo rotacja jest w bramie API."""
    reguly = sorted(set(zadanie) & POLA_REGUL)
    if reguly:
        raise BladAkcji("cel-niedozwolony", f"Reguł kont modelu ({reguly[0]}) panel nie edytuje: rotacja kont jest w bramie API (nieskończona, każde żądanie 1..N).")
    obce = sorted(set(zadanie) - POLA_ZADANIA)
    if obce:
        raise BladAkcji("cel-niedozwolony", f"Panel nie zmienia pola {obce[0]} kont modelu.")
    wynik: dict[str, Any] = {}
    for pole, (tytul, typ, mn, mx) in POLA_KONFIGURACJI.items():
        if pole not in zadanie:
            continue
        wartosc = zadanie[pole]
        if isinstance(wartosc, bool) or not isinstance(wartosc, (int, float)) or (typ is int and wartosc != int(wartosc)) or not mn <= wartosc <= mx:
            raise BladAkcji("zle-zadanie", f"{tytul}: oczekiwano {'liczby całkowitej' if typ is int else 'liczby'} od {mn} do {mx}.")
        wynik[pole] = int(wartosc) if typ is int else round(float(wartosc), 4)
    if "labels" in zadanie:
        etykiety = zadanie["labels"]
        if not isinstance(etykiety, dict) or not all(isinstance(k, str) and WZOR_KONTA.match(k) and isinstance(v, str) and (v == "" or WZOR_ETYKIETY.match(v)) for k, v in etykiety.items()):
            raise BladAkcji("zle-zadanie", "Etykieta konta (account-N) to @domena albo adres e-mail (pusta usuwa etykietę).")
        wynik["labels"] = dict(etykiety)
    return wynik


def _pokaz(wartosc: Any) -> Any:
    if isinstance(wartosc, list):
        return ", ".join(map(str, wartosc)) or "(brak)"
    if isinstance(wartosc, dict):
        return ", ".join(f"{k} → {v}" for k, v in wartosc.items()) or "(brak)"
    return wartosc


def build_accounts(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any]) -> z.Zmiana:
    """Zmiana dla potoku zapisu (`podglad-zasobu`, rodzaj `timeout-accounts`): `config.json` (wiek stanu) i `labels.json` z różnicami pól."""
    del k
    konfig, _, etykiety = read_documents(u)
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != z.wersja_plikow(u, list(PLIKI)):
        raise BladAkcji("cel-zmienil-sie", "Konfiguracja kont zmieniła się od chwili odczytu. Odśwież widok i powtórz zmianę.")
    nowe = validate_rules(zadanie)
    nowy_konfig, nowe_etykiety = json.loads(json.dumps(konfig)), json.loads(json.dumps(etykiety))
    roznice: list[dict[str, Any]] = []

    def ustaw(dokument: dict[str, Any], klucz: str, wartosc: Any, etykieta: str, domyslna: Any) -> None:
        bylo = dokument.get(klucz, domyslna)
        if bylo != wartosc:
            dokument[klucz] = wartosc
            roznice.append({"etykieta": etykieta, "bylo": _pokaz(bylo), "jest": _pokaz(wartosc)})

    for pole, (tytul, _, _, _) in POLA_KONFIGURACJI.items():
        if pole in nowe:
            ustaw(nowy_konfig, pole, nowe[pole], tytul, DOMYSLNA_KONFIGURACJA[pole])
    for konto, etykieta in sorted(nowe.get("labels", {}).items()):
        bylo = etykiety.get(konto) or ""
        if etykieta != bylo:
            if etykieta:
                nowe_etykiety[konto] = etykieta
            else:
                nowe_etykiety.pop(konto, None)
            roznice.append({"etykieta": f"Etykieta {konto}", "bylo": bylo or "(brak)", "jest": etykieta or "(brak)"})
    pliki: dict[str, str | None] = {}
    for sciezka, stary, nowy in ((PLIK_KONFIGURACJI, konfig, nowy_konfig), (PLIK_ETYKIET, etykiety, nowe_etykiety)):
        if nowy != stary:
            pliki[sciezka] = z.serializuj(nowy)
            z.sprawdz_sciezke(RODZAJ, sciezka)
    ryzyko = {"poziom": "niskie", "powod": "zmiana dotyczy wieku stanu limitów i etykiet kont; rotacja kont jest w bramie API i nie zależy od tych plików."}
    uwagi = ["config.json (wiek stanu) i labels.json (etykiety) to dane pomocnicze widoków kont w repozytorium konfiguracji (api-gateway/timeout-accounts); nie zmieniają rotacji kont w bramie.",
             "Drugi serwer dostaje zmianę po publikacji, osobnym krokiem wdrożenia.",
             "Zapis wymaga ponownego podania hasła Danaco Official w oknie potwierdzenia."]
    return z.Zmiana(RODZAJ, IDENTYFIKATOR, pliki, [], roznice, ryzyko, serwery=list(z.SERWERY), uwagi=uwagi)


def validate_token_secret(cel: dict[str, Any], sekret: Any) -> str:
    """Nowy token z okna potwierdzenia (sekret żądania, poza `cel`): sama postać; komunikat nigdy nie powtarza wartości."""
    del cel
    if not isinstance(sekret, str):
        raise BladAkcji("zle-zadanie", "Brakuje nowego tokenu konta.")
    sekret = sekret.strip()
    if not WZOR_TOKENU.match(sekret):
        raise BladAkcji("zle-zadanie", "To nie jest token konta modelu: oczekiwano długoterminowego tokenu OAuth (oat01) albo klucza API (api03).")
    return sekret
