"""Odczyt miejsca do edycji i bezpieczny zapis konfiguracji miejsca z panelu: propozycja, kontrola, zatwierdzenie w git, złożenie, publikacja.

Kolejność zapisu (każdy krok może zakończyć się odmową bez śladu w repozytorium):
1. propozycja (`przygotuj_propozycje`): zmiany pól sprawdzone wobec katalogu opcji, pliki kandydata złożone programem
   `danaco-code-cli` w nakładce (`config_nakladka`), całość zapisana w pliku propozycji (ważnym 30 minut) razem ze znacznikiem
   wersji miejsca; treść propozycji nie trafia do tokenów akcji ani do dziennika napraw;
2. zapis (`zapisz`): blokada zapisu, kontrola stanu repozytorium (gałąź, brak trwającej operacji git, brak ręcznych zmian w katalogu
   miejsca), zgodność znacznika wersji, ponowne złożenie kandydata na bieżących plikach, zapis plików, zatwierdzenie z autorem
   (właściciel albo agent) w stopce, złożenie konfiguracji z próbą silnika; gdy próba się nie powiedzie, zmiana jest cofnięta
   zatwierdzeniem odwracającym, a poprzednia działająca konfiguracja złożona zostaje (przywraca ją `danaco-code-cli zloz`);
3. publikacja (`opublikuj`): wypchnięcie zatwierdzenia do repozytorium zdalnego, z którego drugi serwer pobiera konfigurację
   (`wdroz`); niepowodzenie publikacji nie cofa zmiany, tylko jest zgłoszone w wyniku.
"""

import contextlib
import json
import os
import re
import secrets
import stat
import time
from pathlib import Path
from typing import Any

from . import config_historia, config_katalog, config_nakladka, config_rejestr, config_zmiany, eksplorator
from .config_git import (
    DOZWOLONE_PLIKI_ZMIANY, KATALOG_KONFIGURACJI, PREFIKS_TEMATU, STOPKA_COFNIETO, STOPKA_ZATWIERDZIL, STOPKA_ZMIENIL, WZOR_COMMITU,
    WZOR_SCIEZKI_MIEJSCA, blokada_zapisu,
    git, git_lub_blad, katalog_miejsca_wzgledny, ostatnie_wiersze, sprawdz_stan_repozytorium, uruchom_polaczone, wersja_sciezki,
)
from .kontekst import BladZrodla, Kontekst, iso
from .eksplorator import BladPliku
from .pliki import zapisz_atomowo, zapisz_atomowo_w_katalogu
from .poza_piaskownica import uruchom as uruchom_poza_piaskownica
from .ustawienia import Ustawienia
from .uwierzytelnianie import BladAkcji

AUTORZY = ("wlasciciel", "agent")
ETYKIETY_AUTOROW = {"wlasciciel": "właściciel", "agent": "agent"}
WAZNOSC_PROPOZYCJI_S = 1800
MAKS_PROPOZYCJI = 20
LIMIT_ZLOZENIA_S = 240.0
WZOR_IDENTYFIKATORA_PROPOZYCJI = re.compile(r"^[0-9a-f]{32}\Z")
WZOR_MIEJSCA = re.compile(r"^([a-z0-9]+(?:-[a-z0-9]+)*)/([a-z0-9]+(?:-[a-z0-9]+)*)\Z")
POLA_BEZPIECZENSTWA = ("uprawnienia.tryb", "terytorium.zakres", "terytorium.komputer", "terytorium.zapis", "terytorium.odczyt", "terytorium.ukryte", "terytorium.siec", "konto", "polityka", "rodzaj")


def rozbierz_miejsce(wartosc: Any) -> tuple[str, str]:
    if not isinstance(wartosc, str) or not (dopasowanie := WZOR_MIEJSCA.match(wartosc)):
        raise BladAkcji("zle-zadanie", "Miejsce trzeba wskazać w postaci projekt/miejsce (małe litery, cyfry, myślniki).")
    return dopasowanie.group(1), dopasowanie.group(2)


def _autor(wartosc: Any) -> str:
    if wartosc is None:
        return "wlasciciel"
    if wartosc not in AUTORZY:
        raise BladAkcji("zle-zadanie", "Autor zmiany to „wlasciciel” albo „agent”.")
    return str(wartosc)


def _wczytaj_pola(u: Ustawienia, projekt: str, miejsce: str) -> dict[str, Any]:
    plik = config_rejestr.katalog_miejsca(u, projekt, miejsce) / config_zmiany.NAZWA_PLIKU_MIEJSCA
    try:
        pola = json.loads(plik.read_text(encoding="utf-8"))
    except FileNotFoundError as blad:
        raise BladAkcji("cel-zmienil-sie", f"Miejsce {projekt}/{miejsce} nie istnieje w rejestrze. Odśwież stronę.") from blad
    except (OSError, ValueError) as blad:
        raise BladAkcji("cel-niedozwolony", f"Plik miejsca {projekt}/{miejsce} jest nieczytelny: {blad}") from blad
    if not isinstance(pola, dict):
        raise BladAkcji("cel-niedozwolony", f"Plik miejsca {projekt}/{miejsce} nie jest obiektem JSON.")
    return pola


def _tresc_sekcji(u: Ustawienia, projekt: str, miejsce: str, sekcja: str) -> str | None:
    try:
        return (config_rejestr.katalog_miejsca(u, projekt, miejsce) / "tresc" / f"{sekcja}.md").read_text(encoding="utf-8")
    except OSError:
        return None


# --- odczyt miejsca do edycji ---------------------------------------------------------------------------------------


def szczegoly_miejsca(u: Ustawienia, identyfikator: Any) -> dict[str, Any]:
    """Pola, pełna treść sekcji, znacznik wersji, konfiguracja złożona na tym serwerze i ostatnie zmiany jednego miejsca."""
    projekt, miejsce = rozbierz_miejsce(identyfikator)
    pola = _wczytaj_pola(u, projekt, miejsce)
    sekcje = []
    for opis in config_katalog.sekcje_opis():
        surowa = _tresc_sekcji(u, projekt, miejsce, opis["sekcja"])
        tresc = config_rejestr.tresc_sekcji(surowa) if surowa is not None else ""
        sekcje.append({**opis, "istnieje": surowa is not None, "tresc": tresc, "wypelniona": bool(tresc), "znaki": len(tresc)})
    zlozone = config_rejestr.stan_zlozony(u, projekt, miejsce)
    return {
        "id": f"{projekt}/{miejsce}", "projekt": projekt, "miejsce": miejsce, "pola": pola, "sekcje": sekcje,
        "wersja": wersja_sciezki(u, katalog_miejsca_wzgledny(projekt, miejsce)) or "brak",
        "zlozone": None if zlozone is None else {
            "rewizja": zlozone["rewizja"], "wersja_claude": zlozone["wersja_claude"], "elementy": zlozone["elementy"],
            "do_uzupelnienia": zlozone["do_uzupelnienia"], "zmienione_pliki": zlozone["zmienione_pliki"],
        },
        "nieaktualne": config_rejestr.nieaktualne_zlozenie(u, {"projekt": projekt, "miejsce": miejsce, "pola": pola}, zlozone),
        "historia": config_historia.historia(u, {"miejsce": f"{projekt}/{miejsce}", "limit": 10})["zmiany"],
    }


# --- propozycja zmiany ------------------------------------------------------------------------------------------------


def _katalog_propozycji(u: Ustawienia) -> Path:
    return u.katalog_danych_config / "propozycje"


def _sprzatnij_propozycje(u: Ustawienia, teraz: float) -> None:
    katalog = _katalog_propozycji(u)
    if not katalog.is_dir():
        return
    pliki = sorted(katalog.glob("*.json"), key=lambda p: p.stat().st_mtime)
    for numer, plik in enumerate(pliki):
        with contextlib.suppress(OSError):
            if teraz - plik.stat().st_mtime > WAZNOSC_PROPOZYCJI_S or len(pliki) - numer > MAKS_PROPOZYCJI:
                plik.unlink()


def sprawdz_identyfikator_propozycji(identyfikator: Any) -> str:
    if not isinstance(identyfikator, str) or not WZOR_IDENTYFIKATORA_PROPOZYCJI.match(identyfikator):
        raise BladAkcji("zle-zadanie", "Identyfikator propozycji zmiany jest niepoprawny.")
    return identyfikator


def wczytaj_propozycje(u: Ustawienia, identyfikator: Any, teraz: float | None = None) -> dict[str, Any]:
    identyfikator = sprawdz_identyfikator_propozycji(identyfikator)
    plik = _katalog_propozycji(u) / f"{identyfikator}.json"
    try:
        propozycja = json.loads(plik.read_text(encoding="utf-8"))
    except (OSError, ValueError) as blad:
        raise BladAkcji("cel-zmienil-sie", "Propozycja zmiany wygasła albo nie istnieje. Przygotuj podgląd ponownie.") from blad
    if (teraz if teraz is not None else time.time()) > propozycja.get("wygasa", 0):
        raise BladAkcji("cel-zmienil-sie", "Propozycja zmiany wygasła. Przygotuj podgląd ponownie.")
    return propozycja


def usun_propozycje(u: Ustawienia, identyfikator: str) -> None:
    with contextlib.suppress(OSError):
        (_katalog_propozycji(u) / f"{identyfikator}.json").unlink()


def _pliki_zmian(u: Ustawienia, projekt: str, miejsce: str, pola: dict[str, Any], zmiany_pol: Any, zmiany_tresci: Any, katalog: dict[str, Any]) -> tuple[dict[str, str], list[dict[str, Any]], list[dict[str, Any]]]:
    """Nowe pełne pliki miejsca (tylko zmienione), różnice pól i różnice treści."""
    nowe_pola, roznice_pol = config_zmiany.zastosuj_pola(pola, zmiany_pol or {}, katalog["pola"], katalog["opcje"]["modele"])
    pliki: dict[str, str] = {}
    if roznice_pol:
        pliki[config_zmiany.NAZWA_PLIKU_MIEJSCA] = config_zmiany.serializuj_miejsce(nowe_pola)
    roznice_tresci = []
    if zmiany_tresci is not None and not isinstance(zmiany_tresci, dict):
        raise BladAkcji("zle-zadanie", "Zmiany treści muszą być obiektem {sekcja: tekst}.")
    for sekcja, surowa in (zmiany_tresci or {}).items():
        tresc = config_zmiany.sprawdz_tresc_sekcji(sekcja, surowa)
        istniejacy = _tresc_sekcji(u, projekt, miejsce, sekcja)
        obecna = config_rejestr.tresc_sekcji(istniejacy) if istniejacy is not None else ""
        if obecna == tresc:
            continue
        pliki[f"tresc/{sekcja}.md"] = config_zmiany.zloz_plik_sekcji(sekcja, istniejacy, tresc)
        roznice_tresci.append({"sekcja": sekcja, "etykieta": config_katalog.OPISY_SEKCJI[sekcja][0], "znaki_bylo": len(obecna), "znaki_jest": len(tresc)})
    return pliki, roznice_pol, roznice_tresci


def przygotuj_propozycje(k: Kontekst, u: Ustawienia, zadanie: dict[str, Any], teraz: float | None = None) -> dict[str, Any]:
    """Podgląd zmiany: sprawdza ją, składa konfigurację kandydata i zapisuje propozycję do zatwierdzenia akcją `zapisz-konfiguracje-miejsca`."""
    teraz = teraz if teraz is not None else time.time()
    projekt, miejsce = rozbierz_miejsce(zadanie.get("miejsce"))
    autor = _autor(zadanie.get("autor"))
    pola = _wczytaj_pola(u, projekt, miejsce)
    katalog = config_katalog.zbuduj(u)
    pliki, roznice_pol, roznice_tresci = _pliki_zmian(u, projekt, miejsce, pola, zadanie.get("pola"), zadanie.get("tresc"), katalog)
    if not pliki:
        raise BladAkcji("zle-zadanie", "Zmiana niczego nie zmienia: wartości są takie same jak obecne.")
    baza = wersja_sciezki(u, katalog_miejsca_wzgledny(projekt, miejsce)) or "brak"
    if isinstance(zadanie.get("baza"), str) and zadanie["baza"] != baza:
        raise BladAkcji("cel-zmienil-sie", "Konfiguracja miejsca zmieniła się od chwili odczytu (zmienił ją ktoś inny). Odśwież stronę i powtórz zmianę.")
    zlozone = config_nakladka.zloz_kandydata(k, u, projekt, miejsce, pliki)
    obecne = config_nakladka.aktualne_zlozone(u, projekt, miejsce)
    identyfikator = secrets.token_hex(16)
    propozycja = {
        "id": identyfikator, "miejsce": f"{projekt}/{miejsce}", "baza": baza, "autor": autor, "utworzono": iso(teraz), "wygasa": teraz + WAZNOSC_PROPOZYCJI_S,
        "roznice_pol": roznice_pol, "roznice_tresci": roznice_tresci, "pliki": pliki,
    }
    _sprzatnij_propozycje(u, teraz)
    zapisz_atomowo(_katalog_propozycji(u) / f"{identyfikator}.json", json.dumps(propozycja, ensure_ascii=False), 0o600)
    odcisk = _odcisk(zlozone)
    return {
        "propozycja": identyfikator, "miejsce": f"{projekt}/{miejsce}", "baza": baza, "autor": autor, "wygasa_s": WAZNOSC_PROPOZYCJI_S,
        "roznice_pol": roznice_pol, "roznice_tresci": roznice_tresci, "ryzyko": ryzyko_zmiany(roznice_pol),
        "elementy": odcisk.get("elementy", {}), "do_uzupelnienia": odcisk.get("do_uzupelnienia", []),
        "zlozone": zlozone, "roznice_zlozone": config_nakladka.roznice_plikow(obecne, zlozone),
        "obecnie_zlozone": bool(obecne),
    }


def _odcisk(zlozone: dict[str, str]) -> dict[str, Any]:
    try:
        dane = json.loads(zlozone.get("odcisk.json", "{}"))
    except ValueError:
        return {}
    return dane if isinstance(dane, dict) else {}


def ryzyko_zmiany(roznice_pol: list[dict[str, Any]]) -> dict[str, str]:
    dotkniete = [r["etykieta"] for r in roznice_pol if r["pole"] in POLA_BEZPIECZENSTWA]
    if dotkniete:
        return {"poziom": "srednie", "powod": "zmiana dotyczy uprawnień, terytorium albo konta miejsca: " + ", ".join(dotkniete) + "."}
    return {"poziom": "niskie", "powod": "zmiana nie dotyka uprawnień ani terytorium miejsca."}


# --- zatwierdzenie zmiany ---------------------------------------------------------------------------------------------


def _tozsamosc(u: Ustawienia, autor: str) -> tuple[str, str]:
    return f"Danaco Config ({ETYKIETY_AUTOROW[autor]})", u.email_wlasciciela or "noreply@danaco-group.pl"


def _zapisz_pliki(u: Ustawienia, projekt: str, miejsce: str, pliki: dict[str, str]) -> list[str]:
    """Zapis plików miejsca w katalogu otwartym raz, bez dowiązań: dowiązanie w drodze do pliku albo w miejscu pliku to odmowa,
    więc zapis nie trafi do pliku poza repozytorium."""
    katalog = config_rejestr.katalog_miejsca(u, projekt, miejsce)
    for sciezka in pliki:
        if not DOZWOLONE_PLIKI_ZMIANY.match(sciezka):
            raise BladAkcji("cel-niedozwolony", f"Panel nie zmienia pliku {sciezka}.")
    zapisane = []
    with contextlib.ExitStack() as stos:
        try:
            korzen = eksplorator.otworz_katalog(stos, str(katalog), rozwin_dowiazania=False)
        except BladPliku as blad:
            raise BladAkcji("cel-niedozwolony", f"Katalog miejsca {projekt}/{miejsce} nie nadaje się do zapisu: {blad.komunikat}") from blad
        for sciezka, tresc in pliki.items():
            podkatalog, _, nazwa = sciezka.rpartition("/")
            fd = _otworz_podkatalog(stos, korzen.fd, podkatalog, sciezka) if podkatalog else korzen.fd
            try:
                st = os.stat(nazwa, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                st = None
            if st is not None and not stat.S_ISREG(st.st_mode):
                raise BladAkcji("cel-niedozwolony", f"Plik {sciezka} nie jest zwykłym plikiem (może być dowiązaniem), więc panel go nie zapisze.")
            zapisz_atomowo_w_katalogu(fd, nazwa, tresc, stat.S_IMODE(st.st_mode) if st is not None else 0o644)
            zapisane.append(f"{KATALOG_KONFIGURACJI}/danaco-{projekt}/{miejsce}/{sciezka}")
    return zapisane


def _otworz_podkatalog(stos: contextlib.ExitStack, rodzic_fd: int, nazwa: str, sciezka: str) -> int:
    """Podkatalog miejsca (bez dowiązania) otwarty względem katalogu miejsca; brakujący jest tworzony."""
    flagi = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        try:
            fd = os.open(nazwa, flagi, dir_fd=rodzic_fd)
        except FileNotFoundError:
            os.mkdir(nazwa, 0o755, dir_fd=rodzic_fd)
            fd = os.open(nazwa, flagi, dir_fd=rodzic_fd)
    except OSError as blad:
        raise BladAkcji("cel-niedozwolony", f"Katalog pliku {sciezka} nie nadaje się do zapisu (dowiązanie albo brak dostępu).") from blad
    stos.callback(os.close, fd)
    return fd


def _temat(identyfikator: str, roznice_pol: list[dict[str, Any]], roznice_tresci: list[dict[str, Any]]) -> str:
    czesci = []
    if roznice_pol:
        czesci.append(", ".join(r["pole"] for r in roznice_pol[:4]) + (" i inne" if len(roznice_pol) > 4 else ""))
    if roznice_tresci:
        czesci.append("treść: " + ", ".join(r["sekcja"] for r in roznice_tresci))
    return f"{PREFIKS_TEMATU}{identyfikator} — " + "; ".join(czesci)


def _komunikat_zatwierdzenia(temat: str, autor: str, stopki: dict[str, str]) -> str:
    wiersze = [temat, "", f"{STOPKA_ZMIENIL}: {autor}", f"{STOPKA_ZATWIERDZIL}: wlasciciel", *(f"{n}: {w}" for n, w in stopki.items())]
    return "\n".join(wiersze) + "\n"


def _zatwierdz_i_zloz(k: Kontekst, u: Ustawienia, projekt: str, miejsce: str, pliki: dict[str, str], temat: str, autor: str, stopki: dict[str, str]) -> dict[str, Any]:
    """Zapis plików, zatwierdzenie i złożenie z próbą; przy niepowodzeniu próby zmiana jest cofnięta zatwierdzeniem odwracającym."""
    identyfikator = f"{projekt}/{miejsce}"
    zapisane = _zapisz_pliki(u, projekt, miejsce, pliki)
    tozsamosc = _tozsamosc(u, autor)
    try:
        git_lub_blad(u, "add", "--", *zapisane)
        git_lub_blad(u, "commit", "-m", _komunikat_zatwierdzenia(temat, autor, stopki), "--", *zapisane, tozsamosc=tozsamosc)
    except BladAkcji:
        git(u, "reset", "--quiet", "HEAD", "--", *zapisane)
        git(u, "checkout", "--", *zapisane)
        raise
    pelny = git_lub_blad(u, "rev-parse", "HEAD").strip()
    skrot = pelny[:7]
    try:
        kod, wyjscie = uruchom_poza_piaskownica(k, [str(u.danaco_config.program), "--serwer", u.serwer, "zloz", identyfikator], LIMIT_ZLOZENIA_S)
    except BladZrodla as blad:
        kod, wyjscie = 1, str(blad)
    if kod != 0:
        # Cofa się własne zatwierdzenie z jego skrótu, a nie „HEAD”: między zatwierdzeniem a próbą ktoś mógł dopisać kolejne.
        odwrocenie = git(u, "revert", "--no-edit", pelny, tozsamosc=tozsamosc)
        powod = ostatnie_wiersze(wyjscie)
        cofniete = "Zmiana została cofnięta zatwierdzeniem odwracającym, poprzednia działająca konfiguracja złożona zostaje." if odwrocenie[0] == 0 else (
            "UWAGA: nie udało się cofnąć zatwierdzenia automatycznie (" + ostatnie_wiersze(odwrocenie[1]) + "); cofnij je z historii zmian.")
        raise BladAkcji("blad-wykonania", f"Konfiguracja nie przeszła próby silnika: {powod}. {cofniete}")
    return {"commit": skrot, "zlozono": True, "komunikat_skladania": ostatnie_wiersze(wyjscie, 1)}


def publikuj(u: Ustawienia) -> dict[str, Any]:
    """Wypycha gałąź konfiguracji do repozytorium zdalnego; wynik opisuje, czy się udało (bez zgłaszania wyjątku, bo zmiana jest już zatwierdzona)."""
    publikacja = u.danaco_config.publikacja
    if not publikacja.wlaczona:
        return {"opublikowano": False, "powod": "Publikacja jest wyłączona w ustawieniach (danaco_config.publikacja): drugi serwer nie dostanie zmiany, dopóki jej nie wypchniesz."}
    try:
        kod, wyjscie = git(u, "push", publikacja.zdalne, f"HEAD:refs/heads/{publikacja.galaz}", siec=True)
    except BladZrodla as blad:
        return {"opublikowano": False, "powod": str(blad)}
    if kod != 0:
        return {"opublikowano": False, "powod": ostatnie_wiersze(wyjscie)}
    return {"opublikowano": True, "powod": None}


def _inne_serwery(u: Ustawienia, pola: dict[str, Any]) -> list[str]:
    return [s for s in pola.get("serwery", []) if s != u.serwer and u.sasiad(s) is not None]


def _wynik_zapisu(u: Ustawienia, projekt: str, miejsce: str, zatwierdzenie: dict[str, Any], roznice_pol: list[dict[str, Any]], roznice_tresci: list[dict[str, Any]]) -> dict[str, Any]:
    publikacja = publikuj(u)
    pola = _wczytaj_pola(u, projekt, miejsce)
    nastepne = [{"akcja": "wdroz-konfiguracje-miejsca", "serwer": s, "cel": {"miejsce": f"{projekt}/{miejsce}"}} for s in _inne_serwery(u, pola)] if publikacja["opublikowano"] else []
    komunikat = f"Zapisano zmianę konfiguracji miejsca {projekt}/{miejsce} (zatwierdzenie {zatwierdzenie['commit']}) i złożono ją z próbą silnika."
    if not publikacja["opublikowano"]:
        komunikat += f" Nie wypchnięto jej do repozytorium zdalnego: {publikacja['powod']}"
    return {
        "komunikat": komunikat,
        "szczegoly": {**zatwierdzenie, **publikacja, "roznice_pol": roznice_pol, "roznice_tresci": roznice_tresci, "nastepne": nastepne},
    }


def zapisz(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    """Zatwierdza propozycję `cel['propozycja']` w repozytorium i składa konfigurację miejsca."""
    propozycja = wczytaj_propozycje(u, cel["propozycja"])
    projekt, miejsce = rozbierz_miejsce(propozycja["miejsce"])
    if f"{projekt}/{miejsce}" != cel["miejsce"]:
        raise BladAkcji("zle-zadanie", "Propozycja dotyczy innego miejsca niż w żądaniu.")
    with blokada_zapisu(u):
        sciezka = katalog_miejsca_wzgledny(projekt, miejsce)
        sprawdz_stan_repozytorium(u, sciezka)
        if (wersja_sciezki(u, sciezka) or "brak") != propozycja["baza"]:
            raise BladAkcji("cel-zmienil-sie", "Konfiguracja miejsca zmieniła się od przygotowania podglądu. Przygotuj podgląd ponownie.")
        config_nakladka.zloz_kandydata(k, u, projekt, miejsce, propozycja["pliki"])
        zatwierdzenie = _zatwierdz_i_zloz(
            k, u, projekt, miejsce, propozycja["pliki"], _temat(f"{projekt}/{miejsce}", propozycja["roznice_pol"], propozycja["roznice_tresci"]), propozycja["autor"], {},
        )
        usun_propozycje(u, propozycja["id"])
        return _wynik_zapisu(u, projekt, miejsce, zatwierdzenie, propozycja["roznice_pol"], propozycja["roznice_tresci"])


# --- cofnięcie zmiany -------------------------------------------------------------------------------------------------


def _sprawdz_cofalnosc(u: Ustawienia, commit: str) -> tuple[str, str, str, list[str], str]:
    """Pełny skrót, projekt, miejsce, pliki i temat zatwierdzenia, które można cofnąć; inaczej odmowa z powodem."""
    if not isinstance(commit, str) or not WZOR_COMMITU.match(commit):
        raise BladAkcji("zle-zadanie", "Zatwierdzenie trzeba wskazać skrótem (7–40 znaków szesnastkowych).")
    pelny = git_lub_blad(u, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}").strip()
    if git(u, "merge-base", "--is-ancestor", pelny, "HEAD")[0] != 0:
        raise BladAkcji("cel-niedozwolony", "To zatwierdzenie nie należy do bieżącej gałęzi konfiguracji.")
    rodzice = git_lub_blad(u, "rev-list", "--parents", "-n", "1", pelny).split()
    if len(rodzice) != 2:
        raise BladAkcji("cel-niedozwolony", "Cofnąć można tylko zwykłe zatwierdzenie (nie scalenie i nie pierwsze w historii).")
    pliki = [p for p in git_lub_blad(u, "diff-tree", "--no-commit-id", "--name-only", "-r", pelny).splitlines() if p]
    miejsca = {m.groups() for p in pliki if (m := WZOR_SCIEZKI_MIEJSCA.match(p))}
    if not pliki or len(miejsca) != 1 or any(not WZOR_SCIEZKI_MIEJSCA.match(p) for p in pliki):
        raise BladAkcji("cel-niedozwolony", "Z panelu można cofnąć tylko zmianę plików jednego miejsca. Pozostałe zmiany cofa się w repozytorium.")
    projekt, miejsce = next(iter(miejsca))
    if any(not DOZWOLONE_PLIKI_ZMIANY.match(p.split(f"danaco-{projekt}/{miejsce}/", 1)[1]) for p in pliki):
        raise BladAkcji("cel-niedozwolony", "To zatwierdzenie zmienia pliki, których panel nie cofa (poza miejsce.json i treścią sekcji).")
    temat = git_lub_blad(u, "log", "-1", "--format=%s", pelny).strip()
    if temat.startswith(f"{PREFIKS_TEMATU}cofnięcie"):
        raise BladAkcji("cel-niedozwolony", "To zatwierdzenie samo cofa inną zmianę. Aby ją przywrócić, zapisz konfigurację ponownie.")
    cofniete = git_lub_blad(u, "log", "--format=%H", f"--grep=^{STOPKA_COFNIETO}: {pelny}", "HEAD").split()
    if cofniete:
        raise BladAkcji("cel-niedozwolony", "Ta zmiana została już cofnięta.")
    return pelny, projekt, miejsce, pliki, temat


def _pliki_po_cofnieciu(k: Kontekst, u: Ustawienia, pelny: str, projekt: str, miejsce: str, pliki: list[str]) -> dict[str, str]:
    """Nowa treść plików po odwróceniu zmiany `pelny` na bieżących plikach; konflikt z późniejszymi zmianami kończy się odmową."""
    lista = git_lub_blad(u, "diff", "--no-ext-diff", "--no-textconv", "--binary", f"{pelny}^", pelny, "--", *pliki)
    with config_nakladka.nakladka(u, projekt, miejsce, {}) as (kopia, _):
        lata = kopia.parent / "cofniecie.patch"
        lata.write_text(lista, encoding="utf-8")
        kod, wyjscie = uruchom_polaczone(k, ["git", "-C", str(kopia.parent), "apply", "-R", "--whitespace=nowarn", str(lata)], 30.0)
        if kod != 0:
            raise BladAkcji("cel-niedozwolony", f"Zmiany nie da się cofnąć, bo późniejsze zmiany zmieniły te same wiersze: {ostatnie_wiersze(wyjscie)}")
        wynik = {}
        for sciezka in pliki:
            wzgledna = sciezka.split(f"danaco-{projekt}/{miejsce}/", 1)[1]
            plik = kopia / f"danaco-{projekt}" / miejsce / wzgledna
            if not plik.is_file():
                raise BladAkcji("cel-niedozwolony", f"Cofnięcie usunęłoby plik {wzgledna} (zmiana go utworzyła). Takiej zmiany panel nie cofa.")
            wynik[wzgledna] = plik.read_text(encoding="utf-8")
        return wynik


def opis_cofniecia(u: Ustawienia, commit: Any) -> dict[str, Any]:
    pelny, projekt, miejsce, pliki, temat = _sprawdz_cofalnosc(u, commit)
    return {"commit": pelny[:7], "pelny": pelny, "miejsce": f"{projekt}/{miejsce}", "pliki": pliki, "temat": temat}


def cofnij(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    with blokada_zapisu(u):
        pelny, projekt, miejsce, pliki, temat = _sprawdz_cofalnosc(u, cel["commit"])
        sprawdz_stan_repozytorium(u, katalog_miejsca_wzgledny(projekt, miejsce))
        nowe = _pliki_po_cofnieciu(k, u, pelny, projekt, miejsce, pliki)
        config_nakladka.zloz_kandydata(k, u, projekt, miejsce, nowe)
        tytul = f"{PREFIKS_TEMATU}cofnięcie zmiany {pelny[:7]} w {projekt}/{miejsce}"
        zatwierdzenie = _zatwierdz_i_zloz(k, u, projekt, miejsce, nowe, tytul, "wlasciciel", {STOPKA_COFNIETO: pelny})
        wynik = _wynik_zapisu(u, projekt, miejsce, zatwierdzenie, [], [])
        wynik["komunikat"] = f"Cofnięto zmianę {pelny[:7]} w miejscu {projekt}/{miejsce} (zatwierdzenie {zatwierdzenie['commit']}) i złożono konfigurację z próbą silnika." + (
            "" if wynik["szczegoly"]["opublikowano"] else f" Nie wypchnięto jej do repozytorium zdalnego: {wynik['szczegoly']['powod']}")
        return wynik


# --- wdrożenie na drugim serwerze --------------------------------------------------------------------------------------


def wdroz(k: Kontekst, u: Ustawienia, cel: dict[str, Any]) -> dict[str, Any]:
    """Pobiera zmiany konfiguracji (`git pull --ff-only`) i składa miejsce na tym serwerze; błąd składania zostawia poprzednią konfigurację złożoną."""
    projekt, miejsce = rozbierz_miejsce(cel["miejsce"])
    publikacja = u.danaco_config.publikacja
    with blokada_zapisu(u):
        sprawdz_stan_repozytorium(u, katalog_miejsca_wzgledny(projekt, miejsce))
        try:
            kod, wyjscie = git(u, "pull", "--ff-only", publikacja.zdalne, publikacja.galaz, siec=True)
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", f"Pobranie konfiguracji: {blad}") from blad
        if kod != 0:
            raise BladAkcji("blad-wykonania", f"Nie udało się pobrać konfiguracji (git pull --ff-only): {ostatnie_wiersze(wyjscie)}")
        try:
            kod, wyjscie = uruchom_poza_piaskownica(k, [str(u.danaco_config.program), "--serwer", u.serwer, "zloz", f"{projekt}/{miejsce}"], LIMIT_ZLOZENIA_S)
        except BladZrodla as blad:
            raise BladAkcji("blad-wykonania", f"Złożenie konfiguracji: {blad}") from blad
        if kod != 0:
            raise BladAkcji("blad-wykonania", f"Konfiguracja pobrana, ale nie przeszła złożenia z próbą; poprzednia konfiguracja złożona zostaje: {ostatnie_wiersze(wyjscie)}")
        return {"komunikat": f"Pobrano konfigurację i złożono miejsce {projekt}/{miejsce} na serwerze {u.serwer}.", "szczegoly": {"skladanie": ostatnie_wiersze(wyjscie, 1)}}


def opublikuj_akcja(u: Ustawienia) -> dict[str, Any]:
    wynik = publikuj(u)
    if not wynik["opublikowano"]:
        raise BladAkcji("blad-wykonania", f"Nie wypchnięto konfiguracji: {wynik['powod']}")
    return {"komunikat": "Wypchnięto konfigurację do repozytorium zdalnego.", "szczegoly": wynik}

