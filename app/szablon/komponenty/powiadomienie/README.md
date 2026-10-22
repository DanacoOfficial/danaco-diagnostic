# powiadomienie

## Cel
Powiadomienia przemijające i ogłoszenia dla czytników ekranu.

## Kto korzysta
- Moduły importujące: `komponenty/asystent/asystent.js`, `komponenty/baner/baner.js`, `komponenty/dostep/dostep.js`, `komponenty/dzienniki/dzienniki.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/element-sciezki/element-sciezki.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/logowanie/logowanie.js`, `komponenty/naglowek/naglowek.js`, `komponenty/okno-naprawy/okno-naprawy.js`, `komponenty/pasek-wierzch/pasek-wierzch.js`, `komponenty/propozycja-powiadomien/propozycja-powiadomien.js`, `komponenty/przycisk/przycisk.js`, `komponenty/terminal/terminal.js`, `komponenty/ustawienia-asystenta/ustawienia-asystenta.js`, `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `powiadom`, `oglos`.
- Scalanie (D-1.1): identyczne powiadomienie (ten sam tekst i rodzaj) w ciągu 5 s od poprzedniego nie tworzy drugiego okienka, tylko podnosi licznik „×N” (`[data-powiadomienie-licznik]`) i wydłuża wyświetlanie od ostatniego zdarzenia. Reguły bez DOM: `wspolne/powiadomienie-model.js` (`registerNotice`, `noticeCountLabel`, `noticeDuration`); okienko ma `data-powiadomienie="ok|blad|info"`. Nie dotyczy toastu „Cofnij” z `confirm` (`undoableAction`).
- Punkty styku: klasy z przedrostkiem `powiadomienie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `powiadomienie.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `powiadomienie.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
