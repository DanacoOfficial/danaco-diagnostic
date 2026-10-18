"""Zadanie instalacji aktualizacji systemu: zlecenie osobnej jednostki systemd poza piaskownicą usługi diagnostyki (`uruchom_zadanie`)
i jej przebieg uruchamiany podpoleceniem `danaco-diagnostic aktualizuj <rodzaj>` (`wykonaj_zadanie`).

Instalacja idzie osobnym zadaniem systemd (`systemd-run`, jednostka `JEDNOSTKA_ZADANIA`), bo pod `ProtectSystem` i `PrivateTmp` usługi apt nie
zapisałby systemu, a ponowne uruchomienie usługi diagnostyki w trakcie instalacji nie może jej przerwać. Zadanie zapisuje stan („trwa”,
„gotowe”, „blad”) w pliku `zbieracze.aktualizacje.PLIK_ZADANIA` i dziennik w `PLIK_DZIENNIKA_ZADANIA` w katalogu stanu usługi; zbieracz
aktualizacji czyta je do sekcji stanu, a akcje `sprawdz-aktualizacje`, `aktualizuj-bezpieczenstwa` i `aktualizuj-wszystkie` (`akcje.py`)
wołają `sprawdz_czy_mozna_zaczac` i `uruchom_zadanie`. Odmowa przy trwającej instalacji albo cudzej blokadzie apt chroni przed
dwiema instalacjami naraz.
"""

import json
import re
import subprocess
import time
from pathlib import Path

from ...dziennik import dziennik
from ...kontekst import SRODOWISKO_POLECEN, BladZrodla, Kontekst, iso
from ...pliki import zapisz_atomowo
from ...ustawienia import Ustawienia
from ...zbieracze import aktualizacje as zbieracz

PROGRAM = "/usr/local/sbin/danaco-diagnostic"
RODZAJE_ZADAN = ("sprawdz", "bezpieczenstwa", "wszystkie")
KOMUNIKAT_ZAJETEGO_APT = "Trwa inna instalacja, spróbuj za kilka minut."
LIMIT_ZLECENIA_S = 15.0
WZOR_ZAJETEJ_BLOKADY = re.compile(r"Could not get lock|Unable to acquire|[Ll]ock could not be acquired|Could not acquire", re.IGNORECASE)
# Komunikat package-guard (hook apt i dpkg, program `/usr/local/sbin/danaco-straz-pakietow` na danaco-nexus): nazwy odrzuconych pakietów są w następnym wierszu.
WZOR_ODMOWY_PACKAGE_GUARD = re.compile(r"DANACO: ODMOWA instalacji nowych pakietów[^\n]*\n\s*(?P<pakiety>[^\n]*)")
SRODOWISKO_ZADANIA = {
    **SRODOWISKO_POLECEN,
    "DEBIAN_FRONTEND": "noninteractive",
    "APT_LISTCHANGES_FRONTEND": "none",
    # Tylko wypisanie usług do ponownego uruchomienia; samoczynny restart usług w ciągu dnia przerwałby pracę klientów.
    "NEEDRESTART_MODE": "l",
}
POLECENIA_ZADAN: dict[str, list[str]] = {
    "sprawdz": ["apt-get", "-q", "update"],
    "bezpieczenstwa": ["unattended-upgrade", "-v"],
    # --with-new-pkgs: metapakiet jądra (linux-generic) wymaga nowego pakietu linux-image-*, więc bez tej opcji apt zatrzymałby jądro.
    # Opcja nie usuwa żadnych pakietów, w przeciwieństwie do full-upgrade.
    "wszystkie": [
        "apt-get", "-y", "-q", "--with-new-pkgs", "-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold", "upgrade",
    ],
}
OPISY_ZADAN = {
    "sprawdz": "sprawdzanie listy aktualizacji",
    "bezpieczenstwa": "instalacja poprawek bezpieczeństwa",
    "wszystkie": "instalacja wszystkich aktualizacji",
}


def sprawdz_czy_mozna_zaczac(k: Kontekst) -> None:
    """Odmowa (BladZrodla z komunikatem dla właściciela), gdy trwa nasza instalacja albo inny program trzyma blokadę apt."""
    if zbieracz.zadanie_trwa(k):
        raise BladZrodla("Trwa już instalacja aktualizacji. Poczekaj, aż się skończy.")
    if zbieracz.apt_zajety(k)["zajety"]:
        raise BladZrodla(KOMUNIKAT_ZAJETEGO_APT)


def uruchom_zadanie(k: Kontekst, rodzaj: str) -> None:
    """Zapisuje stan „trwa” i zleca zadanie systemd poza usługą diagnostyki."""
    katalog = k.ustawienia.katalog_stanu
    start = iso(k.teraz_unix())
    zapisz_atomowo(katalog / zbieracz.PLIK_DZIENNIKA_ZADANIA, "", 0o644)
    zapisz_atomowo(katalog / zbieracz.PLIK_ZADANIA, json.dumps({"rodzaj": rodzaj, "stan": "trwa", "start": start, "koniec": None, "kod": None, "przyczyna": None}), 0o644)
    kod, tekst = k.uruchom([
        "systemd-run", f"--unit={zbieracz.JEDNOSTKA_ZADANIA}", "--collect", "--quiet", f"--description=danaco-diagnostic: {OPISY_ZADAN[rodzaj]}",
        PROGRAM, "aktualizuj", rodzaj,
    ], LIMIT_ZLECENIA_S)
    if kod != 0:
        zapisz_atomowo(katalog / zbieracz.PLIK_ZADANIA, json.dumps({
            "rodzaj": rodzaj, "stan": "blad", "start": start, "koniec": iso(k.teraz_unix()), "kod": kod,
            "przyczyna": "Nie udało się uruchomić zadania instalacji.",
        }), 0o644)
        szczegol = tekst.strip().splitlines()[-1] if tekst.strip() else "brak komunikatu"
        raise BladZrodla(f"Nie udało się uruchomić zadania instalacji ({szczegol}).")


def _przyczyna_bledu(dziennik_zadania: Path, kod: int) -> str:
    """Komunikat dla właściciela z ogona dziennika zadania: odmowa package-guard, zajęta blokada apt albo ogólny błąd z kodem."""
    ogon = zbieracz.ogon_pliku(dziennik_zadania, zbieracz.BAJTOW_DZIENNIKA_ZADANIA)
    odmowa = WZOR_ODMOWY_PACKAGE_GUARD.search(ogon)
    if odmowa:
        return (f"Package-guard serwera nie pozwolił zainstalować nowych pakietów: {odmowa['pakiety'].strip() or 'bez nazwy'}. "
                "Nowy pakiet systemowy musi najpierw zatwierdzić właściciel serwera.")
    if WZOR_ZAJETEJ_BLOKADY.search(ogon):
        return KOMUNIKAT_ZAJETEGO_APT
    return f"Instalacja zakończyła się błędem (kod {kod})."


def wykonaj_zadanie(ustawienia: Ustawienia, rodzaj: str, polecenie: list[str] | None = None) -> int:
    """Uruchamia instalację (w jednostce systemd, jako root), zapisuje jej dziennik i wynik; kod wyjścia 0 przy sukcesie."""
    katalog = ustawienia.katalog_stanu
    poprzednie = zbieracz.wczytaj_zadanie(katalog / zbieracz.PLIK_ZADANIA) or {}
    start = poprzednie["start"] if poprzednie.get("stan") == "trwa" and isinstance(poprzednie.get("start"), str) else iso(time.time())
    dziennik_zadania = katalog / zbieracz.PLIK_DZIENNIKA_ZADANIA
    argv = polecenie or POLECENIA_ZADAN[rodzaj]
    przyczyna = None
    try:
        with dziennik_zadania.open("wb") as wyjscie:
            kod = subprocess.run(argv, stdout=wyjscie, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=SRODOWISKO_ZADANIA, check=False).returncode
    except OSError as blad:
        kod, przyczyna = 127, f"Nie udało się uruchomić polecenia {argv[0]} ({blad.strerror})."
    if kod != 0 and przyczyna is None:
        przyczyna = _przyczyna_bledu(dziennik_zadania, kod)
    zapisz_atomowo(katalog / zbieracz.PLIK_ZADANIA, json.dumps({
        "rodzaj": rodzaj, "stan": "gotowe" if kod == 0 else "blad", "start": start, "koniec": iso(time.time()), "kod": kod, "przyczyna": przyczyna,
    }), 0o644)
    dziennik.ustaw_katalog_akcji(ustawienia.katalog_logow)
    dziennik.akcja(
        "info" if kod == 0 else "ostrzezenie", akcja=zbieracz.AKCJE_ZADAN[rodzaj],
        serwer=ustawienia.serwer, cel={}, zrodlo="zadanie-systemd", zdarzenie="zakonczenie-aktualizacji", wynik="ok" if kod == 0 else "blad",
        komunikat=f"Zakończono: {OPISY_ZADAN[rodzaj]}." if kod == 0 else przyczyna,
    )
    return 0 if kod == 0 else 1
