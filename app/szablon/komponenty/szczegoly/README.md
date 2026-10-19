# szczegoly

## Cel
Strony szczegółów: proces, usługa, kontener, maszyna, sesja, alarm i grupa.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/widoki.js`, `komponenty/aktualizacje`, `komponenty/alarmy-dzialania`, `komponenty/config-miejsce`,
  `komponenty/config-uruchomienia`, `komponenty/config-wersje`, `komponenty/konfiguracja-plik`, `komponenty/kontenery`, `komponenty/maszyny`,
  `komponenty/repozytorium-konfiguracji`, `komponenty/sesje-claude`, `komponenty/uslugi`, `komponenty/witryny`, `komponenty/zadania`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `faktySzczegolow(wiersze)`
  - `sekcjaSzczegolow(klucz, tytul, ...tresc)`
  - `zapamietajWidziany(t, obiekt)`
  - `zniknal(t, tekstListy)`
  - `szkieletSzczegolow(t, o)`
  - `alarmyElementu(nazwa, st, test)`
  - `widokProces(t)`
  - `widokUsluga(t)`
  - `widokKontener(t)`
  - `widokMaszyna(t)`
  - `widokSesja(t)`
  - `widokAlarm(t)`
  - `widokGrupa(t)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `szczegoly-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `szczegoly.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `szczegoly.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
