# konfiguracja-plik

## Cel
Widok jednego pliku repozytorium konfiguracji w czterech kartach: treść, różnice, historia i edycja. Zakres: treść (bieżąca albo z wybranej rewizji, z oceną ryzyka i miejscem pliku na serwerze), różnice (niezatwierdzone zmiany albo zmiana wprowadzona zatwierdzeniem, na zielono i czerwono), historia pliku oraz edycja z zatwierdzeniem. Karta i rewizja są w adresie (`?karta=`, `?rewizja=`), więc widok da się zakładkować i odesłać.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/repozytorium-konfiguracji`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `panelPliku(t)`
<!-- koniec -->
- Dane: `POST /api/konfiguracja/plik`, `roznica` i `zmiana` przez `wspolne/konfiguracja-dane.js`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-plik-` należą wyłącznie do tego komponentu; karty historii i edycji rysują `konfiguracja-historia` i `konfiguracja-edycja`, różnice — `roznice`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `konfiguracja-plik.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `konfiguracja-plik.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
