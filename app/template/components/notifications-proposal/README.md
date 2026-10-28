# propozycja-powiadomien

## Cel
Propozycja włączenia powiadomień po instalacji aplikacji.

## Kto korzysta
- Moduły importujące: `components/login/login.js`, `components/phone/phone.js`, `common/communication.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `PROPOZYCJA`, `ustawOdrzuceniePropozycji`, `zaproponujPowiadomienia`, `przygotujPropozycjePowiadomien`.
- Punkty styku: klasy z przedrostkiem `propozycja-powiadomien-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `notifications-proposal.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
