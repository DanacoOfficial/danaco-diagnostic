"""Pliki authorized_keys i drop-iny sshd: rozbiór wierszy, odciski, różnica ze wzorcem i atomowy zapis.

Treść klucza publicznego (część base64) służy tylko do policzenia odcisku i do zapisu wiersza z powrotem do pliku;
do odpowiedzi strony, komunikatów i dziennika trafiają wyłącznie odcisk, typ, komentarz i opcje.
"""

import base64
import binascii
import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

MAKS_ROZMIAR_PLIKU_B = 1024 * 1024
PREFIKSY_TYPOW = ("ssh-", "ecdsa-", "sk-")
OPCJE_ADRESU = "from"


@dataclass(frozen=True)
class Klucz:
    wiersz: str
    opcje: str
    typ: str
    odcisk: str
    komentarz: str

    @property
    def nazwy_opcji(self) -> list[str]:
        """Nazwy opcji bez wartości, np. ["restrict"] albo ["from", "no-agent-forwarding"]."""
        return [opcja.split("=", 1)[0] for opcja in podziel_opcje(self.opcje)]

    @property
    def ogranicza_adres(self) -> bool:
        return OPCJE_ADRESU in self.nazwy_opcji


def podziel_na_tokeny(wiersz: str, maks: int) -> list[str]:
    """Dzieli wiersz na białych znakach poza cudzysłowami; ostatni token zawiera resztę wiersza (komentarz)."""
    tokeny: list[str] = []
    biezacy: list[str] = []
    w_cudzyslowie = False
    przeskocz = False
    for i, znak in enumerate(wiersz):
        if przeskocz:
            przeskocz = False
            biezacy.append(znak)
            continue
        if znak == "\\" and w_cudzyslowie:
            przeskocz = True
            biezacy.append(znak)
        elif znak == '"':
            w_cudzyslowie = not w_cudzyslowie
            biezacy.append(znak)
        elif znak in " \t" and not w_cudzyslowie:
            if biezacy:
                tokeny.append("".join(biezacy))
                biezacy = []
                if len(tokeny) == maks - 1:
                    reszta = wiersz[i + 1:].strip()
                    if reszta:
                        tokeny.append(reszta)
                    return tokeny
        else:
            biezacy.append(znak)
    if biezacy:
        tokeny.append("".join(biezacy))
    return tokeny


def podziel_opcje(opcje: str) -> list[str]:
    """Opcje oddzielone przecinkami poza cudzysłowami."""
    wynik: list[str] = []
    biezaca: list[str] = []
    w_cudzyslowie = False
    for znak in opcje:
        if znak == '"':
            w_cudzyslowie = not w_cudzyslowie
        if znak == "," and not w_cudzyslowie:
            wynik.append("".join(biezaca))
            biezaca = []
        else:
            biezaca.append(znak)
    if biezaca:
        wynik.append("".join(biezaca))
    return [o for o in wynik if o]


def _typ_klucza(token: str) -> bool:
    return token.startswith(PREFIKSY_TYPOW)


def odcisk_klucza(tresc_base64: str) -> str | None:
    try:
        surowy = base64.b64decode(tresc_base64, validate=True)
    except (binascii.Error, ValueError):
        return None
    if not surowy:
        return None
    return "SHA256:" + base64.b64encode(hashlib.sha256(surowy).digest()).decode("ascii").rstrip("=")


def rozbierz_wiersz(wiersz: str) -> Klucz | None:
    """Klucz z jednego wiersza authorized_keys; None dla pustego wiersza, komentarza i wiersza, którego sshd by nie przyjął."""
    wiersz = wiersz.strip()
    if not wiersz or wiersz.startswith("#"):
        return None
    pierwszy = podziel_na_tokeny(wiersz, 2)[0]
    opcje = "" if _typ_klucza(pierwszy) else pierwszy
    tokeny = podziel_na_tokeny(wiersz[len(opcje):].strip(), 3)
    if len(tokeny) < 2 or not _typ_klucza(tokeny[0]):
        return None
    odcisk = odcisk_klucza(tokeny[1])
    if odcisk is None:
        return None
    return Klucz(wiersz=wiersz, opcje=opcje, typ=tokeny[0], odcisk=odcisk, komentarz=tokeny[2] if len(tokeny) > 2 else "")


def rozbierz(tekst: str) -> list[Klucz]:
    return [klucz for wiersz in tekst.splitlines() if (klucz := rozbierz_wiersz(wiersz)) is not None]


@dataclass(frozen=True)
class RoznicaKluczy:
    brakujace: tuple[Klucz, ...]
    # Para: wiersze wzorca danego klucza i jego obecne wiersze o innych opcjach.
    zmienione: tuple[tuple[tuple[Klucz, ...], tuple[Klucz, ...]], ...]
    obce: tuple[Klucz, ...]

    @property
    def do_naprawy(self) -> bool:
        return bool(self.brakujace or self.zmienione)

    @property
    def zgodne(self) -> bool:
        return not (self.brakujace or self.zmienione or self.obce)


def _wedlug_odcisku(klucze: list[Klucz]) -> dict[str, list[Klucz]]:
    wynik: dict[str, list[Klucz]] = {}
    for klucz in klucze:
        wynik.setdefault(klucz.odcisk, []).append(klucz)
    return wynik


def roznica(wzorzec: list[Klucz], obecne: list[Klucz]) -> RoznicaKluczy:
    """Różnica „stan względem wzorca”: klucz o danym odcisku jest brakujący, ma zmienione opcje albo jest obcy."""
    we_wzorcu = _wedlug_odcisku(wzorzec)
    w_stanie = _wedlug_odcisku(obecne)
    brakujace: list[Klucz] = []
    zmienione: list[tuple[tuple[Klucz, ...], tuple[Klucz, ...]]] = []
    for odcisk, oczekiwane in we_wzorcu.items():
        biezace = w_stanie.get(odcisk)
        if biezace is None:
            brakujace.extend(oczekiwane)
            continue
        opcje_oczekiwane = {k.opcje for k in oczekiwane}
        opcje_biezace = {k.opcje for k in biezace}
        if opcje_oczekiwane != opcje_biezace:
            zmienione.append((tuple(oczekiwane), tuple(biezace)))
    obce = [k for odcisk, grupa in w_stanie.items() if odcisk not in we_wzorcu for k in grupa]
    return RoznicaKluczy(tuple(brakujace), tuple(zmienione), tuple(obce))


def przywroc_klucze(tekst: str, wzorzec: list[Klucz]) -> str:
    """Treść pliku po przywróceniu: dodaje brakujące wiersze wzorca i poprawia opcje. Obcych kluczy nie rusza.

    Wiersze, komentarze i kolejność obecnych kluczy zostają; usuwane są tylko wiersze znanego klucza z opcjami innymi niż we wzorcu.
    """
    opcje_wzorca: dict[str, set[str]] = {}
    for klucz in wzorzec:
        opcje_wzorca.setdefault(klucz.odcisk, set()).add(klucz.opcje)
    zostaja: list[str] = []
    obecne: set[tuple[str, str]] = set()
    for wiersz in tekst.splitlines():
        klucz = rozbierz_wiersz(wiersz)
        if klucz is not None and klucz.odcisk in opcje_wzorca and klucz.opcje not in opcje_wzorca[klucz.odcisk]:
            continue
        if klucz is not None:
            obecne.add((klucz.odcisk, klucz.opcje))
        zostaja.append(wiersz)
    dodane = []
    for klucz in wzorzec:
        if (klucz.odcisk, klucz.opcje) not in obecne:
            obecne.add((klucz.odcisk, klucz.opcje))
            dodane.append(klucz.wiersz)
    wiersze = zostaja + dodane
    return "\n".join(wiersze) + "\n" if wiersze else ""


def usun_klucz(tekst: str, odcisk: str) -> str:
    """Treść pliku bez wierszy klucza o podanym odcisku (pozostałe wiersze i komentarze bez zmian)."""
    zostaja = [w for w in tekst.splitlines() if (k := rozbierz_wiersz(w)) is None or k.odcisk != odcisk]
    return "\n".join(zostaja) + "\n" if zostaja else ""


def zapisz_atomowo(sciezka: Path, tresc: bytes, uid: int, gid: int, tryb: int) -> None:
    """Zapis przez plik tymczasowy w tym samym katalogu i podmianę; właściciel i prawa ustawione przed podmianą.

    Plik tymczasowy kończy się na `.tmp`, więc sshd (Include `*.conf`) go nie wczyta, a przy błędzie jest usuwany.
    """
    katalog = sciezka.parent
    deskryptor, tymczasowy = tempfile.mkstemp(dir=katalog, prefix=f".{sciezka.name}.", suffix=".tmp")
    try:
        with os.fdopen(deskryptor, "wb") as plik:
            os.fchown(plik.fileno(), uid, gid)
            os.fchmod(plik.fileno(), tryb)
            plik.write(tresc)
            plik.flush()
            os.fsync(plik.fileno())
        os.replace(tymczasowy, sciezka)
    except BaseException:
        Path(tymczasowy).unlink(missing_ok=True)
        raise
    uchwyt_katalogu = os.open(katalog, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(uchwyt_katalogu)
    finally:
        os.close(uchwyt_katalogu)


def przeczytaj_plik(sciezka: Path) -> bytes | None:
    """Zawartość pliku albo None, gdy go nie ma; zbyt duży plik to błąd, nie cichy skrót."""
    try:
        with sciezka.open("rb") as plik:
            tresc = plik.read(MAKS_ROZMIAR_PLIKU_B + 1)
    except FileNotFoundError:
        return None
    if len(tresc) > MAKS_ROZMIAR_PLIKU_B:
        raise OSError(f"Plik {sciezka} jest zbyt duży (limit {MAKS_ROZMIAR_PLIKU_B // 1024} KiB).")
    return tresc
