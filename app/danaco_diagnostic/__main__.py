# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Polecenia programu: serve, stan, strona, wykonaj-podpisane, pliki, poczta, zadania-szczegoly, zarzadzanie-odczyt, sprawdz, aktualizuj, odwiedziny, sales, asystent, verifier-token."""

import argparse
import functools
import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import NAZWA_USLUGI, WERSJA_KONTRAKTU, wersja_programu
from . import updates as aktualizacje, assistant_process as asystent_proces, backup_restore, danaco_official_access_file, explorer as eksplorator, file_editor, file_editor_chunked, git_repository as git_repozytorium, terminal_directory as katalog_terminala, trash_entries as kosz_wpisy, management_reads as odczyty_zarzadzania, backup_points as punkty_kopii, configuration_repository as repozytorium_konfiguracji, shared_files, permissions as uprawnienia, properties as wlasciwosci, task_details as zadania_szczegoly, mail_management as zarzadzanie_poczta
from . import official_addresses as modul_adresow
from . import visits as modul_odwiedzin
from . import state as modul_stanu
from .actions import Akcje
from .log import dziennik
from .context import Kontekst
from .neighbors import Sasiedzi
from .check import sprawdz_instalacje
from .danaco_official_access_file import SCIEZKA_DOSTEPU_KOMPUTERA
from .stalwart import KlientStalwart
from .page import Strona
from .service import Usluga
from .settings import SCIEZKA_USTAWIEN, BladUstawien, Ustawienia, wczytaj
from .authentication import BladAkcji, Uwierzytelnianie
from . import verifier_token

KOD_BLEDU_USTAWIEN = 78


def _wczytaj_ustawienia(sciezka: str | Path, czytnik: Callable[[Path], Ustawienia] = wczytaj) -> Ustawienia:
    try:
        return czytnik(Path(sciezka))
    except BladUstawien as blad:
        dziennik.otworz()
        dziennik.blad(f"zrodlo=ustawienia opis={json.dumps(str(blad), ensure_ascii=False)}")
        print(str(blad), file=sys.stderr)
        raise SystemExit(KOD_BLEDU_USTAWIEN) from blad


def _stan_lokalny(ustawienia: Ustawienia) -> dict[str, Any]:
    """Dwie próbki w odstępie sekundy: pierwsza ustawia liczniki, druga daje procent procesora i wymianę stron.
    Historię alarmów prowadzi tylko usługa; jednorazowe polecenie pisałoby do jej pliku równolegle z nią i gubiło wpisy."""
    poprzednia: dict[str, Any] = {}
    modul_stanu.zbierz_serwer(Kontekst(ustawienia, poprzednia, zapisuje_historie_alarmow=False))
    time.sleep(1.0)
    return modul_stanu.zbierz_serwer(Kontekst(ustawienia, poprzednia, zapisuje_historie_alarmow=False))


def polecenie_usluga(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    return Usluga(ustawienia, Path(argumenty.ustawienia or SCIEZKA_USTAWIEN), plik_dostepu_komputera=SCIEZKA_DOSTEPU_KOMPUTERA).uruchom()


def polecenie_stan(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    lokalny = _stan_lokalny(ustawienia)
    wynik: dict[str, Any] = lokalny
    if argumenty.zbiorczy:
        uwierzytelnianie = Uwierzytelnianie(ustawienia)
        sasiedzi = Sasiedzi(ustawienia, uwierzytelnianie)
        sasiedzi.odswiez_wszystkich()
        mozliwe, powod, _ = uwierzytelnianie.dostepnosc()
        stany = {s.serwer: w for s in ustawienia.sasiedzi if (w := sasiedzi.stan(s.serwer)) is not None}
        wynik = modul_stanu.zbiorczy(ustawienia, lokalny, stany, time.time(), mozliwe, powod)
    json.dump(wynik, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


def polecenie_strona(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    lokalny = _stan_lokalny(ustawienia)
    uwierzytelnianie = Uwierzytelnianie(ustawienia)
    mozliwe, powod, _ = uwierzytelnianie.dostepnosc()
    zbiorczy = modul_stanu.zbiorczy(ustawienia, lokalny, {}, time.time(), mozliwe, powod)
    strona = Strona(ustawienia)
    if argumenty.do:
        Path(argumenty.do).write_text(strona.renderuj(zbiorczy), encoding="utf-8")
        print(argumenty.do)
    else:
        print(strona.zapisz(zbiorczy))
    return 0


def polecenie_wykonaj_podpisane(ustawienia: Ustawienia, _: argparse.Namespace) -> int:
    """Polecenie od serwera naprawczego z podpisem na stdin (droga przez SSH); wynik jako JSON na stdout."""
    dziennik.otworz()
    dziennik.ustaw_katalog_akcji(ustawienia.katalog_logow)
    try:
        dane = json.loads(sys.stdin.read(32 * 1024))
        uwierzytelnianie = Uwierzytelnianie(ustawienia)
        akcje = Akcje(ustawienia, uwierzytelnianie, Sasiedzi(ustawienia, uwierzytelnianie))
        wynik = akcje.wykonaj_podpisane(str(dane["tresc"]), str(dane["podpis"]), "ssh")
        kod = 0
    except BladAkcji as blad:
        wynik, kod = {"ok": False, "kod": blad.kod, "komunikat": blad.komunikat, **blad.dodatkowe}, 1
    except (ValueError, KeyError, TypeError):
        wynik, kod = {"ok": False, "kod": "zle-zadanie", "komunikat": "Polecenie na wejściu jest niepoprawne."}, 1
    json.dump(wynik, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return kod


MAKS_PARAMETROW_B = 4 * 1024 * 1024


def _parametry_z_wejscia() -> str:
    """Parametry operacji to pierwszy wiersz standardowego wejścia (nie argument polecenia: argumenty widać w dzienniku
    sudo i systemd oraz na liście procesów, a w parametrach bywają hasła); reszta wejścia to dane operacji."""
    return sys.stdin.buffer.readline(MAKS_PARAMETROW_B).decode("utf-8", errors="replace")


def polecenie_pliki(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Operacja eksploratora plików zlecona przez serwer naprawczy (opis w module eksplorator)."""
    # Tożsamości koszy potrzebne są każdej operacji, która może usunąć wpis (także zamianie przy przenoszeniu, kopiowaniu, pakowaniu
    # i przywracaniu): bez nich usunięcie przez próbkę nie sprawdzi, że wpis trafił do kosza.
    kosz = kosz_wpisy.zasady_serwera(ustawienia.rm_kosz, ustawienia.kosz)
    autor = ustawienia.konfiguracja_git
    konfiguracja = repozytorium_konfiguracji.Konfiguracja(str(ustawienia.repozytorium_konfiguracji), git_repozytorium.Autor(autor.autor_nazwa, autor.autor_email), ustawienia.serwer)
    wykonawca = shared_files.wykonawca(file_editor_chunked.wykonawca(file_editor.wykonawca(backup_restore.wykonawca(repozytorium_konfiguracji.wykonawca(katalog_terminala.wykonawca(punkty_kopii.wykonawca(wlasciwosci.wykonawca(
        uprawnienia.wykonawca(functools.partial(kosz_wpisy.wykonaj, glowny_kosz=ustawienia.kosz), uprawnienia.Zasady.z_ustawien(ustawienia)),
        ustawienia.kosz), ustawienia), ustawienia.kosz), konfiguracja), ustawienia), ustawienia.kosz), ustawienia.kosz))
    return eksplorator.main(argumenty.operacja, _parametry_z_wejscia(), kosz, wykonawca)


def polecenie_poczta(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Operacja zarządzania pocztą zlecona przez serwer naprawczy; działa tylko na serwerze z programem Stalwart."""
    poczta = ustawienia.zarzadzanie_poczta
    if poczta is None or poczta.serwer != ustawienia.serwer:
        json.dump({"kod": "poczta-nieskonfigurowana", "komunikat": f"Serwer {ustawienia.serwer} nie obsługuje serwera pocztowego."}, sys.stderr, ensure_ascii=False)
        return zarzadzanie_poczta.KOD_ODMOWY
    return zarzadzanie_poczta.main(argumenty.operacja, _parametry_z_wejscia(), KlientStalwart(poczta.adres_api, poczta.uzytkownik, poczta.plik_hasla))


def polecenie_aktualizuj(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Zadanie instalacji aktualizacji; uruchamia je usługa jako osobną jednostkę systemd (`systemd-run`), nie człowiek."""
    dziennik.otworz()
    return aktualizacje.wykonaj_zadanie(ustawienia, argumenty.rodzaj)


def polecenie_zadania_szczegoly(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Szczegóły zadania zlecone przez serwer naprawczy: wynik JSON na stdout, odmowa jako JSON na stderr (kod 2)."""
    try:
        zadanie = json.loads(argumenty.parametry)["zadanie"]
        if not isinstance(zadanie, str):
            raise TypeError("nazwa zadania musi być tekstem")
        wynik = zadania_szczegoly.szczegoly(Kontekst(ustawienia), zadanie)
    except BladAkcji as blad:
        json.dump({"kod": blad.kod, "komunikat": blad.komunikat}, sys.stderr, ensure_ascii=False)
        return zadania_szczegoly.KOD_ODMOWY
    except (ValueError, KeyError, TypeError):
        json.dump({"kod": "zle-zadanie", "komunikat": "Parametry zadania są niepoprawne."}, sys.stderr, ensure_ascii=False)
        return zadania_szczegoly.KOD_ODMOWY
    json.dump(wynik, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


def polecenie_zarzadzanie_odczyt(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Odczyt obszaru zarządzania zlecony przez serwer naprawczy: wynik JSON na stdout, odmowa jako JSON na stderr (kod 2)."""
    try:
        zlecenie = json.loads(_parametry_z_wejscia())
        wynik = odczyty_zarzadzania.odczytaj(Kontekst(ustawienia), zlecenie["odczyt"], zlecenie.get("parametry"))
    except BladAkcji as blad:
        json.dump({"kod": blad.kod, "komunikat": blad.komunikat}, sys.stderr, ensure_ascii=False)
        return zadania_szczegoly.KOD_ODMOWY
    except (ValueError, KeyError, TypeError):
        json.dump({"kod": "zle-zadanie", "komunikat": "Parametry odczytu są niepoprawne."}, sys.stderr, ensure_ascii=False)
        return zadania_szczegoly.KOD_ODMOWY
    json.dump(wynik, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


def polecenie_odwiedziny(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Zestawienie z bazy odwiedzin tego serwera na prośbę serwera naprawczego (droga SSH); wynik JSON na stdout."""
    try:
        parametry = json.loads(_parametry_z_wejscia())
        if not isinstance(parametry, dict):
            raise ValueError("parametry muszą być obiektem JSON")
        nadeslane = parametry.pop("adresy_wlasciciela", None)
        if nadeslane is not None and ustawienia.odwiedziny.wlaczone and ustawienia.odwiedziny.pomijaj_adresy_logowania:
            modul_adresow.scal(ustawienia.katalog_odwiedzin, nadeslane)
        wynik = modul_odwiedzin.wykonaj_na_bazie(ustawienia, argumenty.zestawienie, parametry, time.time())
        kod = 0
    except BladAkcji as blad:
        wynik, kod = {"ok": False, "kod": blad.kod, "komunikat": blad.komunikat}, 1
    except ValueError:
        wynik, kod = {"ok": False, "kod": "zle-zadanie", "komunikat": "Parametry zestawienia są niepoprawne."}, 1
    json.dump(wynik, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return kod


def polecenie_sales(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Zestawienie sprzedaży ze Stripe na prośbę drugiego serwera (droga SSH); klucz Stripe czyta tylko ten proces, wynik JSON (bez kluczy) na stdout."""
    from .sales import Sales  # Stripe i kursy NBP potrzebne tylko temu poleceniu
    try:
        parametry = json.loads(_parametry_z_wejscia())
        if not isinstance(parametry, dict):
            raise ValueError("parametry muszą być obiektem JSON")
        wynik = Sales(lambda: ustawienia).lokalnie(argumenty.zestawienie, parametry)
        kod = 0
    except BladAkcji as blad:
        wynik, kod = {"ok": False, "kod": blad.kod, "komunikat": blad.komunikat}, 1
    except ValueError:
        wynik, kod = {"ok": False, "kod": "zle-zadanie", "komunikat": "Parametry zestawienia są niepoprawne."}, 1
    json.dump(wynik, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return kod


def polecenie_code_cli_sessions_dry_run(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Tryb próbny usuwania sesji Code CLI (jako root): wykaz tego, co akcja `usun-sesje-claude` pozwoliłaby przenieść do kosza; nic nie zmienia."""
    from . import danaco_code_cli_sessions
    wynik = danaco_code_cli_sessions.proba_usuniecia(Kontekst(ustawienia))
    if argumenty.json:
        json.dump(wynik, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return 0
    print(f"Serwer {wynik['serwer']}, {wynik['zebrano']}: tryb próbny usuwania sesji Code CLI (nic nie zostało usunięte).")
    print(f"Dawny katalog sesji z ustawień: {wynik['katalog_sesji_ustawien']}")
    print(f"Katalogi chronione (domy kont i katalogi asystentów): {len(wynik['chronione'])}")
    for wpis in wynik["chronione"]:
        print(f"  {wpis['sciezka']}  [{wpis['konto']}]")
    sciezki = [s for w in wynik["do_usuniecia"] for s in w["sciezki"]]
    katalogi = [w for w in wynik["do_usuniecia"] if w["katalog_sesji"]]
    print(f"Do usunięcia byłoby: {len(wynik['do_usuniecia'])} sesji, {len(sciezki)} ścieżek (sesji z katalogiem sesji: {len(katalogi)}).")
    for wpis in wynik["do_usuniecia"] if argumenty.all else katalogi:
        print(f"  {wpis['klucz']}  [{wpis['konto']}]")
        for sciezka in wpis["sciezki"]:
            print(f"      {sciezka}")
    if not argumenty.all:
        print("  (sesje z samym transkryptem pominięte w wykazie; pełny wykaz: --all)")
    print(f"Zablokowane teraz: {len(wynik['zablokowane'])}")
    for wpis in wynik["zablokowane"]:
        print(f"  {wpis['klucz']}  [{wpis['konto']}]: {wpis['powod']}")
    print(f"Odrzucone jako niebędące sesją: {len(wynik['odrzucone'])}")
    for wpis in wynik["odrzucone"]:
        print(f"  {wpis['sciezka']}: {wpis['powod']}")
    return 0


def polecenie_verifier_token(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """Token weryfikatora tylko do odczytu: wydanie, odwołanie i wykaz (root albo konto usługi; opis w `verifier_token.py`)."""
    return verifier_token.run(ustawienia, argumenty)


def polecenie_sprawdz(ustawienia: Ustawienia, _: argparse.Namespace) -> int:
    bledy = 0
    for poziom, tekst in sprawdz_instalacje(ustawienia):
        print(f"{poziom:<6} {tekst}")
        bledy += poziom == "BŁĄD"
    return 1 if bledy else 0


def polecenie_koszty(ustawienia: Ustawienia, _: argparse.Namespace) -> int:
    """Agregacja kosztów w osobnym procesie (timer co 5 minut): transkrypty → `data/costs/`, alarmy → `data/checks/costs.json`; wynik JSON z podsumowaniem."""
    from . import config_limits, costs  # tylko to polecenie potrzebuje agregatora
    try:
        wartosci = config_limits.odczytaj_limity(ustawienia)["wartosci"]
    except BladAkcji:
        wartosci = {}
    cennik = costs.wczytaj_cennik(ustawienia.danaco_config.korzen)
    wynik = costs.agreguj(ustawienia.katalog_danych, cennik, wartosci_limitow=wartosci)
    json.dump({"zaktualizowano": wynik["zaktualizowano"], "razem_usd": wynik["razem_usd"], "sesji": len(wynik["sesje"]), "cennik": wynik["cennik"]["zrodlo"]}, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


def polecenie_danaco_official_access(ustawienia: Ustawienia, argumenty: argparse.Namespace) -> int:
    """ProxyCommand połączenia Danaco Official z komputerem: kontrola pc-access.tsv przed każdym połączeniem, potem trasa z modelu (stdin/stdout ssh)."""
    from . import accesses_actions as dostepy_akcje
    from .authentication import BladAkcji

    try:
        mozna, powod, polaczenie = dostepy_akcje.dostep_do_komputera(ustawienia)
    except BladAkcji as blad:
        mozna, powod, polaczenie = False, blad.komunikat, None
    if not mozna or polaczenie is None or not polaczenie.trasa:
        print(f"danaco-diagnostic: odmowa połączenia z komputerem: {powod or 'brak programu trasy w modelu dostępów'}", file=sys.stderr)
        return 1
    os.execv(polaczenie.trasa, [polaczenie.trasa, argumenty.host, argumenty.port])
    return 1


def zbuduj_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="danaco-diagnostic",
        description=f"danaco-diagnostic: diagnostyka serwera (usługa {NAZWA_USLUGI}, wersja programu {wersja_programu()}, kontrakt {WERSJA_KONTRAKTU}).",
    )
    parser.add_argument("--ustawienia", default=None, help=f"plik ustawień (domyślnie {SCIEZKA_USTAWIEN}; dla danaco-official-access plik pochodny {SCIEZKA_DOSTEPU_KOMPUTERA})")
    polecenia = parser.add_subparsers(dest="polecenie", required=True)
    polecenia.add_parser("serve", aliases=["usluga"], help="uruchamia usługę (zbieranie stanu, API HTTP, generowanie strony)")
    stan = polecenia.add_parser("stan", help="jednorazowo wypisuje stan serwera jako JSON")
    stan.add_argument("--zbiorczy", action="store_true", help="dołącz stan drugiego serwera (stan zbiorczy)")
    strona = polecenia.add_parser("strona", help="jednorazowo generuje index.html")
    strona.add_argument("--do", help="zapisz stronę w podanym pliku zamiast w katalogu wyjścia")
    polecenia.add_parser("wykonaj-podpisane", help="wykonuje polecenie podpisane przez serwer naprawczy (JSON na stdin)")
    polecenia.add_parser("sprawdz", help="samokontrola instalacji")
    proba = polecenia.add_parser("code-cli-sessions-dry-run", help="tryb próbny usuwania sesji Code CLI: co trafiłoby do kosza, co jest chronione; nic nie zmienia")
    proba.add_argument("--json", action="store_true", help="pełny wynik jako JSON")
    proba.add_argument("--all", action="store_true", help="wypisz także sesje z samym transkryptem")
    polecenia.add_parser("koszty", help="agregacja kosztów sesji i agentów (transkrypty, limity, alarmy); uruchamia ją timer co 5 minut")
    pliki = polecenia.add_parser("pliki", help="operacja eksploratora plików (JSON z parametrami; wynik JSON na stdout)")
    pliki.add_argument("operacja", choices=("lista", "tekst", "zapisz", "katalog", "nazwa", "usun", "pobierz", "wyslij", "szukaj",
                                       "kosz-lista", "kosz-rozmiar", "kosz-przywroc", "kosz-usun", "kosz-oproznij", *uprawnienia.OPERACJE, *wlasciwosci.OPERACJE, *punkty_kopii.OPERACJE, *backup_restore.OPERATIONS,
                                       katalog_terminala.OPERACJA, *repozytorium_konfiguracji.OPERACJE, *file_editor.OPERACJE, *file_editor_chunked.OPERATIONS, *shared_files.OPERACJE))
    pliki.add_argument("parametry", choices=("-",), help="myślnik: parametry operacji (obiekt JSON) są pierwszym wierszem standardowego wejścia")
    poczta = polecenia.add_parser("poczta", help="operacja zarządzania pocztą na serwerze pocztowym (JSON z parametrami; wynik JSON na stdout)")
    poczta.add_argument("operacja", choices=(*zarzadzanie_poczta.OPERACJE, "zalacznik"))
    poczta.add_argument("parametry", choices=("-",), help="myślnik: parametry operacji (obiekt JSON) są pierwszym wierszem standardowego wejścia")
    szczegoly = polecenia.add_parser("zadania-szczegoly", help="historia przebiegów i dziennik zadania zaplanowanego (JSON z polem zadanie)")
    szczegoly.add_argument("parametry", help="parametry jako obiekt JSON: {\"zadanie\": \"nazwa.timer\"}")
    odczyt = polecenia.add_parser("zarzadzanie-odczyt", help="odczyt obszaru zarządzania serwerem (JSON z polami odczyt i parametry)")
    odczyt.add_argument("parametry", choices=("-",), help="myślnik: zlecenie (obiekt JSON z polami odczyt i parametry) jest pierwszym wierszem standardowego wejścia")
    aktualizuj = polecenia.add_parser("aktualizuj", help="zadanie aktualizacji systemu uruchamiane przez usługę (sprawdzenie listy albo instalacja)")
    aktualizuj.add_argument("rodzaj", choices=aktualizacje.RODZAJE_ZADAN)
    odwiedziny = polecenia.add_parser("odwiedziny", help="zestawienie z bazy odwiedzin tego serwera (JSON z parametrami; wynik JSON na stdout)")
    odwiedziny.add_argument("zestawienie", choices=("witryny", "przeglad", "wizyty", "wizyta", "teraz"))
    odwiedziny.add_argument("parametry", choices=("-",), help="myślnik: parametry zestawienia (obiekt JSON) są pierwszym wierszem standardowego wejścia")
    sales = polecenia.add_parser("sales", help="zestawienie sprzedaży ze Stripe na serwerze z kluczem (JSON z parametrami; wynik JSON na stdout)")
    sales.add_argument("zestawienie", choices=("overview", "transactions", "subscriptions", "state", "ekancelaria"))
    sales.add_argument("parametry", choices=("-",), help="myślnik: parametry zestawienia (obiekt JSON) są pierwszym wierszem standardowego wejścia")
    komputer = polecenia.add_parser("danaco-official-access", help="ProxyCommand połączenia z komputerem właściciela: sprawdza pc-access.tsv, potem uruchamia trasę z modelu dostępów")
    komputer.add_argument("host")
    komputer.add_argument("port")
    asystent = polecenia.add_parser("asystent", help="proces asystenta AI (Claude Code na koncie właściciela); uruchamia go usługa przez systemd-run")
    asystent.add_argument("parametry", choices=("-",), help="myślnik: parametry są pierwszym wierszem standardowego wejścia, token drugim")
    verifier_token.add_parser(polecenia)
    return parser


POLECENIA = {
    "serve": polecenie_usluga,
    "usluga": polecenie_usluga,
    "stan": polecenie_stan,
    "strona": polecenie_strona,
    "wykonaj-podpisane": polecenie_wykonaj_podpisane,
    "sprawdz": polecenie_sprawdz,
    "code-cli-sessions-dry-run": polecenie_code_cli_sessions_dry_run,
    "pliki": polecenie_pliki,
    "poczta": polecenie_poczta,
    "zadania-szczegoly": polecenie_zadania_szczegoly,
    "zarzadzanie-odczyt": polecenie_zarzadzanie_odczyt,
    "aktualizuj": polecenie_aktualizuj,
    "odwiedziny": polecenie_odwiedziny,
    "sales": polecenie_sales,
    "koszty": polecenie_koszty,
    "danaco-official-access": polecenie_danaco_official_access,
    "verifier-token": polecenie_verifier_token,
}


def main(argv: list[str] | None = None) -> int:
    argumenty = zbuduj_parser().parse_args(argv)
    if argumenty.polecenie == "asystent":
        # Proces asystenta nie wczytuje ustawień usługi i nie ma wglądu w katalog z tokenami.
        return asystent_proces.main()
    if argumenty.polecenie == "danaco-official-access":
        # Pomocnik połączenia z komputerem działa na kontach bez roota, które nie czytają settings.json (root 0600): dostaje tylko plik pochodny z trzema polami.
        ustawienia = _wczytaj_ustawienia(argumenty.ustawienia or SCIEZKA_DOSTEPU_KOMPUTERA, danaco_official_access_file.wczytaj)
    else:
        ustawienia = _wczytaj_ustawienia(argumenty.ustawienia or SCIEZKA_USTAWIEN)
    return POLECENIA[argumenty.polecenie](ustawienia, argumenty)


if __name__ == "__main__":
    sys.exit(main())
