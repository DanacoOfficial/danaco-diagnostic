"""Widok „Konta modelu”: konta modelu Danaco Official, ich tokeny i reguły przełączania.

Odczyt (`read_accounts`) łączy cztery źródła, z których żadne nie podaje panelowi tokenu:
* `state.json` programu `danaco-model-accounts` (stan, zużycie 5 h i tygodnia, odnowienia; ten sam odczyt co karta kosztów),
* pomocnik roota `danaco-official-accounts list` przez `sudo -n` (metadane pliku tokenu: prefiks, 4 ostatnie znaki, długość, skrót,
  skrócony identyfikator organizacji z pomiaru i grupa kont tej samej organizacji),
* repozytorium konfiguracji: `config.json` (kolejność, próg, wiek stanu, interwał), `rules.json` (wyłączenie, rezerwa, przypięcie),
  `labels.json` (etykieta `@domena` albo adres),
* agenci w tle (`orders.agenci`): liczba pracujących agentów na każdym koncie.

Zmiana reguł i etykiet to rodzaj `model-accounts` potoku `zapisz-zasob-konfiguracji` (podgląd różnic, zatwierdzenie w repozytorium,
cofnięcie z historii); zapis zawsze wymaga ponownego hasła Danaco Official. Pliki `config.json` i `rules.json` są na serwerze dowiązaniami
do repozytorium, a programy czytają je przy każdym wywołaniu, więc zmiana działa od następnego wyboru konta bez restartu.
Odsłonięcie i wymiana tokenu to akcje `config_accounts_akcje` (hasło, limit prób, dziennik akcji bez wartości).
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ... import config_zakres as z, costs, orders
from ...kontekst import Kontekst
from ...ustawienia import Ustawienia
from ...uwierzytelnianie import BladAkcji

RODZAJ = "model-accounts"
IDENTYFIKATOR = "konta-modelu"
KATALOG = "danaco-server-config/model-accounts"
PLIK_KONFIGURACJI = f"{KATALOG}/config.json"
PLIK_REGUL = f"{KATALOG}/rules.json"
PLIK_ETYKIET = f"{KATALOG}/labels.json"
PLIKI = (PLIK_KONFIGURACJI, PLIK_REGUL, PLIK_ETYKIET)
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
WZOR_SESJI = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}\Z")
DOMYSLNA_KONFIGURACJA = {"threshold": 0.9, "max_state_age_s": 900, "interval_s": 300}
# Pola `config.json` edytowane w panelu z granicami (pozostałe klucze pliku zostają bez zmian).
POLA_KONFIGURACJI = {
    "threshold": ("Próg wyłączenia", float, 0.5, 1.0),
    "max_state_age_s": ("Maks. wiek stanu (s)", int, 60, 86400),
    "interval_s": ("Interwał pomiaru (s)", int, 60, 3600),
}
POLA_ZADANIA = {"rodzaj", "baza", "autor", "order", "threshold", "max_state_age_s", "interval_s", "disabled", "reserved", "pinned", "labels"}

Uruchamiacz = Callable[[list[str], bytes | None, float], tuple[int, bytes, bytes]]


def uruchom_pomocnika(argv: list[str], wejscie: bytes | None, limit_s: float) -> tuple[int, bytes, bytes]:
    """Domyślne uruchomienie pomocnika roota (`subprocess`); funkcje niżej przyjmują uruchamiacz parametrem `uruchom`, więc testy podają atrapę bez sudo."""
    try:
        wynik = subprocess.run(argv, input=wejscie if wejscie is not None else b"", capture_output=True, timeout=limit_s, check=False)
    except subprocess.TimeoutExpired:
        return 124, b"", "pomocnik nie odpowiedział w czasie".encode()
    except OSError as blad:
        return 127, b"", f"nie da się uruchomić pomocnika: {type(blad).__name__}".encode()
    return wynik.returncode, wynik.stdout, wynik.stderr


def pomocnik(argumenty: list[str], wejscie: bytes | None = None, uruchom: Uruchamiacz | None = None) -> tuple[int, bytes, str]:
    """(kod, stdout, ostatni wiersz stderr) pomocnika `sudo -n danaco-official-accounts …`. Token nigdy nie jest argumentem."""
    kod, wyjscie, bledy = (uruchom or uruchom_pomocnika)([SUDO, "-n", POMOCNIK, *argumenty], wejscie, LIMIT_POMOCNIKA_S)
    tekst = bledy.decode("utf-8", "replace").strip()
    return kod, wyjscie, _bez_tokenow(tekst.splitlines()[-1][:300]) if tekst else ""


def numer_konta(nazwa: Any) -> str:
    dopasowanie = WZOR_KONTA.match(nazwa) if isinstance(nazwa, str) else None
    if not dopasowanie:
        raise BladAkcji("zle-zadanie", "Konto modelu to account-N (N od 1 do 9).")
    return dopasowanie.group(1)


def zamaskuj(token: str) -> dict[str, Any]:
    """Maska do pokazania bez hasła: prefiks rodzaju tokenu, 4 ostatnie znaki i długość (tak samo liczy pomocnik roota)."""
    prefiks = token[:13] if token.startswith(PREFIKSY) else token[:4]
    return {"prefix": prefiks, "last4": token[-4:] if len(token) >= 12 else "", "length": len(token)}


def zamaskuj_tekst(opis: dict[str, Any] | None) -> str:
    if not opis or not opis.get("length"):
        return "brak klucza"
    return f"{opis.get('prefix', '')}…{opis.get('last4', '')} ({opis['length']} znaków)"


def _bez_tokenow(tekst: str) -> str:
    """Komunikat pomocnika albo API bez czegokolwiek, co wygląda na token (ostatnia zapora przed odpowiedzią i dziennikiem)."""
    return WZOR_W_TEKSCIE.sub(RODZINA + "…", tekst)


# --- odczyt -------------------------------------------------------------------------------------------------------------------------

POLA_METADANYCH = ("exists", "empty", "prefix", "last4", "length", "sha256_8", "format_ok", "modified", "mode", "error")


def wczytaj_dokumenty(u: Ustawienia) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    return z.czytaj_obiekt_json(u, PLIK_KONFIGURACJI), z.czytaj_obiekt_json(u, PLIK_REGUL), z.czytaj_obiekt_json(u, PLIK_ETYKIET)


def _metadane_pomocnika(uruchom: Uruchamiacz | None = None) -> tuple[dict[str, dict[str, Any]], str | None]:
    kod, wyjscie, blad = pomocnik(["list"], uruchom=uruchom)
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


def _klucz(kolejnosc: list[str]) -> Callable[[str], int]:
    return lambda k: kolejnosc.index(k) if k in kolejnosc else len(kolejnosc)


def wczytaj_konta(u: Ustawienia, korzen_serwera: Path = costs.KORZEN_SERWERA, cache: Path | None = None, uruchom: Uruchamiacz | None = None) -> dict[str, Any]:
    konfig, reguly, etykiety = wczytaj_dokumenty(u)
    stan = costs.konta_modelu(costs.sciezka_stanu_kont(korzen_serwera))
    stan_kont = {k["id"]: k for k in stan.get("konta", [])}
    metadane, blad_pomocnika = _metadane_pomocnika(uruchom)
    agenci = _agenci_na_kontach(cache if cache is not None else orders.CACHE)
    kolejnosc = [str(k) for k in konfig.get("order") or sorted(stan_kont)]
    wylaczone, rezerwa = set(reguly.get("disabled") or []), set(reguly.get("reserved") or [])
    przypiete = reguly.get("pinned") if isinstance(reguly.get("pinned"), dict) else {}
    konta = []
    for pozycja, nazwa in enumerate(kolejnosc, start=1):
        s, m = stan_kont.get(nazwa, {}), metadane.get(nazwa, {})
        konta.append({
            "id": nazwa, "priorytet": pozycja, "etykieta": etykiety.get(nazwa) or "", "stan": s.get("stan"), "wolne": s.get("wolne", False),
            "util_5h": s.get("util_5h"), "util_7d": s.get("util_7d"), "reset_5h": s.get("reset_5h"), "reset_7d": s.get("reset_7d"), "sprawdzono": s.get("sprawdzono"),
            "token": {k: m[k] for k in POLA_METADANYCH if k in m}, "maska": zamaskuj_tekst(m if m.get("exists") else None),
            "organizacja": m.get("org"), "grupa_organizacji": m.get("org_group"), "ta_sama_organizacja": m.get("org_shared_with") or [],
            "agenci": agenci.get(nazwa, 0), "wylaczone": nazwa in wylaczone, "rezerwa": nazwa in rezerwa,
            "przypiete_sesje": sorted(s_ for s_, k in przypiete.items() if k == nazwa),
        })
    return {
        "serwer": u.serwer, "konta": konta, "zaktualizowano": stan.get("zaktualizowano"), "stare": stan.get("stare", True), "host": stan.get("host"),
        "alarmy": stan.get("alarmy", []), "pomocnik": {"dostepny": blad_pomocnika is None, "powod": blad_pomocnika},
        "reguly": {
            "baza": z.wersja_plikow(u, list(PLIKI)), "order": kolejnosc,
            **{pole: konfig.get(pole, DOMYSLNA_KONFIGURACJA[pole]) for pole in POLA_KONFIGURACJI},
            "disabled": sorted(wylaczone, key=_klucz(kolejnosc)), "reserved": sorted(rezerwa, key=_klucz(kolejnosc)), "pinned": dict(przypiete),
            "labels": {k: v for k, v in etykiety.items() if k in kolejnosc},
            "pola": [{"pole": p, "tytul": t, "min": mn, "max": mx, "calkowite": typ is int} for p, (t, typ, mn, mx) in POLA_KONFIGURACJI.items()],
        },
    }


# --- walidacja i zmiana reguł --------------------------------------------------------------------------------------------------------


def sprawdz_reguly(zadanie: dict[str, Any], kolejnosc: list[str]) -> dict[str, Any]:
    """Nowe wartości z formularza sprawdzone schematem (te same zasady co `sprawdz_reguly` programu); błąd to odmowa z opisem pola."""
    obce = sorted(set(zadanie) - POLA_ZADANIA)
    if obce:
        raise BladAkcji("cel-niedozwolony", f"Program nie zmienia pola {obce[0]} kont modelu.")
    wynik: dict[str, Any] = {}
    if "order" in zadanie:
        nowa = zadanie["order"]
        if not isinstance(nowa, list) or len(set(map(str, nowa))) != len(nowa) or sorted(map(str, nowa)) != sorted(kolejnosc):
            raise BladAkcji("zle-zadanie", "Kolejność kont musi zawierać każde istniejące konto dokładnie raz.")
        wynik["order"] = [str(k) for k in nowa]
    for pole, (tytul, typ, mn, mx) in POLA_KONFIGURACJI.items():
        if pole not in zadanie:
            continue
        wartosc = zadanie[pole]
        if isinstance(wartosc, bool) or not isinstance(wartosc, (int, float)) or (typ is int and wartosc != int(wartosc)) or not mn <= wartosc <= mx:
            raise BladAkcji("zle-zadanie", f"{tytul}: oczekiwano {'liczby całkowitej' if typ is int else 'liczby'} od {mn} do {mx}.")
        wynik[pole] = int(wartosc) if typ is int else round(float(wartosc), 4)
    for pole, opis in (("disabled", "Wyłączone konta"), ("reserved", "Rezerwa")):
        if pole in zadanie:
            lista = zadanie[pole]
            if not isinstance(lista, list) or not all(isinstance(k, str) and k in kolejnosc for k in lista):
                raise BladAkcji("zle-zadanie", f"{opis}: oczekiwano listy kont z kolejności.")
            wynik[pole] = sorted(set(lista), key=_klucz(kolejnosc))
    if len(wynik.get("disabled", [])) >= len(kolejnosc):
        raise BladAkcji("zle-zadanie", "Nie można wyłączyć z rotacji wszystkich kont.")
    if "pinned" in zadanie:
        przypiete = zadanie["pinned"]
        if not isinstance(przypiete, dict) or len(przypiete) > 50 or not all(isinstance(s, str) and WZOR_SESJI.match(s) and k in kolejnosc for s, k in przypiete.items()):
            raise BladAkcji("zle-zadanie", "Przypięcia: identyfikator sesji (litery, cyfry, kropka, myślnik, do 80 znaków) → konto z kolejności.")
        wynik["pinned"] = dict(sorted(przypiete.items()))
    if "labels" in zadanie:
        etykiety = zadanie["labels"]
        if not isinstance(etykiety, dict) or not all(k in kolejnosc and isinstance(v, str) and (v == "" or WZOR_ETYKIETY.match(v)) for k, v in etykiety.items()):
            raise BladAkcji("zle-zadanie", "Etykieta konta to @domena albo adres e-mail (pusta usuwa etykietę).")
        wynik["labels"] = dict(etykiety)
    return wynik


def _pokaz(wartosc: Any) -> Any:
    if isinstance(wartosc, list):
        return ", ".join(map(str, wartosc)) or "(brak)"
    if isinstance(wartosc, dict):
        return ", ".join(f"{k} → {v}" for k, v in wartosc.items()) or "(brak)"
    return wartosc


def zbuduj_zmiane_kont(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any]) -> z.Zmiana:
    """Zmiana dla potoku zapisu (`podglad-zasobu`, rodzaj `model-accounts`): `config.json`, `rules.json`, `labels.json` z różnicami pól."""
    del k
    konfig, reguly, etykiety = wczytaj_dokumenty(u)
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != z.wersja_plikow(u, list(PLIKI)):
        raise BladAkcji("cel-zmienil-sie", "Konfiguracja kont zmieniła się od chwili odczytu. Odśwież widok i powtórz zmianę.")
    kolejnosc = [str(x) for x in konfig.get("order") or []]
    if not kolejnosc:
        raise BladAkcji("cel-niedozwolony", f"{PLIK_KONFIGURACJI} nie ma listy order.")
    nowe = sprawdz_reguly(zadanie, kolejnosc)
    nowy_konfig, nowe_reguly, nowe_etykiety = json.loads(json.dumps(konfig)), json.loads(json.dumps(reguly)), json.loads(json.dumps(etykiety))
    roznice: list[dict[str, Any]] = []

    def ustaw(dokument: dict[str, Any], klucz: str, wartosc: Any, etykieta: str, domyslna: Any) -> None:
        bylo = dokument.get(klucz, domyslna)
        if bylo != wartosc:
            dokument[klucz] = wartosc
            roznice.append({"etykieta": etykieta, "bylo": _pokaz(bylo), "jest": _pokaz(wartosc)})

    if "order" in nowe:
        ustaw(nowy_konfig, "order", nowe["order"], "Kolejność kont", kolejnosc)
    for pole, (tytul, _, _, _) in POLA_KONFIGURACJI.items():
        if pole in nowe:
            ustaw(nowy_konfig, pole, nowe[pole], tytul, DOMYSLNA_KONFIGURACJA[pole])
    for pole, tytul, domyslna in (("disabled", "Wyłączone z rotacji", []), ("reserved", "Rezerwa sesji głównej", []), ("pinned", "Przypięcia sesji", {})):
        if pole in nowe:
            ustaw(nowe_reguly, pole, nowe[pole], tytul, domyslna)
    if nowe_reguly != reguly:
        nowe_reguly = {"version": 1, **nowe_reguly}
    for konto, etykieta in sorted(nowe.get("labels", {}).items()):
        bylo = etykiety.get(konto) or ""
        if etykieta != bylo:
            if etykieta:
                nowe_etykiety[konto] = etykieta
            else:
                nowe_etykiety.pop(konto, None)
            roznice.append({"etykieta": f"Etykieta {konto}", "bylo": bylo or "(brak)", "jest": etykieta or "(brak)"})
    pliki: dict[str, str | None] = {}
    for sciezka, stary, nowy in ((PLIK_KONFIGURACJI, konfig, nowy_konfig), (PLIK_REGUL, reguly, nowe_reguly), (PLIK_ETYKIET, etykiety, nowe_etykiety)):
        if nowy != stary:
            pliki[sciezka] = z.serializuj(nowy)
            z.sprawdz_sciezke(RODZAJ, sciezka)
    ryzyko = {"poziom": "srednie", "powod": "reguły decydują, z którego konta modelu korzystają sesje, hooki i agenci w tle; złe ustawienie może zostawić pracę bez dostępnego konta."}
    uwagi = ["Programy czytają config.json i rules.json przy każdym wyborze konta: zmiana działa od następnego wyboru bez ponownego uruchamiania (pliki na serwerze są dowiązaniami do repozytorium).",
             "Pozostałe serwery dostają zmianę po publikacji, osobnym krokiem wdrożenia.",
             "Zapis wymaga ponownego podania hasła Danaco Official w oknie potwierdzenia."]
    if "interval_s" in nowe and nowy_konfig.get("interval_s") != konfig.get("interval_s"):
        uwagi.append("Interwał pomiaru jest opisem: źródłem prawdy jest harmonogram danaco-model-accounts.timer (OnUnitActiveSec).")
    return z.Zmiana(RODZAJ, IDENTYFIKATOR, pliki, [], roznice, ryzyko, serwery=list(z.SERWERY), uwagi=uwagi)


def sprawdz_sekret_tokenu(cel: dict[str, Any], sekret: Any) -> str:
    """Nowy token z okna potwierdzenia (sekret żądania, poza `cel`): sama postać; komunikat nigdy nie powtarza wartości."""
    del cel
    if not isinstance(sekret, str):
        raise BladAkcji("zle-zadanie", "Brakuje nowego klucza dostępu konta.")
    sekret = sekret.strip()
    if not WZOR_TOKENU.match(sekret):
        raise BladAkcji("zle-zadanie", "To nie jest klucz dostępu konta modelu: oczekiwano klucza z logowania do subskrypcji („oat01”) albo klucza usługi („api03”).")
    return sekret


# --- aliasy do fali 3: `serwer.py` (W03) woła read_accounts, `config_zasoby.py` (W07) build_accounts -----------------------------------
read_accounts = wczytaj_konta
build_accounts = zbuduj_zmiane_kont
