"""Operacje git na repozytorium `danaco-config` dla zapisu konfiguracji z panelu: polecenia, blokada zapisu, kontrola stanu przed zapisem.

Wszystkie polecenia idą przez `Kontekst.uruchom` (bez powłoki, ze stałym środowiskiem), więc w testach da się je podmienić. Git działa jako
root na repozytorium, w którego `.git` piszą inne konta, więc wyłączone są haki (`core.hooksPath`), monitor systemu plików i zewnętrzne programy
różnic; konfiguracja pochodzi z wiersza polecenia, a nie z `.git/config`. Wyjście
zawiera stdout i stderr, bo to stderr tłumaczy odmowę gita. Poświadczenia GitHuba (`gh auth git-credential`) są podawane tylko
dla `push` i `pull`, z katalogu konfiguracji `gh` z ustawienia `danaco_config.publikacja.gh_config_dir`.
"""

import contextlib
import fcntl
import os
import re
from collections.abc import Iterator

from .kontekst import BladZrodla, Kontekst
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

LIMIT_GIT_S = 30.0
USTAWIENIA_BEZPIECZNE = (
    "-c", "safe.directory=*", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "core.sshCommand=ssh", "-c", "commit.gpgsign=false",
    "-c", "diff.external=", "-c", "protocol.ext.allow=never",
)
LIMIT_SIECI_GIT_S = 120.0
PLIK_BLOKADY = "zapis.lock"
WZOR_COMMITU = re.compile(r"^[0-9a-f]{7,40}$")
KATALOG_KONFIGURACJI = "danaco-code-cli-config"
WZOR_SCIEZKI_MIEJSCA = re.compile(r"^danaco-code-cli-config/danaco-([a-z0-9-]+)/([a-z0-9-]+)/")
# Pliki miejsca, które panel zmienia i cofa: wszystko inne w katalogu miejsca (README, dodatkowe pliki) zostaje poza panelem.
DOZWOLONE_PLIKI_ZMIANY = re.compile(r"^(miejsce\.json|tresc/(?:tozsamosc|instrukcja|zasady|styl|produkt)\.md)$")
STOPKA_ZMIENIL = "Zmienil"
STOPKA_ZATWIERDZIL = "Zatwierdzil"
STOPKA_COFNIETO = "Cofnieto"
PREFIKS_TEMATU = "Danaco Config: "


def uruchom_polaczone(k: Kontekst, argv: list[str], limit_s: float) -> tuple[int, str]:
    """Kod wyjścia i połączone wyjście (stdout, stderr) polecenia; przekroczenie limitu daje `BladZrodla` z opisem po polsku."""
    return k.uruchom(["sh", "-c", 'exec "$@" 2>&1', "sh", *argv], limit_s)


def git(k: Kontekst, u: Ustawienia, *argumenty: str, limit_s: float = LIMIT_GIT_S, tozsamosc: tuple[str, str] | None = None, siec: bool = False) -> tuple[int, str]:
    polecenie = ["git", "-C", str(u.danaco_config.korzen), *USTAWIENIA_BEZPIECZNE]
    if tozsamosc is not None:
        polecenie += ["-c", f"user.name={tozsamosc[0]}", "-c", f"user.email={tozsamosc[1]}"]
    if siec:
        publikacja = u.danaco_config.publikacja
        polecenie += ["-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential"] if publikacja.gh_config_dir else []
        if publikacja.gh_config_dir:
            polecenie = ["env", f"GH_CONFIG_DIR={publikacja.gh_config_dir}", *polecenie]
    return uruchom_polaczone(k, [*polecenie, *argumenty], LIMIT_SIECI_GIT_S if siec else limit_s)


def git_lub_blad(k: Kontekst, u: Ustawienia, *argumenty: str, tozsamosc: tuple[str, str] | None = None, siec: bool = False) -> str:
    try:
        kod, wyjscie = git(k, u, *argumenty, tozsamosc=tozsamosc, siec=siec)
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


def katalog_miejsca_wzgledny(projekt: str, miejsce: str) -> str:
    return f"{KATALOG_KONFIGURACJI}/danaco-{projekt}/{miejsce}"


def sprawdz_stan_repozytorium(k: Kontekst, u: Ustawienia, sciezka_miejsca: str) -> None:
    """Odmowa, gdy repozytorium nie nadaje się do zapisu: inna gałąź, trwające scalanie albo przebudowa, zamek indeksu, ręczne zmiany w miejscu."""
    korzen = u.danaco_config.korzen
    if not (korzen / ".git").exists():
        raise BladAkcji("cel-niedozwolony", f"{korzen} nie jest repozytorium git.")
    galaz = git_lub_blad(k, u, "symbolic-ref", "--short", "HEAD").strip()
    oczekiwana = u.danaco_config.publikacja.galaz
    if galaz != oczekiwana:
        raise BladAkcji("cel-niedozwolony", f"Repozytorium konfiguracji jest na gałęzi {galaz}, a zapis z panelu działa tylko na gałęzi {oczekiwana}.")
    git_dir = korzen / ".git"
    for nazwa in ("MERGE_HEAD", "REVERT_HEAD", "CHERRY_PICK_HEAD", "rebase-merge", "rebase-apply", "index.lock"):
        if (git_dir / nazwa).exists():
            raise BladAkcji("cel-niedozwolony", f"W repozytorium konfiguracji trwa inna operacja git ({nazwa}). Dokończ ją albo przerwij, zanim zapiszesz zmianę.")
    zmiany = git_lub_blad(k, u, "status", "--porcelain", "--", sciezka_miejsca).strip()
    if zmiany:
        raise BladAkcji("cel-niedozwolony", "W katalogu tego miejsca są niezatwierdzone zmiany plików (ktoś edytuje je ręcznie). Zatwierdź je albo cofnij, zanim zapiszesz zmianę z panelu.")


def wersja_sciezki(k: Kontekst, u: Ustawienia, sciezka: str) -> str | None:
    """Pełny skrót ostatniego zatwierdzenia, które zmieniło ścieżkę (znacznik wersji do kontroli równoczesnej zmiany; skrócony skrót mógłby
    się wydłużyć wraz z historią i fałszywie zgłosić zmianę) albo `None` bez historii."""
    try:
        kod, wyjscie = git(k, u, "log", "-1", "--format=%H", "--", sciezka)
    except BladZrodla:
        return None
    if kod != 0:
        return None
    return wyjscie.strip() or None
