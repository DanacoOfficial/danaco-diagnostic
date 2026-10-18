"""Rozmowy asystenta zapamiętane na serwerze: mapa rozmowa → sesja Code CLI i historia wiadomości do odtworzenia panelu po przeładowaniu strony.

Plik `rozmowy.json` leży w katalogu danych asystenta (obok `konfiguracja/`, gdzie Code CLI trzyma sesje), więc rozmowa przetrwa wydanie
i restart serwera. Plik ma prawa 0600 (tylko konto usługi); treść wiadomości jest już zamaskowana tak jak wszystko, co asystent oddaje stronie.
Okres przechowywania i liczbę rozmów ustawia właściciel (`asystent_ustawienia`); usunięcie rozmowy usuwa też jej sesję Code CLI.
"""

import json
import os
import random
import re
import shutil
import stat
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

from ...dziennik import dziennik
from ...oczyszczanie import maskuj_tekst

PLIK_ROZMOW = "rozmowy.json"
WIEK_ROZMOWY_S = 30 * 24 * 3600
MAKS_WIADOMOSCI_W_ROZMOWIE = 200
MAKS_PIERWSZEGO_PYTANIA = 140
# Identyfikatory rozmowy (`secrets.token_hex(8)`) i sesji Code CLI (UUID); jedyne definicje — importują je `asystent` i `asystent_zalaczniki`.
# Koniec wzorca to `\Z`, nie `$`: `$` dopasowuje się przed końcowym znakiem nowego wiersza, więc `match` przepuszczałby „…\n”.
WZOR_ROZMOWY = re.compile(r"^[0-9a-f]{16}\Z")
WZOR_SESJI = re.compile(r"^[0-9a-f-]{36}\Z")
KOMUNIKAT_ZATRZYMANIA = "Zatrzymano na Twoje polecenie."
KOMUNIKAT_PRZERWANIA = "Odpowiedź została przerwana, zanim się skończyła."


def _napisy(wartosc: Any) -> list[str]:
    return [w for w in wartosc if isinstance(w, str)] if isinstance(wartosc, list) else []


def oczysc_wiadomosc(dane: Any) -> dict[str, Any] | None:
    """Wiadomość w kształcie, który zna strona; inne pola i typy z pliku są odrzucane."""
    if not isinstance(dane, dict) or not isinstance(dane.get("tekst"), str):
        return None
    if dane.get("rola") == "uzytkownik":
        return {"rola": "uzytkownik", "tekst": dane["tekst"], "zalaczniki": _napisy(dane.get("zalaczniki"))}
    if dane.get("rola") != "asystent":
        return None
    propozycje = [p for p in dane.get("propozycje") or [] if isinstance(p, dict)] if isinstance(dane.get("propozycje"), list) else []
    return {
        "rola": "asystent", "tekst": dane["tekst"], "wtracenia": _napisy(dane.get("wtracenia")), "kroki": _napisy(dane.get("kroki")), "propozycje": propozycje,
        "blad": dane["blad"] if isinstance(dane.get("blad"), str) else None, "kod": dane["kod"] if isinstance(dane.get("kod"), str) else None,
    }


def _rozmowa_z_pliku(dane: Any, wzor_rozmowy: re.Pattern[str]) -> tuple[str, dict[str, Any]] | None:
    if not isinstance(dane, dict):
        return None
    identyfikator, sesja, zmieniona = dane.get("id"), dane.get("sesja"), dane.get("zmieniona")
    if not isinstance(identyfikator, str) or not wzor_rozmowy.match(identyfikator) or not isinstance(sesja, str) or not WZOR_SESJI.match(sesja):
        return None
    if not isinstance(dane.get("rozpoczeta"), bool) or isinstance(zmieniona, bool) or not isinstance(zmieniona, (int, float)):
        return None
    wiadomosci = [w for w in (oczysc_wiadomosc(d) for d in dane.get("wiadomosci") or []) if w is not None] if isinstance(dane.get("wiadomosci"), list) else []
    return identyfikator, {"sesja": sesja, "rozpoczeta": dane["rozpoczeta"], "zmieniona": float(zmieniona), "wiadomosci": wiadomosci[-MAKS_WIADOMOSCI_W_ROZMOWIE:]}


def przeterminowana(stan: dict[str, Any], teraz: float, wiek_s: float = WIEK_ROZMOWY_S) -> bool:
    return teraz - stan.get("zmieniona", teraz) > wiek_s


def wczytaj_rozmowy(plik: Path, teraz: float, maks: int, wzor_rozmowy: re.Pattern[str], wiek_s: float = WIEK_ROZMOWY_S) -> "OrderedDict[str, dict[str, Any]]":
    """Rozmowy z pliku od najstarszej do najnowszej, bez przeterminowanych i ponad limit; brak pliku albo plik uszkodzony to pusta mapa."""
    rozmowy: OrderedDict[str, dict[str, Any]] = OrderedDict()
    try:
        dane = json.loads(plik.read_bytes())
    except FileNotFoundError:
        return rozmowy
    except (OSError, ValueError) as blad:
        dziennik.ostrzezenie(f"asystent: plik rozmów {plik} jest nieczytelny ({type(blad).__name__}), rozmowy zaczynają się od nowa")
        return rozmowy
    if not isinstance(dane, dict) or not isinstance(dane.get("rozmowy"), list):
        dziennik.ostrzezenie(f"asystent: plik rozmów {plik} ma niepoprawny układ, rozmowy zaczynają się od nowa")
        return rozmowy
    for wpis in dane["rozmowy"]:
        rozmowa = _rozmowa_z_pliku(wpis, wzor_rozmowy)
        if rozmowa is not None and not przeterminowana(rozmowa[1], teraz, wiek_s):
            rozmowy.pop(rozmowa[0], None)
            rozmowy[rozmowa[0]] = rozmowa[1]
    while len(rozmowy) > maks:
        rozmowy.popitem(last=False)
    return rozmowy


def tresc_pliku(rozmowy: "OrderedDict[str, dict[str, Any]]") -> bytes:
    return json.dumps({"rozmowy": [{"id": identyfikator, **stan} for identyfikator, stan in rozmowy.items()]}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def wiadomosc_pytania(pytanie: str, zalaczniki: list[str]) -> dict[str, Any]:
    return {"rola": "uzytkownik", "tekst": pytanie, "zalaczniki": list(zalaczniki)}


def opis_rozmowy(identyfikator: str, stan: dict[str, Any], aktywna: bool) -> dict[str, Any]:
    """Wiersz listy rozmów w oknie ustawień: czas ostatniej zmiany, pierwsze pytanie (skrócone) i liczba wiadomości."""
    pytania = [w["tekst"] for w in stan["wiadomosci"] if isinstance(w, dict) and w.get("rola") == "uzytkownik" and isinstance(w.get("tekst"), str)]
    pierwsze = " ".join(pytania[0].split()) if pytania else ""
    return {"id": identyfikator, "zmieniona": stan["zmieniona"], "pierwsze_pytanie": pierwsze[:MAKS_PIERWSZEGO_PYTANIA - 1] + "…" if len(pierwsze) > MAKS_PIERWSZEGO_PYTANIA else pierwsze,
            "wiadomosci": len(stan["wiadomosci"]), "aktywna": aktywna}


def _bez_dowiazan(korzen: Path, sciezka: Path) -> bool:
    """Czy żaden katalog na drodze od `korzen` do `sciezka` (bez niej samej) nie jest dowiązaniem; katalog konfiguracji należy do konta asystenta."""
    biezacy = korzen
    for czesc in sciezka.relative_to(korzen).parts[:-1]:
        biezacy = biezacy / czesc
        if biezacy.is_symlink():
            return False
    return not korzen.is_symlink()


def katalogi_projektow(konfiguracja: Path) -> list[Path]:
    """Katalogi projektów Code CLI w katalogu konfiguracji asystenta (nazwę projektu daje miejsce, a wcześniejsze wersje używały innej); bez dowiązań."""
    projekty = konfiguracja / "projects"
    if not projekty.is_dir() or projekty.is_symlink():
        return []
    return sorted(p for p in projekty.iterdir() if p.is_dir() and not p.is_symlink())


def wiek_sesji_cli_s(konfiguracja: Path, sesja: str, teraz: float) -> float | None:
    """Ile sekund temu ostatnio użyto sesji Code CLI (czas zmiany jej transkryptu); `None`, gdy transkryptu nie ma (Code CLI sam go usunął albo sesja nie powstała)."""
    if not WZOR_SESJI.match(sesja):
        return None
    czasy = []
    for projekt in katalogi_projektow(konfiguracja):
        transkrypt = projekt / f"{sesja}.jsonl"
        try:
            if transkrypt.is_file() and not transkrypt.is_symlink():
                czasy.append(transkrypt.stat().st_mtime)
        except OSError:
            continue
    return max(0.0, teraz - max(czasy)) if czasy else None


def przenies_do_kosza(kosz: Path, sciezka: Path) -> None:
    """Przenosi wpis do kosza serwera tak jak nakładka `rm`: pod `<kosz>/<katalog nadrzędny>/<znacznik>_<nazwa>`, na tym samym dysku (samo przemianowanie).

    Dane asystenta leżą w katalogu usług, poza zakresem nakładki `rm` (ta skasowałaby je od razu), więc wpis trafia do kosza wprost. Katalogi kosza
    powstają z prawami 0700, a przeniesiony wpis dostaje 0700 (katalog) albo 0600 (plik): transkrypty zawierają niezamaskowane wyniki poleceń i nie mogą
    stać się czytelne dla grupy, która ma dostęp do reszty kosza. Dowiązanie w drodze do kosza jest odmową. `OSError` oznacza, że wpis nie został przeniesiony."""
    rodzic = os.path.realpath(sciezka.parent)
    flagi = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    zrodlowy = os.open(rodzic, flagi)
    cel = os.open(kosz, flagi)
    try:
        for czlon in [c for c in rodzic.split("/") if c]:
            try:
                os.mkdir(czlon, 0o700, dir_fd=cel)
            except FileExistsError:
                pass
            nowy = os.open(czlon, flagi, dir_fd=cel)
            os.close(cel)
            cel = nowy
        nazwa = f"{time.strftime('%Y-%m-%dT%H-%M-%S', time.gmtime())}-{os.getpid()}-{random.randrange(100000)}_{sciezka.name}"
        os.rename(sciezka.name, nazwa, src_dir_fd=zrodlowy, dst_dir_fd=cel)
        stan = os.stat(nazwa, dir_fd=cel, follow_symlinks=False)
        if not stat.S_ISLNK(stan.st_mode):  # dowiązania nie mają własnych praw; leżą w katalogach 0700
            os.chmod(nazwa, 0o700 if stat.S_ISDIR(stan.st_mode) else 0o600, dir_fd=cel)
    finally:
        os.close(zrodlowy)
        os.close(cel)


def usun_sesje_cli(konfiguracja: Path, sesja: str, kosz: Path | None = None) -> int:
    """Usuwa transkrypt i pliki sesji Code CLI. Z `kosz` (kosz serwera) wpisy idą do kosza (R-10) i znikają razem z nim po dobie; gdy przeniesienie się nie uda
    (inny dysk, kosz zamknięty), wpis zostaje na miejscu, a powód trafia do dziennika. Bez `kosz` albo gdy katalogu kosza nie ma (serwer bez kosza) wpisy są
    kasowane od razu. Pliki zawierają niezamaskowane wyniki poleceń, a właściciel usuwa rozmowę świadomie.

    Usuwane są tylko wpisy nazwane identyfikatorem sesji w znanych katalogach (we wszystkich katalogach projektów); dowiązanie jest usuwane
    jako dowiązanie, a katalog po drodze będący dowiązaniem przerywa usuwanie tego wpisu (konto asystenta mogłoby nim wskazać inne miejsce).
    Zwraca liczbę usuniętych (przeniesionych do kosza) wpisów."""
    if not WZOR_SESJI.match(sesja):
        return 0
    kandydaci = [sciezka for projekt in katalogi_projektow(konfiguracja) for sciezka in (projekt / f"{sesja}.jsonl", projekt / sesja)]
    kandydaci += [konfiguracja / "session-env" / sesja, konfiguracja / "file-history" / sesja]
    katalog_zadan = konfiguracja / "todos"
    if katalog_zadan.is_dir() and not katalog_zadan.is_symlink():
        kandydaci += sorted(katalog_zadan.glob(f"{sesja}*.json"))
    do_kosza = kosz is not None and kosz.is_dir()
    usuniete = 0
    for sciezka in kandydaci:
        if not os.path.lexists(sciezka):
            continue
        if not _bez_dowiazan(konfiguracja, sciezka):
            dziennik.ostrzezenie(f"asystent: pominięto usuwanie {sciezka}, bo w ścieżce jest dowiązanie")
            continue
        try:
            if do_kosza:
                przenies_do_kosza(kosz, sciezka)
            elif sciezka.is_dir() and not sciezka.is_symlink():
                shutil.rmtree(sciezka)
            else:
                sciezka.unlink()
            usuniete += 1
        except OSError as blad:
            dziennik.blad_zrodla("asystent-sesja", blad)
    return usuniete


class ZapisOdpowiedzi:
    """Odpowiedź asystenta złożona ze zdarzeń strumienia tak samo jak na stronie: tekst sprzed narzędzia to wtrącenie, potem kroki, propozycje i błąd."""

    def __init__(self) -> None:
        self.tekst = ""
        self.wtracenia: list[str] = []
        self.kroki: list[str] = []
        self.propozycje: list[dict[str, Any]] = []
        self.blad: str | None = None
        self.kod: str | None = None
        self.zakonczona = False

    def dodaj(self, zdarzenie: dict[str, Any]) -> None:
        typ = zdarzenie.get("typ")
        if typ == "tekst":
            self.tekst += str(zdarzenie.get("t") or "")
        elif typ == "narzedzie":
            if self.tekst.strip():
                self.wtracenia.append(self.tekst.strip())
            self.tekst = ""
            self.kroki.append(str(zdarzenie.get("opis") or ""))
        elif typ == "nowa-sesja":
            self.tekst, self.wtracenia = "", []
        elif typ == "koniec":
            self.tekst, self.propozycje, self.zakonczona = str(zdarzenie.get("tekst") or ""), list(zdarzenie.get("propozycje") or []), True
        elif typ == "blad":
            self.blad, self.kod, self.zakonczona = str(zdarzenie.get("komunikat") or ""), zdarzenie.get("kod"), True

    def wiadomosc(self, przerwana: bool) -> dict[str, Any]:
        """Wiadomość do historii; odpowiedź bez zdarzenia końcowego dostaje opis przerwania jak na stronie (zatrzymanie z tekstem — bez opisu)."""
        blad, kod = self.blad, self.kod
        if not self.zakonczona:
            blad = (None if self.tekst.strip() else KOMUNIKAT_ZATRZYMANIA) if przerwana else KOMUNIKAT_PRZERWANIA
        return {"rola": "asystent", "tekst": maskuj_tekst(self.tekst), "wtracenia": [maskuj_tekst(t) for t in self.wtracenia], "kroki": list(self.kroki),
                "propozycje": self.propozycje, "blad": blad, "kod": kod}
