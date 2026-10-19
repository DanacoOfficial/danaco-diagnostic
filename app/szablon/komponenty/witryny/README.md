# witryny

## Cel
Obszar „Witryny”: witryny i certyfikaty serwera WWW oraz sprawdzenia odnośników.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `komponenty/odwiedziny`, `komponenty/strony`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `ocenaObszaruWitryny(ctx)`
  - `trescWitryny(ctx)`
  - `witrynyLinkiPrzyciskTeraz(e)`
  - `witrynyLinkiPrzejsciaCelu(c)`
  - `witrynyLinkiWynikTeraz(e)`
  - `witrynyLinkiKrokWizyty(w, o)`
  - `witrynyLinkiWizyty(w)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `witryny-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `witryny.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `witryny.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
