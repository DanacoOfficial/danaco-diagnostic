"""Operacje git na repozytorium `danaco-config` dla zapisu konfiguracji z panelu: polecenia, blokada zapisu, kontrola stanu przed zapisem.

Wszystkie polecenia idą przez wspólny moduł `git_repozytorium` (jedno miejsce wywołań git jako root): repozytorium jest otwierane bez dowiązań,
repozytorium z filtrami, sterownikami scalania albo programami różnic w `.git/config` jest odrzucane, a git dostaje konfigurację tylko z wiersza
poleceń (bez haków, monitora systemu plików i zewnętrznych programów różnic). Wyjście zawiera stdout i stderr, bo to stderr tłumaczy odmowę gita.
Polecenia sieciowe (`push`, `pull`) dodatkowo zastępują pomocnika poświadczeń z `.git/config` i program podawania haseł; poświadczenia GitHuba
(`gh auth git-credential`) idą wyłącznie z katalogu konfiguracji `gh` z ustawienia `danaco_config.publikacja.gh_config_dir`, a klucz SSH (zdalne
`git@…`) wyłącznie z ustawienia `danaco_config.publikacja.klucz_ssh` (GIT_SSH_COMMAND; `core.sshCommand` z repozytorium jest pomijane).
"""

import contextlib
import fcntl
import json
import os
import re
import shlex
import threading
import time
from collections.abc import Iterator
from pathlib import Path

from ... import git_repozytorium
from ...eksplorator import BladPliku
from ...kontekst import BladZrodla, Kontekst
from ...ustawienia import Ustawienia
from ...uwierzytelnianie import BladAkcji

LIMIT_GIT_S = 30.0
LIMIT_SIECI_GIT_S = 120.0
KODY_DOWOLNE = tuple(range(256))
POMOCNIK_POSWIADCZEN_GH = "!/usr/local/bin/gh auth git-credential"
# Ustawienia repozytorium, które mogłyby uruchomić program przy połączeniu ze zdalnym repozytorium (pomocnik poświadczeń, program podawania haseł,
# protokół `ext`, polecenie ssh i proxy); `credential.helper=` z pustą wartością kasuje także pomocników przypisanych do adresu.
USTAWIENIA_SIECI = (
    "credential.helper=", "core.askPass=", "core.sshCommand=ssh", "core.gitProxy=", "protocol.ext.allow=never",
)
PLIK_BLOKADY = "zapis.lock"
WZOR_COMMITU = re.compile(r"^[0-9a-f]{7,40}\Z")
KATALOG_KONFIGURACJI = "danaco-code-cli-config"
# Plik miejsca w obu układach katalogu projektów: dawnym `danaco-<projekt>/<miejsce>/` i nowym `danaco-<projekt>-config/<miejsce>/`
# (grupy: człon projektu, znacznik nowego układu, miejsce, ścieżka pliku względem katalogu miejsca).
WZOR_PLIKU_MIEJSCA = re.compile(r"^danaco-code-cli-config/danaco-([a-z0-9-]+?)(-config)?/([a-z0-9-]+)/(.+)$")
UKLAD_NOWY = "nowy"
UKLAD_DAWNY = "dawny"
# Układ kont: konfiguracja konta w `danaco-users-config/<konto>-config/` (te same pliki co układ nowy); identyfikator miejsca `projekt/miejsce`
# podaje pole `miejsce` w `profile.json`. Nazwa katalogu kont jest stałą modułu (do ustawień w następnej iteracji, bo nowe pole ustawień zmienia kontrakt).
KATALOG_KONT = "danaco-users-config"
# Wzorzec ścieżek gita (bez `:(glob)`, więc `*` obejmuje też `/`): pliki kont razem z podkatalogami zastosowań i źródeł.
WZORZEC_HISTORII_KONT = f"{KATALOG_KONT}/danaco-*-config/*"
WZOR_PLIKU_KONTA = re.compile(r"^danaco-users-config/(danaco-[a-z0-9-]+-config(?:/[a-z0-9-]+)?)/(.+)$")
# Indeks kont (identyfikator miejsca → katalog konta względem `danaco-users-config`) jest buforem wspólnym dla wątków obsługi żądań:
# zmienia się tylko pod blokadą, a odczyty dostają kopię. `indeks_kont` oddaje bufor nie starszy niż `WAZNOSC_INDEKSU_KONT_S`,
# więc pętle raportu nie czytają wszystkich plików kont przy każdym odwołaniu do miejsca; `odswiez_konta` czyta katalogi zawsze.
WAZNOSC_INDEKSU_KONT_S = 5.0
_blokada_kont = threading.Lock()
_konta: dict[str, str] = {}
_korzen_kont: list[str] = []
_czas_kont: list[float] = []


def odswiez_konta(korzen: "os.PathLike[str] | str") -> dict[str, str]:
    """Identyfikator miejsca → katalog konta (`danaco-<konto>-config`) z `danaco-users-config/*/profile.json`; wynik zastępuje indeks."""
    wynik: dict[str, str] = {}
    kont = Path(korzen) / KATALOG_KONT
    # Jedna konfiguracja w katalogu konta albo kilka zastosowań w jego podkatalogach (`<konto>-config/<zastosowanie>/`, bez `sources/`).
    pliki = list(kont.glob("danaco-*-config/profile.json")) + [p for p in kont.glob("danaco-*-config/*/profile.json") if p.parent.name != "sources"]
    for plik in sorted(pliki):
        try:
            dane = json.loads(plik.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        katalog_konta = plik.parent if plik.parent.parent == kont else plik.parent.parent
        if isinstance(dane, dict) and isinstance(dane.get("miejsce"), str) and isinstance(dane.get("konto"), str) and dane["konto"] + "-config" == katalog_konta.name:
            wynik.setdefault(dane["miejsce"], str(plik.parent.relative_to(kont)))
    with _blokada_kont:
        _konta.clear()
        _konta.update(wynik)
        _korzen_kont[:] = [str(korzen)]
        _czas_kont[:] = [time.monotonic()]
    return dict(wynik)


def indeks_kont(korzen: "os.PathLike[str] | str") -> dict[str, str]:
    """Indeks kont dla korzenia `danaco-config` nie starszy niż `WAZNOSC_INDEKSU_KONT_S` (kopia); inny korzeń albo przeterminowany bufor to odświeżenie."""
    with _blokada_kont:
        swiezy = _korzen_kont == [str(korzen)] and bool(_czas_kont) and time.monotonic() - _czas_kont[0] < WAZNOSC_INDEKSU_KONT_S
        if swiezy:
            return dict(_konta)
    return odswiez_konta(korzen)


def _indeks() -> dict[str, str]:
    """Kopia bieżącego indeksu kont; gdy korzeń jest znany, a bufor pusty lub przeterminowany — odświeżenie."""
    with _blokada_kont:
        korzen = _korzen_kont[0] if _korzen_kont else None
        swiezy = bool(_czas_kont) and time.monotonic() - _czas_kont[0] < WAZNOSC_INDEKSU_KONT_S
        if korzen is None or (_konta and swiezy):
            return dict(_konta)
    return odswiez_konta(korzen)


def katalog_konta(projekt: str, miejsce: str) -> str | None:
    """Katalog konta miejsca (`danaco-<konto>-config`) albo `None`, gdy miejsce nie leży w układzie kont."""
    return _indeks().get(f"{projekt}/{miejsce}")


# Osiem plików miejsca i dziewiąty, opcjonalny `polityka.json` (polityka zarządzana miejsca); brak pliku = pusta zawartość.
PLIKI_NOWEGO_UKLADU = ("profile.json", "zmienne.json", "ustawienia.json", "flagi.json", "narzedzia.json", "hooki.json", "skille.json", "instrukcja.json", "polityka.json")
# Pliki, które panel może USUNĄĆ przy cofnięciu zmiany, która je utworzyła (np. pierwszy zapis `polityka.json`): wszystkie poza `profile.json`. Składanie
# (`wczytaj_nowe` w `danaco-code-cli`) wymaga tylko `profile.json`, a brakujący plik czyta jako pusty obiekt, czyli dokładnie stan sprzed utworzenia;
# bez `profile.json` miejsce przestałoby istnieć w nowym układzie. Treść usuwanego pliku zostaje w zatwierdzeniu, które go utworzyło.
PLIKI_USUWANE_PRZY_COFNIECIU = tuple(n for n in PLIKI_NOWEGO_UKLADU if n != "profile.json")
# Pliki miejsca, które panel zmienia i cofa: wszystko inne w katalogu miejsca (README, dodatkowe pliki) zostaje poza panelem.
DOZWOLONE_PLIKI_ZMIANY = re.compile(r"^(profile\.json|tresc/(?:tozsamosc|instrukcja|zasady|styl|produkt)\.md)$")
STOPKA_ZMIENIL = "Zmienil"
STOPKA_ZATWIERDZIL = "Zatwierdzil"
STOPKA_COFNIETO = "Cofnieto"
STOPKA_ZAKRES = "Zakres"
PREFIKS_TEMATU = "Danaco Config: "


def uruchom_polaczone(k: Kontekst, argv: list[str], limit_s: float) -> tuple[int, str]:
    """Kod wyjścia i połączone wyjście (stdout, stderr) polecenia; przekroczenie limitu daje `BladZrodla` z opisem po polsku."""
    return k.uruchom_z_bledami(argv, limit_s)


def git(u: Ustawienia, *argumenty: str, limit_s: float = LIMIT_GIT_S, tozsamosc: tuple[str, str] | None = None, siec: bool = False,
        wzorce_literalne: bool = True) -> tuple[int, str]:
    """Kod wyjścia i połączone wyjście polecenia git w repozytorium konfiguracji. Repozytorium jest otwierane przy każdym poleceniu, więc zmiana
    `.git/config` w trakcie zapisu też zostanie wychwycona. `BladAkcji`, gdy repozytorium nie nadaje się do pracy; `BladZrodla`, gdy git nie odpowiada."""
    ustawienia: tuple[str, ...] = ()
    srodowisko: dict[str, str] | None = None
    if siec:
        ustawienia = USTAWIENIA_SIECI
        gh = u.danaco_config.publikacja.gh_config_dir
        srodowisko = {}
        if gh:
            ustawienia += (f"credential.helper={POMOCNIK_POSWIADCZEN_GH}",)
            srodowisko["GH_CONFIG_DIR"] = str(gh)
        klucz = u.danaco_config.publikacja.klucz_ssh
        if klucz:
            # GIT_SSH_COMMAND ma pierwszeństwo przed core.sshCommand (git-config(1)); host sprawdzany w /etc/ssh/ssh_known_hosts, bez pytań.
            srodowisko["GIT_SSH_COMMAND"] = f"ssh -i {shlex.quote(str(klucz))} -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes"
        srodowisko = srodowisko or None
    autor = git_repozytorium.Autor(*tozsamosc) if tozsamosc else git_repozytorium.Autor("Danaco Config", "noreply@danaco-group.pl")
    with contextlib.ExitStack() as stos:
        try:
            repo = git_repozytorium.otworz_repozytorium(stos, str(u.danaco_config.korzen), autor)
        except BladPliku as blad:
            raise BladAkcji("cel-niedozwolony", blad.komunikat) from blad
        try:
            wynik = git_repozytorium.uruchom(
                repo, list(argumenty), zapis=argumenty[0] not in ("log", "show", "rev-parse", "rev-list", "status", "symbolic-ref", "merge-base", "diff-tree", "diff"),
                limit_s=LIMIT_SIECI_GIT_S if siec else limit_s, kody=KODY_DOWOLNE, z_autorem=tozsamosc is not None, wzorce_literalne=wzorce_literalne,
                ustawienia=ustawienia, srodowisko=srodowisko,
            )
        except BladPliku as blad:
            raise BladZrodla(blad.komunikat) from blad
    return wynik.returncode, (wynik.stdout + wynik.stderr).decode("utf-8", errors="replace")


def git_lub_blad(u: Ustawienia, *argumenty: str, tozsamosc: tuple[str, str] | None = None, siec: bool = False, wzorce_literalne: bool = True) -> str:
    try:
        kod, wyjscie = git(u, *argumenty, tozsamosc=tozsamosc, siec=siec, wzorce_literalne=wzorce_literalne)
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", str(blad)) from blad
    if kod != 0:
        raise BladAkcji("blad-wykonania", f"git {argumenty[0]}: {ostatnie_wiersze(wyjscie)}")
    return wyjscie


def ostatnie_wiersze(tekst: str, ile: int = 3) -> str:
    wiersze = [w.strip() for w in tekst.splitlines() if w.strip()]
    return " | ".join(wiersze[-ile:]) if wiersze else "brak opisu błędu"


@contextlib.contextmanager
def blokada_zapisu(u: Ustawienia) -> Iterator[None]:
    """Jeden zapis konfiguracji naraz (flock na pliku w danych usługi); drugi zapis dostaje odmowę, nie czeka."""
    katalog = u.katalog_danych_config
    katalog.mkdir(parents=True, exist_ok=True, mode=0o700)
    deskryptor = os.open(katalog / PLIK_BLOKADY, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(deskryptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as blad:
            raise BladAkcji("cel-niedozwolony", "Inny zapis konfiguracji jest właśnie w toku. Spróbuj za chwilę.") from blad
        yield
    finally:
        os.close(deskryptor)


# Projekty `danaco-official` (Danaco Official) i `danaco-too` (Danaco Too) mają w nazwie przedrostek `danaco-`, więc ich katalogi
# to `danaco-official[-config]` i `danaco-too[-config]`, a nie `danaco-danaco-…`: wyjątki od konwencji `danaco-<projekt>[-config]`.
# Ta sama lista co `miejsca.PROJEKTY_Z_PRZEDROSTKIEM_W_NAZWIE` w `danaco-code-cli-config/code-cli/profiles.py`, dzięki czemu identyfikator
# miejsca w panelu (`danaco-too/voice`) równa się identyfikatorowi z uruchomień i ze składania.
PROJEKTY_Z_PRZEDROSTKIEM_W_NAZWIE = ("danaco-official", "danaco-too")


def czlon_katalogu(projekt: str) -> str:
    """Człon nazwy katalogu projektu między `danaco-` a `-config`: `lex-pl` → `lex-pl`, `danaco-official` → `official`."""
    return projekt.removeprefix("danaco-") if projekt in PROJEKTY_Z_PRZEDROSTKIEM_W_NAZWIE else projekt


def projekt_z_katalogu(nazwa_katalogu: str) -> str:
    """Nazwa projektu z nazwy katalogu `danaco-<czlon>[-config]`: `danaco-lex-pl` → `lex-pl`, `danaco-official-config` → `danaco-official`."""
    czlon = nazwa_katalogu.removeprefix("danaco-").removesuffix("-config")
    kandydat = f"danaco-{czlon}"
    return kandydat if kandydat in PROJEKTY_Z_PRZEDROSTKIEM_W_NAZWIE else czlon


def katalog_miejsca_wzgledny(projekt: str, miejsce: str, uklad: str = UKLAD_DAWNY) -> str:
    konto = katalog_konta(projekt, miejsce) if uklad == UKLAD_NOWY else None
    if konto:
        return f"{KATALOG_KONT}/{konto}"
    czlon = czlon_katalogu(projekt)
    return f"{KATALOG_KONFIGURACJI}/danaco-{czlon}{'-config' if uklad == UKLAD_NOWY else ''}/{miejsce}"


def plik_zrodla_konta(sciezka: str) -> bool:
    """Plik źródeł konta (`sources/…` względem katalogu konta): kopia wejścia składania dopisywana przez panel, gdy zmiana jej wymaga."""
    czesci = sciezka.split("/")
    return len(czesci) > 1 and czesci[0] == "sources" and ".." not in czesci and "" not in czesci


def plik_dozwolony(uklad: str, sciezka: str) -> bool:
    """Czy panel zmienia i cofa plik `sciezka` (względem katalogu miejsca) w danym układzie: w nowym dziewięć plików JSON miejsca i źródła konta
    (`sources/…`), w dawnym plik miejsca i sekcje treści."""
    if uklad == UKLAD_NOWY:
        return sciezka in PLIKI_NOWEGO_UKLADU or plik_zrodla_konta(sciezka)
    return bool(DOZWOLONE_PLIKI_ZMIANY.match(sciezka))


def usuwalny_przy_cofnieciu(uklad: str, sciezka: str) -> bool:
    """Plik, który cofnięcie zmiany może usunąć (zmiana go utworzyła): pliki ustawień nowego układu i kopie w źródłach konta."""
    return uklad == UKLAD_NOWY and (sciezka in PLIKI_USUWANE_PRZY_COFNIECIU or plik_zrodla_konta(sciezka))


def rozbierz_plik_miejsca(sciezka: str) -> tuple[str, str, str, str] | None:
    """Projekt (pełna nazwa jak w rejestrze miejsc: `danaco-official`, `lex-pl`), miejsce, układ i ścieżka pliku względem katalogu miejsca dla ścieżki
    z repozytorium albo `None` poza katalogami miejsc."""
    konto = WZOR_PLIKU_KONTA.match(sciezka)
    if konto is not None:
        # Najdłuższy pasujący katalog konfiguracji (zastosowanie w podkatalogu konta ma pierwszeństwo przed samym katalogiem konta).
        reszta = sciezka[len(KATALOG_KONT) + 1:]
        trafienia = sorted(((k, i) for i, k in _indeks().items() if reszta.startswith(k + "/")), key=lambda x: len(x[0]), reverse=True)
        if not trafienia:
            return None
        katalog, identyfikator = trafienia[0]
        projekt, _, miejsce = identyfikator.partition("/")
        return projekt, miejsce, UKLAD_NOWY, reszta[len(katalog) + 1:]
    dopasowanie = WZOR_PLIKU_MIEJSCA.match(sciezka)
    if dopasowanie is None:
        return None
    projekt, nowy, miejsce, plik = dopasowanie.groups()
    return projekt_z_katalogu(f"danaco-{projekt}"), miejsce, UKLAD_NOWY if nowy else UKLAD_DAWNY, plik


MAKS_PLIKOW_W_KOMUNIKACIE = 5
RODZAJE_ZMIAN_ROBOCZYCH = {"M": "zmieniony", "A": "dodany", "D": "usunięty", "R": "przeniesiony", "C": "skopiowany", "T": "zmieniony typ", "U": "konflikt"}


def opis_zmian_roboczych(wiersze: list[str]) -> str:
    """Pliki z wyjścia `git status --porcelain` z rodzajem zmiany („tresc/styl.md (zmieniony)”), najwyżej `MAKS_PLIKOW_W_KOMUNIKACIE`;
    właściciel widzi z komunikatu odmowy, co zmieniło się poza panelem, bez szukania tego w repozytorium."""
    opisy = []
    for wiersz in wiersze:
        kod, _, reszta = wiersz.strip().partition(" ")
        kod = kod[:1] or "M"
        sciezka = reszta.split(" -> ")[-1].strip().strip('"')
        opisy.append(f"{sciezka} ({RODZAJE_ZMIAN_ROBOCZYCH.get(kod, 'zmieniony')})")
    reszta = len(opisy) - MAKS_PLIKOW_W_KOMUNIKACIE
    return ", ".join(opisy[:MAKS_PLIKOW_W_KOMUNIKACIE]) + (f" i {reszta} innych" if reszta > 0 else "")


def sprawdz_stan_repozytorium(u: Ustawienia, sciezka_miejsca: str, sciezki: list[str] | None = None) -> None:
    """Odmowa, gdy repozytorium nie nadaje się do zapisu: inna gałąź, trwająca operacja albo ręczne zmiany w plikach, które zapis zmienia.
    W nowym układzie sprawdza tylko dziewięć plików miejsca (README i dodatkowe pliki nie blokują zapisu); `sciezki` zastępuje to listą ścieżek
    zakresu zmiany (instrukcje, polityka serwera, nowe miejsce). Komunikaty nie odsyłają do terminala: właściciel pracuje w panelu."""
    korzen = u.danaco_config.korzen
    if not (korzen / ".git").exists():
        raise BladAkcji("cel-niedozwolony", f"{korzen} nie jest repozytorium konfiguracji.")
    galaz = git_lub_blad(u, "symbolic-ref", "--short", "HEAD").strip()
    oczekiwana = u.danaco_config.publikacja.galaz
    if galaz != oczekiwana:
        raise BladAkcji("cel-niedozwolony", f"Repozytorium konfiguracji jest na gałęzi {galaz}, a zapis z panelu działa tylko na gałęzi {oczekiwana}.")
    git_dir = korzen / ".git"
    for nazwa in ("MERGE_HEAD", "REVERT_HEAD", "CHERRY_PICK_HEAD", "rebase-merge", "rebase-apply", "index.lock"):
        if (git_dir / nazwa).exists():
            raise BladAkcji("cel-niedozwolony", "W repozytorium konfiguracji trwa inna operacja (scalanie, przebudowa albo zapis). Poczekaj na jej koniec i spróbuj ponownie.")
    if sciezki is None:
        # Układ wynika z katalogu projektu (drugi człon ścieżki: `danaco-<projekt>-config` w nowym, `danaco-<projekt>` w dawnym); sam katalog repozytorium
        # (`danaco-code-cli-config`, pierwszy człon) też kończy się na „-config”, więc nie wolno szukać tego ciągu w całej ścieżce.
        czlony = sciezka_miejsca.split("/")
        nowy = len(czlony) > 1 and czlony[1].endswith("-config")
        sciezki = [f"{sciezka_miejsca}/{n}" for n in PLIKI_NOWEGO_UKLADU] if nowy else [sciezka_miejsca]
    wiersze = [w for w in git_lub_blad(u, "status", "--porcelain", "--", *sciezki).splitlines() if w.strip()]
    zmienione = [w for w in wiersze if not w.startswith("??")]
    if zmienione:
        raise BladAkcji("cel-niedozwolony", f"Pliki tego zakresu zostały zmienione poza panelem i nie są jeszcze zatwierdzone: {opis_zmian_roboczych(zmienione)}. "
                                            "Odśwież widok, żeby zobaczyć aktualny stan.")
    if wiersze:
        raise BladAkcji("cel-niedozwolony", "Konfiguracja tego zakresu nie jest jeszcze zatwierdzona w repozytorium, więc zapis z panelu jest wstrzymany. Zostanie odblokowany po zatwierdzeniu konfiguracji przy wydaniu.")


def wersja_sciezki(u: Ustawienia, sciezka: str) -> str | None:
    """Pełny skrót ostatniego zatwierdzenia, które zmieniło ścieżkę (znacznik wersji do kontroli równoczesnej zmiany; skrócony skrót mógłby
    się wydłużyć wraz z historią i fałszywie zgłosić zmianę) albo `None` bez historii."""
    try:
        kod, wyjscie = git(u, "log", "-1", "--format=%H", "--", sciezka)
    except BladZrodla:
        return None
    if kod != 0:
        return None
    return wyjscie.strip() or None
