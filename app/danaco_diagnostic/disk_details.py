# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Dyski na żądanie: montowania systemów plików, pomiar największych katalogów (`du`) w tle i usunięcie zmierzonego katalogu do kosza.

Pomiar katalogu bywa długi, więc działa jako osobna jednostka systemd z niskim priorytetem i limitem czasu, a wynik
zapisuje do pliku w /run. Dzięki temu zostaje także wtedy, gdy zapytanie o niego idzie do drugiego serwera przez SSH.
Usunięcie katalogu przechodzi przez te same zabezpieczenia co eksplorator plików (tylko do kosza, nie punkty montowania); katalog krytyczny dla serwera nie jest chroniony, okno potwierdzenia ostrzega.
"""

import contextlib
import fcntl
import json
import os
import re
import secrets
import stat
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from . import explorer as eksplorator, trash_entries as kosz_wpisy, critical as krytyczne
from .context import BladZrodla, Kontekst, iso
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

USUN_KATALOG = "usun-katalog"
AKCJE = (USUN_KATALOG,)
KATALOG_POMIAROW = "run/danaco-diagnostic/du"
LIMIT_POMIARU_S = 90
POPRAWKA_JEDNOSTKI_S = 15
MAKS_WIEK_PLIKU_POMIARU_S = 3600
INTERWAL_SPRZATANIA_S = 600.0
PLIK_ZAMKA = ".zamek"
MAKS_WPISOW_WYNIKU = 40
MAKS_MONTOWAN = 200
MAKS_DLUGOSC_SCIEZKI = 400
LIMIT_POLECENIA_S = 15.0
WZOR_IDENTYFIKATORA = re.compile(r"^[0-9a-f]{12}$")
KONIEC = "#koniec "
SYSTEMY_WIRTUALNE = frozenset({
    "proc", "sysfs", "cgroup", "cgroup2", "devtmpfs", "devpts", "securityfs", "debugfs", "tracefs", "configfs", "fusectl", "pstore", "bpf",
    "mqueue", "hugetlbfs", "autofs", "binfmt_misc", "efivarfs", "nsfs", "rpc_pipefs", "selinuxfs", "fuse.gvfsd-fuse",
})
PREFIKSY_POMIJANE = ("/var/lib/docker/", "/run/docker/", "/run/netns/", "/run/user/", "/run/credentials/", "/snap/")
# Katalog danych Dockera bywa przeniesiony (na serwerach Danaco leży w pamięci podręcznej serwera), więc montowania kontenerów rozpoznaje też położenie
# `…/docker/<rootfs|overlay2|volumes|containers>/…` w dowolnym miejscu.
WZOR_MONTOWANIA_KONTENERA = re.compile(r"/docker/(?:rootfs|overlay2|volumes|containers|vfs)/")


def _liczba(wartosc: Any) -> int | None:
    return wartosc if isinstance(wartosc, int) and not isinstance(wartosc, bool) else None


def _splaszcz(wezly: list[dict[str, Any]]) -> list[dict[str, Any]]:
    wynik: list[dict[str, Any]] = []
    for wezel in wezly:
        wynik.append(wezel)
        wynik += _splaszcz(wezel.get("children") or [])
    return wynik


def odczytaj_montowania(k: Kontekst, _: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        kod, tekst = k.uruchom(["findmnt", "-J", "-b", "-o", "TARGET,SOURCE,FSTYPE,OPTIONS,SIZE,USED,AVAIL,USE%"], LIMIT_POLECENIA_S)
        dane = json.loads(tekst) if kod == 0 else None
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", str(blad)) from blad
    except ValueError:
        dane = None
    if not isinstance(dane, dict):
        raise BladAkcji("blad-wykonania", "Nie udało się odczytać listy montowań (findmnt).")
    montowania, pominiete = [], 0
    for wezel in _splaszcz(dane.get("filesystems") or []):
        cel, typ = str(wezel.get("target", "")), str(wezel.get("fstype", ""))
        if cel.startswith(PREFIKSY_POMIJANE) or WZOR_MONTOWANIA_KONTENERA.search(cel):
            pominiete += 1
            continue
        opcje = str(wezel.get("options", ""))
        rozmiar = _liczba(wezel.get("size"))
        uzyte = _liczba(wezel.get("used"))
        wolne = _liczba(wezel.get("avail"))
        # Zapełnienie jak w `df` i na liście dysków: miejsce zajęte do miejsca dostępnego dla zwykłych kont (bez zapasu roota), a nie do rozmiaru całego systemu plików.
        zapelnienie = round(100 * uzyte / (uzyte + wolne), 1) if uzyte is not None and wolne is not None and uzyte + wolne > 0 else (round(100 * uzyte / rozmiar, 1) if rozmiar and uzyte is not None else None)
        montowania.append({
            "cel": cel, "zrodlo": str(wezel.get("source", "")), "typ": typ, "opcje": opcje, "tylko_odczyt": "ro" in opcje.split(","),
            "wirtualny": typ in SYSTEMY_WIRTUALNE, "rozmiar_b": rozmiar, "uzyte_b": uzyte, "wolne_b": wolne,
            "uzycie_proc": zapelnienie,
        })
    return {"montowania": montowania[:MAKS_MONTOWAN], "pominiete": pominiete, "pobrano": iso(k.teraz_unix())}


def _katalog(k: Kontekst) -> Path:
    return k.korzen / KATALOG_POMIAROW


def _sprzatnij(katalog: Path, teraz: float) -> None:
    for wzorzec in ("*.txt", "*.meta"):
        for plik in katalog.glob(wzorzec):
            try:
                if teraz - plik.stat().st_mtime > MAKS_WIEK_PLIKU_POMIARU_S:
                    plik.unlink()
            except OSError:
                continue


def _pomiar_trwa(katalog: Path, identyfikator: str, start: float, teraz: float) -> bool:
    try:
        wynik = (katalog / f"{identyfikator}.txt").read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        wynik = ""
    except OSError:
        return False
    return KONIEC not in wynik and teraz - start < LIMIT_POMIARU_S + POPRAWKA_JEDNOSTKI_S


def _odczytaj_opis(katalog: Path, identyfikator: str) -> dict[str, Any]:
    return json.loads((katalog / f"{identyfikator}.meta").read_text(encoding="utf-8"))


def _trwa_inny_pomiar(katalog: Path, teraz: float) -> bool:
    for meta in katalog.glob("*.meta"):
        try:
            if _pomiar_trwa(katalog, meta.stem, float(_odczytaj_opis(katalog, meta.stem).get("start", 0)), teraz):
                return True
        except (OSError, ValueError):
            continue
    return False


def _sciezka(k: Kontekst, wartosc: Any) -> str:
    if not isinstance(wartosc, str) or not wartosc.startswith("/") or len(wartosc) > MAKS_DLUGOSC_SCIEZKI or not wartosc.isprintable():
        raise BladAkcji("sciezka-niepoprawna", "Ścieżka katalogu jest niepoprawna.")
    znormalizowana = os.path.normpath(wartosc)
    if znormalizowana.startswith("//"):
        znormalizowana = "/" + znormalizowana.lstrip("/")
    if not (k.korzen / znormalizowana.lstrip("/")).is_dir():
        raise BladAkcji("nie-katalog", "Tej ścieżki nie ma na serwerze albo nie jest katalogiem.")
    return znormalizowana


def sprzatnij_okresowo(k: Kontekst) -> None:
    """Usuwa stare wyniki pomiarów przy pierwszej próbce stanu po starcie usługi, a potem co kilka minut."""
    ostatnio = k.poprzednia.get("pomiary_sprzatnieto")
    if ostatnio is not None and time.monotonic() - ostatnio < INTERWAL_SPRZATANIA_S:
        return
    k.poprzednia["pomiary_sprzatnieto"] = time.monotonic()
    _sprzatnij(_katalog(k), time.time())


@contextlib.contextmanager
def _zamek_pomiaru(katalog: Path) -> Iterator[None]:
    """Dwa jednoczesne starty pomiaru nie mogą oba uznać, że żaden nie trwa: sprawdzenie i zapis opisu idą pod wspólnym zamkiem."""
    with open(katalog / PLIK_ZAMKA, "a", encoding="utf-8") as plik:
        fcntl.flock(plik, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(plik, fcntl.LOCK_UN)


def _przygotuj_katalog(katalog: Path) -> None:
    katalog.mkdir(parents=True, exist_ok=True)
    # Wyniki zawierają ścieżki katalogów serwera, więc czyta je wyłącznie konto usługi.
    katalog.chmod(0o700)


def rozpocznij_pomiar(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    sciezka = _sciezka(k, (parametry or {}).get("sciezka"))
    katalog = _katalog(k)
    _przygotuj_katalog(katalog)
    teraz = k.teraz_unix()
    _sprzatnij(katalog, time.time())
    identyfikator = secrets.token_hex(6)
    opis_pomiaru = katalog / f"{identyfikator}.meta"
    plik = f"/{KATALOG_POMIAROW}/{identyfikator}.txt"
    skrypt = f'timeout {LIMIT_POMIARU_S} du -x -B1 --max-depth=1 -- "$1"; echo "{KONIEC}$?"'
    with _zamek_pomiaru(katalog):
        if _trwa_inny_pomiar(katalog, teraz):
            raise BladAkcji("cel-niedozwolony", "Inny pomiar katalogu już trwa. Poczekaj na jego koniec.")
        opis_pomiaru.write_text(json.dumps({"sciezka": sciezka, "start": teraz}), encoding="utf-8")
        try:
            kod, _ = k.uruchom([
                "systemd-run", "--quiet", "--collect", f"--unit=danaco-diagnostic-du-{identyfikator}", "--description=danaco-diagnostic: pomiar katalogu",
                f"--property=StandardOutput=file:{plik}", "--property=StandardError=null", "--property=Nice=19", "--property=IOSchedulingClass=idle",
                f"--property=RuntimeMaxSec={LIMIT_POMIARU_S + POPRAWKA_JEDNOSTKI_S}", "--", "sh", "-c", skrypt, "sh", sciezka,
            ], LIMIT_POLECENIA_S)
        except BladZrodla as blad:
            opis_pomiaru.unlink(missing_ok=True)
            raise BladAkcji("blad-wykonania", str(blad)) from blad
        if kod != 0:
            opis_pomiaru.unlink(missing_ok=True)
            raise BladAkcji("blad-wykonania", "Nie udało się uruchomić pomiaru katalogu.")
    return {"id": identyfikator, "sciezka": sciezka, "limit_s": LIMIT_POMIARU_S}


def odczytaj_wynik_pomiaru(k: Kontekst, parametry: dict[str, Any] | None) -> dict[str, Any]:
    identyfikator = (parametry or {}).get("id")
    if not isinstance(identyfikator, str) or not WZOR_IDENTYFIKATORA.fullmatch(identyfikator):
        raise BladAkcji("zle-zadanie", "Identyfikator pomiaru jest niepoprawny.")
    katalog = _katalog(k)
    try:
        opis = _odczytaj_opis(katalog, identyfikator)
        try:
            tekst = (katalog / f"{identyfikator}.txt").read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            tekst = ""
    except (OSError, ValueError) as blad:
        raise BladAkcji("nie-ma", "Tego pomiaru nie ma już na serwerze. Uruchom go jeszcze raz.") from blad
    sciezka = opis["sciezka"]
    wpisy: list[dict[str, Any]] = []
    kod_konca = None
    for wiersz in tekst.splitlines():
        if wiersz.startswith(KONIEC):
            kod_konca = wiersz.removeprefix(KONIEC).strip()
            continue
        rozmiar, _, nazwa = wiersz.partition("\t")
        if rozmiar.isdigit() and nazwa:
            wpisy.append({"sciezka": nazwa, "rozmiar_b": int(rozmiar)})
    razem = next((w["rozmiar_b"] for w in wpisy if w["sciezka"] == sciezka), None)
    podkatalogi = sorted((w for w in wpisy if w["sciezka"] != sciezka), key=lambda w: w["rozmiar_b"], reverse=True)
    trwa = kod_konca is None and _pomiar_trwa(katalog, identyfikator, float(opis.get("start", 0)), k.teraz_unix())
    return {
        "id": identyfikator, "sciezka": sciezka, "trwa": trwa, "przerwany": kod_konca == "124" or (kod_konca is None and not trwa),
        "razem_b": razem, "bezposrednio_b": None if razem is None else max(0, razem - sum(w["rozmiar_b"] for w in podkatalogi)),
        "wpisy": podkatalogi[:MAKS_WPISOW_WYNIKU], "pobrano": iso(k.teraz_unix()),
    }


# --- usunięcie zmierzonego katalogu do kosza -------------------------------------------------------------------------


def waliduj_cel(_: str, cel: Any) -> dict[str, Any]:
    if not isinstance(cel, dict) or set(cel) != {"sciezka"}:
        raise BladAkcji("zle-zadanie", "Katalog trzeba wskazać ścieżką (sciezka).")
    wartosc = cel["sciezka"]
    if not isinstance(wartosc, str) or not wartosc.startswith("/") or len(wartosc) > MAKS_DLUGOSC_SCIEZKI or not wartosc.isprintable():
        raise BladAkcji("sciezka-niepoprawna", "Ścieżka katalogu jest niepoprawna.")
    znormalizowana = eksplorator.sciezka(wartosc)
    if znormalizowana != wartosc:
        raise BladAkcji("sciezka-niepoprawna", "Ścieżka katalogu musi być bezwzględna i bez zbędnych ukośników ani członów „..”.")
    return {"sciezka": znormalizowana}


def zasady_kosza(ustawienia: Ustawienia) -> eksplorator.ZasadyKosza:
    return kosz_wpisy.zasady_serwera(ustawienia.rm_kosz, ustawienia.kosz)


def _otworz_rodzica(stos: contextlib.ExitStack, sciezka: str) -> eksplorator.Katalog:
    try:
        return eksplorator.otworz_katalog(stos, os.path.dirname(sciezka))
    except eksplorator.BladPliku as blad:
        raise BladAkcji("cel-zmienil-sie" if blad.kod == "nie-ma" else "cel-niedozwolony", blad.komunikat) from blad


def _sprawdz_katalog_do_usuniecia(ustawienia: Ustawienia, rodzic: eksplorator.Katalog, sciezka: str) -> eksplorator.ZasadyKosza:
    """Odmawia, gdy katalog jest punktem montowania, leży w koszu albo nie trafiłby do kosza; zwraca zasady kosza.
    Wszystko sprawdzane w otwartym katalogu nadrzędnym `rodzic`, w którym potem idzie usunięcie (`usun_wpis`)."""
    kosz = zasady_kosza(ustawienia)
    nazwa = os.path.basename(sciezka)
    try:
        st = eksplorator.wpis_katalogu(rodzic, nazwa)
        eksplorator.odmow_kosza(rodzic, st, kosz)
    except eksplorator.BladPliku as blad:
        raise BladAkcji("cel-zmienil-sie" if blad.kod == "nie-ma" else "cel-niedozwolony", blad.komunikat) from blad
    if st is None:
        raise BladAkcji("cel-zmienil-sie", "Tego katalogu już nie ma. Zmierz katalog jeszcze raz.")
    if not stat.S_ISDIR(st.st_mode):
        raise BladAkcji("cel-niedozwolony", "To nie jest katalog. Pliki usuwa się w eksploratorze plików.")
    # Montowanie wiązane w obrębie jednego systemu plików (np. wolumeny Dockera) nie zmienia numeru urządzenia, więc `ismount` go nie widzi;
    # rozstrzyga identyfikator montowania i lista montowań. Katalog z montowaniem w środku trafiłby do kosza razem z cudzymi danymi.
    rzeczywista = rodzic.opis(nazwa)
    punkty = {punkt for _, _, punkt in kosz_wpisy._odczyt_montowan()}
    if os.path.ismount(rodzic.dostep(nazwa)) or eksplorator._punkt_montowania(rodzic, nazwa) or rzeczywista in punkty:
        raise BladAkcji("cel-niedozwolony", "To punkt montowania innego dysku albo udziału. Taki katalog nie jest usuwany z tej strony.")
    if not punkty:
        raise BladAkcji("blad-wykonania", "Nie udało się odczytać listy montowań, więc katalog nie jest usuwany. Spróbuj jeszcze raz.")
    w_srodku = sorted(p for p in punkty if p.startswith(rzeczywista + "/"))
    if w_srodku:
        raise BladAkcji(
            "cel-niedozwolony",
            f"W tym katalogu jest zamontowany inny dysk, udział albo wolumen ({w_srodku[0]}). Usunięcie przeniosłoby jego dane do kosza, "
            "więc taki katalog nie jest usuwany z tej strony.",
        )
    ma_kosz = kosz.program is not None and os.access(kosz.program, os.X_OK)
    if not (ma_kosz and kosz.do_kosza(rzeczywista)):
        raise BladAkcji("cel-niedozwolony", f"{sciezka} nie trafiłby do kosza na serwerze {ustawienia.serwer}, a ta strona usuwa katalogi tylko do kosza.")
    return kosz


def przygotuj(_: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    sciezka = cel["sciezka"]
    with contextlib.ExitStack() as stos:
        _sprawdz_katalog_do_usuniecia(ustawienia, _otworz_rodzica(stos, sciezka), sciezka)
    skutek = krytyczne.SKUTEK_WPISU_PLIKOW if eksplorator.sciezka_krytyczna(sciezka) else None
    return OpisAkcji(
        f"Przenieść katalog {sciezka} do kosza na serwerze {ustawienia.serwer}?",
        [
            *([krytyczne.ostrzezenie(skutek)] if skutek else []),
            "Katalog razem z całą zawartością trafi do kosza serwera. Programy, które z niego korzystają, mogą przestać działać.",
            "Miejsce na dysku zwolni się dopiero po opróżnieniu kosza: kosz czyści się sam, wpisy starsze niż doba znikają przy najbliższym czyszczeniu.",
        ],
        "wysokie", skutek or "w katalogu mogą być dane i konfiguracja używane przez działające programy.",
        "tak", "Do czasu czyszczenia kosza katalog można przywrócić w eksploratorze plików (Kosz).", [("Katalog", sciezka)],
        skutek,
    )


def wykonaj(_: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    sciezka = cel["sciezka"]
    with contextlib.ExitStack() as stos:
        rodzic = _otworz_rodzica(stos, sciezka)
        kosz = _sprawdz_katalog_do_usuniecia(ustawienia, rodzic, sciezka)
        try:
            eksplorator.usun_wpis(rodzic, os.path.basename(sciezka), kosz, sciezka=sciezka)
        except eksplorator.BladPliku as blad:
            raise BladAkcji("blad-wykonania", f"Nie udało się przenieść katalogu do kosza: {blad.komunikat}") from blad
    return {
        "komunikat": f"Katalog {sciezka} trafił do kosza. Można go przywrócić z kosza przed jego najbliższym czyszczeniem.",
        "szczegoly": {"sciezka": sciezka},
    }
