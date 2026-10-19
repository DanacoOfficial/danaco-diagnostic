# profil

## Cel
Profil właściciela: dane, zmiana hasła, urządzenia i powiadomienia.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/widoki.js`, `komponenty/telefon`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `komunikatProfilu(sekcja)`
  - `przyciskProfilu(sekcja, tekst, dzialanie, o)`
  - `async dzialanieProfilu(sekcja, sciezka, cialo, poSukcesie)`
  - `widokProfil()`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `profil-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `profil.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `profil.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
