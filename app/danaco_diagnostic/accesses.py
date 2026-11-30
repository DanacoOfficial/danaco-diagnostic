# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Model dostępów (ekran „Dostępy”): terminal panelu, asystent panelu i konta techniczne automatów, wszystko z pliku w danaco-config.

Plik `danaco-server-config/diagnostic/access.json` w repozytorium konfiguracji (wspólny dla obu serwerów) jest jedynym źródłem nazw kont,
kluczy, konsol i plików, do których trafiają skutki zmian. Kod zna tylko schemat: konto terminala, konta techniczne, przedrostki kluczy,
adresy vRack i ścieżki plików pochodzą z pliku, więc zmiana któregokolwiek z nich to zmiana pliku (ekranem albo w repozytorium), nie kodu.

Z modelu wynikają klucze SSH (`klucze_modelu`): po jednym na kierunek źródło → cel dla każdego automatu z wybranym kontem (klucz należy do konta
technicznego na serwerze źródłowym, komentarz `<konto>@<źródło>-<cel>`; wejście ogranicza ForceCommand sshd i lista `remote-commands.tsv`, nie `command=`),
klucze Danaco Official między serwerami (terminal zdalny, asystent) i klucz Danaco Official do komputera właściciela (asystent). Id klucza = komentarz
z „-” zamiast „@” (reguła rejestru `keys.tsv`); `from=` to wyłącznie adres vRack źródła, a dla komputera adresy tunelu z modelu.

Polecenia kont technicznych (`remote-commands.tsv`: serwer, konto, wzorzec, opis) ekran też zmienia; sudoers kont technicznych wynikają z ich wierszy `sudo -n …`.
Dostęp asystenta do komputera zapisuje się w `pc-access.tsv` (`dostep` tak/nie) i sprawdza przed każdym połączeniem (`danaco-diagnostic danaco-official-access`);
w tym samym pliku jest przełącznik kont do wspólnego klucza komputera (ACL na pliku klucza ustawia generator kluczy przy wdrożeniu).
Adresy sieci i hostów pochodzą z rejestru `networks.tsv` i `hosts.tsv` (klucze-ssh 4.6): opcje kluczy mają `from="{siec:<nazwa>}"`, które rozwija generator
`danaco-ssh-keys-deploy`, a ekran pokazuje je rozwinięte.
"""

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .settings import NAZWA_SERWERA, WZOR_UZYTKOWNIKA, Ustawienia
from .authentication import BladAkcji

PLIK_MODELU = "danaco-server-config/diagnostic/access.json"
WERSJA_MODELU = 1
MAKS_MODELU_B = 256 * 1024
WZOR_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}\Z")
WZOR_KATALOGU_SERWERA = re.compile(r"^[a-z][a-z0-9-]{0,30}\Z")
WZOR_SCIEZKI_REPO = re.compile(r"^danaco-[a-z0-9-]+-config/[A-Za-z0-9._/{}-]+\Z")
WZOR_KONTA_KOMPUTERA = re.compile(r"^[^\s:/\\\"'`$]{1,64}\Z")
WZOR_OPCJI_KLUCZA = re.compile(r'^[A-Za-z0-9=,._:"/ {}-]{0,400}\Z')
WZOR_ALIASU = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,62}\Z")
FORMATY_WPISOW = ("json", "dwukropek", "przypisanie", "env", "sudoers-runas", "ssh-user", "ssh-identity")
# Wartości, które wpis może zapisać: wybrane konto, konto źródłowe automatu, ścieżka klucza prywatnego (z `{serwer}` wpisu) i pola asystenta.
WARTOSCI_WPISOW = ("konto", "konto_zrodla", "klucz_prywatny", "ssh_konfiguracja", "bez_hasla", "komputer", "drugi_serwer")
SERWER_WSZYSTKIE = "oba"
WZOR_WZORCA_POLECENIA = re.compile(r"^[^\t\n\r\x00]{1,400}\Z")
MAKS_POLECEN = 200
OPCJE_KONT = ("mechaniczny", "ssh-wymuszone", "bez-ssh", "reczne")
TYPY_KLUCZY = ("ed25519",)
PIERWSZY_UID, OSTATNI_UID = 1050, 1099
CEL_KOMPUTER = "komputer"
ZNACZNIK_EKRANU = "ekran Dostępy (panel diagnostic)"


def _blad(pole: str, opis: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", f"Model dostępów: pole „{pole}” {opis}.")


def _slownik(dane: Any, pole: str, dozwolone: set[str], wymagane: set[str] = frozenset()) -> dict[str, Any]:
    if not isinstance(dane, dict):
        raise _blad(pole, "musi być obiektem")
    nieznane = set(dane) - dozwolone
    if nieznane:
        raise _blad(pole, f"ma nieznane pola: {', '.join(sorted(nieznane))}")
    brak = wymagane - set(dane)
    if brak:
        raise _blad(pole, f"nie ma wymaganych pól: {', '.join(sorted(brak))}")
    return dane


def _tekst(dane: dict[str, Any], klucz: str, pole: str, wzor: re.Pattern[str] | None = None, pusty: bool = False) -> str:
    wartosc = dane.get(klucz, "" if pusty else None)
    if not isinstance(wartosc, str) or (not wartosc and not pusty) or len(wartosc) > 500 or any(ord(z) < 32 for z in wartosc):
        raise _blad(f"{pole}.{klucz}", "musi być niepustym tekstem w jednym wierszu" if not pusty else "musi być tekstem w jednym wierszu")
    if wartosc and wzor is not None and not wzor.match(wartosc):
        raise _blad(f"{pole}.{klucz}", f"ma niedozwoloną wartość „{wartosc}”")
    return wartosc


def _flaga(dane: dict[str, Any], klucz: str, pole: str, domyslna: bool = False) -> bool:
    wartosc = dane.get(klucz, domyslna)
    if not isinstance(wartosc, bool):
        raise _blad(f"{pole}.{klucz}", "musi być wartością true albo false")
    return wartosc


def _konto(dane: dict[str, Any], klucz: str, pole: str, pusty: bool = False) -> str:
    return _tekst(dane, klucz, pole, WZOR_UZYTKOWNIKA, pusty)


def _sciezka_bezwzgledna(dane: dict[str, Any], klucz: str, pole: str) -> str:
    wartosc = _tekst(dane, klucz, pole)
    if not wartosc.startswith("/") or "/../" in wartosc + "/" or "//" in wartosc:
        raise _blad(f"{pole}.{klucz}", "musi być ścieżką bezwzględną bez „..”")
    return wartosc


def _sciezka_repo(dane: dict[str, Any], klucz: str, pole: str) -> str:
    wartosc = _tekst(dane, klucz, pole, WZOR_SCIEZKI_REPO)
    if ".." in wartosc.split("/") or "/secrets/" in f"/{wartosc}/" or "/.git/" in f"/{wartosc}/":
        raise _blad(f"{pole}.{klucz}", "nie może wskazywać „..”, katalogu secrets ani .git")
    return wartosc


@dataclass(frozen=True)
class Serwer:
    nazwa: str
    katalog: str
    adres_vrack: str
    alias_ssh: str
    # Nazwa sieci z networks.tsv z adresem vRack serwera (from= kluczy z tego serwera); bez niej adres wprost z `adres_vrack`.
    siec: str = ""

    def zrodlo_from(self) -> str:
        return f"{{siec:{self.siec}}}" if self.siec else self.adres_vrack


@dataclass(frozen=True)
class Wpis:
    """Miejsce w pliku repozytorium, do którego trafia wartość z modelu: `{serwer}` i `{katalog}` w ścieżce rozwijają się na każdy serwer."""

    plik: str
    format: str
    wartosc: str
    sciezka: str = ""
    klucz: str = ""
    uzytkownik: str = ""
    alias: str = ""


@dataclass(frozen=True)
class Konsola:
    id: str
    etykieta: str
    polecenie: tuple[str, ...]
    wlaczona: bool = True


@dataclass(frozen=True)
class Terminal:
    lokalny: bool
    zdalny: bool
    konto: str
    konsole: tuple[Konsola, ...]
    konsola_domyslna: str

    def konsola(self, identyfikator: str | None) -> Konsola:
        szukana = identyfikator or self.konsola_domyslna
        konsola = next((k for k in self.konsole if k.id == szukana), None)
        if konsola is None or not konsola.wlaczona:
            raise BladAkcji("terminal-niedostepny", f"Konsola „{szukana}” nie jest włączona w konfiguracji dostępów.")
        return konsola


@dataclass(frozen=True)
class PolaczenieKomputera:
    alias: str
    adres: str
    konto: str
    cel_klucza: str
    adresy_zrodel: tuple[str, ...]
    # Program trasy do komputera (ProxyCommand po sprawdzeniu pc-access.tsv) i nazwa pozycji asystenta w kolumnie `konto` pliku pc-access.tsv.
    trasa: str = ""
    pozycja: str = ""
    pomocnik: str = ""
    # Nazwa sieci z networks.tsv z adresami serwerów w tunelu (from= kluczy asystenta); bez niej adresy wprost z `adresy_zrodel`.
    siec_zrodel: str = ""
    # Plik, który pomocnik czyta jako konto łączące się z komputerem (ProxyCommand nie działa jako usługa panelu, a `settings.json`
    # w katalogu sekretów czyta tylko ona): niewrażliwy plik pochodny `danaco-official-access.json` z tylko trzema polami (moduł `danaco_official_access_file`),
    # np. /danaco-nexus/danaco-services/danaco-diagnostic/config/danaco-official-access.json, który usługa zapisuje przy starcie. Puste = domyślne ustawienia programu.
    ustawienia_pomocnika: str = ""

    def zrodla_from(self) -> str:
        return f"{{siec:{self.siec_zrodel}}}" if self.siec_zrodel else ",".join(self.adresy_zrodel)


@dataclass(frozen=True)
class KontaKomputera:
    """Przełącznik kont do wspólnego klucza komputera (klucze-ssh 4.1–4.2): konta z accounts.tsv tych rodzajów, wiersze pc-access.tsv z tym kluczem."""

    klucz: str
    rodzaje: tuple[str, ...]
    # Konta spoza rodzajów (np. konto usługi panelu) i konta ze stałym dostępem na start, gdy nie mają jeszcze wiersza w pc-access.tsv.
    dodatkowe: tuple[str, ...] = ()
    domyslnie: tuple[str, ...] = ()
    # Katalog stanu dostępu doraźnego: <katalog>/<konto>/<id sesji>.json, zapisuje go pomocnik danaco-pc-dostep-sesja; ekran tylko czyta.
    dorazne: str = ""


@dataclass(frozen=True)
class Asystent:
    konto: str
    bez_hasla: bool
    drugi_serwer: bool
    komputer: bool
    polaczenie_komputera: PolaczenieKomputera | None
    wpisy: tuple[Wpis, ...] = ()


@dataclass(frozen=True)
class KontoTechniczne:
    nazwa: str
    uid: int
    opis: str
    dom: str
    opcje: tuple[str, ...]
    serwery: tuple[str, ...]


@dataclass(frozen=True)
class Automat:
    id: str
    etykieta: str
    opis: str
    konto_zrodla: str
    przedrostek_klucza: str
    konto: str
    kierunki: tuple[tuple[str, str], ...]
    opcje_klucza: str
    polecenie_wymuszone: str
    wpisy: tuple[Wpis, ...] = ()
    # Plik ssh_config, z którego program automatu bierze konto i klucz połączenia (wpis z wartością „ssh_konfiguracja”).
    ssh_konfiguracja: str = ""
    # Właściciel klucza prywatnego na serwerze źródłowym; puste = wybrane konto techniczne (klucze-ssh: klucz należy do konta technicznego źródła).
    wlasciciel_klucza: str = ""

    def przedrostek(self) -> str:
        return self.przedrostek_klucza or self.konto

    def wlasciciel(self) -> str:
        return self.wlasciciel_klucza or self.konto


@dataclass(frozen=True)
class Wlasciciel:
    nazwa: str
    przedrostek_klucza: str
    konto: str
    opcje_klucza: str


@dataclass(frozen=True)
class Pliki:
    konta: str
    klucze: str
    autoryzacje: str
    katalog_publicznych: str
    sudoers: str
    dostep_ssh: str
    manifest: str
    ssh_config_wlasciciela: str
    ssh_config_wlasciciela_wdrozony: str
    sudoers_wdrozony: str
    polecenia_zdalne: str = ""
    dostep_komputera: str = ""
    dostep_ssh_wlasciciela: str = ""
    sieci: str = ""
    hosty: str = ""


@dataclass(frozen=True)
class KrokWdrozenia:
    opis: str
    polecenie: tuple[str, ...] = ()
    pobierz: bool = False
    dla_kont: bool = False
    klucze: bool = False


@dataclass(frozen=True)
class Model:
    serwery: dict[str, Serwer]
    katalog_kluczy: str
    typ_klucza: str
    pliki: Pliki
    wlasciciel: Wlasciciel
    terminal: Terminal
    asystent: Asystent
    konta_techniczne: tuple[KontoTechniczne, ...]
    automaty: tuple[Automat, ...]
    wdrozenie: tuple[KrokWdrozenia, ...] = ()
    # Polecenia sprawdzające zapisane pliki przed zatwierdzeniem (np. tests/ssh-keys); niepowodzenie przywraca pliki.
    kontrole: tuple[tuple[str, ...], ...] = ()
    konta_komputera: KontaKomputera | None = None
    surowe: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)

    def konto_techniczne(self, nazwa: str) -> KontoTechniczne | None:
        return next((k for k in self.konta_techniczne if k.nazwa == nazwa), None)

    def sciezka_klucza(self, identyfikator: str) -> str:
        return f"{self.katalog_kluczy}/{identyfikator}"

    def klucz_konta(self, konto: str, zrodlo: str, cel: str) -> str:
        """Ścieżka klucza prywatnego konta panelu (terminal, asystent) z serwera `zrodlo` na drugi serwer `cel`."""
        return self.sciezka_klucza(id_klucza(konto, zrodlo, cel))

    def konta_drugiego_serwera(self) -> list[tuple[str, str]]:
        """Konta panelu, które łączą się z drugim serwerem własnym kluczem: (konto, rola) — terminal zdalny i asystent z dostępem do drugiego serwera."""
        wynik: list[tuple[str, str]] = []
        for wlaczone, konto, rola in ((self.terminal.zdalny, self.terminal.konto, "terminal panelu"), (self.asystent.drugi_serwer, self.asystent.konto, "asystent panelu")):
            if not wlaczone:
                continue
            obecne = next((i for i, (k, _) in enumerate(wynik) if k == konto), None)
            if obecne is None:
                wynik.append((konto, rola))
            else:
                wynik[obecne] = (konto, wynik[obecne][1] + " i " + rola)
        return wynik


@dataclass(frozen=True)
class Klucz:
    """Klucz SSH wynikający z modelu: prywatny tylko na serwerze źródłowym (`wlasciciel`), publiczny w rejestrze i u celu."""

    id: str
    komentarz: str
    zrodlo: str
    wlasciciel: str
    cel_serwer: str
    cel_konto: str
    opcje: str
    opis: str


def id_klucza(przedrostek: str, zrodlo: str, cel: str) -> str:
    return f"{przedrostek}-{zrodlo}-{cel}"


def komentarz_klucza(przedrostek: str, zrodlo: str, cel: str) -> str:
    return f"{przedrostek}@{zrodlo}-{cel}"


# --- wczytanie i walidacja ---------------------------------------------------------------------------------------------------------


def _wpisy(dane: Any, pole: str) -> tuple[Wpis, ...]:
    if dane is None:
        return ()
    if not isinstance(dane, list):
        raise _blad(pole, "musi być listą")
    wynik = []
    for i, w in enumerate(dane):
        miejsce = f"{pole}[{i}]"
        w = _slownik(w, miejsce, {"plik", "format", "wartosc", "sciezka", "klucz", "uzytkownik", "alias"}, {"plik", "format", "wartosc"})
        format_ = _tekst(w, "format", miejsce)
        if format_ not in FORMATY_WPISOW:
            raise _blad(f"{miejsce}.format", f"musi być jednym z: {', '.join(FORMATY_WPISOW)}")
        wartosc = _tekst(w, "wartosc", miejsce)
        if wartosc not in WARTOSCI_WPISOW:
            raise _blad(f"{miejsce}.wartosc", f"musi być jednym z: {', '.join(WARTOSCI_WPISOW)}")
        wpis = Wpis(_sciezka_repo(w, "plik", miejsce), format_, wartosc, _tekst(w, "sciezka", miejsce, re.compile(r"^[A-Za-z0-9_.\[\]*-]{1,120}\Z"), pusty=True),
                    _tekst(w, "klucz", miejsce, re.compile(r"^[A-Za-z_][A-Za-z0-9_-]{0,62}\Z"), pusty=True), _konto(w, "uzytkownik", miejsce, pusty=True),
                    _tekst(w, "alias", miejsce, re.compile(r"^[A-Z][A-Z0-9_]{0,62}\Z"), pusty=True))
        if format_ == "json" and not wpis.sciezka:
            raise _blad(miejsce, "w formacie json wymaga pola „sciezka”")
        if format_ in ("dwukropek", "przypisanie", "env") and not wpis.klucz:
            raise _blad(miejsce, f"w formacie {format_} wymaga pola „klucz”")
        if format_ == "sudoers-runas" and not (wpis.uzytkownik and wpis.alias):
            raise _blad(miejsce, "w formacie sudoers-runas wymaga pól „uzytkownik” i „alias”")
        wynik.append(wpis)
    return tuple(wynik)


def _serwery(dane: Any) -> dict[str, Serwer]:
    if not isinstance(dane, dict) or not dane:
        raise _blad("serwery", "musi być niepustym obiektem nazwa serwera → opis")
    wynik = {}
    for nazwa, opis in dane.items():
        if not isinstance(nazwa, str) or not NAZWA_SERWERA.match(nazwa):
            raise _blad("serwery", f"zawiera niepoprawną nazwę serwera „{nazwa}”")
        opis = _slownik(opis, f"serwery.{nazwa}", {"katalog", "adres_vrack", "alias_ssh", "siec"}, {"katalog", "alias_ssh"})
        adres = _tekst(opis, "adres_vrack", f"serwery.{nazwa}", re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}\Z"), pusty=True)
        siec = _tekst(opis, "siec", f"serwery.{nazwa}", WZOR_ID, pusty=True)
        if not adres and not siec:
            raise _blad(f"serwery.{nazwa}", "musi podać sieć z networks.tsv (siec) albo adres vRack (adres_vrack)")
        wynik[nazwa] = Serwer(nazwa, _tekst(opis, "katalog", f"serwery.{nazwa}", WZOR_KATALOGU_SERWERA), adres, _tekst(opis, "alias_ssh", f"serwery.{nazwa}", WZOR_ALIASU), siec)
    return wynik


def _pliki(dane: Any) -> Pliki:
    pola = {"konta", "klucze", "autoryzacje", "katalog_publicznych", "sudoers", "dostep_ssh", "manifest", "ssh_config_wlasciciela"}
    opcjonalne = {"polecenia_zdalne", "dostep_komputera", "dostep_ssh_wlasciciela", "sieci", "hosty"}
    dane = _slownik(dane, "pliki", pola | opcjonalne | {"ssh_config_wlasciciela_wdrozony", "sudoers_wdrozony"}, pola | {"ssh_config_wlasciciela_wdrozony", "sudoers_wdrozony"})
    return Pliki(**{p: _sciezka_repo(dane, p, "pliki") for p in sorted(pola)},
                 **{p: _sciezka_repo(dane, p, "pliki") if dane.get(p) else "" for p in sorted(opcjonalne)},
                 ssh_config_wlasciciela_wdrozony=_sciezka_bezwzgledna(dane, "ssh_config_wlasciciela_wdrozony", "pliki"),
                 sudoers_wdrozony=_sciezka_bezwzgledna(dane, "sudoers_wdrozony", "pliki"))


def _terminal(dane: Any) -> Terminal:
    dane = _slownik(dane, "terminal", {"lokalny", "zdalny", "konto", "konsole", "konsola_domyslna"}, {"konto", "konsole", "konsola_domyslna"})
    konsole = dane["konsole"]
    if not isinstance(konsole, list) or not konsole or len(konsole) > 20:
        raise _blad("terminal.konsole", "musi być listą od 1 do 20 konsol")
    lista = []
    for i, k in enumerate(konsole):
        miejsce = f"terminal.konsole[{i}]"
        k = _slownik(k, miejsce, {"id", "etykieta", "polecenie", "wlaczona"}, {"id", "etykieta", "polecenie"})
        polecenie = k["polecenie"]
        if (not isinstance(polecenie, list) or not polecenie or len(polecenie) > 16 or not all(isinstance(a, str) and a and len(a) <= 200 and not any(ord(z) < 32 for z in a) for a in polecenie)
                or not polecenie[0].startswith("/")):
            raise _blad(f"{miejsce}.polecenie", "musi być listą argumentów, z których pierwszy to ścieżka bezwzględna programu")
        lista.append(Konsola(_tekst(k, "id", miejsce, WZOR_ID), _tekst(k, "etykieta", miejsce), tuple(polecenie), _flaga(k, "wlaczona", miejsce, True)))
    if len({k.id for k in lista}) != len(lista):
        raise _blad("terminal.konsole", "zawiera powtórzony identyfikator konsoli")
    domyslna = _tekst(dane, "konsola_domyslna", "terminal", WZOR_ID)
    if not any(k.id == domyslna and k.wlaczona for k in lista):
        raise _blad("terminal.konsola_domyslna", "musi wskazywać włączoną konsolę z listy")
    return Terminal(_flaga(dane, "lokalny", "terminal", True), _flaga(dane, "zdalny", "terminal", False), _konto(dane, "konto", "terminal"), tuple(lista), domyslna)


def _asystent(dane: Any) -> Asystent:
    dane = _slownik(dane, "asystent", {"konto", "bez_hasla", "drugi_serwer", "komputer", "polaczenie_komputera", "wpisy"}, {"konto"})
    polaczenie = None
    if dane.get("polaczenie_komputera") is not None:
        p = _slownik(dane["polaczenie_komputera"], "asystent.polaczenie_komputera",
                     {"alias", "adres", "konto", "cel_klucza", "adresy_zrodel", "trasa", "pozycja", "pomocnik", "siec_zrodel", "ustawienia_pomocnika"}, {"alias", "konto"})
        zrodla = p.get("adresy_zrodel", [])
        if not isinstance(zrodla, list) or not all(isinstance(a, str) and re.match(r"^\d{1,3}(?:\.\d{1,3}){3}(?:/\d{1,2})?\Z", a) for a in zrodla):
            raise _blad("asystent.polaczenie_komputera.adresy_zrodel", "musi być listą adresów IPv4")
        siec_zrodel = _tekst(p, "siec_zrodel", "asystent.polaczenie_komputera", WZOR_ID, pusty=True)
        if not zrodla and not siec_zrodel:
            raise _blad("asystent.polaczenie_komputera", "musi podać sieć źródeł z networks.tsv (siec_zrodel) albo adresy (adresy_zrodel)")
        polaczenie = PolaczenieKomputera(_tekst(p, "alias", "asystent.polaczenie_komputera", WZOR_ALIASU),
                                         _tekst(p, "adres", "asystent.polaczenie_komputera", re.compile(r"^[A-Za-z0-9.:-]{1,100}\Z"), pusty=True),
                                         _tekst(p, "konto", "asystent.polaczenie_komputera", WZOR_KONTA_KOMPUTERA),
                                         _tekst(p, "cel_klucza", "asystent.polaczenie_komputera", WZOR_ID, pusty=True), tuple(zrodla),
                                         _sciezka_bezwzgledna(p, "trasa", "asystent.polaczenie_komputera") if p.get("trasa") else "",
                                         _tekst(p, "pozycja", "asystent.polaczenie_komputera", WZOR_UZYTKOWNIKA, pusty=True),
                                         _sciezka_bezwzgledna(p, "pomocnik", "asystent.polaczenie_komputera") if p.get("pomocnik") else "", siec_zrodel,
                                         _sciezka_bezwzgledna(p, "ustawienia_pomocnika", "asystent.polaczenie_komputera") if p.get("ustawienia_pomocnika") else "")
        if polaczenie.pomocnik and not polaczenie.trasa:
            raise _blad("asystent.polaczenie_komputera", "z pomocnikiem kontroli wymaga też programu trasy (trasa)")
    komputer = _flaga(dane, "komputer", "asystent")
    if komputer and polaczenie is None:
        raise _blad("asystent.komputer", "wymaga opisu połączenia z komputerem (polaczenie_komputera)")
    return Asystent(_konto(dane, "konto", "asystent"), _flaga(dane, "bez_hasla", "asystent"), _flaga(dane, "drugi_serwer", "asystent"), komputer, polaczenie,
                    _wpisy(dane.get("wpisy"), "asystent.wpisy"))


def _konta_techniczne(dane: Any, serwery: dict[str, Serwer]) -> tuple[KontoTechniczne, ...]:
    if not isinstance(dane, list):
        raise _blad("konta_techniczne", "musi być listą")
    wynik = []
    for i, k in enumerate(dane):
        miejsce = f"konta_techniczne[{i}]"
        k = _slownik(k, miejsce, {"nazwa", "uid", "opis", "dom", "opcje", "serwery"}, {"nazwa", "uid", "opis", "dom", "serwery"})
        uid = k["uid"]
        if isinstance(uid, bool) or not isinstance(uid, int) or not PIERWSZY_UID <= uid <= OSTATNI_UID:
            raise _blad(f"{miejsce}.uid", f"musi być liczbą z puli kont programów {PIERWSZY_UID}–{OSTATNI_UID}")
        opcje = k.get("opcje", [])
        if not isinstance(opcje, list) or not all(o in OPCJE_KONT for o in opcje):
            raise _blad(f"{miejsce}.opcje", f"musi być listą spośród: {', '.join(OPCJE_KONT)}")
        na_serwerach = k["serwery"]
        if not isinstance(na_serwerach, list) or not na_serwerach or not all(s in serwery for s in na_serwerach):
            raise _blad(f"{miejsce}.serwery", "musi być niepustą listą serwerów z pola „serwery”")
        opis = _tekst(k, "opis", miejsce)
        if "\t" in opis:
            raise _blad(f"{miejsce}.opis", "nie może zawierać tabulatora")
        wynik.append(KontoTechniczne(_konto(k, "nazwa", miejsce), uid, opis, _sciezka_bezwzgledna(k, "dom", miejsce), tuple(opcje), tuple(na_serwerach)))
    if len({k.nazwa for k in wynik}) != len(wynik) or len({k.uid for k in wynik}) != len(wynik):
        raise _blad("konta_techniczne", "ma powtórzoną nazwę albo numer konta")
    return tuple(wynik)


def _kierunki(dane: Any, pole: str, serwery: dict[str, Serwer]) -> tuple[tuple[str, str], ...]:
    if dane is None or dane == "wszystkie":
        return tuple((a, b) for a in serwery for b in serwery if a != b)
    if not isinstance(dane, list) or not dane:
        raise _blad(pole, "musi być „wszystkie” albo niepustą listą par [źródło, cel]")
    wynik = []
    for para in dane:
        if not isinstance(para, list) or len(para) != 2 or para[0] == para[1] or not all(s in serwery for s in para):
            raise _blad(pole, "musi zawierać pary dwóch różnych serwerów z pola „serwery”")
        wynik.append((para[0], para[1]))
    return tuple(wynik)


def _automaty(dane: Any, serwery: dict[str, Serwer], konta: tuple[KontoTechniczne, ...]) -> tuple[Automat, ...]:
    if not isinstance(dane, list):
        raise _blad("automaty", "musi być listą")
    nazwy_kont = {k.nazwa for k in konta}
    wynik = []
    for i, a in enumerate(dane):
        miejsce = f"automaty[{i}]"
        a = _slownik(a, miejsce, {"id", "etykieta", "opis", "konto_zrodla", "przedrostek_klucza", "konto", "kierunki", "opcje_klucza", "polecenie_wymuszone", "wpisy",
                                       "ssh_konfiguracja", "wlasciciel_klucza"}, {"id", "etykieta", "konto_zrodla", "konto"})
        konto = _konto(a, "konto", miejsce, pusty=True)
        if konto and konto not in nazwy_kont:
            raise _blad(f"{miejsce}.konto", f"„{konto}” nie jest kontem technicznym z listy konta_techniczne")
        polecenie = _tekst(a, "polecenie_wymuszone", miejsce, pusty=True)
        if polecenie and (not polecenie.startswith("/") or any(z in polecenie for z in "\"\\\n")):
            raise _blad(f"{miejsce}.polecenie_wymuszone", "musi być ścieżką bezwzględną bez cudzysłowów")
        wynik.append(Automat(
            _tekst(a, "id", miejsce, WZOR_ID), _tekst(a, "etykieta", miejsce), _tekst(a, "opis", miejsce, pusty=True), _konto(a, "konto_zrodla", miejsce),
            _tekst(a, "przedrostek_klucza", miejsce, WZOR_ID, pusty=True), konto, _kierunki(a.get("kierunki"), f"{miejsce}.kierunki", serwery),
            _tekst(a, "opcje_klucza", miejsce, WZOR_OPCJI_KLUCZA, pusty=True), polecenie, _wpisy(a.get("wpisy"), f"{miejsce}.wpisy"),
            _sciezka_bezwzgledna(a, "ssh_konfiguracja", miejsce) if a.get("ssh_konfiguracja") else "", _konto(a, "wlasciciel_klucza", miejsce, pusty=True),
        ))
    if len({a.id for a in wynik}) != len(wynik):
        raise _blad("automaty", "ma powtórzony identyfikator automatu")
    return tuple(wynik)


def _wdrozenie(dane: Any) -> tuple[KrokWdrozenia, ...]:
    if dane is None:
        return ()
    if not isinstance(dane, list) or len(dane) > 20:
        raise _blad("wdrozenie", "musi być listą najwyżej 20 kroków")
    wynik = []
    for i, k in enumerate(dane):
        miejsce = f"wdrozenie[{i}]"
        k = _slownik(k, miejsce, {"opis", "polecenie", "pobierz", "dla_kont", "klucze"}, {"opis"})
        polecenie = k.get("polecenie", [])
        if not isinstance(polecenie, list) or not all(isinstance(a, str) and a and len(a) <= 300 and not any(ord(z) < 32 for z in a) for a in polecenie):
            raise _blad(f"{miejsce}.polecenie", "musi być listą argumentów")
        pobierz = _flaga(k, "pobierz", miejsce)
        klucze = _flaga(k, "klucze", miejsce)
        if [bool(polecenie), pobierz, klucze].count(True) != 1:
            raise _blad(miejsce, "ma dokładnie jedno z: „pobierz”: true, „klucze”: true albo polecenie")
        if polecenie and not (polecenie[0].startswith("/") or polecenie[0].startswith("{korzen}/")):
            raise _blad(f"{miejsce}.polecenie", "zaczyna się od ścieżki bezwzględnej programu albo {korzen}/…")
        wynik.append(KrokWdrozenia(_tekst(k, "opis", miejsce), tuple(polecenie), pobierz, _flaga(k, "dla_kont", miejsce), klucze))
    return tuple(wynik)


def _kontrole(dane: Any) -> tuple[tuple[str, ...], ...]:
    if dane is None:
        return ()
    if not isinstance(dane, list) or len(dane) > 10:
        raise _blad("kontrole", "musi być listą najwyżej 10 poleceń")
    wynik = []
    for i, polecenie in enumerate(dane):
        if (not isinstance(polecenie, list) or not polecenie or not all(isinstance(a, str) and a and len(a) <= 300 and not any(ord(z) < 32 for z in a) for a in polecenie)
                or not (polecenie[0].startswith("/") or polecenie[0].startswith("{korzen}/"))):
            raise _blad(f"kontrole[{i}]", "musi być listą argumentów zaczynającą się od ścieżki programu (bezwzględnej albo {korzen}/…)")
        wynik.append(tuple(polecenie))
    return tuple(wynik)


RODZAJE_KONT = ("tozsamosc", "projekt", "czlonkostwo", "program")


def _konta_komputera(dane: Any) -> KontaKomputera | None:
    if dane is None:
        return None
    dane = _slownik(dane, "konta_komputera", {"klucz", "rodzaje", "dodatkowe", "domyslnie", "dorazne"}, {"klucz", "rodzaje"})
    listy = {}
    for pole in ("dodatkowe", "domyslnie"):
        wartosc = dane.get(pole, [])
        if not isinstance(wartosc, list) or not all(isinstance(x, str) and WZOR_UZYTKOWNIKA.match(x) for x in wartosc):
            raise _blad(f"konta_komputera.{pole}", "musi być listą nazw kont")
        listy[pole] = tuple(wartosc)
    rodzaje = dane["rodzaje"]
    if not isinstance(rodzaje, list) or not rodzaje or not all(r in RODZAJE_KONT for r in rodzaje):
        raise _blad("konta_komputera.rodzaje", f"musi być niepustą listą spośród: {', '.join(RODZAJE_KONT)}")
    return KontaKomputera(_tekst(dane, "klucz", "konta_komputera", re.compile(r"^[a-z0-9][a-z0-9-]{0,126}\Z")), tuple(rodzaje), listy["dodatkowe"], listy["domyslnie"],
                          _sciezka_bezwzgledna(dane, "dorazne", "konta_komputera") if dane.get("dorazne") else "")


def z_danych(dane: Any) -> Model:
    """Model z obiektu JSON; każda niezgodność ze schematem to odmowa z nazwą pola."""
    pola = {"wersja", "opis", "serwery", "klucze", "pliki", "wlasciciel", "terminal", "asystent", "konta_techniczne", "automaty", "wdrozenie", "kontrole", "konta_komputera"}
    dane = _slownik(dane, "(plik)", pola, pola - {"opis", "wdrozenie", "kontrole", "konta_komputera"})
    if dane["wersja"] != WERSJA_MODELU:
        raise _blad("wersja", f"musi mieć wartość {WERSJA_MODELU}")
    serwery = _serwery(dane["serwery"])
    klucze = _slownik(dane["klucze"], "klucze", {"katalog", "typ"}, {"katalog", "typ"})
    typ = _tekst(klucze, "typ", "klucze")
    if typ not in TYPY_KLUCZY:
        raise _blad("klucze.typ", f"musi być jednym z: {', '.join(TYPY_KLUCZY)}")
    w = _slownik(dane["wlasciciel"], "wlasciciel", {"nazwa", "przedrostek_klucza", "konto", "opcje_klucza"}, {"nazwa", "przedrostek_klucza", "konto"})
    wlasciciel = Wlasciciel(_tekst(w, "nazwa", "wlasciciel"), _tekst(w, "przedrostek_klucza", "wlasciciel", WZOR_ID), _konto(w, "konto", "wlasciciel"),
                            _tekst(w, "opcje_klucza", "wlasciciel", WZOR_OPCJI_KLUCZA, pusty=True))
    konta = _konta_techniczne(dane["konta_techniczne"], serwery)
    model = Model(serwery, _sciezka_bezwzgledna(klucze, "katalog", "klucze"), typ, _pliki(dane["pliki"]), wlasciciel, _terminal(dane["terminal"]),
                  _asystent(dane["asystent"]), konta, _automaty(dane["automaty"], serwery, konta), _wdrozenie(dane.get("wdrozenie")), _kontrole(dane.get("kontrole")),
                  _konta_komputera(dane.get("konta_komputera")), surowe=dane)
    if model.asystent.komputer and model.konta_komputera is None:
        raise _blad("asystent.komputer", "wymaga wspólnego klucza komputera (konta_komputera)")
    klucze = klucze_modelu(model)
    ids = [k.id for k in klucze]
    if len(set(ids)) != len(ids):
        raise _blad("automaty", "dają dwa klucze o tym samym identyfikatorze (powtórzony przedrostek klucza)")
    # Decyzja Danaco Official z 16.10.2026: komentarz <konto>@<serwer> mają wyłącznie klucze z komputera właściciela; klucze serwerów zawsze <kto>@<skąd>-<dokąd>.
    zarezerwowane = {*serwery, *(s.alias_ssh for s in serwery.values())}
    for k in klucze:
        if k.komentarz.partition("@")[2] in zarezerwowane:
            raise _blad("klucze", f"komentarz {k.komentarz} ma postać <konto>@<serwer> zarezerwowaną dla kluczy z komputera właściciela")
    return model


def sciezka_modelu(u: Ustawienia) -> Path:
    return u.danaco_config.korzen / PLIK_MODELU


def tekst_modelu(u: Ustawienia) -> str | None:
    """Treść pliku modelu z klonu danaco-config tego serwera albo `None`, gdy go nie ma (zwykły plik, bez dowiązań)."""
    sciezka = sciezka_modelu(u)
    try:
        deskryptor = os.open(sciezka, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return None
    except OSError as blad:
        raise BladAkcji("dostepy-niedostepne", f"Nie da się odczytać modelu dostępów {PLIK_MODELU}: {blad.strerror}.") from blad
    with os.fdopen(deskryptor, "rb") as plik:
        dane = plik.read(MAKS_MODELU_B + 1)
    if len(dane) > MAKS_MODELU_B:
        raise BladAkcji("dostepy-niedostepne", f"Model dostępów {PLIK_MODELU} jest za duży.")
    return dane.decode("utf-8", errors="strict")


def z_tekstu(tekst: str) -> Model:
    try:
        dane = json.loads(tekst)
    except ValueError as blad:
        raise BladAkcji("dostepy-niedostepne", f"Model dostępów nie jest poprawnym JSON: {blad}") from blad
    return z_danych(dane)


def wczytaj(u: Ustawienia) -> Model:
    """Model dostępów tego serwera; brak pliku to odmowa (nic nie ma wartości domyślnej w kodzie)."""
    tekst = tekst_modelu(u)
    if tekst is None:
        raise BladAkcji("dostepy-niedostepne", f"Brak modelu dostępów ({PLIK_MODELU} w repozytorium konfiguracji). Ustaw go na ekranie Dostępy.")
    return z_tekstu(tekst)


# --- klucze wynikające z modelu ------------------------------------------------------------------------------------------------------


def _opcje(*czesci: str) -> str:
    return ",".join(c for c in czesci if c)


def klucze_modelu(m: Model) -> list[Klucz]:
    """Wszystkie klucze, których wymaga model, w stałej kolejności (automaty, Danaco Official między serwerami, Danaco Official do komputera)."""
    wynik: list[Klucz] = []
    for a in m.automaty:
        if not a.konto:
            continue
        for zrodlo, cel in a.kierunki:
            polecenie = f'command="{a.polecenie_wymuszone}"' if a.polecenie_wymuszone else ""
            wynik.append(Klucz(id_klucza(a.przedrostek(), zrodlo, cel), komentarz_klucza(a.przedrostek(), zrodlo, cel), zrodlo, a.wlasciciel(), cel, a.konto,
                               _opcje(a.opcje_klucza, f'from="{m.serwery[zrodlo].zrodlo_from()}"', polecenie), f"{a.etykieta}: {zrodlo} → {cel} jako {a.konto}"))
    # Konta panelu na drugi serwer: klucz <konto>@<źródło>-<cel>, na tym samym koncie celu. Do komputera nie ma osobnych kluczy: wspólny klucz
    # (konta_komputera.klucz) prowadzi rejestr kluczy, a dostęp kont zapisuje pc-access.tsv.
    w = m.wlasciciel
    for konto, rola in m.konta_drugiego_serwera():
        for zrodlo in m.serwery:
            for cel in m.serwery:
                if zrodlo != cel:
                    wynik.append(Klucz(id_klucza(konto, zrodlo, cel), komentarz_klucza(konto, zrodlo, cel), zrodlo, konto, cel, konto,
                                       _opcje(f'from="{m.serwery[zrodlo].zrodlo_from()}"', w.opcje_klucza), f"{rola}: {zrodlo} → {cel} jako {konto}"))
    return wynik


def wybory(m: Model) -> dict[str, Any]:
    """Pola wyboru ekranu (to, co właściciel zmienia) w postaci zwracanej stronie i przyjmowanej w podglądzie."""
    return {
        "terminal": {"lokalny": m.terminal.lokalny, "zdalny": m.terminal.zdalny, "konto": m.terminal.konto, "konsola_domyslna": m.terminal.konsola_domyslna,
                     "konsole": {k.id: k.wlaczona for k in m.terminal.konsole}},
        "asystent": {"konto": m.asystent.konto, "bez_hasla": m.asystent.bez_hasla, "drugi_serwer": m.asystent.drugi_serwer, "komputer": m.asystent.komputer},
        "automaty": {a.id: a.konto for a in m.automaty},
    }


def zastosuj_wybory(m: Model, zmiany: Any) -> dict[str, Any]:
    """Nowy obiekt modelu (JSON) po zmianie pól wyboru; pola spoza ekranu zostają bez zmian, a wynik przechodzi pełną walidację."""
    if not isinstance(zmiany, dict) or set(zmiany) - {"terminal", "asystent", "automaty"}:
        raise BladAkcji("zle-zadanie", "Zmiany dostępów to obiekt z polami terminal, asystent i automaty.")
    dane = json.loads(json.dumps(m.surowe))
    t = zmiany.get("terminal")
    if t is not None:
        t = _slownik(t, "terminal", {"lokalny", "zdalny", "konto", "konsola_domyslna", "konsole"})
        for pole in ("lokalny", "zdalny", "konto", "konsola_domyslna"):
            if pole in t:
                dane["terminal"][pole] = t[pole]
        konsole = t.get("konsole", {})
        if not isinstance(konsole, dict):
            raise _blad("terminal.konsole", "musi być obiektem id konsoli → true/false")
        znane = {k["id"]: k for k in dane["terminal"]["konsole"]}
        for identyfikator, wlaczona in konsole.items():
            if identyfikator not in znane or not isinstance(wlaczona, bool):
                raise _blad("terminal.konsole", f"zawiera nieznaną konsolę albo wartość „{identyfikator}”")
            znane[identyfikator]["wlaczona"] = wlaczona
    a = zmiany.get("asystent")
    if a is not None:
        a = _slownik(a, "asystent", {"konto", "bez_hasla", "drugi_serwer", "komputer"})
        dane["asystent"].update(a)
    automaty = zmiany.get("automaty")
    if automaty is not None:
        if not isinstance(automaty, dict):
            raise _blad("automaty", "musi być obiektem id automatu → konto")
        znane_a = {x["id"]: x for x in dane["automaty"]}
        for identyfikator, konto in automaty.items():
            if identyfikator not in znane_a or not isinstance(konto, str):
                raise _blad("automaty", f"zawiera nieznany automat albo wartość „{identyfikator}”")
            znane_a[identyfikator]["konto"] = konto
    z_danych(dane)
    return dane


# --- polecenia kont technicznych (remote-commands.tsv) ----------------------------------------------------------------------------------

NAGLOWEK_POLECEN = ("serwer", "konto", "wzorzec", "opis")


@dataclass(frozen=True)
class Polecenie:
    serwer: str
    konto: str
    wzorzec: str
    opis: str


def czytaj_polecenia(tekst: str | None) -> list[Polecenie]:
    """Wiersze danych pliku poleceń (komentarze `#` i wiersz nagłówka są pomijane)."""
    wynik = []
    for wiersz in (tekst or "").splitlines():
        if not wiersz.strip() or wiersz.startswith("#"):
            continue
        pola = wiersz.split("\t")
        if tuple(pola) == NAGLOWEK_POLECEN:
            continue
        if len(pola) < 3:
            raise BladAkcji("cel-niedozwolony", f"Plik poleceń kont technicznych ma niepełny wiersz: {wiersz[:80]}")
        wynik.append(Polecenie(pola[0], pola[1], pola[2], pola[3] if len(pola) > 3 else ""))
    return wynik


def sprawdz_polecenia(m: Model, dane: Any) -> list[Polecenie]:
    """Lista poleceń z ekranu: serwer `oba` albo serwer modelu, konto techniczne z modelu, wzorzec w jednym wierszu bez tabulatora."""
    if not isinstance(dane, list) or len(dane) > MAKS_POLECEN:
        raise BladAkcji("zle-zadanie", f"Polecenia kont technicznych to lista najwyżej {MAKS_POLECEN} wierszy.")
    konta = {k.nazwa for k in m.konta_techniczne}
    wynik = []
    for i, w in enumerate(dane):
        miejsce = f"polecenia[{i}]"
        w = _slownik(w, miejsce, {"serwer", "konto", "wzorzec", "opis"}, {"serwer", "konto", "wzorzec"})
        serwer = _tekst(w, "serwer", miejsce)
        if serwer != SERWER_WSZYSTKIE and serwer not in m.serwery:
            raise _blad(f"{miejsce}.serwer", f"musi być „{SERWER_WSZYSTKIE}” albo serwerem z modelu")
        konto = _konto(w, "konto", miejsce)
        if konto not in konta:
            raise _blad(f"{miejsce}.konto", f"„{konto}” nie jest kontem technicznym z modelu")
        opis = _tekst(w, "opis", miejsce, pusty=True)
        wynik.append(Polecenie(serwer, konto, _tekst(w, "wzorzec", miejsce, WZOR_WZORCA_POLECENIA), opis.replace("\t", " ")))
    return wynik


def polecenie_sudo(wzorzec: str) -> str | None:
    """Wpis sudoers z wzorca `sudo -n <program> …`: `*` zostaje, `re:[…]` (sama klasa znaków) przechodzi jako klasa sudoers; inne `re:` to odmowa."""
    if not wzorzec.startswith("sudo -n "):
        return None
    slowa = wzorzec.removeprefix("sudo -n ").split(" ")
    if not slowa[0].startswith("/"):
        raise BladAkcji("zle-zadanie", f"Polecenie „{wzorzec}” musi wołać program sudo ścieżką bezwzględną.")
    wynik = []
    for slowo in slowa:
        if slowo.startswith("re:"):
            klasa = slowo.removeprefix("re:")
            if not re.fullmatch(r"\[[A-Za-z0-9-]{1,40}\]", klasa):
                raise BladAkcji("zle-zadanie", f"Wzorca „{slowo}” w poleceniu sudo nie da się zapisać w sudoers (dozwolona sama klasa znaków, np. re:[1-9]).")
            wynik.append(klasa)
        elif any(z in slowo for z in ",\\:=") :
            raise BladAkcji("zle-zadanie", f"Polecenie sudo „{wzorzec}” zawiera znak niedozwolony w sudoers.")
        else:
            wynik.append(slowo)
    return " ".join(wynik)


def dotyczy_serwera(p: Polecenie, serwer: str) -> bool:
    return p.serwer in (SERWER_WSZYSTKIE, serwer)
