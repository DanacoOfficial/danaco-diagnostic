# uwierzytelnienia

## Cel
Obszar „Uwierzytelnienia”: tokeny GitHub i dostęp do usług serwera, z oceną kafla obszaru.

## Kto korzysta
- Widok (`credentials.js`) jest w pakiecie na żądanie „obszary” i stoi na wspólnych blokach: `data-table`, `filter-list`, `detail-panel`, `confirm` (zmiany przez istniejące akcje), `resource-state`, `section`, karty `?karta=`; w programie głównym zostają ocena kafla i ładowanie widoku z pakietu (`credentials-loading.js`).
- Moduły importujące: `common/areas-registry.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruUwierzytelnienia`, `trescUwierzytelnieniaLadowanie` (program główny), `trescUwierzytelnienia` (pakiet).
- Punkty styku: klasy z przedrostkiem `uwierzytelnienia-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `uwierzytelnienia.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `credentials.js` | moduł ES widoku (pakiet „obszary”) | administrator | tak |
| `credentials-loading.js` | ocena kafla i ładowanie widoku z pakietu (program główny) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
