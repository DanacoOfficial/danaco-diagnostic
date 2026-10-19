# config-miejsce

## Cel
Strona jednego miejsca Code CLI: zgodność na serwerach, wartości pól, treść sekcji, konfiguracja złożona i ostatnie zmiany. Zakres: zgodność z konfiguracją na każdym serwerze z rozbiciem na piętnaście elementów profilu i powodem przy każdym, ostatnie ocenione uruchomienie, wartości pól miejsca, treść sekcji, konfiguracja złożona i ostatnie zmiany. Prowadzi do formularza zmiany konfiguracji.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: żaden.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `widokMiejscaConfig(t)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `config-miejsce-` należą wyłącznie do tego komponentu; lista zmian pochodzi z `config-zmiany`, różnice z `roznice`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-miejsce.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-miejsce.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
