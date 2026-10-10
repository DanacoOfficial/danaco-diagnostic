# witryny

## Cel
Obszar „Witryny”: witryny i certyfikaty serwera WWW oraz sprawdzenia odnośników.

## Kto korzysta
- Moduły importujące: `komponenty/odwiedziny/odwiedziny.js`, `komponenty/strony/strony.js`, `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruWitryny`, `trescWitryny`, `witrynyLinkiPrzyciskTeraz`, `witrynyLinkiPrzejsciaCelu`, `witrynyLinkiWynikTeraz`, `witrynyLinkiKrokWizyty`, `witrynyLinkiWizyty`.
- Punkty styku: klasy z przedrostkiem `witryny-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `witryny.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `witryny.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
