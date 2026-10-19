#!/usr/bin/env python3
"""Tabele w dokumentach generowane z plików kontraktu (`app/testy/kontraktowe/kontrakt/*.json`): trasy API, kody błędów, podpolecenia
programu, akcje, pola ustawień, jednostki systemd i narzędzia (wydania, instalator).

Tabela leży w dokumencie między znacznikami `<!-- generowane: NAZWA -->` i `<!-- koniec -->`; wszystko między nimi zastępuje generator,
więc ręczna edycja tabeli nie ma sensu — zmienia się kontrakt (razem z kodem) albo opisy w `opisy-kontraktu.json`, a potem odświeża dokumenty.
Kontrakt zna nazwy i cechy techniczne; zdania dla czytelnika (grupy tras, akcje, opcje narzędzi) pochodzą z `opisy-kontraktu.json`
i muszą obejmować każdą pozycję kontraktu (`brakujace_opisy`).

Użycie (z korzenia repozytorium, systemowym `/usr/bin/python3`, tylko biblioteka standardowa):
    tabela_tras.py --sprawdz          każdy blok w dokumentach równy wynikowi generatora; kod 1 przy różnicy albo braku opisu
    tabela_tras.py --zapisz           przepisuje bloki w dokumentach
    tabela_tras.py --wypisz NAZWA     wypisuje wynik generatora jednego bloku (nazwy: trasy, kody-bledow, podpolecenia, akcje, ustawienia-pola,
                                      jednostki-systemd, narzedzia)
"""

import argparse
import collections
import http
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path

KORZEN_REPOZYTORIUM = Path(__file__).resolve().parents[2]
KATALOG_KONTRAKTU = KORZEN_REPOZYTORIUM / "app" / "testy" / "kontraktowe" / "kontrakt"
PLIK_OPISOW = Path(__file__).resolve().parent / "opisy-kontraktu.json"
WZOR_BLOKU = re.compile(r"<!-- generowane: (?P<nazwa>[a-z-]+) -->(?P<tresc>.*?)<!-- koniec -->", re.DOTALL)
NAGLOWEK_GRUPY = "###"  # grupy w blokach pod nagłówkiem drugiego poziomu; wykaz tras leży głębiej (`NAGLOWEK_GRUP_TRAS`)
NAGLOWEK_GRUP_TRAS = "####"

SESJE = {
    "BRAK": "brak",
    "WYMAGANA": "wymagana, przedłuża sesję",
    "WYMAGANA_BEZ_PRZEDLUZENIA": "wymagana",
    "ZALOGOWANY_OPCJONALNIE": "wymagana albo narzędzie lokalne, przedłuża sesję",
    "ZALOGOWANY_OPCJONALNIE_BEZ_PRZEDLUZENIA": "wymagana albo narzędzie lokalne",
}


class BladDokumentacji(Exception):
    """Brak znacznika w dokumencie albo brak opisu pozycji kontraktu."""


def wczytaj_kontrakt() -> dict[str, object]:
    """Pliki kontraktu użyte w tabelach, pod nazwami bez rozszerzenia."""
    nazwy = ("trasy-api", "kody-bledow", "akcje", "podpolecenia", "ustawienia-pola", "jednostki-systemd", "narzedzia")
    return {n: json.loads((KATALOG_KONTRAKTU / f"{n}.json").read_text(encoding="utf-8")) for n in nazwy}


def wczytaj_opisy() -> dict[str, object]:
    return json.loads(PLIK_OPISOW.read_text(encoding="utf-8"))


def komorka(tekst: object) -> str:
    return str(tekst).replace("|", "\\|").replace("\n", " ")


def tabela(naglowek: list[str], wiersze: list[list[object]]) -> list[str]:
    linie = ["| " + " | ".join(naglowek) + " |", "|" + "|".join("---" for _ in naglowek) + "|"]
    linie += ["| " + " | ".join(komorka(k) for k in wiersz) + " |" for wiersz in wiersze]
    return linie


def kod(tekst: object) -> str:
    return f"`{tekst}`"


def rozmiar(bajty: int) -> str:
    if bajty % (1024 * 1024) == 0:
        return f"{bajty // (1024 * 1024)} MiB"
    if bajty % 1024 == 0:
        return f"{bajty // 1024} KiB"
    return f"{bajty:,} B".replace(",", " ")


def liczba_slownie(n: int, formy: tuple[str, str, str]) -> str:
    """Rzeczownik po liczbie: 1 trasa, 2 trasy, 5 tras (formy: jedna, kilka, wiele)."""
    if n == 1:
        return f"{n} {formy[0]}"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"{n} {formy[1]}"
    return f"{n} {formy[2]}"


def stopka(nazwa_pliku: str) -> str:
    return (f"*Tabela jest generowana z `app/testy/kontraktowe/kontrakt/{nazwa_pliku}` poleceniem "
            "`python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`; nie edytuje się jej ręcznie.*")


# --- trasy -------------------------------------------------------------------------------------------------------------------------


def klucz_grupy_trasy(sciezka: str) -> str:
    """`/api/pliki/lista` → `/api/pliki`; strona i jej pliki statyczne → `strona`."""
    return "/api/" + sciezka.split("/")[2] if sciezka.startswith("/api/") else "strona"


def grupy_tras(trasy: list[dict[str, object]]) -> dict[str, list[dict[str, object]]]:
    grupy: dict[str, list[dict[str, object]]] = collections.defaultdict(list)
    for trasa in trasy:
        grupy[klucz_grupy_trasy(str(trasa["sciezka"]))].append(trasa)
    return {k: grupy[k] for k in ["strona", *sorted(k for k in grupy if k != "strona")] if k in grupy}


def opis_tresci(trasa: dict[str, object]) -> str:
    rodzaj, limit = trasa["tresc"], trasa["maks_tresci_b"]
    if rodzaj == "json":
        return f"JSON, do {rozmiar(int(limit))}"
    if rodzaj == "surowa":
        return f"bajty, do {rozmiar(int(limit))}"
    if rodzaj == "strumien":
        return "strumień bez limitu w usłudze"
    return "—"


def generuj_trasy(kontrakt: dict[str, object], opisy: dict[str, object]) -> list[str]:
    trasy = kontrakt["trasy-api"]
    wynik = [stopka("trasy-api.json"), "",
             f"Kontrakt ma {liczba_slownie(len(trasy), ('trasę', 'trasy', 'tras'))} w {liczba_slownie(len(grupy_tras(trasy)), ('grupie', 'grupach', 'grupach'))}. "
             "Sesja „wymagana” to ważna sesja zalogowanego właściciela; „narzędzie lokalne” to wywołanie z 127.0.0.1 bez nagłówka `Origin` i bez sesji, "
             "nie przez Caddy. „Przedłuża sesję” oznacza, że żądanie liczy się jako aktywność."]
    for klucz, grupa in grupy_tras(trasy).items():
        opis = opisy["grupy_tras"][klucz]
        wiersze = []
        for t in grupa:
            uwagi = []
            if t["zrodlo_strony"]:
                uwagi.append("sprawdza nagłówek `Origin`")
            if t["tylko_z_sasiada"]:
                uwagi.append("tylko z adresów sąsiadów")
            wiersze.append([t["metoda"], kod(t["sciezka"]), SESJE[str(t["sesja"])], opis_tresci(t), "tak" if t["dowody"] else "nie", "; ".join(uwagi) or "—"])
        nazwa_grupy = "" if klucz == "strona" else f" (`{klucz}`)"
        wynik += ["", f"{NAGLOWEK_GRUP_TRAS} {opis['tytul']}{nazwa_grupy}", opis["opis"], ""]
        wynik += tabela(["Metoda", "Ścieżka", "Sesja", "Treść żądania", "Konto próbne", "Uwagi"], wiersze)
    return wynik


# --- kody błędów -------------------------------------------------------------------------------------------------------------------


def generuj_kody(kontrakt: dict[str, object], opisy: dict[str, object]) -> list[str]:
    kody = kontrakt["kody-bledow"]
    wiersze = []
    for nazwa, status in kody.items():
        s = http.HTTPStatus[str(status)]
        wiersze.append([kod(nazwa), f"{s.value} {s.phrase}"])
    liczniki = collections.Counter(http.HTTPStatus[str(s)].value for s in kody.values())
    podsumowanie = ", ".join(f"{s}: {n}" for s, n in sorted(liczniki.items()))
    return [stopka("kody-bledow.json"), "",
            f"Odpowiedź błędu ma postać `{{\"ok\": false, \"kod\", \"komunikat\"}}`; kontrakt zawiera {liczba_slownie(len(kody), ('kod', 'kody', 'kodów'))}. "
            f"Liczba kodów według statusu HTTP — {podsumowanie}.", "", *tabela(["Kod błędu", "Status HTTP"], wiersze)]


# --- podpolecenia programu ---------------------------------------------------------------------------------------------------------


def opis_argumentu(arg: dict[str, object]) -> str:
    nazwa, rodzaj = str(arg["nazwa"]), arg["rodzaj"]
    if rodzaj == "pozycyjny":
        tekst = f"`{nazwa}`"
        if arg.get("wybory"):
            tekst += " ∈ {" + ", ".join(f"`{w}`" for w in arg["wybory"]) + "}"
    elif rodzaj == "opcja":
        tekst = f"`{nazwa} WARTOŚĆ`"
    else:
        tekst = f"`{nazwa}`"
    return tekst + (f" — {arg['pomoc']}" if arg.get("pomoc") else "")


def generuj_podpolecenia(kontrakt: dict[str, object], opisy: dict[str, object]) -> list[str]:
    dane = kontrakt["podpolecenia"]
    wspolne = "; ".join(f"`{o['nazwa']}`" + (f" — {o['pomoc'].replace('%(default)s', 'ścieżka z programu')}" if o.get("pomoc") else "") for o in dane["opcje"])
    wiersze = [[kod(nazwa), p["pomoc"], "<br>".join(opis_argumentu(a) for a in p["argumenty"]) or "—"] for nazwa, p in dane["podpolecenia"].items()]
    return [stopka("podpolecenia.json"), "",
            f"Program `{dane['program']}` ma {liczba_slownie(len(wiersze), ('podpolecenie', 'podpolecenia', 'podpoleceń'))}. Opcja wspólna przed podpoleceniem: {wspolne}.", "",
            *tabela(["Podpolecenie", "Opis", "Argumenty i opcje"], wiersze)]


# --- akcje -------------------------------------------------------------------------------------------------------------------------


def cechy_akcji(nazwa: str, listy: dict[str, list[str]]) -> str:
    cechy = []
    if nazwa in listy["AKCJE_ODCZYTU"]:
        cechy.append("odczyt")
    if nazwa in listy["AKCJE_JEDNOCZESNE_POJEDYNCZO"]:
        cechy.append("jedna naraz")
    if nazwa in listy["TYLKO_LOKALNIE"]:
        cechy.append("tylko na serwerze strony")
    if nazwa in listy["Z_SEKRETEM"]:
        cechy.append("z sekretem")
    return ", ".join(cechy) or "—"


def generuj_akcje(kontrakt: dict[str, object], opisy: dict[str, object]) -> list[str]:
    listy = kontrakt["akcje"]
    wszystkie = listy["AKCJE"]
    wynik = [stopka("akcje.json"), "",
             f"Lista jest zamknięta: strona i polecenia podpisane między serwerami znają tylko te {liczba_slownie(len(wszystkie), ('akcję', 'akcje', 'akcji'))} "
             f"({len(listy['AKCJE_ODCZYTU'])} odczyty bez klucza akcji, {len(listy['AKCJE_JEDNOCZESNE_POJEDYNCZO'])} wykonywanych jedna naraz, "
             f"{len(listy['TYLKO_LOKALNIE'])} tylko na serwerze strony, {len(listy['Z_SEKRETEM'])} z sekretem, który nie trafia do dziennika). "
             "Akcje „tylko na serwerze strony” sprawdzają hasło właściciela na serwerze, który obsłużył stronę, więc nie przechodzą kanałem podpisanym do innych serwerów."]
    for domena in opisy["domeny_akcji"]:
        akcje = [a for a in wszystkie if opisy["akcje"][a]["domena"] == domena["klucz"]]
        if not akcje:
            continue
        wiersze = [[kod(a), cechy_akcji(a, listy), opisy["akcje"][a]["opis"]] for a in akcje]
        wynik += ["", f"{NAGLOWEK_GRUPY} {domena['tytul']} (`{domena['klucz']}`)", "", *tabela(["Akcja", "Cechy", "Opis"], wiersze)]
    return wynik


# --- pola ustawień -----------------------------------------------------------------------------------------------------------------


def generuj_ustawienia(kontrakt: dict[str, object], opisy: dict[str, object]) -> list[str]:
    dane = kontrakt["ustawienia-pola"]
    sekcje = {**dane["sekcje"], "progi": dane["progi"], "co_ile_s": dane["co_ile_s"]}
    najwyzszy = dane["najwyzszy_poziom"]
    wiersze_pol = [[kod(p), "sekcja" if p in sekcje or f"{p}[]" in sekcje else "wartość"] for p in najwyzszy]
    wiersze_sekcji = [[kod(s), ", ".join(kod(p) for p in pola)] for s, pola in sorted(sekcje.items())]
    wycofane = [[kod(s) if s else "najwyższy poziom", ", ".join(kod(p) for p in pola)] for s, pola in dane["wycofane"].items()]
    return [stopka("ustawienia-pola.json"), "",
            f"Plik `ustawienia.json` zna {liczba_slownie(len(najwyzszy), ('pole', 'pola', 'pól'))} najwyższego poziomu. Pole spoza tej listy w pliku ustawień "
            "zatrzymuje start usługi (powód w dzienniku); pola wycofane są przyjmowane i ignorowane, a instalator usuwa je z żywych ustawień.", "",
            f"{NAGLOWEK_GRUPY} Pola najwyższego poziomu", "", *tabela(["Pole", "Rodzaj"], wiersze_pol), "",
            f"{NAGLOWEK_GRUPY} Pola sekcji", "Zapis `[]` po nazwie oznacza listę obiektów, a kropka — sekcję w sekcji.", "",
            *tabela(["Sekcja", "Pola"], wiersze_sekcji), "",
            f"{NAGLOWEK_GRUPY} Pola wycofane", "", *tabela(["Sekcja", "Pola"], wycofane)]


# --- jednostki systemd -------------------------------------------------------------------------------------------------------------


def generuj_jednostki(kontrakt: dict[str, object], opisy: dict[str, object]) -> list[str]:
    dane = kontrakt["jednostki-systemd"]
    wiersze = []
    for nazwa, szablon in dane["szablony"].items():
        if szablon["rodzaj"] != "jednostka":
            continue
        limity = [f"{k}={szablon[k]}" for k in ("WatchdogSec", "TimeoutStopSec", "TimeoutStartSec", "MemoryMax", "TasksMax") if k in szablon]
        uruchomienie = szablon.get("ExecStart") or ", ".join(f"{k}={szablon[k]}" for k in ("OnBootSec", "OnUnitActiveSec") if k in szablon)
        wiersze.append([kod(nazwa.removesuffix(".szablon")), szablon.get("Type", "timer"), kod(uruchomienie),
                        "<br>".join(kod(x) for x in limity) or "—", szablon["Description"]])
    return [stopka("jednostki-systemd.json"), "",
            f"Szablony z `app/systemd/`, które instalator renderuje na serwerze; polecenie `{dane['nakladka']}` jest nakładką uruchamiającą pakiet z katalogu wyjścia. "
            "Liczby bez jednostki to sekundy, `MemoryMax` — limit pamięci.", "",
            *tabela(["Jednostka", "Typ", "Uruchomienie", "Limity i nadzór", "Opis"], wiersze)]


# --- narzędzia: wydania, instalator ------------------------------------------------------------------------------------------------


def generuj_narzedzia(kontrakt: dict[str, object], opisy: dict[str, object]) -> list[str]:
    dane = kontrakt["narzedzia"]
    wydanie, instalator, zadanie = dane["wydanie"], dane["instalator"], dane["zadanie_wydania"]
    wiersze_wydania = [[kod(n), ", ".join(kod(o) for o in p["opcje"]) or "—", ", ".join(kod(a) for a in p["argumenty"]) or "—", opisy["wydanie"][n]]
                       for n, p in wydanie["podpolecenia"].items()]
    wiersze_instalatora = [[kod(o["opcja"] + (f" <{o['wartosc']}>" if o["wartosc"] else "")), opisy["instalator"][o["opcja"]]] for o in instalator["opcje"]]
    kody_wyjscia = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in zadanie["kody_wyjscia"].items())
    return [stopka("narzedzia.json"), "",
            f"{NAGLOWEK_GRUPY} Narzędzie wydań `{wydanie['program']}`", "",
            *tabela(["Podpolecenie", "Opcje", "Argumenty", "Opis"], wiersze_wydania), "",
            f"{NAGLOWEK_GRUPY} Instalator `{instalator['program']}`", "",
            *tabela(["Opcja", "Opis"], wiersze_instalatora), "",
            f"{NAGLOWEK_GRUPY} Zadanie wydania `danaco-diagnostic-release-job`", "",
            f"{zadanie['uzycie']}. Identyfikator pasuje do wzorca {kod(zadanie['wzor_id'])}; pola pliku stanu zadania: {', '.join(kod(p) for p in zadanie['pola_stanu'])}; "
            f"kody wyjścia — {kody_wyjscia}."]


GENERATORY: dict[str, tuple[str, Callable[[dict[str, object], dict[str, object]], list[str]]]] = {
    "trasy": ("dokumentacja/kontrakt-api.md", generuj_trasy),
    "kody-bledow": ("dokumentacja/kontrakt-api.md", generuj_kody),
    "podpolecenia": ("dokumentacja/kontrakt-api.md", generuj_podpolecenia),
    "akcje": ("dokumentacja/akcje.md", generuj_akcje),
    "ustawienia-pola": ("dokumentacja/ustawienia.md", generuj_ustawienia),
    "jednostki-systemd": ("dokumentacja/instalacja-i-wydania.md", generuj_jednostki),
    "narzedzia": ("dokumentacja/instalacja-i-wydania.md", generuj_narzedzia),
}


# --- opisy, bloki, dokumenty -------------------------------------------------------------------------------------------------------


def brakujace_opisy(kontrakt: dict[str, object], opisy: dict[str, object]) -> list[str]:
    """Pozycje kontraktu bez opisu i opisy bez pozycji w kontrakcie (puste = opisy zgodne z kontraktem)."""
    problemy: list[str] = []

    def porownaj(co: str, w_kontrakcie: set[str], w_opisach: set[str]) -> None:
        problemy.extend(f"{co}: brak opisu dla {p}" for p in sorted(w_kontrakcie - w_opisach))
        problemy.extend(f"{co}: opis bez pozycji w kontrakcie: {p}" for p in sorted(w_opisach - w_kontrakcie))

    porownaj("grupy_tras", {klucz_grupy_trasy(str(t["sciezka"])) for t in kontrakt["trasy-api"]}, set(opisy["grupy_tras"]))
    porownaj("akcje", set(kontrakt["akcje"]["AKCJE"]), set(opisy["akcje"]))
    porownaj("wydanie", set(kontrakt["narzedzia"]["wydanie"]["podpolecenia"]), set(opisy["wydanie"]))
    porownaj("instalator", {o["opcja"] for o in kontrakt["narzedzia"]["instalator"]["opcje"]}, set(opisy["instalator"]))
    domeny = {d["klucz"] for d in opisy["domeny_akcji"]}
    problemy.extend(f"akcje: {a} ma nieznaną domenę {w['domena']}" for a, w in sorted(opisy["akcje"].items()) if w["domena"] not in domeny)
    return problemy


def blok(nazwa: str, kontrakt: dict[str, object], opisy: dict[str, object]) -> str:
    """Cały blok ze znacznikami, w postaci, w jakiej leży w dokumencie."""
    return f"<!-- generowane: {nazwa} -->\n\n" + "\n".join(GENERATORY[nazwa][1](kontrakt, opisy)) + "\n\n<!-- koniec -->"


def zastap_bloki(tekst: str, nazwy: list[str], kontrakt: dict[str, object], opisy: dict[str, object], dokument: str) -> str:
    """Tekst dokumentu z blokami `nazwy` zastąpionymi wynikiem generatorów; brak znacznika albo znacznik powtórzony to błąd."""
    for nazwa in nazwy:
        trafienia = [m for m in WZOR_BLOKU.finditer(tekst) if m.group("nazwa") == nazwa]
        if len(trafienia) != 1:
            raise BladDokumentacji(f"{dokument}: oczekiwano jednego bloku „{nazwa}”, jest {len(trafienia)}.")
        trafienie = trafienia[0]
        tekst = tekst[: trafienie.start()] + blok(nazwa, kontrakt, opisy) + tekst[trafienie.end():]
    return tekst


def bloki_dokumentow() -> dict[str, list[str]]:
    dokumenty: dict[str, list[str]] = collections.defaultdict(list)
    for nazwa, (dokument, _) in GENERATORY.items():
        dokumenty[dokument].append(nazwa)
    return dict(dokumenty)


def przetworz(zapisz: bool) -> list[str]:
    """Dokumenty, w których bloki różnią się od wyniku generatorów (przy `zapisz` zostają przepisane)."""
    kontrakt, opisy = wczytaj_kontrakt(), wczytaj_opisy()
    problemy = brakujace_opisy(kontrakt, opisy)
    if problemy:
        raise BladDokumentacji("Opisy niezgodne z kontraktem:\n  " + "\n  ".join(problemy))
    rozne: list[str] = []
    for dokument, nazwy in bloki_dokumentow().items():
        plik = KORZEN_REPOZYTORIUM / dokument
        tekst = plik.read_text(encoding="utf-8")
        nowy = zastap_bloki(tekst, nazwy, kontrakt, opisy, dokument)
        if nowy != tekst:
            rozne.append(dokument)
            if zapisz:
                plik.write_text(nowy, encoding="utf-8")
    return rozne


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    grupa = parser.add_mutually_exclusive_group(required=True)
    grupa.add_argument("--sprawdz", action="store_true", help="sprawdź, że bloki w dokumentach równają się wynikowi generatorów")
    grupa.add_argument("--zapisz", action="store_true", help="przepisz bloki w dokumentach")
    grupa.add_argument("--wypisz", metavar="NAZWA", choices=sorted(GENERATORY), help="wypisz wynik generatora jednego bloku")
    opcje = parser.parse_args(argv)
    try:
        if opcje.wypisz:
            print(blok(opcje.wypisz, wczytaj_kontrakt(), wczytaj_opisy()))
            return 0
        rozne = przetworz(zapisz=opcje.zapisz)
    except (BladDokumentacji, OSError, KeyError) as blad:
        print(f"tabela_tras: {blad!r}" if isinstance(blad, KeyError) else f"tabela_tras: {blad}", file=sys.stderr)
        return 1
    if opcje.zapisz:
        print("Przepisano: " + (", ".join(rozne) or "nic do zmiany"))
        return 0
    if rozne:
        print("Bloki różne od wyniku generatora (odśwież: `python3 narzedzia/dokumentacja/tabela_tras.py --zapisz`): " + ", ".join(rozne), file=sys.stderr)
        return 1
    print("Tabele w dokumentach równe wynikowi generatorów.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
