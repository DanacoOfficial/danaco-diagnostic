<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# app/template

## Cel
Interfejs przeglądarkowy programu zbudowany z komponentów według standardu `danaco-code-cli-config/docs/standard-interfejsu-komponenty.md`.
`index.html` jest wyłącznie punktem montowania: metadane strony, wpisy `<link rel="stylesheet">` (warstwy ogólne, potem komponenty), kontenery
`data-komponent` i wpisy `<script type="module">`. Każdy panel, okno, pasek i widok ma katalog `components/<nazwa>/` z arkuszem
`<nazwa>.css`, modułem `<nazwa>.js` (gdy ma własną logikę), opisem i — gdy ma stałe znaczniki — fragmentem `<nazwa>.html`; wszystkie klasy
komponentu zaczynają się od `<nazwa>-`. Generator (`danaco_diagnostic/interface_assembly.py`, wywoływany przez `danaco_diagnostic/page.py`)
składa arkusze w jeden `<style>`, moduły ES w jeden skrypt w kolejności wczytywania, a fragmenty `.html` wstawia do kontenerów; potem
`page.py` dodaje bieżący stan obu serwerów oraz kroje i obrazy z `resources/` (jako adresy `data:`). Wynik jest jednym plikiem, który
otwiera się z dysku i działa bez serwera, a polityka treści zna skróty SHA-256 jego jedynego `<style>` i skryptu.

## Układ
- Kolejność arkuszy w `index.html` ma znaczenie: warstwy `style/theme.css`, `style/base.css`, `style/layout.css`, a po nich komponenty. Reguły
  komponentów leżą w warstwie `@layer aplikacja`; o wygranej decyduje specyficzność, a przy równej — kolejność wpisów. Komponent rozszerzający
  element podstawowy musi stać w `index.html` po nim.
  Obecna kolejność odtwarza kolejność reguł dawnego, jednoplikowego arkusza (zrzuty ekranu są z nim identyczne piksel po pikselu).
- Zmiana wyglądu cudzego elementu odbywa się przez zmienne CSS, nie przez reguły na cudzych klasach: `--przycisk-wyrownanie`, `--przycisk-szerokosc`,
  `--przycisk-wysokosc-min`, `--plakietka-*`, `--miernik-*`, `--zawijanie-etykiet` (komponent-gospodarz ustawia zmienną, komponent-właściciel ją czyta).
- Klasy modyfikatorów mają przedrostek komponentu (`plakietka-krytyczne`, `alarm-ostrzezenie`, `tabela-problem`); klasa bez przedrostka jest
  dozwolona tylko w warstwach ogólnych (`k-*`, `mono`, `ikona`, `tylko-czytnik` i podobne).
- Nowy panel: katalog `components/<nazwa>/` z plikami i `README.md`, wpis `<link>` (po komponentach, które rozszerza), kontener `data-komponent` albo
  wpis `<script type="module">`. Kontenerem nie może być element bez znacznika zamykającego (`<input>`): pole owija się w `<div data-komponent>`.
- Moduły wspólne dla wielu komponentów leżą w `common/`; ostatnim wpisem montującym jest `common/launch.js`.
- Nawigacja i szkielet strony: jedno źródło tras to `common/route-registry.js` (nowa strona = wpis w rejestrze: adres, tytuł, rodzic, zakładka, grupa, karty, opis do 50 znaków; skrót literowy tylko dla najczęstszych stron); z niego powstają pasek
  dziesięciu zakładek (`components/header`), pełna mapa menu w 5 równych kolumnach (`components/navigation-panel`, układ `MENU_LAYOUT`), okruszki, „Wstecz”, paleta i okno skrótów. Każdy widok składa `zlozWidok` w jednym szkielecie (Wstecz, okruszki, świeżość ze ⟳, akcja główna i „Więcej ▾”, karty w adresie). Klocki szkieletu (`freshness`,
  `action-menu`, `page-tabs`, `page-header`) muszą być w programie głównym, nie w pakietach na żądanie (arkusze pakietów idą z pakietem). Stan widoku trafia do adresu tylko po „?”; adresy istniejące są niezmienne.
  Progi responsywne: tokeny `--prog-telefon/-maly/-tablet/-komputer/-szeroki` (400/600/820/1200/1560 px).
- Wspólne klocki widoków (`resource-state`, `confirm`, `form`, `form-actions`, `section`, `fact-list`, `tile-group`, `data-table`, `filter-list`, `detail-panel`, karty `page-tabs`) są w programie głównym; ich opis i interfejs: `common/README.md`
  (rozdział „Klocki widoków”), przykłady użycia: widok `#/wzorce` (komponent `view-examples`, pakiet „examples”). Widoki dostępne tylko z połączeniem (Poczta, Repozytorium konfiguracji, Zapora, Konta, Agenci) idą w pakietach na żądanie — nowy klocek trafia do programu głównego, nie do pakietu.
- Walidator interfejsu (program `danaco-interface-guard`) sprawdza arkusze i punkt montowania; narzędzie wydań `danaco-diagnostic-release wydaj` uruchamia go
  przed testami (`wydanie <korzeń drzewa> <commit z produkcji>`), a naruszenie blokuje wydanie.

## Kto korzysta
`danaco_diagnostic/interface_assembly.py` i `danaco_diagnostic/page.py` (co 60 s i na żądanie `GET /`), testy strony i testy przeglądarkowe,
narzędzie zrzutów ekranu `tests/screenshots.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `index.html` | punkt montowania: metadane, wpisy arkuszy i modułów, kontenery `data-komponent`; miejsce na osadzony stan (`<script id="stan-poczatkowy" type="application/json">`) i odwołania `zasob:<plik>` powstają przy składaniu | danaco-official | tak |
| `style/` | warstwy ogólne: motyw (zmienne), podstawa, układ (opis: `style/README.md`) | danaco-official | tak |
| `components/` | komponenty interfejsu, po jednym katalogu na panel, okno, pasek lub widok (opis: `components/README.md`) | danaco-official | tak |
| `common/` | moduły ES wspólne dla komponentów, bez własnego arkusza (opis: `common/README.md`) | danaco-official | tak |
| `resources/` | kroje pisma z licencjami i obrazy strony (opis: `resources/README.md`) | danaco-official | tak |
| `app/` | manifest, service worker i ikony aplikacji instalowanej na telefonie i komputerze (opis: `app/README.md`) | danaco-official | tak |
| `editor/` | pakiet edytora kodu (CodeMirror 6) podawany pod `/edytor.js`, jego źródło i licencje (opis: `editor/README.md`) | danaco-official | tak |
| `terminal/` | pakiet terminala w przeglądarce (xterm.js 6.0.0) podawany pod `/terminal.js`, jego źródło i licencje (opis: `terminal/README.md`) | danaco-official | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Komponent niepotrzebny usuwa się razem z jego wpisami w `index.html`.
