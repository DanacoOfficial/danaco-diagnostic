# uslugi

## Cel
Obszar „Usługi”: usługi systemowe, ich projekty, ważność i dziennik usługi.

## Kto korzysta
- Moduły importujące: `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/asystent/asystent.js`, `komponenty/dzienniki/dzienniki.js`, `komponenty/okno-naprawy/okno-naprawy.js`, `komponenty/procesy/procesy.js`, `komponenty/samouczek/samouczek.js`, `komponenty/sesje-claude/sesje-claude.js`, `komponenty/szczegoly/szczegoly.js`, `komponenty/zadania/zadania.js`, `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `WAZNOSCI`, `nazwaProjektu`, `plakietkaWaznosci`, `komorkaProjektu`, `wymiaryProjektuIWaznosci`, `zgodneZWymiarami`, `STANY_SESJI_CLAUDE`, `plakietkaStanuSesji`, `STANY_USLUG`, `uslugi`, `problemUslugi`, `DZIALANIA_USLUG`, `KOLEJNOSC_DZIALAN_USLUG`, `ETYKIETY_PLIKU_USLUGI` i inne.
- Punkty styku: klasy z przedrostkiem `uslugi-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `uslugi.js` | moduł ES komponentu | administrator | tak |
| `area-list.js` | wspólny składnik list obszarów (lista z filtrami + data-table, zbiorcze potwierdzenie, zasób z wpisu odczytu) | administrator | tak |
| `services-view.js` | widok obszaru „Usługi” (pakiet „obszary”): lista z grupami jednostek o tym samym wzorcu nazwy | administrator | tak |
| `uslugi.css` | style list obszarów | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
