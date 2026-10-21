# maszyny

## Cel
Obszar „Maszyny wirtualne”: strefy, start w strefie i pobranie wyników przed zatrzymaniem.

## Kto korzysta
- Moduły importujące: `komponenty/aktualizacje/aktualizacje.js`, `komponenty/asystent/asystent.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/okno-naprawy/okno-naprawy.js`, `komponenty/szczegoly/szczegoly.js`, `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `STANY_MASZYN`, `strefy`, `maszynyStrefy`, `ryzykoMaszyny`, `przyciskMaszyny`, `przyciskUruchomMaszyne`, `ocenaObszaruMaszyny`, `trescMaszyny`, `kontekstAkcjiSerwera`.
- Punkty styku: klasy z przedrostkiem `maszyny-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `maszyny.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `maszyny.js` | moduł ES komponentu | administrator | tak |
| `vms-view.js` | widok obszaru „Maszyny wirtualne” (pakiet „obszary”): strefy jako fakty, lista maszyn, „Pobierz”, zatrzymanie | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
