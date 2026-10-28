# rozwijany-blok

## Cel
Blok z nagłówkiem, który użytkownik rozwija i zwija; stan otwarcia przetrwa odświeżenie widoku (strona przerysowuje się co kilka sekund).

## Kto korzysta
- Moduły importujące: `components/config-launches`, `components/config-report`, `components/config-alerts`, `components/config-profile`, `components/config-changes`, `components/configuration-history`.
- Publiczny interfejs (eksporty): `rozwijanyBlok(klucz, tytul, tresc, domyslnieOtwarty)`.
- Punkty styku: klasy z przedrostkiem `rozwijany-blok` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `expandable-block.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `expandable-block.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
