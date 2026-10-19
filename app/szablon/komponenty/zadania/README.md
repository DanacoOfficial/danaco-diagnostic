# zadania

## Cel
Obszar „Zadania”: zadania zaplanowane (timery systemd), przebiegi i dzienniki.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`, `wspolne/widoki.js`, `komponenty/alarm`,
  `komponenty/alarmy-dzialania`, `komponenty/asystent`, `komponenty/automatyzacje`, `komponenty/centrum-napraw`, `komponenty/historia-napraw`,
  `komponenty/pulpit`, `komponenty/uslugi`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `zadaniaZStanu(st)`
  - `nazwaZadania(z)`
  - `adresZadania(n, timer)`
  - `ocenaObszaruZadania(ctx)`
  - `sekcjaZadanDostepna(st)`
  - `liczbaZadanZBledem(st)`
  - `trescZadania(ctx)`
  - `kontekstUruchomZadanie(z, serwer)`
  - `kontekstZmianyZadania(z, serwer, akcja)`
  - `pobierzSzczegolyZadania(t)`
  - `widokZadanie(t)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `zadania-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `zadania.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
