"""Podgląd punktu przywracania Veeam i przywracanie z niego plików (operacje `punkt-*` eksploratora).

Operacje działają jak reszta eksploratora (`danaco-diagnostic pliki <operacja> -`, jako root, parametry w pierwszym wierszu wejścia),
czyli poza piaskownicą usługi, gdzie `veeamconfig` widzi swoje gniazdo. Z agenta Veeam używane są wyłącznie `backup list`, `point list`
i `point mount` (`wywolaj_veeamconfig` odmawia każdego innego polecenia); dane z punktu czyta się jak zwykły katalog, bez
`point restore`, który nadpisywałby woluminy. Punkt jest montowany w jednym katalogu (`montaz`), na serwer najwyżej jeden naraz.

Stan montowania leży w rejestrze obok katalogu montażu; czas ostatniej czynności w punkcie to czas modyfikacji osobnego pliku, bo
dotyka go każda operacja przeglądania, a rejestr zmienia się tylko przy montowaniu i odmontowaniu. Czynności na punkcie trzymają
wspólny zamek, a montowanie, odmontowanie i sprzątanie zamek wyłączny, więc punkt nie zniknie w trakcie kopiowania z niego.

Wszystko, co dotyczy ścieżek w punkcie, przechodzi przez `wykonawca`: w katalogu montażu dozwolony jest tylko odczyt, dowiązanie
prowadzące poza punkt jest odrzucane (inaczej odczyt z „kopii” pokazałby żywy plik serwera), a przywracanie kopiuje przez
`kopiowanie.kopiuj` (deskryptory katalogów, kosz zamiast nadpisania, zdjęcie bitów SUID i SGID).
"""

import contextlib
import difflib
import fcntl
import json
import os
import re
import shutil
import stat
import subprocess
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

from . import eksplorator, kopie, kopiowanie
from .eksplorator import BladPliku, ZasadyKosza
from .kontekst import SRODOWISKO_POLECEN
from .kosz_wpisy import _odkoduj_montowanie, znajdz_korzenie
from .pliki import zapisz_atomowo
from .ustawienia import Ustawienia

OPERACJE = ("punkt-stan", "punkt-montuj", "punkt-odmontuj", "punkt-sprzatnij", "punkt-przywroc-podglad", "punkt-przywroc", "punkt-porownaj")
# Operacje eksploratora dozwolone na ścieżkach w punkcie: te, które niczego w nim nie zmieniają. Kopiowanie i pakowanie czytają
# punkt jako źródło; ich katalog docelowy nie może leżeć w punkcie.
ODCZYT_W_PUNKCIE = frozenset({"lista", "tekst", "pobierz", "szukaj", "wlasciwosci-odczyt", "wlasciwosci-rozmiar", "wlasciwosci-suma",
                              "uprawnienia-odczyt", "uprawnienia-podglad", "kopiuj", "spakuj"})
# Operacje, które nie podążają za dowiązaniem na końcu ścieżki (opisują sam wpis albo kopiują go jako dowiązanie).
BEZ_PODAZANIA_ZA_DOWIAZANIEM = frozenset({"wlasciwosci-odczyt", "kopiuj"})
OPERACJE_Z_WYNIKIEM_KOPII = frozenset({"lista", "tekst", "wlasciwosci-odczyt"})
POLECENIA_VEEAMCONFIG = frozenset({("backup", "list"), ("point", "list"), ("point", "mount")})
PROGRAM = "veeamconfig"
NAZWA_KATALOGU = "punkty-kopii"
KATALOG_MONTAZU = "montaz"
PLIK_REJESTRU = "montowanie.json"
PLIK_AKTYWNOSCI = "montowanie.aktywnosc"
PLIK_ZAMKA = "montowanie.zamek"
# Agent łączy się z repozytorium w chmurze i otwiera obraz dysku; nieudane montowanie na danaco-nexus trwało 20 s.
LIMIT_MONTOWANIA_S = 300.0
LIMIT_ODMONTOWANIA_S = 60.0
# Punkt zajmuje agenta Veeam (połączenie z repozytorium, pamięć podręczna zapisów). Kwadrans bez żadnej czynności w punkcie to dłużej niż
# przerwa między kliknięciami przy przeglądaniu, a krótko wobec czasu, który montowanie mogłoby po cichu trzymać zasoby.
BEZCZYNNOSC_S = 900
MAKS_LINII_ROZNICY = 5000
MAKS_ZNAKOW_KOMUNIKATU = 300
WZORZEC_NIEZGODNOSCI_FUSE = re.compile(r"FUSE version mismatch: got (\d+), expected (\d+)")
BITY_SPECJALNE = stat.S_ISUID | stat.S_ISGID
# Położenia, które czyta system albo usługa (po jednym na wzorzec `eksplorator.KRYTYCZNE`): katalog przywracany na miejsce
# nadrzędne którejś z nich podmienia plik krytyczny tak samo jak przywrócenie samego pliku.
PRZYKLADY_KRYTYCZNYCH = ("/etc/sudoers", "/etc/sudoers.d/x", "/etc/ssh/sshd_config", "/etc/ssh/sshd_config.d/x", "/etc/fstab", "/etc/caddy/x",
                         "/etc/systemd/system/x.service")
KOMUNIKAT_NIEZAMONTOWANY = "Ten punkt kopii nie jest już zamontowany (odmontowano go po bezczynności). Zamontuj go ponownie."

Wykonawca = Callable[[list[str], float], tuple[int, str]]


@dataclass(frozen=True)
class Miejsca:
    baza: Path
    montaz: Path
    rejestr: Path
    aktywnosc: Path
    zamek: Path

    @classmethod
    def z_ustawien(cls, ustawienia: Ustawienia) -> "Miejsca":
        baza = ustawienia.katalog_danych / NAZWA_KATALOGU
        return cls(baza, baza / KATALOG_MONTAZU, baza / PLIK_REJESTRU, baza / PLIK_AKTYWNOSCI, baza / PLIK_ZAMKA)

    @property
    def korzen(self) -> str:
        """Katalog montażu bez dowiązań: po nim porównuje się ścieżki rozwiązane."""
        return os.path.realpath(self.montaz)

    def zawiera(self, sciezka: str) -> bool:
        return any(_w_katalogu(sciezka, k) for k in (str(self.montaz), self.korzen))

    def zawiera_po_rozwinieciu(self, sciezka: str) -> bool:
        """Jak `zawiera`, ale także dla ścieżki prowadzącej do punktu przez dowiązanie (np. `/proc/self/root/…` albo dowiązanie
        poza punktem), żeby operacja zmieniająca nie ominęła ochrony inną nazwą tego samego miejsca."""
        nadrzedny = os.path.join(os.path.realpath(os.path.dirname(sciezka)), os.path.basename(sciezka))
        return self.zawiera(sciezka) or self.zawiera(nadrzedny) or self.zawiera(os.path.realpath(sciezka))


# --- agent Veeam ---------------------------------------------------------------------------------------------------

def wywolaj_veeamconfig(argv: list[str], czas_s: float) -> tuple[int, str]:
    """Jedyne miejsce, z którego ten moduł uruchamia agenta. Dozwolone są tylko polecenia odczytu listy i `point mount`; zmieniające
    kopie, zadania i repozytorium (m.in. `point restore`, `backup restore`, `backup delete`, `job start`, `session stop`, `mode reset`) są
    odrzucane tutaj, niezależnie od tego, kto wywołał funkcję."""
    if argv[0] != PROGRAM or tuple(argv[1:3]) not in POLECENIA_VEEAMCONFIG:
        raise BladPliku("polecenie-zabronione", f"Polecenie agenta kopii „{' '.join(argv[1:3])}” jest zabronione na tej stronie.")
    sciezka = shutil.which(PROGRAM, path=SRODOWISKO_POLECEN["PATH"])
    if sciezka is None:
        raise BladPliku("brak-agenta", "Na tym serwerze nie ma agenta kopii Veeam.")
    try:
        wynik = subprocess.run([sciezka, *argv[1:]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=czas_s, env=SRODOWISKO_POLECEN,
                               stdin=subprocess.DEVNULL, check=False)
    except subprocess.TimeoutExpired as blad:
        raise BladPliku("limit-czasu", f"Agent kopii nie odpowiedział w ciągu {czas_s:g} s.") from blad
    except OSError as blad:
        raise BladPliku("brak-agenta", f"Nie udało się uruchomić agenta kopii ({blad.strerror}).") from blad
    return wynik.returncode, wynik.stdout.decode("utf-8", errors="replace")


def _punkty(wykonaj: Wykonawca) -> list[dict[str, Any]]:
    punkty = kopie.punkty_przywracania(wykonaj)
    if punkty is None:
        raise BladPliku("agent-niedostepny", "Agent kopii Veeam nie podał listy punktów przywracania.")
    return punkty


def _blad_montowania(tekst: str) -> BladPliku:
    niezgodnosc = WZORZEC_NIEZGODNOSCI_FUSE.search(tekst)
    if niezgodnosc:
        mamy, oczekiwana = (f"{int(w) // 100}.{int(w) % 100}" for w in niezgodnosc.groups())
        return BladPliku("fuse-niezgodny", f"Agent Veeam nie zamontuje punktu: serwer ma bibliotekę FUSE w wersji {mamy}, a agent oczekuje {oczekiwana}. "
                         "Potrzebna jest zgodna biblioteka FUSE dla agenta Veeam; do tego czasu punktu nie da się przeglądać.")
    wiersze = [w.strip() for w in tekst.splitlines() if w.strip()]
    return BladPliku("blad-montowania", f"Agent Veeam nie zamontował punktu: {(wiersze[0] if wiersze else 'brak komunikatu')[:MAKS_ZNAKOW_KOMUNIKATU]}")


# --- montowania w systemie -----------------------------------------------------------------------------------------

def _w_katalogu(sciezka: str, katalog: str) -> bool:
    return sciezka == katalog or sciezka.startswith(katalog.rstrip("/") + "/")


def _montowania_pod(katalog: str) -> list[str]:
    """Punkty montowania leżące w katalogu (łącznie z nim), od najgłębszego, odczytane z /proc/self/mountinfo."""
    punkty = []
    try:
        with open("/proc/self/mountinfo", encoding="utf-8", errors="replace") as plik:
            for wiersz in plik:
                pola = wiersz.split()
                if len(pola) >= 5 and _w_katalogu(punkt := _odkoduj_montowanie(pola[4]), katalog):
                    punkty.append(punkt)
    except OSError:
        return []
    return sorted(set(punkty), key=len, reverse=True)


def _montowania_punktu(miejsca: Miejsca) -> list[str]:
    """Montowania samego punktu: wszystko pod katalogiem montażu oprócz niego samego (jego własne montowanie to tylko osłona)."""
    return [m for m in _montowania_pod(miejsca.korzen) if m != miejsca.korzen]


def _wydziel_katalog_montazu(miejsca: Miejsca) -> None:
    """Katalog montażu staje się własnym, prywatnym montowaniem. Bez tego montowania wykonane pod nim propagowałyby się do każdej
    innej nazwy tego samego dysku (na danaco-nexus `/danaco` obok `/danaco-nexus`) i punkt byłby dostępny tam poza ochroną tego modułu."""
    if miejsca.korzen in _montowania_pod(miejsca.korzen):
        return
    for polecenie in (["mount", "--bind", miejsca.korzen, miejsca.korzen], ["mount", "--make-rprivate", miejsca.korzen]):
        try:
            wynik = subprocess.run(polecenie, capture_output=True, timeout=LIMIT_ODMONTOWANIA_S, check=False, env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as blad:
            raise BladPliku("blad-montowania", "Nie udało się przygotować katalogu na kopię.") from blad
        if wynik.returncode != 0:
            raise BladPliku("blad-montowania", "Nie udało się przygotować katalogu na kopię.")


def _umount(punkt: str, leniwie: bool) -> int:
    try:
        return subprocess.run(["umount", *(["-l"] if leniwie else []), "--", punkt], capture_output=True, timeout=LIMIT_ODMONTOWANIA_S, check=False,
                              env=SRODOWISKO_POLECEN, stdin=subprocess.DEVNULL).returncode
    except subprocess.TimeoutExpired as blad:
        raise BladPliku("odmontowanie-nieudane", "Odmontowanie punktu kopii trwa zbyt długo.") from blad


def _odmontuj_wszystko(miejsca: Miejsca) -> None:
    """Odmontowuje wszystko pod katalogiem montażu; zajęty punkt montowania odłącza się leniwie dopiero po nieudanej zwykłej próbie."""
    for punkt in _montowania_pod(miejsca.korzen):
        if _umount(punkt, leniwie=False) != 0:
            _umount(punkt, leniwie=True)
    if _montowania_pod(miejsca.korzen):
        raise BladPliku("odmontowanie-nieudane", "Nie udało się odmontować punktu kopii. Spróbuj jeszcze raz za chwilę.")


# --- rejestr i zamki -----------------------------------------------------------------------------------------------

@contextlib.contextmanager
def _zamek(miejsca: Miejsca, wylaczny: bool) -> Iterator[None]:
    """Zamek na pliku obok rejestru: wspólny dla czynności w punkcie, wyłączny dla zmiany montowania. Bez czekania: zajęty zamek to
    odmowa `punkt-zajety`, bo czynność na punkcie trwa (kopiowanie) albo punkt właśnie jest montowany."""
    if wylaczny:
        miejsca.baza.mkdir(parents=True, exist_ok=True)
        # W katalogu leży widok całej kopii serwera, więc zagląda do niego wyłącznie root.
        miejsca.baza.chmod(0o700)
    elif not miejsca.baza.is_dir():
        raise BladPliku("punkt-niezamontowany", KOMUNIKAT_NIEZAMONTOWANY)
    deskryptor = os.open(miejsca.zamek, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(deskryptor, (fcntl.LOCK_EX if wylaczny else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except BlockingIOError as blad:
            raise BladPliku("punkt-zajety", "Na punkcie kopii trwa teraz inna operacja. Spróbuj jeszcze raz za chwilę.") from blad
        yield
    finally:
        os.close(deskryptor)


def _odczytaj_rejestr(miejsca: Miejsca) -> dict[str, Any] | None:
    try:
        dane = json.loads(miejsca.rejestr.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dane if isinstance(dane, dict) and isinstance(dane.get("id"), str) else None


def _usun_rejestr(miejsca: Miejsca) -> None:
    for plik in (miejsca.rejestr, miejsca.aktywnosc):
        with contextlib.suppress(FileNotFoundError):
            plik.unlink()


def _dotknij(miejsca: Miejsca) -> None:
    miejsca.aktywnosc.touch(mode=0o600)
    os.utime(miejsca.aktywnosc)


def _ostatnia_czynnosc(miejsca: Miejsca, wpis: dict[str, Any]) -> float:
    zamontowano = float(wpis.get("zamontowano") or 0)
    try:
        return max(miejsca.aktywnosc.stat().st_mtime, zamontowano)
    except OSError:
        return zamontowano


def _zamontowany(miejsca: Miejsca) -> dict[str, Any] | None:
    """Wpis rejestru, o ile punkt faktycznie jest zamontowany; rejestr bez montowania w systemie uchodzi za nieaktualny."""
    wpis = _odczytaj_rejestr(miejsca)
    return wpis if wpis is not None and _montowania_punktu(miejsca) else None


def _iso(czas: float) -> str:
    return datetime.fromtimestamp(czas, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _stan_punktu(miejsca: Miejsca, wpis: dict[str, Any] | None) -> dict[str, Any]:
    wynik: dict[str, Any] = {"zamontowany": None, "bezczynnosc_s": BEZCZYNNOSC_S, "katalog": str(miejsca.montaz)}
    if wpis is None:
        return wynik
    ostatnia = _ostatnia_czynnosc(miejsca, wpis)
    try:
        woluminy = sorted(e.name for e in os.scandir(miejsca.montaz))
    except OSError:
        woluminy = []
    wynik["zamontowany"] = {
        "id": wpis["id"], "utworzono": wpis.get("utworzono"), "rodzaj": wpis.get("rodzaj"), "zadanie": wpis.get("zadanie"), "katalog": str(miejsca.montaz),
        "zamontowano": _iso(float(wpis.get("zamontowano") or 0)), "ostatnia_czynnosc": _iso(ostatnia),
        "odmontowanie_za_s": max(0, int(ostatnia + BEZCZYNNOSC_S - time.time())), "woluminy": woluminy,
    }
    return wynik


# --- stan, montowanie, odmontowanie --------------------------------------------------------------------------------

def stan(miejsca: Miejsca) -> dict[str, Any]:
    if not miejsca.baza.is_dir():
        return _stan_punktu(miejsca, None)
    with _zamek(miejsca, wylaczny=False):
        return _stan_punktu(miejsca, _zamontowany(miejsca))


def montuj(miejsca: Miejsca, parametry: dict[str, Any], wykonaj: Wykonawca = wywolaj_veeamconfig) -> dict[str, Any]:
    id_punktu = kopie.identyfikator(parametry["id"]) if isinstance(parametry.get("id"), str) else None
    if id_punktu is None:
        raise BladPliku("dane-niepoprawne", "Niepoprawny identyfikator punktu przywracania.")
    with _zamek(miejsca, wylaczny=True):
        wpis = _zamontowany(miejsca)
        if wpis is not None:
            if wpis["id"] != id_punktu:
                raise BladPliku("inny-punkt-zamontowany", "Na tym serwerze jest już zamontowany inny punkt kopii. Odmontuj go, żeby zamontować ten.")
            _dotknij(miejsca)
            return {"status": "zamontowany", **_stan_punktu(miejsca, wpis)}
        _usun_rejestr(miejsca)
        punkt = next((p for p in _punkty(wykonaj) if p["id"] == id_punktu), None)
        if punkt is None:
            raise BladPliku("nie-ma-punktu", "Takiego punktu przywracania już nie ma. Odśwież listę.")
        if punkt["uszkodzony"]:
            raise BladPliku("punkt-uszkodzony", "Ten punkt przywracania jest oznaczony jako uszkodzony, więc nie można go zamontować.")
        _odmontuj_wszystko(miejsca)
        miejsca.montaz.mkdir(parents=True, exist_ok=True)
        miejsca.montaz.chmod(0o700)
        poczatek = time.monotonic()
        try:
            _wydziel_katalog_montazu(miejsca)
            kod, tekst = wykonaj([PROGRAM, "point", "mount", "--id", id_punktu, "--mountDir", str(miejsca.montaz)], LIMIT_MONTOWANIA_S)
            blad = None if kod == 0 and _montowania_punktu(miejsca) else (
                _blad_montowania(tekst) if kod != 0 else BladPliku("blad-montowania", "Agent Veeam nie zgłosił błędu, ale nic nie zostało zamontowane."))
        except BladPliku as wyjatek:
            blad = wyjatek
        if blad is not None:
            with contextlib.suppress(BladPliku):
                _odmontuj_wszystko(miejsca)
            with contextlib.suppress(OSError):
                miejsca.montaz.rmdir()
            raise blad
        nowy = {"id": id_punktu, "kopia": punkt["kopia"], "zadanie": punkt["zadanie"], "utworzono": punkt["utworzono"], "rodzaj": punkt["rodzaj"],
                "zamontowano": time.time()}
        zapisz_atomowo(miejsca.rejestr, json.dumps(nowy, ensure_ascii=False), 0o600)
        _dotknij(miejsca)
        return {"status": "zamontowano", "czas_montowania_s": round(time.monotonic() - poczatek, 1), **_stan_punktu(miejsca, nowy)}


def _zwolnij(miejsca: Miejsca) -> None:
    """Odmontowuje wszystko i usuwa puste katalogi po montowaniu. Katalogi usuwa się pojedynczo `rmdir` (bez rekursywnego kasowania):
    pusty katalog znika, a niepusty albo wciąż zamontowany zostaje."""
    _odmontuj_wszystko(miejsca)
    _usun_rejestr(miejsca)
    for katalog, podkatalogi, _ in os.walk(miejsca.montaz, topdown=False):
        for podkatalog in podkatalogi:
            with contextlib.suppress(OSError):
                os.rmdir(os.path.join(katalog, podkatalog))
    with contextlib.suppress(OSError):
        miejsca.montaz.rmdir()


def odmontuj(miejsca: Miejsca) -> dict[str, Any]:
    if not miejsca.baza.is_dir():
        return {"status": "nie-bylo", "punkt": None, "utworzono": None}
    with _zamek(miejsca, wylaczny=True):
        wpis = _odczytaj_rejestr(miejsca)
        _zwolnij(miejsca)
    return {"status": "odmontowano" if wpis is not None else "nie-bylo", "punkt": wpis["id"] if wpis else None, "utworzono": wpis.get("utworzono") if wpis else None}


def wymaga_sprzatania(ustawienia: Ustawienia) -> bool:
    """Czy na tym serwerze jest ślad montowania (rejestr albo katalog montażu), który `sprzatnij` ma obejrzeć; tani warunek dla pętli usługi."""
    miejsca = Miejsca.z_ustawien(ustawienia)
    return miejsca.rejestr.exists() or miejsca.montaz.exists()


def sprzatnij(miejsca: Miejsca, teraz: float | None = None) -> dict[str, Any]:
    """Odmontowuje punkt po `BEZCZYNNOSC_S` bez czynności, a także montowanie bez rejestru (po przerwanym montowaniu) i rejestr bez montowania.
    Gdy na punkcie trwa operacja (zamek wspólny), sprzątanie czeka na następny przebieg."""
    teraz = time.time() if teraz is None else teraz
    if not miejsca.baza.is_dir():
        return {"odmontowano": False}
    try:
        with _zamek(miejsca, wylaczny=True):
            wpis = _odczytaj_rejestr(miejsca)
            zamontowane = bool(_montowania_punktu(miejsca))
            if wpis is not None and zamontowane and teraz - _ostatnia_czynnosc(miejsca, wpis) < BEZCZYNNOSC_S:
                return {"odmontowano": False}
            if wpis is None and not _montowania_pod(miejsca.korzen):
                return {"odmontowano": False}
            _zwolnij(miejsca)
            return {"odmontowano": zamontowane, "punkt": wpis["id"] if wpis else None, "utworzono": wpis.get("utworzono") if wpis else None, "powod": "bezczynnosc"}
    except BladPliku as blad:
        if blad.kod == "punkt-zajety":
            return {"odmontowano": False, "zajety": True}
        raise


# --- ścieżki w punkcie ----------------------------------------------------------------------------------------------

def _wymagaj_w_punkcie(miejsca: Miejsca, sciezka: str, podazaj: bool = True) -> str:
    """Ścieżka musi leżeć w punkcie także po rozwiązaniu dowiązań (wpis końcowy tylko wtedy, gdy operacja za nim podąża)."""
    rzeczywista = os.path.realpath(sciezka) if podazaj else os.path.join(os.path.realpath(os.path.dirname(sciezka)), os.path.basename(sciezka))
    if not _w_katalogu(rzeczywista, miejsca.korzen):
        raise BladPliku("poza-punktem", "To dowiązanie w kopii wskazuje poza kopię, więc nie jest tu otwierane.")
    return rzeczywista


def _sciezki_z_parametrow(parametry: dict[str, Any]) -> list[str]:
    wynik = [parametry[pole] for pole in ("sciezka", "katalog") if isinstance(parametry.get(pole), str)]
    if isinstance(parametry.get("sciezki"), list):
        wynik += [s for s in parametry["sciezki"] if isinstance(s, str)]
    return wynik


def _normalna(sciezka: str) -> str | None:
    try:
        return eksplorator.sciezka(sciezka)
    except BladPliku:
        return None


def _opis_daty(wpis: dict[str, Any]) -> str:
    """Data kopii do komunikatów: czas UTC w zapisie dzień.miesiąc.rok, bo odmowa nie zna strefy przeglądarki."""
    try:
        return datetime.strptime(str(wpis.get("utworzono")), "%Y-%m-%dT%H:%M:%SZ").strftime("%d.%m.%Y %H:%M UTC")
    except ValueError:
        return "nieznanej daty"


def _wolumin_i_reszta(miejsca: Miejsca, rzeczywista: str) -> tuple[str, str]:
    czesci = os.path.relpath(rzeczywista, miejsca.korzen).split(os.sep, 1)
    return czesci[0], (czesci[1] if len(czesci) > 1 else "")


def zywa_sciezka(miejsca: Miejsca, rzeczywista: str) -> str | None:
    """Gdzie na tym serwerze leży odpowiednik ścieżki z punktu. Agent montuje każdy wolumin w osobnym podkatalogu o nazwie urządzenia
    (np. `md5`); odpowiednik to punkt montowania całego systemu plików tego urządzenia. Gdy ten sam system plików jest zamontowany pod kilkoma
    nazwami (na danaco-nexus `/danaco` i `/danaco-nexus`), wybierana jest dłuższa: tylko pod nią działa ochrona katalogów usług i projektów
    eksploratora. Gdy odpowiednika nie da się ustalić, wynik to `None` i miejsce przywrócenia wskazuje właściciel."""
    wolumin, reszta = _wolumin_i_reszta(miejsca, rzeczywista)
    if not reszta:
        return None
    punkty: dict[str, str] = {}
    try:
        with open("/proc/self/mountinfo", encoding="utf-8", errors="replace") as plik:
            for wiersz in plik:
                przed, _, po = wiersz.partition(" - ")
                pola, dalej = przed.split(), po.split()
                if len(pola) < 5 or len(dalej) < 2 or pola[3] != "/" or not dalej[1].startswith("/dev/"):
                    continue
                punkt = _odkoduj_montowanie(pola[4])
                if _w_katalogu(punkt, str(miejsca.baza)) or _w_katalogu(punkt, os.path.realpath(miejsca.baza)):
                    continue
                for nazwa in {os.path.basename(dalej[1]), os.path.basename(os.path.realpath(dalej[1]))}:
                    if nazwa not in punkty or len(punkt) > len(punkty[nazwa]):
                        punkty[nazwa] = punkt
    except OSError:
        return None
    korzen = punkty.get(wolumin)
    return os.path.normpath(os.path.join(korzen, reszta)) if korzen else None


# --- wykonawca: ochrona punktu ----------------------------------------------------------------------------------------

def wykonawca(dalej: Callable[..., dict[str, Any] | None], ustawienia: Ustawienia) -> Callable[..., dict[str, Any] | None]:
    """Obsługa operacji `punkt-*`, a dla pozostałych operacji eksploratora ochrona ścieżek w punkcie: tylko odczyt, bez wychodzenia
    dowiązaniem poza punkt, z odnotowaniem czynności (opóźnia odmontowanie po bezczynności) i oznaczeniem wyniku jako kopii."""
    miejsca = Miejsca.z_ustawien(ustawienia)

    def wykonaj(operacja: str, parametry: Any, zasady: ZasadyKosza, wejscie: BinaryIO, wyjscie: BinaryIO) -> dict[str, Any] | None:
        if not isinstance(parametry, dict):
            return dalej(operacja, parametry, zasady, wejscie, wyjscie)
        if operacja in OPERACJE:
            return _operacja_punktu(miejsca, operacja, parametry, zasady, ustawienia)
        w_punkcie = [s for s in map(_normalna, _sciezki_z_parametrow(parametry)) if s is not None and miejsca.zawiera_po_rozwinieciu(s)]
        if not w_punkcie:
            return dalej(operacja, parametry, zasady, wejscie, wyjscie)
        with _zamek(miejsca, wylaczny=False):
            wpis = _zamontowany(miejsca)
            if wpis is None:
                raise BladPliku("punkt-niezamontowany", KOMUNIKAT_NIEZAMONTOWANY)
            if operacja not in ODCZYT_W_PUNKCIE:
                raise BladPliku("kopia-tylko-odczyt", f"To kopia z {_opis_daty(wpis)}, tylko do odczytu. Przywróć z niej plik, żeby go zmienić.")
            katalog = _normalna(parametry["katalog"]) if isinstance(parametry.get("katalog"), str) else None
            if operacja in ("kopiuj", "spakuj") and katalog is not None and miejsca.zawiera_po_rozwinieciu(katalog):
                raise BladPliku("kopia-tylko-odczyt", f"To kopia z {_opis_daty(wpis)}, tylko do odczytu. Nie można w niej zapisywać.")
            for sciezka in w_punkcie:
                _wymagaj_w_punkcie(miejsca, sciezka, podazaj=operacja not in BEZ_PODAZANIA_ZA_DOWIAZANIEM)
            _dotknij(miejsca)
            wynik = dalej(operacja, parametry, zasady, wejscie, wyjscie)
            if wynik is not None and operacja in OPERACJE_Z_WYNIKIEM_KOPII:
                wynik["kopia"] = {"id": wpis["id"], "utworzono": wpis.get("utworzono"), "rodzaj": wpis.get("rodzaj"), "zadanie": wpis.get("zadanie"),
                                  "katalog": str(miejsca.montaz), "bezczynnosc_s": BEZCZYNNOSC_S}
            return wynik

    return wykonaj


def _operacja_punktu(miejsca: Miejsca, operacja: str, parametry: dict[str, Any], zasady: ZasadyKosza, ustawienia: Ustawienia) -> dict[str, Any]:
    if operacja == "punkt-stan":
        return stan(miejsca)
    if operacja == "punkt-montuj":
        return montuj(miejsca, parametry)
    if operacja == "punkt-odmontuj":
        return odmontuj(miejsca)
    if operacja == "punkt-sprzatnij":
        return sprzatnij(miejsca)
    with _zamek(miejsca, wylaczny=False):
        wpis = _zamontowany(miejsca)
        if wpis is None:
            raise BladPliku("punkt-niezamontowany", KOMUNIKAT_NIEZAMONTOWANY)
        _dotknij(miejsca)
        if operacja == "punkt-porownaj":
            return porownaj(miejsca, wpis, parametry)
        if operacja == "punkt-przywroc-podglad":
            return _plan_przywracania(miejsca, wpis, parametry, zasady)
        return przywroc(miejsca, wpis, parametry, zasady, znajdz_korzenie(ustawienia.kosz))


# --- przywracanie ------------------------------------------------------------------------------------------------------

def _zrodlo_przywracania(miejsca: Miejsca, parametry: dict[str, Any]) -> tuple[str, str, os.stat_result]:
    """Źródło (ścieżka z żądania i ta sama z rozwiniętymi dowiązaniami w katalogu nadrzędnym) oraz jego `lstat`."""
    zrodlo = eksplorator.sciezka(parametry.get("sciezka"))
    if not miejsca.zawiera(zrodlo):
        raise BladPliku("poza-punktem", "Przywrócić można tylko wpis z zamontowanego punktu kopii.")
    rzeczywiste = _wymagaj_w_punkcie(miejsca, zrodlo, podazaj=False)
    if not _wolumin_i_reszta(miejsca, rzeczywiste)[1]:
        raise BladPliku("caly-wolumin", "Całego woluminu nie da się przywrócić ze strony. Wybierz plik albo katalog w środku.")
    try:
        return zrodlo, rzeczywiste, os.lstat(zrodlo)
    except OSError as blad:
        raise eksplorator._odmowa_systemu(blad, zrodlo) from blad


def rodzaj_krytyczny(cel: str, katalog: bool) -> str | None:
    """Rodzaj pliku krytycznego, który przywrócenie podmieni: sam cel albo (dla katalogu) plik krytyczny w jego wnętrzu."""
    rodzaj = eksplorator.rodzaj_pliku_krytycznego(cel)
    if rodzaj is not None or not katalog:
        return rodzaj
    return next((eksplorator.rodzaj_pliku_krytycznego(p) for p in PRZYKLADY_KRYTYCZNYCH if p != cel and _w_katalogu(p, cel)), None)


def _typ(st: os.stat_result) -> str:
    return "katalog" if stat.S_ISDIR(st.st_mode) else "dowiazanie" if stat.S_ISLNK(st.st_mode) else "plik"


def _opis_wpisu(sciezka: str) -> dict[str, Any] | None:
    try:
        st = os.lstat(sciezka)
    except OSError:
        return None
    return {"sciezka": sciezka, "typ": _typ(st), "rozmiar": st.st_size if stat.S_ISREG(st.st_mode) else None, "zmieniono": _iso(st.st_mtime)}


def _plan_przywracania(miejsca: Miejsca, wpis: dict[str, Any], parametry: dict[str, Any], zasady: ZasadyKosza) -> dict[str, Any]:
    """Co się stanie przy przywróceniu: skąd, dokąd (domyślnie na dawne miejsce), co jest teraz w celu i co z tym będzie."""
    zrodlo, rzeczywiste, st = _zrodlo_przywracania(miejsca, parametry)
    nazwa = os.path.basename(zrodlo)
    zywa = zywa_sciezka(miejsca, rzeczywiste)
    proponowany = os.path.dirname(zywa) if zywa else None
    katalog = eksplorator.sciezka(parametry["katalog"]) if parametry.get("katalog") else proponowany
    nazwa_celu = eksplorator.nazwa_pliku(parametry["nazwa"]) if parametry.get("nazwa") else nazwa
    plan: dict[str, Any] = {
        "zrodlo": _opis_wpisu(zrodlo), "nazwa": nazwa, "punkt": {"id": wpis["id"], "utworzono": wpis.get("utworzono"), "rodzaj": wpis.get("rodzaj")},
        "proponowany_katalog": proponowany, "katalog": katalog, "cel": None, "katalog_istnieje": None, "do_kosza": None, "chroniony": False, "krytyczny": None, "uwagi": [],
    }
    if stat.S_ISREG(st.st_mode) and st.st_mode & BITY_SPECJALNE:
        plan["uwagi"].append("Bity SUID i SGID tego pliku nie zostaną przywrócone.")
    if katalog is None:
        return plan
    if miejsca.zawiera_po_rozwinieciu(katalog):
        raise BladPliku("kopia-tylko-odczyt", f"To kopia z {_opis_daty(wpis)}, tylko do odczytu. Nie można w niej zapisywać.")
    plan["katalog_istnieje"] = os.path.isdir(katalog)
    if not plan["katalog_istnieje"]:
        return plan
    cel = os.path.join(os.path.realpath(katalog), nazwa_celu)
    obecny = _opis_wpisu(cel)
    plan["cel"] = obecny or {"sciezka": cel, "typ": None, "rozmiar": None, "zmieniono": None}
    plan["krytyczny"] = rodzaj_krytyczny(cel, stat.S_ISDIR(st.st_mode))
    if obecny is not None:
        plan["do_kosza"] = zasady.program is not None and os.access(zasady.program, os.X_OK) and zasady.do_kosza(cel)
        try:
            eksplorator._chroniona(cel)
        except BladPliku:
            plan["chroniony"] = True
    return plan


def przywroc(miejsca: Miejsca, wpis: dict[str, Any], parametry: dict[str, Any], zasady: ZasadyKosza, korzenie_kosza: list) -> dict[str, Any]:
    """Kopiuje wpis z punktu do katalogu docelowego. Istniejący wpis o tej nazwie trafia do kosza (`konflikt` = `zamien`) albo kopia dostaje nową
    nazwę (`nowa-nazwa`); bez kosza, w miejscu chronionym albo bez potwierdzenia pliku krytycznego nic nie jest zmieniane."""
    plan = _plan_przywracania(miejsca, wpis, parametry, zasady)
    if plan["katalog"] is None:
        raise BladPliku("brak-celu", "Nie wiadomo, gdzie przywrócić ten wpis. Wskaż katalog docelowy.")
    if not plan["katalog_istnieje"]:
        raise BladPliku("nie-ma", f"Nie ma katalogu {plan['katalog']}. Wskaż istniejący katalog.")
    konflikt = kopiowanie.konflikt_z_parametrow(parametry)
    istnieje = plan["cel"]["typ"] is not None
    krytyczny = plan["krytyczny"]
    # Także przy „zachowaj obie”: nowa nazwa w katalogu konfiguracji (np. `sudoers.d`, `sshd_config.d/*.conf`) jest czytana tak samo jak stara.
    if krytyczny is not None and parametry.get("potwierdzam_plik_krytyczny") != krytyczny:
        raise BladPliku("plik-krytyczny", "Przywrócenie podmieni plik krytyczny dla serwera (konfiguracja systemu albo usługi). Wymaga dodatkowego potwierdzenia.")
    if istnieje and konflikt == "zamien":
        if plan["chroniony"]:
            raise BladPliku("sciezka-chroniona", f"{plan['cel']['sciezka']} jest chroniony: nie można go zastąpić. Przywróć pod inną nazwą.")
        if not plan["do_kosza"]:
            raise BladPliku("bez-kosza", f"{plan['cel']['sciezka']} nie trafiłby do kosza, więc nie zostanie zastąpiony. Przywróć pod inną nazwą.")
    zadanie = {"sciezka": plan["zrodlo"]["sciezka"], "katalog": plan["katalog"], "nazwa": parametry.get("nazwa") or plan["nazwa"], "konflikt": konflikt}
    wynik = kopiowanie.kopiuj(zadanie, zasady, korzenie_kosza)
    if wynik.get("status") == "konflikt":
        return {**wynik, "punkt": plan["punkt"]}
    return {**wynik, "status": "przywrocono", "punkt": plan["punkt"]}


# --- porównanie wersji ---------------------------------------------------------------------------------------------------

def porownaj(miejsca: Miejsca, wpis: dict[str, Any], parametry: dict[str, Any]) -> dict[str, Any]:
    """Różnica (format unified) między plikiem tekstowym z punktu a jego obecną wersją."""
    zrodlo, rzeczywiste, st = _zrodlo_przywracania(miejsca, parametry)
    if not stat.S_ISREG(st.st_mode):
        raise BladPliku("nie-plik", f"{zrodlo} nie jest zwykłym plikiem, więc nie ma czego porównywać.")
    zywa = eksplorator.sciezka(parametry["cel"]) if parametry.get("cel") else zywa_sciezka(miejsca, rzeczywiste)
    if zywa is None:
        raise BladPliku("brak-celu", "Nie wiadomo, z którym plikiem porównać. Wskaż jego położenie.")
    if miejsca.zawiera_po_rozwinieciu(zywa):
        raise BladPliku("poza-punktem", "Obecną wersją nie może być wpis z tej samej kopii.")
    stara = eksplorator.tekst(zrodlo)["tresc"].splitlines()
    wynik: dict[str, Any] = {"zrodlo": zrodlo, "cel": zywa, "cel_istnieje": True, "obcieto": False}
    try:
        obecna = eksplorator.tekst(zywa)["tresc"].splitlines()
    except BladPliku as blad:
        if blad.kod != "nie-ma":
            raise
        return {**wynik, "cel_istnieje": False, "rozni_sie": True, "roznica": "", "dodano": 0, "usunieto": 0}
    linie = list(difflib.unified_diff(stara, obecna, fromfile=f"kopia z {_opis_daty(wpis)}", tofile="obecny", lineterm="", n=3))
    return {
        **wynik, "rozni_sie": bool(linie), "roznica": "\n".join(linie[:MAKS_LINII_ROZNICY]), "obcieto": len(linie) > MAKS_LINII_ROZNICY,
        "dodano": sum(1 for w in linie if w.startswith("+") and not w.startswith("+++")), "usunieto": sum(1 for w in linie if w.startswith("-") and not w.startswith("---")),
    }
