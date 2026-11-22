<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-costs

## Cel
Widok „Koszty i limity” (`#/koszty`, karty `#/koszty/zuzycie` i `#/koszty/limity`): pięć kart kont modelu (okna 5 h i 7 dni, odnowienia, alarm ostatniego konta), zużycie wg sesji, dni, agentów w tle, modeli, kont systemowych i projektów (koszt liczony z `usage` bez powtórzeń po `message.id`) oraz limity pracy agentów — zużycie wobec limitu z alarmami od 80 % i od 100 %, sprawy `l1` i formularz zbudowany ze schematu `limits.schema.json` z danaco-config, z podglądem różnic „było → będzie” liczonym samym po zmianie pola i zapisem przez okno `confirm` (rodzaj `limits` w `zapisz-zasob-konfiguracji`). Panel limitów nie egzekwuje: po przekroczeniu kolejka zespołu zatrzymuje pracę, zapisuje `limit-raport.md` i zgłasza sprawę `l1`.
Użyte klocki: `resource-state`, `data-table` + `filter-list` (konta, zużycie, limity), `form` + `form-actions` (limity), `confirm`, `page-tabs`.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `narzedzia` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną (budżet bajtów); `common/views.js` i `common/view-rendering.js` wołają go przez `common/on-demand-package.js`. Arkusz stylów idzie z pakietem (`arkusz` w `GET /api/pakiet`), nie ze stroną główną.
- Publiczny interfejs (eksporty): `widokKoszty(t)`, `pobierzKoszty(t)`.
- Dane: `GET /api/costs/accounts`, `/api/costs/usage?group=&from=&to=`, `/api/costs/limits`, `POST /api/danaco-config/podglad-zasobu` (rodzaj `limits`), akcja `zapisz-zasob-konfiguracji`.
- Punkty styku: klasy z przedrostkiem `config-costs-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-costs.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-costs.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
