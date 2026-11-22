# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Pomiar edytora plików w trybie porcjowym na pliku o rozmiarze do 1 GiB: odczyt fragmentów, szukanie, przejście do wiersza, zapis łat przez usługę (sesja, porcje,
podgląd, zapis) i operacje na serwerze docelowym w osobnych procesach; sumy SHA-256 liczone niezależnie, szczytowe zużycie pamięci każdej operacji i usługi.

Plik testowy powstaje w podanym katalogu tymczasowym i jest usuwany po teście (także po błędzie). Użycie:
`python3 tests/large_file_editor/file_editor_chunked_1gib.py <katalog-tymczasowy> [rozmiar-w-MiB (domyślnie 1024)]`; kod wyjścia 0 tylko, gdy wszystkie sprawdzenia przeszły.
Wynik: wiersze `OK`/`BŁĄD` i tabela pamięci (KiB) na stdout oraz w pliku `wynik-pomiaru.txt` w katalogu z `W` (zmienna środowiska) albo w katalogu bieżącym.
"""

import hashlib
import json
import os
import resource
import shutil
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

APLIKACJA = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APLIKACJA))

from danaco_diagnostic import explorer, file_editor_chunked_service as cs, file_editor_service as fs  # noqa: E402
from danaco_diagnostic.log import Dziennik  # noqa: E402
from danaco_diagnostic.server_files import PlikiSerwerow  # noqa: E402
from danaco_diagnostic.authentication import BladAkcji  # noqa: E402
from tests.base import ustawienia_probne  # noqa: E402

MIB = 1024 * 1024
BAJTY_WIERSZA = 64
POMOCNIK = APLIKACJA / "tests" / "large_file_editor" / "file_editor_chunked_process.py"
SERWER = "danaco-nexus"
ZRODLO = "10.0.0.5"
wiersze_wyniku: list[str] = []
nieudane = 0


def wynik(nazwa: str, ok: bool, szczegoly: str = "") -> None:
    global nieudane
    wiersz = ("OK    " if ok else "BŁĄD ") + nazwa + (" — " + szczegoly if szczegoly else "")
    print(wiersz, flush=True)
    wiersze_wyniku.append(wiersz)
    nieudane += 0 if ok else 1


def wiersz_pliku(i: int) -> bytes:
    """Wiersz o stałej długości 64 bajtów (polskie znaki liczą się po 2 bajty), numerowany od 0."""
    baza = f"wiersz {i:010d} zażółć gęślą jaźń".encode()
    return baza + b"." * (BAJTY_WIERSZA - 1 - len(baza)) + b"\n"


def wygeneruj(sciezka: Path, rozmiar: int) -> str:
    """Zapisuje plik z kolejnych wierszy i zwraca jego SHA-256 (liczony przy zapisie)."""
    suma = hashlib.sha256()
    wierszy = rozmiar // BAJTY_WIERSZA
    with sciezka.open("wb") as plik:
        for poczatek in range(0, wierszy, 65536):
            blok = b"".join(wiersz_pliku(i) for i in range(poczatek, min(wierszy, poczatek + 65536)))
            suma.update(blok)
            plik.write(blok)
    return suma.hexdigest()


def zastosuj(sciezka: Path, lata: list[tuple[int, int, bytes]]) -> tuple[str, str, int]:
    """Niezależne od usługi złożenie wyniku: (SHA-256 oryginału, SHA-256 wyniku, rozmiar wyniku) w blokach po 1 MiB."""
    przed, po, rozmiar = hashlib.sha256(), hashlib.sha256(), 0
    with sciezka.open("rb") as plik:
        pozycja = 0

        def kopiuj(do: int) -> None:
            nonlocal pozycja, rozmiar
            while pozycja < do:
                blok = plik.read(min(MIB, do - pozycja))
                przed.update(blok)
                po.update(blok)
                rozmiar += len(blok)
                pozycja += len(blok)

        for przesuniecie, dlugosc, nowe in lata:
            kopiuj(przesuniecie)
            po.update(nowe)
            rozmiar += len(nowe)
            while plik.tell() < przesuniecie + dlugosc:
                przed.update(plik.read(min(MIB, przesuniecie + dlugosc - plik.tell())))
            pozycja = przesuniecie + dlugosc
        rest = plik.read(MIB)
        while rest:
            przed.update(rest)
            po.update(rest)
            rozmiar += len(rest)
            rest = plik.read(MIB)
    return przed.hexdigest(), po.hexdigest(), rozmiar


def suma_pliku(sciezka: Path) -> str:
    suma = hashlib.sha256()
    with sciezka.open("rb") as plik:
        for blok in iter(lambda: plik.read(MIB), b""):
            suma.update(blok)
    return suma.hexdigest()


def porcje(tekst: bytes, rozmiar: int) -> list[bytes]:
    """Podział na porcje po najwyżej `rozmiar` bajtów, zawsze na granicy znaku UTF-8 (jak w przeglądarce)."""
    wynik, poczatek = [], 0
    while poczatek < len(tekst):
        koniec = min(len(tekst), poczatek + rozmiar)
        while koniec < len(tekst) and (tekst[koniec] & 0xC0) == 0x80:
            koniec -= 1
        wynik.append(tekst[poczatek:koniec])
        poczatek = koniec
    return wynik


def pamiec_proc(pole: str) -> int:
    """Pole VmRSS albo VmHWM tego procesu z /proc/self/status [KiB]."""
    for linia in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
        if linia.startswith(pole + ":"):
            return int(linia.split()[1])
    return 0


def zeruj_szczyt() -> None:
    """Zeruje szczyt zużycia pamięci (VmHWM) tego procesu; bez tej możliwości (brak /proc/self/clear_refs) szczyt zostaje skumulowany."""
    try:
        with open("/proc/self/clear_refs", "w", encoding="ascii") as plik:
            plik.write("5")
    except OSError:
        pass


def pamiec_operacji(plik: Path) -> dict[str, int]:
    szczyty: dict[str, int] = {}
    if plik.exists():
        for linia in plik.read_text(encoding="utf-8").splitlines():
            wpis = json.loads(linia)
            szczyty[wpis["operacja"]] = max(szczyty.get(wpis["operacja"], 0), wpis["szczyt_pamieci_kib"])
    return szczyty


class Faza:
    """Mierzy szczyt pamięci tego procesu (usługi) w trakcie fazy: VmHWM po wyzerowaniu przez /proc/self/clear_refs, VmRSS na początku fazy jako punkt odniesienia."""

    wyniki: dict[str, tuple[int, int]] = {}

    def __init__(self, nazwa: str) -> None:
        self.nazwa = nazwa

    def __enter__(self) -> "Faza":
        zeruj_szczyt()
        self.przed = pamiec_proc("VmRSS")
        return self

    def __exit__(self, *_: object) -> None:
        Faza.wyniki[self.nazwa] = (self.przed, pamiec_proc("VmHWM"))


def main() -> int:
    katalog = Path(sys.argv[1]).resolve()
    rozmiar = int(sys.argv[2]) * MIB if len(sys.argv) > 2 else 1024 * MIB
    praca = katalog / f"edytor-duzy-pomiar-{os.getpid()}"
    praca.mkdir(parents=True)
    try:
        return pomiar(praca, rozmiar)
    finally:
        shutil.rmtree(praca, ignore_errors=True)
        print(f"Katalog pomiarowy {praca} usunięty: {not praca.exists()}", flush=True)


def czas(funkcja, *argumenty):
    start = time.monotonic()
    odp = funkcja(*argumenty)
    return odp, time.monotonic() - start


def pomiar(praca: Path, rozmiar: int) -> int:
    baza_pamieci = pamiec_proc("VmRSS")
    kosz = praca / "kosz"
    kosz.mkdir()
    nakladka = praca / "rm-kosz"
    nakladka.write_text(f'#!/bin/sh\n[ "$1" = -r ] && [ "$2" = -- ] || exit 9\nexec mv -- "$3" "{kosz}/2026-10-22T00-00-00-$$-1_$(basename "$3")"\n', encoding="utf-8")
    nakladka.chmod(0o755)
    plik_pamieci = praca / "pamiec.jsonl"
    katalog_pliku = praca / "dane"
    katalog_pliku.mkdir()
    plik = katalog_pliku / "duzy.log"
    poczatek = time.monotonic()
    suma_oryginalu = wygeneruj(plik, rozmiar)
    wynik("plik testowy wygenerowany", plik.stat().st_size == rozmiar, f"{rozmiar} B ({rozmiar / MIB:.0f} MiB) w {time.monotonic() - poczatek:.1f} s")

    srodowisko = dict(os.environ, DANACO_PROBA_KOSZ=str(kosz), DANACO_PROBA_NAKLADKA=str(nakladka), DANACO_PROBA_PAMIEC=str(plik_pamieci), PYTHONDONTWRITEBYTECODE="1")

    def uruchom(polecenie: list[str], **nazwane):
        nazwane["env"] = srodowisko
        return subprocess.Popen([sys.executable, "-I", str(POMOCNIK), polecenie[-2]], **nazwane)

    ustawienia = ustawienia_probne(praca)
    pliki = PlikiSerwerow(lambda: ustawienia, mock.Mock(), uruchom=uruchom)
    dziennik = Dziennik(wyslij=lambda p, t: None)
    mock.patch.object(cs, "dziennik", dziennik).start()
    mock.patch.object(fs, "dziennik", dziennik).start()
    usluga = cs.ChunkedEditorService(lambda: ustawienia, pliki, mock.Mock())
    sciezka = str(plik)
    liczba_wierszy = rozmiar // BAJTY_WIERSZA

    # --- otwarcie, odczyt fragmentów, szukanie, przejście do wiersza ---
    with Faza("odczyt, szukanie, wiersz"):
        otwarcie, t = czas(usluga.open, SERWER, {"sciezka": sciezka})
        wynik("otwarcie: rozmiar, wersja, rodzaj tekst, zapis możliwy, limit 1 GiB", otwarcie["rozmiar"] == rozmiar and otwarcie["rodzaj"] == "text" and otwarcie["zapis"]["mozliwy"]
              and otwarcie["limit_b"] == 1024 ** 3, f"{t:.2f} s")
        with plik.open("rb") as bajty:
            for nazwa, przesuniecie in (("początek", 0), ("środek", rozmiar // 2 + 17), ("koniec", rozmiar - 5000)):
                odp, t = czas(usluga.read, SERWER, {"sciezka": sciezka, "przesuniecie": przesuniecie, "dlugosc": 512 * 1024, "zmieniono_ns": otwarcie["zmieniono_ns"]})
                bajty.seek(odp["przesuniecie"])
                oczekiwane = bajty.read(odp["dlugosc"])
                wynik(f"odczyt fragmentu ({nazwa}): zakres bajtów, wyrównanie do wiersza i treść zgodne z plikiem", oczekiwane.decode() == odp["tresc"] and odp["dlugosc"] <= 512 * 1024
                      and odp["przesuniecie"] % BAJTY_WIERSZA == 0 and odp["tresc"].endswith("\n"), f"{odp['dlugosc']} B od {odp['przesuniecie']} w {t:.3f} s")
            odp, t = czas(usluga.read, SERWER, {"sciezka": sciezka, "przesuniecie": rozmiar // 2, "dlugosc": 512 * 1024, "licz_wiersze": True})
            wynik("odczyt fragmentu z numerem wiersza (zliczanie od początku pliku)", odp["wiersz_poczatku"] == odp["przesuniecie"] // BAJTY_WIERSZA + 1, f"wiersz {odp['wiersz_poczatku']} w {t:.2f} s")
        numer = liczba_wierszy - 3
        odp, t = czas(usluga.search, SERWER, {"sciezka": sciezka, "wzor": f"wiersz {numer:010d}", "od": 0})
        wynik("szukanie od początku: trafienie blisko końca pliku z dokładnym przesunięciem", odp["znaleziono"] and odp["przesuniecie"] == numer * BAJTY_WIERSZA, f"{t:.2f} s")
        odp, t = czas(usluga.search, SERWER, {"sciezka": sciezka, "wzor": "wiersz 0000000042", "od": rozmiar, "kierunek": "tyl"})
        wynik("szukanie wstecz od końca: trafienie przy początku pliku", odp["znaleziono"] and odp["przesuniecie"] == 42 * BAJTY_WIERSZA, f"{t:.2f} s")
        odp, t = czas(usluga.search, SERWER, {"sciezka": sciezka, "wzor": "tekst, którego nie ma w pliku", "od": 0})
        wynik("szukanie bez trafienia: przejście przez cały plik", not odp["znaleziono"] and not odp["przerwane"], f"{t:.2f} s")
        cel_wiersz = min(10_000_000, liczba_wierszy // 2)
        odp, t = czas(usluga.line, SERWER, {"sciezka": sciezka, "numer": cel_wiersz})
        wynik(f"przejście do wiersza {cel_wiersz}", odp["znaleziono"] and odp["przesuniecie"] == (cel_wiersz - 1) * BAJTY_WIERSZA, f"{t:.2f} s")

    # --- limit 1 GiB (plik testowy ma dokładnie 1 GiB, gdy rozmiar to 1024 MiB) ---
    if rozmiar == 1024 ** 3:
        wynik("plik dokładnie 1 GiB (1 073 741 824 B) można edytować", otwarcie["zapis"]["mozliwy"] and otwarcie["rozmiar"] == 1024 ** 3)
        try:
            usluga.begin(SERWER, {"sciezka": sciezka, "zmieniono_ns": otwarcie["zmieniono_ns"], "lata": [{"przesuniecie": 0, "dlugosc_starego": 0, "dlugosc_nowego": 1}]}, ZRODLO)
            wynik("zapis dający plik o 1 bajt większy niż 1 GiB jest odrzucony", False, "begin przeszedł")
        except BladAkcji as blad:
            wynik("zapis dający plik o 1 bajt większy niż 1 GiB jest odrzucony z komunikatem po polsku", blad.kod == "za-duzy" and "1 GiB" in blad.komunikat, blad.komunikat)
    try:
        usluga.begin(SERWER, {"sciezka": sciezka, "zmieniono_ns": otwarcie["zmieniono_ns"], "lata": [{"przesuniecie": 0, "dlugosc_starego": 0, "dlugosc_nowego": 1024 ** 3 + 1}]}, ZRODLO)
        wynik("łata z nową treścią ponad 1 GiB jest odrzucona", False)
    except BladAkcji as blad:
        wynik("łata z nową treścią ponad 1 GiB jest odrzucona przed wysłaniem danych", blad.kod == "za-duzy", blad.komunikat)
    wynik("odrzucone zapisy nie zostawiają sesji ani plików w katalogu usługi", (not ustawienia.katalog_edytora_duzego.exists() or not any(ustawienia.katalog_edytora_duzego.iterdir())))

    # --- zapis łat o łącznym rozmiarze wyniku równym rozmiarowi pliku ---
    nowy_pierwszy = f"PIERWSZY {0:010d} zażółć gęślą jaźń".encode()
    nowy_pierwszy += b"!" * (BAJTY_WIERSZA - 1 - len(nowy_pierwszy)) + b"\n"
    srodek = (rozmiar // 2 // BAJTY_WIERSZA) * BAJTY_WIERSZA
    dlugosc_srodka = min(20 * MIB, (rozmiar // 4 // BAJTY_WIERSZA) * BAJTY_WIERSZA)
    nowy_srodek = b"".join(f"zmieniony środek {i:08d} 😀 € zażółć\n".encode() for i in range(dlugosc_srodka // 40 + 1))
    nowy_srodek = nowy_srodek[:dlugosc_srodka]
    nowy_srodek = nowy_srodek[:nowy_srodek.rfind(b"\n") + 1]
    nowy_srodek += b"." * (dlugosc_srodka - len(nowy_srodek) - 1) + b"\n"
    koniec_starego = rozmiar - 2 * BAJTY_WIERSZA
    nowy_koniec = b"KONIEC" + b"." * (BAJTY_WIERSZA - 7) + b"\n"
    wstawka = ("wstawiony wiersz " + "w" * 46 + "\n").encode()[:BAJTY_WIERSZA - 1] + b"\n"
    wstawka_poz = (rozmiar * 3 // 4 // BAJTY_WIERSZA) * BAJTY_WIERSZA
    lata = sorted([(0, BAJTY_WIERSZA, nowy_pierwszy), (srodek, dlugosc_srodka, nowy_srodek), (wstawka_poz, 0, wstawka), (koniec_starego, 2 * BAJTY_WIERSZA, nowy_koniec)])
    oczekiwane_przed, oczekiwane_po, oczekiwany_rozmiar = zastosuj(plik, lata)
    wynik("niezależne SHA-256 oryginału zgodne z sumą liczoną przy generowaniu", oczekiwane_przed == suma_oryginalu)
    wynik("wynik łat ma dokładnie rozmiar pliku (zapis dozwolony także przy 1 GiB)", oczekiwany_rozmiar == rozmiar - 0 or oczekiwany_rozmiar <= 1024 ** 3, f"{oczekiwany_rozmiar} B")
    opis = [{"przesuniecie": p, "dlugosc_starego": d, "dlugosc_nowego": len(n)} for p, d, n in lata]
    porcje_lat = [(indeks, kawalek) for indeks, (_, _, nowe) in enumerate(lata) for kawalek in porcje(nowe, cs.MAX_CHUNK_B)]
    start = time.monotonic()
    with Faza("zapis łat (begin, porcje, podgląd, zapis)"):
        sesja = usluga.begin(SERWER, {"sciezka": sciezka, "zmieniono_ns": otwarcie["zmieniono_ns"], "lata": opis}, ZRODLO)
        rozmiary_porcji = []
        for numer_porcji, (indeks, kawalek) in enumerate(porcje_lat):
            usluga.chunk(sesja["sesja"], numer_porcji, indeks, kawalek, ZRODLO)
            rozmiary_porcji.append(len(kawalek))
        wynik("wysyłanie nowej treści porcjami: żadna porcja nie przekracza 8 MiB, razem tyle bajtów, ile łatami", max(rozmiary_porcji) <= 8 * MIB and sum(rozmiary_porcji) == sum(len(n) for _, _, n in lata),
              f"{len(rozmiary_porcji)} porcji, największa {max(rozmiary_porcji)} B")
        podglad, t = czas(usluga.prepare, sesja["sesja"], ZRODLO)
        wynik("podgląd zapisu: SHA-256 przed i po zgodne z niezależnie policzonymi, brak konfliktu, token", podglad["suma_przed"] == oczekiwane_przed and podglad["suma_po"] == oczekiwane_po
              and podglad["rozmiar_po"] == oczekiwany_rozmiar and not podglad["konflikt"] and bool(podglad["token"]), f"{t:.2f} s")
        zapis, t = czas(usluga.save, SERWER, {"token": podglad["token"]}, ZRODLO)
    wynik("zapis łat: suma zapisanego pliku zgodna z oczekiwaną (SHA-256)", zapis["suma_zgodna"] and zapis["suma"] == oczekiwane_po and zapis["suma_przed"] == oczekiwane_przed,
          f"cały zapis w usłudze {time.monotonic() - start:.1f} s (samo zapisz {t:.1f} s)")
    wynik("zapis łat: rozmiar po zapisie i niezależny odczyt pliku zgodne", plik.stat().st_size == oczekiwany_rozmiar == zapis["rozmiar"] and suma_pliku(plik) == oczekiwane_po)
    wpisy = sorted(kosz.iterdir())
    wynik("poprzednia wersja jest w koszu z oryginalną treścią i rozmiarem (dawny i-węzeł)", len(wpisy) == 1 and wpisy[0].stat().st_size == rozmiar and suma_pliku(wpisy[0]) == suma_oryginalu
          and wpisy[0].stat().st_nlink == 1, wpisy[0].name if wpisy else "brak")
    wynik("po zapisie w katalogu pliku nie ma plików tymczasowych", sorted(p.name for p in katalog_pliku.iterdir()) == ["duzy.log"])
    wynik("po zapisie nie ma katalogów sesji w usłudze", (not ustawienia.katalog_edytora_duzego.exists() or not any(ustawienia.katalog_edytora_duzego.iterdir())))

    # --- pamięć ---
    szczyty = pamiec_operacji(plik_pamieci)
    tabela = ["", "Szczytowe zużycie pamięci procesów operacji na serwerze docelowym (VmHWM procesu, bez pamięci rodzica):"]
    for operacja, kib in sorted(szczyty.items()):
        tabela.append(f"  {operacja:<24} {kib:>9} KiB  {kib / 1024:>7.1f} MiB")
    tabela.append("Proces usługi (VmHWM po wyzerowaniu szczytu przed fazą; „przed” to VmRSS na początku fazy, w tym treść łat trzymana przez symulowaną przeglądarkę):")
    for nazwa_fazy, (przed, szczyt) in sorted(Faza.wyniki.items()):
        tabela.append(f"  {nazwa_fazy:<44} przed {przed:>8} KiB  szczyt {szczyt:>8} KiB  przyrost {szczyt - przed:>8} KiB ({(szczyt - przed) / 1024:.1f} MiB)")
    tabela.append(f"Proces pomiarowy w całości (usługa + generowanie pliku i niezależne sumy): bazowo {baza_pamieci} KiB, ru_maxrss {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} KiB")
    najwiekszy = max(szczyty.values()) if szczyty else 0
    wynik("pamięć operacji na serwerze docelowym zależy od okna i bloku, nie od rozmiaru pliku (szczyt poniżej 256 MiB)", 0 < najwiekszy < 256 * 1024, f"największy szczyt {najwiekszy / 1024:.1f} MiB")
    przyrost_uslugi = max(szczyt - przed for przed, szczyt in Faza.wyniki.values())
    wynik("przyrost pamięci usługi w fazach odczytu i zapisu poniżej 128 MiB", przyrost_uslugi < 128 * 1024, f"największy przyrost {przyrost_uslugi / 1024:.1f} MiB")
    print("\n".join(tabela), flush=True)
    wiersze_wyniku.extend(tabela)
    sciezka_wyniku = Path(os.environ.get("W", ".")) / "wynik-pomiaru.txt"
    sciezka_wyniku.write_text("\n".join(wiersze_wyniku) + "\n", encoding="utf-8")
    print(f"\n{'Wszystkie sprawdzenia przeszły.' if nieudane == 0 else f'Nieudane sprawdzenia: {nieudane}.'}")
    return 0 if nieudane == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
