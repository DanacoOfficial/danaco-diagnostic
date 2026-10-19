# uprawnienia

## Cel
Karta uprawnień pliku i katalogu: bity, właściciel, grupa i zmiana rekurencyjna.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/przywracanie-kopii`, `komponenty/wlasciwosci`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `upr`
  - `ustawUprawnienia(stan)`
  - `bityWpisu(w)`
  - `nowyStanUprawnien(serwer, katalog, sciezki)`
  - `jedenWpisUpr(u)`
  - `pytanieOZamknieciuUpr(u)`
  - `stopkaUpr(...przyciski)`
  - `przyciskUpr(tekst, dzialanie, o)`
  - `opisMigawki(m)`
  - `widokEdycjiUpr(u)`
  - `widokPodgladuUpr(u)`
  - `widokWynikuUpr(u)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `uprawnienia-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `uprawnienia.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `uprawnienia.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
