"""Pliki dołączone przez właściciela do rozmowy z asystentem: walidacja typu, rozmiaru i nazwy oraz zapis w katalogu roboczym rozmowy.

Plik trafia na serwer (tmpfs `/run`, znika przy restarcie), a asystent dostaje w pytaniu jego ścieżkę i czyta go narzędziem Read.
Przyjmowane są obrazy (rozpoznawane po sygnaturze) i pliki tekstowe (UTF-8 bez bajtów zerowych); nazwa jest oczyszczana ze ścieżek.
"""

import os
import pwd
import re
import shutil
import unicodedata
from pathlib import Path

from .asystent_rozmowy import WZOR_ROZMOWY
from .dziennik import dziennik
from .uprawnienia_uslugi import moze_zmieniac_wlasciciela
from .uwierzytelnianie import BladAkcji

MAKS_ZALACZNIKA_B = 5_000_000
MAKS_TEKSTU_ZALACZNIKA_B = 1_000_000
MAKS_ZALACZNIKOW_W_ROZMOWIE = 20
MAKS_BAJTOW_W_ROZMOWIE = 20_000_000
MAKS_ZALACZNIKOW_W_PYTANIU = 5
MAKS_DLUGOSCI_NAZWY = 60
KATALOG_ZALACZNIKOW = "zalaczniki"
SYGNATURY_OBRAZOW = {"png": (b"\x89PNG\r\n\x1a\n",), "jpg": (b"\xff\xd8\xff",), "jpeg": (b"\xff\xd8\xff",), "gif": (b"GIF87a", b"GIF89a"), "webp": (b"RIFF",)}
ROZSZERZENIA_TEKSTU = frozenset({
    "txt", "md", "log", "json", "csv", "tsv", "yaml", "yml", "conf", "cfg", "ini", "xml", "html", "htm", "css", "js", "ts", "py", "sh", "sql", "toml", "service", "timer",
})
WZOR_NAZWY_ZALACZNIKA = re.compile(r"^\d{2}-[\w.\-]{1,90}\Z")
KOMUNIKAT_LIMITU = (f"W tej rozmowie nie można dodać więcej załączników (najwyżej {MAKS_ZALACZNIKOW_W_ROZMOWIE} plików, "
                    f"{MAKS_BAJTOW_W_ROZMOWIE // 1_000_000} MB łącznie). Zacznij nową rozmowę.")


def oczysc_nazwe(nazwa: str) -> tuple[str, str]:
    """Bezpieczna nazwa pliku (bez ścieżek i znaków specjalnych) i rozszerzenie małymi literami; błąd, gdy brak rozszerzenia albo typ niedozwolony."""
    nazwa = unicodedata.normalize("NFC", nazwa).replace("\\", "/").rsplit("/", 1)[-1]
    trzon, kropka, rozszerzenie = nazwa.rpartition(".")
    rozszerzenie = re.sub(r"[^a-z0-9]", "", rozszerzenie.lower())
    if not kropka or (rozszerzenie not in SYGNATURY_OBRAZOW and rozszerzenie not in ROZSZERZENIA_TEKSTU):
        raise BladAkcji("zalacznik-niedozwolony", "Dołączyć można obrazy (PNG, JPEG, GIF, WebP) i pliki tekstowe (np. TXT, LOG, JSON, YAML, CSV).")
    trzon = re.sub(r"_+", "_", re.sub(r"[^\w.\-]+", "_", trzon)).strip("._")[:MAKS_DLUGOSCI_NAZWY] or "plik"
    return f"{trzon}.{rozszerzenie}", rozszerzenie


def rodzaj_i_tresc(rozszerzenie: str, tresc: bytes) -> str:
    """Rodzaj załącznika (`obraz` albo `tekst`) po sprawdzeniu zawartości; błąd, gdy zawartość nie pasuje do rozszerzenia albo przekracza limit."""
    if not tresc:
        raise BladAkcji("zle-zadanie", "Plik jest pusty.")
    if rozszerzenie in SYGNATURY_OBRAZOW:
        if len(tresc) > MAKS_ZALACZNIKA_B:
            raise BladAkcji("zalacznik-za-duzy", f"Obraz jest za duży (najwyżej {MAKS_ZALACZNIKA_B // 1_000_000} MB).")
        if not tresc.startswith(SYGNATURY_OBRAZOW[rozszerzenie]) or (rozszerzenie == "webp" and tresc[8:12] != b"WEBP"):
            raise BladAkcji("zalacznik-niedozwolony", "Zawartość pliku nie jest obrazem w podanym formacie.")
        return "obraz"
    if len(tresc) > MAKS_TEKSTU_ZALACZNIKA_B:
        raise BladAkcji("zalacznik-za-duzy", f"Plik tekstowy jest za duży (najwyżej {MAKS_TEKSTU_ZALACZNIKA_B // 1_000_000} MB).")
    try:
        tresc.decode("utf-8")
    except UnicodeDecodeError:
        raise BladAkcji("zalacznik-niedozwolony", "Plik tekstowy musi być zapisany w UTF-8.") from None
    if b"\x00" in tresc:
        raise BladAkcji("zalacznik-niedozwolony", "To nie jest plik tekstowy.")
    return "tekst"


def _ustaw_katalog(katalog: Path, gid: int | None) -> None:
    """Grupa (root, grupa konta asystenta) i prawa 0750 katalogu załączników przez deskryptor otwarty bez podążania za dowiązaniem: katalog roboczy
    należy do konta asystenta, które mogłoby podmienić wpis na dowiązanie między `mkdir` a zmianą właściciela; dowiązanie w tym miejscu to odmowa."""
    deskryptor = os.open(katalog, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        if gid is not None:
            os.fchown(deskryptor, 0, gid)
        os.fchmod(deskryptor, 0o750)
    finally:
        os.close(deskryptor)


class Zalaczniki:
    def __init__(self, katalog_roboczy: Path, uzytkownik: str) -> None:
        self._korzen = katalog_roboczy / KATALOG_ZALACZNIKOW
        self._uzytkownik = uzytkownik

    def katalog(self, rozmowa: str) -> Path:
        return self._korzen / rozmowa

    def zapisz(self, rozmowa: str, nazwa: str, tresc: bytes) -> dict[str, str | int]:
        """Zapisuje plik jako `<numer>-<nazwa>` w katalogu rozmowy; zwraca nazwę zapisanego pliku, rodzaj i rozmiar."""
        bezpieczna, rozszerzenie = oczysc_nazwe(nazwa)
        rodzaj = rodzaj_i_tresc(rozszerzenie, tresc)
        katalog = self.katalog(rozmowa)
        istniejace = [p for p in katalog.glob("*") if p.is_file()] if katalog.is_dir() else []
        if len(istniejace) >= MAKS_ZALACZNIKOW_W_ROZMOWIE or sum(p.stat().st_size for p in istniejace) + len(tresc) > MAKS_BAJTOW_W_ROZMOWIE:
            raise BladAkcji("zalacznik-limit", KOMUNIKAT_LIMITU)
        numer = 1 + max((int(p.name[:2]) for p in istniejace if WZOR_NAZWY_ZALACZNIKA.match(p.name)), default=0)
        konto = pwd.getpwnam(self._uzytkownik) if moze_zmieniac_wlasciciela() else None
        for dir_ in (self._korzen, katalog):
            dir_.mkdir(exist_ok=True, mode=0o750)
            _ustaw_katalog(dir_, konto.pw_gid if konto is not None else None)
        # Dwa równoległe załączniki mogą wybrać ten sam numer; zajęty numer oznacza kolejny, a nie błąd 500.
        for _ in range(MAKS_ZALACZNIKOW_W_ROZMOWIE):
            zapisana = f"{numer:02d}-{bezpieczna}"
            plik = katalog / zapisana
            try:
                deskryptor = os.open(plik, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
                break
            except FileExistsError:
                numer += 1
        else:
            raise BladAkcji("zalacznik-limit", KOMUNIKAT_LIMITU)
        with os.fdopen(deskryptor, "wb") as cel:
            if konto is not None:
                # Grupa konta asystenta przez deskryptor, nie po ścieżce: konto asystenta ma zapis w katalogu roboczym i mogłoby podmienić
                # wpis na dowiązanie, zanim usługa zmieni właściciela.
                os.fchown(cel.fileno(), 0, konto.pw_gid)
            cel.write(tresc)
        return {"nazwa": zapisana, "rodzaj": rodzaj, "rozmiar": len(tresc)}

    def sciezki(self, rozmowa: str, nazwy: list[str]) -> list[tuple[Path, str]]:
        """Ścieżki istniejących załączników rozmowy i ich rodzaj, w podanej kolejności; nieistniejące albo o niepoprawnej nazwie są pomijane."""
        wynik = []
        for nazwa in nazwy[:MAKS_ZALACZNIKOW_W_PYTANIU]:
            plik = self.katalog(rozmowa) / nazwa
            if WZOR_NAZWY_ZALACZNIKA.match(nazwa) and plik.is_file():
                wynik.append((plik, "obraz" if plik.suffix.lstrip(".") in SYGNATURY_OBRAZOW else "tekst"))
        return wynik

    def usun_rozmowe(self, rozmowa: str) -> None:
        """Usuwa załączniki rozmowy (to kopie wysłane przez przeglądarkę, leżą w tmpfs, więc nie idą do kosza)."""
        if not WZOR_ROZMOWY.match(rozmowa):
            return
        try:
            shutil.rmtree(self.katalog(rozmowa))
        except FileNotFoundError:
            return
        except OSError as blad:
            dziennik.blad_zrodla("asystent-zalaczniki", blad)
