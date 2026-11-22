# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Pełny wykaz sesji Claude Code na serwerze, podgląd ich opisu i przebiegu oraz usuwanie do kosza i kończenie procesu sesji.

Sesje zapisane to katalogi sesji kont (`<sesje>/<konto>/<data>-<id>/`: README.md, sesja.json, transkrypt.jsonl, robocze/) i
transkrypty `<konfiguracja>/projects/<projekt>/<identyfikator>.jsonl` w katalogach konfiguracji Claude Code: domy kont, asystent
diagnostyki, profile Code CLI aplikacji (ustawienie `konfiguracje_claude`) i `CLAUDE_CONFIG_DIR` działających procesów. Odczyty
i akcje działają jako root (w usłudze albo przez `zarzadzanie-odczyt` na innym serwerze). Strona wskazuje sesję kluczem
(identyfikator sesji albo `konto/katalog`), a ścieżki zawsze pochodzą z odnalezionych tu korzeni. Procesy sesji są w stanie
serwera (`sesje.claude`), więc ten moduł opisuje tylko to, co leży na dysku.
"""

import contextlib
import glob
import json
import os
import pwd
import re
import stat
import threading
import time
from collections import OrderedDict
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from . import explorer as eksplorator, trash_entries as kosz_wpisy, critical as krytyczne, directory_check as porzadek, processes as procesy, session_processes as sesje, group_termination as zakonczenie_grup
from .context import BladZrodla, Kontekst, bajty_tekst, czas_trwania, iso, liczba_z_nazwa
from .cleanup import maskuj_tekst, oczysc_tekst
from .action_description import OpisAkcji
from .service_descriptions import projekt_z_katalogu
from .processes import Proces
from .settings import Ustawienia
from .authentication import BladAkcji

USUN = "usun-sesje-claude"
ZAKONCZ = sesje.AKCJA_ZAKONCZENIA
AKCJE = (USUN, ZAKONCZ)
WZOR_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
WZOR_KONTA = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
WZOR_KATALOGU_SESJI = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
# Nazwa katalogu sesji, jaką nadaje hook sesji: `<RRRR-MM-DD>-<pierwsze 8 znaków identyfikatora>`. Inny katalog nie jest sesją,
# nawet gdy leży tam, gdzie sesje (15.10.2026 wykaz uznał za sesje domy kont, katalogi grup tożsamości i `<konto>/klucze`).
WZOR_NAZWY_SESJI = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9a-f]{8}$")
# Katalogi grup tożsamości w danaco-user (zakłada i kontroluje je danaco-account): grupują domy kont, nie są ani kontem, ani sesją.
GRUPY_TOZSAMOSCI = ("danaco-official", "danaco-code-cli", "danaco-vm-remote")
KATALOG_SESJI_KONTA = "sessions"
ETYKIETY_KATEGORII = {
    "wlasciciel-aplikacja": "aplikacja Claude", "wlasciciel-terminal": "terminal", "podagent": "podagent", "asystent": "asystent diagnostyki",
    "aplikacja": "Code CLI aplikacji", "inne": "inne uruchomienie",
}
WEJSCIA_APLIKACJI = {"claude-desktop": "wlasciciel-aplikacja", "cli": "wlasciciel-terminal"}
MAKS_SESJI = 3000
MAKS_PROJEKTOW_W_KORZENIU = 2000
MAKS_PLIKOW_W_PROJEKCIE = 5000
MAKS_KORZENI_Z_WZORCA = 200
ODCZYT_KRANCA_B = 256 * 1024
MAKS_README_B = 64 * 1024
MAKS_TYTUL = 160
MAKS_CEL = 300
MAKS_STAN = 600
MAKS_WPISOW_ROZMIARU = 20000
WPISY_NA_STRONE = 60
MAKS_OKNO_B = 4 * 1024 * 1024
MAKS_OKIEN_NA_STRONE = 4
MAKS_TEKST_WPISU = 4000
MAKS_WYNIK_NARZEDZIA = 400
MAKS_OPIS_NARZEDZIA = 200
MAKS_ZDARZENIE = 200
ZAPAS_MASKOWANIA = 1024
# Sesja, która zapisała coś na dysku w tym czasie, może jeszcze pracować (proces nierozpoznany albo na innym koncie).
CISZA_PRZED_USUNIECIEM_S = 120
MAKS_PAMIECI_TRANSKRYPTOW = 4000
MAKS_PYTANIA_W_PAMIECI = 4 * MAKS_TYTUL
POLA_OPISU_NARZEDZIA = ("description", "command", "file_path", "path", "pattern", "url", "query", "prompt", "skill", "polecenie", "nazwa")
NAZWY_PLIKOW_SESJI = ("sesja.json", "README.md", "transkrypt.jsonl")

_pamiec_transkryptow: OrderedDict[tuple[str, int, int], dict[str, Any]] = OrderedDict()
_blokada_pamieci = threading.Lock()


@dataclass(frozen=True)
class Korzen:
    """Katalog konfiguracji Claude Code (z podkatalogiem `projects`), konto, do którego należy, i skąd go znamy."""

    katalog: str
    konto: str
    rodzaj: str


@dataclass
class Sesja:
    klucz: str
    konto: str
    identyfikator: str | None = None
    katalog_sesji: str | None = None
    dane_sesji: dict[str, Any] = field(default_factory=dict)
    # Ścieżka rzeczywista katalogu, w którym odnaleziono katalog sesji (dawny `<sesje>/<konto>` albo `<dom>/sessions/<projekt>[/<asystent>]`).
    rodzic_sesji: str | None = None
    korzen: Korzen | None = None
    # Sesja przejęta z innego konta ma transkrypt w katalogach konfiguracji obu kont.
    korzenie: list[Korzen] = field(default_factory=list)
    transkrypty: list[str] = field(default_factory=list)
    katalogi_transkryptow: list[str] = field(default_factory=list)

    @property
    def sciezki(self) -> list[str]:
        """Wszystko, co należy do sesji na dysku (do usunięcia i do liczenia rozmiaru)."""
        return [s for s in (self.katalog_sesji, *self.transkrypty, *self.katalogi_transkryptow) if s]


# --- odnajdywanie ------------------------------------------------------------------------------------------------------


def _konta_systemu() -> list[tuple[str, str]]:
    return [(w.pw_name, w.pw_dir) for w in pwd.getpwall()]


def _wlasciciel(sciezka: str) -> str:
    try:
        uid = os.stat(sciezka).st_uid
    except OSError:
        return "nieznane"
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def _katalog_bez_dowiazania(sciezka: str) -> bool:
    try:
        return stat.S_ISDIR(os.lstat(sciezka).st_mode)
    except OSError:
        return False


def _plik_bez_dowiazania(sciezka: str) -> bool:
    try:
        return stat.S_ISREG(os.lstat(sciezka).st_mode)
    except OSError:
        return False


def _procesy_claude(k: Kontekst, tabela: list[Proces] | None) -> list[Proces]:
    if tabela is None:
        try:
            tabela = procesy.odczytaj_tabele(k, z_pamiecia=False)
        except OSError:
            return []
    return [p for p in tabela if p.claude and p.stan != "Z"]


def korzenie_konfiguracji(k: Kontekst, tabela: list[Proces] | None = None) -> list[Korzen]:
    """Katalogi konfiguracji Claude Code na tym serwerze bez powtórzeń: po tożsamości katalogu, bo ten sam dysk bywa zamontowany
    pod dwiema ścieżkami (`/danaco` i `/danaco-nexus`), których `realpath` nie łączy."""
    wynik: dict[tuple[int, int], Korzen] = {}

    def dodaj(katalog: str, konto: str | None, rodzaj: str) -> None:
        rzeczywisty = os.path.realpath(katalog)
        if not _katalog_bez_dowiazania(os.path.join(rzeczywisty, "projects")):
            return
        try:
            st = os.stat(rzeczywisty)
        except OSError:
            return
        wynik.setdefault((st.st_dev, st.st_ino), Korzen(rzeczywisty, konto or _wlasciciel(rzeczywisty), rodzaj))

    u = k.ustawienia
    dodaj(str(u.katalog_danych_asystenta / "konfiguracja"), u.asystent.uzytkownik, "asystent")
    for wzor in u.konfiguracje_claude:
        for katalog in sorted(glob.glob(wzor))[:MAKS_KORZENI_Z_WZORCA]:
            dodaj(katalog, None, "aplikacja")
    for konto, dom in _konta_systemu():
        if dom not in ("", "/") and dom.startswith("/"):
            dodaj(os.path.join(dom, ".claude"), konto, "dom")
    for p in _procesy_claude(k, tabela):
        konfiguracja = procesy.zmienne_procesu(k, p).get("CLAUDE_CONFIG_DIR")
        if konfiguracja and konfiguracja.startswith("/"):
            dodaj(konfiguracja, p.uzytkownik, "proces")
    return sorted(wynik.values(), key=lambda r: (r.konto, r.katalog))


def _wczytaj_json(sciezka: str) -> dict[str, Any]:
    if not _plik_bez_dowiazania(sciezka):
        return {}
    try:
        with open(sciezka, encoding="utf-8") as plik:
            dane = json.load(plik)
    except (OSError, ValueError):
        return {}
    return dane if isinstance(dane, dict) else {}


def _wpisy(katalog: str, limit: int) -> list[os.DirEntry[str]]:
    try:
        with os.scandir(katalog) as iterator:
            wpisy = []
            for wpis in iterator:
                wpisy.append(wpis)
                if len(wpisy) >= limit:
                    break
            return sorted(wpisy, key=lambda w: w.name)
    except OSError:
        return []


def domy_kont(konta: list[tuple[str, str]]) -> dict[str, str]:
    """Ścieżki rzeczywiste katalogów chronionych → konto: domy z `getent passwd` i katalogi asystentów w katalogach grup tożsamości
    (`danaco-code-cli/danaco-lex` bez wpisu w passwd); wszystkie zakłada i kontroluje danaco-account."""
    domy: dict[str, str] = {}
    for konto, dom in konta:
        if dom.startswith("/") and dom != "/" and os.path.isdir(dom):
            domy.setdefault(os.path.realpath(dom), konto)
    for grupa in sorted({os.path.dirname(d) for d in domy if os.path.basename(os.path.dirname(d)) in GRUPY_TOZSAMOSCI}):
        for wpis in _wpisy(grupa, MAKS_SESJI):
            if wpis.is_dir(follow_symlinks=False) and WZOR_KONTA.fullmatch(wpis.name):
                domy.setdefault(os.path.realpath(wpis.path), wpis.name)
    return domy


def powod_ochrony(sciezka: str, domy: dict[str, str]) -> str | None:
    """Dlaczego wpisu nie wolno usunąć jako części sesji: to katalog grupy tożsamości albo dom konta (katalog asystentów), zawiera taki
    katalog albo leży bezpośrednio w nim (`klucze`, `sessions`, `node_modules` domu). Sprawdzane po ścieżce rzeczywistej."""
    rzeczywista = os.path.realpath(sciezka)
    if os.path.basename(rzeczywista) in GRUPY_TOZSAMOSCI:
        return f"{sciezka} to katalog grupy tożsamości (zarządza nim danaco-account), a nie sesja."
    # Drzewo sesji (`sessions/`, `sessions/<projekt>/`, `sessions/<projekt>/<asystent>/`, dawne `sessions/<konto>/`) zostaje: do kosza idą
    # wyłącznie katalogi pojedynczych sesji w nim, żeby kolejne sesje miały gdzie się zapisać.
    czlony = rzeczywista.split("/")
    if KATALOG_SESJI_KONTA in czlony[-3:] and not WZOR_NAZWY_SESJI.fullmatch(czlony[-1]):
        return f"{sciezka} to katalog drzewa sesji (sessions/ albo jego podkatalog projektu), a nie pojedyncza sesja."
    for dom, konto in domy.items():
        if rzeczywista == dom:
            return f"{sciezka} to katalog domowy konta {konto} (zarządza nim danaco-account), a nie sesja."
        if dom.startswith(rzeczywista.rstrip("/") + "/"):
            return f"{sciezka} zawiera katalog domowy konta {konto}, więc nie jest sesją."
        if os.path.dirname(rzeczywista) == dom:
            return f"{sciezka} leży bezpośrednio w katalogu domowym konta {konto} (konfiguracja konta), a nie w katalogu sesji."
    return None


def powod_odrzucenia_katalogu(sciezka: str, domy: dict[str, str]) -> str | None:
    """Katalog sesji ma nazwę nadaną przez hook sesji i nie jest katalogiem chronionym."""
    if not WZOR_NAZWY_SESJI.fullmatch(os.path.basename(sciezka)):
        return f"{sciezka} nie ma nazwy katalogu sesji (<RRRR-MM-DD>-<identyfikator>), więc nie jest sesją."
    return powod_ochrony(sciezka, domy)


def _katalogi_sesji(u: Ustawienia, domy: dict[str, str]) -> tuple[list[Sesja], list[dict[str, str]]]:
    """Katalogi sesji z dawnego wspólnego katalogu `<sesje>/<konto>/<data>-<id>/` i z domów kont
    `<dom>/sessions/<projekt>/[<asystent>/]<data>-<id>/` (jak `katalogi_sesji` hooka sesji; podagenci leżą w katalogu rodzica).
    Drugi wynik to katalogi odrzucone z powodem (pokazuje je tryb próbny)."""
    wynik: list[Sesja] = []
    odrzucone: list[dict[str, str]] = []
    widziane: set[str] = set()

    def dodaj(katalog: os.DirEntry[str], konto: str) -> None:
        powod = powod_odrzucenia_katalogu(katalog.path, domy)
        if powod:
            odrzucone.append({"sciezka": katalog.path, "konto": konto, "powod": powod})
            return
        rzeczywista = os.path.realpath(katalog.path)
        if rzeczywista in widziane:
            return
        widziane.add(rzeczywista)
        dane = _wczytaj_json(os.path.join(katalog.path, "sesja.json"))
        identyfikator = dane.get("session_id") if isinstance(dane.get("session_id"), str) and WZOR_UUID.fullmatch(dane["session_id"]) else None
        wynik.append(Sesja(identyfikator or f"{konto}/{katalog.name}", konto, identyfikator, katalog.path, dane,
                           rodzic_sesji=os.path.dirname(rzeczywista)))

    for konto in _wpisy(str(u.sesje), MAKS_SESJI):
        if not konto.is_dir(follow_symlinks=False) or not WZOR_KONTA.fullmatch(konto.name):
            continue
        for katalog in _wpisy(konto.path, MAKS_SESJI):
            if katalog.is_dir(follow_symlinks=False):
                dodaj(katalog, konto.name)
    for dom, konto in sorted(domy.items()):
        for projekt in _wpisy(os.path.join(dom, KATALOG_SESJI_KONTA), MAKS_SESJI):
            if not projekt.is_dir(follow_symlinks=False) or not WZOR_KATALOGU_SESJI.fullmatch(projekt.name):
                continue
            for wpis in _wpisy(projekt.path, MAKS_SESJI):
                if not wpis.is_dir(follow_symlinks=False):
                    continue
                if WZOR_NAZWY_SESJI.fullmatch(wpis.name):
                    dodaj(wpis, konto)
                elif WZOR_KATALOGU_SESJI.fullmatch(wpis.name):
                    for katalog in _wpisy(wpis.path, MAKS_SESJI):
                        if katalog.is_dir(follow_symlinks=False) and WZOR_NAZWY_SESJI.fullmatch(katalog.name):
                            dodaj(katalog, konto)
    return wynik, odrzucone


def _transkrypty(korzen: Korzen) -> Iterator[tuple[str, str]]:
    """Pary (identyfikator, ścieżka) transkryptów sesji z `projects/*/<identyfikator>.jsonl`; transkrypty podagentów leżą głębiej."""
    for projekt in _wpisy(os.path.join(korzen.katalog, "projects"), MAKS_PROJEKTOW_W_KORZENIU):
        if not projekt.is_dir(follow_symlinks=False):
            continue
        for plik in _wpisy(projekt.path, MAKS_PLIKOW_W_PROJEKCIE):
            identyfikator = plik.name.removesuffix(".jsonl")
            if plik.name.endswith(".jsonl") and WZOR_UUID.fullmatch(identyfikator) and plik.is_file(follow_symlinks=False):
                yield identyfikator, plik.path


def zbierz_sesje(k: Kontekst, tabela: list[Proces] | None = None) -> tuple[list[Sesja], list[Korzen]]:
    """Sesje zapisane: katalog sesji i transkrypty o tym samym identyfikatorze to jedna sesja."""
    sesje_, korzenie, _ = _zbierz(k, domy_kont(_konta_systemu()), tabela)
    return sesje_, korzenie


def _zbierz(k: Kontekst, domy: dict[str, str], tabela: list[Proces] | None) -> tuple[list[Sesja], list[Korzen], list[dict[str, str]]]:
    katalogi, odrzucone = _katalogi_sesji(k.ustawienia, domy)
    po_kluczu: dict[str, Sesja] = {}
    for s in katalogi:
        po_kluczu.setdefault(s.klucz, s)
    korzenie = korzenie_konfiguracji(k, tabela)
    for korzen in korzenie:
        for identyfikator, sciezka in _transkrypty(korzen):
            sesja = po_kluczu.get(identyfikator)
            if sesja is None:
                if len(po_kluczu) >= MAKS_SESJI:
                    continue
                sesja = po_kluczu[identyfikator] = Sesja(identyfikator, korzen.konto, identyfikator)
            sesja.korzen = sesja.korzen or korzen
            if korzen not in sesja.korzenie:
                sesja.korzenie.append(korzen)
            sesja.transkrypty.append(sciezka)
            obok = sciezka.removesuffix(".jsonl")
            if _katalog_bez_dowiazania(obok):
                sesja.katalogi_transkryptow.append(obok)
    return list(po_kluczu.values()), korzenie, odrzucone


def klucz_sesji(wartosc: Any) -> str:
    """Klucz sesji z żądania: identyfikator sesji albo `konto/katalog` katalogu sesji bez identyfikatora."""
    if isinstance(wartosc, str) and WZOR_UUID.fullmatch(wartosc):
        return wartosc
    if isinstance(wartosc, str) and wartosc.count("/") == 1:
        konto, katalog = wartosc.split("/")
        if WZOR_KONTA.fullmatch(konto) and WZOR_NAZWY_SESJI.fullmatch(katalog):
            return wartosc
    raise BladAkcji("zle-zadanie", "Sesję trzeba wskazać identyfikatorem albo katalogiem sesji (konto/katalog).")


def znajdz(k: Kontekst, klucz: str) -> Sesja:
    sesja = next((s for s in zbierz_sesje(k)[0] if s.klucz == klucz), None)
    if sesja is None:
        raise BladAkcji("cel-zmienil-sie", "Tej sesji nie ma już na serwerze. Odśwież listę sesji.")
    return sesja


# --- opis sesji z plików -----------------------------------------------------------------------------------------------


def _wiersze_json(dane: bytes, od_poczatku: bool) -> Iterator[dict[str, Any]]:
    wiersze = dane.split(b"\n")
    if not od_poczatku:
        wiersze = wiersze[1:]
    for wiersz in wiersze:
        if not wiersz.strip():
            continue
        try:
            rekord = json.loads(wiersz)
        except ValueError:
            continue
        if isinstance(rekord, dict):
            yield rekord


def tekst_pytania(rekord: dict[str, Any]) -> str | None:
    """Treść pytania użytkownika z rekordu transkryptu (bez wpisów technicznych, wyników narzędzi i podagentów)."""
    if rekord.get("type") != "user" or rekord.get("isMeta") or rekord.get("isSidechain"):
        return None
    tresc = (rekord.get("message") or {}).get("content") if isinstance(rekord.get("message"), dict) else None
    if isinstance(tresc, list):
        teksty = [c["text"] for c in tresc if isinstance(c, dict) and c.get("type") == "text" and isinstance(c.get("text"), str)]
        tresc = "\n".join(teksty) if teksty else None
    if not isinstance(tresc, str) or not tresc.strip() or tresc.lstrip().startswith("<"):
        return None
    return tresc


def _czytaj_metadane(sciezka: str, rozmiar: int) -> dict[str, Any]:
    wynik: dict[str, Any] = {"cwd": None, "wejscie": None, "wersja": None, "pierwsze_pytanie": None, "tytul": None, "poczatek": None, "koniec": None, "przerwanie": None}
    with open(sciezka, "rb") as plik:
        poczatek = plik.read(ODCZYT_KRANCA_B)
        if rozmiar > 2 * ODCZYT_KRANCA_B:
            plik.seek(rozmiar - ODCZYT_KRANCA_B)
            koniec, caly = plik.read(ODCZYT_KRANCA_B), False
        else:
            koniec, caly = poczatek + plik.read(), True
    for rekord in _wiersze_json(poczatek, True):
        for pole, klucz in (("cwd", "cwd"), ("wejscie", "entrypoint"), ("wersja", "version"), ("poczatek", "timestamp")):
            if wynik[pole] is None and isinstance(rekord.get(klucz), str):
                wynik[pole] = rekord[klucz]
        if wynik["pierwsze_pytanie"] is None:
            # Pytanie służy tylko za tytuł (do `MAKS_TYTUL` znaków), a wynik zostaje w pamięci dla tysięcy transkryptów, więc długi pierwszy wpis nie jest trzymany w całości.
            pytanie = tekst_pytania(rekord)
            wynik["pierwsze_pytanie"] = pytanie[:MAKS_PYTANIA_W_PAMIECI] if pytanie else pytanie
    for rekord in _wiersze_json(koniec, caly):
        if rekord.get("type") == "custom-title" and isinstance(rekord.get("customTitle"), str) and rekord["customTitle"].strip():
            wynik["tytul"] = rekord["customTitle"]
        if isinstance(rekord.get("timestamp"), str):
            wynik["koniec"] = rekord["timestamp"]
        if rekord.get("type") == "assistant" and not rekord.get("isSidechain"):
            wynik["przerwanie"] = przerwanie_rekordu(rekord)
    return wynik


def przerwanie_rekordu(rekord: dict[str, Any]) -> dict[str, Any] | None:
    """Ostatnia odpowiedź rozmowy jako błąd interfejsu modelu: limit konta (429 albo komunikat o limicie), odrzucone uwierzytelnienie
    (401/403) albo inny błąd. Sesja z takim końcem urwała się nie z woli użytkownika i można ją wznowić albo przejąć innym kontem."""
    if not rekord.get("isApiErrorMessage"):
        return None
    status = rekord.get("apiErrorStatus") if isinstance(rekord.get("apiErrorStatus"), int) else None
    kod = rekord.get("apiErrorCode") if isinstance(rekord.get("apiErrorCode"), str) else None
    tekst = json.dumps(rekord.get("message"), ensure_ascii=False)[:2000].lower()
    if status == 429 or any(w in tekst for w in ("usage limit", "rate limit", "session limit", "weekly limit", "limit reached")):
        rodzaj = "limit"
    elif status in (401, 403):
        rodzaj = "uwierzytelnienie"
    else:
        rodzaj = "blad-api"
    return {"rodzaj": rodzaj, "status": status, "kod": oczysc_tekst(kod, 80) if kod else None,
            "czas": rekord.get("timestamp") if isinstance(rekord.get("timestamp"), str) else None}


def metadane_transkryptu(sciezka: str) -> dict[str, Any]:
    """Katalog roboczy, wejście (aplikacja, terminal), pierwsze pytanie, tytuł i czasy z początku i końca transkryptu; pamiętane do zmiany pliku."""
    try:
        st = os.stat(sciezka)
    except OSError:
        return {}
    klucz = (sciezka, st.st_mtime_ns, st.st_size)
    with _blokada_pamieci:
        if klucz in _pamiec_transkryptow:
            _pamiec_transkryptow.move_to_end(klucz)
            return _pamiec_transkryptow[klucz]
    try:
        wynik = _czytaj_metadane(sciezka, st.st_size)
    except OSError:
        return {}
    wynik["zmieniono"] = st.st_mtime
    with _blokada_pamieci:
        _pamiec_transkryptow[klucz] = wynik
        while len(_pamiec_transkryptow) > MAKS_PAMIECI_TRANSKRYPTOW:
            _pamiec_transkryptow.popitem(last=False)
    return wynik


def _rozmiar(sciezki: list[str]) -> tuple[int, bool]:
    """Suma rozmiarów plików (twarde dowiązania liczone raz) i czy policzono wszystko w limicie wpisów."""
    widziane: set[tuple[int, int]] = set()
    razem, wpisy = 0, 0

    def dolicz(st: os.stat_result) -> None:
        nonlocal razem
        if stat.S_ISREG(st.st_mode) and (st.st_dev, st.st_ino) not in widziane:
            widziane.add((st.st_dev, st.st_ino))
            razem += st.st_size

    for sciezka in sciezki:
        try:
            st = os.lstat(sciezka)
        except OSError:
            continue
        if not stat.S_ISDIR(st.st_mode):
            dolicz(st)
            continue
        for katalog, _, pliki in os.walk(sciezka, onerror=lambda _blad: None):
            for nazwa in pliki:
                wpisy += 1
                if wpisy > MAKS_WPISOW_ROZMIARU:
                    return razem, False
                try:
                    dolicz(os.lstat(os.path.join(katalog, nazwa)))
                except OSError:
                    continue
    return razem, True


def _readme(sesja: Sesja) -> str | None:
    if not sesja.katalog_sesji:
        return None
    sciezka = os.path.join(sesja.katalog_sesji, "README.md")
    if not _plik_bez_dowiazania(sciezka):
        return None
    try:
        with open(sciezka, encoding="utf-8", errors="replace") as plik:
            return plik.read(MAKS_README_B)
    except OSError:
        return None


def _czasy_plikow(sesja: Sesja) -> list[float]:
    sciezki = [*sesja.transkrypty]
    if sesja.katalog_sesji:
        sciezki += [sesja.katalog_sesji, *(os.path.join(sesja.katalog_sesji, n) for n in NAZWY_PLIKOW_SESJI)]
    czasy = []
    for sciezka in sciezki:
        try:
            czasy.append(os.lstat(sciezka).st_mtime)
        except OSError:
            continue
    return czasy


def _kategoria(sesja: Sesja, wejscie: str | None) -> tuple[str, str | None]:
    rodzaj = sesja.korzen.rodzaj if sesja.korzen else None
    if rodzaj == "asystent":
        return "asystent", None
    if rodzaj == "aplikacja" or (rodzaj == "proces" and projekt_z_katalogu(sesja.korzen.katalog if sesja.korzen else None)):
        return "aplikacja", sesje.miejsce_aplikacji(sesja.korzen.katalog if sesja.korzen else None)
    return WEJSCIA_APLIKACJI.get(wejscie or "", "inne"), None


def _jedna_linia(tekst: str | None, maks: int) -> str | None:
    return oczysc_tekst(tekst.replace("`", ""), maks) or None if tekst else None


def opisz(sesja: Sesja) -> dict[str, Any]:
    """Wpis listy sesji dla strony: tytuł, cel i stan z README (bez znaczników szablonu), projekt, czasy, rozmiar, ścieżki."""
    metadane = [m for m in (metadane_transkryptu(s) for s in sesja.transkrypty) if m]
    najnowsze = max(metadane, key=lambda m: m.get("zmieniono") or 0.0, default={})
    readme = _readme(sesja)
    cel_sekcji = sesje.tekst_sekcji(readme, "Cel") if readme else None
    stan_sekcji = sesje.tekst_sekcji(readme, "Stan") if readme else None
    cel = _jedna_linia(cel_sekcji.splitlines()[0] if cel_sekcji else None, MAKS_CEL)
    nazwa = sesja.dane_sesji.get("nazwa") if isinstance(sesja.dane_sesji.get("nazwa"), str) else None
    pytanie = next((m["pierwsze_pytanie"] for m in metadane if m.get("pierwsze_pytanie")), None)
    tytul, zrodlo = None, "brak"
    for kandydat, nazwa_zrodla in ((najnowsze.get("tytul"), "tytul"), (nazwa, "nazwa"), (cel, "cel"), (pytanie, "pytanie")):
        tytul = _jedna_linia(kandydat, MAKS_TYTUL)
        if tytul:
            zrodlo = nazwa_zrodla
            break
    cwd = sesja.dane_sesji.get("cwd") if isinstance(sesja.dane_sesji.get("cwd"), str) else next((m["cwd"] for m in metadane if m.get("cwd")), None)
    wejscie = next((m["wejscie"] for m in metadane if m.get("wejscie")), None)
    kategoria, miejsce = _kategoria(sesja, wejscie)
    czasy = _czasy_plikow(sesja)
    utworzono = sesje._czas_sesji(sesja.dane_sesji.get("utworzono"))
    poczatki = sorted(m["poczatek"] for m in metadane if isinstance(m.get("poczatek"), str))
    rozmiar, pelny = _rozmiar(sesja.sciezki)
    stan_zapisu = sesja.dane_sesji.get("stan")
    return {
        "klucz": sesja.klucz,
        "identyfikator": sesja.identyfikator,
        "konto": sesja.konto,
        "tytul": tytul,
        "tytul_zrodlo": zrodlo,
        "cel": cel,
        "stan_opis": oczysc_tekst(" ".join(stan_sekcji.splitlines()), MAKS_STAN) if stan_sekcji else None,
        "kategoria": kategoria,
        "miejsce": miejsce,
        "wejscie": wejscie,
        "wersja": najnowsze.get("wersja"),
        "katalog_sesji": sesja.katalog_sesji,
        "katalog_projektu": cwd,
        "projekt": projekt_z_katalogu(cwd),
        "konfiguracja": sesja.korzen.katalog if sesja.korzen else None,
        "transkrypty": sesja.transkrypty,
        "katalogi_transkryptow": sesja.katalogi_transkryptow,
        "utworzono": iso(utworzono) if utworzono is not None else (poczatki[0] if poczatki else None),
        "ostatnia_aktywnosc": iso(max(czasy)) if czasy else None,
        "rozmiar_b": rozmiar,
        "rozmiar_pelny": pelny,
        "zapis_aktywnej": isinstance(stan_zapisu, str) and stan_zapisu.startswith("aktywna"),
        "przerwanie": najnowsze.get("przerwanie"),
    }


def odczytaj_liste(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    if parametry:
        raise BladAkcji("zle-zadanie", "Lista sesji nie przyjmuje parametrów.")
    lista, korzenie = zbierz_sesje(k)
    opisy = sorted((opisz(s) for s in lista), key=lambda o: o["ostatnia_aktywnosc"] or "", reverse=True)
    konta: dict[str, dict[str, Any]] = {}
    for o in opisy:
        wpis = konta.setdefault(o["konto"], {"konto": o["konto"], "sesje": 0, "rozmiar_b": 0, "ostatnia_aktywnosc": None})
        wpis["sesje"] += 1
        wpis["rozmiar_b"] += o["rozmiar_b"]
        wpis["ostatnia_aktywnosc"] = max(filter(None, (wpis["ostatnia_aktywnosc"], o["ostatnia_aktywnosc"])), default=None)
    return {
        "serwer": k.ustawienia.serwer,
        "zebrano": iso(time.time()),
        "sesje": opisy,
        "konta": sorted(konta.values(), key=lambda w: w["konto"]),
        "korzenie": [{"katalog": r.katalog, "konto": r.konto, "rodzaj": r.rodzaj} for r in korzenie],
        "przyciete": len(lista) >= MAKS_SESJI,
    }


def odczytaj_opis(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """README.md katalogu sesji bez komentarzy i podpowiedzi szablonu („(cel sesji - uzupełnia agent)”), z zasłoniętymi sekretami."""
    sesja = znajdz(k, klucz_sesji((parametry or {}).get("sesja")))
    if not sesja.katalog_sesji:
        return {"klucz": sesja.klucz, "sciezka": None, "tekst": None, "przyciety": False}
    sciezka = os.path.join(sesja.katalog_sesji, "README.md")
    surowy = _readme(sesja)
    if surowy is None:
        return {"klucz": sesja.klucz, "sciezka": sciezka, "tekst": None, "przyciety": False}
    wiersze = sesje.WZOR_KOMENTARZA_HTML.sub("", surowy).split("\n")
    tekst = "\n".join(w for w in wiersze if not sesje.WZOR_PODPOWIEDZI_SZABLONU.match(w.strip()))
    tekst = re.sub(r"\n{3,}", "\n\n", tekst).strip()
    return {"klucz": sesja.klucz, "sciezka": sciezka, "tekst": maskuj_tekst(tekst) or None, "przyciety": len(surowy) >= MAKS_README_B}


# --- przebieg rozmowy --------------------------------------------------------------------------------------------------


def _tekst_bloku(tresc: Any) -> str:
    if isinstance(tresc, str):
        return tresc
    if isinstance(tresc, list):
        return "\n".join(c["text"] for c in tresc if isinstance(c, dict) and isinstance(c.get("text"), str))
    return ""


def _dlugi_tekst(tekst: str, maks: int) -> tuple[str, bool]:
    # Zasłaniam przed skróceniem: sekret przecięty granicą skrótu nie pasowałby już do wzorca i jego początek byłby widoczny.
    skrocono = len(tekst) > maks
    return maskuj_tekst(tekst[:maks + ZAPAS_MASKOWANIA])[:maks].strip() + ("…" if skrocono else ""), skrocono


def _opis_wywolania(wejscie: Any) -> str:
    if isinstance(wejscie, dict):
        for pole in POLA_OPISU_NARZEDZIA:
            if isinstance(wejscie.get(pole), str) and wejscie[pole].strip():
                return oczysc_tekst(wejscie[pole], MAKS_OPIS_NARZEDZIA)
        return oczysc_tekst(", ".join(str(k) for k in wejscie), MAKS_OPIS_NARZEDZIA)
    return ""


def wpisy_rekordu(rekord: dict[str, Any]) -> list[dict[str, Any]]:
    """Wpisy przebiegu z jednego rekordu transkryptu: pytanie, odpowiedź, wywołanie narzędzia (skrótowo), wynik narzędzia, zdarzenie."""
    typ = rekord.get("type")
    wspolne = {"czas": rekord["timestamp"] if isinstance(rekord.get("timestamp"), str) and len(rekord["timestamp"]) <= 40 else None, "podagent": bool(rekord.get("isSidechain"))}
    wiadomosc = rekord.get("message") if isinstance(rekord.get("message"), dict) else {}
    tresc = wiadomosc.get("content")
    wynik: list[dict[str, Any]] = []
    if typ == "user" and not rekord.get("isMeta"):
        if isinstance(tresc, str):
            tresc = [{"type": "text", "text": tresc}]
        for blok in tresc if isinstance(tresc, list) else []:
            if not isinstance(blok, dict):
                continue
            if blok.get("type") == "text" and isinstance(blok.get("text"), str) and blok["text"].strip():
                if blok["text"].lstrip().startswith("<"):
                    wynik.append({**wspolne, "rola": "zdarzenie", "tekst": oczysc_tekst(blok["text"], MAKS_ZDARZENIE), "skrocono": len(blok["text"]) > MAKS_ZDARZENIE})
                else:
                    tekst, skrocono = _dlugi_tekst(blok["text"], MAKS_TEKST_WPISU)
                    wynik.append({**wspolne, "rola": "pytanie", "tekst": tekst, "skrocono": skrocono})
            elif blok.get("type") == "tool_result":
                surowy = _tekst_bloku(blok.get("content"))
                tekst, skrocono = _dlugi_tekst(surowy, MAKS_WYNIK_NARZEDZIA)
                wynik.append({**wspolne, "rola": "wynik", "tekst": tekst, "skrocono": skrocono, "blad": bool(blok.get("is_error"))})
            elif blok.get("type") == "image":
                wynik.append({**wspolne, "rola": "zdarzenie", "tekst": "Załączony obraz.", "skrocono": False})
    elif typ == "assistant":
        for blok in tresc if isinstance(tresc, list) else []:
            if not isinstance(blok, dict):
                continue
            if blok.get("type") == "text" and isinstance(blok.get("text"), str) and blok["text"].strip():
                tekst, skrocono = _dlugi_tekst(blok["text"], MAKS_TEKST_WPISU)
                wynik.append({**wspolne, "rola": "odpowiedz", "tekst": tekst, "skrocono": skrocono})
            elif blok.get("type") == "tool_use":
                nazwa = oczysc_tekst(str(blok.get("name") or "narzędzie"), 80)
                wynik.append({**wspolne, "rola": "narzedzie", "nazwa": nazwa, "tekst": _opis_wywolania(blok.get("input")), "skrocono": False})
    elif typ == "system" and rekord.get("subtype") == "compact_boundary":
        wynik.append({**wspolne, "rola": "zdarzenie", "tekst": "Rozmowa została streszczona, żeby zmieścić się w pamięci modelu.", "skrocono": False})
    return wynik


def _pominiety(czas: str | None = None) -> dict[str, Any]:
    return {"czas": czas, "podagent": False, "rola": "zdarzenie", "tekst": f"Pominięto bardzo duży wpis (ponad {bajty_tekst(MAKS_OKNO_B)}).", "skrocono": False}


def _strona_dalej(plik: Any, od: int, rozmiar: int) -> tuple[list[dict[str, Any]], int, int]:
    if od > 0:
        plik.seek(od - 1)
        if plik.read(1) != b"\n":
            plik.readline()
    poczatek = plik.tell()
    wpisy: list[dict[str, Any]] = []
    przeczytano = 0
    while len(wpisy) < WPISY_NA_STRONE and przeczytano < MAKS_OKNO_B and plik.tell() < rozmiar:
        wiersz = plik.readline(MAKS_OKNO_B)
        if not wiersz:
            break
        przeczytano += len(wiersz)
        if not wiersz.endswith(b"\n") and plik.tell() < rozmiar:
            while (reszta := plik.readline(MAKS_OKNO_B)) and not reszta.endswith(b"\n"):
                continue
            wpisy.append(_pominiety())
            continue
        try:
            rekord = json.loads(wiersz)
        except ValueError:
            continue
        if isinstance(rekord, dict):
            wpisy.extend(wpisy_rekordu(rekord))
    return wpisy, poczatek, plik.tell()


def _strona_wstecz(plik: Any, do: int) -> tuple[list[dict[str, Any]], int, int]:
    start = max(0, do - MAKS_OKNO_B)
    plik.seek(start)
    dane = plik.read(do - start)
    przesuniecie = start
    if start > 0:
        nowa_linia = dane.find(b"\n")
        if nowa_linia < 0:
            return [_pominiety()], start, do
        przesuniecie += nowa_linia + 1
        dane = dane[nowa_linia + 1:]
    pierwsza = przesuniecie
    wiersze: list[tuple[int, list[dict[str, Any]]]] = []
    for wiersz in dane.split(b"\n"):
        pozycja = przesuniecie
        przesuniecie += len(wiersz) + 1
        if not wiersz.strip():
            continue
        try:
            rekord = json.loads(wiersz)
        except ValueError:
            continue
        if isinstance(rekord, dict) and (wpisy := wpisy_rekordu(rekord)):
            wiersze.append((pozycja, wpisy))
    zebrane: list[dict[str, Any]] = []
    poczatek = pierwsza
    pelna = False
    for pozycja, wpisy in reversed(wiersze):
        if len(zebrane) >= WPISY_NA_STRONE:
            pelna = True
            break
        zebrane[:0] = wpisy
        poczatek = pozycja
    # Przed pierwszym pokazanym wpisem okna zaczynającego się od początku pliku są tylko rekordy techniczne: strona sięga początku.
    return zebrane, 0 if start == 0 and not pelna else poczatek, do


def _transkrypt_do_czytania(sesja: Sesja, numer: Any) -> str:
    kandydaci = sorted(sesja.transkrypty, key=lambda s: os.path.getmtime(s) if os.path.exists(s) else 0.0, reverse=True)
    if not kandydaci and sesja.katalog_sesji and _plik_bez_dowiazania(os.path.join(sesja.katalog_sesji, "transkrypt.jsonl")):
        kandydaci = [os.path.join(sesja.katalog_sesji, "transkrypt.jsonl")]
    if not kandydaci:
        raise BladAkcji("nie-ma", "Ta sesja nie ma zapisanego przebiegu rozmowy.")
    if isinstance(numer, bool) or not isinstance(numer, int) or not 0 <= numer < len(kandydaci):
        raise BladAkcji("zle-zadanie", "Niepoprawny numer transkryptu.")
    return kandydaci[numer]


def odczytaj_przebieg(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    """Strona przebiegu rozmowy: od pozycji `od` dalej albo wstecz (bez `od` wstecz: najnowsze wpisy)."""
    p = parametry or {}
    sesja = znajdz(k, klucz_sesji(p.get("sesja")))
    od, kierunek = p.get("od"), p.get("kierunek", "dalej")
    if kierunek not in ("dalej", "wstecz"):
        raise BladAkcji("zle-zadanie", "Kierunek musi być „dalej” albo „wstecz”.")
    if od is not None and (isinstance(od, bool) or not isinstance(od, int) or od < 0):
        raise BladAkcji("zle-zadanie", "Pozycja w przebiegu musi być liczbą nieujemną.")
    sciezka = _transkrypt_do_czytania(sesja, p.get("transkrypt", 0))
    if not _plik_bez_dowiazania(sciezka):
        raise BladAkcji("cel-zmienil-sie", "Transkryptu tej sesji już nie ma. Odśwież listę sesji.")
    try:
        with open(sciezka, "rb") as plik:
            rozmiar = os.fstat(plik.fileno()).st_size
            pozycja = min(od if od is not None else (rozmiar if kierunek == "wstecz" else 0), rozmiar)
            # Fragment bez wpisów do pokazania (same rekordy techniczne) nie kończy strony: czytam dalej, najwyżej kilka okien.
            granica: int | None = None
            for _ in range(MAKS_OKIEN_NA_STRONE):
                if kierunek == "wstecz":
                    wpisy, poczatek, koniec = _strona_wstecz(plik, pozycja)
                    granica = koniec if granica is None else granica
                    if wpisy or poczatek == 0:
                        break
                    pozycja = poczatek
                else:
                    wpisy, poczatek, koniec = _strona_dalej(plik, pozycja, rozmiar)
                    granica = poczatek if granica is None else granica
                    if wpisy or koniec >= rozmiar:
                        break
                    pozycja = koniec
            if kierunek == "wstecz":
                koniec = granica if granica is not None else koniec
            else:
                poczatek = granica if granica is not None else poczatek
    except OSError as blad:
        raise BladAkcji("blad-wykonania", "Nie udało się odczytać transkryptu sesji.") from blad
    return {
        "klucz": sesja.klucz, "sciezka": sciezka, "transkrypty": len(sesja.transkrypty) or 1, "rozmiar_b": rozmiar,
        "wpisy": wpisy, "poczatek": poczatek, "koniec": koniec, "jest_wczesniej": poczatek > 0, "jest_dalej": koniec < rozmiar,
    }


# --- akcje: usunięcie sesji do kosza i zakończenie procesu sesji ----------------------------------------------------------


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == USUN:
        if not isinstance(cel, dict) or set(cel) != {"sesja"}:
            raise BladAkcji("zle-zadanie", "Sesję trzeba wskazać kluczem (sesja).")
        return {"sesja": klucz_sesji(cel["sesja"])}
    if not isinstance(cel, dict) or set(cel) != {"pid", "start"}:
        raise BladAkcji("zle-zadanie", "Proces sesji trzeba wskazać numerem (pid) i czasem startu (start).")
    pid, start = cel["pid"], cel["start"]
    if isinstance(pid, bool) or not isinstance(pid, int) or not 1 <= pid <= 4194304:
        raise BladAkcji("zle-zadanie", "Numer procesu jest niepoprawny.")
    if not isinstance(start, str) or not (start.isascii() and start.isdigit()) or len(start) > 20:
        raise BladAkcji("zle-zadanie", "Czas startu procesu jest niepoprawny.")
    return {"pid": pid, "start": start}


def zasady_kosza(ustawienia: Ustawienia) -> eksplorator.ZasadyKosza:
    """Reguły nakładki rm razem z tożsamościami koszy: bez nich usuwanie z katalogu, który mogą zmieniać inne konta, nie sprawdzi,
    czy wpis naprawdę trafił do kosza."""
    return kosz_wpisy.zasady_serwera(ustawienia.rm_kosz, ustawienia.kosz)


def _w_korzeniach(sciezka: str, sesja: Sesja, ustawienia: Ustawienia, rodzic: str | None = None) -> bool:
    """Katalog sesji leży bezpośrednio w katalogu, w którym go odnaleziono (dawny katalog sesji konta albo katalog projektu w `sessions`
    domu konta), a transkrypt i jego katalog — w katalogu projektu w `projects` jednego z katalogów konfiguracji, w których znaleziono
    sesję (sprawdzane po ścieżce rzeczywistej katalogu nadrzędnego; przy usuwaniu to ścieżka otwartego katalogu `rodzic`, żeby
    sprawdzenie dotyczyło tego samego katalogu, na którym idzie operacja; podmiana członu na dowiązanie po planie zmienia tę ścieżkę)."""
    rodzic = rodzic or os.path.realpath(os.path.dirname(sciezka))
    if sciezka == sesja.katalog_sesji:
        return sesja.rodzic_sesji is not None and rodzic == sesja.rodzic_sesji
    return any(os.path.dirname(rodzic) == os.path.join(r.katalog, "projects") for r in sesja.korzenie)


def powod_odmowy_sciezki(sciezka: str, sesja: Sesja, domy: dict[str, str]) -> str | None:
    """Ostatnia zapora przed koszem niezależna od tego, skąd wzięła się sesja: katalog sesji musi mieć nazwę katalogu sesji, a żadna ścieżka
    nie może być domem konta, katalogiem grupy tożsamości ani wpisem leżącym bezpośrednio w domu konta."""
    if sciezka == sesja.katalog_sesji:
        return powod_odrzucenia_katalogu(sciezka, domy)
    return powod_ochrony(sciezka, domy)


def _zywe_sesje(k: Kontekst, tabela: list[Proces] | None = None) -> dict[Any, dict[str, Any]]:
    tabela = procesy.odczytaj_tabele(k, z_pamiecia=False) if tabela is None else tabela
    return porzadek.Sesje(k, porzadek.Drzewo.z_tabeli(tabela)).zywe


def powod_aktywnosci(k: Kontekst, sesja: Sesja, zywe: dict[Any, dict[str, Any]] | None = None) -> str | None:
    """Dlaczego sesji nie wolno teraz usunąć: działa jej proces Claude albo przed chwilą coś zapisała."""
    zywe = _zywe_sesje(k) if zywe is None else zywe
    for opis in zywe.values():
        if (sesja.identyfikator and opis["id"] == sesja.identyfikator) or (sesja.katalog_sesji and opis["katalog"] == sesja.katalog_sesji):
            return f"Sesja działa (proces Claude PID {opis['pid']}). Najpierw ją zakończ, a potem usuń."
    czasy = _czasy_plikow(sesja)
    if czasy and k.teraz_unix() - max(czasy) < CISZA_PRZED_USUNIECIEM_S:
        return "Sesja zapisała coś na dysku przed chwilą, więc może jeszcze pracować. Spróbuj ponownie za kilka minut."
    return None


def _sprawdz_sciezki(sesja: Sesja, ustawienia: Ustawienia, domy: dict[str, str], kosz: eksplorator.ZasadyKosza) -> list[str]:
    sciezki = sesja.sciezki
    if not sciezki:
        raise BladAkcji("cel-zmienil-sie", "Ta sesja nie ma już plików na dysku. Odśwież listę sesji.")
    ma_kosz = kosz.program is not None and os.access(kosz.program, os.X_OK)
    for sciezka in sciezki:
        powod = powod_odmowy_sciezki(sciezka, sesja, domy)
        if powod:
            raise BladAkcji("cel-niedozwolony", f"{powod} Ta strona go nie usunie.")
        if not _w_korzeniach(sciezka, sesja, ustawienia):
            raise BladAkcji("cel-niedozwolony", f"{sciezka} leży poza katalogami sesji i konfiguracji Claude, więc ta strona go nie usunie.")
        if not (ma_kosz and kosz.do_kosza(sciezka)):
            raise BladAkcji("cel-niedozwolony", f"{sciezka} nie trafiłby do kosza na serwerze {ustawienia.serwer}, a ta strona usuwa sesje tylko do kosza.")
    return sciezki


def _plan_usuniecia(k: Kontekst, ustawienia: Ustawienia, klucz: str) -> tuple[Sesja, dict[str, Any], list[str]]:
    sesja = znajdz(k, klucz)
    powod = powod_aktywnosci(k, sesja)
    if powod:
        raise BladAkcji("cel-niedozwolony", powod)
    sciezki = _sprawdz_sciezki(sesja, ustawienia, domy_kont(_konta_systemu()), zasady_kosza(ustawienia))
    return sesja, opisz(sesja), sciezki


def proba_usuniecia(k: Kontekst) -> dict[str, Any]:
    """Tryb próbny akcji `usun-sesje-claude` dla wszystkich sesji naraz: które sesje strona pozwoliłaby usunąć i jakie ścieżki trafiłyby
    do kosza, których teraz nie (z powodem), oraz katalogi odrzucone jako niebędące sesją. Niczego nie usuwa ani nie zmienia."""
    u = k.ustawienia
    tabela = procesy.odczytaj_tabele(k, z_pamiecia=False)
    domy = domy_kont(_konta_systemu())
    lista, korzenie, odrzucone = _zbierz(k, domy, tabela)
    zywe = _zywe_sesje(k, tabela)
    kosz = zasady_kosza(u)
    do_usuniecia, zablokowane = [], []
    for sesja in sorted(lista, key=lambda s: (s.konto, s.klucz)):
        wpis = {"klucz": sesja.klucz, "konto": sesja.konto, "katalog_sesji": sesja.katalog_sesji, "sciezki": sesja.sciezki}
        try:
            powod = powod_aktywnosci(k, sesja, zywe)
            if powod:
                raise BladAkcji("cel-niedozwolony", powod)
            _sprawdz_sciezki(sesja, u, domy, kosz)
        except BladAkcji as blad:
            zablokowane.append({**wpis, "powod": blad.komunikat})
            continue
        do_usuniecia.append(wpis)
    return {
        "serwer": u.serwer, "zebrano": iso(time.time()), "katalog_sesji_ustawien": str(u.sesje),
        "chronione": [{"sciezka": d, "konto": n} for d, n in sorted(domy.items())],
        "korzenie": [{"katalog": r.katalog, "konto": r.konto, "rodzaj": r.rodzaj} for r in korzenie],
        "do_usuniecia": do_usuniecia, "zablokowane": zablokowane, "odrzucone": odrzucone,
    }


ETYKIETY_SCIEZEK = (("katalog_sesji", "Katalog sesji"), ("transkrypty", "Transkrypt"), ("katalogi_transkryptow", "Pliki transkryptu"))


def _wiersze_sciezek(opis: dict[str, Any]) -> list[tuple[str, str]]:
    wiersze = []
    for pole, etykieta in ETYKIETY_SCIEZEK:
        wartosci = opis[pole] if isinstance(opis[pole], list) else [opis[pole]]
        wiersze += [(etykieta, w) for w in wartosci if w]
    return wiersze


def _proces_sesji(k: Kontekst, pid: int, start: str) -> tuple[Proces, procesy.Ocena, dict[int, Proces]]:
    procesy.sprawdz_tozsamosc(k, pid, start)
    tabela = procesy.odczytaj_tabele(k, z_pamiecia=False)
    po_pid = {p.pid: p for p in tabela}
    proces = po_pid.get(pid)
    if proces is None or proces.start != start:
        procesy.sprawdz_tozsamosc(k, pid, start)
        raise BladAkcji("proces-zakonczony", f"Proces {pid} już nie istnieje: zakończył się sam, więc nie trzeba go kończyć. Lista procesów odświeży się teraz.")
    if not proces.claude or proces.stan == "Z":
        raise BladAkcji("cel-niedozwolony", "To nie jest działający proces sesji Claude.")
    procesy.klasyfikuj_podstawowo(k, tabela, po_pid)
    procesy.zastosuj_ostatnie_powody(k, tabela)
    k.tabela_procesow = tabela
    ocena = procesy.ocen_zakonczenie(k, proces, po_pid)
    if not ocena.dozwolone:
        raise BladAkcji("cel-niedozwolony", ocena.niemozliwe or "Tego procesu nie da się zakończyć.")
    return proces, ocena, po_pid


def _przygotuj_zakonczenie(k: Kontekst, ustawienia: Ustawienia, cel: dict[str, Any]) -> OpisAkcji:
    proces, ocena, po_pid = _proces_sesji(k, cel["pid"], cel["start"])
    w_uzyciu = bool(k.czy_sesja_aktywna(proces))
    kategoria, miejsce = sesje.kategoria_procesu(k, proces, po_pid)
    nazwa = procesy.zmienne_procesu(k, proces).get("CLAUDE_CODE_SESSION_NAME")
    opis_sesji = f"sesję Claude „{nazwa}”" if nazwa else f"sesję Claude (PID {proces.pid})"
    ostrzezenia = []
    if ocena.krytycznosc not in (None, "sesja-aktywna"):
        ostrzezenia.append(krytyczne.ostrzezenie(ocena.skutek or ""))
    if w_uzyciu:
        ostrzezenia.append(
            "Sesja jest w użyciu: w ostatnich minutach trwała w niej praca. Zakończenie przerwie bieżącą odpowiedź i polecenia, które sesja "
            "właśnie wykonuje; zmiany w plikach mogą zostać w połowie."
        )
    if projekt_z_katalogu(proces.cwd) == "diagnostyka":
        ostrzezenia.append("Sesja pracuje w projekcie programu diagnostycznego — to może być sesja koordynatora prac nad tą stroną.")
    if kategoria == "asystent":
        ostrzezenia.append("To asystent tej strony: jego bieżąca odpowiedź zostanie przerwana.")
    if kategoria == "podagent":
        ostrzezenia.append("To podagent innej sesji: sesja główna dostanie błąd zamiast jego wyniku.")
    ostrzezenia += [
        "Proces sesji dostanie prośbę o zakończenie, a jeśli nie zareaguje w ciągu 10 sekund, zostanie zakończony siłą.",
        "Rozmowa zostaje zapisana na dysku: można ją wznowić albo przejąć z innego konta. Programy uruchomione przez sesję, które zostaną, "
        "pokażą się w porządku procesów jako pozostałości.",
    ]
    rodzaj = ETYKIETY_KATEGORII[kategoria] + (f" ({miejsce})" if miejsce else "")
    szczegoly = [
        ("Proces", f"{proces.nazwa} (PID {proces.pid})"), ("Konto", proces.uzytkownik), ("Rodzaj", rodzaj),
        ("Katalog roboczy", proces.cwd or "nieznany"), ("Działa od", czas_trwania(k.teraz_unix() - proces.start_s)),
        ("Stan", "w użyciu" if w_uzyciu else "bezczynna"),
    ]
    return OpisAkcji(
        f"Zakończyć {opis_sesji} na serwerze {ustawienia.serwer}?", ostrzezenia,
        "wysokie" if w_uzyciu else "srednie",
        "przerywa pracę, która właśnie trwa w sesji." if w_uzyciu else "sesja czeka na użytkownika; zakończenie przerwie tylko jej oczekiwanie.",
        "czesciowo", "Proces się zakończy, ale rozmowa zostaje na dysku: można ją wznowić poleceniem claude --resume.", szczegoly,
        ocena.skutek if ocena.krytycznosc not in (None, "sesja-aktywna") else None,
    )


def _zakoncz(k: Kontekst, cel: dict[str, Any]) -> dict[str, Any]:
    proces, _, _ = _proces_sesji(k, cel["pid"], cel["start"])
    wynik = zakonczenie_grup.zakoncz_zestaw(k, [proces])
    nazwa = f"{proces.nazwa} (PID {proces.pid})"
    if wynik.odmowa:
        raise BladAkcji("blad-wykonania", f"System nie pozwolił zakończyć procesu sesji {nazwa}.")
    if wynik.nadal_dzialaja:
        raise BladAkcji("blad-wykonania", f"Proces sesji {nazwa} nie odpowiada nawet na zakończenie siłą (czeka na dysk lub urządzenie).")
    if wynik.silowo:
        komunikat = f"Sesja {nazwa} nie reagowała na prośbę, więc została zakończona siłą."
    elif wynik.po_prosbie:
        komunikat = f"Sesja {nazwa} została zakończona. Rozmowa zostaje zapisana na dysku."
    else:
        komunikat = f"Proces sesji {nazwa} zdążył zakończyć się sam."
    return {"komunikat": komunikat, "szczegoly": {"pid": proces.pid, "silowo": bool(wynik.silowo)}}


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    if akcja == ZAKONCZ:
        return _przygotuj_zakonczenie(k, ustawienia, cel)
    _, opis, sciezki = _plan_usuniecia(k, ustawienia, cel["sesja"])
    tytul = opis["tytul"] or "bez nazwy"
    szczegoly = [("Sesja", tytul), ("Konto", opis["konto"]), ("Identyfikator", opis["identyfikator"] or opis["klucz"]),
                 ("Ostatnia aktywność", opis["ostatnia_aktywnosc"] or "nieznana"), ("Rozmiar", bajty_tekst(opis["rozmiar_b"])), *_wiersze_sciezek(opis)]
    return OpisAkcji(
        f"Usunąć sesję „{tytul}” konta {opis['konto']} do kosza na serwerze {ustawienia.serwer}?",
        [
            f"Do kosza trafi {liczba_z_nazwa(len(sciezki), 'wpis', 'wpisy', 'wpisów')}: katalog sesji (opis, notatki robocze) i transkrypt "
            "rozmowy w katalogu konfiguracji Claude.",
            "Po usunięciu sesji nie da się wznowić ani przejąć, dopóki nie wróci z kosza.",
            "Kosz opróżnia się sam: wpisy starsze niż doba znikają przy najbliższym czyszczeniu.",
        ],
        "niskie", "sesja nie działa, a wszystko trafia do kosza, z którego można to przywrócić.",
        "tak", "Wpisy można przywrócić w eksploratorze plików (Kosz) przed najbliższym czyszczeniem kosza.", szczegoly,
    )


def _usun_do_kosza(sciezka: str, sesja: Sesja, ustawienia: Ustawienia, kosz: eksplorator.ZasadyKosza, domy: dict[str, str]) -> None:
    """Katalog nadrzędny jest otwierany raz: sprawdzenie, że leży w katalogach sesji i konfiguracji Claude, i przeniesienie wpisu do kosza
    dotyczą tego samego katalogu, więc zamiana jego członu na dowiązanie po planie nie skieruje usunięcia do cudzego katalogu."""
    with contextlib.ExitStack() as stos:
        try:
            rodzic = eksplorator.otworz_katalog(stos, os.path.dirname(sciezka))
        except eksplorator.BladPliku as blad:
            if blad.kod in ("nie-ma", "nie-katalog"):
                raise BladAkcji("cel-zmienil-sie", f"{sciezka} już nie istnieje. Odśwież listę sesji.") from blad
            raise
        if not _w_korzeniach(sciezka, sesja, ustawienia, rodzic.rzeczywista):
            raise BladAkcji("cel-zmienil-sie", f"{sciezka} leży teraz poza katalogami sesji i konfiguracji Claude, więc ta strona go nie usunie.")
        if powod := powod_ochrony(os.path.join(rodzic.rzeczywista, os.path.basename(sciezka)), domy):
            raise BladAkcji("cel-niedozwolony", f"{powod} Ta strona go nie usunie.")
        eksplorator.usun_wpis(rodzic, os.path.basename(sciezka), kosz, sciezka=sciezka)


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    if akcja == ZAKONCZ:
        return _zakoncz(k, cel)
    sesja, opis, sciezki = _plan_usuniecia(k, ustawienia, cel["sesja"])
    kosz = zasady_kosza(ustawienia)
    domy = domy_kont(_konta_systemu())
    usuniete = []
    for sciezka in sciezki:
        try:
            _usun_do_kosza(sciezka, sesja, ustawienia, kosz, domy)
        except eksplorator.BladPliku as blad:
            juz = f" Do kosza trafiły już: {', '.join(usuniete)}." if usuniete else ""
            raise BladAkcji("blad-wykonania", f"Nie udało się przenieść {sciezka} do kosza: {blad.komunikat}{juz}") from blad
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", str(blad)) from blad
        usuniete.append(sciezka)
    return {
        "komunikat": f"Sesja „{opis['tytul'] or 'bez nazwy'}” trafiła do kosza ({bajty_tekst(opis['rozmiar_b'])}). Można ją przywrócić z kosza przed jego najbliższym czyszczeniem.",
        "szczegoly": {"sciezki": usuniete, "rozmiar_b": opis["rozmiar_b"]},
    }
