# config-zmiany

## Cel
Karta „Historia zmian” na ekranie Danaco Config: autorzy, różnice zatwierdzeń, cofnięcie zmiany i wysłanie zaległych zatwierdzeń do GitHuba. Zakres: kto zmienił (właściciel, agent albo ręcznie poza panelem), kiedy i co, różnice w plikach każdego zatwierdzenia, cofnięcie zmiany (nowe zatwierdzenie) oraz wypchnięcie zaległych zatwierdzeń do repozytorium zdalnego. Używana jako zakładka „Historia zmian” i jako lista zmian na stronie miejsca.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/config-miejsce`, `komponenty/zakladka-config`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `listaZmian(zmiany, serwerZapisu, pusty)`
  - `trescHistorii(raport)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `config-zmiany-` należą wyłącznie do tego komponentu; różnice rysuje komponent `roznice`, potwierdzenia — `okno-naprawy` (akcje `cofnij-zmiane-konfiguracji` i `opublikuj-konfiguracje`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-zmiany.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-zmiany.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
