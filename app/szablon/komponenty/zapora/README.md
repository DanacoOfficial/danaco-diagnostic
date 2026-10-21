# zapora

## Cel
Obszar „Zapora”: reguły zapory UFW i blokady Fail2ban.

## Kto korzysta
- Widok (`zapora.js`) jest w pakiecie na żądanie „obszary” (etap B0b); w programie głównym zostają odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu (`zapora-ladowanie.js`).
- Widok stoi na wspólnych blokach: `data-table` (reguły UFW, blokady Fail2ban, porty Dockera), `filter-list`, `detail-panel`, `confirm` (blokada adresu, usuwanie reguły przez istniejące akcje), karty `?karta=` (nowa reguła).
- Moduły importujące: `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruZapora`, `trescZapora`.
- Punkty styku: klasy z przedrostkiem `zapora-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `zapora.js` | moduł ES widoku (pakiet „obszary”) | administrator | tak |
| `zapora-ladowanie.js` | odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu (program główny) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
