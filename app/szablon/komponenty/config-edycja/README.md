# config-edycja

## Cel
Zmiana konfiguracji miejsc Code CLI: lista miejsc do zmiany (karta „Konfiguracja”) i formularz miejsca (`#/danaco-config/miejsce/<projekt>/<miejsce>/edycja`). Wartości pól wybiera się z list i pól wyboru według katalogu opcji (pola techniczne nie przyjmują swobodnego tekstu), treść sekcji wpisuje właściciel. Wyjątek to wpisy terytorium
(katalogi do zapisu, odczytu i ukryte oraz adresy sieciowe): lista wpisów z polem dodawania i przyciskiem „Usuń”; wpis musi być pełną ścieżką bez „..” i bez powtórzeń (adres: IP, sieć
CIDR albo `localhost`, `link-local`, `multicast`), a zapis idzie tą samą drogą podglądu i historii co pozostałe pola. Przed zapisem usługa składa konfigurację na próbę (podgląd z ryzykiem, różnicami pól i złożonych plików), a sam zapis idzie przez okno potwierdzenia i kończy się zatwierdzeniem w historii z informacją, czy zmianę przygotował właściciel, czy agent. Po zapisie okno proponuje wdrożenie na innym serwerze Danaco. Gdy miejsce zmieni się na serwerze, a w formularzu są niezapisane zmiany, formularz wczytuje nowe wartości,
a wpisane zmiany zostają wypisane w komunikacie nad formularzem (nie giną po cichu). Wybór autora zmiany i plakietka ryzyka pochodzą ze wspólnych `wyborAutora` i `plakietkaRyzyka`
(`wspolne/elementy-config.js`).

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/zakladka-config`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `widokEdycjiConfig(t)`
  - `trescKonfiguracji(raport)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `config-edycja-` należą wyłącznie do tego komponentu; różnice rysuje `roznice`, potwierdzenie — `okno-naprawy` (akcja `zapisz-konfiguracje-miejsca`); logika formularza bez DOM: `wspolne/config-model.js`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-edycja.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-edycja.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
