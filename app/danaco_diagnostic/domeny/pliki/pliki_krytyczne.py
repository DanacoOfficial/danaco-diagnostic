"""Pliki krytyczne dla serwera (sudoers, sshd, fstab, Caddy, jednostki systemd): rozpoznanie po ścieżce (`KRYTYCZNE`,
`rodzaj_pliku_krytycznego`), oznaczanie ich na liście katalogu (`plik_krytyczny_na_liscie`) i sprawdzenie nowej treści programem narzędziowym w katalogu tymczasowym, zanim cokolwiek zostanie podmienione
(`sprawdz_krytyczny`: `visudo -cf`, `sshd -t`, `findmnt --verify`, `caddy validate`, `systemd-analyze verify`). Uszkodzony `sudoers` albo
`sshd_config` odcina dostęp do serwera, więc zapis z edytora, wysłanie pliku z przeglądarki i zapis w repozytorium konfiguracji przechodzą
przez to sprawdzenie. Plik krytyczny tylko ostrzega w oknie zapisu (zasada: potwierdzenie bez blokad); odmowa dotyczy wyłącznie treści,
której program narzędziowy nie przyjął.
"""

import os
import re
import shutil
import subprocess
import tempfile
from typing import Any

from ...wspolne.sciezki import BladPliku

LIMIT_WALIDATORA_S = 30
LIMIT_KOMUNIKATU_WALIDATORA = 1500
KATALOGI_PROGRAMOW = ("/usr/sbin", "/usr/bin", "/sbin", "/bin", "/usr/local/sbin", "/usr/local/bin")


KRYTYCZNE = (
    ("sudoers", re.compile(r"^/etc/sudoers(\.d/[^/]+)?$")),
    ("sshd", re.compile(r"^/etc/ssh/sshd_config(\.d/[^/]+)?$")),
    ("fstab", re.compile(r"^/etc/fstab$")),
    ("caddy", re.compile(r"^/etc/caddy/.+")),
    # Całe jednostki; drop-iny (`*.service.d/*.conf`) wymagałyby sprawdzenia jednostki razem z kopią katalogu `.d` — do następnej iteracji.
    ("systemd", re.compile(r"^/etc/systemd/system/[^/]+\.(service|timer|socket|mount|path|target)$")),
)


KATALOG_CADDY = "/etc/caddy"
MAKS_PLIK_CADDY_B = 1024 * 1024


def rodzaj_pliku_krytycznego(cel: str) -> str | None:
    for rodzaj, wzorzec in KRYTYCZNE:
        if wzorzec.search(cel):
            return rodzaj
    return None


def plik_krytyczny_na_liscie(katalog: str, rzeczywisty_katalog: str, wpis: dict[str, Any]) -> bool:
    """Czy wpis listy to plik krytyczny (`rodzaj_pliku_krytycznego`: sudoers, sshd, fstab, Caddy, jednostki systemd) pod ścieżką z żądania,
    pod rzeczywistą ścieżką katalogu albo — dla dowiązania — jego celem. Katalogi pomija: sprawdzenie programem narzędziowym dotyczy plików."""
    if wpis["typ"] == "katalog":
        return False
    pelna = os.path.join(katalog, wpis["nazwa"])
    if rodzaj_pliku_krytycznego(pelna) or rodzaj_pliku_krytycznego(os.path.join(rzeczywisty_katalog, wpis["nazwa"])):
        return True
    return wpis["typ"] == "dowiazanie" and rodzaj_pliku_krytycznego(os.path.realpath(pelna)) is not None


def _program(nazwa: str) -> str:
    sciezka_pliku = shutil.which(nazwa, path=os.pathsep.join(KATALOGI_PROGRAMOW) + os.pathsep + os.environ.get("PATH", ""))
    if sciezka_pliku is None:
        raise BladPliku("walidator-niedostepny", f"Nie można sprawdzić poprawności pliku: na serwerze nie ma programu {nazwa}. Zapis wstrzymano.")
    return sciezka_pliku


def _uruchom_walidator(polecenie: list[str], dozwolone_kody: tuple[int, ...] = (0,), katalog: str | None = None) -> None:
    try:
        wynik = subprocess.run(polecenie, capture_output=True, text=True, timeout=LIMIT_WALIDATORA_S, check=False, cwd=katalog,
                               stdin=subprocess.DEVNULL, errors="replace")
    except subprocess.TimeoutExpired as blad:
        raise BladPliku("walidacja-nieudana", f"Sprawdzenie programem {os.path.basename(polecenie[0])} trwało ponad {LIMIT_WALIDATORA_S} s. Zapis wstrzymano.") from blad
    if wynik.returncode not in dozwolone_kody:
        wyjscie = ((wynik.stdout or "") + (wynik.stderr or "")).strip()[-LIMIT_KOMUNIKATU_WALIDATORA:]
        raise BladPliku("walidacja-nieudana", f"Program {os.path.basename(polecenie[0])} odrzucił zmianę (kod {wynik.returncode}); plik nie został zapisany.\n{wyjscie}")


def _udostepnij_do_zapisu(korzen: str) -> None:
    """Kopia drzewa zachowuje prawa oryginału (często tylko do odczytu); w katalogu tymczasowym walidacja musi móc ją zmienić."""
    for katalog, podkatalogi, _ in os.walk(korzen):
        os.chmod(katalog, 0o700)
        for podkatalog in podkatalogi:
            if not os.path.islink(os.path.join(katalog, podkatalog)):
                os.chmod(os.path.join(katalog, podkatalog), 0o700)


def _zapisz_kopie(sciezka_pliku: str, tresc: bytes, prawa: int = 0o600) -> None:
    os.makedirs(os.path.dirname(sciezka_pliku), exist_ok=True)
    if os.path.lexists(sciezka_pliku):
        os.unlink(sciezka_pliku)
    deskryptor = os.open(sciezka_pliku, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, prawa)
    with os.fdopen(deskryptor, "wb") as plik:
        plik.write(tresc)


def _sciezka_w_katalogu_caddy(korzen: str, kandydaci: tuple[str | None, ...]) -> str:
    """Ścieżka pliku względem `korzen`: pierwsza z `kandydaci` leżąca w katalogu Caddy. Ścieżka z żądania ma pierwszeństwo przed
    rzeczywistą, bo to ją Caddyfile importuje; cel dowiązania spoza katalogu nie może wyjść poza kopię roboczą."""
    for kandydat in kandydaci:
        if kandydat and os.path.normpath(kandydat).startswith(korzen + "/"):
            return os.path.relpath(os.path.normpath(kandydat), korzen)
    raise BladPliku("walidacja-nieudana", "Nie można sprawdzić tego pliku Caddy: leży poza katalogiem konfiguracji Caddy. Zapis wstrzymano.")


def _zastap_dowiazania_w_kopii(korzen_kopii: str, korzen_oryginalu: str, wzgledna: str) -> None:
    """Dowiązanie katalogu na drodze do pliku w kopii roboczej zostaje zastąpione kopią jego celu: zapis kandydata nie może wyjść
    przez dowiązanie poza katalog tymczasowy ani zmienić pliku, na który ono wskazuje. Cel liczy się na oryginale (`korzen_oryginalu`)."""
    biezacy, oryginal = korzen_kopii, korzen_oryginalu
    for czlon in os.path.dirname(wzgledna).split(os.sep):
        if czlon in ("", "."):
            continue
        biezacy, oryginal = os.path.join(biezacy, czlon), os.path.join(oryginal, czlon)
        if os.path.islink(biezacy):
            cel = os.path.realpath(oryginal)
            os.unlink(biezacy)
            if not os.path.isdir(cel):
                raise BladPliku("walidacja-nieudana", "Nie można sprawdzić tego pliku Caddy: jego katalog jest uszkodzonym dowiązaniem. Zapis wstrzymano.")
            shutil.copytree(cel, biezacy, symlinks=True)
            _udostepnij_do_zapisu(biezacy)


def _zastap_dowiazania_plikow_w_kopii(korzen_kopii: str, korzen_oryginalu: str) -> None:
    """Dowiązania do plików w kopii roboczej zastępuje kopiami ich treści, czytanej z oryginału (dowiązanie względne w kopii wskazywałoby
    inne miejsce); inaczej walidator czytałby przez `import` prawdziwy katalog zamiast kandydata."""
    for katalog, _, pliki in os.walk(korzen_kopii):
        for plik in pliki:
            sciezka_pliku = os.path.join(katalog, plik)
            if not os.path.islink(sciezka_pliku):
                continue
            try:
                with open(os.path.join(korzen_oryginalu, os.path.relpath(sciezka_pliku, korzen_kopii)), "rb") as zrodlo:
                    tresc = zrodlo.read(MAKS_PLIK_CADDY_B + 1)
            except OSError:
                continue
            if len(tresc) <= MAKS_PLIK_CADDY_B:
                os.unlink(sciezka_pliku)
                _zapisz_kopie(sciezka_pliku, tresc, 0o644)


def sprawdz_krytyczny(rodzaj: str, cel: str, tresc: bytes, sciezka_zadania: str | None = None) -> None:
    """Sprawdza nową treść w katalogu tymczasowym, zanim cokolwiek zostanie podmienione."""
    with tempfile.TemporaryDirectory(prefix="danaco-walidacja-") as tmp:
        nazwa = os.path.basename(cel)
        if rodzaj == "sudoers":
            kopia = os.path.join(tmp, nazwa)
            _zapisz_kopie(kopia, tresc, 0o440)
            _uruchom_walidator([_program("visudo"), "-cf", kopia])
        elif rodzaj == "sshd":
            katalog_d = "/etc/ssh/sshd_config.d"
            kopia_d = os.path.join(tmp, "sshd_config.d")
            if os.path.isdir(katalog_d):
                shutil.copytree(katalog_d, kopia_d, symlinks=True)
                _udostepnij_do_zapisu(kopia_d)
            if os.path.dirname(cel) == katalog_d:
                _zapisz_kopie(os.path.join(kopia_d, nazwa), tresc)
                with open("/etc/ssh/sshd_config", encoding="utf-8", errors="replace") as plik:
                    glowny = plik.read()
                kopia = os.path.join(tmp, "sshd_config")
                _zapisz_kopie(kopia, glowny.replace(katalog_d + "/", kopia_d + "/").encode("utf-8"))
            else:
                kopia = os.path.join(tmp, "sshd_config")
                _zapisz_kopie(kopia, tresc.replace(katalog_d.encode() + b"/", kopia_d.encode() + b"/"))
            _uruchom_walidator([_program("sshd"), "-t", "-f", kopia])
        elif rodzaj == "fstab":
            kopia = os.path.join(tmp, "fstab")
            _zapisz_kopie(kopia, tresc, 0o644)
            # Kod 64 to tylko ostrzeżenia (np. nieosiągalne źródło); błędy kończą się kodem 1.
            _uruchom_walidator([_program("findmnt"), "--verify", "--tab-file", kopia], (0, 64))
        elif rodzaj == "caddy":
            korzen = KATALOG_CADDY
            kopia_drzewa = os.path.join(tmp, "caddy")
            if os.path.isdir(korzen):
                shutil.copytree(korzen, kopia_drzewa, symlinks=True)
                _udostepnij_do_zapisu(kopia_drzewa)
            wzgledna = _sciezka_w_katalogu_caddy(korzen, (sciezka_zadania, cel))
            _zastap_dowiazania_w_kopii(kopia_drzewa, korzen, wzgledna)
            _zastap_dowiazania_plikow_w_kopii(kopia_drzewa, korzen)
            _zapisz_kopie(os.path.join(kopia_drzewa, wzgledna), tresc, 0o644)
            for katalog, _, pliki in os.walk(kopia_drzewa):
                for plik in pliki:
                    sciezka_pliku = os.path.join(katalog, plik)
                    if os.path.islink(sciezka_pliku) or os.path.getsize(sciezka_pliku) > MAKS_PLIK_CADDY_B:
                        continue
                    with open(sciezka_pliku, "rb") as p:
                        zawartosc = p.read()
                    if korzen.encode() + b"/" in zawartosc:
                        with open(sciezka_pliku, "wb") as p:
                            p.write(zawartosc.replace(korzen.encode() + b"/", kopia_drzewa.encode() + b"/"))
            _uruchom_walidator([_program("caddy"), "validate", "--config", os.path.join(kopia_drzewa, "Caddyfile")])
        elif rodzaj == "systemd":
            kopia = os.path.join(tmp, nazwa)
            _zapisz_kopie(kopia, tresc, 0o644)
            _uruchom_walidator([_program("systemd-analyze"), "verify", kopia])
