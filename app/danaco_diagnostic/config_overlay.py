"""Kandydat konfiguracji miejsca sprawdzony przez `danaco-code-cli`, zanim cokolwiek trafi do repozytorium.

Nakładka to tymczasowa kopia układu `danaco-code-cli-config`, w której katalog jednego miejsca jest prawdziwą kopią ze zmienionymi
plikami, a wszystko inne dowiązaniem do repozytorium. `danaco-code-cli --repository <nakładka> --store <magazyn próbny> render
<miejsce> --no-trial` składa wtedy konfigurację tak jak przy zastosowaniu (te same reguły walidacji, ten sam profil i katalog opcji),
ale do osobnego magazynu, więc nic nie zmienia ani w repozytorium, ani w konfiguracji złożonej serwera. Wynik to złożone pliki, które
ekran pokazuje jako podgląd („jak będzie wyglądał prompt i ustawienia”), albo komunikat błędu programu.
"""

import contextlib
import difflib
import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from . import config_git, code_cli_stages as etapy_code_cli
from .config_git import czlon_katalogu, UKLAD_DAWNY, UKLAD_NOWY, uruchom_polaczone
from .config_registry import katalog_miejsca, katalog_zlozony
from .context import BladZrodla, Kontekst
from .settings import Ustawienia
from .authentication import BladAkcji

PLIKI_ZLOZONE = (
    "instructions.txt", "ustawienia.json", "mcp.json", "zmienne.txt", "polecenie.json", "jednostka.conf", "przydzial.json",
    "polityka/managed-settings.json", "odcisk.json",
)
LIMIT_SKLADANIA_S = 90.0
MAKS_ROZMIAR_PLIKU_ZLOZONEGO_B = 512 * 1024
MAKS_LINII_ROZNIC = 400


@contextlib.contextmanager
def nakladka(u: Ustawienia, projekt: str, miejsce: str, pliki: dict[str, str | None], zewnetrzne: dict[str, str | None] | None = None,
             uklad: str | None = None) -> Iterator[tuple[Path, Path]]:
    """Nakładka z podmienionymi plikami miejsca (ścieżki względem katalogu miejsca) i pusty magazyn próbny z przypięciami serwera.
    Wartość `None` oznacza plik usunięty w kandydacie (cofnięcie zmiany, która go utworzyła): w kopii miejsca pliku nie ma, więc składanie widzi go jak
    brakujący. Kopiowany jest katalog miejsca w układzie, w którym miejsce obowiązuje (`danaco-<projekt>-config/` w nowym, `danaco-<projekt>/` w dawnym);
    `uklad` wskazuje układ wprost (miejsce zakładane od zera nie ma jeszcze katalogu, a projekt może go nie mieć).

    Składanie czyta też sąsiednie repozytoria katalogu `danaco-config` (instrukcje z `danaco-system-prompt-config`, serwery MCP, zasady serwera), więc
    obok kopii `danaco-code-cli-config` są dowiązania do wszystkich pozostałych wpisów katalogu nadrzędnego repozytorium. `zewnetrzne` to pliki kandydata
    w tych repozytoriach (ścieżki względem katalogu `danaco-config`, np. `danaco-system-prompt-config/wlasciciel/admin-aplikacja/instrukcja.md`);
    `None` usuwa plik z kopii."""
    repozytorium = u.danaco_config.repozytorium
    tymczasowy = u.katalog_danych_config / "tmp"
    tymczasowy.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(prefix="nakladka.", dir=tymczasowy) as katalog:
        korzen = Path(katalog)
        os.chmod(korzen, 0o700)
        korzen_kopii = korzen / "konfiguracja"
        kopia = korzen_kopii / "danaco-code-cli-config"
        kopia.mkdir(parents=True)
        konto = config_git.katalog_konta(projekt, miejsce) if uklad != UKLAD_DAWNY else None
        for sasiad in repozytorium.parent.iterdir():
            if sasiad.name != repozytorium.name and not sasiad.name.startswith(".") and not (konto and sasiad.name == config_git.KATALOG_KONT):
                (korzen_kopii / sasiad.name).symlink_to(sasiad)
        if konto:
            # Układ kont: katalog konta kopiowany w całości (z sources/), pozostałe konta jako dowiązania; pliki kandydata trafiają do kopii konta.
            konta_kopii = korzen_kopii / config_git.KATALOG_KONT
            konta_kopii.mkdir()
            katalog_konta = konto.split("/")[0]  # zastosowanie w podkatalogu konta: kopiowany cały katalog konta
            for wpis in (repozytorium.parent / config_git.KATALOG_KONT).iterdir():
                if wpis.name == katalog_konta:
                    shutil.copytree(wpis, konta_kopii / katalog_konta, symlinks=True)
                else:
                    (konta_kopii / wpis.name).symlink_to(wpis)
            for wpis in repozytorium.iterdir():
                (kopia / wpis.name).symlink_to(wpis)
            for sciezka, tresc in pliki.items():
                _zapisz_plik_kandydata(konta_kopii / konto, repozytorium.parent / config_git.KATALOG_KONT / konto, sciezka, tresc)
            for sciezka, tresc in (zewnetrzne or {}).items():
                _zapisz_plik_kandydata(korzen_kopii, repozytorium.parent, sciezka, tresc)
            magazyn = korzen / "magazyn"
            (magazyn / "bin").mkdir(parents=True)
            for nazwa_programu, zrodlo in etapy_code_cli.dowiazania_programow(u.danaco_config.magazyn):
                (magazyn / "bin" / nazwa_programu).symlink_to(os.readlink(zrodlo))
            yield kopia, magazyn
            return
        if uklad == UKLAD_NOWY:
            projekt_dir = f"danaco-{czlon_katalogu(projekt)}-config"
        elif uklad == UKLAD_DAWNY:
            projekt_dir = f"danaco-{czlon_katalogu(projekt)}"
        else:
            projekt_dir = katalog_miejsca(u, projekt, miejsce).parent.name
        for wpis in repozytorium.iterdir():
            if wpis.name != projekt_dir:
                (kopia / wpis.name).symlink_to(wpis)
                continue
            (kopia / wpis.name).mkdir()
            for miejsce_wpis in wpis.iterdir():
                if miejsce_wpis.name == miejsce:
                    shutil.copytree(miejsce_wpis, kopia / wpis.name / miejsce, symlinks=True)
                else:
                    (kopia / wpis.name / miejsce_wpis.name).symlink_to(miejsce_wpis)
        cel = kopia / projekt_dir / miejsce
        cel.mkdir(parents=True, exist_ok=True)
        for sciezka, tresc in pliki.items():
            _zapisz_plik_kandydata(cel, repozytorium / projekt_dir / miejsce, sciezka, tresc)
        for sciezka, tresc in (zewnetrzne or {}).items():
            _zapisz_plik_kandydata(korzen_kopii, repozytorium.parent, sciezka, tresc)
        magazyn = korzen / "magazyn"
        (magazyn / "bin").mkdir(parents=True)
        for nazwa_programu, zrodlo in etapy_code_cli.dowiazania_programow(u.danaco_config.magazyn):
            (magazyn / "bin" / nazwa_programu).symlink_to(os.readlink(zrodlo))
        yield kopia, magazyn


def _zapisz_plik_kandydata(cel: Path, oryginal: Path, sciezka: str, tresc: str | None) -> None:
    """Zapis pliku kandydata w kopii miejsca (`tresc` równe `None` usuwa plik z kopii). Dowiązania z repozytorium zostają w kopii dowiązaniami, więc zapis
    przez nie trafiłby do pliku poza kopią: dowiązany katalog zastępuje kopia jego zawartości (cel liczony na `oryginal`, bo dowiązanie względne w kopii
    wskazywałoby inne miejsce), a dowiązany plik — nowy zwykły plik albo, przy usunięciu, samo dowiązanie w kopii znika."""
    czesci = Path(sciezka).parts
    if not czesci or Path(sciezka).is_absolute() or ".." in czesci:
        raise BladAkcji("cel-niedozwolony", f"Ścieżka {sciezka} wychodzi poza katalog miejsca.")
    biezacy, zrodlowy = cel, oryginal
    for czlon in czesci[:-1]:
        biezacy, zrodlowy = biezacy / czlon, zrodlowy / czlon
        if biezacy.is_symlink():
            docelowy = Path(os.path.realpath(zrodlowy))
            if not docelowy.is_dir():
                raise BladAkcji("cel-niedozwolony", f"Katalog {czlon} w ścieżce {sciezka} jest uszkodzonym dowiązaniem.")
            biezacy.unlink()
            shutil.copytree(docelowy, biezacy, symlinks=True)
        biezacy.mkdir(exist_ok=True)
    plik = biezacy / czesci[-1]
    if plik.is_symlink():
        plik.unlink()
    if tresc is None:
        # Usunięcie dotyczy wyłącznie kopii w katalogu tymczasowym nakładki; plik w repozytorium usuwa dopiero zapis zmiany (`config_zapis`).
        with contextlib.suppress(FileNotFoundError):
            plik.unlink()
        return
    deskryptor = os.open(plik, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644)
    with os.fdopen(deskryptor, "w", encoding="utf-8") as cel_pliku:
        cel_pliku.write(tresc)


def zloz_kandydata(k: Kontekst, u: Ustawienia, projekt: str, miejsce: str, pliki: dict[str, str | None], zewnetrzne: dict[str, str | None] | None = None,
                   uklad: str | None = None) -> dict[str, str]:
    """Składa konfigurację kandydata programem `danaco-code-cli`; zwraca złożone pliki (tekst) albo zgłasza `BladAkcji` z opisem po polsku
    (surowy komunikat programu jest w zdaniu po słowie „Szczegóły”). `zewnetrzne` i `uklad`: jak w `nakladka`."""
    identyfikator = f"{projekt}/{miejsce}"
    with nakladka(u, projekt, miejsce, pliki, zewnetrzne, uklad) as (kopia, magazyn):
        argv = [str(u.danaco_config.program), "--server", u.serwer, "--repository", str(kopia), "--store", str(magazyn), "render", identyfikator, "--no-trial"]
        try:
            kod, wyjscie = uruchom_polaczone(k, argv, LIMIT_SKLADANIA_S)
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", f"Nie udało się przygotować konfiguracji do kontroli: {blad}") from blad
        if kod != 0:
            powod = " ".join(w.strip().removeprefix("danaco-code-cli: ") for w in wyjscie.splitlines() if w.strip())[:600]
            raise BladAkcji("cel-niedozwolony", f"Konfiguracja tego miejsca nie przeszła kontroli, więc niczego nie zapisano. Szczegóły: {powod or 'program zakończył się błędem'}")
        zlozone = katalog_zlozony_w(magazyn, projekt, miejsce)
        podstawienia = {str(magazyn): str(u.danaco_config.magazyn), str(kopia.parent): str(u.danaco_config.korzen)}
        wynik = {}
        for nazwa in PLIKI_ZLOZONE:
            plik = zlozone / nazwa
            if plik.is_file() and plik.stat().st_size <= MAKS_ROZMIAR_PLIKU_ZLOZONEGO_B:
                tekst = plik.read_text(encoding="utf-8")
                for stare, nowe in podstawienia.items():
                    tekst = tekst.replace(stare, nowe)
                wynik[nazwa] = tekst
        if not wynik:
            raise BladAkcji("blad-wykonania", "Kontrola nie dała żadnego pliku konfiguracji.")
        return wynik


def brakujace_zrodla(k: Kontekst, u: Ustawienia, repozytorium_kopii: Path, identyfikator: str) -> dict[str, str]:
    """Pliki, których źródła konta (`<konto>-config/sources/`) nie mają albo mają w innej treści niż `danaco-config`, a składanie po zmianie
    będzie czytać (skill, serwer MCP, blok, zasady serwera): ścieżka względem `sources/` → treść z `danaco-config`. Kopie inne niż wzór są
    odświeżane, żeby zmiana pliku wspólnego (np. bloku instrukcji) dotarła do sesji konta (decyzja Danaco Official 17.10.2026)."""
    argv = [str(u.danaco_config.program), "--server", u.serwer, "--repository", str(repozytorium_kopii), "account-sources", identyfikator, "--check"]
    try:
        kod, wyjscie = uruchom_polaczone(k, argv, LIMIT_SKLADANIA_S)
    except BladZrodla as blad:
        raise BladAkcji("blad-wykonania", f"Nie udało się sprawdzić źródeł konta {identyfikator}: {blad}") from blad
    if kod not in (0, 1):
        powod = " ".join(w.strip().removeprefix("danaco-code-cli: ") for w in wyjscie.splitlines() if w.strip())[:600]
        raise BladAkcji("cel-niedozwolony", f"Źródeł konta {identyfikator} nie da się sprawdzić po tej zmianie: {powod or 'program zakończył się błędem'}")
    wynik: dict[str, str] = {}
    for wiersz in wyjscie.splitlines():
        rodzaj, _, sciezka = wiersz.partition("\t")
        if rodzaj not in ("brak", "inne") or not sciezka or sciezka.startswith("/") or ".." in sciezka.split("/"):
            continue
        try:
            wynik[sciezka] = (u.danaco_config.korzen / sciezka).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as blad:
            raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} potrzebny kontu {identyfikator} jest nieczytelny jako tekst: {blad}") from blad
    return wynik


def katalog_zlozony_w(magazyn: Path, projekt: str, miejsce: str) -> Path:
    return magazyn / "profiles" / projekt / miejsce


def aktualne_zlozone(u: Ustawienia, projekt: str, miejsce: str) -> dict[str, str]:
    """Pliki konfiguracji złożonej miejsca na tym serwerze (tekst) do porównania z kandydatem; brak konfiguracji daje pusty słownik."""
    katalog = katalog_zlozony(u, projekt, miejsce)
    wynik = {}
    for nazwa in PLIKI_ZLOZONE:
        plik = katalog / nazwa
        try:
            if plik.is_file() and plik.stat().st_size <= MAKS_ROZMIAR_PLIKU_ZLOZONEGO_B:
                wynik[nazwa] = plik.read_text(encoding="utf-8")
        except OSError:
            continue
    return wynik


def roznice_plikow(stare: dict[str, str], nowe: dict[str, str], pomijane: tuple[str, ...] = ("odcisk.json",)) -> list[dict[str, Any]]:
    """Różnice tekstowe plików (format unified diff) dla plików zmienionych, dodanych albo usuniętych; długie różnice są przycinane."""
    wynik = []
    for nazwa in sorted(set(stare) | set(nowe)):
        if nazwa in pomijane or stare.get(nazwa) == nowe.get(nazwa):
            continue
        linie = list(difflib.unified_diff(
            stare.get(nazwa, "").splitlines(), nowe.get(nazwa, "").splitlines(), fromfile=f"obecny/{nazwa}", tofile=f"nowy/{nazwa}", lineterm="", n=2,
        ))
        wynik.append({
            "plik": nazwa, "rodzaj": "dodany" if nazwa not in stare else "usuniety" if nazwa not in nowe else "zmieniony",
            "roznice": "\n".join(linie[:MAKS_LINII_ROZNIC]), "przyciete": len(linie) > MAKS_LINII_ROZNIC,
        })
    return wynik
