# terminal

## Cel
Terminal w przeglądarce: połączenie, klawisze dodatkowe i wznawianie sesji.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rysowanie-widoku.js`, `komponenty/element-sciezki`, `komponenty/historia-napraw`, `komponenty/logowanie`,
  `komponenty/nowa-wersja`, `komponenty/panel-nawigacji`, `komponenty/samouczek`, `komponenty/serwery-dodawanie`, `komponenty/sesje-claude`,
  `komponenty/uwierzytelnienia`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `TERMINAL_KLAWISZE`
  - `TERMINAL_SKROTY`
  - `TERMINALE`
  - `adresTerminala(n, parametry)`
  - `terminalSerwera(serwer)`
  - `terminalPoziomStanu(ts)`
  - `terminalDziala(ts)`
  - `terminalDostepny()`
  - `zamontujTerminal(t)`
  - `przygotujTerminal(t)`
  - `async terminalZamknijNaZyczenie(ts)`
  - `terminalNowy(serwer)`
  - `terminalInnyKatalog(t, ts)` — Odnośnik „Otwórz w terminalu” (?katalog=), gdy terminal serwera już działa: zamiast wpisywać cokolwiek do działającego programu strona proponuje wstawienie polecenia cd (bez Entera) albo nowy terminal w tym katalogu.
  - `terminalPoWylogowaniu()`
  - `terminalWstaw(ts, polecenie)`
  - `async terminalKopiuj(ts)`
  - `async terminalWklej(ts)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `terminal-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `terminal.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `terminal.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
