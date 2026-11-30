# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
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
import os
import shlex
import re
from collections.abc import Iterator

from . import config_account_files, git_repository as git_repozytorium
from .explorer import BladPliku
from .context import BladZrodla, Kontekst
from .settings import Ustawienia
from .authentication import BladAkcji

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
# Katalog miejsca w obu układach: dawnym `danaco-<projekt>/<miejsce>/` i nowym `danaco-<projekt>-config/<miejsce>/` (grupy: projekt, miejsce).
WZOR_SCIEZKI_MIEJSCA = re.compile(r"^danaco-code-cli-config/danaco-([a-z0-9-]+?)(?:-config)?/([a-z0-9-]+)/")
WZOR_PLIKU_MIEJSCA = re.compile(r"^danaco-code-cli-config/danaco-([a-z0-9-]+?)(-config)?/([a-z0-9-]+)/(.+)$")
UKLAD_NOWY = "nowy"
UKLAD_DAWNY = "dawny"
# Układ kont (obecny układ renderu Code CLI): konfiguracja konta w `danaco-users-config/<konto>/`, podprofile w `<konto>/<podprofil>/`
# (np. `subagent-general`); pliki profilu według `config_account_files.ACTUAL_FILE`. Identyfikator miejsca `projekt/miejsce` podaje pole `profile`
# w `account.json`, a pole `account` musi równać się nazwie katalogu konta (ta sama reguła co `render_targets.discover_profiles`).
# Indeks czyta katalogi przy każdym odświeżeniu (`odswiez_konta`).
KATALOG_KONT = config_account_files.ACCOUNTS_DIRECTORY
WZOR_PLIKU_KONTA = re.compile(r"^danaco-users-config/([a-z0-9-]+(?:/[a-z0-9-]+)?)/(.+)$")
_konta: dict[str, str] = {}
_korzen_kont: list[str] = []
# Konta pominięte przy ostatnim odświeżeniu: identyfikator miejsca użyty w kilku katalogach (render zgłasza to jako błąd) i katalogi będące dowiązaniem.
_skipped_accounts: list[str] = []


def skipped_accounts() -> list[str]:
    """Opisy kont pominiętych przy ostatnim `odswiez_konta` (duplikat identyfikatora miejsca, katalog będący dowiązaniem albo wychodzący poza `danaco-users-config`)."""
    return list(_skipped_accounts)


def odswiez_konta(korzen: "os.PathLike[str] | str") -> dict[str, str]:
    """Identyfikator miejsca → katalog konta albo podprofilu (`<konto>` albo `<konto>/<podprofil>`) z `danaco-users-config/*[/*]/account.json`.
    Katalog konta lub podprofilu będący dowiązaniem albo wychodzący (`resolve()`) poza `danaco-users-config` jest pomijany; identyfikator
    użyty w kilku katalogach to duplikat: pomijane są wszystkie jego wpisy, a opis trafia do `skipped_accounts()`."""
    import json
    from pathlib import Path

    users_root = Path(korzen) / KATALOG_KONT
    users_real = users_root.resolve()
    account_file = config_account_files.ACCOUNT_FILE
    files = list(users_root.glob(f"*/{account_file}")) + [p for p in users_root.glob(f"*/*/{account_file}") if p.parent.name != "sources"]
    found: dict[str, list[str]] = {}
    skipped: list[str] = []
    for file in sorted(files):
        if file.is_symlink():
            continue
        account_directory = file.parent if file.parent.parent == users_root else file.parent.parent
        relative = str(file.parent.relative_to(users_root))
        if file.parent.is_symlink() or account_directory.is_symlink() or not file.parent.resolve().is_relative_to(users_real):
            skipped.append(f"{relative}: katalog jest dowiązaniem albo wychodzi poza {KATALOG_KONT}")
            continue
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (isinstance(data, dict) and isinstance(data.get("profile"), str) and config_account_files.PROFILE_ID.match(data["profile"])
                and data.get("account") == account_directory.name):
            found.setdefault(data["profile"], []).append(relative)
    result: dict[str, str] = {}
    for identifier, directories in found.items():
        if len(directories) > 1:
            skipped.append(f"{identifier}: identyfikator użyty w katalogach {', '.join(directories)}")
            continue
        result[identifier] = directories[0]
    _konta.clear()
    _konta.update(result)
    _skipped_accounts[:] = skipped
    _korzen_kont[:] = [str(korzen)]
    return dict(result)


def katalog_konta(projekt: str, miejsce: str) -> str | None:
    """Katalog konta miejsca (`danaco-<konto>-config`) albo `None`, gdy miejsce nie leży w układzie kont."""
    if not _konta and _korzen_kont:
        odswiez_konta(_korzen_kont[0])
    return _konta.get(f"{projekt}/{miejsce}")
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
    return k.uruchom(["sh", "-c", 'exec "$@" 2>&1', "sh", *argv], limit_s)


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
# to `danaco-official[-config]` i `danaco-too[-config]`, a nie `danaco-danaco-…`: wyjątki od konwencji `danaco-<projekt>[-config]`
# — ta sama lista co `miejsca.PROJEKTY_Z_PRZEDROSTKIEM_W_NAZWIE` w `danaco-code-cli-config/code-cli/profiles.py` (bez `danaco-too`
# panel rejestrował miejsce jako `too/voice`, a uruchomienia przyznające się do `danaco-too/voice` trafiały poza rejestr).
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
        return sciezka in PLIKI_NOWEGO_UKLADU or sciezka in config_account_files.ACTUAL_FILES or plik_zrodla_konta(sciezka)
    return bool(DOZWOLONE_PLIKI_ZMIANY.match(sciezka))


def usuwalny_przy_cofnieciu(uklad: str, sciezka: str) -> bool:
    """Plik, który cofnięcie zmiany może usunąć (zmiana go utworzyła): pliki ustawień nowego układu i kopie w źródłach konta."""
    removable = sciezka in PLIKI_USUWANE_PRZY_COFNIECIU or (sciezka in config_account_files.ACTUAL_FILES and sciezka != config_account_files.ACCOUNT_FILE)
    return uklad == UKLAD_NOWY and (removable or plik_zrodla_konta(sciezka))


def rozbierz_plik_miejsca(sciezka: str) -> tuple[str, str, str, str] | None:
    """Projekt, miejsce, układ i ścieżka pliku względem katalogu miejsca dla ścieżki z repozytorium albo `None` poza katalogami miejsc."""
    konto = WZOR_PLIKU_KONTA.match(sciezka)
    if konto is not None:
        if not _konta and _korzen_kont:
            odswiez_konta(_korzen_kont[0])
        # Najdłuższy pasujący katalog konfiguracji (zastosowanie w podkatalogu konta ma pierwszeństwo przed samym katalogiem konta).
        reszta = sciezka[len(KATALOG_KONT) + 1:]
        trafienia = sorted(((k, i) for i, k in _konta.items() if reszta.startswith(k + "/")), key=lambda x: len(x[0]), reverse=True)
        if not trafienia:
            return None
        katalog, identyfikator = trafienia[0]
        projekt, _, miejsce = identyfikator.partition("/")
        return projekt, miejsce, UKLAD_NOWY, reszta[len(katalog) + 1:]
    dopasowanie = WZOR_PLIKU_MIEJSCA.match(sciezka)
    if dopasowanie is None:
        return None
    projekt, nowy, miejsce, plik = dopasowanie.groups()
    return projekt, miejsce, UKLAD_NOWY if nowy else UKLAD_DAWNY, plik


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
    zakresu zmiany (instrukcje, polityka serwera, nowe miejsce). Komunikaty nie odsyłają do terminala."""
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
        if czlony[0] == KATALOG_KONT:
            sciezki = [f"{sciezka_miejsca}/{n}" for n in config_account_files.ACTUAL_FILES] + list(config_account_files.COMPANION_PATHS)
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
