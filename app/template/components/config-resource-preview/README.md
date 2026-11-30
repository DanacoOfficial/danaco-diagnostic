<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-podglad-zasobu

## Cel
Podgląd zmiany wspólny dla Danaco Config i narzędzi (edytory instrukcji, narzędzi MCP, polityki serwera, zmiennych, podagentów, nowego miejsca, formularz zmiany miejsca, limity kosztów, reguły kont): poziom ryzyka z powodem, tabela „było → będzie”, uwagi usługi, różnice złożonych plików każdego dotkniętego miejsca, instrukcja po złożeniu, kontroler podglądu liczonego samego po zmianie pola (`stanPodgladu`, `synchronizujPodglad`, `pewnyPodglad`) oraz blok `blokPodgladuZasobu` z przyciskiem „Zapisz zmianę…”, który prowadzi do okna `confirm` przez `confirm-adapter` (akcja `zapisz-zasob-konfiguracji`). Okno ma tylko przycisk, bez wpisywania potwierdzeń. Stan odczytu podglądu pokazuje `resource-state`.
Moduł jest w programie głównym, bo importują go dwa pakiety (narzędzia i config); jedna kopia, bez duplikatu.

## Kto korzysta
- Moduły importujące: `config-edycja`, `config-instrukcja`, `config-mcp`, `config-podagenci`, `config-polityka`, `config-nowe-miejsce`, `config-zmienne-danaco` (pakiet `config`) oraz `config-costs`, `config-accounts` (pakiet `narzedzia`).
- Publiczny interfejs (eksporty): `stanPodgladu`, `wyczyscPodglad`, `synchronizujPodglad`, `pewnyPodglad`, `blokPodgladuZasobu(stan, opcje)`; `stan` = `{podglad, trwa, blad, wygasaO}`, `opcje` = `{serwerZapisu, poSukcesie, tytul, klucz, bezZapisu}`.
- Dane: odpowiedź `POST /api/danaco-config/podglad-zasobu` i `/podglad` (`propozycja`, `rodzaj`, `zakres`, `roznice`, `ryzyko`, `uwagi`, `roznice_zlozone`, `podglad_instrukcji`, `wdrozenie_probne`), przekazana przez wołającego w `pobierz(zmienione)` → `{ ok, dane }` albo `{ ok: false, blad, kod }`.
- Punkty styku: klasy z przedrostkiem `config-podglad-zasobu-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-resource-preview.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-resource-preview.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Stan podglądów jest w pamięci strony i znika z odświeżeniem.
