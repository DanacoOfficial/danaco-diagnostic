# sesje-claude

## Cel
Sesje Claude: procesy ze stanu, sesje zapisane na dysku, opis i przebieg rozmowy oraz przejęcie.

## Kto korzysta
- Moduły importujące: `komponenty/dyski/dyski.js`, `komponenty/okno-naprawy/okno-naprawy.js`, `komponenty/szczegoly/szczegoly.js`, `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `AKCJA_ZAKONCZ_SESJE`, `RODZAJE_SESJI_CLAUDE`, `sesjeClaude`, `nazwaSesji`, `procesSesji`, `adresSesjiZapisanej`, `pobierzSesjeClaude`, `tekstSesjiClaude`, `wierszSesjiClaude`, `tekstRodzajuSesji`, `sciezkaRodzica`, `przyciskiSesjiClaude`, `ocenaObszaruSesje`, `trescSesje` i inne.
- Punkty styku: klasy z przedrostkiem `sesje-claude-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `sesje-claude.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `sesje-claude.js` | moduł ES komponentu | administrator | tak |
| `sessions-view.js` | widok obszaru „Sesje Claude” (pakiet „obszary”): sesje serwera, link do #/sesje | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
