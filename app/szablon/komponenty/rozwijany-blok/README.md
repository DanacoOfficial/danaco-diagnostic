# rozwijany-blok

## Cel
Blok z nagłówkiem, który użytkownik rozwija i zwija; stan otwarcia przetrwa odświeżenie widoku (strona przerysowuje się co kilka sekund).

## Kto korzysta
- Moduły importujące: `komponenty/config-uruchomienia`, `komponenty/config-raport`, `komponenty/config-alarmy`, `komponenty/config-miejsce`, `komponenty/config-zmiany`, `komponenty/konfiguracja-historia`.
- Publiczny interfejs (eksporty): `rozwijanyBlok(klucz, tytul, tresc, domyslnieOtwarty)`.
- Punkty styku: klasy z przedrostkiem `rozwijany-blok` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `rozwijany-blok.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `rozwijany-blok.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
