# pamiec

## Cel
Obszar „Pamięć”: wykorzystanie pamięci i wymiany, procesy zajmujące pamięć.

## Kto korzysta
- Moduły importujące: `komponenty/pulpit/pulpit.js`, `komponenty/strona-obszaru/strona-obszaru.js`, `komponenty/strona-serwera/strona-serwera.js`, `komponenty/szczegoly/szczegoly.js`, `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `ocenaPamieci`, `ocenaSwapu`, `grupyPamieci`, `ocenaObszaruPamiec`, `PODWIDOKI_PAMIECI_NAZWY`, `trescPamiec`.
- Punkty styku: klasy z przedrostkiem `pamiec-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `pamiec.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `pamiec.js` | moduł ES komponentu | administrator | tak |
| `memory-view.js` | widok obszaru „Pamięć” (pakiet „obszary”): grupy, największe procesy, swap | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
