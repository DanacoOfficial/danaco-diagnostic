# propozycja-powiadomien

## Cel
Propozycja włączenia powiadomień po instalacji aplikacji.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/komunikacja.js`, `wspolne/uruchomienie.js`, `komponenty/logowanie`, `komponenty/telefon`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `PROPOZYCJA`
  - `ustawOdrzuceniePropozycji(odrzucona)`
  - `async zaproponujPowiadomienia()` — Tylko w zainstalowanej aplikacji, raz na uruchomienie, gdy ten sprzęt nie ma jeszcze powiadomień i nie zablokowano ich w przeglądarce.
  - `przygotujPropozycjePowiadomien()`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `propozycja-powiadomien-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `propozycja-powiadomien.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
