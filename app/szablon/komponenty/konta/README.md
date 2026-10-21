# konta

## Cel
Obszar „Konta”: konta użytkowników serwera, ich grupy, hasła i blokady.

## Kto korzysta
- Widok (`konta.js`) jest w pakiecie na żądanie „obszary” (etap B0b); w programie głównym zostają odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu (`konta-ladowanie.js`).
- Widok stoi na wspólnych blokach: `data-table` (konta, grupy), `filter-list`, `detail-panel`, `confirm` (blokady i usuwanie przez istniejące akcje), karty `?karta=` (nowe konto, hasło, grupy).
- Moduły importujące: `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruKonta`, `trescKonta`.
- Punkty styku: klasy z przedrostkiem `konta-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `konta.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `konta.js` | moduł ES widoku (pakiet „obszary”) | administrator | tak |
| `konta-ladowanie.js` | odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu (program główny) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
