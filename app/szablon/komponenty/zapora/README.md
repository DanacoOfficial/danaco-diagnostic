# zapora

## Cel
Obszar „Zapora”: reguły zapory UFW i blokady Fail2ban.

## Kto korzysta
- Moduły importujące: `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruZapora`, `trescZapora`.
- Punkty styku: klasy z przedrostkiem `zapora-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `zapora.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
