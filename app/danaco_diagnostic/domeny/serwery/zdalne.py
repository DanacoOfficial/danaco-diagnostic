"""Wykonawca zdalny: jedyne miejsce, w którym serwer naprawczy uruchamia polecenia programu `danaco-diagnostic` na tym serwerze albo na innym
serwerze Danaco (projekt architektury, C.7).

Na tym serwerze polecenie idzie przez `systemd-run --pipe` poza piaskownicą usługi (`ProtectSystem=full` zablokowałby zapis w /etc i /usr),
na innym serwerze — osobnym połączeniem SSH (`ssh_do`) i `sudo -n <program> <podpolecenie> …`. Trwałe połączenie SSH, którym `Sasiedzi` odczytuje
stan, nie jest używane: usługa zamyka je, gdy działa tunel, także w trakcie operacji na pliku. Parametry (hasła, treść plików, adresy) idą na
standardowe wejście (argument `-`), bo argumenty trafiają do dziennika sudo i systemd oraz są widoczne na liście procesów.

Odmowę programu (kod 2 i JSON na stderr), starszą wersję programu, która nie zna operacji, i brak łączności (kod 255) wykonawca zamienia na
`BladAkcji`; odczyty po zerwanym połączeniu ponawia raz. Adaptery domen dodają tylko odwzorowanie operacji na podpolecenie i parametry:
`pliki/serwerow` i `poczta/serwerow` (przez `OperacjeSerwerow`), `zarzadzanie/zadania_szczegoly`, `odwiedziny/usluga` oraz `asystent/mowa_zdalna`.

Dwie drogi uruchomienia mają dwa punkty podmiany w testach: `uruchom_proces` (fabryka procesu, domyślnie `subprocess.Popen`; strumienie i wywołania
JSON) oraz `uruchom_polecenie` (jednorazowe uruchomienie z przechwyconym wyjściem; domyślnie `subprocess.run` rozwiązane w chwili wywołania).
"""

import contextlib
import json
import secrets
import shlex
import subprocess
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import IO, Any

from ...dziennik import dziennik
from ...kontekst import SRODOWISKO_POLECEN, BladZrodla
from ...oczyszczanie import maskuj_tekst
from ...poza_sandbox import POLECENIE_POZA_SANDBOX
from ...ustawienia import Sasiad, Ustawienia
from ...uwierzytelnianie import BladAkcji
from .sasiedzi import ssh_do

NAKLADKA = "/usr/local/sbin/danaco-diagnostic"
ARGUMENT_PARAMETROW = "-"
KOD_ODMOWY = 2
KOD_BLEDU_SSH = 255
# Wspólna część polecenia `systemd-run` poza sandboxem (`wspolne/poza_sandbox.py`) bez `LC_ALL=C` i bez stałego opisu: operacje na plikach widzą
# środowisko programu jak dotąd, a opis jednostki ustawia grupa operacji (`--description=danaco-diagnostic-<podpolecenie>`).
URUCHOM_POZA_SANDBOX = tuple(a for a in POLECENIE_POZA_SANDBOX if not a.startswith(("--setenv=", "--description=")))
LIMIT_OPERACJI_S = 120
MAKS_BLAD_B = 4096
# Tyle końca stderr programu na serwerze trafia do dziennika usługi, gdy operacja padła z kodem spoza umowy (wyjątek, kod 1): bez tego
# właściciel widział tylko „operacja nie powiodła się”, a przyczyna ginęła.
MAKS_KONCA_STDERR_B = 2048
ZNACZNIK_NIEZNANEJ_OPERACJI = b"invalid choice"
WAZNOSC_TOKENU_S = 60
MAKS_TOKENOW = 20
NIEPOPRAWNA_ODPOWIEDZ = "Serwer {serwer} zwrócił niepoprawną odpowiedź."
BRAK_ODPOWIEDZI = "Serwer {serwer} nie odpowiedział na czas."


@dataclass(frozen=True)
class Wynik:
    """Wynik jednorazowego uruchomienia: kod wyjścia oraz standardowe wyjście i standardowe wyjście błędów."""

    kod: int
    stdout: bytes
    stderr: bytes


@dataclass
class Pobranie:
    serwer: str
    sciezka: str
    zrodlo: str
    wygasa: float
    podglad: bool = False
    operacja: str = "pobierz"
    parametry: dict[str, Any] | None = None


def odmowa_modulu(kod_wyjscia: int, bledy: bytes, serwer: str, zrodlo: str | None = None, komunikat_bledu: str | None = None) -> BladAkcji:
    """Odmowa programu (kod 2, JSON na stderr), starsza wersja programu bez tej operacji (kod 2 i „invalid choice”) albo brak łączności z serwerem
    (kod 255) jako `BladAkcji` dla strony. Inny kod wyjścia (np. nieprzechwycony wyjątek programu, kod 1) to ogólny błąd z `komunikat_bledu`, a koniec
    stderr (po zasłonięciu sekretów) idzie do dziennika usługi pod `zrodlo`, jeśli je podano."""
    if kod_wyjscia == KOD_ODMOWY:
        try:
            dane = json.loads(bledy[:MAKS_BLAD_B])
            return BladAkcji(str(dane["kod"]), str(dane["komunikat"]))
        except (ValueError, KeyError, TypeError):
            pass
        # Starsza wersja programu nie zna nowej operacji: argparse odpowiada kodem 2 i tekstem „invalid choice”, nie JSON-em.
        if ZNACZNIK_NIEZNANEJ_OPERACJI in bledy[:MAKS_BLAD_B]:
            return BladAkcji("program-przestarzaly", f"Na serwerze {serwer} jest starsza wersja programu, która nie zna tej operacji.")
    if kod_wyjscia == KOD_BLEDU_SSH:
        return BladAkcji("serwer-niedostepny", f"Brak połączenia SSH z serwerem {serwer}.")
    if zrodlo is not None:
        koniec = maskuj_tekst(bledy[-MAKS_KONCA_STDERR_B:].decode("utf-8", "replace")).strip() or "(bez komunikatu na stderr)"
        dziennik.blad_zrodla(zrodlo, BladZrodla(f"program na serwerze {serwer} zakończył się kodem {kod_wyjscia}: {koniec}"))
    return BladAkcji("blad-wykonania", komunikat_bledu or f"Operacja na serwerze {serwer} nie powiodła się.")


def odpowiedz_json(wyjscie: bytes, serwer: str) -> dict[str, Any]:
    """Odpowiedź programu jako obiekt JSON; cokolwiek innego to `blad-wykonania`."""
    try:
        dane = json.loads(wyjscie)
    except ValueError as blad:
        raise BladAkcji("blad-wykonania", NIEPOPRAWNA_ODPOWIEDZ.format(serwer=serwer)) from blad
    if not isinstance(dane, dict):
        raise BladAkcji("blad-wykonania", NIEPOPRAWNA_ODPOWIEDZ.format(serwer=serwer))
    return dane


def zamknij_wyjscia(proces: subprocess.Popen[bytes]) -> None:
    """Usługa działa tygodniami: potoki zakończonego procesu zamyka od razu, nie czekając na odśmiecanie."""
    for potok in (proces.stdout, proces.stderr):
        if potok is not None:
            with contextlib.suppress(OSError):
                potok.close()


def uruchom_polecenie(polecenie: list[str], wejscie: bytes | None, limit_s: float, uruchom: Callable[..., subprocess.CompletedProcess[bytes]] | None = None) -> Wynik:
    """Jednorazowe uruchomienie `polecenie` z przechwyconym wyjściem; `wejscie` to cała treść standardowego wejścia (bez niego wejście jest puste).
    `subprocess.run` jest rozwiązane w chwili wywołania, więc testy podmieniają je w module `subprocess`. Wyjątki (`TimeoutExpired`, `OSError`) idą dalej."""
    opcje: dict[str, Any] = {"input": wejscie} if wejscie is not None else {"stdin": subprocess.DEVNULL}
    wynik = (uruchom or subprocess.run)(polecenie, capture_output=True, timeout=limit_s, env=SRODOWISKO_POLECEN, check=False, **opcje)
    return Wynik(wynik.returncode, wynik.stdout, wynik.stderr)


def polecenie_ssh(sasiad: Sasiad, polecenie: str) -> list[str]:
    """Stałe `polecenie` powłoki na sąsiedzie bez programu Danaco i bez sudo (programy mowy, sprawdzenie plików): `ssh_do` z konfiguracją sąsiada."""
    return ssh_do(sasiad, polecenie)


def _sasiad(ustawienia: Ustawienia, serwer: str, bez_wylaczonych: bool) -> Sasiad:
    sasiad = ustawienia.sasiad(serwer)
    if sasiad is None or not sasiad.ssh or (bez_wylaczonych and sasiad.wylaczony):
        raise BladAkcji("serwer-nieznany", f"Serwera {serwer} nie ma na liście{' albo jest wyłączony' if bez_wylaczonych else ''}.")
    return sasiad


class UstawienieWykonawcy:
    """Atrybut adaptera, który żyje w jego wykonawcy (np. `program_zdalny`): staging i testy podstawiają wartość na adapterze, a polecenia
    budowane przez wykonawcę ją widzą."""

    def __init__(self, nazwa: str) -> None:
        self.nazwa = nazwa

    def __get__(self, adapter: Any, typ: type | None = None) -> Any:
        return self if adapter is None else getattr(adapter.wykonawca, self.nazwa)

    def __set__(self, adapter: Any, wartosc: Any) -> None:
        setattr(adapter.wykonawca, self.nazwa, wartosc)


class WykonawcaZdalny:
    """Uruchamia podpolecenia programu `danaco-diagnostic` na tym albo na innym serwerze: `polecenie` buduje wiersz polecenia, `json` i `odczyt`
    wołają program z parametrami JSON, `uruchom` robi jednorazowe uruchomienie z przechwyconym wyjściem, a `otworz_strumien` i `wyslij`
    przesyłają pliki. Serwer wskazuje nazwa (`serwer`); ustawienia czyta się przy każdym wywołaniu, więc zmiana listy sąsiadów działa od razu."""

    def __init__(self, ustawienia: Callable[[], Ustawienia], *, uruchom_proces: Callable[..., subprocess.Popen] = subprocess.Popen,
                 uruchom_polecenie: Callable[..., subprocess.CompletedProcess[bytes]] | None = None) -> None:
        self._ustawienia = ustawienia
        self.uruchom_proces = uruchom_proces
        self.uruchom_polecenie = uruchom_polecenie
        # Program wykonujący polecenia na tym serwerze i na pozostałych; staging podstawia tu testowaną wersję zamiast zainstalowanej.
        self.program_lokalny: list[str] = [NAKLADKA]
        self.program_zdalny: list[str] = [NAKLADKA]

    # --- polecenie ------------------------------------------------------------------------------

    def polecenie(self, serwer: str, podpolecenie: str, argumenty: list[str], *, opis: str | None = None, limit_jednostki_s: float | None = None,
                  bez_wylaczonych: bool = False) -> list[str]:
        """Wiersz polecenia `<program> <podpolecenie> <argumenty>` bez danych: parametry operacji idą na standardowe wejście. Na tym serwerze
        `limit_jednostki_s` ogranicza życie jednostki (`RuntimeMaxSec`): zabicie klienta `systemd-run` nie zatrzymuje jednostki, a na innych serwerach
        operacja przerywa się po własnym terminie, bo zamknięte połączenie SSH nie kończy programu na drugim końcu. `bez_wylaczonych` odrzuca też
        sąsiada oznaczonego jako wyłączony."""
        ustawienia = self._ustawienia()
        if serwer == ustawienia.serwer:
            limit = [f"--property=RuntimeMaxSec={max(1, int(limit_jednostki_s))}"] if limit_jednostki_s is not None else []
            return [*URUCHOM_POZA_SANDBOX, f"--description=danaco-diagnostic-{opis or podpolecenie}", *limit, *self.program_lokalny, podpolecenie, *argumenty]
        return ssh_do(_sasiad(ustawienia, serwer, bez_wylaczonych), "sudo -n " + shlex.join([*self.program_zdalny, podpolecenie, *argumenty]))

    # --- proces i wywołanie JSON ----------------------------------------------------------------

    def proces(self, serwer: str, podpolecenie: str, argumenty: list[str], parametry: dict[str, Any], *, limit_jednostki_s: float | None = None) -> subprocess.Popen:
        """Uruchamia program i wysyła jego parametry jako pierwszy wiersz wejścia; dalsze bajty wejścia to dane operacji."""
        proces = self.uruchom_proces(self.polecenie(serwer, podpolecenie, argumenty, limit_jednostki_s=limit_jednostki_s),
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=SRODOWISKO_POLECEN)
        assert proces.stdin is not None
        try:
            # Czysty ASCII (\uXXXX): parametr ze znakiem zastępczym (np. „\udcff” z żądania) nie przerwie zapisu wyjątkiem kodowania,
            # który zostawiłby uruchomiony proces bez czytelnika jego wyjścia.
            proces.stdin.write(json.dumps(parametry).encode("ascii") + b"\n")
        except (BrokenPipeError, OSError):
            pass  # program zakończył się od razu; jego odmowa jest w kodzie wyjścia i na stderr
        return proces

    def json(self, serwer: str, podpolecenie: str, argumenty: list[str], parametry: dict[str, Any], wejscie: bytes | None = None,
             czas_s: float = LIMIT_OPERACJI_S, *, zrodlo: str | None = None, limit_jednostki_s: float | None = None) -> dict[str, Any]:
        """Jedno wywołanie programu z parametrami JSON i opcjonalnymi danymi po nich; odpowiedź to obiekt JSON z jego standardowego wyjścia.
        `zrodlo` (np. `pliki-lista`) nazywa wpis w dzienniku usługi, gdy program padł z kodem spoza umowy."""
        proces = self.proces(serwer, podpolecenie, argumenty, parametry, limit_jednostki_s=limit_jednostki_s)
        try:
            wyjscie, bledy = proces.communicate(wejscie or b"", timeout=czas_s)
        except subprocess.TimeoutExpired as blad:
            proces.kill()
            proces.communicate()
            raise BladAkcji("blad-wykonania", BRAK_ODPOWIEDZI.format(serwer=serwer)) from blad
        if proces.returncode != 0:
            raise odmowa_modulu(proces.returncode, bledy, serwer, zrodlo)
        return odpowiedz_json(wyjscie, serwer)

    def odczyt(self, serwer: str, podpolecenie: str, argumenty: list[str], parametry: dict[str, Any], wejscie: bytes | None = None,
               czas_s: float = LIMIT_OPERACJI_S, *, zrodlo: str | None = None, limit_jednostki_s: float | None = None) -> dict[str, Any]:
        """`json` z jednym ponowieniem po zerwanym połączeniu (kod 255): tylko dla operacji, których powtórzenie niczego nie zmienia."""
        try:
            return self.json(serwer, podpolecenie, argumenty, parametry, wejscie, czas_s, zrodlo=zrodlo, limit_jednostki_s=limit_jednostki_s)
        except BladAkcji as blad:
            if blad.kod != "serwer-niedostepny":
                raise
        return self.json(serwer, podpolecenie, argumenty, parametry, wejscie, czas_s, zrodlo=zrodlo, limit_jednostki_s=limit_jednostki_s)

    # --- uruchomienie jednorazowe ----------------------------------------------------------------

    def uruchom(self, serwer: str, podpolecenie: str, argumenty: list[str], *, wejscie: bytes | None = None, limit_s: float, bez_wylaczonych: bool = False,
                kod_przekroczenia: str = "blad-wykonania") -> Wynik:
        """Jednorazowe uruchomienie z przechwyconym wyjściem (`Wynik`); dane i parametry, jeśli są, idą w `wejscie` albo w `argumenty`.
        Przekroczenie czasu to `BladAkcji` z kodem `kod_przekroczenia`, a niemożność uruchomienia procesu — `serwer-niedostepny`; interpretację
        kodu wyjścia zostawia wołającemu (`odmowa_modulu`)."""
        polecenie = self.polecenie(serwer, podpolecenie, argumenty, bez_wylaczonych=bez_wylaczonych)
        try:
            return uruchom_polecenie(polecenie, wejscie, limit_s, self.uruchom_polecenie)
        except subprocess.TimeoutExpired as blad:
            raise BladAkcji(kod_przekroczenia, BRAK_ODPOWIEDZI.format(serwer=serwer)) from blad
        except OSError as blad:
            cel = "uruchomić polecenia na tym serwerze" if serwer == self._ustawienia().serwer else f"połączyć z serwerem {serwer} przez SSH"
            raise BladAkcji("serwer-niedostepny", f"Nie udało się {cel}.") from blad

    # --- strumienie --------------------------------------------------------------------------------

    def otworz_strumien(self, serwer: str, podpolecenie: str, argumenty: list[str], parametry: dict[str, Any], *, zrodlo: str) -> tuple[subprocess.Popen, dict[str, Any]]:
        """Proces wypisujący dane i ich nagłówek (nazwa, rozmiar); dane czyta się dalej z `proces.stdout`. Gdy nagłówka nie ma, program odmówił."""
        proces = self.proces(serwer, podpolecenie, argumenty, parametry)
        assert proces.stdin is not None and proces.stdout is not None and proces.stderr is not None
        with contextlib.suppress(OSError):
            proces.stdin.close()
        naglowek = proces.stdout.readline(MAKS_BLAD_B)
        try:
            dane = json.loads(naglowek)
            if isinstance(dane, dict) and isinstance(dane.get("rozmiar"), int) and isinstance(dane.get("nazwa"), str):
                return proces, dane
        except ValueError:
            pass
        bledy = proces.stderr.read(MAKS_BLAD_B)
        try:
            proces.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proces.kill()
            proces.wait()
        zamknij_wyjscia(proces)
        raise odmowa_modulu(proces.returncode, bledy, serwer, zrodlo)

    def wyslij(self, serwer: str, podpolecenie: str, argumenty: list[str], parametry: dict[str, Any], dane: IO[bytes], rozmiar: int, czas_s: float,
               *, zrodlo: str, maks_b: int) -> dict[str, Any]:
        """Przekazuje `rozmiar` bajtów z `dane` (treść żądania HTTP) na wejście programu po wierszu z parametrami; bez trzymania całości w pamięci.
        Rozmiar spoza zakresu 0…`maks_b` to `za-duzy`; zerwane przesyłanie to `przerwane`."""
        if rozmiar < 0 or rozmiar > maks_b:
            raise BladAkcji("za-duzy", f"Plik jest za duży (limit {maks_b / 1000 ** 3:g} GB).")
        proces = self.proces(serwer, podpolecenie, argumenty, parametry)
        assert proces.stdin is not None and proces.stdout is not None and proces.stderr is not None
        bledy: list[bytes] = []
        czytnik = threading.Thread(target=lambda: bledy.append(proces.stderr.read()), daemon=True)  # type: ignore[union-attr]
        czytnik.start()
        pozostalo = rozmiar
        przerwane = False
        try:
            while pozostalo > 0:
                kawalek = dane.read(min(1024 * 1024, pozostalo))
                if not kawalek:
                    break
                proces.stdin.write(kawalek)
                pozostalo -= len(kawalek)
        except BrokenPipeError:
            pass  # program na serwerze odmówił (np. plik istnieje) — powód jest w jego odpowiedzi
        except (OSError, ValueError):
            przerwane = True  # przeglądarka przestała wysyłać (koniec czasu gniazda albo zerwane połączenie)
        finally:
            with contextlib.suppress(OSError):
                proces.stdin.close()
        if przerwane:
            proces.kill()
            proces.wait()
            czytnik.join(5)
            zamknij_wyjscia(proces)
            raise BladAkcji("przerwane", "Przesyłanie zostało przerwane.")
        wyniki: list[bytes] = []
        czytnik_wyniku = threading.Thread(target=lambda: wyniki.append(proces.stdout.read()), daemon=True)  # type: ignore[union-attr]
        czytnik_wyniku.start()
        czytnik_wyniku.join(czas_s)
        if czytnik_wyniku.is_alive():
            proces.kill()
            proces.wait()
            czytnik_wyniku.join(5)
            czytnik.join(5)
            zamknij_wyjscia(proces)
            raise BladAkcji("blad-wykonania", BRAK_ODPOWIEDZI.format(serwer=serwer))
        proces.wait()
        czytnik.join(5)
        zamknij_wyjscia(proces)
        if proces.returncode != 0:
            raise odmowa_modulu(proces.returncode, b"".join(bledy), serwer, zrodlo)
        if pozostalo > 0:
            raise BladAkcji("przerwane", "Przesyłanie zostało przerwane.")
        try:
            return json.loads(b"".join(wyniki))
        except ValueError as blad:
            raise BladAkcji("blad-wykonania", NIEPOPRAWNA_ODPOWIEDZ.format(serwer=serwer)) from blad


class OperacjeSerwerow:
    """Operacje jednego podpolecenia programu (`grupa`) zlecane serwerowi: wywołania JSON z ponawianiem odczytów, jednorazowe tokeny pobrań
    i otwieranie pobrania strumieniem. Podklasa (`PlikiSerwerow`, `PocztaSerwerow`) podaje `grupa` i listy operacji, a samo wykonanie idzie przez
    `WykonawcaZdalny`.

    `sasiedzi` przyjmuje się dla zgodności wywołań (usługa, testy): wykonawca nie korzysta z trwałego połączenia SSH (opis w module)."""

    grupa = ""
    operacje_do_odczytu: frozenset[str] = frozenset()
    operacje_z_limitem_jednostki: frozenset[str] = frozenset()
    program_lokalny = UstawienieWykonawcy("program_lokalny")
    program_zdalny = UstawienieWykonawcy("program_zdalny")
    _uruchom = UstawienieWykonawcy("uruchom_proces")

    def __init__(self, ustawienia: Callable[[], Ustawienia], sasiedzi: object = None, zegar: Callable[[], float] = time.monotonic,
                 uruchom: Callable[..., subprocess.Popen] = subprocess.Popen, *, wykonawca: WykonawcaZdalny | None = None) -> None:
        self._ustawienia = ustawienia
        self.wykonawca = wykonawca or WykonawcaZdalny(ustawienia, uruchom_proces=uruchom)
        self._zegar = zegar
        self._blokada = threading.Lock()
        self._pobrania: OrderedDict[str, Pobranie] = OrderedDict()

    def _limit_jednostki(self, operacja: str, limit_s: float | None) -> float | None:
        return limit_s if limit_s is not None and operacja in self.operacje_z_limitem_jednostki else None

    def polecenie(self, serwer: str, operacja: str, limit_s: float | None = None) -> list[str]:
        """Wiersz polecenia bez danych; `limit_s` dla operacji z `operacje_z_limitem_jednostki` ogranicza życie jednostki na tym serwerze."""
        return self.wykonawca.polecenie(serwer, self.grupa, [operacja, ARGUMENT_PARAMETROW], limit_jednostki_s=self._limit_jednostki(operacja, limit_s))

    def json(self, serwer: str, operacja: str, parametry: dict[str, Any], wejscie: bytes | None = None, czas_s: float = LIMIT_OPERACJI_S) -> dict[str, Any]:
        wywolanie = self.wykonawca.odczyt if operacja in self.operacje_do_odczytu else self.wykonawca.json
        return wywolanie(serwer, self.grupa, [operacja, ARGUMENT_PARAMETROW], parametry, wejscie, czas_s,
                         zrodlo=f"{self.grupa}-{operacja}", limit_jednostki_s=self._limit_jednostki(operacja, czas_s))

    # --- pobieranie -----------------------------------------------------------------------------

    def token_pobrania(self, serwer: str, sciezka: str, zrodlo: str, podglad: bool = False, operacja: str = "pobierz",
                       parametry: dict[str, Any] | None = None) -> str:
        token = secrets.token_urlsafe(24)
        with self._blokada:
            teraz = self._zegar()
            for stary in [t for t, p in self._pobrania.items() if p.wygasa <= teraz]:
                del self._pobrania[stary]
            while len(self._pobrania) >= MAKS_TOKENOW:
                self._pobrania.popitem(last=False)
            self._pobrania[token] = Pobranie(serwer, sciezka, zrodlo, teraz + WAZNOSC_TOKENU_S, podglad, operacja, parametry)
        return token

    def odbierz_pobranie(self, token: str, zrodlo: str) -> Pobranie:
        with self._blokada:
            pobranie = self._pobrania.pop(token, None)
        if pobranie is None or pobranie.wygasa <= self._zegar() or pobranie.zrodlo != zrodlo:
            raise BladAkcji("token-niewazny", "Link do pobrania wygasł. Kliknij „Pobierz” jeszcze raz.")
        return pobranie

    def otworz_pobranie(self, pobranie: Pobranie) -> tuple[subprocess.Popen, dict[str, Any]]:
        """Proces wypisujący plik i jego nagłówek (nazwa, rozmiar); dane czyta się dalej z `proces.stdout`."""
        parametry = pobranie.parametry or {"sciezka": pobranie.sciezka, **({"podglad": True} if pobranie.podglad else {})}
        return self.wykonawca.otworz_strumien(pobranie.serwer, self.grupa, [pobranie.operacja, ARGUMENT_PARAMETROW], parametry,
                                              zrodlo=f"{self.grupa}-{pobranie.operacja}")
