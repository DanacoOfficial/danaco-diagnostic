# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
"""Składanie interfejsu z komponentów w jedną stronę.

Punkt montowania `template/index.html` zawiera wyłącznie wpisy montujące: arkusze (`<link rel="stylesheet">`), moduły ES
(`<script type="module" src>`) i kontenery komponentów (`data-komponent`). Strona musi działać jako pojedynczy plik (otwarty z dysku,
z osadzonym stanem i skrótami w polityce treści), a przeglądarka nie wczytuje modułów ES z adresów `file://`, więc moduły składa się
tu w jeden skrypt w kolejności wczytywania, jaką wyznacza specyfikacja ES: przejście w głąb po importach, wpisy w kolejności
z `index.html`. Pliki modułów są zwykłymi modułami ES (importy i eksporty), więc działają też wczytane wprost przez przeglądarkę.
"""

import re
import threading
from pathlib import Path

WZORZEC_ARKUSZA = re.compile(r'[ \t]*<link rel="stylesheet" href="([^"]+)">[ \t]*\n?')
WZORZEC_MODULU = re.compile(r'[ \t]*<script type="module" src="([^"]+)"></script>[ \t]*\n?')
WZORZEC_KONTENERA = re.compile(r'<(?P<znacznik>[a-z][a-z0-9]*)(?P<atrybuty>(?:\s[^<>]*?)?\sdata-komponent="(?P<nazwa>[a-z0-9-]+)"[^<>]*)></(?P=znacznik)>')
WZORZEC_IMPORTU = re.compile(r'^import\s+(?:\{[^}]*\}\s+from\s+)?"([^"]+)";[ \t]*\n?', re.MULTILINE)
WZORZEC_EKSPORTU = re.compile(r"^export\s+(?=(?:async\s+)?(?:function|const|let|class)\b)", re.MULTILINE)
WZORZEC_POZOSTALOSCI = re.compile(r"^(?:import|export)\b", re.MULTILINE)
WZORZEC_TEKSTU_LUB_KOMENTARZA_CSS = re.compile(r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')|/\*.*?\*/', re.DOTALL)
WZORZEC_WCIECIA_CSS = re.compile(r"^[ \t]+|[ \t]+$", re.MULTILINE)
WZORZEC_PUSTYCH_WIERSZY = re.compile(r"\n{2,}")
WZORZEC_STANU = re.compile(r'<script id="stan-poczatkowy" type="application/json">')
ZNACZNIK_STANU = '<script id="stan-poczatkowy" type="application/json">null</script>\n'
KATALOG_KOMPONENTOW = "components"
PLIKI_INTERFEJSU = {".html", ".css", ".js"}
KATALOGI_POZA_INTERFEJSEM = {"editor", "terminal", "app", "resources"}

# Pakiety na żądanie: widoki, które strona pobiera dopiero po wejściu na ich trasę (poza stroną główną, by strona główna mieściła się w budżecie bajtów).
PAKIETY_NA_ZADANIE: dict[str, tuple[str, ...]] = {
    "narzedzia": ("components/config-releases/config-releases.js", "components/config-costs/config-costs.js", "components/config-orders/config-orders.js",
                   "components/config-accounts/config-accounts.js", "components/config-accesses/config-accesses.js", "components/visits/visits.js"),
    "hooki": ("components/config-hooks/config-hooks.js",),
    # Obszary serwera ładowane po wejściu na nie: Danaco Too, Centrum napraw, Połączenia, Uwierzytelnienia, Automatyzacje, Zapora, Konta oraz Agenci i konta modelu
    # (odczyt, ocena kafla i ładowanie zostają w programie głównym, w plikach *-loading.js).
    "obszary": ("components/danaco-too/danaco-too.js", "components/repair-center/repair-center.js", "components/repair-queue/repair-queue.js", "components/connections/connections.js",
                "components/credentials/credentials.js", "components/automations/automations.js",
                "components/firewall/firewall.js", "components/accounts/accounts.js", "components/model-agents/model-agents.js",
                # Widoki Alarmy, Dostęp, Dzienniki, Kosz, Kopie i Historia napraw na wspólnych klockach (ocena kafla i odczyty zostają w programie głównym).
                "components/alerts/alarms-view.js", "components/access/access-view.js", "components/logs/logs-view.js", "components/trash/trash-view.js",
                "components/backups/backups-view.js", "components/repair-history/repair-history-view.js",
                # Listy obszarów na wspólnych klockach (usługi, kontenery, procesy, zadania, maszyny, aktualizacje, dyski, pamięć, procesor, sieć, sesje).
                "components/services/services-view.js", "components/containers/containers-view.js", "components/processes/processes-view.js", "components/processor/cpu-view.js", "components/memory/memory-view.js", "components/tasks/tasks-view.js", "components/vms/vms-view.js", "components/updates/updates-view.js", "components/disks/disks-view.js", "components/network/network-view.js", "components/code-cli-sessions/sessions-view.js"),
    # Danaco Config: widoki zakładek, miejsca i edycji ze wszystkimi komponentami `config-*` (ładowane po wejściu na trasę `#/danaco-config…`).
    "config": (
        "components/config-tab/config-tab.js", "components/config-profile/config-profile.js", "components/config-editing/config-editing.js",
        "components/config-launches/config-launches.js", "components/config-alerts/config-alerts.js", "components/config-report/config-report.js",
        "components/config-versions/config-versions.js", "components/config-changes/config-changes.js", "components/config-code-cli/config-code-cli.js",
        "components/config-resource-preview/config-resource-preview.js", "components/config-system-prompt/config-system-prompt.js", "components/config-layer-blocks/config-layer-blocks.js", "components/config-mcp/config-mcp.js",
        "components/config-subagents/config-subagents.js", "components/config-danaco-variables/config-danaco-variables.js", "components/config-managed-settings/config-managed-settings.js", "components/config-new-profile/config-new-profile.js",
        "components/config-resources-history/config-resources-history.js", "components/config-publication/config-publication.js", "components/config-resources/config-resources.js",
    ),
    # Karta „Drukarka” (trasa `#/drukarka…`): widoki, klient API `/api/printer/…` i model danych drukarki.
    "printer": ("components/printer/printer.js",),
    # Strony „Projekty” (`#/projekty…`) i „Repozytoria” (`#/repozytoria…`): widoki, modele, klient API `/api/projects…` i `/api/repositories…`.
    "projects": ("components/projects/projects.js", "components/repositories/repositories.js"),
    # Historia czynności (trasa `#/historia-czynnosci`): lista czynności obu serwerów z filtrami, szczegółami i eksportem CSV.
    "activity-log": ("components/activity-log/activity-log.js",),
    # Strony „Tunel SSH” (`#/serwer/<serwer>/tunel`) i „Terminale” (`#/terminale`): widoki, klient API `/api/connectivity/…` i model danych.
    "connectivity": ("components/connectivity/connectivity.js",),
    # Witryny i ruch: platformy firmy i usługi firmy (trasy `#/platformy`, `#/platformy/:id`, `#/uslugi-firmy`), strony i usługi (`#/strony`, `#/strony/:id`) oraz obszar serwera „Witryny Caddy”:
    # listy, szczegóły, model widoków i pobieranie danych API.
    "platforms": ("components/platforms/platforms.js", "components/pages/pages-view.js", "components/sites/sites-view.js"),
    # Strona „Skaner” (trasa `#/skaner`): możliwości skanera, formularz skanu, postęp zadania, lista skanów z podglądem i magazyn skanów.
    "scanner": ("components/scanner/scanner.js",),
    # Obszar serwera „Historia logowań” (trasa `#/serwer/<serwer>/logowania`): widok, model danych i arkusz stylów komponentu `login-history`.
    "login-history": ("components/login-history/login-history.js",),
    # Strona „Git” (trasy `#/git` i `#/git/<serwer>.<klon>`): lista klonów, kolejka zatwierdzania, różnice, historia, gałęzie i porównanie.
    "git": ("components/git/git.js",),
    # Strona „Sesje” (`#/sesje…`): zbiorczy widok sesji Code CLI i podagentów obu serwerów (lista, drzewo, szczegóły, działania zbiorcze).
    "sessions": ("components/sessions/sessions.js",),
    # Strony szczegółów (proces, usługa, kontener, maszyna, sesja, alarm, grupa pamięci: `#/serwer/<serwer>/<obszar>/<id>`), panel szczegółów obok list (`?panel=`) i działania zbiorcze
    # na alarmach Pulpitu (zatwierdzenie napraw, wyciszenie jednym oknem); pomoce wspólne z innymi widokami zostają w programie głównym (`components/details/details.js`).
    "szczegoly": ("components/details/details-views.js", "components/dashboard/dashboard-actions.js"),
    # Przyciski „Przygotuj naprawę” w karcie alarmu (kopia Veeam, zombie, dysk i kosz, zapis na dysk, pamięć, wdrożenie konfiguracji); ładowane przy pierwszym takim alarmie.
    "repairs": ("components/repair-actions/repair-actions.js",),
    # Eksplorator plików (trasa `#/serwer/<serwer>/pliki/<ścieżka>`): pasek akcji, tabela z filtrami, Właściwości w panelu szczegółów i czynności w oknach potwierdzeń;
    # żądania do usługi i lista katalogu zostają w programie głównym (`components/explorer/explorer.js`).
    "files": ("components/explorer/explorer-view.js",),
    # Edytor plików (trasa `#/serwer/<serwer>/edycja/<ścieżka>`): karty plików, podgląd różnic przed zapisem, zapis z potwierdzeniem, formatowanie.
    "file-editor": ("components/file-editor/file-editor.js",),
    # Repozytorium plików (trasa `#/pliki-wspolne`): katalogi wspólne, szukanie po nazwie i treści, ulubione, wysyłanie z limitem.
    "shared-files": ("components/shared-files/shared-files.js",),
    # Poczta (trasy `#/poczta…`): widoki domen, kont i skrzynek; przycisk „Kopiuj” i adres Poczty zostają w programie głównym (używa ich widok sesji i historia napraw).
    "poczta": ("components/mail/mail.js",),
    # Repozytorium konfiguracji (trasa `#/serwer/<serwer>/konfiguracja…`): drzewo plików, plik z różnicami i edycją, historia i wdrożenia.
    "konfiguracja": ("components/configuration-repository/configuration-repository.js",),
    # Widok przykładowy wspólnych klocków widoków (trasa `#/wzorce`): pokazuje klocki w użyciu; poza stroną główną, bo służy do przeglądu i testów.
    "examples": ("components/view-examples/view-examples.js",),
    # Terminal (trasa `#/serwer/<serwer>/terminal`): widok z samouczkiem poleceń; moduł xterm i sesje zostają w programie głównym (`components/terminal`).
    "terminal": ("components/tutorial/tutorial.js",),
    # Strona Przywracanie (`#/przywracanie`) i bloki obszaru Kopie zapasowe: oś czasu, przeglądanie, szukanie, przywracanie.
    "backup-restore": ("components/backup-restore/backup-restore.js",),
    # Profil właściciela (trasa `#/profil`): konto (wygląd, hasło, adres e-mail), urządzenia do logowania i sesje, sekcja „Telefon i powiadomienia”; wielkość tekstu (`appearance.js`)
    # i logika powiadomień przeglądarki (`phone.js`) zostają w programie głównym.
    "profile": ("components/profile/profile.js",),
    # Dodawanie serwera (trasa `#/dodaj-serwer`): formularz, postęp kroków i klucz publiczny; warunek zmian i akcje strony serwera zostają w programie głównym (`server-addition.js`).
    "server-add": ("components/server-addition/server-add.js",),
    # Strona „Przeglądarka” (trasa `#/przegladarka…`): lista projektów i kandydatów, podgląd w ramce przez proxy, zrzut, porównanie; klient API `/api/przegladarka/…`.
    "preview-browser": ("components/preview-browser/preview-browser.js",),
    # Strony „Sprzedaż” (`#/sprzedaz…`) i „Analityka” (`#/analityka`): widoki, klient API `/api/sprzedaz/…` i model danych sprzedaży.
    "sales": ("components/sales/sales.js",),
    # Strona „Chmura” (trasy `#/chmura…`): widoki OVH, Cloudflare, Hugging Face S3 i magazynów, klient API `/api/cloud/…` i model danych.
    "cloud": ("components/cloud/cloud.js",),
}
WZORZEC_IMPORTU_NAZWANEGO = re.compile(r'^import\s+\{([^}]*)\}\s+from\s+"([^"]+)";', re.MULTILINE)
WZORZEC_NAZWY_EKSPORTU = re.compile(r"^export\s+(?:async\s+)?(?:function\*?|const|let|class)\s+([A-Za-z_$][\w$]*)", re.MULTILINE)

_pamiec: dict[Path, tuple[tuple[tuple[str, int, int], ...], str]] = {}
_pamiec_pakietow: dict[tuple[Path, str], tuple[tuple[tuple[str, int, int], ...], str]] = {}
_pamiec_arkuszy_pakietow: dict[tuple[Path, str], tuple[tuple[tuple[str, int, int], ...], str]] = {}
_pamiec_podzialu_arkuszy: dict[Path, tuple[tuple[tuple[str, int, int], ...], dict[str, list[Path]]]] = {}
# Program główny i podział arkuszy na pakiety zależą od wszystkich plików interfejsu, a nie od jednego pakietu: liczone raz na zmianę któregoś z plików.
_pamiec_programu_glownego: dict[tuple[Path, tuple[str, ...]], tuple[tuple[tuple[str, int, int], ...], tuple[str, list[Path]]]] = {}
# Składanie jest drogie (setki milisekund do kilku sekund przy zimnej pamięci), a pierwsze żądania strony przychodzą równolegle: bez blokady każdy wątek
# liczyłby to samo od początku, dzieląc procesor, i pierwsza strona usługi nie byłaby gotowa przez minutę. Wątek, który zdążył pierwszy, zapisuje wynik w pamięci
# podręcznej, a pozostałe po zdobyciu blokady czytają go bez liczenia.
_blokada_skladania = threading.RLock()


def _wewnatrz(korzen: Path, sciezka: Path) -> Path:
    rozwiazana = sciezka.resolve()
    if not rozwiazana.is_relative_to(korzen):
        raise ValueError(f"Szablon strony jest uszkodzony: ścieżka {sciezka} wychodzi poza katalog szablonu.")
    return rozwiazana


def _czytaj_rozwiazany(korzen: Path, rozwiazana: Path) -> str:
    """Treść pliku o ścieżce już sprawdzonej przez `_wewnatrz` (bez ponownego rozwiązywania ścieżki)."""
    try:
        return rozwiazana.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ValueError(f"Szablon strony jest uszkodzony: brak pliku {rozwiazana.relative_to(korzen)}.") from None


def _czytaj(korzen: Path, sciezka: Path) -> str:
    return _czytaj_rozwiazany(korzen, _wewnatrz(korzen, sciezka))


def zwez_css(css: str) -> str:
    """Arkusz bez komentarzy, wcięć i pustych wierszy: strona jest jednym plikiem, więc każdy bajt arkuszy komponentów liczy się do jej rozmiaru.

    Teksty w cudzysłowach (np. `content: "/*"`) zostają bez zmian."""
    bez_komentarzy = WZORZEC_TEKSTU_LUB_KOMENTARZA_CSS.sub(lambda m: m.group(1) or "", css)
    return WZORZEC_PUSTYCH_WIERSZY.sub("\n", WZORZEC_WCIECIA_CSS.sub("", bez_komentarzy)).strip("\n")


def zloz_modul_es(korzen: Path, wejscia: list[Path], pominiete: frozenset[Path] = frozenset(), wypisane: list[Path] | None = None) -> str:
    """Treść modułów ES złożona w jeden skrypt: moduły w kolejności wczytywania, bez importów i słów `export`.

    `pominiete` to moduły, które są już w innym skrypcie (nie trafiają do wyniku i nie są przeglądane w głąb); `wypisane` dostaje moduły wpisane do wyniku w kolejności."""
    zlozone: list[str] = []
    stan: dict[Path, str] = {}
    # Ten sam moduł jest importowany z wielu miejsc: ścieżka jest rozwiązywana (system plików) raz na wywołanie, nie przy każdym imporcie.
    rozwiazane: dict[Path, Path] = {}

    def odwiedz(plik: Path) -> None:
        wejsciowy = plik
        plik = rozwiazane.get(wejsciowy)
        if plik is None:
            plik = rozwiazane[wejsciowy] = _wewnatrz(korzen, wejsciowy)
        if plik in stan:
            return
        stan[plik] = "w toku"
        if plik in pominiete:
            stan[plik] = "gotowy"
            return
        tekst = _czytaj_rozwiazany(korzen, plik)
        for import_ in WZORZEC_IMPORTU.finditer(tekst):
            odwiedz(plik.parent / import_.group(1))
        tekst = WZORZEC_EKSPORTU.sub("", WZORZEC_IMPORTU.sub("", tekst))
        reszta = WZORZEC_POZOSTALOSCI.search(tekst)
        if reszta:
            wiersz = tekst.count("\n", 0, reszta.start()) + 1
            raise ValueError(f"Szablon strony jest uszkodzony: nieobsługiwany import lub eksport w {plik.relative_to(korzen)}, wiersz {wiersz}.")
        stan[plik] = "gotowy"
        zlozone.append(tekst.strip("\n"))
        if wypisane is not None:
            wypisane.append(plik)

    for wejscie in wejscia:
        odwiedz(wejscie)
    return "\n\n".join(zlozone)


def _zloz_glowny_program(korzen: Path, moduly: list[str]) -> tuple[str, list[Path]]:
    """Program główny: moduły z `index.html` oraz moduły wspólne pakietów (każdy moduł ma dokładnie jedną kopię, więc jego stan jest jeden).

    Moduł, który weszłoby do dwóch pakietów na żądanie, zostaje w programie głównym: pakiety zbudowane osobno powielałyby jego dane i stan.
    Wynik zależy od wszystkich plików interfejsu i jest pamiętany do zmiany któregoś z nich (wywołują go złożenie strony, każdego pakietu i każdego arkusza
    pakietu, więc bez pamięci strona z kilkudziesięcioma pakietami składałaby program główny kilkadziesiąt razy). Lista modułów jest tylko do odczytu."""
    odciski = _odciski(korzen)
    klucz = (korzen, tuple(moduly))
    with _blokada_skladania:
        wpis = _pamiec_programu_glownego.get(klucz)
        if wpis is not None and wpis[0] == odciski:
            return wpis[1]
        wynik = _zloz_glowny_program_od_zera(korzen, moduly)
        _pamiec_programu_glownego[klucz] = (odciski, wynik)
        return wynik


def _zloz_glowny_program_od_zera(korzen: Path, moduly: list[str]) -> tuple[str, list[Path]]:
    wejscia = [korzen / m for m in moduly]
    while True:
        wypisane: list[Path] = []
        program = zloz_modul_es(korzen, wejscia, wypisane=wypisane)
        liczniki: dict[Path, int] = {}
        for nazwa in PAKIETY_NA_ZADANIE:
            zloz_modul_es(korzen, _wejscia_pakietu(korzen, nazwa), pominiete=frozenset(wypisane), wypisane=(w := []))
            for plik in w:
                liczniki[plik] = liczniki.get(plik, 0) + 1
        wspolne = [plik for plik, ile in liczniki.items() if ile > 1]
        if not wspolne:
            return program, wypisane
        wejscia = wejscia + wspolne


def _importy_nazwane(korzen: Path, plik: Path) -> list[tuple[list[str], Path]]:
    """Importy nazwane modułu: (nazwy, moduł źródłowy); `as` w importach pakietów nie jest obsługiwane."""
    wynik = []
    for trafienie in WZORZEC_IMPORTU_NAZWANEGO.finditer(_czytaj(korzen, plik)):
        nazwy = [n.strip() for n in trafienie.group(1).split(",") if n.strip()]
        if any(" as " in n for n in nazwy):
            raise ValueError(f"Szablon strony jest uszkodzony: import z aliasem w pakiecie na żądanie ({plik.relative_to(korzen)}).")
        wynik.append((nazwy, _wewnatrz(korzen, plik.parent / trafienie.group(2))))
    return wynik


def _wejscia_pakietu(korzen: Path, nazwa: str) -> list[Path]:
    return [korzen / sciezka for sciezka in PAKIETY_NA_ZADANIE[nazwa] if (korzen / sciezka).is_file()]


def _symbole_pakietu(korzen: Path, nazwa: str, glowne: set[Path]) -> tuple[list[str], list[Path]]:
    """Nazwy z programu głównego, których potrzebuje pakiet (importy jego modułów z modułów programu), i moduły wchodzące do pakietu."""
    wypisane: list[Path] = []
    zloz_modul_es(korzen, _wejscia_pakietu(korzen, nazwa), pominiete=frozenset(glowne), wypisane=wypisane)
    symbole: list[str] = []
    for plik in wypisane:
        for nazwy, zrodlo in _importy_nazwane(korzen, plik):
            if zrodlo in glowne:
                symbole += [n for n in nazwy if n not in symbole]
    return symbole, wypisane


def _tekst_pakietu(korzen: Path, nazwa: str, glowne: set[Path]) -> str:
    symbole, wypisane = _symbole_pakietu(korzen, nazwa, glowne)
    kod = zloz_modul_es(korzen, _wejscia_pakietu(korzen, nazwa), pominiete=frozenset(glowne))
    wejscia = set(_wejscia_pakietu(korzen, nazwa))
    wyeksportowane = [n for plik in wypisane if plik in wejscia for n in WZORZEC_NAZWY_EKSPORTU.findall(_czytaj(korzen, plik))]
    przypisanie = "const { " + ", ".join(symbole) + " } = S;\n\n" if symbole else ""
    return (f'(globalThis.DanacoPakiety = globalThis.DanacoPakiety || {{}})["{nazwa}"] = function (S) {{\n"use strict";\n\n{przypisanie}{kod}\n\n'
            f'return {{ {", ".join(wyeksportowane)} }};\n}};\n')


def _arkusze_pakietow(korzen: Path, arkusze: list[str], glowne: list[Path]) -> dict[str, list[Path]]:
    """Arkusze komponentów, których moduły są tylko w pakiecie na żądanie: nie wchodzą do strony głównej, strona wstawia je przy ładowaniu pakietu.

    Arkusz `components/<nazwa>/<nazwa>.css` należy do pakietu, gdy katalog komponentu ma moduł w tym pakiecie i żadnego w programie głównym;
    arkusze katalogów współdzielonych (program główny albo dwa pakiety) zostają w stronie."""
    katalogi_glowne = {plik.parent for plik in glowne}
    katalogi_pakietow: dict[Path, set[str]] = {}
    for nazwa in PAKIETY_NA_ZADANIE:
        for plik in _symbole_pakietu(korzen, nazwa, set(glowne))[1]:
            katalogi_pakietow.setdefault(plik.parent, set()).add(nazwa)
    wynik: dict[str, list[Path]] = {nazwa: [] for nazwa in PAKIETY_NA_ZADANIE}
    for arkusz in arkusze:
        katalog = _wewnatrz(korzen, korzen / arkusz).parent
        pakiety = katalogi_pakietow.get(katalog, set())
        if katalog.parent == korzen / KATALOG_KOMPONENTOW and len(pakiety) == 1 and katalog not in katalogi_glowne:
            wynik[next(iter(pakiety))].append(korzen / arkusz)
    return wynik


def _fragment_komponentu(korzen: Path, nazwa: str) -> str | None:
    plik = korzen / KATALOG_KOMPONENTOW / nazwa / f"{nazwa}.html"
    return _czytaj(korzen, plik).rstrip("\n") if plik.is_file() else None


def _wypelnij_kontenery(tekst: str, korzen: Path) -> str:
    """Wstawia do każdego kontenera `data-komponent` stałe znaczniki komponentu z `components/<nazwa>/<nazwa>.html`."""
    def zamien(m: re.Match) -> str:
        fragment = _fragment_komponentu(korzen, m.group("nazwa"))
        if fragment is None:
            return m.group(0)
        return f"<{m.group('znacznik')}{m.group('atrybuty')}>{fragment}</{m.group('znacznik')}>"
    return WZORZEC_KONTENERA.sub(zamien, tekst)


def _zloz(index: Path) -> str:
    korzen = index.parent.resolve()
    tekst = index.read_text(encoding="utf-8")
    arkusze = WZORZEC_ARKUSZA.findall(tekst)
    moduly = WZORZEC_MODULU.findall(tekst)
    if not arkusze and not moduly and "data-komponent=" not in tekst:
        return tekst
    program, wypisane = _zloz_glowny_program(korzen, moduly) if moduly else ("", [])
    if arkusze:
        # Arkusze komponentów pakietów na żądanie idą z pakietem (budżet bajtów strony), nie do strony głównej.
        poza_strona = {a for lista in _podzial_arkuszy(index, korzen, _odciski(korzen)).values() for a in lista} if moduly else set()
        css = zwez_css("\n".join(_czytaj(korzen, korzen / a).strip("\n") for a in arkusze if _wewnatrz(korzen, korzen / a) not in poza_strona))
        pierwszy = True

        def styl(m: re.Match) -> str:
            nonlocal pierwszy
            if not pierwszy:
                return ""
            pierwszy = False
            return f"<style>\n{css}\n</style>\n"
        tekst = WZORZEC_ARKUSZA.sub(styl, tekst)
    if moduly:
        if "SYMBOLE_PAKIETOW" in program:
            # Pakiety na żądanie dostają z programu głównego tylko nazwy, których potrzebują (rejestr wypełniany po załadowaniu wszystkich modułów).
            symbole = sorted({n for nazwa in PAKIETY_NA_ZADANIE for n in _symbole_pakietu(korzen, nazwa, set(wypisane))[0]})
            if symbole:
                program += "\n\nObject.assign(SYMBOLE_PAKIETOW, { " + ", ".join(symbole) + " });"
        skrypt = f'<script id="program">\n(function () {{\n"use strict";\n\n{program}\n}})();\n</script>\n'
        if not WZORZEC_STANU.search(tekst):
            skrypt = ZNACZNIK_STANU + skrypt
        pierwszy = True

        def modul(m: re.Match) -> str:
            nonlocal pierwszy
            if not pierwszy:
                return ""
            pierwszy = False
            return skrypt
        tekst = WZORZEC_MODULU.sub(modul, tekst)
    return _wypelnij_kontenery(tekst, korzen)


def _odciski(korzen: Path) -> tuple[tuple[str, int, int], ...]:
    """Rozmiar i czas zmiany każdego pliku interfejsu (poza dołączanymi gotowymi pakietami i zasobami)."""
    wynik = []
    for plik in korzen.rglob("*"):
        if plik.suffix in PLIKI_INTERFEJSU and plik.relative_to(korzen).parts[0] not in KATALOGI_POZA_INTERFEJSEM:
            try:
                opis = plik.stat()
            except OSError:
                # Plik zniknął między wyliczeniem a odczytem (wymiana wydania): odcisk liczy się bez niego, a brak pliku zgłosi składanie.
                continue
            wynik.append((str(plik), opis.st_size, opis.st_mtime_ns))
    return tuple(sorted(wynik))


def zloz_pakiet(index: Path | str, nazwa: str) -> str:
    """Pakiet na żądanie (`PAKIETY_NA_ZADANIE`): moduły spoza programu głównego jako funkcja `S => ({…})`, która dostaje z programu głównego potrzebne nazwy
    (`SYMBOLE_PAKIETOW`). Strona pobiera go dopiero po wejściu na widok pakietu i uruchamia jako skrypt z adresu blob:; ciężar widoków, których nie otwarto,
    nie wchodzi do strony głównej. Wynik jest pamiętany do zmiany któregoś z plików interfejsu."""
    if nazwa not in PAKIETY_NA_ZADANIE:
        raise KeyError(nazwa)
    index = Path(index)
    korzen = index.parent.resolve()
    odciski = _odciski(korzen)
    wpis = _pamiec_pakietow.get((index, nazwa))
    if wpis is not None and wpis[0] == odciski:
        return wpis[1]
    with _blokada_skladania:
        wpis = _pamiec_pakietow.get((index, nazwa))
        if wpis is not None and wpis[0] == odciski:
            return wpis[1]
        moduly = WZORZEC_MODULU.findall(index.read_text(encoding="utf-8"))
        _, wypisane = _zloz_glowny_program(korzen, moduly)
        wynik = _tekst_pakietu(korzen, nazwa, set(wypisane))
        _pamiec_pakietow[(index, nazwa)] = (odciski, wynik)
        return wynik


def _podzial_arkuszy(index: Path, korzen: Path, odciski: tuple[tuple[str, int, int], ...]) -> dict[str, list[Path]]:
    """Arkusze komponentów każdego pakietu na żądanie (`_arkusze_pakietow`), liczone raz na zmianę któregoś z plików interfejsu dla wszystkich pakietów naraz:
    podział wymaga złożenia każdego pakietu, więc liczenie go osobno dla każdego pakietu kosztowałoby tyle razy więcej, ile jest pakietów."""
    with _blokada_skladania:
        wpis = _pamiec_podzialu_arkuszy.get(index)
        if wpis is not None and wpis[0] == odciski:
            return wpis[1]
        tekst = index.read_text(encoding="utf-8")
        _, wypisane = _zloz_glowny_program(korzen, WZORZEC_MODULU.findall(tekst))
        podzial = _arkusze_pakietow(korzen, WZORZEC_ARKUSZA.findall(tekst), wypisane)
        _pamiec_podzialu_arkuszy[index] = (odciski, podzial)
        return podzial


def arkusz_pakietu(index: Path | str, nazwa: str) -> str:
    """Arkusz stylów pakietu na żądanie (zwężony): style komponentów, których moduły są tylko w tym pakiecie; pusty tekst, gdy pakiet ich nie ma.

    Strona wstawia go jako element `<style>` przy ładowaniu pakietu; polityka treści strony zawiera jego skrót. Pamiętany jak pakiet."""
    if nazwa not in PAKIETY_NA_ZADANIE:
        raise KeyError(nazwa)
    index = Path(index)
    korzen = index.parent.resolve()
    odciski = _odciski(korzen)
    wpis = _pamiec_arkuszy_pakietow.get((index, nazwa))
    if wpis is not None and wpis[0] == odciski:
        return wpis[1]
    with _blokada_skladania:
        wpis = _pamiec_arkuszy_pakietow.get((index, nazwa))
        if wpis is not None and wpis[0] == odciski:
            return wpis[1]
        arkusze = _podzial_arkuszy(index, korzen, odciski)[nazwa]
        wynik = zwez_css("\n".join(_czytaj(korzen, a).strip("\n") for a in arkusze)) if arkusze else ""
        _pamiec_arkuszy_pakietow[(index, nazwa)] = (odciski, wynik)
        return wynik


def zloz_szablon(index: Path | str) -> str:
    """Treść szablonu strony po złożeniu komponentów; szablon bez wpisów montujących wraca bez zmian.

    Wynik zależy od wszystkich plików interfejsu, więc jest pamiętany do zmiany któregoś z nich."""
    index = Path(index)
    odciski = _odciski(index.parent.resolve())
    wpis = _pamiec.get(index)
    if wpis is not None and wpis[0] == odciski:
        return wpis[1]
    with _blokada_skladania:
        wpis = _pamiec.get(index)
        if wpis is not None and wpis[0] == odciski:
            return wpis[1]
        wynik = _zloz(index)
        _pamiec[index] = (odciski, wynik)
        return wynik
