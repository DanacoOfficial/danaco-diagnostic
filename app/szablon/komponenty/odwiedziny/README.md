# odwiedziny

## Cel
Obszar „Odwiedziny”: statystyki witryn i usług firmy oraz wyniki w Google.

## Kto korzysta
- Moduły importujące: `komponenty/historia-napraw/historia-napraw.js`, `komponenty/kosz/kosz.js`, `komponenty/naglowek/naglowek.js`, `komponenty/witryny/witryny.js`, `wspolne/trasy.js`.
- Publiczny interfejs (eksporty): `adresOdwiedzin`, `rozbierzOdwiedziny`, `zapiszPlikCsv`, `przyciskCsv`, `widokWizytyOdwiedzin`, `widokOdwiedziny`.
- Punkty styku: klasy z przedrostkiem `odwiedziny-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `odwiedziny.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `odwiedziny.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
