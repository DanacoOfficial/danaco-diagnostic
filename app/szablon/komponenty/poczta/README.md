# poczta

## Cel
Obszar „Poczta”: domeny, konta, skrzynki, wiadomości i przekazywanie.

## Kto korzysta
- Moduły importujące: `komponenty/historia-napraw/historia-napraw.js`, `komponenty/kosz/kosz.js`, `komponenty/naglowek/naglowek.js`, `komponenty/sesje-claude/sesje-claude.js`.
- Publiczny interfejs (eksporty): `adresPoczty`, `przyciskKopiuj`, `widokPoczta`, `widokKontaPoczty`, `widokDomenyPoczty`, `widokSkrzynki`.
- Punkty styku: klasy z przedrostkiem `poczta-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `poczta.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `poczta.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
