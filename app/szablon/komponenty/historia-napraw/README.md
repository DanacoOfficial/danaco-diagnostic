# historia-napraw

## Cel
Historia napraw z dziennika usługi, naprawy całego serwera i ich opisy.

## Kto korzysta
- Moduły importujące: `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/pulpit/pulpit.js`, `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `skroconyTekst`, `wpisyHistoriiNapraw`, `stanHistoriiNapraw`, `tabelaNapraw`, `ocenaObszaruNaprawy`, `trescNaprawy`, `pobierzDziennikGdyPotrzebny`.
- Punkty styku: klasy z przedrostkiem `historia-napraw-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `historia-napraw.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `historia-napraw.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
