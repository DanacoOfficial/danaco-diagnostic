# aktualizacje

## Cel
Obszar „Aktualizacje”: dostępne aktualizacje systemu, ich instalacja, wstrzymanie pakietów i historia instalacji.

## Kto korzysta
- Moduły importujące: `komponenty/asystent/asystent.js`, `komponenty/maszyny/maszyny.js`, `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `AKCJE_AKTUALIZACJI`, `aktualizacjeSerwera`, `liczbyAktualizacji`, `ocenaObszaruAktualizacje`, `trescAktualizacje`.
- Punkty styku: klasy z przedrostkiem `aktualizacje-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `aktualizacje.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `aktualizacje.js` | moduł ES komponentu | administrator | tak |
| `updates-view.js` | widok obszaru „Aktualizacje” (pakiet „obszary”): lista pakietów, wstrzymania, historia instalacji | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
