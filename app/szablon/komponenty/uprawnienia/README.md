# uprawnienia

## Cel
Karta uprawnień pliku i katalogu: bity, właściciel, grupa i zmiana rekurencyjna.

## Kto korzysta
- Moduły importujące: `komponenty/przywracanie-kopii/przywracanie-kopii.js`, `komponenty/wlasciwosci/wlasciwosci.js`.
- Wpisy ACL („Wpisy ACL” i „Domyślne wpisy ACL”) to `data-table` bez sortowania i zaznaczania (okno rysuje się samo przez `rysujWlasciwosci`); „Usuń” jest działaniem głównym z `danger: true`.
- Publiczny interfejs (eksporty): `upr`, `ustawUprawnienia`, `bityWpisu`, `nowyStanUprawnien`, `jedenWpisUpr`, `pytanieOZamknieciuUpr`, `stopkaUpr`, `przyciskUpr`, `opisMigawki`, `widokEdycjiUpr`, `widokPodgladuUpr`, `widokWynikuUpr`.
- Punkty styku: klasy z przedrostkiem `uprawnienia-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `uprawnienia.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `uprawnienia.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
