# poczta

## Cel
Ekran „Poczta”: domeny, konta, skrzynki, wiadomości i przekazywanie.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/widoki.js`, `komponenty/historia-napraw`, `komponenty/naglowek`, `komponenty/sesje-claude`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `adresPoczty()`
  - `przyciskKopiuj(tekst, klucz, opis)`
  - `widokPoczta()`
  - `widokKontaPoczty(t)`
  - `widokDomenyPoczty(t)`
  - `widokSkrzynki(t)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `poczta-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `poczta.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `poczta.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
