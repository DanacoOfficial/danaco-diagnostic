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
Widoki spoza strony głównej — `narzedzia` (wydania, koszty, zlecenia, konta modelu, dostępy, odwiedziny), `hooki`, `obszary` (Danaco Too,
Centrum napraw, Połączenia, Uwierzytelnienia, Automatyzacje) i `config` (zakładka Danaco Config) — są w `manifest.json` w polu
`pakiety_na_zadanie`. Strona pobiera pakiet po wejściu na jego trasę, a usługa składa go z modułów komponentów jako funkcję `S => ({…})`,
która dostaje z programu głównego tylko nazwy, których potrzebuje (`SYMBOLE_PAKIETOW`). Moduł potrzebny dwu pakietom zostaje w programie
głównym (jedna kopia, jeden stan); pakiety trzymają stronę główną poniżej budżetu bajtów (`test_pakiety_na_zadanie.py`).

## Układ
- Kolejność arkuszy w `manifest.json` ma znaczenie: warstwy `style/motyw.css`, `style/podstawa.css`, `style/uklad.css`, a po nich komponenty. Reguły
  komponentów leżą w warstwie `@layer aplikacja`; o wygranej decyduje specyficzność, a przy równej — kolejność wpisów. Komponent rozszerzający
  element podstawowy musi stać w manifeście po nim; pary zapisane w polu `zaleznosci_kaskady` pilnuje `testy/kontraktowe/test_kolejnosc_kaskady.py`,
  a samą kolejność zamraża `testy/kontraktowe/kontrakt/kaskada.json` (zmiana kolejności = zmiana obu plików w jednym commicie).
  Obecna kolejność odtwarza kolejność reguł dawnego, jednoplikowego arkusza (zrzuty ekranu są z nim identyczne piksel po pikselu).
- Zamierzone pary kaskady (klasy występujące razem na jednym elemencie, gdzie o wyniku decyduje kolejność arkuszy; wykaz z audytu A07-02):
  `kosz-tabela` na `tabela-plikow`, `poczta-kol-nazwa` na `tabela-plikow-kol-nazwa`, `config-edycja` na `zakladka-config` (te trzy są w `zaleznosci_kaskady`),
  `.naglowek-wnetrze` na `.opakowanie` (padding-inline), `.panel-nawigacji-wnetrze` na `.opakowanie` (padding-inline), `.pole-szukaj-opakowanie` na `.filtry-szukaj`
  (flex, min-width), `.naglowek-strony-skrot-tytul` na `.k-etykieta` (color), `.wlasciwosci-okno` i `.ustawienia-asystenta-okno` na `.okno` (width),
  `.wlasciwosci-fakty` na `.okno-fakty` (gap, grid-template-columns), `.przycisk-ikona` na `.asystent-ikona` (width, height), `.poczta-formularz` na `.blok` (gap),
  `.pole` na `.config-dostepy-pole` (gap), `.przycisk-grupa` na `.dyski-pomiar-nawigacja` (justify-content), `.formularz-zarzadzania` na `.dzienniki-formularz`
  (grid-template-columns), `.pole-plikow` na `.poczta-haslo-jednorazowe` (min-width). Para `.blok-polecenia` na `.dziennik-zadania` jest niezamierzona
  (blok dziennika traci własny odstęp i tło) — poprawia ją właściciel komponentów (W09) własną specyficznością reguły. Nowa para wymaga wpisu tutaj
  i w `zaleznosci_kaskady`.
- Zmiana wyglądu cudzego elementu odbywa się przez zmienne CSS, nie przez reguły na cudzych klasach: `--przycisk-wyrownanie`, `--przycisk-szerokosc`,
  `--przycisk-wysokosc-min`, `--plakietka-*`, `--miernik-*`, `--zawijanie-etykiet` (komponent-gospodarz ustawia zmienną, komponent-właściciel ją czyta).
- Klasy modyfikatorów mają przedrostek komponentu (`plakietka-krytyczne`, `alarm-ostrzezenie`, `tabela-problem`); klasa bez przedrostka jest
  dozwolona tylko w warstwach ogólnych (`k-*`, `mono`, `ikona`, `tylko-czytnik` i podobne).
- Nowy panel: katalog `komponenty/<nazwa>/` z plikami i `README.md`, wpis `komponent:<nazwa>` w `arkusze` manifestu (po komponentach, które rozszerza)
  i w `moduly` albo w pakiecie na żądanie, kontener `data-komponent` w `index.html` i w `kontenery` manifestu; potem `python3 -m narzedzia.interfejs.generuj_index`.
  Kontenerem nie może być element bez znacznika zamykającego (`<input>`): pole owija się w `<div data-komponent>`.
- Moduły wspólne dla wielu komponentów leżą w `wspolne/`; ostatnim wpisem montującym jest `wspolne/uruchomienie.js`.
- Walidator interfejsu (program `danaco-straznik-interfejsu`) sprawdza arkusze i punkt montowania; narzędzie wydań `danaco-diagnostic-wydanie wydaj` uruchamia go
  przed testami (`wydanie <korzeń drzewa> <commit z produkcji>`), a naruszenie blokuje wydanie.

## Kto korzysta
`danaco_diagnostic/interfejs/skladanie.py` i `danaco_diagnostic/interfejs/strona.py` (co 60 s i na żądanie `GET /`), `danaco_diagnostic/interfejs/manifest.py`
i `narzedzia/interfejs/generuj_index.py` (manifest i wpisy `index.html`), testy strony, kontraktowe (`test_index_z_manifestu`, `test_kolejnosc_kaskady`)
i przeglądarkowe, narzędzie zrzutów ekranu `testy/zrzuty_ekranu.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `index.html` | punkt montowania: metadane, kontenery `data-komponent`, bloki wpisów arkuszy i modułów generowane z `manifest.json`; miejsce na osadzony stan (`<script id="stan-poczatkowy" type="application/json">`) i odwołania `zasob:<plik>` powstają przy składaniu | administrator (bloki: generator) | tak |
| `manifest.json` | źródło kolejności arkuszy (`arkusze`), modułów (`moduly`), kontenerów (`kontenery`), składu pakietów na żądanie (`pakiety_na_zadanie`), zależności kaskady i grup komponentów (`grupa`, puste do fali 2); opis pól: `narzedzia/interfejs/README.md` | administrator | tak |
| `style/` | warstwy ogólne: motyw (zmienne), podstawa, układ (opis: `style/README.md`) | administrator | tak |
| `komponenty/` | komponenty interfejsu, po jednym katalogu na panel, okno, pasek lub widok (opis: `komponenty/README.md`) | administrator | tak |
| `wspolne/` | moduły ES wspólne dla komponentów, bez własnego arkusza (opis: `wspolne/README.md`) | administrator | tak |
| `zasoby/` | kroje pisma z licencjami i obrazy strony (opis: `zasoby/README.md`) | administrator | tak |
| `aplikacja/` | manifest, service worker i ikony aplikacji instalowanej na telefonie i komputerze (opis: `aplikacja/README.md`) | administrator | tak |
| `edytor/` | pakiet edytora kodu (CodeMirror 6) podawany pod `/edytor.js`, jego źródło i licencje (opis: `edytor/README.md`) | administrator | tak |
| `terminal/` | pakiet terminala w przeglądarce (xterm.js 6.0.0) podawany pod `/terminal.js`, jego źródło i licencje (opis: `terminal/README.md`) | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Komponent niepotrzebny usuwa się razem z jego wpisami w `manifest.json` (i kontenerem w `index.html`),
po czym uruchamia się generator wpisów.
