# historia-napraw

## Cel
Historia napraw z dziennika usługi, naprawy całego serwera i ich opisy.

## Kto korzysta
- Moduły importujące: `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/pulpit/pulpit.js`, `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`.
- Widok obszaru „Naprawy” (`repair-history-view.js`) jest w pakiecie na żądanie „obszary” i stoi na blokach `data-table` (z kolumną „Weryfikacja”), `filter-list`, `detail-panel` i `resource-state`; zawiera link do Historii czynności. W programie głównym zostają odczyt wpisów, opisy napraw i ocena kafla.
- Publiczny interfejs (eksporty): `skroconyTekst`, `wpisyHistoriiNapraw`, `stanHistoriiNapraw`, `tabelaNapraw`, `ocenaObszaruNaprawy`, `trescNaprawy`, `pobierzDziennikGdyPotrzebny`.
- Punkty styku: klasy z przedrostkiem `historia-napraw-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `historia-napraw.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `historia-napraw.js` | moduł ES komponentu: odczyt wpisów, opisy napraw, eksporty dla widoku i pulpitu (program główny) | administrator | tak |
| `repair-history-view.js` | widok obszaru „Naprawy” na blokach wspólnych (pakiet „obszary”) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
