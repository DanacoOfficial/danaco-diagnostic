# witryny

## Cel
Obszar „Witryny” serwera (`#/serwer/<serwer>/witryny`): witryny i certyfikaty serwera WWW oraz sprawdzenia odnośników. Widok to metryki (`fact-list`), filtr kategorii certyfikatu w adresie (`filter-list`), tabela „Witryny Caddy” (`data-table`) z wierszem rozwijanym i sekcja „Ustawienia Caddy” z czynnościami „Sprawdź ustawienia” i „Przeładuj Caddy” przez okno potwierdzenia/naprawy.

## Kto korzysta
- Moduły importujące: `komponenty/odwiedziny/odwiedziny.js`, `komponenty/strony/strony.js`, `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty `witryny.js`, program główny): `daneWitryn`, `ocenaObszaruWitryny`, `trescWitryny` (wejście do widoku w pakiecie `platforms`), `WITRYNY_ODCZYT_CADDY`, `witrynyLinkiWitryny`, `witrynyLinkiCelu`, `witrynyLinkiAkcjaTeraz`, `witrynyLinkiKrokWizyty`, `witrynyLinkiWizyty` (dane odnośników: `{id, label, href, external}`). Widok: `witryny-view.js` (`witrynyObszarView`).
- Punkty styku: klasy z przedrostkiem `witryny-` i wspólne `platforms-*`; arkusza własnego nie ma (style bierze z klocków i z pakietu platforms).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `witryny.js` | moduł ES w programie głównym: rejestry odczytów i zarządzania, ocena obszaru, odnośniki | administrator | tak |
| `witryny-view.js` | widok obszaru na klockach (pakiet na żądanie `platforms`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
