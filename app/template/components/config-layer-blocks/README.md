<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# config-layer-blocks

## Cel
Karta „Bloki warstwy konta” w oknie „Instrukcja” (Danaco Config): dla konta z kluczem `layer` w `system-prompt.json` pokazuje pięć bloków warstwy
(`danaco-system-prompt-config/<konto>[/subagent]/<katalog bloku>/`) i pozwala edytować TREŚĆ aktywnego pliku (`-0`) każdego bloku. Dla każdego bloku widać numer,
katalog (blok 3 osobno dla każdego serwera konta), stan ładowania (`BLOCK_<n>_LOAD`, tylko do odczytu; zmienia go edytor „Zmienne Danaco”), listę plików z oznaczeniem
`-0` / `-1`, wybór aktywnego wariantu (radio z plikami `-0` i `-1`; przełączenie zmienia tylko nazwy plików, treść zostaje) i pole treści aktywnego pliku. Wybór
wariantu i edycja treści to osobne zmiany; edytor nie tworzy plików z niczego. Zmiana przechodzi podgląd
(`config-resource-preview`), okno potwierdzenia z jednym przyciskiem i zapis z próbą złożenia wszystkich miejsc, których `layer` wskazuje tę warstwę.
Konta bez `layer` nie mają tego edytora: lista kont (`/api/danaco-config/layers`) zawiera tylko konta z warstwą.

## Kto korzysta
- Moduły importujące: `components/config-system-prompt` (karta w oknie „Instrukcja” i przejście z konta tylko do odczytu).
- Publiczny interfejs (eksporty): `layerBlocksContent(report)` (`report` to odpowiedź `GET /api/danaco-config/raport`, pole `serwer_zapisu`) i `selectLayerPlace(place)`.
- Dane: `GET /api/danaco-config/layers`, `GET /api/danaco-config/layer-blocks?id=<projekt/miejsce>`, `POST /api/danaco-config/podglad-zasobu` (rodzaj `blok-warstwy`,
  pola `miejsce`, `numer`, `serwer` dla bloku z `<server>` w nazwie katalogu, `baza` oraz albo `tresc` (edycja treści), albo `aktywny` (nazwa pliku `-1`, który ma stać się
  aktywny; rozłącznie), akcja `zapisz-zasob-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `config-layer-blocks-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-layer-blocks.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-layer-blocks.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
