# app/szablon

## Cel
Interfejs przeglądarkowy programu zbudowany z komponentów według standardu `danaco-code-cli-config/docs/standard-interfejsu-komponenty.md`.
`index.html` jest wyłącznie punktem montowania: metadane strony, kontenery `data-komponent` oraz dwa bloki generowane z `manifest.json`
(wpisy `<link rel="stylesheet">` i `<script type="module">` między znacznikami `<!-- arkusze … -->` i `<!-- moduly … -->`). Źródłem kolejności
arkuszy, modułów i kontenerów oraz składu pakietów na żądanie jest `manifest.json` (nazwy komponentów, nie ścieżki); wpisy w `index.html`
odtwarza `python3 -m narzedzia.interfejs.generuj_index`, a test `testy/kontraktowe/test_index_z_manifestu.py` pilnuje, żeby plik równał się
wynikowi generatora. Każdy panel, okno, pasek i widok ma katalog `komponenty/<nazwa>/` z arkuszem `<nazwa>.css`, modułem `<nazwa>.js`
(gdy ma własną logikę), opisem i — gdy ma stałe znaczniki — fragmentem `<nazwa>.html`; wszystkie klasy komponentu zaczynają się od `<nazwa>-`.
Składanie (`danaco_diagnostic/interfejs/skladanie.py`, wywoływane przez `danaco_diagnostic/interfejs/strona.py`) łączy arkusze w jeden `<style>`,
moduły ES w jeden skrypt w kolejności wczytywania, a fragmenty `.html` wstawia do kontenerów; potem `strona.py` dodaje bieżący stan serwerów
oraz kroje i obrazy z `zasoby/` (jako adresy `data:`). Wynik jest jednym plikiem, który otwiera się z dysku i działa bez serwera.

## Polityka treści: skróty i `blob:`
Polityka treści wygenerowanej strony (w `<meta>` i, identycznie, w nagłówku HTTP odpowiedzi `GET /`) dopuszcza wyłącznie skrypt i styl
o skrótach SHA-256 policzonych przy generowaniu (jedyny `<style>`, skrypt programu, pakiety edytora i terminala). W szablonie stoi
`'unsafe-inline'`, które generator zastępuje skrótami. Jedynym źródłem skryptów poza skrótami jest `blob:` — potrzebny pakietom na żądanie
(`wspolne/pakiet-na-zadanie.js` pobiera kod widoków z `GET /api/pakiet` i uruchamia go jako skrypt z adresu `blob:`) oraz modułowi pomiaru
mikrofonu asystenta (AudioWorklet). Adres `blob:` tworzy wyłącznie skrypt już działający na stronie, więc wstrzyknięta treść nie zyskuje
nowej drogi do wykonania kodu; `'strict-dynamic'` zamiast `blob:` jest odłożone (decyzja D-18).

## Pakiety na żądanie
Widoki spoza strony głównej — `narzedzia` (wydania, koszty, zlecenia, konta modelu, dostępy, odwiedziny), `hooki` (karta Hooki w Danaco Config), `obszary` (Danaco Too,
Centrum napraw, Połączenia, Uwierzytelnienia, Automatyzacje) i `config` (ekran Danaco Config z kartami) — są w `manifest.json` w polu
`pakiety_na_zadanie`. Strona pobiera pakiet po wejściu na jego trasę, a usługa składa go z modułów komponentów jako funkcję `S => ({…})`,
która dostaje z programu głównego tylko nazwy, których potrzebuje (`SYMBOLE_PAKIETOW`). Moduł potrzebny dwu pakietom zostaje w programie
głównym (jedna kopia, jeden stan); pakiety trzymają stronę główną poniżej budżetu bajtów (`test_pakiety_na_zadanie.py`).

## Układ
- Kolejność arkuszy w `manifest.json` ma znaczenie: warstwy `style/motyw.css`, `style/podstawa.css`, `style/uklad.css`, a po nich komponenty. Reguły
  komponentów leżą w warstwie `@layer aplikacja`; o wygranej decyduje specyficzność, a przy równej — kolejność wpisów. Komponent rozszerzający
  element podstawowy musi stać w manifeście po nim; pary zapisane w polu `zaleznosci_kaskady` pilnuje `testy/kontraktowe/test_kolejnosc_kaskady.py`,
  a samą kolejność zamraża `testy/kontraktowe/kontrakt/kaskada.json` (zmiana kolejności = zmiana obu plików w jednym commicie).
  Obecna kolejność odtwarza kolejność reguł dawnego, jednoplikowego arkusza (zrzuty ekranu są z nim identyczne piksel po pikselu).
- Pary klas, których wygląd zależy od kolejności arkuszy: gdy dwie klasy z różnych arkuszy stoją na jednym elemencie i ustawiają tę samą właściwość inaczej,
  wygrywa arkusz późniejszy w `manifest.json`. Rozszerzanie komponentu przez komponent (`kosz` i `poczta` na `tabela-plikow`, `config-edycja` na `zakladka-config`)
  jest w `zaleznosci_kaskady`. Pozostałe zamierzone pary (13) wylicza test `testy/jednostkowe/interfejs/test_kaskada_klas.py` z arkuszy i porównuje z listą
  `testy/jednostkowe/interfejs/kaskada-pary.json`: nowa para to czerwony test, dopóki jej świadomie nie dopiszesz do listy albo nie rozstrzygniesz regułą o obu klasach
  (jak `.dziennik-zadania.blok-polecenia`, która ma własny odstęp i tło niezależnie od kolejności).

  | Para klas na jednym elemencie | Właściwości | Wygrywa (arkusz późniejszy w kaskadzie) |
  |---|---|---|
  | `.asystent-ikona` + `.przycisk-ikona` | height, width | `asystent/asystent.css` |
  | `.blok` + `.poczta-formularz` | gap | `poczta/poczta.css` |
  | `.dostepy-pole` + `.pole` | gap | `dostepy/dostepy.css` |
  | `.dyski-pomiar-nawigacja` + `.przycisk-grupa` | justify-content | `dyski/dyski.css` |
  | `.dzienniki-formularz` + `.formularz-zarzadzania` | grid-template-columns | `dzienniki/dzienniki.css` |
  | `.filtry-szukaj` + `.pole-szukaj-opakowanie` | flex, min-width | `filtry/filtry.css` |
  | `.k-etykieta` + `.naglowek-strony-skrot-tytul` | color | `naglowek-strony/naglowek-strony.css` |
  | `.naglowek-wnetrze` + `.opakowanie` | padding-inline | `naglowek/naglowek.css` |
  | `.okno` + `.ustawienia-asystenta-okno` | width | `ustawienia-asystenta/ustawienia-asystenta.css` |
  | `.okno` + `.wlasciwosci-okno` | width | `wlasciwosci/wlasciwosci.css` |
  | `.okno-fakty` + `.wlasciwosci-fakty` | gap, grid-template-columns | `wlasciwosci/wlasciwosci.css` |
  | `.opakowanie` + `.panel-nawigacji-wnetrze` | padding-inline | `panel-nawigacji/panel-nawigacji.css` |
  | `.poczta-haslo-jednorazowe` + `.pole-plikow` | min-width | `poczta/poczta.css` |

- Zmiana wyglądu cudzego elementu odbywa się przez zmienne CSS, nie przez reguły na cudzych klasach: `--przycisk-wyrownanie`, `--przycisk-szerokosc`,
  `--przycisk-wysokosc-min`, `--plakietka-*`, `--miernik-*`, `--zawijanie-etykiet` (komponent-gospodarz ustawia zmienną, komponent-właściciel ją czyta).
- Klasy modyfikatorów mają przedrostek komponentu (`plakietka-krytyczne`, `alarm-ostrzezenie`, `tabela-problem`); klasa bez przedrostka jest
  dozwolona tylko w warstwach ogólnych (`k-*`, `mono`, `ikona`, `tylko-czytnik` i podobne).
- Nowy panel: katalog `komponenty/<nazwa>/` z plikami i `README.md` (sekcja „Cel” zaczyna się jednym zdaniem, które trafia do wykazu), wpis `komponent:<nazwa>` w `arkusze` manifestu
  (po komponentach, które rozszerza) i w `moduly` albo w pakiecie na żądanie, wpis w polu `grupa`, kontener `data-komponent` w `index.html` i w `kontenery` manifestu; potem
  `python3 -m narzedzia.interfejs.generuj_index` i `python3 narzedzia/interfejs/readme_komponentow.py` (bloki „Moduły importujące” i „Publiczny interfejs” oraz wykaz grup).
  Kontenerem nie może być element bez znacznika zamykającego (`<input>`): pole owija się w `<div data-komponent>`.
- Zmiana nazwy komponentu: `python3 narzedzia/interfejs/przenies_komponent.py --z <stara> --na <nowa> --przedrostek-klas <nowa>` przenosi katalog i pliki przez `git mv` i poprawia nazwę
  w manifeście, importach, README i testach z wybranego zakresu (opis opcji: `narzedzia/interfejs/README.md`); trasy `#/…` i adresy `/api/…` pozostają bez zmian.
- Grupy komponentów: pole `grupa` w `manifest.json` przypisuje każdy komponent do jednej z 14 grup (`podstawa`, `szkielet`, `wlasciciel`, `serwery`, `obszary`, `pliki`, `terminal`,
  `asystent`, `poczta`, `strony`, `odwiedziny`, `repozytorium-konfiguracji`, `konfiguracja-code-cli`, `narzedzia`); `interfejs/manifest.py` odrzuca nieznaną grupę i komponent bez grupy.
  Katalogi leżą płasko do czasu przegrupowania (D-05), a grupy widać w `komponenty/README.md`.
- Importy interfejsu (projekt architektury D.2): moduły wspólne `stale`, `drzewo-dom`, `uzgadnianie`, `formatowanie`, `oceny`, `opisy`, `trasy` i `historia-przegladarki` nie importują
  komponentów, podstawa nie zależy od domen, szkielet od komponentów domenowych, a komponenty domenowe od siebie nawzajem. Obecne wyjątki zamraża `testy/architektura/importy-interfejsu.json`
  (zapadka: lista może tylko maleć; nowy import to czerwony `test_importy_interfejsu`). Rejestry uzupełniane przez `wspolne/uruchomienie.js` zastępują import tam, gdzie moduł wspólny
  potrzebuje funkcji komponentu.
- Blokady przeładowania: komponent z formularzem zgłasza niezapisane zmiany jednym wywołaniem `zarejestrujBlokadePrzeladowania(() => formularzMaZmiany())` (z `komponenty/nowa-wersja/nowa-wersja.js`),
  a samoczynne przeładowanie po nowej wersji programu czeka, aż zmiany znikną; komponent z programu głównego rejestruje się przy pierwszym użyciu stanu formularza, nie przy wczytaniu modułu
  (moduł leży w cyklu importów z `nowa-wersja.js`). Pilnuje tego `testy/jednostkowe/interfejs/test_blokady_przeladowania.py`.
- Moduły wspólne dla wielu komponentów leżą w `wspolne/`; ostatnim wpisem montującym jest `wspolne/uruchomienie.js`.
- Walidator interfejsu (program `danaco-straznik-interfejsu`) sprawdza arkusze i punkt montowania; narzędzie wydań `danaco-diagnostic-wydanie wydaj` uruchamia go
  przed testami (`wydanie <korzeń drzewa> <commit z produkcji>`), a naruszenie blokuje wydanie.

## Kto korzysta
`danaco_diagnostic/interfejs/skladanie.py` i `danaco_diagnostic/interfejs/strona.py` (co 60 s i na żądanie `GET /`), `danaco_diagnostic/interfejs/manifest.py`
i `narzedzia/interfejs/` (`generuj_index.py` — wpisy `index.html`, `readme_komponentow.py` — części zmienne README komponentów, `przenies_komponent.py` — zmiana nazwy komponentu),
testy strony, kontraktowe (`test_index_z_manifestu`, `test_kolejnosc_kaskady`), architektury (`test_importy_interfejsu`), jednostkowe interfejsu (`testy/jednostkowe/interfejs/`)
i przeglądarkowe, narzędzie zrzutów ekranu `testy/zrzuty_ekranu.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `index.html` | punkt montowania: metadane, kontenery `data-komponent`, bloki wpisów arkuszy i modułów generowane z `manifest.json`; miejsce na osadzony stan (`<script id="stan-poczatkowy" type="application/json">`) i odwołania `zasob:<plik>` powstają przy składaniu | administrator (bloki: generator) | tak |
| `manifest.json` | źródło kolejności arkuszy (`arkusze`), modułów (`moduly`), kontenerów (`kontenery`), składu pakietów na żądanie (`pakiety_na_zadanie`), zależności kaskady i grup komponentów (`grupa`: każdy komponent ma jedną z 14 grup); opis pól: `narzedzia/interfejs/README.md` | administrator | tak |
| `style/` | warstwy ogólne: motyw (zmienne), podstawa, układ (opis: `style/README.md`) | administrator | tak |
| `komponenty/` | komponenty interfejsu, po jednym katalogu na panel, okno, pasek lub widok; wykaz po grupach i bloki README każdego komponentu są w większości generowane (opis: `komponenty/README.md`) | administrator | tak |
| `wspolne/` | moduły ES wspólne dla komponentów, bez własnego arkusza (opis: `wspolne/README.md`) | administrator | tak |
| `zasoby/` | kroje pisma z licencjami i obrazy strony (opis: `zasoby/README.md`) | administrator | tak |
| `aplikacja/` | manifest, service worker i ikony aplikacji instalowanej na telefonie i komputerze (opis: `aplikacja/README.md`) | administrator | tak |
| `edytor/` | pakiet edytora kodu (CodeMirror 6) podawany pod `/edytor.js`, jego źródło i licencje (opis: `edytor/README.md`) | administrator | tak |
| `terminal/` | pakiet terminala w przeglądarce (xterm.js 6.0.0) podawany pod `/terminal.js`, jego źródło i licencje (opis: `terminal/README.md`) | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Komponent niepotrzebny usuwa się razem z jego wpisami w `manifest.json` (i kontenerem w `index.html`),
po czym uruchamia się generator wpisów.
