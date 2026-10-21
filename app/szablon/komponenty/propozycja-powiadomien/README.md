# propozycja-powiadomien

## Cel
Propozycja włączenia powiadomień po instalacji aplikacji. Etap C8: „Włącz” otwiera okno `confirm` (ryzyko niskie, „było → będzie”); zgoda przeglądarki i zapis w usłudze idą dopiero po potwierdzeniu, a błąd zostaje w oknie z powodem.

## Kto korzysta
- Moduły importujące: `komponenty/logowanie/logowanie.js`, `komponenty/telefon/telefon.js`, `wspolne/komunikacja.js`, `wspolne/uruchomienie.js`.
- Publiczny interfejs (eksporty): `PROPOZYCJA`, `ustawOdrzuceniePropozycji`, `zaproponujPowiadomienia`, `przygotujPropozycjePowiadomien`.
- Punkty styku: klasy z przedrostkiem `propozycja-powiadomien-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `propozycja-powiadomien.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
