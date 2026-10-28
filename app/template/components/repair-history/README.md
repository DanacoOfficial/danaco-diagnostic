# historia-napraw

## Cel
Historia napraw z dziennika usługi, naprawy całego serwera i ich opisy.

## Kto korzysta
- Moduły importujące: `components/alert-actions/alert-actions.js`, `components/visits/visits.js`, `components/pulpit/pulpit.js`, `common/areas-registry.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `skroconyTekst`, `wpisyHistoriiNapraw`, `stanHistoriiNapraw`, `tabelaNapraw`, `ocenaObszaruNaprawy`, `trescNaprawy`, `pobierzDziennikGdyPotrzebny`.
- Punkty styku: klasy z przedrostkiem `historia-napraw-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `repair-history.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `repair-history.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
