# config-miejsce

## Cel
Strona jednego miejsca Code CLI (`#/danaco-config/miejsce/<projekt>/<miejsce>`): zgodność z konfiguracją na każdym serwerze z rozbiciem na piętnaście elementów profilu i powodem przy każdym, ostatnie ocenione uruchomienie, wartości pól miejsca, treść sekcji, konfiguracja złożona i ostatnie zmiany. Prowadzi do formularza zmiany konfiguracji.

## Kto korzysta
- Moduły importujące: `komponenty/kosz/kosz.js` (rozdzielnik widoków).
- Publiczny interfejs (eksporty): `widokMiejscaConfig(t)`.
- Punkty styku: klasy z przedrostkiem `config-miejsce-` należą wyłącznie do tego komponentu; lista zmian pochodzi z `config-zmiany`, różnice z `roznice`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-miejsce.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-miejsce.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
