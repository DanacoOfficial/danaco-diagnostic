# konfiguracja-plik

## Cel
Widok jednego pliku repozytorium konfiguracji w czterech kartach: treść (bieżąca albo z wybranej rewizji, z oceną ryzyka i miejscem pliku na serwerze), różnice (niezatwierdzone zmiany albo zmiana wprowadzona zatwierdzeniem, na zielono i czerwono), historia pliku oraz edycja z zatwierdzeniem. Karta i rewizja są w adresie (`?karta=`, `?rewizja=`), więc widok da się zakładkować i odesłać.

## Kto korzysta
- Moduły importujące: `components/configuration-repository`.
- Publiczny interfejs (eksporty): `panelPliku(t)`.
- Dane: `POST /api/konfiguracja/plik`, `roznica` i `zmiana` przez `common/configuration-data.js`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-plik-` należą wyłącznie do tego komponentu; karty historii i edycji rysują `konfiguracja-historia` i `konfiguracja-edycja`, różnice — `roznice`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `configuration-file.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `configuration-file.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
