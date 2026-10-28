# baner

## Cel
Baner nad treścią: brak połączenia, błąd usługi, nieaktualne dane, różne wersje strony i usługi.

## Kto korzysta
- Moduły importujące: `common/communication.js`, `common/view-rendering.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `rysujBaner`.
- Punkty styku: klasy z przedrostkiem `baner-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `banner.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `banner.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
