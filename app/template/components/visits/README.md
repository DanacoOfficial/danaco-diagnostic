# odwiedziny

## Cel
Obszar „Odwiedziny”: statystyki witryn i usług firmy oraz wyniki w Google.

## Kto korzysta
- Moduły importujące: `components/repair-history/repair-history.js`, `components/trash/trash.js`, `components/header/header.js`, `components/sites/sites.js`, `common/routes.js`.
- Publiczny interfejs (eksporty): `adresOdwiedzin`, `rozbierzOdwiedziny`, `zapiszPlikCsv`, `przyciskCsv`, `widokWizytyOdwiedzin`, `widokOdwiedziny`.
- Punkty styku: klasy z przedrostkiem `odwiedziny-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `visits.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `visits.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
