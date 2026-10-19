"""Wspólne operacje git na repozytorium w katalogu serwera: stan, historia pliku, treść pliku w rewizji, różnica dwóch treści,
zatwierdzenie jednego pliku, cofnięcie rewizji commitem odwracającym i odczyt pliku roboczego.

Moduł jest ogólny (nie zna układu repozytorium konfiguracji), żeby korzystały z niego kolejne funkcje programu zapisujące
pliki repozytoriów (konfiguracja miejsc, dokumentacja). Wszystkie operacje działają jako root, więc:
- repozytorium otwiera się raz (`otworz_repozytorium`): katalog główny bez dowiązań (`eksplorator.otworz_katalog`), `.git` jako
  prawdziwy katalog, a ścieżka katalogu głównego musi być taka, że nikt poza zaufanymi kontami nie podmieni jej członów;
- git dostaje jawne `--git-dir` i `--work-tree`, konfigurację tylko z wiersza poleceń (bez plików użytkownika i systemu), bez
  haków, monitora systemu plików, zewnętrznych programów różnic i bez rozwijania wzorców w ścieżkach;
- pliki robocze czyta się i zapisuje względem deskryptorów katalogów otwartych bez podążania za dowiązaniami;
- rewizja z żądania jest rozwiązywana do pełnego skrótu, zanim trafi do dalszych poleceń.
Błędy to `BladPliku` (kod i komunikat po polsku), więc przechodzą przez te same ścieżki odmów co operacje eksploratora.
"""

import contextlib
import fcntl
import os
import re
import shutil
import stat
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from .. import eksplorator
from ..eksplorator import FLAGI_KATALOGU, BladPliku, Katalog

KATALOGI_PROGRAMOW = "/usr/local/bin:/usr/bin:/bin"
LIMIT_GIT_S = 30
MAKS_DLUGOSC_SCIEZKI_REPOZYTORIUM = 1024
MAKS_DLUGOSC_KOMUNIKATU = 4000
MAKS_BLAD_GIT = 600
MAKS_PLIKOW_LISTY = 20000
MAKS_ZMIAN_STANU = 2000
MAKS_ZMIAN_ROBOCZYCH = 100000
MAKS_PLIKOW_REWIZJI = 500
DOMYSLNY_LIMIT_HISTORII = 50
MAKS_LIMIT_HISTORII = 200
MAKS_WIERSZY_ROZNICY = 40000
PUSTE_DRZEWO = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
# Dopasowanie całego tekstu (`fullmatch`): `$` przepuszczałoby też rewizję zakończoną znakiem nowego wiersza.
WZOR_REWIZJI = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/~^-]{0,99}")
WZOR_SKROTU = re.compile(r"^[0-9a-f]{40}$")
WZOR_NAGLOWKA_FRAGMENTU = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
WZOR_ZNAKU_STERUJACEGO = re.compile(r"[\x00-\x1f\x7f]")
# Ustawienia, którymi konfiguracja repozytorium potrafi uruchomić program (filtry zapisu i odczytu plików, sterowniki scalania, programy
# różnic). Wiersz poleceń wyłącza tylko wskazane ustawienia, a nazwy filtrów i sterowników zależą od repozytorium, więc takie repozytorium jest odrzucane.
WZOR_URUCHAMIAJACEGO_USTAWIENIA = re.compile(
    r"^(?:filter\..+\.(?:clean|smudge|process)|merge\..+\.driver|diff\..+\.(?:command|textconv)|remote\..+\.(?:receivepack|uploadpack|vcs))$", re.S)
OPERACJE_W_TOKU = (
    ("MERGE_HEAD", "łączenie gałęzi (merge)"), ("CHERRY_PICK_HEAD", "przenoszenie jednej zmiany (cherry-pick)"), ("REVERT_HEAD", "cofanie zmiany (revert)"),
    ("rebase-merge", "przenoszenie zmian (rebase)"), ("rebase-apply", "przenoszenie zmian (rebase)"), ("BISECT_LOG", "szukanie błędnej zmiany (bisect)"),
)
NAZWA_BLOKADY = "danaco-diagnostic.blokada"
SEPARATOR_REKORDU = "\x1e"
SEPARATOR_POLA = "\x1f"
FORMAT_HISTORII = f"--format={SEPARATOR_REKORDU}%H{SEPARATOR_POLA}%P{SEPARATOR_POLA}%an{SEPARATOR_POLA}%ae{SEPARATOR_POLA}%aI{SEPARATOR_POLA}%s"
RODZAJE_ZMIAN = {"A": "dodany", "M": "zmieniony", "D": "usuniety", "R": "przeniesiony", "C": "skopiowany", "T": "zmieniony typ"}


@dataclass(frozen=True)
class Autor:
    nazwa: str
    email: str


@dataclass(frozen=True)
class Repozytorium:
    katalog: Katalog
    autor: Autor
    program: str

    @property
    def korzen(self) -> str:
        return self.katalog.rzeczywista


@dataclass(frozen=True)
class OdczytRoboczy:
    tresc: bytes
    wersja: str


def sciezka_repozytorium(tekst: Any, zakazane_pierwsze_czlony: frozenset[str] = frozenset()) -> str:
    """Ścieżka względna w kanonicznej postaci (bez `.`, `..`, pustych członów i ukośnika na końcu), bez `.git` i bez zakazanych katalogów."""
    if not isinstance(tekst, str) or not tekst or len(tekst) > MAKS_DLUGOSC_SCIEZKI_REPOZYTORIUM or tekst.startswith("/") \
            or WZOR_ZNAKU_STERUJACEGO.search(tekst):
        raise BladPliku("sciezka-niepoprawna", "Niepoprawna ścieżka pliku w repozytorium.")
    czlony = tekst.split("/")
    if any(czlon in ("", ".", "..") for czlon in czlony):
        raise BladPliku("sciezka-niepoprawna", "Niepoprawna ścieżka pliku w repozytorium.")
    if any(czlon.lower() == ".git" for czlon in czlony) or czlony[0] in zakazane_pierwsze_czlony:
        raise BladPliku("sciezka-chroniona", f"Ścieżka {tekst} jest niedostępna.")
    return tekst


def komunikat_zatwierdzenia(tekst: Any) -> str:
    if not isinstance(tekst, str) or not tekst.strip():
        raise BladPliku("dane-niepoprawne", "Podaj opis zmiany (komunikat zatwierdzenia).")
    oczyszczony = tekst.replace("\r\n", "\n").strip()
    if "\x00" in oczyszczony or len(oczyszczony) > MAKS_DLUGOSC_KOMUNIKATU:
        raise BladPliku("dane-niepoprawne", f"Opis zmiany jest za długi (limit {MAKS_DLUGOSC_KOMUNIKATU} znaków) albo zawiera niedozwolone znaki.")
    return oczyszczony + "\n"


def _program_git() -> str:
    program = shutil.which("git", path=KATALOGI_PROGRAMOW)
    if program is None:
        raise BladPliku("narzedzie-niedostepne", "Na tym serwerze nie ma programu git.")
    return program


def _srodowisko(zapis: bool, autor: Autor | None, wzorce_literalne: bool = True, dodatkowe: dict[str, str] | None = None) -> dict[str, str]:
    srodowisko = {
        "PATH": KATALOGI_PROGRAMOW, "LC_ALL": "C.UTF-8", "HOME": "/nonexistent", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0", "GIT_EDITOR": "true", "GIT_PAGER": "cat",
    }
    if wzorce_literalne:
        srodowisko["GIT_LITERAL_PATHSPECS"] = "1"
    if not zapis:
        srodowisko["GIT_OPTIONAL_LOCKS"] = "0"
    if autor is not None:
        srodowisko.update({"GIT_AUTHOR_NAME": autor.nazwa, "GIT_AUTHOR_EMAIL": autor.email, "GIT_COMMITTER_NAME": autor.nazwa, "GIT_COMMITTER_EMAIL": autor.email})
    if dodatkowe:
        srodowisko.update(dodatkowe)
    return srodowisko


def otworz_repozytorium(stos: contextlib.ExitStack, sciezka: str, autor: Autor) -> Repozytorium:
    """Repozytorium w katalogu `sciezka`, który ma być jego katalogiem głównym (z prawdziwym katalogiem `.git`)."""
    try:
        katalog = eksplorator.otworz_katalog(stos, sciezka)
    except BladPliku as blad:
        if blad.kod in ("nie-ma", "nie-katalog"):
            raise BladPliku("konfiguracja-niedostepna", f"Na tym serwerze nie ma repozytorium konfiguracji ({sciezka}).") from blad
        raise
    try:
        st = os.stat(".git", dir_fd=katalog.fd, follow_symlinks=False)
    except OSError as blad:
        raise BladPliku("konfiguracja-niedostepna", f"Katalog {sciezka} nie jest repozytorium git.") from blad
    if not stat.S_ISDIR(st.st_mode):
        raise BladPliku("konfiguracja-niedostepna", f"Katalog {sciezka} nie jest repozytorium git.")
    if not eksplorator.nazwy_zmienia_tylko_zaufany(katalog):
        raise BladPliku("katalog-niebezpieczny", f"Ścieżka {katalog.rzeczywista} leży w katalogu, w którym nazwy mogą zmieniać inne konta.")
    repo = Repozytorium(katalog, autor, _program_git())
    _odmow_uruchamiajacej_konfiguracji(repo)
    return repo


def _odmow_uruchamiajacej_konfiguracji(repo: Repozytorium) -> None:
    nazwy = uruchom(repo, ["config", "--list", "--name-only", "-z"], kody=(0, 1)).stdout.decode("utf-8", errors="replace").split("\x00")
    uruchamiajace = sorted({n for n in nazwy if WZOR_URUCHAMIAJACEGO_USTAWIENIA.match(n)})
    if uruchamiajace:
        raise BladPliku("katalog-niebezpieczny", "Konfiguracja repozytorium uruchamia programy przy odczycie lub zapisie plików "
                        f"({', '.join(uruchamiajace[:5])}), więc program nie pracuje na tym repozytorium.")


def uruchom(repo: Repozytorium, argumenty: list[str], *, wejscie: bytes | None = None, zapis: bool = False, limit_s: float = LIMIT_GIT_S,
            kody: tuple[int, ...] = (0,), z_autorem: bool = False, wzorce_literalne: bool = True, ustawienia: tuple[str, ...] = (),
            srodowisko: dict[str, str] | None = None) -> subprocess.CompletedProcess[bytes]:
    """Polecenie git w repozytorium; kod wyjścia spoza `kody` to `BladPliku("git-blad")` z początkiem komunikatu błędu git.
    `ustawienia` (wpisy `klucz=wartość`, po jednym `-c` na wpis) i `srodowisko` służą poleceniom sieciowym, które muszą dodatkowo zastąpić ustawienia
    repozytorium uruchamiające programy (pomocnik poświadczeń, `core.askPass`) i podać katalog konfiguracji poświadczeń."""
    polecenie = [
        repo.program, "--git-dir", os.path.join(repo.korzen, ".git"), "--work-tree", repo.korzen,
        "-c", "core.quotepath=off", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "core.pager=cat",
        "-c", f"safe.directory={repo.korzen}", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false",
        *(argument for wpis in ustawienia for argument in ("-c", wpis)), *argumenty,
    ]
    try:
        wynik = subprocess.run(polecenie, input=wejscie, capture_output=True, timeout=limit_s, check=False, cwd=repo.korzen,
                               env=_srodowisko(zapis, repo.autor if z_autorem else None, wzorce_literalne, srodowisko))
    except subprocess.TimeoutExpired as blad:
        raise BladPliku("limit-czasu", f"Polecenie git {argumenty[0]} trwało ponad {int(limit_s)} s.") from blad
    if wynik.returncode not in kody:
        opis = wynik.stderr.decode("utf-8", errors="replace").strip()[:MAKS_BLAD_GIT]
        raise BladPliku("git-blad", f"Polecenie git {argumenty[0]} nie powiodło się: {opis}")
    return wynik


def rozwiaz_rewizje(repo: Repozytorium, tekst: Any) -> str:
    """Pełny skrót rewizji (zatwierdzenia) z nazwy, skrótu albo względnego zapisu (`HEAD~2`)."""
    if not isinstance(tekst, str) or not WZOR_REWIZJI.fullmatch(tekst) or ".." in tekst:
        raise BladPliku("rewizja-niepoprawna", "Niepoprawna wersja zmiany.")
    wynik = uruchom(repo, ["rev-parse", "--verify", "--quiet", "--end-of-options", tekst + "^{commit}"], kody=(0, 1))
    skrot = wynik.stdout.decode("ascii", errors="replace").strip()
    if wynik.returncode != 0 or not WZOR_SKROTU.match(skrot):
        raise BladPliku("rewizja-nieznana", f"Nie ma wersji zmiany „{tekst}”.")
    return skrot


def operacja_w_toku(repo: Repozytorium) -> str | None:
    for plik, nazwa in OPERACJE_W_TOKU:
        if os.path.lexists(os.path.join(repo.korzen, ".git", plik)):
            return nazwa
    return None


def galaz(repo: Repozytorium) -> str | None:
    wynik = uruchom(repo, ["symbolic-ref", "--quiet", "--short", "HEAD"], kody=(0, 1))
    return wynik.stdout.decode("utf-8", errors="replace").strip() if wynik.returncode == 0 else None


def _wpis_rewizji(rekord: str) -> dict[str, Any]:
    pola = rekord.split(SEPARATOR_POLA)
    if len(pola) < 6:
        raise BladPliku("git-blad", "Git zwrócił niepoprawny opis wersji zmiany.")
    skrot, rodzice, autor, email, czas, temat = pola[:6]
    return {"rewizja": skrot, "rodzice": rodzice.split(), "autor": autor, "email": email, "czas": czas, "temat": temat}


def glowa(repo: Repozytorium) -> dict[str, Any] | None:
    wynik = uruchom(repo, ["log", "-1", FORMAT_HISTORII], kody=(0, 128))
    if wynik.returncode != 0:
        return None
    tekst = wynik.stdout.decode("utf-8", errors="replace").strip(SEPARATOR_REKORDU + "\n")
    return _wpis_rewizji(tekst) if tekst else None


def _rozbierz_status(dane: bytes) -> list[dict[str, str]]:
    """Wpisy `git status --porcelain=v1 -z`: `XY ścieżka`, a dla zmiany nazwy po nowej ścieżce następuje stara."""
    pola = dane.decode("utf-8", errors="replace").split("\x00")
    wpisy: list[dict[str, str]] = []
    indeks = 0
    while indeks < len(pola):
        pole = pola[indeks]
        indeks += 1
        if len(pole) < 4:
            continue
        wpis = {"indeks": pole[0], "robocza": pole[1], "sciezka": pole[3:]}
        if pole[0] in "RC" or pole[1] in "RC":
            wpis["poprzednia"] = pola[indeks] if indeks < len(pola) else ""
            indeks += 1
        wpisy.append(wpis)
    return wpisy


def _rodzaj_stanu(indeks: str, robocza: str) -> str:
    if indeks == "?" and robocza == "?":
        return "nieskladowany"
    if "U" in (indeks, robocza) or (indeks, robocza) in (("A", "A"), ("D", "D")):
        return "konflikt"
    glowny = robocza if robocza != " " else indeks
    return RODZAJE_ZMIAN.get(glowny, "zmieniony")


def zmiany_robocze(repo: Repozytorium) -> list[dict[str, Any]]:
    wynik = uruchom(repo, ["status", "--porcelain=v1", "-z", "--untracked-files=all"])
    wpisy = _rozbierz_status(wynik.stdout)
    if len(wpisy) > MAKS_ZMIAN_ROBOCZYCH:
        raise BladPliku("limit-wpisow", f"Repozytorium ma ponad {MAKS_ZMIAN_ROBOCZYCH} niezatwierdzonych zmian.")
    return [{**{k: v for k, v in w.items() if k in ("sciezka", "poprzednia")}, "rodzaj": _rodzaj_stanu(w["indeks"], w["robocza"]),
             "w_indeksie": w["indeks"] not in (" ", "?")} for w in wpisy]


def stan(repo: Repozytorium) -> dict[str, Any]:
    """Gałąź, ostatnia rewizja, niezatwierdzone zmiany, operacja w toku i liczba rewizji przed zdalnym `origin` oraz za nim (z lokalnych odwołań)."""
    nazwa_galezi = galaz(repo)
    zmiany = zmiany_robocze(repo)
    wynik: dict[str, Any] = {
        "korzen": repo.korzen, "galaz": nazwa_galezi, "glowa": glowa(repo), "zmiany": zmiany[:MAKS_ZMIAN_STANU], "liczba_zmian": len(zmiany),
        "zmiany_obcieto": len(zmiany) > MAKS_ZMIAN_STANU, "czysto": not zmiany,
        "operacja_w_toku": operacja_w_toku(repo), "przed_origin": None, "za_origin": None,
    }
    if nazwa_galezi is not None:
        liczby = uruchom(repo, ["rev-list", "--left-right", "--count", f"HEAD...refs/remotes/origin/{nazwa_galezi}"], kody=(0, 128))
        czesci = liczby.stdout.split()
        if liczby.returncode == 0 and len(czesci) == 2:
            wynik["przed_origin"], wynik["za_origin"] = int(czesci[0]), int(czesci[1])
    return wynik


def czy_ignorowany(repo: Repozytorium, sciezka: str) -> bool:
    # `check-ignore` przyjmuje nazwy plików, nie wzorce, i odmawia pracy przy wymuszonych wzorcach dosłownych.
    wynik = uruchom(repo, ["check-ignore", "-q", "--", sciezka], kody=(0, 1, 128), wzorce_literalne=False)
    if wynik.returncode == 128:
        if b"symbolic link" in wynik.stderr:
            raise BladPliku("dowiazanie", f"Ścieżka {sciezka} prowadzi przez dowiązanie symboliczne.")
        raise BladPliku("git-blad", "Polecenie git check-ignore nie powiodło się: " + wynik.stderr.decode("utf-8", errors="replace").strip()[:MAKS_BLAD_GIT])
    return wynik.returncode == 0


def lista_plikow(repo: Repozytorium, rewizja: str | None, prefiks: str | None = None) -> dict[str, Any]:
    """Pliki repozytorium: z rewizji (`rewizja` to pełny skrót) albo robocze (zatwierdzone i nowe, bez ignorowanych)."""
    wzorzec = ["--", prefiks] if prefiks else []
    if rewizja is None:
        wynik = uruchom(repo, ["ls-files", "-z", "--cached", "--others", "--exclude-standard", *wzorzec])
    else:
        wynik = uruchom(repo, ["ls-tree", "-r", "-z", "--name-only", rewizja, *wzorzec])
    sciezki = sorted({s for s in wynik.stdout.decode("utf-8", errors="replace").split("\x00") if s})
    return {"pliki": sciezki[:MAKS_PLIKOW_LISTY], "obcieto": len(sciezki) > MAKS_PLIKOW_LISTY}


def _rekordy_historii(dane: bytes) -> list[tuple[dict[str, Any], list[str]]]:
    rekordy = []
    for blok in dane.decode("utf-8", errors="replace").split(SEPARATOR_REKORDU):
        if not blok.strip():
            continue
        naglowek, _, reszta = blok.partition("\n")
        rekordy.append((_wpis_rewizji(naglowek), [w for w in reszta.split("\n") if w]))
    return rekordy


def _zmiana_pliku(wiersze: list[str]) -> tuple[str | None, str | None]:
    """Rodzaj zmiany i ścieżka sprzed zmiany nazwy z wierszy `--name-status` jednej rewizji (przy śledzeniu jest tam jeden plik)."""
    for wiersz in wiersze:
        pola = wiersz.split("\t")
        if len(pola) >= 2 and pola[0][:1] in RODZAJE_ZMIAN:
            return pola[0][:1], (pola[1] if pola[0][:1] in "RC" and len(pola) >= 3 else None)
    return None, None


def _historia_sciezki(repo: Repozytorium, start: str | None, sciezka: str, limit: int, pomin: int, sledz: bool) -> list[dict[str, Any]]:
    argumenty = ["log", FORMAT_HISTORII, "--name-status", "-M", f"--max-count={limit}", f"--skip={pomin}"]
    if sledz:
        argumenty.append("--follow")
    argumenty += [start, "--", sciezka] if start else ["--", sciezka]
    wpisy = []
    aktualna = sciezka
    for wpis, wiersze in _rekordy_historii(uruchom(repo, argumenty, limit_s=60).stdout):
        rodzaj, poprzednia = _zmiana_pliku(wiersze)
        wpis["sciezka"] = aktualna
        if rodzaj is not None:
            wpis["zmiana"] = RODZAJE_ZMIAN[rodzaj]
        if poprzednia is not None:
            wpis["poprzednia_sciezka"] = poprzednia
            aktualna = poprzednia
        wpisy.append(wpis)
    return wpisy


def _rewizja_dodania(repo: Repozytorium, sciezka: str) -> dict[str, Any] | None:
    """Ostatnia rewizja na pierwszej linii rodziców, w której plik został dodany."""
    wynik = uruchom(repo, ["log", "-m", "--first-parent", "--diff-filter=A", FORMAT_HISTORII, "-1", "--", sciezka], limit_s=60)
    rekordy = _rekordy_historii(wynik.stdout)
    return rekordy[0][0] if rekordy else None


def historia(repo: Repozytorium, sciezka: str | None, limit: int = DOMYSLNY_LIMIT_HISTORII, pomin: int = 0) -> dict[str, Any]:
    """Rewizje od najnowszej, dla pliku (ze śledzeniem zmian nazwy) albo całego repozytorium. Katalogi dołączone do repozytorium
    scaleniem poddrzewa (`git subtree add`) mają dalszą historię pod ścieżką bez przedrostka katalogu: gdy plik został dodany
    takim scaleniem, historia ze scalonej gałęzi jest doklejana za rewizją scalenia, a jej wpisy mają `przed_polaczeniem: true`
    i własną `sciezka`. Samo śledzenie zmian nazwy git urywa na scaleniu, dlatego rewizja scalenia jest dodawana jawnie."""
    if not 1 <= limit <= MAKS_LIMIT_HISTORII or pomin < 0:
        raise BladPliku("dane-niepoprawne", "Niepoprawny zakres historii.")
    potrzeba = pomin + limit + 1
    if sciezka is None:
        wpisy = [w for w, _ in _rekordy_historii(uruchom(repo, ["log", FORMAT_HISTORII, f"--max-count={potrzeba}"], limit_s=60).stdout)]
    else:
        wpisy = _historia_sciezki(repo, None, sciezka, potrzeba, 0, sledz=True)
        if len(wpisy) < potrzeba and "/" in sciezka:
            wpisy = _dolacz_historie_poddrzewa(repo, sciezka, wpisy, potrzeba)
    wybrane = wpisy[pomin:pomin + limit]
    return {"wpisy": wybrane, "wiecej": len(wpisy) > pomin + limit}


def _dolacz_historie_poddrzewa(repo: Repozytorium, sciezka: str, wpisy: list[dict[str, Any]], potrzeba: int) -> list[dict[str, Any]]:
    dodanie = _rewizja_dodania(repo, sciezka)
    if dodanie is None or len(dodanie["rodzice"]) < 2:
        return wpisy
    if all(w["rewizja"] != dodanie["rewizja"] for w in wpisy):
        wpisy = [*wpisy, {**dodanie, "sciezka": sciezka, "zmiana": "dodany"}]
    dalsze = _historia_sciezki(repo, dodanie["rodzice"][1], sciezka.split("/", 1)[1], max(1, potrzeba - len(wpisy)), 0, sledz=True)
    return [*wpisy, *({**w, "przed_polaczeniem": True} for w in dalsze)]


def pliki_rewizji(repo: Repozytorium, skrot: str) -> list[dict[str, Any]]:
    """Pliki zmienione przez rewizję względem pierwszego rodzica (dla pierwszej rewizji względem pustego drzewa), z liczbą dodanych i usuniętych wierszy."""
    rodzic = uruchom(repo, ["rev-parse", "--verify", "--quiet", skrot + "^1"], kody=(0, 1))
    baza = rodzic.stdout.decode("ascii", errors="replace").strip() if rodzic.returncode == 0 else PUSTE_DRZEWO
    stale = ["diff", "-M", "-z", "--no-ext-diff", "--no-textconv"]
    statusy = uruchom(repo, [*stale, "--name-status", baza, skrot], limit_s=60).stdout.decode("utf-8", errors="replace").split("\x00")
    liczby = uruchom(repo, [*stale, "--numstat", baza, skrot], limit_s=60).stdout.decode("utf-8", errors="replace").split("\x00")
    pliki: dict[str, dict[str, Any]] = {}
    indeks = 0
    while indeks < len(statusy) and statusy[indeks]:
        kod = statusy[indeks]
        indeks += 1
        sciezki = statusy[indeks:indeks + (2 if kod[0] in "RC" else 1)]
        indeks += len(sciezki)
        wpis: dict[str, Any] = {"sciezka": sciezki[-1], "zmiana": RODZAJE_ZMIAN.get(kod[0], "zmieniony"), "dodane": None, "usuniete": None}
        if len(sciezki) == 2:
            wpis["poprzednia_sciezka"] = sciezki[0]
        pliki[wpis["sciezka"]] = wpis
    indeks = 0
    while indeks < len(liczby) and liczby[indeks]:
        dodane, usuniete, sciezka = (liczby[indeks].split("\t", 2) + ["", "", ""])[:3]
        indeks += 1
        if not sciezka:
            sciezka = liczby[indeks + 1] if indeks + 1 < len(liczby) else ""
            indeks += 2
        if sciezka in pliki and dodane.isdigit() and usuniete.isdigit():
            pliki[sciezka]["dodane"], pliki[sciezka]["usuniete"] = int(dodane), int(usuniete)
    return list(pliki.values())[:MAKS_PLIKOW_REWIZJI]


def szczegoly_rewizji(repo: Repozytorium, skrot: str) -> dict[str, Any]:
    wynik = uruchom(repo, ["log", "-1", FORMAT_HISTORII + SEPARATOR_POLA + "%B", skrot, "--"])
    blok = wynik.stdout.decode("utf-8", errors="replace").strip(SEPARATOR_REKORDU + "\n")
    pola = blok.split(SEPARATOR_POLA)
    wpis = _wpis_rewizji(SEPARATOR_POLA.join(pola[:6]))
    wpis["komunikat"] = SEPARATOR_POLA.join(pola[6:]).strip()
    wpis["pliki"] = pliki_rewizji(repo, skrot)
    return wpis


def tresc_w_rewizji(repo: Repozytorium, skrot: str, sciezka: str, maks_b: int = eksplorator.MAKS_TEKST_B) -> bytes | None:
    """Treść pliku w rewizji albo None, gdy pliku w niej nie było. Katalog, dowiązanie i moduł zewnętrzny to odmowy."""
    wpis = uruchom(repo, ["ls-tree", "-z", "--full-tree", skrot, "--", sciezka]).stdout.decode("utf-8", errors="replace").strip("\x00")
    if not wpis:
        return None
    opis = wpis.split("\t", 1)[0].split()
    if len(opis) != 3:
        raise BladPliku("git-blad", "Git zwrócił niepoprawny opis pliku.")
    tryb, typ, obiekt = opis
    if typ != "blob":
        raise BladPliku("nie-plik", f"{sciezka} nie jest plikiem w tej wersji zmiany.")
    if tryb == "120000":
        raise BladPliku("dowiazanie", f"{sciezka} jest dowiązaniem symbolicznym.")
    rozmiar = int(uruchom(repo, ["cat-file", "-s", obiekt]).stdout.strip() or b"0")
    if rozmiar > maks_b:
        raise BladPliku("za-duzy", "Plik jest za duży do podglądu na stronie (limit 2 MiB).")
    return uruchom(repo, ["cat-file", "blob", obiekt], limit_s=60).stdout


def _jest_dowiazaniem(fd: int, nazwa: str) -> bool:
    try:
        return stat.S_ISLNK(os.stat(nazwa, dir_fd=fd, follow_symlinks=False).st_mode)
    except OSError:
        return False


def _otworz_podkatalog(stos: contextlib.ExitStack, repo: Repozytorium, czlony: list[str]) -> Katalog | None:
    """Podkatalog repozytorium otwierany człon po członie bez dowiązań; None, gdy któregoś członu nie ma."""
    fd = os.dup(repo.katalog.fd)
    rzeczywista = repo.korzen
    try:
        for czlon in czlony:
            try:
                nastepny = os.open(czlon, FLAGI_KATALOGU, dir_fd=fd)
            except FileNotFoundError:
                os.close(fd)
                return None
            except NotADirectoryError as blad:
                # Człon, który nie jest katalogiem, jest albo dowiązaniem (odmowa), albo zwykłym plikiem (katalogu po prostu nie ma).
                if not _jest_dowiazaniem(fd, czlon):
                    os.close(fd)
                    return None
                raise BladPliku("dowiazanie", f"Ścieżka {rzeczywista}/{czlon} prowadzi przez dowiązanie symboliczne.") from blad
            except OSError as blad:
                raise eksplorator.odmowa_systemu(blad, f"{rzeczywista}/{czlon}") from blad
            os.close(fd)
            fd = nastepny
            rzeczywista = os.path.join(rzeczywista, czlon)
    except BaseException:
        os.close(fd)
        raise
    stos.callback(os.close, fd)
    return Katalog(fd, rzeczywista)


def otworz_rodzica(stos: contextlib.ExitStack, repo: Repozytorium, sciezka: str) -> tuple[Katalog | None, str]:
    """Katalog nadrzędny pliku `sciezka` (None, gdy go nie ma) i nazwa pliku."""
    czlony = sciezka.split("/")
    return _otworz_podkatalog(stos, repo, czlony[:-1]), czlony[-1]


def odczytaj_roboczy(repo: Repozytorium, sciezka: str, maks_b: int = eksplorator.MAKS_TEKST_B) -> OdczytRoboczy | None:
    """Treść i wersja pliku roboczego albo None, gdy go nie ma. Dowiązanie i plik niezwykły to odmowy, za duży plik też."""
    with contextlib.ExitStack() as stos:
        rodzic, nazwa = otworz_rodzica(stos, repo, sciezka)
        if rodzic is None:
            return None
        try:
            deskryptor = os.open(nazwa, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC, dir_fd=rodzic.fd)
        except FileNotFoundError:
            return None
        except OSError as blad:
            if _jest_dowiazaniem(rodzic.fd, nazwa):
                raise BladPliku("dowiazanie", f"{sciezka} jest dowiązaniem symbolicznym.") from blad
            raise eksplorator.odmowa_systemu(blad, sciezka) from blad
        st = os.fstat(deskryptor)
        if not stat.S_ISREG(st.st_mode):
            os.close(deskryptor)
            raise BladPliku("nie-plik", f"{sciezka} nie jest zwykłym plikiem.")
        with os.fdopen(deskryptor, "rb") as plik:
            if st.st_size > maks_b:
                raise BladPliku("za-duzy", "Plik jest za duży do podglądu na stronie (limit 2 MiB).")
            return OdczytRoboczy(plik.read(maks_b + 1), eksplorator.wersja_pliku(st))


def zapisz_roboczy(repo: Repozytorium, sciezka: str, tresc: bytes, zmieniono_ns: str | None, zasady: eksplorator.ZasadyKosza | None) -> str:
    """Zapis pliku roboczego (reguły `eksplorator.zapisz_w_katalogu`); katalog nadrzędny musi istnieć. Zwraca nową wersję pliku."""
    with contextlib.ExitStack() as stos:
        rodzic, nazwa = otworz_rodzica(stos, repo, sciezka)
        if rodzic is None:
            raise BladPliku("nie-ma", f"Nie ma katalogu {os.path.dirname(sciezka)}. Utwórz go najpierw.")
        wynik = eksplorator.zapisz_w_katalogu(rodzic, nazwa, os.path.join(repo.korzen, sciezka), tresc, zmieniono_ns, zasady)
        return str(wynik["zmieniono_ns"])


def usun_roboczy(repo: Repozytorium, sciezka: str, zasady: eksplorator.ZasadyKosza, *, kosz_najpierw: bool = False) -> bool:
    """Usunięcie pliku roboczego (cofnięcie zapisu nowego pliku albo przycisk „Usuń plik”). Z `kosz_najpierw` plik idzie do kosza serwera,
    a gdy nakładka kosza nie obejmuje tej ścieżki (repozytorium konfiguracji leży poza zakresem kosza), jest usuwany z dysku — wołający
    odpowiada wtedy za to, że treść zostaje w historii git. Wynik: czy plik trafił do kosza."""
    with contextlib.ExitStack() as stos:
        rodzic, nazwa = otworz_rodzica(stos, repo, sciezka)
        if rodzic is None:
            return False
        miejsce = os.path.join(repo.korzen, sciezka)
        if kosz_najpierw:
            try:
                return bool(eksplorator.usun_wpis(rodzic, nazwa, zasady, trwale=False, sciezka=miejsce)["kosz"])
            except BladPliku as blad:
                if blad.kod != "bez-kosza":
                    raise
        return bool(eksplorator.usun_wpis(rodzic, nazwa, zasady, trwale=True, sciezka=miejsce)["kosz"])


def przywroc_z_glowy(repo: Repozytorium, sciezka: str) -> None:
    """Przywraca plik z ostatniej rewizji do indeksu i drzewa roboczego (po nieudanym zatwierdzeniu usunięcia)."""
    uruchom(repo, ["restore", "--source=HEAD", "--staged", "--worktree", "--", sciezka], zapis=True)


@contextlib.contextmanager
def blokada(repo: Repozytorium) -> Iterator[None]:
    """Wyłączność na zmiany repozytorium przez program (między procesami); zajęta blokada to odmowa, nie czekanie."""
    with contextlib.ExitStack() as stos:
        git_fd = os.open(".git", FLAGI_KATALOGU, dir_fd=repo.katalog.fd)
        stos.callback(os.close, git_fd)
        deskryptor = os.open(NAZWA_BLOKADY, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=git_fd)
        stos.callback(os.close, deskryptor)
        try:
            fcntl.flock(deskryptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as blad:
            raise BladPliku("zmiana-w-trakcie", "Inna zmiana konfiguracji jest właśnie zapisywana. Spróbuj za chwilę.") from blad
        yield


def wymagaj_gotowosci_do_zapisu(repo: Repozytorium) -> str:
    """Nazwa bieżącej gałęzi; odmowa, gdy trwa scalenie, rebase i podobne albo głowa jest odłączona."""
    w_toku = operacja_w_toku(repo)
    if w_toku is not None:
        raise BladPliku("operacja-git-w-toku", f"W repozytorium trwa operacja git ({w_toku}). Dokończ ją albo przerwij, zanim zapiszesz zmianę.")
    nazwa = galaz(repo)
    if nazwa is None:
        raise BladPliku("galaz-odlaczona", "Repozytorium nie stoi na żadnej gałęzi, więc zmiana nie zostanie zapisana.")
    return nazwa


def zatwierdz_plik(repo: Repozytorium, sciezka: str, komunikat: str) -> str:
    """Zatwierdza tylko ten plik (inne zmiany w indeksie i w drzewie zostają) i zwraca skrót nowej rewizji."""
    uruchom(repo, ["add", "--", sciezka], zapis=True)
    if glowa(repo) is not None and uruchom(repo, ["diff", "--cached", "--quiet", "--no-ext-diff", "HEAD", "--", sciezka], kody=(0, 1)).returncode == 0:
        raise BladPliku("brak-zmian", "Plik nie różni się od ostatniej zatwierdzonej wersji, więc nie ma czego zatwierdzać.")
    uruchom(repo, ["commit", "--only", "--no-verify", "--cleanup=whitespace", "-F", "-", "--", sciezka], wejscie=komunikat.encode("utf-8"), zapis=True, z_autorem=True)
    return rozwiaz_rewizje(repo, "HEAD")


def cofnij_zatwierdzenie_pliku(repo: Repozytorium, sciezka: str) -> None:
    """Zdejmuje plik z indeksu (po nieudanym zatwierdzeniu); drzewo robocze zostaje do przywrócenia przez wołającego."""
    if glowa(repo) is None:
        uruchom(repo, ["rm", "--cached", "-q", "--", sciezka], zapis=True, kody=(0, 128))
    else:
        uruchom(repo, ["reset", "-q", "HEAD", "--", sciezka], zapis=True)


def sprawdz_mozliwosc_cofniecia(repo: Repozytorium, skrot: str) -> list[dict[str, Any]]:
    """Pliki cofanej rewizji; odmowa dla scalenia, rewizji spoza bieżącej gałęzi, zmian w indeksie i zmian roboczych w tych plikach."""
    rodzice = uruchom(repo, ["rev-list", "--parents", "-n", "1", skrot]).stdout.split()
    if len(rodzice) > 2:
        raise BladPliku("cofniecie-niemozliwe", "Ta zmiana jest połączeniem gałęzi (merge), więc nie da się jej cofnąć jednym krokiem.")
    if len(rodzice) < 2:
        raise BladPliku("cofniecie-niemozliwe", "To pierwsza zmiana w repozytorium, więc nie ma jej do czego cofnąć.")
    if uruchom(repo, ["merge-base", "--is-ancestor", skrot, "HEAD"], kody=(0, 1)).returncode != 0:
        raise BladPliku("cofniecie-niemozliwe", "Tej zmiany nie ma w historii bieżącej gałęzi.")
    zmiany = zmiany_robocze(repo)
    if any(z["w_indeksie"] for z in zmiany):
        raise BladPliku("robocze-zmiany", "Są zmiany przygotowane do zatwierdzenia. Zatwierdź je albo cofnij, zanim cofniesz zmianę.")
    pliki = pliki_rewizji(repo, skrot)
    dotkniete = {p["sciezka"] for p in pliki} | {p["poprzednia_sciezka"] for p in pliki if "poprzednia_sciezka" in p}
    kolidujace = sorted(z["sciezka"] for z in zmiany if z["sciezka"] in dotkniete)
    if kolidujace:
        raise BladPliku("robocze-zmiany", "Pliki z tej zmiany mają niezatwierdzone zmiany: " + ", ".join(kolidujace[:10]) + ". Zatwierdź je albo cofnij najpierw.")
    return pliki


def zastosuj_cofniecie(repo: Repozytorium, skrot: str) -> None:
    """Nakłada odwrócenie rewizji na indeks i drzewo, bez zatwierdzania; przy konflikcie przywraca poprzedni stan."""
    wynik = uruchom(repo, ["revert", "--no-commit", skrot], zapis=True, kody=(0, 1, 128), z_autorem=True)
    if wynik.returncode == 0:
        if not indeks_ma_zmiany(repo):
            # Rewizja już odwrócona: git kończy się powodzeniem, ale zostawia `.git/REVERT_HEAD`, a przez niego każdy następny zapis
            # dostawałby odmowę „operacja-git-w-toku”.
            porzuc_cofniecie(repo)
        return
    konflikty = sorted(z["sciezka"] for z in zmiany_robocze(repo) if z["rodzaj"] == "konflikt")
    odrzuc_indeks(repo)
    opis = ", ".join(konflikty[:10]) if konflikty else wynik.stderr.decode("utf-8", errors="replace").strip()[:MAKS_BLAD_GIT]
    raise BladPliku("konflikt-cofniecia", f"Tej zmiany nie da się cofnąć automatycznie, bo późniejsze zmiany dotykają tych samych miejsc ({opis}).")


def porzuc_cofniecie(repo: Repozytorium) -> None:
    """Kończy stan „cofanie w toku” (`.git/REVERT_HEAD`), nie ruszając indeksu ani drzewa roboczego (`git revert --quit`)."""
    uruchom(repo, ["revert", "--quit"], zapis=True)


def odrzuc_indeks(repo: Repozytorium) -> None:
    """Wycofuje zmiany nałożone na indeks i drzewo (po nieudanym cofnięciu), zachowując niezwiązane zmiany robocze."""
    uruchom(repo, ["reset", "--merge"], zapis=True)


def indeks_ma_zmiany(repo: Repozytorium) -> bool:
    return uruchom(repo, ["diff", "--cached", "--quiet", "--no-ext-diff"], kody=(0, 1)).returncode == 1


def zatwierdz_indeks(repo: Repozytorium, komunikat: str) -> str:
    uruchom(repo, ["commit", "--no-verify", "--cleanup=whitespace", "-F", "-"], wejscie=komunikat.encode("utf-8"), zapis=True, z_autorem=True)
    return rozwiaz_rewizje(repo, "HEAD")


# --- różnica dwóch treści -------------------------------------------------------------------------------------------

def czy_tekst(dane: bytes) -> bool:
    if b"\x00" in dane[:8192]:
        return False
    try:
        dane.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _wiersze_pliku(dane: bytes) -> list[str]:
    tekst = dane.decode("utf-8")
    wiersze = tekst.split("\n")
    if wiersze and wiersze[-1] == "":
        wiersze.pop()
    return wiersze


def _wiersze_z_fragmentu(tekst: str) -> list[dict[str, Any]]:
    wiersze: list[dict[str, Any]] = []
    stary = nowy = 0
    w_fragmencie = False
    for linia in tekst.split("\n"):
        naglowek = WZOR_NAGLOWKA_FRAGMENTU.match(linia)
        if naglowek:
            stary, nowy = int(naglowek.group(1)), int(naglowek.group(3))
            stary, nowy = (stary + 1 if naglowek.group(2) == "0" else stary), (nowy + 1 if naglowek.group(4) == "0" else nowy)
            w_fragmencie = True
            continue
        if not w_fragmencie or not linia:
            continue
        znak, zawartosc = linia[0], linia[1:]
        if znak == " ":
            wiersze.append({"t": "=", "s": stary, "n": nowy, "x": zawartosc})
            stary += 1
            nowy += 1
        elif znak == "-":
            wiersze.append({"t": "-", "s": stary, "n": None, "x": zawartosc})
            stary += 1
        elif znak == "+":
            wiersze.append({"t": "+", "s": None, "n": nowy, "x": zawartosc})
            nowy += 1
        elif znak == "\\" and wiersze:
            wiersze[-1]["bez_konca_wiersza"] = True
    return wiersze


def _przytnij(wiersze: list[dict[str, Any]], kontekst: int) -> tuple[list[dict[str, Any]], list[int]]:
    """Wiersze w odległości do `kontekst` od zmiany; pominięte przedziały zastępuje wiersz `~` z liczbą ukrytych."""
    zachowaj = [False] * len(wiersze)
    for indeks, wiersz in enumerate(wiersze):
        if wiersz["t"] != "=":
            for sasiad in range(max(0, indeks - kontekst), min(len(wiersze), indeks + kontekst + 1)):
                zachowaj[sasiad] = True
    wynik: list[dict[str, Any]] = []
    ukryte = 0
    for wiersz, zostaje in zip(wiersze, zachowaj, strict=True):
        if zostaje:
            if ukryte:
                wynik.append({"t": "~", "ukryte": ukryte})
                ukryte = 0
            wynik.append(wiersz)
        else:
            ukryte += 1
    if ukryte:
        wynik.append({"t": "~", "ukryte": ukryte})
    return wynik, _poczatki_blokow(wynik)


def _poczatki_blokow(wiersze: list[dict[str, Any]]) -> list[int]:
    bloki = []
    poprzedni_zmieniony = False
    for indeks, wiersz in enumerate(wiersze):
        zmieniony = wiersz["t"] in ("+", "-")
        if zmieniony and not poprzedni_zmieniony:
            bloki.append(indeks)
        poprzedni_zmieniony = zmieniony
    return bloki


def roznica_tresci(stara: bytes | None, nowa: bytes | None, kontekst: int | None = None) -> dict[str, Any]:
    """Różnica dwóch treści (None to brak pliku) policzona przez `git diff --no-index`: cały plik jako wiersze
    `{t: "=" | "+" | "-", s: numer w starej, n: numer w nowej, x: tekst}` (przy `kontekst` tylko okolice zmian, reszta jako `~`) i
    `bloki` z początkami zmian. Treść binarna ma `rodzaj: "binarny"` i brak wierszy."""
    if stara is None and nowa is None:
        return {"rodzaj": "brak", "dodane": 0, "usuniete": 0, "wiersze": [], "bloki": []}
    if not all(czy_tekst(d) for d in (stara, nowa) if d is not None):
        return {"rodzaj": "binarny", "dodane": 0, "usuniete": 0, "wiersze": [], "bloki": []}
    rodzaj = "dodany" if stara is None else "usuniety" if nowa is None else "bez-zmian" if stara == nowa else "zmieniony"
    wiersze_starej = _wiersze_pliku(stara or b"")
    wiersze_nowej = _wiersze_pliku(nowa or b"")
    if max(len(wiersze_starej), len(wiersze_nowej)) > MAKS_WIERSZY_ROZNICY:
        raise BladPliku("za-duzy", f"Plik ma za dużo wierszy do porównania (limit {MAKS_WIERSZY_ROZNICY}).")
    if rodzaj == "bez-zmian":
        wiersze = [{"t": "=", "s": i, "n": i, "x": x} for i, x in enumerate(wiersze_nowej, 1)]
        if nowa and not nowa.endswith(b"\n") and wiersze:
            wiersze[-1]["bez_konca_wiersza"] = True
    else:
        wiersze = _wiersze_z_git(stara or b"", nowa or b"", max(len(wiersze_starej), len(wiersze_nowej)) + 1)
    dodane = sum(1 for w in wiersze if w["t"] == "+")
    usuniete = sum(1 for w in wiersze if w["t"] == "-")
    if kontekst is not None:
        przyciete, bloki = _przytnij(wiersze, max(0, kontekst))
    else:
        przyciete, bloki = wiersze, _poczatki_blokow(wiersze)
    return {"rodzaj": rodzaj, "dodane": dodane, "usuniete": usuniete, "wiersze": przyciete, "bloki": bloki}


def _wiersze_z_git(stara: bytes, nowa: bytes, kontekst: int) -> list[dict[str, Any]]:
    with tempfile.TemporaryDirectory(prefix="danaco-roznica-") as katalog:
        for nazwa, dane in (("a", stara), ("b", nowa)):
            deskryptor = os.open(os.path.join(katalog, nazwa), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(deskryptor, "wb") as plik:
                plik.write(dane)
        try:
            wynik = subprocess.run(
                [_program_git(), "-c", "core.quotepath=off", "diff", "--no-index", "--no-color", "--no-ext-diff", "--no-textconv",
                 f"--unified={kontekst}", "--", "a", "b"],
                capture_output=True, timeout=LIMIT_GIT_S, check=False, cwd=katalog, env=_srodowisko(False, None))
        except subprocess.TimeoutExpired as blad:
            raise BladPliku("limit-czasu", "Liczenie różnicy trwało zbyt długo.") from blad
    if wynik.returncode not in (0, 1):
        raise BladPliku("git-blad", "Nie udało się policzyć różnicy: " + wynik.stderr.decode("utf-8", errors="replace").strip()[:MAKS_BLAD_GIT])
    return _wiersze_z_fragmentu(wynik.stdout.decode("utf-8", errors="replace"))
