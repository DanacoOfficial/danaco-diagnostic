# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Konta użytkowników serwera: odczyt z /etc, zakładanie, blokowanie i grupy.

Zmiany zapisują /etc/passwd, /etc/shadow i /etc/group, więc idą przez `poza_sandbox`. Konto blokuje się datą
wygaśnięcia, bo wtedy nie zalogują się ani hasłem, ani kluczem SSH.
"""

import os
import pwd
import re
import struct
import threading
from pathlib import Path
from typing import Any

from . import access as dostep, critical as krytyczne, outside_sandbox as poza_sandbox
from .context import Kontekst, iso
from .action_description import OpisAkcji
from .settings import Ustawienia
from .authentication import BladAkcji

UTWORZ = "utworz-konto"
ZABLOKUJ = "zablokuj-konto"
ODBLOKUJ = "odblokuj-konto"
DODAJ_DO_GRUPY = "dodaj-konto-do-grupy"
USUN_Z_GRUPY = "usun-konto-z-grupy"
AKCJE = (UTWORZ, ZABLOKUJ, ODBLOKUJ, DODAJ_DO_GRUPY, USUN_Z_GRUPY)

PIERWSZY_UID_UZYTKOWNIKA = 1000
UID_NOBODY = 65534
KONTA_WLASCICIELA = ("root", "danaco-official")
# Konta właściciela i usług Danaco; konta projektów, programów i tożsamości z wykazu `accounts/accounts.tsv` repozytorium konfiguracji.
KONTA_NIEUSUWALNE = (
    "root", "danaco-official", "danaco-nexus-agent",
    "danaco-pilot-agent", "danaco-harvey-agent", "danaco-hub", "danaco-console-agent", "danaco-e-kancelaria",
    "danaco-mail-gateway", "danaco-aio-agent", "danaco-pilot-mail", "danaco-lynx-agent", "danaco-lex-database", "danaco-programs",
    "danaco-code-cli-worker", "danaco-code-cli-proxy",
)
PREFIKSY_KONT_USLUG = ("danaco-", "nexus-")
WZOR_NAZWY = re.compile(r"^[a-z_][a-z0-9_-]{0,30}$")
GRUPY_WRAZLIWE = frozenset({
    "root", "sudo", "wheel", "admin", "adm", "shadow", "disk", "docker", "lxd", "kmem", "staff", "systemd-journal", "wlasciciel", "danaco-official",
    "kvm", "libvirt", "danaco-programs-write", "danaco-xvfb", "danaco-vm-clients", "programy-zapis", "ekran", "srodowiska-klienci",
})
GID_PIERWSZEJ_GRUPY_UZYTKOWNIKA = 1000
PLIKI_SUDOERS = ("etc/sudoers", "etc/sudoers.d")
MAKS_GLEBOKOSC_SUDOERS = 8
WZOR_ALIASU_SUDOERS = re.compile(r"^[A-Z][A-Z0-9_]*$")
POLECENIA_BEZ_UZYTKOWNIKOW_SUDOERS = ("Defaults", "Cmnd_Alias", "Host_Alias", "Runas_Alias")
PLIK_DOMYSLNYCH_USERADD = "etc/default/useradd"
KATALOG_DOMOW_DOMYSLNY = "/home"
POWLOKI_BEZ_LOGOWANIA = frozenset({"/usr/sbin/nologin", "/sbin/nologin", "/bin/false", "/usr/bin/false"})
POWLOKA_DOMYSLNA = "/bin/bash"
LIMIT_POLECENIA_S = 30.0
ROZMIAR_WPISU_LASTLOG = 292
MAKS_KLUCZY_DO_ZLICZENIA_B = 1024 * 1024
_BLOKADA_ZMIAN = threading.Lock()


class KontoSerwera:
    def __init__(self, wiersz: list[str]) -> None:
        self.nazwa, _, self.uid, self.gid, _, self.dom, self.powloka = (wiersz + [""] * 7)[:7]
        self.uid_liczba = int(self.uid) if self.uid.isdigit() else -1
        self.gid_liczba = int(self.gid) if self.gid.isdigit() else -1


def _wiersze_pliku(sciezka: Path) -> list[list[str]]:
    try:
        tekst = sciezka.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [w.split(":") for w in tekst.splitlines() if w and not w.startswith("#")]


def _dni_od_epoki(k: Kontekst) -> int:
    return int(k.teraz_unix() // 86400)


def wszystkie_konta(k: Kontekst) -> list[KontoSerwera]:
    return [KontoSerwera(w) for w in _wiersze_pliku(k.korzen / "etc/passwd") if len(w) >= 7]


def wczytaj_konta(k: Kontekst) -> list[KontoSerwera]:
    return [c for c in wszystkie_konta(k) if c.uid_liczba == 0 or PIERWSZY_UID_UZYTKOWNIKA <= c.uid_liczba < UID_NOBODY]


def _logiczne_wiersze(tekst: str) -> list[str]:
    """Wiersze pliku sudoers z połączonymi kontynuacjami (odwrotny ukośnik na końcu wiersza)."""
    wynik, bufor = [], ""
    for wiersz in tekst.splitlines():
        if wiersz.endswith("\\"):
            bufor += wiersz[:-1] + " "
            continue
        wynik.append(bufor + wiersz)
        bufor = ""
    if bufor:
        wynik.append(bufor)
    return wynik


def _pliki_sudoers(k: Kontekst, sciezka: Path, glebokosc: int = 0) -> list[Path]:
    """Plik sudoers albo wszystkie pliki katalogu (bez rozróżniania, które sudo pominie: pominięcie pliku nie może odsłonić grupy)."""
    if glebokosc > MAKS_GLEBOKOSC_SUDOERS:
        return []
    try:
        if sciezka.is_dir():
            return [p for wpis in sorted(sciezka.iterdir()) for p in _pliki_sudoers(k, wpis, glebokosc + 1)]
        return [sciezka] if sciezka.is_file() else []
    except OSError:
        return []


def _dolaczone_sudoers(k: Kontekst, wiersz: str) -> str | None:
    dopasowanie = re.match(r"^[#@](?:include|includedir)\s+(\S+)", wiersz)
    return dopasowanie.group(1).strip('"') if dopasowanie else None


def grupy_z_sudoers(k: Kontekst, gid_na_nazwe: dict[int, str]) -> set[str]:
    """Nazwy grup, których członkowie mają wpis w sudoers (`%grupa` albo `%#gid` w liście użytkowników reguły, także przez `User_Alias`)."""
    kolejka = [k.korzen / PLIKI_SUDOERS[0], k.korzen / PLIKI_SUDOERS[1]]
    odwiedzone: set[Path] = set()
    aliasy: dict[str, list[str]] = {}
    uzyte: set[str] = set()
    grupy: set[str] = set()

    def dodaj_grupe(token: str) -> None:
        nazwa = token[1:]
        if nazwa.startswith("#") and nazwa[1:].isdigit():
            nazwa = gid_na_nazwe.get(int(nazwa[1:]), "")
        if nazwa and not nazwa.startswith(":"):
            grupy.add(nazwa.replace("\\", ""))

    while kolejka:
        sciezka = kolejka.pop(0)
        for plik in _pliki_sudoers(k, sciezka):
            if plik in odwiedzone:
                continue
            odwiedzone.add(plik)
            try:
                tekst = plik.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for wiersz in _logiczne_wiersze(tekst):
                tresc = wiersz.strip()
                dolaczony = _dolaczone_sudoers(k, tresc)
                if dolaczony is not None:
                    kolejka.append(k.korzen / dolaczony.lstrip("/") if dolaczony.startswith("/") else plik.parent / dolaczony)
                    continue
                if not tresc or tresc.startswith("#") or tresc.startswith(POLECENIA_BEZ_UZYTKOWNIKOW_SUDOERS):
                    continue
                if tresc.startswith("User_Alias"):
                    for definicja in tresc[len("User_Alias"):].split(":"):
                        nazwa, _, lista = definicja.partition("=")
                        aliasy.setdefault(nazwa.strip(), []).extend(t.strip() for t in lista.split(","))
                    continue
                naglowek = tresc.split("=", 1)[0].strip()
                uzytkownicy = naglowek.rsplit(None, 1)[0] if len(naglowek.split()) > 1 else naglowek
                for token in (t.strip() for t in uzytkownicy.split(",")):
                    if token.startswith("%"):
                        dodaj_grupe(token)
                    elif WZOR_ALIASU_SUDOERS.fullmatch(token):
                        uzyte.add(token)
    rozwiniete: set[str] = set()
    while uzyte:
        alias = uzyte.pop()
        if alias in rozwiniete:
            continue
        rozwiniete.add(alias)
        for token in aliasy.get(alias, []):
            if token.startswith("%"):
                dodaj_grupe(token)
            elif WZOR_ALIASU_SUDOERS.fullmatch(token):
                uzyte.add(token)
    return grupy


def wczytaj_grupy(k: Kontekst) -> list[dict[str, Any]]:
    """Grupy z `/etc/group` z oceną wrażliwości liczoną na bieżąco, nie tylko z listy nazw.

    Wrażliwa jest grupa: z wpisem w sudoers (wtedy `uwaga` mówi, że to nadanie uprawnień administratora; zmiana członków nie jest blokowana),
    będąca grupą główną konta krytycznego, o GID poniżej 1000 albo z listy nazw o szerokich uprawnieniach."""
    wiersze = [w for w in _wiersze_pliku(k.korzen / "etc/group") if len(w) >= 4 and w[2].isdigit()]
    gid_na_nazwe = {int(w[2]): w[0] for w in wiersze}
    sudo = grupy_z_sudoers(k, gid_na_nazwe)
    glowne_krytycznych = {c.gid_liczba for c in wszystkie_konta(k) if skutek_krytycznego_konta(k.ustawienia, c.nazwa, c.uid_liczba)}
    grupy = []
    for w in wiersze:
        nazwa, gid = w[0], int(w[2])
        powod = None
        if nazwa in sudo:
            powod = f"Grupa {nazwa} daje uprawnienia administratora (wpis w sudoers): każdy jej członek może wykonywać polecenia jako root."
        czlonkowie = [c for c in w[3].split(",") if c]
        wrazliwa = powod is not None or nazwa in GRUPY_WRAZLIWE or gid < GID_PIERWSZEJ_GRUPY_UZYTKOWNIKA or gid in glowne_krytycznych
        grupy.append({"nazwa": nazwa, "gid": gid, "czlonkowie": czlonkowie, "wrazliwa": wrazliwa, "uwaga": powod})
    return grupy


def _shadow(k: Kontekst) -> dict[str, list[str]]:
    return {w[0]: w for w in _wiersze_pliku(k.korzen / "etc/shadow") if len(w) >= 2}


def _powloki(k: Kontekst) -> list[str]:
    try:
        tekst = (k.korzen / "etc/shells").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return sorted({w.strip() for w in tekst.splitlines() if w.strip().startswith("/")})


def skutek_krytycznego_konta(ustawienia: Ustawienia, nazwa: str, uid: int | None = None) -> str | None:
    """Zdanie o skutku zmiany dostępu do konta krytycznego dla serwera (okno potwierdzenia ostrzega, niczego nie blokuje); None dla zwykłego konta."""
    if uid == 0 and nazwa != "root":
        return "Konto z identyfikatorem 0 ma uprawnienia administratora systemu: zmiana jego dostępu może odciąć administratora od serwera."
    if nazwa in KONTA_WLASCICIELA:
        return "To konto właściciela serwera (root, danaco-official): zmiana jego dostępu może odciąć Cię od serwera i od programów, które z niego korzystają."
    if nazwa.startswith(PREFIKSY_KONT_USLUG):
        return "To konto usługi Danaco: usługi działające na tym koncie mogą przestać działać albo stracić dostęp do swoich plików."
    if any(s.ssh_konto == nazwa for s in ustawienia.sasiedzi):
        return "Przez to konto serwery łączą się ze sobą: zmiana jego dostępu przerwie łączność między serwerami."
    return None


def konto_uzytkownika(uid: int) -> bool:
    """Identyfikator z zakresu kont użytkowników (jak lista kont na stronie); nobody i wyższe należą do systemu."""
    return PIERWSZY_UID_UZYTKOWNIKA <= uid < UID_NOBODY


def konto_uslugi() -> str | None:
    """Nazwa konta, na którym działa ta usługa (właściciel procesu)."""
    try:
        return pwd.getpwuid(os.geteuid()).pw_name
    except KeyError:
        return None


def skutek_usuniecia_konta(ustawienia: Ustawienia, konto: KontoSerwera) -> str | None:
    """Zdanie o skutku usunięcia konta krytycznego: konta właściciela i usług Danaco, konta systemowego (UID poniżej 1000) albo konta,
    na którym działa usługa diagnostyki. Okno potwierdzenia ostrzega o tym, usunięcia nie blokuje."""
    if konto.nazwa in KONTA_NIEUSUWALNE:
        return f"Konto {konto.nazwa} jest kontem właściciela albo usługi Danaco: jego usunięcie może odciąć Cię od serwera i zatrzymać usługi, które na nim działają."
    if not konto_uzytkownika(konto.uid_liczba):
        return "To konto systemowe (identyfikator poniżej 1000 albo od 65534, np. nobody): programy systemu mogą go potrzebować do pracy."
    if konto.nazwa == konto_uslugi():
        return "Na tym koncie działa usługa diagnostyki, więc jego usunięcie wyłączy tę stronę."
    return skutek_krytycznego_konta(ustawienia, konto.nazwa, konto.uid_liczba)


def _zablokowane(pola: list[str] | None, dzis: int) -> bool:
    if not pola or len(pola) < 8 or not pola[7].lstrip("-").isdigit():
        return False
    return 0 <= int(pola[7]) <= dzis


def _stan_hasla(pola: list[str] | None) -> str:
    if not pola:
        return "nieznany"
    haslo = pola[1]
    if haslo.startswith(("!", "*")) or haslo == "":
        return "brak"
    return "ustawione"


def _ostatnie_logowanie(k: Kontekst, uid: int) -> tuple[str | None, str | None]:
    try:
        with (k.korzen / "var/log/lastlog").open("rb") as plik:
            plik.seek(uid * ROZMIAR_WPISU_LASTLOG)
            surowe = plik.read(ROZMIAR_WPISU_LASTLOG)
    except OSError:
        return None, None
    if len(surowe) < ROZMIAR_WPISU_LASTLOG:
        return None, None
    czas, linia, host = struct.unpack("<i32s256s", surowe)
    if czas <= 0:
        return None, None
    zrodlo = host.split(b"\0")[0].decode("utf-8", "replace") or linia.split(b"\0")[0].decode("utf-8", "replace")
    return iso(czas), zrodlo or None


def _liczba_kluczy(k: Kontekst, dom: str) -> int | None:
    if not dom.startswith("/"):
        return None
    plik = k.korzen / dom.lstrip("/") / ".ssh/authorized_keys"
    try:
        if plik.stat().st_size > MAKS_KLUCZY_DO_ZLICZENIA_B:
            return None
        tekst = plik.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return 0
    except OSError:
        return None
    return sum(1 for w in tekst.splitlines() if w.strip() and not w.lstrip().startswith("#"))


def odczytaj(k: Kontekst, _: dict[str, Any] | None = None) -> dict[str, Any]:
    grupy = wczytaj_grupy(k)
    shadow = _shadow(k)
    dzis = _dni_od_epoki(k)
    nazwy_grup = {g["gid"]: g["nazwa"] for g in grupy}
    konta = []
    for c in wczytaj_konta(k):
        dodatkowe = sorted(g["nazwa"] for g in grupy if c.nazwa in g["czlonkowie"])
        glowna = nazwy_grup.get(c.gid_liczba, c.gid)
        logowanie, zrodlo = _ostatnie_logowanie(k, c.uid_liczba)
        pola = shadow.get(c.nazwa)
        konta.append({
            "nazwa": c.nazwa, "uid": c.uid_liczba, "grupa_glowna": glowna, "grupy": dodatkowe, "powloka": c.powloka, "dom": c.dom,
            "powloka_logowania": bool(c.powloka) and c.powloka not in POWLOKI_BEZ_LOGOWANIA, "zablokowane": _zablokowane(pola, dzis),
            "haslo": _stan_hasla(pola), "ostatnie_logowanie": logowanie, "ostatnie_logowanie_zrodlo": zrodlo,
            "klucze": _liczba_kluczy(k, c.dom), "klucze_w_obszarze_dostep": c.nazwa in dostep.KONTA,
            "krytyczne": skutek_krytycznego_konta(k.ustawienia, c.nazwa, c.uid_liczba), "krytyczne_usuniecie": skutek_usuniecia_konta(k.ustawienia, c),
        })
    uzywane = {nazwa for c in konta for nazwa in c["grupy"]}
    # Wszystkie grupy systemowe są wrażliwe, ale lista na stronie ma pokazać tylko te, które ktoś zna i używa.
    widoczne = [g for g in grupy if g["gid"] >= PIERWSZY_UID_UZYTKOWNIKA or g["uwaga"] or g["nazwa"] in GRUPY_WRAZLIWE or g["nazwa"] in uzywane]
    return {"konta": konta, "grupy": widoczne, "powloki": _powloki(k), "pobrano": iso(k.teraz_unix())}


def _bladk(opis: str) -> BladAkcji:
    return BladAkcji("zle-zadanie", opis)


def _nazwa_konta(wartosc: Any) -> str:
    if not isinstance(wartosc, str) or not WZOR_NAZWY.fullmatch(wartosc):
        raise _bladk("Nazwa konta jest niepoprawna: małe litery, cyfry, myślnik i podkreślenie, najwyżej 31 znaków.")
    return wartosc


def waliduj_cel(akcja: str, cel: Any) -> dict[str, Any]:
    if akcja == UTWORZ:
        if not isinstance(cel, dict) or set(cel) != {"konto", "powloka"}:
            raise _bladk("Konto trzeba wskazać nazwą (konto) i powłoką (powloka).")
        if not isinstance(cel["powloka"], str) or not re.fullmatch(r"/[A-Za-z0-9_./-]{1,60}", cel["powloka"]):
            raise _bladk("Powłoka konta jest niepoprawna.")
        return {"konto": _nazwa_konta(cel["konto"]), "powloka": cel["powloka"]}
    if akcja in (ZABLOKUJ, ODBLOKUJ):
        if not isinstance(cel, dict) or set(cel) != {"konto"}:
            raise _bladk("Konto trzeba wskazać nazwą (konto).")
        return {"konto": _nazwa_konta(cel["konto"])}
    if not isinstance(cel, dict) or set(cel) != {"konto", "grupa"}:
        raise _bladk("Trzeba wskazać konto (konto) i grupę (grupa).")
    if not isinstance(cel["grupa"], str) or not re.fullmatch(r"[a-z_][a-z0-9_.-]{0,31}", cel["grupa"]):
        raise _bladk("Nazwa grupy jest niepoprawna.")
    return {"konto": _nazwa_konta(cel["konto"]), "grupa": cel["grupa"]}


def _znajdz_konto(k: Kontekst, nazwa: str) -> KontoSerwera:
    for c in wczytaj_konta(k):
        if c.nazwa == nazwa:
            return c
    raise BladAkcji("cel-zmienil-sie", f"Konta {nazwa} nie ma już na tym serwerze. Odśwież stronę.")


def _zmienne_konto(k: Kontekst, nazwa: str) -> KontoSerwera:
    """Konto do zmiany. Konto krytyczne (właściciela, usługi, systemowe) nie jest odrzucane: jego skutek opisuje okno potwierdzenia."""
    return _znajdz_konto(k, nazwa)


def katalog_domow(k: Kontekst) -> str:
    """Katalog, w którym `useradd --create-home` zakłada katalogi domowe (HOME z /etc/default/useradd, domyślnie /home)."""
    for wiersz in (k.korzen / PLIK_DOMYSLNYCH_USERADD).read_text(encoding="utf-8", errors="replace").splitlines() if (k.korzen / PLIK_DOMYSLNYCH_USERADD).is_file() else []:
        dopasowanie = re.match(r"^\s*HOME\s*=\s*\"?([^\"\s]+)\"?\s*$", wiersz)
        if dopasowanie and dopasowanie.group(1).startswith("/"):
            return dopasowanie.group(1).rstrip("/") or KATALOG_DOMOW_DOMYSLNY
    return KATALOG_DOMOW_DOMYSLNY


def _sprawdz_utworzenie(k: Kontekst, cel: dict[str, Any]) -> None:
    nazwa = cel["konto"]
    if nazwa.startswith(PREFIKSY_KONT_USLUG):
        raise BladAkcji("cel-niedozwolony", "Nazwy zaczynające się od „danaco-” i „nexus-” są zarezerwowane dla kont usług.")
    if any(w and w[0] == nazwa for plik in ("etc/passwd", "etc/group") for w in _wiersze_pliku(k.korzen / plik)):
        raise BladAkcji("cel-niedozwolony", f"Nazwa {nazwa} jest już zajęta przez konto albo grupę na tym serwerze.")
    if cel["powloka"] not in _powloki(k):
        raise BladAkcji("cel-niedozwolony", "Ta powłoka nie jest na liście dozwolonych powłok serwera.")
    dom = katalog_domow(k)
    if os.path.lexists(k.korzen / dom.lstrip("/") / nazwa):
        raise BladAkcji("cel-niedozwolony", f"W katalogu domów {dom} już jest wpis o nazwie {nazwa}. Nowe konto przejęłoby jego zawartość, więc wybierz inną nazwę.")


def _grupa(k: Kontekst, nazwa: str) -> dict[str, Any]:
    for g in wczytaj_grupy(k):
        if g["nazwa"] == nazwa:
            return g
    raise BladAkcji("cel-niedozwolony", f"Grupy {nazwa} nie ma na tym serwerze.")


def _sprawdz_grupe(k: Kontekst, akcja: str, cel: dict[str, Any]) -> tuple[KontoSerwera, dict[str, Any]]:
    konto = _zmienne_konto(k, cel["konto"])
    grupa = _grupa(k, cel["grupa"])
    nalezy = cel["konto"] in grupa["czlonkowie"]
    if akcja == DODAJ_DO_GRUPY:
        if grupa["gid"] == konto.gid_liczba:
            raise BladAkcji("cel-niedozwolony", f"Grupa {grupa['nazwa']} jest grupą główną konta {konto.nazwa}.")
        if nalezy:
            raise BladAkcji("cel-niedozwolony", f"Konto {konto.nazwa} już należy do grupy {grupa['nazwa']}.")
    elif not nalezy:
        raise BladAkcji("cel-niedozwolony", f"Konto {konto.nazwa} nie należy do grupy {grupa['nazwa']} jako członek dodatkowy.")
    return konto, grupa


def _sprawdz_blokade(k: Kontekst, akcja: str, nazwa: str) -> KontoSerwera:
    konto = _zmienne_konto(k, nazwa)
    zablokowane = _zablokowane(_shadow(k).get(nazwa), _dni_od_epoki(k))
    if akcja == ZABLOKUJ and zablokowane:
        raise BladAkcji("cel-niedozwolony", f"Konto {nazwa} jest już zablokowane.")
    if akcja == ODBLOKUJ and not zablokowane:
        raise BladAkcji("cel-niedozwolony", f"Konto {nazwa} nie jest zablokowane.")
    return konto


def przygotuj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> OpisAkcji:
    serwer = ustawienia.serwer
    nazwa = cel["konto"]
    if akcja == UTWORZ:
        _sprawdz_utworzenie(k, cel)
        return OpisAkcji(
            f"Założyć konto {nazwa} na serwerze {serwer}?",
            ["Powstanie konto z własną grupą i katalogiem domowym, bez hasła i bez kluczy SSH. Nikt nie zaloguje się na nie, dopóki nie dodasz klucza.",
             "Konto nie dostaje żadnych uprawnień administracyjnych."],
            "niskie", "nowe konto bez hasła i kluczy niczego nie otwiera.", "czesciowo",
            "Konto można zablokować na tej stronie; usunięcie konta i jego plików robi się ręcznie na serwerze.",
            [("Konto", nazwa), ("Powłoka", cel["powloka"])],
        )
    if akcja in (ZABLOKUJ, ODBLOKUJ):
        konto = _sprawdz_blokade(k, akcja, nazwa)
        krytyczne_konto = skutek_krytycznego_konta(k.ustawienia, nazwa, konto.uid_liczba)
        if akcja == ZABLOKUJ:
            return OpisAkcji(
                f"Zablokować konto {nazwa} na serwerze {serwer}?",
                [*([krytyczne.ostrzezenie(krytyczne_konto)] if krytyczne_konto else []),
                 "Konto dostaje datę wygaśnięcia w przeszłości, więc nie zaloguje się ani hasłem, ani kluczem SSH.",
                 "Sesje, które już trwają, nie są kończone, a procesy konta dalej działają."],
                "wysokie" if krytyczne_konto else "srednie", krytyczne_konto or "każdy, kto korzysta z tego konta, straci dostęp do serwera.", "tak",
                "Przycisk „Odblokuj” przywraca logowanie bez zmiany haseł i kluczy.", [("Konto", nazwa)], krytyczne_konto,
            )
        return OpisAkcji(
            f"Odblokować konto {nazwa} na serwerze {serwer}?",
            ["Konto znowu będzie mogło się zalogować tymi samymi hasłami i kluczami co przed blokadą."],
            "niskie", "przywraca wcześniejszy dostęp do konta.", "tak", "Konto można zablokować ponownie tym samym przyciskiem.", [("Konto", nazwa)],
        )
    konto, grupa = _sprawdz_grupe(k, akcja, cel)
    wrazliwa = grupa["wrazliwa"]
    szczegoly = [("Konto", konto.nazwa), ("Grupa", grupa["nazwa"])]
    krytyczny_skutek = grupa["uwaga"] or skutek_krytycznego_konta(k.ustawienia, konto.nazwa, konto.uid_liczba)
    wstep = [krytyczne.ostrzezenie(krytyczny_skutek)] if krytyczny_skutek else []
    if akcja == DODAJ_DO_GRUPY:
        ostrzezenia = [*wstep, f"Konto zyska uprawnienia grupy {grupa['nazwa']}. Zalogowane sesje zobaczą je dopiero po ponownym zalogowaniu."]
        if wrazliwa:
            ostrzezenia.append("To grupa o szerokich uprawnieniach (administrowanie systemem, urządzeniami albo kontenerami). Daje faktyczny dostęp administracyjny.")
        return OpisAkcji(
            f"Dodać konto {konto.nazwa} do grupy {grupa['nazwa']}?", ostrzezenia, "wysokie" if wrazliwa or krytyczny_skutek else "niskie",
            "grupa ma szerokie uprawnienia." if wrazliwa else "grupa daje tylko dostęp do plików i programów jej przypisanych.",
            "tak", "Przycisk „Usuń z grupy” cofa dodanie.", szczegoly,
            krytyczny_skutek,
        )
    return OpisAkcji(
        f"Usunąć konto {konto.nazwa} z grupy {grupa['nazwa']}?",
        [*wstep, f"Konto straci uprawnienia grupy {grupa['nazwa']}. Trwające sesje zachowują je do wylogowania."],
        "wysokie" if krytyczny_skutek else "srednie", "programy konta mogą przestać mieć dostęp do plików i urządzeń tej grupy.", "tak",
        "Przycisk „Dodaj do grupy” przywraca członkostwo.", szczegoly, krytyczny_skutek,
    )


def _polecenie_grupy(akcja: str, cel: dict[str, Any]) -> list[str]:
    return ["gpasswd", "--add" if akcja == DODAJ_DO_GRUPY else "--delete", cel["konto"], cel["grupa"]]


def _uruchom_zmiane(k: Kontekst, argv: list[str], opis: str) -> None:
    kod, tekst = poza_sandbox.uruchom(k, argv, LIMIT_POLECENIA_S)
    if kod != 0:
        raise BladAkcji("blad-wykonania", f"{opis} System odpowiedział: {poza_sandbox.ostatni_wiersz(tekst)}")


def wykonaj(k: Kontekst, ustawienia: Ustawienia, akcja: str, cel: dict[str, Any]) -> dict[str, Any]:
    nazwa = cel["konto"]
    with _BLOKADA_ZMIAN:
        if akcja == UTWORZ:
            _sprawdz_utworzenie(k, cel)
            dom = f"{katalog_domow(k)}/{nazwa}"
            _uruchom_zmiane(k, ["useradd", "--create-home", "--home-dir", dom, "--user-group", "--shell", cel["powloka"], nazwa], f"Nie udało się założyć konta {nazwa}.")
            _znajdz_konto(k, nazwa)
            return {"komunikat": f"Konto {nazwa} zostało założone. Nie ma hasła ani kluczy SSH, więc nikt jeszcze nie może się na nie zalogować.", "szczegoly": {"konto": nazwa}}
        if akcja in (ZABLOKUJ, ODBLOKUJ):
            _sprawdz_blokade(k, akcja, nazwa)
            data = "0" if akcja == ZABLOKUJ else "-1"
            _uruchom_zmiane(k, ["chage", "--expiredate", data, nazwa], f"Nie udało się zmienić blokady konta {nazwa}.")
            if _zablokowane(_shadow(k).get(nazwa), _dni_od_epoki(k)) != (akcja == ZABLOKUJ):
                raise BladAkcji("blad-wykonania", f"System przyjął polecenie, ale stan blokady konta {nazwa} się nie zmienił.")
            slowo = "zablokowane. Nie zaloguje się już hasłem ani kluczem SSH" if akcja == ZABLOKUJ else "odblokowane"
            return {"komunikat": f"Konto {nazwa} zostało {slowo}.", "szczegoly": {"konto": nazwa}}
        _sprawdz_grupe(k, akcja, cel)
        _uruchom_zmiane(k, _polecenie_grupy(akcja, cel), f"Nie udało się zmienić grup konta {nazwa}.")
        grupa = _grupa(k, cel["grupa"])
        if (nazwa in grupa["czlonkowie"]) != (akcja == DODAJ_DO_GRUPY):
            raise BladAkcji("blad-wykonania", f"System przyjął polecenie, ale członkostwo konta {nazwa} w grupie {grupa['nazwa']} się nie zmieniło.")
        czynnosc = "dodane do grupy" if akcja == DODAJ_DO_GRUPY else "usunięte z grupy"
        return {"komunikat": f"Konto {nazwa} zostało {czynnosc} {grupa['nazwa']}.", "szczegoly": {"konto": nazwa, "grupa": grupa["nazwa"]}}

