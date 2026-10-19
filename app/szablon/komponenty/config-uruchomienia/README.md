# config-uruchomienia

## Cel
Karta „Uruchomienia” na ekranie Danaco Config: wychwytywanie uruchomień Claude, grupy z filtrami i szczegóły. Zakres: stan wychwytywania uruchomień Claude na wszystkich serwerach, lista grup uruchomień z filtrami (zgodność, serwer, wyszukiwanie) i szczegóły uruchomień spoza rejestru miejsc.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/zakladka-config`.
- Pakiet na żądanie: `config` (`GET /api/pakiet?nazwa=config`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `trescUruchomien(raport)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `config-uruchomienia-` należą wyłącznie do tego komponentu; korzysta z komponentów `tabela`, `filtry`, `lista-stopniowa`, `plakietka`, `rozwijany-blok`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-uruchomienia.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-uruchomienia.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
