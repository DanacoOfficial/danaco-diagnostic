<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-wersje

## Cel
Zakładka „Wersje Code CLI” w Danaco Config: dla każdego serwera produkcja, staging, wersja dostępna i poprzednia, wynik automatycznego testu staging z pozycjami do uwagi, ocena aktualizacji oraz przyciski „Wróć do poprzedniej” (z drugim potwierdzeniem) i „Przypnij” (ręczne przypięcie przetestowanej wersji). Przycisku „Zainstaluj” nie ma, bo automat przypina przetestowane wersje sam.

Klocki: `section` + `fact-list` na serwer, przyciski „Wróć do <wersja>” i „Przypnij <wersja>” przez `confirm` (ryzyko i odwracalność z odpowiedzi usługi), `resource-state`.

## Kto korzysta
- Moduły importujące: `components/config-tab`.
- Publiczny interfejs (eksporty): `trescWersji(raport)`.
- Punkty styku: klasy z przedrostkiem `config-wersje-` należą wyłącznie do tego komponentu; akcje `wroc-wersje-code-cli` i `przypnij-wersje-code-cli` przechodzą okno potwierdzenia komponentu `okno-naprawy`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-versions.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-versions.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
