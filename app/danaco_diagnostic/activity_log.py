# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Historia czynności: jeden dziennik wszystkich czynności wykonanych przez Diagnostic i przez ludzi w Diagnostic.

Dane nie są kopiowane: moduł czyta istniejące źródła i składa z nich jeden format wpisu. Źródła (`ZRODLA_DANYCH`):

- dziennik akcji usługi (`logs/akcje-RRRR-MM.jsonl`, `dziennik.akcja`) — naprawy, pliki z edytora i eksploratora, kosz (usunięcia i przywrócenia),
  zmiany Danaco Config, akcje drukarki, wydania, poczta, terminal, asystent, serwery, polecenia podpisane między serwerami (także odmowy),
  logowania do Diagnostic i zmiany profilu;
- `printer/config-history.jsonl` — identyfikator zmiany konfiguracji drukarki, z którego strona cofa zmianę (dopisywany do wpisu `printer.config.apply`);
- `printer/print-audit.jsonl` — numer zlecenia, wariant i stan wydruku (dopisywane do szczegółów wpisu `printer.print`);
- historia zmian z gita `danaco-config` (`config_historia`) — skrót zatwierdzenia, które można cofnąć (dopisywany do wpisu zapisu konfiguracji).

Własnego zapisu nie ma: każda czynność już trafia do dziennika akcji w miejscu wykonania, więc w żadnym miejscu nie przybyło wywołanie.

Format wpisu: `time` (UTC, `RRRR-MM-DDTGG:MM:SSZ`), `server` (serwer, którego dotyczy czynność; wpis usługi bez serwera dotyczy serwera, na którym go zapisano),
`actor` (`owner`, `agent` = narzędzie lokalne, `assistant`, `server:<nazwa>`, `anonymous`, `system`), `source` (rodzaj czynności, `ZRODLA`), `action` (identyfikator
akcji), `target` (czytelny cel), `result` (`ok`, `partial`, `failed`, `denied`), `details` (komunikat, adres, zdarzenie, cel) i `undo_ref` (`{type, server, ref}`
albo `None`; strona zamienia go na odnośnik do istniejącego mechanizmu cofania). Dodatkowo `id` (stały skrót wiersza, z serwerem odczytu).

Odczyt obu serwerów: ten serwer czyta swój dziennik, drugi przez SSH (odczyt `activity-log` polecenia `zarzadzanie-odczyt`); każdy serwer filtruje,
sortuje i zwraca tyle wpisów, ile potrzeba do żądanej strony, a ten składa z nich stronę. Serwer, który nie odpowiedział, trafia do `serwery_bez_danych`.
"""

import hashlib
import ipaddress
import json
import re
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .context import STREFA_WYSWIETLANIA, Kontekst, liczba_z_nazwa
from .settings import Ustawienia
from .authentication import BladAkcji

NAZWA_ODCZYTU = "activity-log"
ZRODLA = ("repair", "file", "trash", "config", "printer", "release", "signed-command", "login", "mail", "server", "terminal", "assistant", "agent", "other")
WYNIKI = ("ok", "partial", "failed", "denied")
SORTOWANIA = ("time", "server", "actor", "source", "action", "result")
KIERUNKI = ("asc", "desc")
DOMYSLNA_NA_STRONIE = 50
MAKS_NA_STRONIE = 200
MAKS_EKSPORTU = 5000
MAKS_STRONY = 1000
MAKS_WPISOW_DZIENNIKA = 100_000
MAKS_DLUGOSC_CELU = 120
MAKS_ROZMIAR_CELU_B = 4000
MAKS_IDENTYFIKATOROW_SZUKANIA = 60
OKNO_DOPASOWANIA_S = 300
PLIKI_DZIENNIKA = "akcje-*.jsonl"
WZOR_PLIKU_DZIENNIKA = re.compile(r"akcje-(\d{4})-(\d{2})\.jsonl")
WZOR_SERWERA = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
WZOR_OSOBY = re.compile(r"[A-Za-z0-9][A-Za-z0-9:._-]{0,63}")
WZOR_AKCJI = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
WZOR_DATY = re.compile(r"\d{4}-\d{2}-\d{2}")
WZOR_TAJNEGO_POLA = re.compile(r"haslo|password|sekret|secret|token|klucz|key", re.IGNORECASE)
FORMAT_CZASU = "%Y-%m-%dT%H:%M:%SZ"
ADRESY_LOKALNE = frozenset({"127.0.0.1", "::1", "localhost"})

# Źródła danych, z których składa się historia: identyfikator, opis i sposób odczytu (patrz opis modułu).
ZRODLA_DANYCH = (
    ("akcje", "Dziennik akcji usługi (logs/akcje-RRRR-MM.jsonl)"),
    ("drukarka-konfiguracja", "Historia zmian konfiguracji drukarki (printer/config-history.jsonl), tylko dopisanie odnośnika cofnięcia"),
    ("drukarka-wydruki", "Audyt wydruków (printer/print-audit.jsonl), tylko dopisanie szczegółów wydruku"),
    ("danaco-config", "Historia zmian repozytorium danaco-config (git), tylko dopisanie zatwierdzenia do cofnięcia"),
)

# Zdarzenia dziennika akcji, które nie są czynnością: przygotowanie (podgląd przed potwierdzeniem) i znacznik początku długiej operacji.
ZDARZENIA_POMIJANE = frozenset({"przygotuj", "start"})
ZDARZENIA_LOGOWANIA = {
    "logowanie": "logowanie", "wylogowanie": "wylogowanie", "kod-email": "kod-email", "urzadzenie": "urzadzenie-logowania", "zmiana-hasla": "zmiana-hasla",
    "zmiana-email": "zmiana-email", "reset-hasla": "reset-hasla", "blokada-hasla": "blokada-hasla",
    # Każde użycie tokenu weryfikatora (sesji tylko do odczytu), także odrzucone, oraz jego wydanie i odwołanie poleceniem lokalnym.
    "token-weryfikatora": "token-weryfikatora",
}
AKCJA_POLECENIA_PODPISANEGO = "polecenie-podpisane"
AKCJA_POWIADOMIEN = "powiadomienia-push"
AKCJA_ODRZUCONEGO_ZADANIA = "odrzucone-zadanie"
# Identyfikatory czynności, których nie ma w `akcja=` dziennika (powstają ze zdarzenia); strona nadaje im nazwy w `AKCJE_ZDARZEN` modelu widoku.
# Zdarzenia kolejki napraw (przygotowanie, zatwierdzenie, weryfikacja skutku, cofnięcie i wycofanie naprawy; pole `kolejka` to identyfikator pozycji kolejki).
ZDARZENIA_KOLEJKI = ("naprawa-przygotowana", "naprawa-zatwierdzona", "weryfikacja", "cofniecie", "naprawa-wycofana")
AKCJE_ZDARZEN = tuple(ZDARZENIA_LOGOWANIA.values()) + (AKCJA_POLECENIA_PODPISANEGO, AKCJA_POWIADOMIEN, AKCJA_ODRZUCONEGO_ZADANIA) + ZDARZENIA_KOLEJKI
WYNIKI_POMYSLNE = frozenset({"ok", "haslo-ok", "kod-wyslany", "link", "usuniete", "dodano", "odnowiono", "proba", "usunieto", "uwaga"})

PRZEDROSTKI_ZRODEL = (
    ("pliki-", "file"), ("kosz-", "trash"), ("printer.", "printer"), ("release-", "release"), ("poczta-", "mail"), ("terminal-", "terminal"),
    ("asystent-", "assistant"), ("kopie-", "file"),
)
AKCJE_ZRODEL = {
    "push-main": "release", "releases-check": "release",
    "dodanie-serwera": "server", "usuniecie-serwera": "server", "wylaczenie-serwera": "server", "wlaczenie-serwera": "server",
    "run-order": "agent", "pause-order": "agent", "resume-order": "agent", "stop-order": "agent", "takeover-order": "agent", "message-agent": "agent", "stop-all-agents": "agent",
    "zapisz-konfiguracje-miejsca": "config", "zapisz-zasob-konfiguracji": "config", "cofnij-zmiane-konfiguracji": "config", "opublikuj-konfiguracje": "config",
    "wdroz-konfiguracje-miejsca": "config", "wdroz-polityke-serwera": "config", "zastosuj-zmienne-danaco": "config", "synchronizuj-konfiguracje": "config",
    "rules-kill-switch": "config", "rule-resume": "config", "wroc-wersje-code-cli": "config", "przypnij-wersje-code-cli": "config",
    "zapisz-dostepy": "config", "wdroz-dostepy": "config", "zastosuj-dostepy": "config", "dostepy-klucze": "config",
    "model-account-token-set": "config", "model-account-oauth-finish": "config", "api-direct-on": "config", "api-direct-off": "config",
}
ZMIANY_PANELU_CONFIG = frozenset({"zapisz-konfiguracje-miejsca", "zapisz-zasob-konfiguracji"})
# Czynności z odwrotną w tym samym obszarze serwera: cofnięciem jest wykonanie odwrotnej czynności na tej samej stronie (obszar w `undo_ref.ref`).
OBSZARY_ODWROTNYCH = {
    "wylacz-zadanie": "zadania", "wlacz-zadanie": "zadania", "zablokuj-konto": "konta", "odblokuj-konto": "konta", "wycisz-alarm": "alarmy",
    "zdejmij-wyciszenie-alarmu": "alarmy", "wstrzymaj-pakiet": "aktualizacje", "zdejmij-wstrzymanie-pakietu": "aktualizacje",
    "wstrzymaj-kontener": "kontenery", "wznow-kontener": "kontenery", "zatrzymaj-kontener": "kontenery", "uruchom-kontener": "kontenery",
    "zatrzymaj-usluge": "uslugi", "uruchom-usluge": "uslugi", "dodaj-regule-zapory": "zapora", "usun-regule-zapory": "zapora",
}


# --- normalizacja jednego wiersza dziennika ------------------------------------------------------------------------------


def _czas_unix(tekst: Any) -> float | None:
    try:
        return datetime.strptime(str(tekst), FORMAT_CZASU).replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def _tekst(wartosc: Any, maks: int = 300) -> str | None:
    return wartosc[:maks] if isinstance(wartosc, str) and wartosc else None


def _zredaguj(wartosc: Any, glebokosc: int = 0) -> Any:
    """Kopia celu bez wartości sekretnych (pola o nazwach haseł, tokenów i kluczy) i z ograniczoną głębokością."""
    if glebokosc > 4:
        return "…"
    if isinstance(wartosc, dict):
        return {str(k)[:60]: ("***" if WZOR_TAJNEGO_POLA.search(str(k)) else _zredaguj(v, glebokosc + 1)) for k, v in list(wartosc.items())[:40]}
    if isinstance(wartosc, list):
        return [_zredaguj(v, glebokosc + 1) for v in wartosc[:30]]
    if isinstance(wartosc, str):
        return wartosc[:400]
    return wartosc


def _cel_do_szczegolow(cel: Any) -> Any:
    if cel is None or cel == {}:
        return None
    bezpieczny = _zredaguj(cel)
    if len(json.dumps(bezpieczny, ensure_ascii=False)) > MAKS_ROZMIAR_CELU_B:
        return {"obcieto": True}
    return bezpieczny


def _skroc(tekst: str, maks: int = MAKS_DLUGOSC_CELU) -> str:
    return tekst if len(tekst) <= maks else tekst[: maks - 1] + "…"


def opis_celu(cel: Any) -> str:
    """Czytelny cel czynności z pola `cel` wpisu dziennika (ścieżka, usługa, kontener, konto, liczba elementów…); pusty tekst, gdy cel nic nie mówi."""
    if not isinstance(cel, dict) or not cel:
        return ""
    if isinstance(cel.get("elementy"), list):
        liczba = cel["liczba"] if isinstance(cel.get("liczba"), int) else len(cel["elementy"])
        nieudane = cel.get("nieudane") if isinstance(cel.get("nieudane"), int) else 0
        return liczba_z_nazwa(liczba, "element kosza", "elementy kosza", "elementów kosza") + (f", nieudane: {nieudane}" if nieudane else "")
    if isinstance(cel.get("wpisy"), int) and not isinstance(cel.get("wpisy"), bool):
        return liczba_z_nazwa(cel["wpisy"], "wpis kosza", "wpisy kosza", "wpisów kosza")
    if isinstance(cel.get("terminal"), str):
        return "terminal " + cel["terminal"]
    sciezka = None
    for pole in ("do", "sciezka"):
        if isinstance(cel.get(pole), str) and cel[pole].startswith("/"):
            sciezka = cel[pole]
            break
    if sciezka is None and isinstance(cel.get("katalog"), str) and cel["katalog"].startswith("/") and isinstance(cel.get("nazwa"), str) and cel["nazwa"]:
        sciezka = cel["katalog"].rstrip("/") + "/" + cel["nazwa"]
    if sciezka is not None:
        zrodlo = cel.get("sciezka")
        return _skroc(f"{zrodlo} → {sciezka}" if isinstance(zrodlo, str) and zrodlo != sciezka else sciezka)
    for pole in ("polecenie", "program", "plik", "jednostka", "kontener", "nazwa", "name", "miejsce", "zakres", "path"):
        if isinstance(cel.get(pole), str) and cel[pole]:
            return _skroc(("kontener " if pole == "kontener" else "") + cel[pole])
    if isinstance(cel.get("adres"), str):
        return cel["adres"] + (f" (więzienie {cel['wiezienie']})" if isinstance(cel.get("wiezienie"), str) else "")
    if isinstance(cel.get("alarm"), str):
        return cel["alarm"]
    if cel.get("pid") is not None:
        return f"PID {cel['pid']}"
    if cel.get("strefa") is not None:
        return f"maszyna {cel['strefa']}, gniazdo {cel['gniazdo']}" if cel.get("gniazdo") is not None else f"strefa {cel['strefa']}"
    if cel.get("konto") is not None:
        return f"konto {cel['konto']}" + (f", grupa {cel['grupa']}" if cel.get("grupa") is not None else "")
    if cel.get("grupa") is not None:
        return f"grupa {cel['grupa']}"
    if isinstance(cel.get("pakiet"), str):
        return "pakiet " + cel["pakiet"]
    if cel.get("port") is not None:
        return f"port {cel['port']}"
    for pole in ("commit", "cofnieta", "rewizja", "id", "punkt", "entry_id", "file_id"):
        if isinstance(cel.get(pole), str) and cel[pole]:
            return _skroc(cel[pole])
    return ""


def _zrodlo_czynnosci(akcja: str | None, zdarzenie: str | None, cel: Any, zlecenie: str | None) -> str:
    if zlecenie:
        return "signed-command"
    if zdarzenie == AKCJA_POLECENIA_PODPISANEGO:
        return "signed-command"
    if zdarzenie in ZDARZENIA_LOGOWANIA:
        return "login"
    if akcja is None:
        return "other"
    cel_slownik = cel if isinstance(cel, dict) else {}
    if akcja.startswith("pliki-") and cel_slownik.get("repozytorium") == "danaco-config":
        return "config"
    if akcja == "pliki-usun" and cel_slownik.get("trwale") is not True:
        return "trash"
    if akcja in AKCJE_ZRODEL:
        return AKCJE_ZRODEL[akcja]
    for przedrostek, zrodlo in PRZEDROSTKI_ZRODEL:
        if akcja.startswith(przedrostek):
            return zrodlo
    return "repair"


def rodzaj_wyniku(wynik: Any) -> str:
    """`ok`, `partial` (część elementów), `denied` (odmowa: odrzucone żądanie, złe hasło, brak uprawnienia) albo `failed` (błąd i każdy nieznany zapis)."""
    tekst = str(wynik or "")
    if tekst in WYNIKI_POMYSLNE:
        return "ok"
    if tekst == "czesciowo":
        return "partial"
    if tekst.startswith("odmowa"):
        return "denied"
    return "failed"


def _adres_ip(tekst: str | None) -> bool:
    try:
        ipaddress.ip_address(tekst or "")
    except ValueError:
        return False
    return True


def _osoba(zrodlo: str | None, zlecenie: str | None, zdarzenie: str | None, wynik: str) -> str:
    """Kto wykonał czynność: serwer zlecający (polecenie podpisane), asystent, narzędzie lokalne (adres pętli zwrotnej), właściciel (adres IP strony),
    ktoś nieuwierzytelniony (nieudane logowanie, odrzucone polecenie podpisane, nieznany adres) albo sama usługa (inne źródło, np. harmonogram)."""
    if zlecenie and zlecenie.startswith("zlecenie:") and len(zlecenie) > 9:
        return "server:" + zlecenie[9:]
    if zrodlo == "asystent":
        return "assistant"
    if zdarzenie == AKCJA_POLECENIA_PODPISANEGO or zrodlo == "nieznany":
        return "anonymous"
    if zrodlo in ADRESY_LOKALNE:
        return "agent"
    if zdarzenie in ("logowanie", "kod-email", "reset-hasla", "blokada-hasla") and rodzaj_wyniku(wynik) != "ok":
        return "anonymous"
    return "owner" if _adres_ip(zrodlo) else "system"


def _cofniecie(zrodlo: str, akcja: str | None, cel: Any, serwer: str, wynik: str) -> dict[str, Any] | None:
    """Odwołanie do istniejącego mechanizmu cofania czynności (strona zamienia je na odnośnik); `None`, gdy czynność nie ma cofnięcia albo się nie udała."""
    if akcja is None or wynik != "ok":
        return None
    cel_slownik = cel if isinstance(cel, dict) else {}
    if akcja == "pliki-usun" and zrodlo == "trash":
        return {"type": "trash-restore", "server": serwer, "ref": _tekst(cel_slownik.get("sciezka"), 400)}
    if zrodlo == "config" and akcja == "pliki-zapisz" and cel_slownik.get("rodzaj") in ("zapis", "usuniecie"):
        return {"type": "config-revert", "server": serwer, "ref": _tekst(cel_slownik.get("rewizja"), 40)}
    if akcja in ZMIANY_PANELU_CONFIG:
        return {"type": "config-history", "server": serwer, "ref": None}
    if akcja == "release-run":
        return {"type": "release-rollback", "server": serwer, "ref": None}
    if akcja == "printer.config.apply":
        return {"type": "printer-config", "server": serwer, "ref": None}
    if akcja == "kopie-punkt-montuj":
        return {"type": "backup-unmount", "server": serwer, "ref": _tekst(cel_slownik.get("punkt"), 120)}
    if akcja in OBSZARY_ODWROTNYCH:
        return {"type": "inverse-action", "server": serwer, "ref": OBSZARY_ODWROTNYCH[akcja]}
    return None


def _identyfikator(serwer_odczytu: str, surowy: str) -> str:
    return serwer_odczytu + ":" + hashlib.sha1(surowy.encode("utf-8", errors="replace")).hexdigest()[:16]


def znormalizuj(wpis: Any, serwer_odczytu: str, surowy: str = "") -> dict[str, Any] | None:
    """Wiersz dziennika akcji w formacie historii czynności; `None` dla wierszy, które nie są czynnością (przygotowanie, początek operacji, potwierdzone hasło)."""
    if not isinstance(wpis, dict):
        return None
    czas = wpis.get("czas")
    if _czas_unix(czas) is None:
        return None
    zdarzenie = _tekst(wpis.get("zdarzenie"), 60)
    akcja = _tekst(wpis.get("akcja"), 80)
    wynik_surowy = str(wpis.get("wynik") if wpis.get("wynik") is not None else "")
    rodzaj = rodzaj_wyniku(wynik_surowy)
    if zdarzenie in ZDARZENIA_POMIJANE:
        return None
    if zdarzenie == "haslo" and rodzaj == "ok":
        return None
    zlecenie = _tekst(wpis.get("zlecenie"), 120)
    zrodlo_adresu = _tekst(wpis.get("zrodlo"), 120)
    cel = wpis.get("cel")
    zrodlo = _zrodlo_czynnosci(akcja, zdarzenie, cel, zlecenie)
    akcja_naprawy = None
    if zdarzenie in ZDARZENIA_KOLEJKI:
        # Kolejka napraw: etap (przygotowana, zatwierdzona, weryfikacja, cofnięcie, wycofana) jest czynnością, a naprawa, której dotyczy, trafia do szczegółów.
        akcja_naprawy, akcja, zrodlo = akcja, zdarzenie, "repair"
    if akcja is None:
        if zdarzenie in ZDARZENIA_LOGOWANIA:
            akcja = ZDARZENIA_LOGOWANIA[zdarzenie]
        elif zdarzenie in (AKCJA_POLECENIA_PODPISANEGO, AKCJA_POWIADOMIEN):
            akcja = zdarzenie
        elif zdarzenie is not None:
            akcja = AKCJA_ODRZUCONEGO_ZADANIA
        else:
            return None
        if akcja == AKCJA_POWIADOMIEN:
            zrodlo = "other"
    serwer = _tekst(wpis.get("serwer"), 64) or serwer_odczytu
    komunikat = _tekst(wpis.get("komunikat"), 400)
    cel_tekst = opis_celu(cel)
    aktor = _osoba(zrodlo_adresu, zlecenie, zdarzenie, wynik_surowy)
    if akcja == AKCJA_ODRZUCONEGO_ZADANIA and zdarzenie:
        # Żądanie odrzucone przed uwierzytelnieniem (obce źródło, zły format): nie wiadomo, kto je wysłał.
        cel_tekst, aktor = zdarzenie, "anonymous" if aktor in ("owner", "system") else aktor
    szczegoly: dict[str, Any] = {"zdarzenie": zdarzenie, "wynik": wynik_surowy or None, "komunikat": komunikat, "adres": zrodlo_adresu, "zlecenie": zlecenie,
                                 "cel": _cel_do_szczegolow(cel), "odczytano_z": serwer_odczytu, "akcja_naprawy": akcja_naprawy, "kolejka": _tekst(wpis.get("kolejka"), 120)}
    return {
        "id": _identyfikator(serwer_odczytu, surowy or json.dumps(wpis, sort_keys=True, ensure_ascii=False)),
        "time": str(czas), "server": serwer, "actor": aktor, "source": zrodlo, "action": akcja,
        "target": cel_tekst, "result": rodzaj, "details": {k: v for k, v in szczegoly.items() if v is not None},
        "undo_ref": _cofniecie(zrodlo, akcja, cel, serwer, rodzaj),
    }


# --- odczyt dziennika --------------------------------------------------------------------------------------------------


def _pliki_dziennika(katalog: Path, od_unix: float | None, do_unix: float | None) -> list[Path]:
    """Pliki miesięczne dziennika od najnowszego, tylko te, które mogą mieć wpisy z zakresu (miesiąc pliku ± doba na strefę)."""
    if not katalog.is_dir():
        return []
    wynik = []
    for plik in sorted(katalog.glob(PLIKI_DZIENNIKA), reverse=True):
        dopasowanie = WZOR_PLIKU_DZIENNIKA.fullmatch(plik.name)
        if dopasowanie is None:
            continue
        rok, miesiac = int(dopasowanie.group(1)), int(dopasowanie.group(2))
        if not 1 <= miesiac <= 12:
            continue
        poczatek = datetime(rok, miesiac, 1, tzinfo=timezone.utc).timestamp() - 86400
        koniec = datetime(rok + (miesiac == 12), miesiac % 12 + 1, 1, tzinfo=timezone.utc).timestamp() + 86400
        if (od_unix is not None and koniec < od_unix) or (do_unix is not None and poczatek > do_unix):
            continue
        wynik.append(plik)
    return wynik


def wczytaj_dziennik(katalog: Path, serwer: str, od_unix: float | None = None, do_unix: float | None = None,
                     maks: int = MAKS_WPISOW_DZIENNIKA) -> tuple[list[dict[str, Any]], bool]:
    """Wpisy dziennika akcji z zakresu (od najnowszego), w formacie historii, i znacznik, że odczyt przerwał limit `maks` wierszy (starsze wiersze pominięto).
    Uszkodzone wiersze są pomijane."""
    wpisy: list[dict[str, Any]] = []
    przeczytano = 0
    for plik in _pliki_dziennika(katalog, od_unix, do_unix):
        try:
            wiersze = plik.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for wiersz in reversed(wiersze):
            if przeczytano >= maks:
                return wpisy, True
            przeczytano += 1
            try:
                surowy = json.loads(wiersz)
            except json.JSONDecodeError:
                continue
            wpis = znormalizuj(surowy, serwer, wiersz)
            if wpis is None:
                continue
            czas = _czas_unix(wpis["time"])
            if czas is None or (od_unix is not None and czas < od_unix) or (do_unix is not None and czas >= do_unix):
                continue
            wpisy.append(wpis)
    return wpisy, False


def _wiersze_jsonl(plik: Path, maks: int = 5000) -> list[dict[str, Any]]:
    try:
        wiersze = plik.read_text(encoding="utf-8", errors="replace").splitlines()[-maks:]
    except OSError:
        return []
    wynik = []
    for wiersz in wiersze:
        try:
            wpis = json.loads(wiersz)
        except json.JSONDecodeError:
            continue
        if isinstance(wpis, dict):
            wynik.append(wpis)
    return wynik


def _najblizszy(lista: Iterable[tuple[float, Any]], czas: float, przed_s: float, po_s: float = 5.0) -> Any:
    """Element z czasem najbliższym `czas` w oknie (od `czas - przed_s` do `czas + po_s`); wpis dziennika powstaje po zakończeniu czynności."""
    najlepszy, odleglosc = None, None
    for t, element in lista:
        if czas - przed_s <= t <= czas + po_s:
            d = abs(czas - t)
            if odleglosc is None or d < odleglosc:
                najlepszy, odleglosc = element, d
    return najlepszy


def _czas_zrodla(tekst: Any) -> float | None:
    if not isinstance(tekst, str):
        return None
    try:
        return datetime.fromisoformat(tekst.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _wzbogac_drukarke(wpisy: list[dict[str, Any]], ustawienia: Ustawienia) -> None:
    """Zmiana konfiguracji drukarki dostaje identyfikator wpisu historii (do cofnięcia), wydruk — numer zlecenia, wariant i stan z audytu wydruków."""
    drukarka = ustawienia.printer
    if drukarka is None:
        return
    katalog = Path(drukarka.data_dir) / "printer"
    konfiguracja = [w for w in wpisy if w["action"] == "printer.config.apply" and w["result"] == "ok"]
    wydruki = [w for w in wpisy if w["action"] == "printer.print"]
    if konfiguracja:
        historia = [(t, h) for h in _wiersze_jsonl(katalog / "config-history.jsonl") if "path" in h and (t := _czas_zrodla(h.get("ts"))) is not None]
        for wpis in konfiguracja:
            czas = _czas_unix(wpis["time"])
            dopasowany = _najblizszy(historia, czas, OKNO_DOPASOWANIA_S) if czas is not None else None
            if dopasowany is not None and isinstance(dopasowany.get("id"), str):
                wpis["undo_ref"] = {**(wpis["undo_ref"] or {"type": "printer-config", "server": wpis["server"]}), "ref": dopasowany["id"]}
                wpis["details"]["strona_drukarki"] = _tekst(dopasowany.get("path"), 300)
    if wydruki:
        audyt = [(t, a) for a in _wiersze_jsonl(katalog / "print-audit.jsonl") if (t := _czas_zrodla(a.get("ts"))) is not None]
        for wpis in wydruki:
            czas = _czas_unix(wpis["time"])
            dopasowany = _najblizszy(audyt, czas, OKNO_DOPASOWANIA_S) if czas is not None else None
            if dopasowany is not None:
                wpis["details"]["wydruk"] = {k: dopasowany[k] for k in ("file_name", "preset", "copies", "job_id", "state", "result") if k in dopasowany}


def _wzbogac_config(wpisy: list[dict[str, Any]], ustawienia: Ustawienia, zmiany: Callable[[], list[dict[str, Any]]] | None) -> None:
    """Zapis konfiguracji z panelu dostaje skrót zatwierdzenia, które historia zmian pozwala cofnąć (zatwierdzenie powstaje tuż przed wpisem dziennika)."""
    kandydaci = [w for w in wpisy if w["action"] in ZMIANY_PANELU_CONFIG and w["result"] == "ok" and w["server"] == ustawienia.serwer]
    if not kandydaci:
        return
    try:
        rekordy = (zmiany or (lambda: _zmiany_gita(ustawienia)))()
    except (BladAkcji, OSError, ValueError):
        return
    commity = [(t, r) for r in rekordy if r.get("z_panelu") and (t := _czas_zrodla(r.get("czas"))) is not None]
    for wpis in kandydaci:
        czas = _czas_unix(wpis["time"])
        dopasowany = _najblizszy(commity, czas, 600.0, 2.0) if czas is not None else None
        if dopasowany is not None and isinstance(dopasowany.get("commit"), str):
            wpis["undo_ref"] = {**(wpis["undo_ref"] or {"type": "config-history", "server": wpis["server"]}), "ref": dopasowany["commit"]}
            wpis["details"]["zatwierdzenie"] = {"commit": dopasowany["commit"], "mozna_cofnac": dopasowany.get("mozna_cofnac") is True}


def _zmiany_gita(ustawienia: Ustawienia) -> list[dict[str, Any]]:
    from . import config_history as config_historia
    return config_historia.historia(ustawienia, {"limit": 200}).get("zmiany", [])


def wzbogac(wpisy: list[dict[str, Any]], ustawienia: Ustawienia, zmiany_config: Callable[[], list[dict[str, Any]]] | None = None) -> None:
    """Dopisuje do pokazywanych wpisów dane z pozostałych źródeł (drukarka, git); brak źródła nie psuje wpisu."""
    try:
        _wzbogac_drukarke(wpisy, ustawienia)
    except (OSError, ValueError, TypeError):
        pass
    _wzbogac_config(wpisy, ustawienia, zmiany_config)


# --- parametry, filtry, sortowanie ---------------------------------------------------------------------------------------


def _zle(komunikat: str) -> BladAkcji:
    return BladAkcji("dane-niepoprawne", komunikat)


def _liczba(surowa: Any, nazwa: str, minimum: int, maksimum: int, domyslna: int) -> int:
    if surowa is None or surowa == "":
        return domyslna
    if isinstance(surowa, bool) or (isinstance(surowa, str) and not (surowa.isascii() and surowa.isdigit())) or not isinstance(surowa, (int, str)):
        raise _zle(f"Parametr {nazwa} musi być liczbą od {minimum} do {maksimum}.")
    wartosc = int(surowa)
    if not minimum <= wartosc <= maksimum:
        raise _zle(f"Parametr {nazwa} musi być liczbą od {minimum} do {maksimum}.")
    return wartosc


def _wybor(surowy: Any, nazwa: str, dozwolone: Iterable[str]) -> str | None:
    if surowy is None or surowy == "":
        return None
    if surowy not in tuple(dozwolone):
        raise _zle(f"Niepoprawna wartość parametru {nazwa}.")
    return str(surowy)


def _wzor(surowy: Any, nazwa: str, wzor: re.Pattern[str]) -> str | None:
    if surowy is None or surowy == "":
        return None
    if not isinstance(surowy, str) or not wzor.fullmatch(surowy):
        raise _zle(f"Niepoprawna wartość parametru {nazwa}.")
    return surowy


def _data(surowa: Any, nazwa: str) -> str | None:
    tekst = _wzor(surowa, nazwa, WZOR_DATY)
    if tekst is not None:
        try:
            date.fromisoformat(tekst)
        except ValueError:
            raise _zle(f"Niepoprawna data w parametrze {nazwa}.") from None
    return tekst


def normalizuj_parametry(surowe: dict[str, Any], wewnetrznie: bool = False) -> dict[str, Any]:
    """Zwalidowane parametry zapytania historii (adres strony albo odczyt drugiego serwera); każdy błąd to `dane-niepoprawne`.

    Daty `od` i `do` (włącznie) liczą się w strefie wyświetlania (Europe/Warsaw). `q_akcje` to identyfikatory czynności, których czytelna nazwa pasuje do szukanego
    tekstu (nazwy zna strona, nie usługa); wpis pasuje do `q`, gdy tekst jest w jego polach albo jego czynność jest na tej liście. Strona ze wszystkimi poprzednimi
    (`strona × na_stronie`) nie może przekroczyć `MAKS_EKSPORTU` wpisów (dalej trzeba zawęzić filtry). Odczyt drugiego serwera (`wewnetrznie`) prosi o jedną dużą stronę."""
    if not isinstance(surowe, dict):
        raise _zle("Parametry historii czynności muszą być obiektem.")
    eksport = surowe.get("eksport") in ("1", 1, True)
    q = surowe.get("q")
    if q is not None and (not isinstance(q, str) or len(q) > 100):
        raise _zle("Szukany tekst może mieć najwyżej 100 znaków.")
    identyfikatory = surowe.get("q_akcje")
    if isinstance(identyfikatory, str):
        identyfikatory = [i for i in identyfikatory.split(",") if i]
    if identyfikatory is None:
        identyfikatory = []
    if not isinstance(identyfikatory, list) or len(identyfikatory) > MAKS_IDENTYFIKATOROW_SZUKANIA or any(not isinstance(i, str) or not WZOR_AKCJI.fullmatch(i) for i in identyfikatory):
        raise _zle("Niepoprawna lista czynności do szukania.")
    od, do = _data(surowe.get("od"), "od"), _data(surowe.get("do"), "do")
    if od and do and od > do:
        raise _zle("Data początkowa jest późniejsza niż końcowa.")
    duza_strona = eksport or wewnetrznie
    na_stronie = _liczba(surowe.get("na_stronie"), "na_stronie", 1, MAKS_EKSPORTU if duza_strona else MAKS_NA_STRONIE, MAKS_EKSPORTU if eksport else DOMYSLNA_NA_STRONIE)
    strona = _liczba(surowe.get("strona"), "strona", 1, MAKS_STRONY, 1)
    if strona * na_stronie > MAKS_EKSPORTU:
        raise _zle(f"Można przeglądać najwyżej {MAKS_EKSPORTU} najnowszych wpisów dla jednego sortowania. Zawęź filtry.")
    return {
        "serwer": _wzor(surowe.get("serwer"), "serwer", WZOR_SERWERA), "rodzaj": _wybor(surowe.get("rodzaj"), "rodzaj", ZRODLA),
        "wynik": _wybor(surowe.get("wynik"), "wynik", WYNIKI), "osoba": _wzor(surowe.get("osoba"), "osoba", WZOR_OSOBY), "od": od, "do": do,
        "q": (q or "").strip() or None, "q_akcje": sorted(set(identyfikatory)),
        "sortuj": _wybor(surowe.get("sortuj"), "sortuj", SORTOWANIA) or "time", "kierunek": _wybor(surowe.get("kierunek"), "kierunek", KIERUNKI) or "desc",
        "strona": strona, "na_stronie": na_stronie, "eksport": eksport,
    }


def granice_unix(od: str | None, do: str | None) -> tuple[float | None, float | None]:
    """Początek dnia `od` i początek dnia po `do` (strefa wyświetlania) jako czas uniksowy; `None` = bez granicy."""
    strefa = ZoneInfo(STREFA_WYSWIETLANIA)

    def dzien(tekst: str, przesuniecie: int) -> float:
        return datetime.combine(date.fromisoformat(tekst) + timedelta(days=przesuniecie), datetime.min.time(), tzinfo=strefa).timestamp()
    return (dzien(od, 0) if od else None, dzien(do, 1) if do else None)


def _tekst_do_szukania(wpis: dict[str, Any]) -> str:
    szczegoly = wpis["details"]
    czesci = [wpis["action"].replace("-", " "), wpis["action"], wpis["target"], wpis["server"], wpis["actor"], wpis["source"], szczegoly.get("komunikat"), szczegoly.get("adres"),
              szczegoly.get("zlecenie"), szczegoly.get("wynik"), szczegoly.get("akcja_naprawy"), szczegoly.get("kolejka")]
    return " ".join(str(c) for c in czesci if c).lower()


def _pasuje(wpis: dict[str, Any], p: dict[str, Any]) -> dict[str, bool]:
    """Wynik każdego filtra osobno (potrzebny do liczników: licznik wymiaru pomija jego własny filtr)."""
    q = p["q"].lower() if p["q"] else None
    tekst_ok = q is None or q in _tekst_do_szukania(wpis) or wpis["action"] in p["q_akcje"]
    return {
        "tekst": tekst_ok, "serwer": not p["serwer"] or wpis["server"] == p["serwer"], "rodzaj": not p["rodzaj"] or wpis["source"] == p["rodzaj"],
        "wynik": not p["wynik"] or wpis["result"] == p["wynik"], "osoba": not p["osoba"] or wpis["actor"] == p["osoba"],
    }


WYMIARY_LICZNIKOW = (("serwer", "server"), ("rodzaj", "source"), ("wynik", "result"), ("osoba", "actor"))


# Kolejność osób w sortowaniu: jak ich nazwy na stronie (Agent lokalny, Asystent AI, Diagnostic, Nieuwierzytelniony, Serwer …, Właściciel).
KOLEJNOSC_OSOB = {"agent": 0, "assistant": 1, "system": 2, "anonymous": 3, "owner": 5}


def wartosc_sortowania(pole: str, wpis: dict[str, Any]) -> tuple[int, str]:
    """Wartość pola do sortowania: rodzaje i wyniki w kolejności list strony (nie alfabetu angielskich identyfikatorów), osoby jak ich nazwy, reszta tekstowo."""
    wartosc = str(wpis[pole])
    if pole == "source":
        return (ZRODLA.index(wartosc) if wartosc in ZRODLA else len(ZRODLA), "")
    if pole == "result":
        return (WYNIKI.index(wartosc) if wartosc in WYNIKI else len(WYNIKI), "")
    if pole == "actor":
        return (4 if wartosc.startswith("server:") else KOLEJNOSC_OSOB.get(wartosc, 6), wartosc)
    return (0, wartosc)


def posortuj(wpisy: list[dict[str, Any]], pole: str, kierunek: str) -> list[dict[str, Any]]:
    """Wpisy według pola i kierunku; remis rozstrzyga czas od najnowszego (przy sortowaniu po czasie — też kierunek)."""
    if pole == "time":
        return sorted(wpisy, key=lambda w: (w["time"], w["id"]), reverse=kierunek == "desc")
    najpierw = sorted(wpisy, key=lambda w: (w["time"], w["id"]), reverse=True)
    return sorted(najpierw, key=lambda w: wartosc_sortowania(pole, w), reverse=kierunek == "desc")


def wybierz(wpisy: list[dict[str, Any]], p: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, dict[str, int]]]:
    """Wpisy spełniające wszystkie filtry oraz liczniki wymiarów (serwer, rodzaj, wynik, osoba) przy pozostałych filtrach."""
    wybrane: list[dict[str, Any]] = []
    liczniki: dict[str, dict[str, int]] = {pole: {} for _, pole in WYMIARY_LICZNIKOW}
    for wpis in wpisy:
        flagi = _pasuje(wpis, p)
        if not flagi["tekst"]:
            continue
        niepasujace = [nazwa for nazwa, _ in WYMIARY_LICZNIKOW if not flagi[nazwa]]
        if not niepasujace:
            wybrane.append(wpis)
        for nazwa, pole in WYMIARY_LICZNIKOW:
            if all(flagi[inny] for inny, _ in WYMIARY_LICZNIKOW if inny != nazwa):
                liczniki[pole][wpis[pole]] = liczniki[pole].get(wpis[pole], 0) + 1
    return wybrane, liczniki


# --- odczyt jednego serwera i składanie obu --------------------------------------------------------------------------------


def odczytaj_lokalnie(ustawienia: Ustawienia, parametry: dict[str, Any], zmiany_config: Callable[[], list[dict[str, Any]]] | None = None) -> dict[str, Any]:
    """Odczyt dziennika tego serwera: wpisy spełniające filtry, posortowane i obcięte do `strona × na_stronie` (tyle wystarcza do złożenia żądanej strony
    z kilku serwerów), liczba wszystkich pasujących wpisów i liczniki wymiarów."""
    p = normalizuj_parametry(parametry, wewnetrznie=True)
    od_unix, do_unix = granice_unix(p["od"], p["do"])
    wpisy, niepelny = wczytaj_dziennik(ustawienia.katalog_logow, ustawienia.serwer, od_unix, do_unix)
    wybrane, liczniki = wybierz(wpisy, p)
    gora = posortuj(wybrane, p["sortuj"], p["kierunek"])[: p["strona"] * p["na_stronie"]]
    wzbogac(gora, ustawienia, zmiany_config)
    return {"serwer": ustawienia.serwer, "wpisy": gora, "razem": len(wybrane), "liczniki": liczniki, "niepelny": niepelny, "przeczytano": len(wpisy)}


def odczytaj(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Odczyt `activity-log` (ten sam kod lokalnie i przez `danaco-diagnostic zarzadzanie-odczyt` na drugim serwerze)."""
    return odczytaj_lokalnie(k.ustawienia, parametry or {})


def polacz(wyniki: list[dict[str, Any]], bledy: list[dict[str, str]], p: dict[str, Any]) -> dict[str, Any]:
    """Strona historii z wyników serwerów: wpisy złożone według sortowania, sumy i liczniki."""
    wpisy = [w for wynik in wyniki for w in wynik["wpisy"]]
    kolejnosc = posortuj(wpisy, p["sortuj"], p["kierunek"])
    poczatek = (p["strona"] - 1) * p["na_stronie"]
    razem = sum(int(w["razem"]) for w in wyniki)
    liczniki: dict[str, dict[str, int]] = {pole: {} for _, pole in WYMIARY_LICZNIKOW}
    for wynik in wyniki:
        for pole, wartosci in wynik["liczniki"].items():
            for wartosc, liczba in wartosci.items():
                liczniki[pole][wartosc] = liczniki[pole].get(wartosc, 0) + int(liczba)
    return {
        "wpisy": kolejnosc[poczatek:poczatek + p["na_stronie"]], "razem": razem, "strona": p["strona"], "na_stronie": p["na_stronie"],
        "stron": max(1, -(-razem // p["na_stronie"])), "liczniki": liczniki, "serwery_bez_danych": bledy,
        "serwery": [w["serwer"] for w in wyniki], "niepelny": any(w.get("niepelny") for w in wyniki),
        "zrodla": [{"id": i, "opis": o} for i, o in ZRODLA_DANYCH],
    }


def zbierz(ustawienia: Ustawienia, odczyty: Any, surowe: dict[str, Any], teraz: Callable[[], float] | None = None) -> dict[str, Any]:
    """Historia czynności obu serwerów dla zapytania ze strony. `odczyty` to `OdczytySerwerow`: ten serwer czyta swój dziennik w procesie usługi, pozostałe
    przez SSH. Drugi serwer, który nie odpowiedział, nie zatrzymuje strony: wpisy pochodzą z pozostałych, a on trafia do `serwery_bez_danych`."""
    p = normalizuj_parametry(surowe)
    wyniki = [odczytaj_lokalnie(ustawienia, p)]
    bledy: list[dict[str, str]] = []
    sasiedzi = [s.serwer for s in ustawienia.sasiedzi if s.ssh and not s.wylaczony]
    if sasiedzi:
        with ThreadPoolExecutor(max_workers=len(sasiedzi), thread_name_prefix="activity-log") as pula:
            zadania = {serwer: pula.submit(odczyty.odczytaj, serwer, NAZWA_ODCZYTU, _parametry_zdalne(p)) for serwer in sasiedzi}
            for serwer, zadanie in zadania.items():
                try:
                    odpowiedz = zadanie.result()
                except BladAkcji as blad:
                    bledy.append({"serwer": serwer, "powod": blad.komunikat})
                    continue
                if not _poprawna_odpowiedz(odpowiedz):
                    bledy.append({"serwer": serwer, "powod": f"Serwer {serwer} zwrócił niepoprawną odpowiedź."})
                    continue
                wyniki.append({**odpowiedz, "serwer": serwer})
    return polacz(wyniki, bledy, p)


def _parametry_zdalne(p: dict[str, Any]) -> dict[str, Any]:
    """Zapytanie do drugiego serwera: te same filtry i sortowanie, strona pierwsza o rozmiarze potrzebnym do złożenia żądanej strony."""
    return {**{k: v for k, v in p.items() if k not in ("eksport", "strona", "na_stronie") and v not in (None, [])},
            "strona": 1, "na_stronie": p["strona"] * p["na_stronie"]}


def _poprawna_odpowiedz(odpowiedz: Any) -> bool:
    """Odpowiedź drugiego serwera z kompletem wpisów i liczników (starsza wersja programu mogła oddać inny kształt albo nie znać odczytu)."""
    return isinstance(odpowiedz, dict) and isinstance(odpowiedz.get("wpisy"), list) and isinstance(odpowiedz.get("liczniki"), dict) \
        and isinstance(odpowiedz.get("razem"), int) and all(_poprawny_wpis(w) for w in odpowiedz["wpisy"])


def _poprawny_wpis(wpis: Any) -> bool:
    """Wpis z drugiego serwera ma komplet pól formatu (starsza wersja programu mogła oddać inny kształt)."""
    return isinstance(wpis, dict) and all(pole in wpis for pole in ("id", "time", "server", "actor", "source", "action", "target", "result", "details")) \
        and isinstance(wpis["details"], dict) and wpis["result"] in WYNIKI and wpis["source"] in ZRODLA
