# uwierzytelnienia

## Cel
Obszar „Uwierzytelnienia”: tokeny GitHub i dostęp do usług serwera, z oceną kafla obszaru.

## Kto korzysta
- Widok (`uwierzytelnienia.js`) jest w pakiecie na żądanie „obszary” i stoi na wspólnych blokach: `data-table`, `filter-list`, `detail-panel`, `confirm` (zmiany przez istniejące akcje), `resource-state`, `section`, karty `?karta=`; w programie głównym zostają ocena kafla i ładowanie widoku z pakietu (`uwierzytelnienia-ladowanie.js`).
- Moduły importujące: `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruUwierzytelnienia`, `trescUwierzytelnieniaLadowanie` (program główny), `trescUwierzytelnienia` (pakiet).
- Punkty styku: klasy z przedrostkiem `uwierzytelnienia-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `uwierzytelnienia.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `uwierzytelnienia.js` | moduł ES widoku (pakiet „obszary”) | administrator | tak |
| `uwierzytelnienia-ladowanie.js` | ocena kafla i ładowanie widoku z pakietu (program główny) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
