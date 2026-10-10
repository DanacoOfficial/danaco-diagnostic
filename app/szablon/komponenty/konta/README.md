# konta

## Cel
Obszar „Konta”: konta użytkowników serwera, ich grupy, hasła i blokady.

## Kto korzysta
- Moduły importujące: `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruKonta`, `trescKonta`.
- Punkty styku: klasy z przedrostkiem `konta-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `konta.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `konta.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
